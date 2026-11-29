"""Spans for the engine, with nothing to configure and nothing to pay when tracing is off.

`span()` uses the OpenTelemetry API only. Until app/core/observability.py installs a real tracer
provider (when a trace endpoint or Sentry tracing is configured) every span here is a no-op.

A span carries **ids, names, counts and statuses only**: the run, the model, the tool key, token
counts. Never a prompt, a message, a tool's arguments or output, or anything a person typed. That
rule is the whole privacy story of the traces, so exceptions are not recorded on these spans
either (an exception's message could contain anything); the failure is a status, and the error
itself goes to Sentry through its own scrubbing.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

_tracer = trace.get_tracer("agent_platform")

Attribute = str | int | float | bool | None


@contextmanager
def span(name: str, attributes: Mapping[str, Attribute] | None = None) -> Iterator[Span]:
    """A span named `name`, with attributes (None ones are left out), current for the block.

    If the block raises, the span is marked failed with **no description**: OpenTelemetry's own
    behaviour would copy "ExceptionType: message" into the status, and an exception message can
    contain anything (a model's text, a tool's arguments).
    """
    with _tracer.start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as current:
        set_attributes(current, attributes or {})
        try:
            yield current
        except BaseException:
            current.set_status(Status(StatusCode.ERROR))
            raise


def mark_failed(current: Span) -> None:
    """Show the span as failed (the reason is never put on it; see the module docstring)."""
    current.set_status(Status(StatusCode.ERROR))


def set_attributes(current: Span, attributes: Mapping[str, Attribute]) -> None:
    for key, value in attributes.items():
        if value is not None:
            current.set_attribute(key, value)


def current_ids() -> tuple[str, str] | None:
    """(trace_id, span_id) of the span we are inside, as hex, or None outside any span."""
    context = trace.get_current_span().get_span_context()
    if not context.is_valid:
        return None
    return format(context.trace_id, "032x"), format(context.span_id, "016x")
