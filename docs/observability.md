# Observability: errors, traces and the audit log

Three separate things, for three separate questions.

| Question | Where to look |
| --- | --- |
| Who changed what in my organization? | The **Activity** page, which reads the audit log (always on, in the database; see `docs/activity.md`). |
| Why did the platform fail? | **Sentry** errors, when `SENTRY_DSN` is set. |
| Where did the time go in a run? | **Traces** (OpenTelemetry), when an endpoint is set. |

All of it is **off or harmless by default**: with nothing configured, the platform behaves exactly as
before, and tracing costs nothing.

## The rule: nothing a person typed ever leaves the platform

Error reports and traces carry **ids, names, counts and statuses**. They never carry request or
response bodies, cookies, headers, query strings, who the user is, the values of local variables,
prompts, messages, tool arguments or tool output, or anything else a person or a model wrote.

This is enforced in two layers, because a policy that rests on one setting is one library upgrade
from a leak. (That is not hypothetical: version 3 of Sentry's Python SDK changed its defaults from
"collect little" to "collect nearly everything", and removed the old `send_default_pii` switch.)

1. **The SDK is told to collect nothing**, category by category (`DATA_COLLECTION` in
   `app/core/observability.py`): user info, cookies, headers, request bodies, URL query strings,
   AI inputs and outputs, database query data, queue arguments, and local variables are all off.
2. **Everything is scrubbed again before it leaves** (`scrub_event`, `scrub_breadcrumb`): the request
   is cut down to its method and path, the user to an id, stack frames lose their variables, URLs
   lose credentials, query strings and fragments, fields named like a secret are redacted, and
   anything *shaped* like a credential (Google API keys, Slack tokens, bearer tokens, JWTs, `sk-`
   keys) is masked wherever it appears, including inside exception messages.

**Tests enforce it.** `tests/test_observability.py` sends a real request and real log lines through
the real SDK after planting secrets in the body, headers, cookies, query string, local variables and
log fields, and fails if any of them appears in the captured report. Removing the policy makes those
tests fail (checked by hand when it was written: a secret leaked even through stack-frame variables).

**Traces follow the same rule by construction.** Spans (`app/core/tracing.py`) are created in three
places only: `run.execute`, `llm.call` and `tool.call`. They carry run, organization, agent and call
ids, the model name, token counts, the tool key, the outcome, and the attempt. A span that fails is
marked failed **without a description**, because OpenTelemetry would otherwise copy the exception
message into it (a test caught exactly that). `tests/integration/test_engine_tracing.py` runs a real
agent and fails if a message, an answer, a tool's arguments or its result appears on any span.

## Errors (Sentry)

Set `SENTRY_DSN` in your own `.env` (never commit it) to report unhandled errors in the API, the
workers and the scheduler. Error-level log lines are reported too, **by event name only**
(`engine.run_crashed`), not with the other fields of the line: our logs do not go through Python's
`logging` module, so `report_errors` in the logging pipeline forwards them. Events carry the
environment, `SENTRY_RELEASE` (set it to the git SHA of the deploy), and the service
(`agent-platform-api`, `-worker`, `-scheduler`).

To check a new DSN end to end:

```powershell
docker compose exec api python -m app.core.observability
```

It sends one event, "agent-platform test event", which contains nothing from the platform. Look for
it in the Sentry project.

## Traces (OpenTelemetry)

OpenTelemetry is the one tracing system. Turn it on by setting either or both:

- `OTEL_EXPORTER_OTLP_ENDPOINT`: an OTLP/HTTP endpoint. For a local viewer:
  `docker compose --profile observability up -d`, put
  `OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318` in `.env`, restart `api` and `worker`, and open
  <http://localhost:16686>. Jaeger keeps traces in memory only, and listens on this machine only.
- `SENTRY_TRACES_ENABLED=true` (with a DSN): Sentry's SDK adds its own exporter to the same tracer
  provider and links errors to their traces. Tracing is off in Sentry unless you ask, because it is
  far more data than errors.

`OTEL_TRACES_SAMPLE_RATIO` (default 1) keeps that share of traces.

What gets traced: every API request (except health probes and the event stream, which lasts
minutes), every database call, every outbound HTTP call (with the URL cut down to host and path),
every Celery task, and the three engine spans above. The trace context is carried from the API
request into the Celery task, so one run is one trace from "start run" to "finished". Log lines
written inside a span carry its `trace_id` and `span_id`, so a log line leads to its trace.

## Audit coverage

`tests/test_audit_coverage.py` reads the code. For every write endpoint (POST, PUT, PATCH, DELETE) it
follows the service functions the endpoint calls, through any number of further calls, looking for
`audit.record`. A new endpoint that changes data without an audit entry fails the test, as does a
service function that commits without one. The only exemption is a person's own account being
created on first sign-in, which has no organization yet to belong to. When this check was added,
every one of the 25 existing write endpoints already audited.

## Limits

- Sentry and Jaeger are not reachable from where this was developed, so **delivery to a real Sentry
  project and to Jaeger is verified by the steps above, not by the tests**. The tests prove what the
  SDKs are given and would send.
- Celery workers must use the default (prefork) pool for task tracing; each worker process sets up
  its own reporting and tracing.
- There are no metrics yet (queue depth, worker status); that is Phase 12.
