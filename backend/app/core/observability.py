"""Error reporting (Sentry) and traces (OpenTelemetry), set up so that nothing a person typed ever
leaves the platform.

**What may be reported.** Errors with their stack traces (code, not data), ids, names, counts and
statuses. **Never**: request or response bodies, cookies, headers, query strings, user identity,
the values of local variables, prompts, messages, tool arguments or tool output, or anything else a
person or a model wrote. This is enforced twice, because a data policy that depends on one setting
is one upgrade away from a leak (Sentry's own defaults changed from "collect little" to "collect
nearly everything" in version 3):

1. The SDK is told, category by category, to collect nothing (`DATA_COLLECTION`).
2. Every event and breadcrumb is scrubbed again before it leaves (`scrub_event` and
   `scrub_breadcrumb`), and anything that looks like a credential is masked wherever it appears.

Tests send real requests through the real SDK and fail if a planted secret appears anywhere.

**Traces.** OpenTelemetry is the one tracing system. If an OTLP endpoint is configured, traces go
there (for example a local Jaeger); if Sentry tracing is on, the Sentry SDK adds its own exporter
to the same provider and links errors to traces. If neither is set, no instrumentation is installed
and tracing costs nothing.
"""

import os
import re
import sys
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import sentry_sdk
import structlog
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased

from app.core.config import Settings
from app.core.logging import REDACTED, _scrub
from app.core.tracing import current_ids

log = structlog.get_logger()

SERVICE_API = "agent-platform-api"
SERVICE_WORKER = "agent-platform-worker"
SERVICE_SCHEDULER = "agent-platform-scheduler"

# What the Sentry SDK may collect on its own. Every category is switched off; see the module
# docstring. (Source lines around a stack frame are code, not data, so they stay.)
DATA_COLLECTION: dict[str, Any] = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_headers": {"request": {"mode": "off"}},
    "http_bodies": [],
    "url_query_params": {"mode": "off"},
    "graphql": {"document": False, "variables": False},
    "gen_ai": {"inputs": False, "outputs": False},
    "mcp": {"inputs": False, "outputs": False},
    "database_query_data": False,
    "queues": False,
    "stack_frame_variables": False,
    "frame_context_lines": 5,
}

# Shapes of credentials, masked wherever they appear in a message or exception text.
_SECRET_SHAPES = re.compile(
    r"(AIza[0-9A-Za-z_\-]{30,}"  # Google API keys
    r"|xox[abprs]-[0-9A-Za-z\-]{10,}"  # Slack tokens
    r"|sk-[A-Za-z0-9_\-]{20,}"  # common API secret keys
    r"|Bearer\s+[A-Za-z0-9._~+/=\-]{16,}"  # bearer credentials
    r"|eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,})"  # JSON Web Tokens
)
_ALLOWED_REQUEST_FIELDS = ("url", "method")


def mask_secrets(text: str) -> str:
    return _SECRET_SHAPES.sub(REDACTED, text)


def sanitize_url(url: str) -> str:
    """The URL without credentials, query string or fragment: where it went, not what it carried."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return REDACTED
    host = parts.hostname or ""
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


def _clean_text(value: Any) -> Any:
    return mask_secrets(value) if isinstance(value, str) else value


def scrub_breadcrumb(crumb: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    data = crumb.get("data")
    if isinstance(data, dict):
        for key in ("url", "http.url", "http.request.url"):
            if isinstance(data.get(key), str):
                data[key] = sanitize_url(data[key])
        for key in ("http.query", "query", "params", "db.params", "http.fragment"):
            data.pop(key, None)
        crumb["data"] = _scrub(data)
    if isinstance(crumb.get("message"), str):
        crumb["message"] = mask_secrets(crumb["message"])
    return crumb


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """The last step before an event leaves the platform: drop and mask whatever should not."""
    request = event.get("request")
    if isinstance(request, dict):
        kept = {k: request[k] for k in _ALLOWED_REQUEST_FIELDS if k in request}
        if isinstance(kept.get("url"), str):
            kept["url"] = sanitize_url(kept["url"])
        event["request"] = kept
    user = event.get("user")
    if isinstance(user, dict):
        event["user"] = {"id": user["id"]} if "id" in user else {}

    for entry in (event.get("exception") or {}).get("values", []) or []:
        entry["value"] = _clean_text(entry.get("value"))
        for frame in (entry.get("stacktrace") or {}).get("frames", []) or []:
            frame.pop("vars", None)
    if isinstance(event.get("message"), str):
        event["message"] = mask_secrets(event["message"])
    logentry = event.get("logentry")
    if isinstance(logentry, dict):
        for key in ("message", "formatted"):
            logentry[key] = _clean_text(logentry.get(key))
        logentry.pop("params", None)

    breadcrumbs = event.get("breadcrumbs")
    if isinstance(breadcrumbs, dict):
        breadcrumbs["values"] = [scrub_breadcrumb(c) for c in breadcrumbs.get("values") or []]
    for key in ("extra", "contexts", "tags"):
        if isinstance(event.get(key), dict):
            event[key] = _scrub(event[key])
    return event


def add_trace_context(
    _logger: Any, _method: str, event_dict: structlog.types.EventDict
) -> structlog.types.EventDict:
    """A structlog processor: tie each log line to the trace it belongs to."""
    ids = current_ids()
    if ids is not None:
        event_dict["trace_id"], event_dict["span_id"] = ids
    return event_dict


def report_errors(
    _logger: Any, method: str, event_dict: structlog.types.EventDict
) -> structlog.types.EventDict:
    """A structlog processor: send error-level log lines to Sentry.

    Our logs do not go through Python's logging module, so Sentry's own logging integration never
    sees them; without this, a run that crashed (`engine.run_crashed`) would be in the logs only.
    Only the event *name* is sent as the message, never the other fields of the log line.
    """
    if method not in ("error", "critical", "exception") or not sentry_sdk.is_initialized():
        return event_dict
    name = str(event_dict.get("event", "error"))
    exc_info = event_dict.get("exc_info")
    if exc_info is True:
        exc_info = sys.exc_info()
    with sentry_sdk.new_scope() as scope:
        scope.set_tag("log_event", name)
        if isinstance(exc_info, tuple) and exc_info[0] is not None:
            sentry_sdk.capture_exception(exc_info)
        elif isinstance(exc_info, BaseException):
            sentry_sdk.capture_exception(exc_info)
        else:
            sentry_sdk.capture_message(name, level="error")
    return event_dict


def sentry_options(settings: Settings, *, service: str) -> dict[str, Any]:
    """The keyword arguments for sentry_sdk.init (kept separate so tests can inspect them)."""
    return {
        "dsn": settings.sentry_dsn,
        "environment": settings.app_env,
        "release": settings.sentry_release,
        "server_name": service,
        "data_collection": dict(DATA_COLLECTION),
        "before_send": scrub_event,
        "before_breadcrumb": scrub_breadcrumb,
        "shutdown_timeout": 5,
        # Tracing belongs to OpenTelemetry (see the module docstring): the SDK's own tracing is
        # left off so that the two do not double up.
        "traces_sample_rate": None,
    }


_state: dict[str, Any] = {"sentry_pid": None, "tracing_pid": None, "instrumented": set()}


def tracing_wanted(settings: Settings) -> bool:
    return bool(
        settings.otel_exporter_otlp_endpoint
        or (settings.sentry_dsn and settings.sentry_traces_enabled)
    )


def init_tracing(settings: Settings, *, service: str) -> bool:
    """Install the OpenTelemetry tracer provider if traces are wanted. Safe to call twice."""
    if not tracing_wanted(settings):
        return False
    if _state["tracing_pid"] == os.getpid():
        return True
    existing = trace.get_tracer_provider()
    if not isinstance(existing, TracerProvider):
        provider = TracerProvider(
            resource=Resource.create(
                {
                    "service.name": service,
                    "deployment.environment": settings.app_env,
                    **(
                        {"service.version": settings.sentry_release}
                        if settings.sentry_release
                        else {}
                    ),
                }
            ),
            sampler=ParentBased(TraceIdRatioBased(settings.otel_traces_sample_ratio)),
        )
        if settings.otel_exporter_otlp_endpoint:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

            endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
        trace.set_tracer_provider(provider)
    _state["tracing_pid"] = os.getpid()
    return True


def init_sentry(settings: Settings, *, service: str) -> bool:
    """Start error reporting if a DSN is configured. Safe to call twice (once per process)."""
    if not settings.sentry_dsn:
        return False
    if _state["sentry_pid"] == os.getpid():
        return True
    options = sentry_options(settings, service=service)
    if settings.sentry_traces_enabled:
        from sentry_sdk.integrations.otlp import OTLPIntegration

        options["integrations"] = [OTLPIntegration()]
    sentry_sdk.init(**options)
    _state["sentry_pid"] = os.getpid()
    log.info("observability.sentry_enabled", service=service)
    return True


def _instrument_once(name: str, install: Any) -> None:
    if name not in _state["instrumented"]:
        install()
        _state["instrumented"].add(name)


def _httpx_request_hook(span: Any, request: Any) -> None:
    """Record where an outbound call went, never what it carried (URLs can hold secrets)."""
    if span is not None and span.is_recording():
        span.set_attribute("http.url", sanitize_url(str(request.url)))
        span.set_attribute("url.full", sanitize_url(str(request.url)))


def instrument_engine(engine: Any) -> None:
    """Trace database calls on this engine (no-op unless tracing is on)."""
    if _state["tracing_pid"] != os.getpid():
        return
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    SQLAlchemyInstrumentor().instrument(engine=engine.sync_engine)


def instrument_process(*, celery: bool) -> None:
    """Install the library instrumentation that every process wants (HTTP clients, Celery)."""
    if _state["tracing_pid"] != os.getpid():
        return
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    _instrument_once(
        "httpx", lambda: HTTPXClientInstrumentor().instrument(request_hook=_httpx_request_hook)
    )
    if celery:
        from opentelemetry.instrumentation.celery import CeleryInstrumentor

        _instrument_once("celery", lambda: CeleryInstrumentor().instrument())  # type: ignore[no-untyped-call]


# Not worth a span each: probes, and the event stream (one request that lasts minutes).
EXCLUDED_URLS = "health,/events/stream"


def setup_api(app: Any, settings: Settings) -> None:
    """Called once when the API is created."""
    init_tracing(settings, service=SERVICE_API)
    init_sentry(settings, service=SERVICE_API)
    if _state["tracing_pid"] == os.getpid():
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls=EXCLUDED_URLS)
        instrument_process(celery=True)  # the API publishes tasks: carry the trace into them


def setup_worker(settings: Settings, *, service: str = SERVICE_WORKER) -> None:
    """Called in each Celery worker process (and the scheduler, with its own service name)."""
    init_tracing(settings, service=service)
    init_sentry(settings, service=service)
    instrument_process(celery=True)


def send_test_event() -> int:
    """`python -m app.core.observability`: send one harmless event to Sentry and say what happened.

    For checking a new DSN end to end: run it where the API runs, then look for the issue
    "agent-platform test event" in the Sentry project. It contains no data from the platform.
    """
    from app.core.config import get_settings

    settings = get_settings()
    if not init_sentry(settings, service="agent-platform-cli"):
        print("SENTRY_DSN is not set, so nothing was sent.")
        return 1
    sentry_sdk.capture_message("agent-platform test event", level="info")
    delivered = sentry_sdk.flush(timeout=10)
    print(
        "Sent. Look for 'agent-platform test event' in your Sentry project."
        if delivered is not False
        else "Sent, but delivery was not confirmed within 10 seconds."
    )
    return 0


if __name__ == "__main__":
    sys.exit(send_test_event())
