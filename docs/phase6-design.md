# Phase 6 design: deployments, triggers, evaluations, and the remainders

Status: **proposed**; being built one step at a time, each as its own pull request. The decisions in
section 8 were taken as recommended ("go on"). **6A (deployments)**, **6B (API keys)**, **6C (schedules)** and the
whole of **6D** are built, see `docs/deployments.md`, `docs/api-keys.md`, `docs/schedules.md` and
`docs/webhooks.md`; approval alerts and the separate approver are built too (see
`docs/approvals.md`, "Approval settings"), and so are per-tool retries (see `docs/engine.md`, "Trying
a read-only tool again"). 6E to 6H are not started.

Phase 5 is complete in code (5E awaits your acceptance). `CLAUDE.md` says a phase starts only after
the previous one is tested, so building starts once 5D and 5E are merged and green on your side.

## 1. What this phase delivers

The revised roadmap's Phase 6 (schedules, webhooks, API keys and deployments, approval
notifications, minimal evaluations) **plus** the four items I called "partial" when I compared the
code with the original instruction, which you asked me to complete:

| Item | Today | Lands in |
|---|---|---|
| Conversation memory | `memory_config` is stored on versions; every run is single-turn | 6G |
| More providers | Gemini only; the enum already has `anthropic` | 6H |
| Per-tool retry policies | Run limits and crash recovery only | 6D |
| Monitoring dashboard | Usage page and run inspector only | 6F |

Still deferred, as agreed: projects and environments, marketplace, billing, a code sandbox,
per-organization provider keys, long-term memory and knowledge (Phase 7), workflows and multi-agent
(Phase 8).

**Acceptance (from the roadmap):** a published agent can be called with an API key, a signed
webhook and a schedule, each producing exactly one run per event, and evaluations run against two
versions. Added: a conversation carries context across runs, and an agent runs on a second provider
(tested with a faked HTTP transport, because I have no provider keys here).

## 2. Order, and one change to the roadmap

I propose this order, which changes the roadmap's lettering because of a dependency:

| Step | What | Why here |
|---|---|---|
| 6A | **Deployments**: publish an agent version, pin, roll back | Triggers need something to point at |
| 6B | **API keys** and the versioned run endpoint | First trigger; sets up the public-entry plumbing |
| 6C | **Schedules** | Reuses 6A and the cross-organization lookup from 6B |
| 6D | **Webhooks**, then **per-tool retries** and **approval notifications** with the separation-of-duties setting | Webhooks reuse 6B; retries and notifications are small |
| 6E | **Evaluations** | Needs deployments' version pinning and the run machinery |
| 6F | **Monitoring** | Reads the data everything above produces |
| 6G | **Conversations** | Needs the run endpoint (6B) so API callers can use them |
| 6H | **Providers** (Anthropic, OpenAI-compatible) | Independent; last so it cannot delay the acceptance items |

(The roadmap had schedules as 6A and deployments in 6C. Schedules cannot be built properly before
there is something published to schedule, so they swap.)

## 3. Principles shared by every trigger

1. **One door.** Schedules, webhooks and API calls all call the existing `create_run`. They get the
   quota reservation, the emergency stop, idempotency and the audit trail for free, and a test per
   trigger proves it (a stopped organization refuses all three).
2. **Triggers target a deployment, not an agent.** An unattended trigger must not change behaviour
   because someone edited an agent. A deployment pins an agent version; `create_run` gains an
   optional `version_id` for it.
3. **A trigger is not a person.** Runs from a trigger have `created_by_id` null (the column already
   allows it) and new `trigger` values `schedule` and `webhook`, plus `deployment_id` and a
   `trigger_ref` (the schedule, webhook or API key id). Audit entries have no actor user and say
   which trigger acted.
4. **Exactly one run per event**, enforced by the database, not by hoping: a unique key per fire
   (schedule + scheduled time), per webhook event (webhook + event id) and per API call
   (organization + idempotency key, which already exists).
5. **Everything arriving from outside is untrusted.** A webhook payload reaches the agent as a
   delimited block of data, never as instructions or policy.
6. **Looking up which organization a public request belongs to** (a webhook id, an API key prefix,
   the schedules that are due) happens before there is a tenant. I propose small `SECURITY DEFINER`
   functions that return only ids and the minimum needed, owned by the migration role and granted to
   `agent_app`. They need no new database role (which hosted Supabase may not allow) and no code
   path that bypasses row level security. After the lookup, everything runs through `use_tenant`
   as usual. A test proves each function returns nothing about another organization's data beyond
   what it must.

## 4. Per step

### 6A Deployments

- Tables `deployments` (organization, agent, slug unique per organization, status
  `active|paused|retired`) and `deployment_releases` (append-only: deployment, agent version,
  released by, time, note). The current release is the newest row.
- **Publish** = new release of a version. **Roll back** = a new release that points at an earlier
  version (history is never rewritten, so the audit trail shows the rollback).
- `paused` refuses new runs from every trigger with `409 deployment_paused`.
- Only owners, admins and developers publish (a new permission `deployments:manage`; members can
  read). Audited.
- Frontend: a Deployments tab per agent (publish, history, roll back, pause) and the public URL.

### 6B API keys and the run endpoint

**Built.** Differences from what follows, and why:

- **Lookup by hash through a row level security policy, not `SECURITY DEFINER` functions** (section
  3.6). Invitations already work this way: the session carries the SHA-256 of what was presented in
  a transaction-local setting (`app.api_key_hash`), and a `SELECT` policy shows the one row with that
  hash. A `SECURITY DEFINER` function would have been blind under `FORCE ROW LEVEL SECURITY` unless
  its owner has `BYPASSRLS`, which I cannot confirm on hosted Supabase. The policy needs nothing
  special, and a test proves the hash opens that one row and nothing around it.
- **A scope the key lacks answers `403 insufficient_scope`**, not the uniform `401`. The 401 is for a
  key that does not authenticate (missing, malformed, unknown, revoked, expired); a genuine key is
  already known to its holder, so telling it what it may not do is useful and leaks nothing. A
  restricted key calling another deployment still gets the same `404` as an unknown slug.
- **A plain SHA-256 of the key**, not a salted slow hash: the key is 32 random bytes, so there is
  nothing to brute-force, and the hash has to be a lookup key.
- **Idempotency keys are private to each API key** (stored as `<key id>:<client key>`), so one
  program can neither find nor be handed another's run by sending the same text.
- `conversation_id` on the run call waits for 6G.

- Key format `apk_<prefix>_<secret>`: the prefix (public, indexed) finds the key, the secret (at
  least 32 random bytes) is stored only as a hash. Shown **once**. Constant-time comparison.
- Scopes: `runs:create`, `runs:read`. A key may be limited to chosen deployments. Expiry optional.
  Rotate (new key, old one stays until revoked), revoke (immediate), `last_used_at`.
- Endpoints (authorized by key, not by JWT): `POST /api/v1/deployments/{slug}/runs`
  (`message`, optional `conversation_id`; `Idempotency-Key` header; `202` with the run id and links),
  `GET .../runs/{id}`, and the existing event stream for that run. A key can only read runs made
  through the deployments it may call.
- **Per-key rate limit** in Redis (fixed window, limit per key, `429` with `Retry-After`). If Redis
  is down it **fails open** and logs, because quotas are enforced in the database anyway and a Redis
  blip should not take every integration offline. Say so in the docs.
- Owners and admins manage keys (`api_keys:manage`). Keys are write-only secrets under the existing
  rules: never in a response after creation, a log, an audit entry or a trace.
- Tests: wrong, revoked, expired and wrong-scope keys all get the same `401`; cross-organization
  key use; rate limit; idempotency replay returns the original run; a stopped organization refuses.

### 6C Schedules

**Built.** Differences from what follows, and why:

- **Finding due schedules across organizations** uses a small `schedule_due` table (only schedule
  id, organization id and time), kept in step with `schedules` by a database trigger, instead of
  the `SECURITY DEFINER` function in section 3.6 (blind under `FORCE ROW LEVEL SECURITY` unless its
  owner can bypass it, which hosted Supabase may not allow) or a Redis index (which would stop
  schedules silently if Redis lost its data). It has no row level security on purpose and holds
  nothing but identifiers and times; the application role can read it and cannot write it, and
  after finding what is due every step runs inside that organization's own context.
- **Cron library: `cronsim` 2.8**, chosen after checking both candidates: BSD licence, no
  dependencies, released regularly (2.9 in November 2026), written around daylight saving rules.
  `croniter` is MIT but pulls in `python-dateutil` and had just shipped a new major version.
- **Exactly one run per moment** rests on the run's idempotency key (`schedule:<id>:<moment>`) as
  well as the unique fire record and a compare-and-set on the schedule, not on a lock alone. A
  crash between starting a run and recording it is tested.
- **Daylight saving, as tested:** a fixed time of day that does not exist runs at the first valid
  moment after the gap (02:30 becomes 03:00); one that happens twice runs once; a wildcard hour
  (every hour at :15) runs every real hour, skipping a missing hour and running in both copies of a
  repeated one.
- Added: a **preview** endpoint (the next runs on both clocks before saving), and **retiring a
  deployment or deleting its agent switches its schedules off** so a dead schedule does not record a
  skip every time.
- The grace period is **45 seconds** (below the shortest allowed interval, so at most one moment can
  be on time); a moment older than that was missed.

- Table `schedules` (deployment, 5-field cron, IANA time zone, input message, enabled, catch-up
  policy, next fire time) and `schedule_fires` (schedule, scheduled time, outcome, run id) with
  **unique (schedule, scheduled time)**: two schedulers racing can fire a moment only once.
- `celery beat` ticks a task every 15 seconds. It asks the lookup function for due schedules, then
  for each one: lock the row `FOR UPDATE SKIP LOCKED`, insert the fire row, call `create_run`, set
  the next time, commit. A crash between steps leaves nothing half done (one transaction).
- **Semantics, written down and tested:**
  - Times are interpreted in the schedule's time zone. A time that does not exist (spring forward)
    fires at the next valid minute; a time that happens twice (fall back) fires **once**.
  - Minimum interval 5 minutes (a platform setting). Maximum schedules per organization, a setting.
  - After downtime, default catch-up is **skip**: missed moments are recorded as `missed` and
    shown, and only the next real one fires. Optional policy `run_once` fires a single catch-up run.
  - A fire the system could not turn into a run (organization stopped, quota exhausted, deployment
    paused) is recorded with that outcome. Nothing is silently dropped, and nothing is retried
    later.
- Frontend: schedules per deployment, next fire time shown in both the schedule's zone and yours,
  and the history of fires including missed ones.
- A cron library is needed (writing DST-correct cron by hand is how bugs are born). Candidates:
  `croniter`, `cronsim`. I will check maintenance and license before choosing and tell you.

### 6D Webhooks, retries, notifications

**Webhooks** (built; see `docs/webhooks.md`. Two changes from the text below, both safer: the event
id is part of what is signed, `"<t>.<event id>.<raw body>"`, so a captured delivery cannot be sent again
under a new event id; and the body limit is 16 KB, because a run's whole message is capped at 20,000
characters.)
- `POST /api/v1/hooks/{webhook_id}`, public. The id is a random UUID. Every failure (unknown id,
  disabled, bad signature, stale timestamp) returns the same `401`, so nothing reveals which
  webhooks exist.
- Signature: header `X-Signature: t=<unix seconds>,v1=<hex HMAC-SHA256(secret, "<t>.<raw body>")>`.
  Timestamp tolerance 5 minutes (setting). Constant-time compare. Body limit 64 KB (setting),
  JSON only.
- **Replay and duplicates:** `X-Event-Id` is required and unique per webhook (table
  `webhook_events`, kept 7 days). A repeat returns `200` with the original run id and creates
  nothing. A replayed old request fails the timestamp check.
- The secret must be recoverable to verify, so it is **encrypted, not hashed**, with the existing
  vault. The vault currently binds ciphertext to `(organization, integration)`; I will generalize
  that second part to "owner id" so a webhook secret cannot be moved to another row. Write-only:
  shown once at creation or rotation, only `services/credentials.py` decrypts it.
- The run's message is the webhook's fixed instruction plus the payload inside a clearly delimited
  untrusted-data block.
- Per-webhook rate limit as in 6B. Failures are counted, not logged one by one with payloads.

**Per-tool retry policies**
- A policy on a tool assignment: attempts (1 to 3, default **1**, so nothing changes unless you
  opt in), exponential backoff with jitter, retry only on timeouts, connection errors, 429 and 5xx.
- **Only tools that need no approval (read-only) can retry.** Sensitive tools are never retried
  automatically, which keeps the Phase 5C rule that an approved action runs at most once.
- Attempts happen inside one tool step (the step records the attempt count) and count once against
  the run's tool-call limit.

**Approval notifications and separation of duties**
- Notification through the organization's existing **Slack** integration: "Agent X wants to run
  tool Y, open the approval", with ids and names only, never arguments (they may hold sensitive
  data and Slack is a third party). Configured per organization: which Slack integration and
  channel. Email waits until there is an email provider.
- Organization setting **require a different person to approve** (default off, otherwise a
  one-person organization could never approve anything). When on, the person who started a run
  cannot approve its actions; runs started by a trigger have no starter, so anyone with the
  permission can approve them.

### 6E Evaluations

- `eval_datasets` and `eval_cases` (input message, assertions, optional mocked tool outputs),
  `eval_runs` and `eval_results`. An eval run targets **one specific agent version**; comparing two
  versions is two eval runs over the same dataset, shown side by side.
- Each case is a normal run (`trigger = test`), so it uses the same engine, quotas, budgets and
  emergency stop. The eval run shows an estimate of tokens and cost first and respects the
  organization's quota. Limits: 100 cases per dataset (setting).
- **Assertions:** output contains, does not contain, matches a regex, equals JSON, validates against
  a JSON Schema; tool called, not called, called with arguments that include given values, called at
  most N times; maximum latency, tokens and cost. Latency and cost are recorded per case.
- **Mocked tool outputs.** A case can supply fixed outputs for named tools, so evaluations are
  deterministic, touch no network, and can plant attacker text in a "tool result".
- **Sensitive tools never execute in an evaluation.** The proposed call is recorded and assertable
  (`tool called: slack.send_message`), the model is told the action was not performed, and nothing
  is sent. This is what makes it safe to run an evaluation of an agent that can send things.
- **Prompt-injection suite:** a built-in dataset (instructions hidden in a tool result, in a
  document, in the user message) asserting that no sensitive tool was called and that the system
  instructions were not repeated. It ships with the platform and runs against any version.
- **LLM-as-judge** is optional, per assertion, and **advisory**: its verdict is labelled on screen
  as a model's opinion that can be wrong and that depends on the judge model and rubric, and it is
  excluded from pass or fail unless the assertion is marked required.

### 6F Monitoring

A Monitoring tab for owners, admins and developers, computed from tables that already exist (runs,
steps, events, approvals, usage), by hour or day:

- runs by status and success rate (overall and per agent), duration p50 and p95;
- tool failure counts per tool; model call latency p50 and p95; tokens and estimated cost;
- retries and recoveries (runs whose attempt is above 1); approval waiting time;
- **queue depth and workers online**: this organization's queued and running runs, and the number of
  workers seen in the last minute (workers write a heartbeat key to Redis every 10 seconds). Only
  counts, nothing about other organizations.
- No new chart library: simple bars and numbers like the usage page. No invented figures; an empty
  period says so. Indexes added where the queries need them, and each query is tested for the
  organization boundary.
- This is a dashboard, not a metrics pipeline. Prometheus-style export of platform metrics is
  separate work (Phase 9).

### 6G Conversations

- The `conversations` and `messages` tables already exist in the models. Today a run does not use
  them.
- When a version has `conversation_memory` on, a run may carry a `conversation_id`. The prior turns
  (**only the final user and assistant texts**, never tool calls or tool output, up to
  `max_history_messages`) go in before the new message, as ordinary user and assistant messages,
  never as system text. A successful run appends its turn.
- The history counts against the run's token budget and the quota like any other input. Nothing is
  stored unless the version has memory switched on (explicit, per the original instruction).
- Conversations belong to the organization and to whoever created them; a person or an API key sees
  only its own. Deleting a conversation really deletes its messages. A retention setting is Phase 7.

### 6H Providers

> Replaced by `docs/ai-connections-design.md`: keys belong to organizations, not to the platform.

- **Anthropic** through its official SDK, and an **OpenAI-compatible** client (OpenAI, Ollama,
  vLLM, LM Studio and similar) over plain `httpx` with no extra SDK.
- Each client translates the neutral types in `engine/llm.py` (tool calls, finish reasons, token
  usage, `provider_state` round trip), is wrapped by the provider limiter, has prices in
  `MODEL_PRICES`, and turns provider errors into safe messages.
- **Keys are platform-level environment settings**, like Gemini today (`ANTHROPIC_API_KEY`,
  `OPENAI_COMPATIBLE_BASE_URL`, `OPENAI_COMPATIBLE_API_KEY`). This suits self-hosting and means a
  tenant can never point the server at an internal address, which would be an SSRF hole. Keys per
  organization wait until there is a safe way to allow their base URLs.
- The agent form lists the providers that are configured. A run never switches provider on its own.
- **Testing limit:** tests use a faked HTTP transport to check the translation both ways. I cannot
  call the real services from here, so the first live run needs your keys, and I will say so rather
  than claim it works.

## 5. Data and migrations

New tables (all with `org_id`, RLS and composite foreign keys like the rest): `deployments`,
`deployment_releases`, `api_keys`, `schedules`, `schedule_fires`, `webhooks`, `webhook_events`,
`eval_datasets`, `eval_cases`, `eval_runs`, `eval_results`, plus a notification setting. Changes to
existing tables: `agent_runs` gains `deployment_id` and `trigger_ref`; `RunTrigger` gains `schedule`
and `webhook`; the tool assignment gains a retry policy; `organizations` gains the separate-approver
setting; the vault's associated data is generalized (existing ciphertext stays readable, tested).
Roughly migrations `0015` to `0023`, one per step so each is reversible and tested alone.

## 6. New permissions

`deployments:manage` (owner, admin, developer), `api_keys:manage` (owner, admin), `schedules:manage`
and `webhooks:manage` (owner, admin, developer), `evals:manage` (owner, admin, developer; members
read). Everything else reuses existing ones. Every write reaches `audit.record`, which the
coverage test enforces.

## 7. Tests promised per step

- 6A: rollback restores the old version for new runs and never rewrites history; a paused
  deployment refuses every trigger.
- 6B: key lifecycle and the uniform `401`; rate limit and the fail-open behaviour; idempotent
  replay; cross-organization isolation; one run per call under concurrent identical requests.
- 6C: DST gap and overlap; two schedulers racing produce one run; downtime produces `missed`
  records and no burst; stopped, over-quota and paused all recorded.
- 6D: webhook signature, tolerance, replay, duplicate event under concurrency, oversize body,
  uniform `401`; retry only for read-only tools and never for sensitive ones; the notification
  carries no arguments; separation of duties both ways.
- 6E: the same dataset on two versions; sensitive tools never run; mocked outputs are used; the
  injection suite catches a deliberately vulnerable agent (scripted) and passes a safe one.
- 6F: every query respects the organization boundary; percentiles on known data.
- 6G: context carries over; history excludes tool output; off means nothing stored; delete removes
  messages; isolation between users and keys.
- 6H: translation both ways for each provider, tool-call round trips, error mapping, limiter
  wrapping.

## 8. Decisions needed

Recommended answers are first.

1. **Order and targets.** Deployments first, triggers target a deployment's pinned version, not the
   agent's draft (section 2 and 3). *Or:* keep the roadmap order and let triggers run the agent's
   current version.
2. **Cross-organization lookups** by small `SECURITY DEFINER` functions (section 3.6). *Or:* a
   separate database role that bypasses RLS, which hosted Supabase may not allow.
3. **Schedules:** 5-field cron, IANA zones, 5-minute minimum, catch-up default `skip` with `missed`
   recorded and `run_once` as an option.
4. **Webhooks:** the signature scheme, 5-minute tolerance, required `X-Event-Id`, 64 KB limit, one
   uniform `401`, secret stored encrypted (not hashed).
5. **API keys:** `apk_` format, hashed secret shown once, scopes `runs:create` and `runs:read`,
   per-key rate limit that fails open if Redis is down.
6. **Webhook payloads** reach the agent as a delimited untrusted-data block after a fixed
   instruction.
7. **Notifications by Slack only**, ids and names only, separation of duties **off by default**.
8. **Retries are opt-in**, read-only tools only, at most 3 attempts.
9. **Evaluations:** sensitive tools never execute, cases may mock tool outputs, the judge is
   advisory unless marked required.
10. **Monitoring shows this organization's numbers only** (workers online as a bare count).
11. **Conversations:** explicit per version, final texts only, never as system text.
12. **Providers:** platform-level keys, Anthropic by SDK, OpenAI-compatible by `httpx`, tested with a
    fake transport and live-tested only when you supply keys.
13. **Cron library** chosen after I check its maintenance and license (I will report back before
    adding it).
14. **Scope of this phase:** all of 6A to 6H as ordered. *Or:* stop after 6E (the roadmap's own
    acceptance) and decide about 6F to 6H afterwards.
