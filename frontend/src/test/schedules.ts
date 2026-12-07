import type { Schedule, ScheduleFire, SchedulePreview } from "@/lib/api/types";

/** Fixtures for the schedule screens. */

export function schedule(overrides: Partial<Schedule> = {}): Schedule {
  return {
    id: "sch-1",
    deployment_id: "dep-1",
    deployment_name: "Math helper (production)",
    deployment_slug: "math-helper",
    name: "Morning report",
    cron: "0 9 * * MON-FRI",
    timezone: "Africa/Nairobi",
    message: "Summarize yesterday.",
    catch_up: "skip",
    enabled: true,
    next_fire_at: "2026-12-07T06:00:00Z",
    next_fire_local: "2026-12-07T09:00:00+03:00",
    last_fire_at: null,
    missed_total: 0,
    last_fire: null,
    created_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

export function fire(id: string, overrides: Partial<ScheduleFire> = {}): ScheduleFire {
  return {
    id: `fire-${id}`,
    scheduled_for: "2026-12-07T06:00:00Z",
    outcome: "started",
    reason: null,
    message: null,
    run_id: `run-${id}`,
    recorded_at: "2026-12-07T06:00:05Z",
    ...overrides,
  };
}

export function preview(overrides: Partial<SchedulePreview> = {}): SchedulePreview {
  return {
    cron: "0 9 * * MON-FRI",
    timezone: "Africa/Nairobi",
    moments: [
      { utc: "2026-12-07T06:00:00Z", local: "2026-12-07T09:00:00+03:00" },
      { utc: "2026-12-08T06:00:00Z", local: "2026-12-08T09:00:00+03:00" },
    ],
    ...overrides,
  };
}
