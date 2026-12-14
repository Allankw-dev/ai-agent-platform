# The agent engine and runs

A **run** is one execution of an agent's current version against one message. The API queues it,
a Celery worker executes it, and every step is recorded as it happens.

```
POST /organizations/{org}/agents/{agent}/runs   -> run (status queued), handed to Celery
worker: agents.execute_run(run_id, org_id)
  claim (queued -> running) -> load version + tools -> loop -> close (succeeded | failed)
```

## The loop (`app/engine/graph.py`, LangGraph)

1. **call_model**: checks limits first, then asks the provider for the next move.
2. If the model asked for tools, **run_tools** executes them one at a time, feeds the results back,
   and returns to step 1. Otherwise the reply is the run's output.

Every model call and tool call is a row in `run_steps` (type, status, input, output, error,
tokens), written and committed as it happens, so a run can be watched live. Each model call also
adds a `usage_records` row and updates the run's token and cost totals.

## What is checked before a tool runs

Model-chosen tool calls are never trusted. In order, a call is turned into an error result for the
model (never an action) if:

1. the tool is not one this agent version was given (including names the model invented);
2. there is no handler for it yet;
3. the arguments do not match the tool's JSON schema (`jsonschema`);
4. the handler runs longer than the tool's timeout, or raises. The model and the user only see a
   generic message; details go to the logs.

Only after checks 1 to 3 pass does the engine consider approval: a tool that needs a person's
approval (sensitive tools always do) **pauses the run** instead of running. See `docs/approvals.md`.

## Limits

An agent version has `max_iterations`, `max_tool_calls`, `timeout_seconds`, `max_total_tokens` and
an optional `cost_budget_usd`, each capped by the platform ceilings (`AGENT_*_CEILING`). The
ceilings are applied again when a run starts, so lowering one also constrains older versions. These
are limits of one run; limits of a whole organization are in "Organization limits and quotas" below.

- Iterations, tokens and cost are checked **before each model call**, so a run can overshoot a
  token or cost limit by at most one call.
- **Tool calls** (`max_tool_calls`, default 20, ceiling 100) are counted when each call starts, and
  every attempt counts, failed ones too. A reply that asks for more calls than remain runs the ones
  that fit and then stops. A call that waited for approval counts once, not again when it resumes.
  The count is saved in checkpoints (older checkpoints without it read as 0). Versions saved before
  this limit existed read the default.
- After a tool's arguments pass its schema, an optional per-tool *preparer* turns them into their final
  form (for Slack, the message text made inert) before the tool runs; see `docs/slack-tool.md`.
- **Pause and resume.** When an action needs approval the graph ends early; the executor saves the
  loop's state as a checkpoint on the run and sets it `awaiting_approval`. `resume_run` (Celery task
  `agents.resume_run`) claims the run once the approval is decided, restarts the graph at the tools
  node with the decision, and continues. Repeated or late resume tasks are harmless. The time limit
  and orphan check count from the last resume.
- Each tool call gets a context with the run's ids, how to reach the organization's integrations
  (`integrations`) and the settings of that agent's grant of the tool (`tool_config`).
- The timeout wraps the whole run, including a model call that hangs. A run that fails mid-step (the
  time limit, a crash, an interrupted redelivery) also closes that step as failed, so no step is
  left showing "running" on a finished run.
- Cancelling a run (`POST .../runs/{id}/cancel`) is noticed before the next model call.

A run that stops on a limit is `failed` with a message saying which limit, and keeps the last text
the model produced in `output`.

## Cost estimates

Token counts come from the provider (for Gemini, thinking tokens count as output, as they are
billed). Dollar costs are **estimates** from the `MODEL_PRICES` setting. There is no built-in
price list because prices and model names change often. Example (replace each `<USD>` with the price per
million tokens from the provider's pricing page):

```
MODEL_PRICES={"gemini-3.5-flash": {"input_per_mtok": "<USD>", "output_per_mtok": "<USD>"}}
```

A model with no price adds nothing to the dollar totals, so the run page says "Not estimated" and the
Usage page "Not known" (or "At least $x" when only some models have a price; `unpriced_tokens` in the
usage API says how many tokens were left out). An agent that has a `cost_budget_usd` is **refused** (the run
fails immediately) for a model with no price, rather than silently never hitting its budget.

## Providers

`app/engine/llm.py` defines the neutral message format and the `LLMClient` interface. Two clients
exist: Gemini's (`app/engine/gemini.py`), and one for every service that offers the Chat Completions
format (`app/engine/chat_completions.py`): OpenRouter, Groq, Mistral, DeepSeek, or any other by
address. Both call out through `app/engine/provider_http.py`, which holds the rules they share: the
key only goes to the configured address, redirects are not followed, 429 and 5xx are retried briefly,
replies are read up to 20 MB, and a provider's own error text is never repeated. Adding a provider means writing one client,
registering it in `provider_client` and giving it a kind in `AI_CONNECTIONS`; the engine does not
change.

### Whose key a run uses

Each agent version says whose AI account it runs on:

- **The organization's own** (`agent_versions.uses_connection`, `connection_id`): an integration of an
  AI kind, whose secret is the key. `app/engine/connections.py` opens it when the run starts.
- **The platform's** (`GEMINI_API_KEY`): only where `SHARE_PLATFORM_AI_KEY` allows it. Unset means yes
  in development and **no in production**.

A run never moves from one to the other. A connection that is disabled, deleted, without a key or
refused by the provider makes the run fail and say so, even when the platform has a usable key.
Deleting a connection clears only `connection_id`; `uses_connection` stays true, and a database check
and the copy-agent code keep such a version from turning into one that uses the platform's key.

`GET /organizations/{org}/integrations/{id}/models` tests a connection by listing the models its key
can use, which generates no text. `GET /organizations/{org}/ai-status` says whether the organization
can run agents at all. Google answers a wrong key with HTTP 400 and the reason `API_KEY_INVALID`, not
with 401.

Chat Completions notes:

- What differs between services is one `Service` entry each. DeepSeek needs the model's
  `reasoning_content` back on the next request; Groq refuses unknown message fields, so only the fields a
  service is known to read are sent.
- OpenRouter's model list is public, so a connection test asks `/key` first.
- A service that does not count tokens gets an estimate (4 characters a token), so that token budgets
  and quotas still work.
- **Custom addresses** may only be https on port 443, and must resolve to public addresses: the check
  is the HTTP tool's (`app/tools/netsafety.py`), made on the address really connected to. A model on
  your own network, such as Ollama, can therefore not be used yet.

Gemini notes:

- Each assistant turn's raw `parts` are stored as `provider_state` and sent back unchanged.
  Gemini 3 and newer reject tool-calling history without the "thought signatures" they issued.
- Tool schemas are reduced to the OpenAPI subset Gemini accepts; stricter keywords such as
  `additionalProperties` are still enforced by our own validation.
- 429 and 5xx responses are retried twice (2 s, then 6 s). The **free tier has strict per-minute
  limits**; a run that hits them fails with a clear message. Free-tier prompts may be used by
  Google to improve its products (`GEMINI_TIER=free`): use fake or public data only.

## In the app

- **Guided setup:** until an agent has answered once, the Overview shows three steps: connect an AI
  account, pick a starter agent, try it. `GET /organizations/{org}/setup` (any member) works the
  progress out from what exists; nothing is stored.
- **Try an agent:** the agent's page has a "Try it" box (owners, admins and developers). The answer
  appears on the same page, and so does any approval, with the same rules and the same second question
  as the approval's own page. The address then carries `?run=`, so a reload shows the run again.
  Each attempt carries an `Idempotency-Key`, so a double click
  or a retry of the same message never starts two runs; editing the message makes a new key.
  Draft and active agents can run; a disabled agent says so instead of showing the box.
- **Run page** (`/orgs/{org}/runs/{id}`): the message, the answer or the error, tokens, an
  estimated cost, time taken, and a step-by-step timeline (every model call and tool call with
  its input, output and failure). It refreshes itself every 2 seconds until the run finishes.
  Managers can **Cancel** a running run or **Run again** a finished one.
- **Runs tab** (`/orgs/{org}/runs`): all runs, newest first, filterable by agent and status. It
  refreshes every 5 seconds while any listed run is still going.
- **Cost:** shown as "Not estimated" when tokens were used but the server has no price for the
  model (see Cost estimates), never as a misleading $0.
- **Roles:** everyone can open runs; only owners, admins and developers can start or cancel them.

## Troubleshooting model calls

A failed model call shows its reason in the run's `error` field and on the failed step:

| Message | Meaning | What to do |
| --- | --- | --- |
| `The model 'x' is overloaded right now (HTTP 503)` | Google has no capacity for that model. Common on free tiers, and it can take about a minute to say so. | **Try another model** on the run page, or try again later. |
| `The model 'x' did not answer within N seconds` | The model was too slow (`LLM_TIMEOUT_SECONDS`, default 60). | Same as above. |
| `The AI provider could not be reached` | The container cannot connect (network, proxy, VPN). | Check Docker's network access. |
| `... rate limiting requests` | Free-tier per-minute limit (HTTP 429). | Wait a minute. |
| `... rejected the key saved for “x”` | The provider does not accept the key of that AI connection. | Replace it in the **Connections** page and press Test. |
| `Connect an AI provider to run agents` | The agent has no AI connection, and this server shares no key. | Connect one in the **Connections** page, then choose it in the agent. |
| `The AI connection “x” is disabled`, `... has no key saved`, `... was deleted` | The run never falls back to another key. | Fix the connection, or choose another in the agent. |
| `... does not know the model 'x'` | The name does not exist for your key. | Run `.\scripts\check-gemini-models.ps1`. |

An overloaded or slow model is not retried when its failure already took more than 15 seconds,
because retrying would only use up the run's time limit.

Those two failures also set `error_code` to `model_overloaded` on the run (empty for every other
failure). The run page then offers **Try another model**: it saves the agent as a new version with the
model you pick and sends the same message again. Nothing changes until the button is pressed. It is
not offered for a deployment's run (a deployment keeps its pinned version), nor when the agent has
changed since the run.

`GET .../runs/{id}` also carries `may_have_acted`: the run started an approved action of a sensitive
tool. **Run again** and **Try another model** then ask first, because the action could happen twice.

## Organization limits and quotas

A whole organization is also bounded (Phase 5B), so many runs at once, or a loop of runs started by
a script, cannot spend without limit. Owners and admins set the limits on the **Usage** tab
(`GET`/`PUT`/`DELETE /organizations/{org}/limits`); until they do, the platform defaults apply
(`ORG_DEFAULT_MAX_CONCURRENT_RUNS` 5, `ORG_DEFAULT_DAILY_TOKEN_QUOTA` 500,000,
`ORG_DEFAULT_DAILY_COST_QUOTA_USD` none).

| Limit | What it counts |
| --- | --- |
| Runs at once | Runs `queued` or `running`. A run waiting for a person holds no worker, so it does not count. |
| Tokens per day | Tokens used since midnight UTC, plus what open runs may still use. |
| Cost per day (optional) | The same, in estimated US dollars. |

**Reservation.** When a run is created it reserves its token limit (and its cost budget) in the same
transaction that inserts it, under a per-organization lock (`pg_advisory_xact_lock`), so twelve
requests arriving together against a limit of five let exactly five in. The reservation lives on the
run (`reserved_tokens`, `reserved_cost_usd`) and counts only while the run is open. There is no
"settle" step to forget: a run that succeeds, fails, is cancelled, expires or is cleaned up as an
orphan stops being open, and its reservation stops counting. While a run is open it holds its
reservation minus what it has already spent (spending is counted in the day's usage already, so
counting it again would make every long run look twice as expensive).

A refused start creates nothing and says why, in plain words:

| Status and code | Meaning |
| --- | --- |
| `429 concurrency_limit_reached` | Too many runs are queued or running. |
| `429 daily_quota_reached` | Used plus held plus this run would pass the daily quota. `Retry-After` is the seconds until midnight UTC. |
| `409 run_exceeds_daily_quota` | This agent's budget alone is bigger than the whole daily quota; waiting would not help. |
| `409 cost_quota_needs_price` | A cost quota is set but the agent has no cost budget and its model has no price in `MODEL_PRICES`, so its cost cannot be limited. |

Without a cost budget, a run reserves the worst case: its token limit at the model's dearest rate. A
repeated request with the same `Idempotency-Key` returns the original run before any of this is
checked, so a retry is never refused for a run that already exists.

`GET /organizations/{org}/usage?days=30` returns today against the quota, a series for the last
`days` days (empty days included), and the heaviest agents. Usage is the sum of `usage_records`,
which are written from real model responses.

**Provider limits.** Model providers' own quotas (Gemini's free tier especially) are small and
shared by every worker, so each model call first takes a slot from a limiter kept in Redis
(`app/engine/provider_limiter.py`): at most `PROVIDER_MAX_CONCURRENT_CALLS` calls in flight per
provider (default `{"gemini": 4}`) and optionally `PROVIDER_CALLS_PER_MINUTE`. A slot is a lease that
expires by itself, so a worker that dies mid-call cannot hold it forever. A call that finds the
provider full waits up to `PROVIDER_WAIT_SECONDS` (30; the wait counts against the run's time limit)
and then fails with "the provider is busy"; a slot is held through the Gemini client's own retries.
An organization's own AI connection is counted apart from the platform's key and from everybody
else's. If Redis cannot be reached the call goes ahead and a warning is logged: the limiter protects the
provider's quota, it is not a security control.

## Crash recovery and idempotency

If a worker dies mid-run (the container is killed, the machine sleeps, a deploy replaces it), the
run is **taken over and finished by another worker** instead of being lost. The rule behind
everything below: **no action is ever carried out twice.**

**Progress.** The loop saves its state on the run (`agent_runs.checkpoint`, `kind: "progress"`)
before the first model call, together with the usage of every model call, and after every tool call.
It is the same JSON as an approval checkpoint. A finished run keeps none.

**Heartbeat and attempts.** The worker holding a run writes `heartbeat_at` every
`RUN_HEARTBEAT_SECONDS` (15) and lists the run in a Redis set `runs:active`. `agent_runs.attempt`
starts at 1. Every write the worker makes (steps, usage, progress, approvals, closing the run) is
conditional on its own attempt number, so **a worker that was merely stalled stops at its next write
once another has taken over** ("fencing"; it also stops at its next model call). The database is the
authority; Redis only lets the scheduler *find* candidates, because Row Level Security stops any
query from looking across organizations.

**Taking over (`engine/recovery.py`).** The `scheduler` service (`celery beat`) runs
`agents.recover_stale_runs` every `RUN_RECOVERY_INTERVAL_SECONDS` (30). For each run listed as
active it asks the database, inside that organization and under a lock on the run row, whether the
heartbeat is older than `RUN_STALE_SECONDS` (60). A stale run is:

| State when the worker died | What recovery does |
| --- | --- |
| a model call in flight | The call is closed as interrupted and asked again from the saved state. |
| a tool call in flight that needed no approval | Closed as interrupted and run again. Tools that need no approval must be **read-only** (see `CLAUDE.md`). |
| a tool call that had **finished** | Never run again: the next worker answers from the step's recorded result. |
| waiting for approval, but not yet parked | Parked again on the same approval. A person is asked once. |
| an **approved action that had started** | Never retried. The run ends saying it is unknown whether it happened. |
| nothing saved to continue from, or a format it cannot read | Ended with a plain message. |
| already recovered `RUN_MAX_ATTEMPTS` (3) times | Ended, so a run that keeps killing its worker cannot loop forever. |

A taken-over run is set back to `queued` with `attempt` + 1 and a `run.recovered` event (and an audit
entry), and handed to a worker like any queued run. A task delivered twice for a running run runs
the same decision, so two schedulers, a redelivery and a person reloading the page can never take
the same run twice: only one gets the row lock first, and the others find it no longer running.
Each attempt has the agent's full time limit; the usage of earlier attempts counts toward its token
and cost limits.

**Calls are idempotent.** Each tool call of each model reply has a key (`run_steps.call_key`, such
as `2.0`: the first call of the second reply), saved with the call and **unique per run in the
database**. Starting a call that already has a step returns that step instead, and the engine acts
on its state: replay a recorded result, park on its pending approval, or stop (a call another
worker has running). That makes "start this call at most once" true however many workers or
deliveries reach it, not just in the happy path.

**Idempotency keys for outside services.** A tool receives `ToolContext.idempotency_key`, derived
from the run and the call (never the attempt), so it is the same on a repeat. `http.request` sends
it as an `Idempotency-Key` header on POST, PUT, PATCH and DELETE (agents cannot set that header
themselves). Services that honour it, such as most payment APIs, recognise a repeated call. The
platform still does not repeat an approved action that had started: the key is a second line of
defence, and the way a later phase can allow retrying where a service guarantees it.

**Trying a read-only tool again.** A tool that needs no approval can be given 2 or 3 attempts per
call (`agent_tools.max_attempts`, default 1, set on the agent's form). Only temporary failures are
tried again: a time-out, a lost connection, and for `http.get` a 429 or 5xx answer. A tool says so
by raising `TransientToolError`; a plain `ToolError` or a crash is never repeated.

- The wait is about 1 second, then about 2, varied at random. A `Retry-After` of up to 10 seconds is
  respected; if the server asks for longer, its answer goes to the model without another try.
- All attempts belong to one step (`run_steps.attempts`) and count as one tool call. Waiting counts
  toward the run's time limit. A run cancelled in between does not try again.
- **A tool that needs approval is never tried again.** Saving refuses it (`tool_cannot_retry`), the
  database has a check for it (`retry_only_without_approval`), and the engine ignores the setting.

**Known limits.** A model call that was in flight when its worker died is paid for by the provider
but not recorded, so a recovered run can cost up to one call more than shown. Recovery needs
`celery beat` (the `scheduler` service) and Redis for *finding* runs quickly; without them runs are
still ended, more slowly, by the backstop above. A Slack message or HTTP write that had started when
its worker died can never be proven to have happened or not, which is why such a run ends with that
statement instead of guessing.

## Run events and streaming

Besides its steps, every run keeps an append-only **event log** (`run_events`, Phase 5A): a short
record of each change, numbered `seq` 1, 2, 3 ... per run with no gaps.

| Event | When |
| --- | --- |
| `run.queued` | the run was created |
| `run.started` | a worker picked it up |
| `step.started`, `step.finished` | a model call or tool call began or ended (`data`: step id, type, tool key, status) |
| `approval.requested` | a risky action is waiting for a person |
| `run.awaiting_approval` | the run paused and released its worker |
| `approval.decided` | a person approved or rejected, or it expired or was cancelled (`data.decision`) |
| `run.resumed` | a worker carried on after the decision |
| `run.finished` | succeeded or failed (`data.status`) |
| `run.cancelled` | cancelled. Nothing new starts after it. A run that was executing may still log the closing `step.finished` of the model call that was in flight |

Rules the code keeps:

- An event is written **in the same transaction** as the change it describes (`run_events.emit`
  from the repository or recorder that makes the change), so they commit together. A reader that
  sees a finished run is guaranteed to find its last event.
- The number comes from one atomic `UPDATE` of `agent_runs.event_seq`, so two writers (a worker and
  a person cancelling) never take the same number.
- `data` holds ids, statuses and counts **only**. Never tool arguments, tool output or message text:
  an event can never leak what a step handled. Clients fetch details with `GET /runs/{id}`.
- The log is append-only for the application's database role, like the audit log, and has Row Level
  Security like every tenant table.

Reading it:

- `GET /organizations/{org}/runs/{run}/events?after=<seq>&limit=` returns events as JSON (replay).
- `GET /organizations/{org}/runs/{run}/events/stream?after=<seq>` is a server-sent event stream.
  Each frame has `id: <seq>`, `event: <type>` and a JSON `data:` line. Keep-alive comments
  (`: keep-alive`) are sent while nothing happens. The stream ends when the run finishes, and after
  `RUN_STREAM_MAX_SECONDS` (300) otherwise: **reconnect with `after=<last seq seen>`** (or the
  standard `Last-Event-ID` header) and you receive only what you missed. The server looks for new
  events every `RUN_STREAM_POLL_SECONDS` (1) and keeps no database connection between looks.
- Browsers' `EventSource` cannot send an `Authorization` header, so the web app (and anything else)
  reads the stream with `fetch` and the same bearer token as any other call
  (`frontend/src/lib/run-events.ts`). The run page refreshes when an event arrives, checks only
  every 30 seconds while connected, and falls back to checking every 2 seconds if no stream can be
  opened. Try it from PowerShell with `scripts/watch-run.ps1`.

## Emergency stop

Owners and admins can **stop all runs** of an organization (Phase 5E): the **Usage** tab, or
`POST /organizations/{org}/run-controls/stop`. `POST .../run-controls/resume` lets runs start again,
and `GET .../run-controls` says whether they are stopped and by whom (any member may ask; every page
of the organization shows a banner while it is stopped).

Stopping does three things in **one transaction**, under the per-organization run lock that run
creation also takes:

1. marks the organization stopped (`organizations.runs_stopped_at`, `runs_stopped_by_id`);
2. cancels every open run (queued, running or waiting for approval), settling their approvals
   (`cancelled`) and writing each run's `run.cancelled` event, as cancelling one run does;
3. writes the audit entries: `org.runs_stopped` (with the number of runs cancelled), and
   `run.cancelled` and `approval.cancelled` for each, marked `"reason": "emergency_stop"`.

While stopped, creating a run is refused with `409 org_runs_stopped`. Because creation takes the same
lock before it looks at the mark, a run is either created before the stop (and the stop cancels it)
or after (and is refused): nothing slips through between the two. That is why no check is needed in
the worker: a stopped organization has no open runs, so there is nothing to claim, resume or
recover. A task already queued finds its run cancelled and does nothing; an approval cannot be
decided any more (`409 approval_cancelled`), so nothing resumes.

- **Executing runs** are told by their cancellation. The engine looks before every model call and,
  since 5E, before **every tool call** too, so a cancelled run does not go on through the rest of a
  reply's tool calls. (Before, cancelling while the model was answering still started the tool call
  it had asked for.) An action that is already **in flight** (a request or message already sent)
  cannot be recalled: it finishes, and nothing after it starts.
- **Resuming** only lets runs start again. Runs the stop cancelled stay cancelled; there is no undo.
- Stopping and resuming are safe to repeat: a second stop cancels nothing new and keeps the original
  time and person on record.
- Schedules and webhooks (Phase 6) start runs through the same `create_run`, so they are refused
  while stopped without any extra code.
- Disabling an integration already takes effect on the next tool call, because the engine reads it
  when the tool runs, so a single provider can also be switched off instantly.
- The stop is stored on `organizations`, not on `org_limits` as first designed: that table has no
  row until limits are customized, and "reset limits to the platform defaults" deletes it, which
  would have switched the stop off as a side effect. A test covers exactly that.

## Lifecycle and failure handling

- Starting a run is refused up front if it could not reach a model: 503 `ai_not_configured` when the
  agent has no AI connection and the platform shares no key, 409 `ai_connection_unusable` when its
  connection is disabled, deleted or has no key.
- If the hand-off to Celery fails, the run is marked failed and its idempotency key is freed, so
  the caller can retry (503 `queue_unavailable`).
- `Idempotency-Key` header: the same key returns the original run (200) instead of starting
  another. A key belongs to one agent.
- A task is acknowledged late and may be delivered more than once. A finished run is skipped, and a
  queued run is claimed by exactly one delivery. A run found `running` on redelivery is left alone
  if its worker is alive, and taken over if its worker has died (see "Crash recovery" below).
- **Backstop for runs nobody recovered.** Whenever runs are read (the list or a single run), any run
  that has been "running" longer than the longest allowed run plus a 3 minute margin
  (`AGENT_TIMEOUT_CEILING_SECONDS` + 180 s) is marked failed, and its unfinished steps with it. This
  matters only when the scheduler is not running. A run still inside its time limit is never touched,
  and neither is a **queued** run: its task is still in the queue and will run when a worker
  returns. The run page says so when a queued run has waited over a minute.
- **Restarts.** The compose services use `restart: unless-stopped`, so Docker brings the worker
  (and everything else) back after an engine restart. A stopped worker with queued tasks was the
  cause of a run stuck on "queued" during development.
- A worker acts for an organization, not a user: it sets only `app.org_id`, so Row Level Security
  still isolates tenants. Asking for a run with the wrong organization finds nothing.

## Not yet

- Conversation memory: `memory_config` is stored on versions but runs are single-turn.
- Streaming of the model's text as it is written, retries of failed runs.
