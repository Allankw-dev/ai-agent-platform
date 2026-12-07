# Schedules (Phase 6C)

A **schedule** runs a **deployment** at the times a cron expression gives, on the clock of a time
zone, asking its agent the same message each time. Because it targets a deployment, editing the
agent changes nothing about what it runs until a version is published to that deployment.

## What a schedule is

- `cron`: five fields (minute, hour, day of month, month, day of week), for example
  `0 9 * * MON-FRI`. No `@daily` shortcuts. Spaces are tidied.
- `timezone`: an IANA name such as `Africa/Nairobi`. The expression means that clock, not UTC.
- `message`: what the agent is asked every time (up to 20,000 characters).
- `catch_up`: what to do after downtime, `skip` (default) or `run_once` (below).
- `enabled`: a switched-off schedule has no next moment and never fires.

At least **5 minutes** between runs (`SCHEDULE_MIN_INTERVAL_SECONDS`, checked over the next 100
moments, so `0,2 9 * * *` is refused too) and at most 50 schedules per organization
(`MAX_SCHEDULES_PER_ORG`).

## Daylight saving time

Evaluated by the `cronsim` library, which follows classic cron. All of this is covered by tests
using New York's 2026 changes.

| The schedule | What happens when the clocks change |
|---|---|
| A fixed time of day, for example `30 2 * * *` | If that time **does not exist** (clocks jump forward), it runs at the **first valid moment after the gap** (03:00). If it happens **twice** (clocks go back), it runs **once**, the first time. |
| A wildcard hour, for example `15 * * * *` (every hour) | It runs **every real hour**: it skips the hour that does not exist, and runs in **both** copies of a repeated hour. |

The preview shows each upcoming moment on the schedule's clock and on yours.

## What happens when a schedule is due

A Celery beat task (`schedules.fire_due`, every `SCHEDULE_TICK_SECONDS`, default 15, run by the
`scheduler` service) finds due schedules and handles each inside its own organization. For one
schedule:

1. **On time** (at most 45 seconds old when picked up): a run is started through the deployment's
   current version, recorded as `trigger = schedule` with no user and the schedule's id in
   `trigger_ref`.
2. **Missed** (older than that, because nothing was running): each moment is recorded as `missed`
   and not run. With `catch_up = run_once` and nothing on time, the **most recent** missed moment
   is run once instead, and the earlier ones are still recorded as missed.
3. **Could not start** (the organization's emergency stop, a quota, a paused deployment, a disabled
   agent): recorded as `skipped` with the reason code and message. **Not retried**: the schedule
   moves on to its next moment.
4. **Something unexpected went wrong**: recorded as `failed` (reason `internal_error`, a generic
   message, never the error text). Not retried. Other schedules in the same pass are unaffected.

Then the schedule moves on to its next moment after now. A schedule that is switched back on starts
from now: the time it was off is not counted as missed.

Everything is visible in the schedule's **history**, newest first, with a link to the run when one
started. Nothing that was due is left out, except for the limits below.

### One run per moment

However many schedulers run, and whenever they crash, a moment produces at most one run:

- The run is created with the idempotency key `schedule:<schedule id>:<moment>`, so asking for the
  same moment twice returns the same run (and it is handed to a worker only once). This is the
  anchor and does not depend on any lock.
- What happened at each moment is recorded with a database uniqueness on (schedule, moment).
- The schedule is moved on by a compare-and-set on the moment it was due.
- A row lock that skips rows another scheduler holds avoids doing the same work twice, but nothing
  relies on it.

A crash between creating the run and recording it is harmless: the schedule is still due, the next
pass asks for the same moment, gets the same run back, and records it.

### Finding what is due across organizations

Every table is hidden from other organizations by row level security, but the scheduler has to find
due work in all of them before it knows whose it is. It reads `schedule_due`: only a schedule id,
an organization id and a time, kept in step with `schedules` by a database trigger (so any code
path that changes a schedule updates it). That table has **no row level security, on purpose**, and
holds nothing that reveals what a schedule does. The application role can read it and **cannot
write it** (tests check both, and that it has exactly those three columns). After that, every step
runs inside the organization's own context.

## API

Under `/api/v1/organizations/{org}/schedules`. Everyone in the organization can read; owners, admins
and developers (`schedules:manage`) can change.

| Request | What it does |
|---|---|
| `GET /preview?cron=&timezone=&count=` | The next moments (default 5, up to 10) on both clocks, nothing saved. `422 invalid_schedule` with the reason, or `schedule_too_frequent`. |
| `POST` | Create. The next moment is worked out in the schedule's zone. |
| `GET`, `GET /{id}` | List (filter by `deployment_id`) and read: next moment (UTC and local), last outcome, missed count. |
| `PATCH /{id}` | Change name, cron, zone, message or catch-up. Changing the time works out the next moment afresh. |
| `POST /{id}/enable`, `/disable` | Switch on or off. Repeating is harmless. |
| `DELETE /{id}` | Delete it and its history. Runs it already started are kept. |
| `GET /{id}/fires` | The history: `started`, `missed`, `skipped` (with reason) or `failed`. |

Audited: `schedule.created`, `.updated` (field names only, never the message), `.enabled`,
`.disabled` (also with `reason: deployment_retired` when a deployment is retired or its agent is
deleted), `.deleted`; and each run's `run.created` records the schedule.

## Limits and honest caveats

- **Nothing fires if the scheduler is not running.** Beat is a single process in Compose. Running a
  second one is safe (one run per moment is guaranteed by the database) but unnecessary. When it
  comes back, moments that passed are recorded as missed; there is no alert while it is down.
- **Timing is within one tick plus queueing**, typically a few seconds to about 15, not exact.
- **After a very long outage** (more than 1000 missed moments, over three days at the shortest
  interval) only the earliest 1000 are counted and at most the 100 most recent of those are listed
  one by one, so the count is a lower bound and the newest listed miss may not be the newest. The
  schedule still resumes at its next real moment.
- A paused deployment records a `skipped` fire at every moment until it is resumed.
- A retired deployment can never run again, so its schedules are switched off, not skipped.
- Cron's usual rule applies when both day-of-month and day-of-week are restricted (either may
  match), as `cronsim` implements it.
