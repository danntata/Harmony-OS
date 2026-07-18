// Client-side API helper. Same-origin: nginx proxies /api → api service.

export interface EventEnvelope {
  event: string;
  source: string;
  timestamp: string;
  event_id: string;
  correlation_id: string | null;
  payload: Record<string, unknown>;
}

export interface UpdateInfo {
  repo: string;
  github_repo: string;
  version_line: string;
  current_version: string | null;
  latest_version: string | null;
  changelog: string | null;
  changelog_url: string | null;
}

export interface ActiveProfile {
  name: string;
  provider: string;
  model: string;
  deep_model: string | null;
  quick_model: string | null;
}

const BASE = "/api";

export class AuthError extends Error {}

export async function login(email: string, password: string): Promise<string> {
  const res = await fetch(`${BASE}/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (res.status === 401) throw new AuthError("Invalid email or password");
  if (!res.ok) throw new Error(`login failed (${res.status})`);
  const body = (await res.json()) as { access_token: string };
  return body.access_token;
}

export async function refresh(): Promise<string | null> {
  const res = await fetch(`${BASE}/v1/auth/refresh`, {
    method: "POST",
    headers: { "X-Harmony-Csrf": "1" },
  });
  if (!res.ok) return null;
  const body = (await res.json()) as { access_token: string };
  return body.access_token;
}

export async function bootstrapOwner(email: string, password: string): Promise<string> {
  const res = await fetch(`${BASE}/v1/auth/bootstrap`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (res.status === 409) throw new AuthError("An owner account already exists — sign in instead");
  if (res.status === 422) throw new AuthError("Password must be at least 12 characters");
  if (!res.ok) throw new Error(`bootstrap failed (${res.status})`);
  const body = (await res.json()) as { access_token: string };
  return body.access_token;
}

async function authed<T>(path: string, token: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (res.status === 401) throw new AuthError("session expired");
  if (!res.ok) throw new Error(`${path} failed (${res.status})`);
  return (await res.json()) as T;
}

export const getRecentEvents = (token: string, limit = 200) =>
  authed<EventEnvelope[]>(`/v1/events/recent?limit=${limit}`, token);

export const getUpdates = (token: string) => authed<UpdateInfo[]>("/v1/system/updates", token);

export const getActiveProfile = (token: string) =>
  authed<ActiveProfile | null>("/v1/ai/profiles/active", token);

export interface KillStatus {
  engaged: boolean;
}
export const getKillStatus = (token: string) =>
  authed<KillStatus>("/v1/risk/kill-switch", token);
