import type { Webhook, WebhookDelivery, WebhookWithSecret } from "@/lib/api/types";

/** Fixtures for the webhook screens. */

export const WEBHOOK_SECRET = "whsec_" + "s".repeat(43);

export function webhook(overrides: Partial<Webhook> = {}): Webhook {
  return {
    id: "wh-1",
    deployment_id: "dep-1",
    deployment_name: "Math helper (production)",
    deployment_slug: "math-helper",
    name: "New orders",
    instruction: "Summarise the new order.",
    enabled: true,
    path: "/api/v1/hooks/wh-1",
    secret_rotated_at: "2026-12-01T09:00:00Z",
    rate_limit_per_minute: null,
    effective_rate_limit_per_minute: 60,
    accepted_total: 3,
    rejected_total: 1,
    refused_total: 0,
    last_delivery_at: "2026-12-09T10:00:00Z",
    created_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export function withSecret(overrides: Partial<Webhook> = {}): WebhookWithSecret {
  return { ...webhook(overrides), secret: WEBHOOK_SECRET };
}

export function delivery(id: string, overrides: Partial<WebhookDelivery> = {}): WebhookDelivery {
  return {
    id: `del-${id}`,
    event_id: `evt_${id}`,
    run_id: `run-${id}`,
    run_status: "succeeded",
    received_at: "2026-12-09T10:00:00Z",
    ...overrides,
  };
}
