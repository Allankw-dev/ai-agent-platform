# CLAUDE.md: project guide

## What this is
**Ackgate** ("AI agents that ask before they act"): a multi-tenant AI agent automation SaaS. Agents run on an LLM provider with tool use (Gemini first, provider-agnostic
engine), orchestrated by LangGraph, executed by Celery workers, stored in Postgres (Supabase). See `docs/architecture.md`
and `docs/er-diagram.md`.

## Roadmap
What to build next, and why, is in `docs/product-plan.md` (approved): its build order comes first.
The plan for everything after Phase 4 is in `docs/MASTER_BUILD_INSTRUCTION.md` (revised). Follow its
phase order and engineering rules. Where it and this file disagree, ask.

## Key decisions
- Auth: Supabase Auth. FastAPI only verifies JWTs and maps them to local users.
- Isolation, two layers: every query is scoped by `org_id` in the app, and Postgres Row Level
  Security enforces it (`SET LOCAL app.org_id` per transaction, non-superuser runtime role
  `agent_app`). Child tables reference parents by `(id, org_id)` so cross-tenant links are
  impossible at the database level.
- Approvals: persist run state, release the worker, resume via a new Celery task.
- MVP = Phases 1-4. Do not start a later phase before the current one is tested.
- Develop in Linux/WSL2 or Docker. Docker Compose runs the stack.

## Commands
All checks on this computer: `.\scripts\check.ps1` (`-Quick` skips the slow ones, `-E2E` adds the
browser tests). GitHub Actions runs most of them on every pull request.

Backups: `.\scripts\backup.ps1 -Setup` (once: saves the passwords, encrypted by Windows, and backs up every
day), no option (back up now), `-Drill` (prove it restores), `-Restore` (into a new database). See
`docs/backups.md`. Tests: `bash infrastructure/backup/test.sh` (also in CI), `scripts/backup.tests.ps1`.

Stack: `cp .env.example .env` then `docker compose up --build` (API :8000, web :3000; both changeable with `API_PORT` / `WEB_PORT` in `.env`).

Self-hosted edition: `infrastructure/self-host/` (the whole product with its own sign-in server; guide in
`docs/self-hosting.md`). `python infrastructure/self-host/test.py` installs it, uses it, loses it and restores it
(also in CI). A new setting the server needs goes in its `compose.yml` too.

Backend (in `backend/`, Python 3.12 pinned, managed by uv):
- `uv sync`, `uv run ruff check .`, `uv run ruff format .`, `uv run mypy app tests`
- `docker compose exec api alembic upgrade head`, `alembic check` (models vs migrations)
- `docker compose exec api pytest` (database tests need Postgres; CI sets `REQUIRE_DB=1`)
- New migration: `docker compose exec api alembic revision --autogenerate -m "message"`, then
  review the file by hand (autogenerate misses things such as circular foreign keys).

Frontend (in `frontend/`, Node 22, Next.js 16 with Cache Components enabled):
- `npm run dev | lint | typecheck | format:check | test | build | test:e2e`
- The browser calls the API at `NEXT_PUBLIC_API_URL` (default http://localhost:8000).
- Sign-in uses Supabase from the browser (`NEXT_PUBLIC_SUPABASE_URL` and the publishable key);
  see `docs/auth.md`. Pages under `src/app/(app)` require sign-in; `(marketing)` and `(auth)` do not.
- Components that read the URL (`useSearchParams`, `usePathname`) need a `<Suspense>` boundary
  (Cache Components); `next build` fails otherwise.

## Conventions
- The product is **Ackgate** everywhere people see a name. The database `agentplatform`, the Sentry service
  names and the `agent-platform/run/...` string in `engine/graph.py` keep the old name on purpose: the
  first holds existing data, the last feeds idempotency keys.
- Python 3.12, Ruff, strict mypy, pytest. TypeScript strict, ESLint, Prettier, Vitest, Playwright.
- No logic in `main.py`. Routers -> services -> repositories.
- Never trust model-generated tool arguments; validate against the tool schema.
- No secrets in code. Config via environment only. Never commit `.env`.
- Stored secrets (integration credentials) are write-only: only `app/services/credentials.py`
  decrypts them, no response, log, audit entry or run step may contain one, and tool output goes
  through `redact_secret` first (see `docs/credentials.md`; tests enforce the structure).
- Tenant data is only touched through a session that called `use_tenant(...)` (see
  `docs/tenancy.md`). Never connect as the owner/superuser for request handling.
- Every tenant table has `org_id`. Every change to a model needs a migration (CI enforces it).
- Anything that grants access because of someone's email address must use `ConfirmedUser`, not
  `CurrentUser` (the token's email claim does not prove the address was confirmed).
- Every change to a run's state (started, finished, cancelled, paused, resumed, a step, an approval)
  writes a run event in the same transaction through `run_events.emit`. Event `data` holds ids and
  statuses only, never tool arguments, tool output or message text (see `docs/engine.md`).
- A run reserves its share of the organization's quota in `create_run` (`quota_service.reserve_for_run`),
  in the same transaction that inserts it, under the per-organization lock. Never count runs or
  tokens in memory, and never add a separate "settle" step: reservations live on `agent_runs` and
  count only while the run is open (see `docs/engine.md`, "Organization limits and quotas").
- **Nothing a person typed may reach Sentry or a trace.** Spans (`core/tracing.span`) carry ids,
  names, counts and statuses only; never put a message, prompt, tool argument or output on one.
  `DATA_COLLECTION` in `core/observability.py` switches every Sentry data category off: do not loosen
  it, and re-read the SDK's defaults when upgrading it (version 3 changed them to collect nearly
  everything). `tests/test_observability.py` plants secrets and fails if any gets out.
- The Activity page shows chosen fields of the audit log (`services/activity.py`): never pass an entry's
  `details`, an email address or an IP address through. A new audit action needs a sentence there (see
  `docs/activity.md`; a test fails without one).
- Every request passes `core/http_guard.py` (size limit, browser headers) and every signed-in one is counted
  per person (`get_limited_claims`); web pages get the policy in `lib/security-headers.ts`. A new place the
  browser must talk to goes in that policy, or the browser tests fail. See `docs/security.md`.
- Every write endpoint must reach `audit.record` (`tests/test_audit_coverage.py` enforces it).
- Tools that need no approval must be **read-only**: crash recovery runs an interrupted one again.
  Anything that changes something outside must need approval (be `is_sensitive`), so it is never
  retried. Every tool call has a call key (`run_steps.call_key`, unique per run); a tool that talks
  to another service passes `ToolContext.idempotency_key` on so a repeat can be recognised.
- A failed tool call is tried again only if the tool raised `TransientToolError` (or timed out), needs no
  approval, and its agent allows it (`max_attempts`). Raise it only for failures that can pass by
  themselves. Never widen this to tools that need approval: a database check refuses it too.
- Every write a worker makes goes through `RunRecorder`, which checks the worker's attempt number
  first (`RunSuperseded` means another worker took the run over: stop quietly, write nothing).
  Never write to a running run from the engine by another path.
- A run uses exactly the AI account its version names (`uses_connection`, `connection_id`, or the
  platform's key where `SHARE_PLATFORM_AI_KEY` allows it) and **never falls back to another key**. Only
  `engine/connections.py` opens an AI connection. See `docs/ai-connections-design.md`.
- A model call goes through the provider limiter (`limited` in `engine/llm.py` wraps the client); a new
  provider's client must be wrapped the same way.
- Delivering changes as zips: a zip cannot delete files, so list deleted or moved files explicitly.
- People read **Connections**; the code, the API and page addresses keep `integration` on purpose.
- Every organization page must fit a 360 px phone and pass the accessibility scan (WCAG 2.2 AA, both
  themes): add new ones to `PAGES` in `frontend/e2e/org-pages.ts`, which `phone.spec.ts` and
  `accessibility.spec.ts` both use. Nothing in a header may change size as the page wakes up: a tap
  in that moment misses on a slow phone (`smoke.spec.ts` checks the home page).
- No decorative UI: every control must work.
- The look is in `docs/look.md`: colours only through the tokens in `globals.css` (both themes), amber only for
  "waiting for a person", movement only to explain a change, and it stops for people who ask for less.
  This holds on the public pages too: no 3D hero or scroll effects, whatever a global guide asks (the user's
  choice, 2027-01-02: calm pages load fast on slow phones).
- Search and AI search crawlers may read the public pages; AI training crawlers may not (`app/robots.ts`).
- What we say about the product in public follows `docs/MARKETING.md`: change a claim there first, and only to
  something that is true and tested.
- Commit at logical milestones with clear messages.

## Phase status
- [x] Phase 1: Foundation (monorepo, API, worker, Docker, models, Alembic, CI, frontend shell)
- [x] Phase 2: Identity and tenancy: [x] 2A token verification, [x] 2B row level security,
      [x] 2C organizations/roles/invitations, [x] 2D login/register pages and app shell
- [x] Phase 3: Agents and engine: [x] 3A agents and versions, [x] 3B engine (Gemini), [x] 3C runs API,
      [x] 3D frontend (agent screens, run screens)
- [x] Phase 4: Tools and approvals (MVP). Design in `docs/phase4-design.md`, approved (all seven
      decisions accepted as recommended). [x] 4A vault and Integrations tab, [x] 4B HTTP tools,
      [x] 4C Slack, [x] 4D approvals backend, [x] 4E approval screens, [x] 4F acceptance and cleanup
- [ ] Phase 5: Run reliability and quotas. Design in `docs/phase5-design.md`, approved (all eight
      decisions accepted as recommended). [x] 5A run events and streaming (accepted), [x] 5B limits and quotas
      (accepted), [x] 5C crash recovery and idempotency (accepted), [x] 5D observability and audit
      (built, awaiting acceptance),
      [x] 5E emergency stop (built, awaiting acceptance)
- [ ] Phase 6: Deployments, triggers, evaluations and remainders. Design in `docs/phase6-design.md`
      (proposed, built step by step, one pull request each). [x] 6A deployments (built, awaiting
      acceptance), [x] 6B API keys (built, awaiting acceptance), [x] 6C schedules (built, awaiting
      acceptance), [x] 6D webhooks, approval alerts with the separate approver, and retries of
      read-only tools (built, awaiting acceptance),
      [ ] 6E evaluations, [ ] 6F monitoring, [ ] 6G conversations, 6H providers (replaced by
      `docs/ai-connections-design.md`: [x] A own keys with Gemini (built, awaiting acceptance),
      [x] B shared client (built, awaiting acceptance), [ ] C OpenAI, [ ] D Anthropic)
- [ ] First five minutes (step 3 of `docs/product-plan.md`). Design in `docs/first-five-minutes-design.md`,
      approved. [x] A connecting and choosing a model (built, awaiting acceptance), [x] B starter agents,
      guided setup and Try it (built, awaiting acceptance), [x] C Activity (built,
      awaiting acceptance), [x] D grouped menu and phone layout
      (built, awaiting acceptance)
