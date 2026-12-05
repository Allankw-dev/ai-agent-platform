import type { ApiKey, ApiKeyCreated } from "@/lib/api/types";

/** Fixtures for the API key screens. */

export function apiKey(overrides: Partial<ApiKey> = {}): ApiKey {
  return {
    id: "key-1",
    name: "Billing service",
    prefix: "apk_ab12cd34",
    scopes: ["runs:create", "runs:read"],
    deployment_ids: null,
    status: "active",
    expires_at: null,
    revoked_at: null,
    last_used_at: null,
    rate_limit_per_minute: null,
    rotated_from_id: null,
    created_by_id: "user-me",
    created_by_name: "Wanjiru",
    created_at: "2026-11-20T09:00:00Z",
    ...overrides,
  };
}

export const SECRET = "apk_ab12cd34_" + "S".repeat(43);

export function createdKey(overrides: Partial<ApiKeyCreated> = {}): ApiKeyCreated {
  return { ...apiKey(), secret: SECRET, ...overrides };
}
