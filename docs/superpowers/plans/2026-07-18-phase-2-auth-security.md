# Harmony OS Phase 2 — Auth & Security Baseline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** OWASP-aligned auth for the API — Argon2id passwords, short-lived JWTs with rotating refresh cookies, Owner/Trader/Viewer RBAC (deny by default), TOTP MFA, account lockout, redis rate limiting, encrypted secrets vault, audit log — plus TLS at the Nginx edge with hardened headers.

**Architecture:** Auth lives in the `api` service. Secrets (JWT signing key, vault AES key) are generated on first boot into a `secrets` docker volume, never committed. Users/refresh-tokens/vault/audit rows live in Postgres via async SQLAlchemy (SQLite in unit tests; `create_all` at startup — Alembic arrives when schema churn demands it). Nginx terminates TLS with a self-signed cert generated on first boot into a `certs` volume.

**Tech Stack:** SQLAlchemy 2 async + asyncpg (aiosqlite in tests), argon2-cffi, PyJWT, pyotp, cryptography (AESGCM), redis fixed-window rate limiter (own ~30-line implementation, no new deps).

## Global Constraints

- Access JWT lifetime ≤ 15 min; refresh tokens rotate on every use, httpOnly + Secure + SameSite=Strict cookie, server-side hashed + revocable.
- Roles Owner/Trader/Viewer enforced server-side on every endpoint, deny by default; this is a single-user system — only the first account (bootstrap) can ever be created; it is the Owner.
- Argon2id for passwords; lockout with exponential backoff after 5 failures.
- API keys/secrets: AES-256-GCM at rest, write-only via API (never returned after entry), never logged.
- Audit log rows for: bootstrap, login success/failure, lockout, MFA enroll/verify, token refresh, logout, vault writes/deletes, settings changes.
- No plaintext secrets in env files or images; generated at first boot into volumes with 0600 perms.

---

### Task 1: Secrets bootstrap
**Files:** `services/api/app/secrets_store.py`, test `services/api/tests/test_secrets_store.py`
**Produces:** `SecretsStore(dir: Path)` → `.jwt_secret: str` (64 hex), `.vault_key: bytes` (32 bytes); generates files `jwt_secret`, `vault.key` with 0600 on first access, reuses thereafter.
- [ ] Failing tests: creates on first use, stable across instances, perms 0600. Implement. Commit.

### Task 2: DB layer + models
**Files:** `services/api/app/db.py`, `services/api/app/models.py`, test `services/api/tests/test_models.py`
**Produces:** async engine/session factory from `Settings.database_url` (default `postgresql+asyncpg://…`; tests use `sqlite+aiosqlite://`), `Base`; models: `User(id, email unique, password_hash, role Enum[owner|trader|viewer], totp_secret nullable, mfa_enabled bool, failed_logins int, locked_until datetime|None, created_at)`, `RefreshToken(id, user_id FK, token_hash unique, expires_at, revoked_at|None, created_at)`, `VaultSecret(id, name, ciphertext bytes, nonce bytes, created_at)`, `AuditEvent(id, at, actor, action, detail JSON, ip)`. `init_db(engine)` runs `create_all`.
- [ ] Failing tests: create user, unique email enforced, refresh token round-trip. Implement. Commit.

### Task 3: Security primitives
**Files:** `services/api/app/security.py`, test `services/api/tests/test_security.py`
**Produces:** `hash_password/verify_password` (argon2id); `create_access_token(user_id, role, mfa_fresh: bool, secret, ttl=900) -> str` and `decode_access_token(token, secret) -> AccessClaims(sub, role, mfa_fresh, exp)` (HS256, `iss="harmony"`); `new_refresh_token() -> (raw, sha256_hash)`; `lockout_until(failed_logins) -> datetime|None` (5 free, then 2^(n-5) minutes, cap 60); TOTP: `new_totp_secret()`, `totp_uri(secret, email)`, `verify_totp(secret, code)`.
- [ ] Failing tests: hash verify + reject, token round-trip + expiry + tamper, lockout curve (4→None, 5→2^0 min, 10→32 min, 12→60 min cap), TOTP verify. Implement. Commit.

### Task 4: Auth routes
**Files:** `services/api/app/routes/auth.py`, wire in `main.py`; test `services/api/tests/test_auth_routes.py`
**Produces:** under `/v1/auth`: `POST /bootstrap {email,password}` → creates the sole Owner (409 if any user exists; password ≥ 12 chars); `POST /login {email,password,totp_code?}` → 200 `{access_token}` + `harmony_refresh` cookie (httpOnly, Secure, SameSite=Strict, path=/v1/auth); 401 generic on bad creds; 423 while locked; 401 `mfa_required` detail if enabled and code missing/wrong; `POST /refresh` (cookie + `X-Harmony-Csrf: 1` header required — CSRF defense with SameSite) → rotates: revokes old row, issues new pair; reuse of a revoked token revokes the whole family and 401s; `POST /logout` revokes + clears cookie; `GET /me` → email/role/mfa_enabled.
- [ ] Failing tests: bootstrap once then 409; login sets cookie + access works on /me; wrong password 401; lockout after 5; refresh rotates (old cookie now 401); logout. Implement. Commit.

### Task 5: RBAC + protect existing endpoints
**Files:** `services/api/app/deps.py`; modify `main.py` events routes; test `services/api/tests/test_rbac.py`
**Produces:** `CurrentUser(sub, role, mfa_fresh)`; dependencies `require_user` and `require_role(*roles)` (Owner ⊇ Trader ⊇ Viewer hierarchy helper `role_at_least`). `GET /v1/events/recent` + WS `/v1/stream` require any authenticated user; `POST /v1/events` requires Owner (and the dev flag as before). `/health` stays public.
- [ ] Failing tests: recent 401 anonymous, 200 with token; dev ingest 403 for viewer-role token. Implement. Commit.

### Task 6: Rate limiting
**Files:** `services/api/app/ratelimit.py`; apply to auth routes; test `services/api/tests/test_ratelimit.py`
**Produces:** `RateLimiter(redis, prefix)` `allow(key, limit, window_s) -> bool` (INCR + EXPIRE fixed window). Login/bootstrap/refresh: 10/min per client IP → 429.
- [ ] Failing tests: 11th call in window blocked; separate keys independent; login returns 429 after limit. Implement. Commit.

### Task 7: Vault + audit
**Files:** `services/api/app/vault.py`, `services/api/app/audit.py`, `services/api/app/routes/vault.py`; test `services/api/tests/test_vault.py`
**Produces:** `encrypt(key, plaintext) -> (nonce, ciphertext)` / `decrypt` (AESGCM-256); routes (Owner only): `POST /v1/vault/keys {name, secret}` → `{id, name}` (secret never echoed), `GET /v1/vault/keys` → `[{id,name,created_at}]`, `DELETE /v1/vault/keys/{id}`; `audit(session, actor, action, detail, ip)` helper used by auth + vault routes; `GET /v1/audit?limit=` (Owner) newest first.
- [ ] Failing tests: store→list masked→delete; decrypt round-trip; wrong key fails; audit rows written for login + vault write. Implement. Commit.

### Task 8: MFA enrollment
**Files:** extend `routes/auth.py`; test `services/api/tests/test_mfa.py`
**Produces:** `POST /v1/auth/mfa/setup` (authed) → `{secret, otpauth_uri}` (pending until verified); `POST /v1/auth/mfa/verify {code}` → enables MFA; subsequent logins require code; login with code sets `mfa_fresh=true` claim (step-up hook for Live mode in Phase 6).
- [ ] Failing tests: setup→verify→login now demands code; wrong code rejected. Implement. Commit.

### Task 9: Nginx TLS + hardened headers + compose wiring
**Files:** `infra/nginx/nginx.conf`, `infra/nginx/gen-certs.sh`, `docker-compose.yml` (certs + secrets volumes, api env, 8443), `.env.example`, README quick start
**Produces:** cert-init sidecar (`alpine/openssl`) generates self-signed cert into `certs` volume if absent; nginx listens 443 ssl (+80 → 301 https); headers: HSTS (max-age 31536000), CSP `default-src 'self'` (+ Next.js inline allowances), nosniff, DENY, Referrer-Policy; api mounts `secrets` volume `HARMONY_SECRETS_DIR=/secrets`; api connects to postgres via `HARMONY_DATABASE_URL`.
- [ ] Compose config validates; stack up; `curl -k https://localhost:8443/api/health` ok; bootstrap→login→refresh→vault flow via curl; audit rows present. Commit.

## Self-Review
- Spec §7 coverage: JWT+refresh ✓, MFA TOTP ✓ (passkeys/OAuth deferred — optional in spec), lockout+Argon2id ✓, RBAC deny-by-default ✓, parameterized queries via SQLAlchemy ✓, headers+TLS ✓, encrypted keys at rest + write-only ✓, no-plaintext secrets ✓, audit log ✓, rate limiting ✓, CSRF (SameSite=Strict + custom header) ✓. Trivy/pip-audit already in CI (advisory).
- Deferred, noted in ROADMAP: passkeys/WebAuthn, OAuth logins, Alembic migrations, frontend login UI (Phase 9), egress allow-lists (Phase 6+), MFA step-up enforcement on live endpoints (Phase 6).
