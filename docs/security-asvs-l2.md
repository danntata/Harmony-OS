# Security Hardening Checklist — OWASP ASVS Level 2

Mapping Harmony OS controls to OWASP ASVS L2 and the OWASP Top 10 (spec §7).
Status: ✅ implemented · ◑ partial · ☐ planned.

## V2 Authentication
- ✅ Argon2id password hashing (`app/security.py`).
- ✅ Passwords ≥ 12 chars at bootstrap.
- ✅ Account lockout with exponential backoff after 5 failures.
- ✅ TOTP MFA (enroll + verify); login step-up sets a `mfa_fresh` claim.
- ◑ WebAuthn/passkeys and OAuth logins — optional in spec, not yet built.

## V3 Session Management
- ✅ Short-lived access JWT (≤ 15 min), HS256, issuer-checked.
- ✅ Rotating refresh tokens, server-side hashed, single-use; reuse of a rotated
  token revokes the whole family.
- ✅ Refresh cookie httpOnly + Secure + SameSite=Strict.
- ✅ Logout revokes the refresh token.

## V4 Access Control (A01)
- ✅ Roles Owner/Trader/Viewer enforced server-side on every endpoint, deny by
  default (`require_role`).
- ✅ Risk overrides (kill switch) require Owner + fresh MFA.
- ✅ Single-user bootstrap: only the first account is created, as Owner.

## V5 Validation / Injection (A03)
- ✅ Pydantic validation on every request body and every inter-service event.
- ✅ SQLAlchemy parameterized queries only; no string-built SQL.
- ✅ Security headers at Nginx: CSP, X-Content-Type-Options, X-Frame-Options,
  Referrer-Policy, HSTS.

## V6 Cryptography (A02)
- ✅ TLS terminates at Nginx (self-signed for localhost; swap for real cert).
- ✅ Broker/API keys encrypted at rest with AES-256-GCM (`app/vault.py`);
  write-only from the UI, never returned, never logged.
- ✅ JWT signing key + vault key generated on first boot into a private volume,
  0600, never in env files or images.

## V7 Errors & Logging (A09)
- ✅ Structured audit log: bootstrap, login success/failure, lockout, MFA
  events, token refresh/reuse, vault writes/deletes, kill switch, provider and
  update changes.
- ✅ Rate limiting on auth endpoints (redis fixed-window).
- ✅ CSRF defense on refresh (SameSite=Strict + required custom header).

## V9 / V10 Communications & Malicious Code (A08/A10)
- ✅ Internal services (Postgres, Redis, adapters) expose no host ports; only
  Nginx is published, bound to 127.0.0.1.
- ✅ Containers run as non-root `harmony` user; slim base images.
- ✅ Pinned upstream versions, never blind `latest`; update flow blocks on
  breaking event-schema changes.
- ✅ Dependency + image scanning in CI (pip-audit, Trivy).
- ◑ Per-service egress allow-lists (only Broker Gateway may reach broker APIs) —
  documented; enforcement via Docker networks/proxy is the next hardening step.

## Configuration
- ✅ `.env` and all secrets gitignored; `.env.example` carries no real secrets.
- ✅ Healthchecks on every service; `restart: unless-stopped`.
- ☐ Read-only container root filesystems + dropped capabilities — planned.
