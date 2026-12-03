"""What leaves the platform in an error report or a trace, and what must never.

The most important tests here send real requests and log lines through the real Sentry SDK (with a
transport that records instead of sending) after planting secrets everywhere an SDK might look:
the request body, headers, cookies, query string, local variables, log fields. Any planted secret
found in a captured event fails the test.
"""

import json
import os
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
import sentry_sdk
import structlog
from fastapi import FastAPI, Request
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from sentry_sdk.transport import Transport

from app.core import observability as obs
from app.core.config import Settings
from app.core.logging import REDACTED, configure_logging
from app.core.tracing import current_ids, mark_failed, set_attributes, span

DSN = "https://publickey@o0.ingest.sentry.io/1"


def planted(name: str) -> str:
    """A unique secret, built at run time. The SDK attaches a few lines of source code around each
    stack frame, so a secret written literally in this file would show up in every event for a
    reason that has nothing to do with data leaking; built here, it exists only in memory."""
    return f"{name.upper()}SECRET-{sum(map(ord, name)) * 7919:x}"


BODY = planted("body")
HEADER = planted("header")
COOKIE = planted("cookie")
QUERY = planted("query")
LOCALVAR = planted("localvar")
LOGFIELD = planted("logfield")
PROMPT = planted("prompt")
GOOGLE_KEY = "AIza" + "B" * 35
BEARER = "Bearer " + "abcdefghijklmnopqrstuvwxyz" + "0123456789"
SLACK = "xoxb-" + "123456789012-" + "abcdefghijkl"
JWT = ".".join(["eyJhbGciOiJIUzI1NiJ9", "eyJzdWIiOiIxMjM0NTY3ODkwIn0", "abcdefghijklmnop"])

SECRETS = [BODY, HEADER, COOKIE, QUERY, LOCALVAR, LOGFIELD, PROMPT, GOOGLE_KEY, SLACK, JWT, BEARER]


def settings(**values: Any) -> Settings:
    return Settings(sentry_dsn=DSN, app_env="test", **values)


class Capture(Transport):
    """Records every envelope the SDK would have sent."""

    envelopes: list[Any] = []

    def capture_envelope(self, envelope: Any) -> None:
        Capture.envelopes.append(envelope)


def captured_events() -> list[dict[str, Any]]:
    found = []
    for envelope in Capture.envelopes:
        for item in envelope.items:
            if item.type == "event":
                found.append(item.payload.json)
    return found


@pytest.fixture
def sentry() -> Iterator[None]:
    """The real SDK, configured exactly as the platform configures it, sending nowhere."""
    Capture.envelopes = []
    obs._state["sentry_pid"] = None
    options = obs.sentry_options(settings(), service="test")
    sentry_sdk.init(**options, transport=Capture)
    yield
    sentry_sdk.get_client().close(timeout=0)
    sentry_sdk.init()  # an inactive client again, so no other test is affected
    obs._state["sentry_pid"] = None
    Capture.envelopes = []


def assert_no_secrets(event: Any) -> None:
    text = json.dumps(event)
    for secret in SECRETS:
        assert secret not in text, f"{secret!r} leaked into an error report"


# ---------- the data policy itself ----------


def test_every_sentry_data_category_is_switched_off() -> None:
    policy = obs.DATA_COLLECTION
    assert policy["user_info"] is False
    assert policy["cookies"] == {"mode": "off"}
    assert policy["http_headers"] == {"request": {"mode": "off"}}
    assert policy["http_bodies"] == []
    assert policy["url_query_params"] == {"mode": "off"}
    assert policy["graphql"] == {"document": False, "variables": False}
    assert policy["gen_ai"] == {"inputs": False, "outputs": False}
    assert policy["mcp"] == {"inputs": False, "outputs": False}
    assert policy["database_query_data"] is False
    assert policy["queues"] is False
    assert policy["stack_frame_variables"] is False


def test_the_running_sdk_applies_that_policy_and_collects_nothing(sentry: None) -> None:
    applied = sentry_sdk.get_client().options["data_collection"]
    for key, wanted in obs.DATA_COLLECTION.items():
        assert applied[key] == wanted, f"the SDK did not apply {key}"
    assert applied["user_info"] is False and applied["stack_frame_variables"] is False
    assert applied["http_bodies"] == [] and applied["database_query_data"] is False


def test_sentry_is_configured_for_the_environment_and_scrubbing() -> None:
    options = obs.sentry_options(settings(sentry_release="abc123"), service="agent-platform-api")
    assert options["dsn"] == DSN and options["environment"] == "test"
    assert options["release"] == "abc123" and options["server_name"] == "agent-platform-api"
    assert options["before_send"] is obs.scrub_event
    assert options["before_breadcrumb"] is obs.scrub_breadcrumb
    assert options["traces_sample_rate"] is None  # tracing belongs to OpenTelemetry


def test_nothing_starts_without_a_dsn() -> None:
    assert obs.init_sentry(Settings(sentry_dsn=None), service="x") is False


# ---------- end to end through the real SDK ----------


def crashing_app() -> FastAPI:
    app = FastAPI()

    @app.post("/boom")
    async def boom(request: Request) -> None:
        prompt = PROMPT
        local_secret = LOCALVAR
        await request.body()
        raise RuntimeError(
            f"upstream failed using {GOOGLE_KEY} and {BEARER} {len(prompt + local_secret)}"
        )

    return app


async def test_a_crashing_request_reports_the_error_and_none_of_the_data(sentry: None) -> None:
    transport = httpx.ASGITransport(app=crashing_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            f"/boom?token={QUERY}&page=2",
            content=('{"message": "' + BODY + '"}').encode(),
            headers={
                "Content-Type": "application/json",
                "X-Api-Secret": HEADER,
                "Authorization": BEARER,
                "Cookie": f"session={COOKIE}",
            },
        )
    assert response.status_code == 500
    sentry_sdk.flush(timeout=2)
    events = captured_events()
    assert events, "the error was not reported at all"
    event = events[0]
    assert event["exception"]["values"][0]["type"] == "RuntimeError"  # still useful
    assert event["request"]["url"].endswith("/boom")  # where, but not the query string
    assert "token=" not in json.dumps(event["request"]) and "query_string" not in event["request"]
    assert "data" not in event["request"] and "cookies" not in event["request"]
    assert "headers" not in event["request"]
    for frame in event["exception"]["values"][0]["stacktrace"]["frames"]:
        assert "vars" not in frame  # local variables never leave
    assert_no_secrets(events)
    assert REDACTED in event["exception"]["values"][0]["value"]  # the credentials were masked


async def test_error_log_lines_reach_sentry_by_name_only(sentry: None) -> None:
    configure_logging("info", False)
    log = structlog.get_logger()
    log.error(
        "engine.provider_failed",
        prompt=PROMPT,
        detail=LOGFIELD,
        api_key=GOOGLE_KEY,
    )
    sentry_sdk.flush(timeout=2)
    events = captured_events()
    assert len(events) == 1
    assert events[0]["message"] == "engine.provider_failed"
    assert events[0]["tags"]["log_event"] == "engine.provider_failed"
    assert_no_secrets(events)


async def test_a_logged_exception_reaches_sentry_with_its_type_and_no_data(sentry: None) -> None:
    configure_logging("info", False)
    log = structlog.get_logger()
    try:
        secret_local = LOCALVAR
        raise ValueError(f"bad {len(secret_local)} {SLACK}")
    except ValueError:
        log.exception("engine.run_crashed", note=LOGFIELD)
    sentry_sdk.flush(timeout=2)
    events = captured_events()
    assert len(events) == 1
    assert events[0]["exception"]["values"][0]["type"] == "ValueError"
    assert events[0]["tags"]["log_event"] == "engine.run_crashed"
    assert_no_secrets(events)


async def test_info_and_warning_logs_are_not_reported(sentry: None) -> None:
    configure_logging("info", False)
    log = structlog.get_logger()
    log.info("engine.note")
    log.warning("recovery.requeued")
    sentry_sdk.flush(timeout=2)
    assert captured_events() == []


async def test_outbound_call_breadcrumbs_keep_the_host_and_drop_the_query(sentry: None) -> None:
    sentry_sdk.add_breadcrumb(
        {
            "category": "httplib",
            "data": {
                "url": f"https://api.example.com/v1/items?key={QUERY}#frag",
                "http.query": f"key={QUERY}",
            },
        }
    )
    sentry_sdk.capture_message("check")
    sentry_sdk.flush(timeout=2)
    event = captured_events()[0]
    crumbs = event["breadcrumbs"]["values"]
    assert any(c.get("data", {}).get("url") == "https://api.example.com/v1/items" for c in crumbs)
    assert_no_secrets(event)


# ---------- the scrubbers on their own ----------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://user:pw@api.example.com:8443/a/b?x=1#f", "https://api.example.com:8443/a/b"),
        ("http://example.com", "http://example.com"),
        ("https://example.com/path?token=abc", "https://example.com/path"),
        ("not a url at all", "not a url at all"),
    ],
)
def test_urls_lose_credentials_query_and_fragment(url: str, expected: str) -> None:
    assert obs.sanitize_url(url) == expected


@pytest.mark.parametrize("secret", [GOOGLE_KEY, BEARER, SLACK, JWT, "sk-" + "a" * 30])
def test_things_shaped_like_credentials_are_masked_anywhere(secret: str) -> None:
    masked = obs.mask_secrets(f"failed calling the service with {secret} just now")
    assert secret not in masked and REDACTED in masked and masked.startswith("failed calling")


def test_ordinary_text_is_left_alone() -> None:
    text = "The run failed after 3 attempts: timeout of 60 seconds."
    assert obs.mask_secrets(text) == text


def test_scrub_event_keeps_only_where_and_what_not_the_content() -> None:
    event = {
        "request": {
            "url": f"https://api.test/runs?token={QUERY}",
            "method": "POST",
            "data": {"message": BODY},
            "cookies": {"s": COOKIE},
            "headers": {"x": HEADER},
            "query_string": f"token={QUERY}",
        },
        "user": {"id": "u-1", "email": "a@b.c", "ip_address": "1.2.3.4", "username": "bob"},
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "value": f"bad {GOOGLE_KEY}",
                    "stacktrace": {"frames": [{"function": "f", "vars": {"prompt": PROMPT}}]},
                }
            ]
        },
        "logentry": {
            "message": f"x {BEARER}",
            "formatted": f"x {BEARER}",
            "params": [LOGFIELD],
        },
        "extra": {"api_key": LOGFIELD, "count": 3},
        "tags": {"password": "x", "run_id": "r-1"},
        "breadcrumbs": {"values": [{"data": {"url": f"https://x.test/a?k={QUERY}"}}]},
    }
    clean = obs.scrub_event(event)
    assert clean["request"] == {"url": "https://api.test/runs", "method": "POST"}
    assert clean["user"] == {"id": "u-1"}
    frame = clean["exception"]["values"][0]["stacktrace"]["frames"][0]
    assert "vars" not in frame and frame["function"] == "f"
    assert GOOGLE_KEY not in clean["exception"]["values"][0]["value"]
    assert "params" not in clean["logentry"] and BEARER not in json.dumps(clean["logentry"])
    assert clean["extra"] == {"api_key": REDACTED, "count": 3}
    assert clean["tags"] == {"password": REDACTED, "run_id": "r-1"}
    assert clean["breadcrumbs"]["values"][0]["data"]["url"] == "https://x.test/a"
    assert_no_secrets(clean)


def test_scrub_event_copes_with_a_sparse_event() -> None:
    assert obs.scrub_event({}) == {}
    assert obs.scrub_event({"user": {"email": "a@b.c"}}) == {"user": {}}


# ---------- traces ----------


def test_tracing_is_wanted_only_when_something_will_receive_it() -> None:
    assert not obs.tracing_wanted(Settings())
    assert obs.tracing_wanted(Settings(otel_exporter_otlp_endpoint="http://jaeger:4318"))
    assert obs.tracing_wanted(Settings(sentry_dsn=DSN, sentry_traces_enabled=True))
    assert not obs.tracing_wanted(Settings(sentry_dsn=DSN, sentry_traces_enabled=False))
    assert not obs.tracing_wanted(Settings(sentry_dsn=None, sentry_traces_enabled=True))


def test_without_a_destination_no_instrumentation_is_installed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(obs._state, "tracing_pid", None)
    assert obs.init_tracing(Settings(), service="x") is False
    obs.instrument_engine(object())  # a no-op: it would fail if it touched the engine
    obs.instrument_process(celery=True)


def test_the_provider_is_built_with_the_service_name_sampling_and_the_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    installed: list[TracerProvider] = []
    monkeypatch.setitem(obs._state, "tracing_pid", None)
    monkeypatch.setattr(trace, "get_tracer_provider", lambda: object())
    monkeypatch.setattr(trace, "set_tracer_provider", installed.append)
    config = Settings(
        otel_exporter_otlp_endpoint="http://jaeger:4318/",
        otel_traces_sample_ratio=0.25,
        sentry_release="v9",
        app_env="test",
    )
    assert obs.init_tracing(config, service="agent-platform-api") is True
    provider = installed[0]
    attributes = provider.resource.attributes
    assert attributes["service.name"] == "agent-platform-api"
    assert attributes["deployment.environment"] == "test" and attributes["service.version"] == "v9"
    assert "0.25" in repr(provider.sampler) or "0.25" in provider.sampler.get_description()
    processor: Any = provider._active_span_processor._span_processors[0]
    assert processor.span_exporter._endpoint == "http://jaeger:4318/v1/traces"
    assert obs.init_tracing(config, service="agent-platform-api") is True
    assert len(installed) == 1  # a second call changes nothing
    monkeypatch.setitem(obs._state, "tracing_pid", None)


@pytest.fixture
def spans(monkeypatch: pytest.MonkeyPatch) -> Iterator[InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr("app.core.tracing._tracer", provider.get_tracer("test"))
    yield exporter


def test_spans_are_no_ops_until_tracing_is_configured() -> None:
    assert os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") is None
    with span("anything", {"a": 1}) as current:
        assert not current.is_recording()
        assert current_ids() is None


def test_a_span_carries_the_attributes_it_is_given_and_skips_empty_ones(
    spans: InMemorySpanExporter,
) -> None:
    with span("llm.call", {"llm.model": "m", "llm.iteration": 2, "skipped": None}) as current:
        set_attributes(current, {"llm.input_tokens": 10, "also_skipped": None})
        assert current_ids() is not None
    (finished,) = spans.get_finished_spans()
    assert finished.name == "llm.call"
    assert dict(finished.attributes or {}) == {
        "llm.model": "m",
        "llm.iteration": 2,
        "llm.input_tokens": 10,
    }


def test_a_failing_span_records_a_status_but_never_the_exception_message(
    spans: InMemorySpanExporter,
) -> None:
    with pytest.raises(RuntimeError):
        with span("tool.call", {"tool.key": "http.request"}):
            raise RuntimeError(PROMPT)
    (finished,) = spans.get_finished_spans()
    assert finished.status.status_code.name == "ERROR"
    assert finished.status.description is None  # not "RuntimeError: <the message>"
    assert finished.events == ()  # no exception event, so no message
    assert "PROMPTSECRET" not in json.dumps(finished.to_json())


def test_a_span_can_be_marked_failed_without_an_exception(spans: InMemorySpanExporter) -> None:
    with span("llm.call") as current:
        mark_failed(current)
    assert spans.get_finished_spans()[0].status.status_code.name == "ERROR"


def test_log_lines_inside_a_span_name_the_trace_they_belong_to(spans: InMemorySpanExporter) -> None:
    with span("run.execute"):
        ids = current_ids()
        assert ids is not None
        line = obs.add_trace_context(None, "info", {"event": "x"})
    assert (line["trace_id"], line["span_id"]) == ids
    assert "trace_id" not in obs.add_trace_context(None, "info", {"event": "x"})  # outside a span


def test_the_real_tracer_provider_is_untouched_by_these_tests() -> None:
    assert not isinstance(trace.get_tracer_provider(), TracerProvider)
