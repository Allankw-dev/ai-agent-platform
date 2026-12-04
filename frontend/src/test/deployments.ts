import type { Deployment, Release } from "@/lib/api/types";

/** Fixtures for the deployment screens. */

export function deployment(overrides: Partial<Deployment> = {}): Deployment {
  return {
    id: "dep-1",
    agent_id: "agent-1",
    agent_name: "Math helper",
    slug: "math-helper",
    name: "Math helper (production)",
    status: "active",
    version_id: "ver-2",
    version: 2,
    released_at: "2026-11-20T09:00:00Z",
    created_at: "2026-11-18T09:00:00Z",
    updated_at: "2026-11-20T09:00:00Z",
    ...overrides,
  };
}

export function release(sequence: number, overrides: Partial<Release> = {}): Release {
  return {
    id: `rel-${sequence}`,
    sequence,
    action: "publish",
    agent_version_id: `ver-${sequence}`,
    agent_version: sequence,
    note: null,
    released_by_id: "user-me",
    released_by_name: "Wanjiru",
    released_at: "2026-11-20T09:00:00Z",
    is_current: false,
    ...overrides,
  };
}
