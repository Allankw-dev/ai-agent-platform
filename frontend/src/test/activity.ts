import type { ActivityItem } from "@/lib/api/types";

export const ACTIVITY = "GET /organizations/org-1/activity";

export const agentThing = { id: "agent-1", name: "Price helper", exists: true };

/** One line as the API sends it. */
export function activityItem(overrides: Partial<ActivityItem> = {}): ActivityItem {
  return {
    id: "entry-1",
    at: "2026-12-15T07:04:00Z",
    action: "run.created",
    person: "amina",
    agent: agentThing,
    subject: null,
    tool_key: null,
    tool_name: null,
    run_id: "run-1",
    approval_id: null,
    trigger: "manual",
    version: null,
    role: null,
    waiting: false,
    has_note: false,
    ...overrides,
  };
}
