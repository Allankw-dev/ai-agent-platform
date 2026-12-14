"""The spans a real run produces: what they show, and that they never show what a run handled."""

import json
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app.engine.executor import execute_run
from app.engine.llm import LLMError
from tests.fakes import ScriptedLLM, call_tools, reply
from tests.integration.approval_helpers import Maker
from tests.integration.engine_helpers import Queue, Workspace


def attrs(finished: ReadableSpan) -> dict[str, Any]:
    return dict(finished.attributes or {})


MESSAGE_MARKER = "MESSAGE-MARKER-7f3e91"
ANSWER_MARKER = "ANSWER-MARKER-c40d55"
EXPRESSION = "1234 * 5678"  # the tool's arguments, and 7006652 its result


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


@pytest.fixture
def exported(monkeypatch: pytest.MonkeyPatch) -> Iterator[InMemorySpanExporter]:
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    monkeypatch.setattr("app.core.tracing._tracer", provider.get_tracer("test"))
    yield exporter


async def run(ws: Workspace, maker: Maker, llm: object, *, tools: list[dict[str, str]]) -> str:
    agent = await ws.create_agent(name=f"Agent {uuid.uuid4().hex[:8]}", tools=tools)
    run_id = await ws.new_run(agent, message=MESSAGE_MARKER)
    await execute_run(uuid.UUID(run_id), uuid.UUID(ws.org_id), maker=maker, llm=llm)  # type: ignore[arg-type]
    return run_id


async def test_a_run_produces_a_tree_of_spans_with_ids_and_counts(
    workspace: Workspace, runtime_maker: Maker, exported: InMemorySpanExporter
) -> None:
    llm = ScriptedLLM(
        call_tools(("utility_calculate", {"expression": EXPRESSION}), tokens_in=100, tokens_out=20),
        reply(ANSWER_MARKER, tokens_in=150, tokens_out=30),
    )
    run_id = await run(workspace, runtime_maker, llm, tools=[{"tool_key": "utility.calculate"}])
    spans = exported.get_finished_spans()
    by_name: dict[str, list[ReadableSpan]] = {}
    for finished in spans:
        by_name.setdefault(finished.name, []).append(finished)

    (root,) = by_name["run.execute"]
    assert attrs(root)["run.id"] == run_id
    assert attrs(root)["org.id"] == workspace.org_id
    assert attrs(root)["run.attempt"] == 1
    assert attrs(root)["run.outcome"] == "completed"
    assert attrs(root)["run.iterations"] == 2 and attrs(root)["run.tool_calls"] == 1

    first, second = sorted(by_name["llm.call"], key=lambda s: attrs(s)["llm.iteration"])
    assert (attrs(first)["llm.input_tokens"], attrs(first)["llm.output_tokens"]) == (
        100,
        20,
    )
    assert attrs(first)["llm.tool_calls"] == 1 and attrs(second)["llm.tool_calls"] == 0
    assert (attrs(second)["llm.input_tokens"], attrs(second)["llm.output_tokens"]) == (
        150,
        30,
    )

    (tool,) = by_name["tool.call"]
    assert attrs(tool)["tool.key"] == "utility.calculate"
    assert attrs(tool)["tool.call_key"] == "1.0" and attrs(tool)["tool.attempt"] == 1

    # One trace, with the run at the top.
    assert len({s.context.trace_id for s in spans}) == 1
    for child in (first, second, tool):
        assert child.parent is not None and child.parent.span_id == root.context.span_id


async def test_spans_never_carry_what_the_run_handled(
    workspace: Workspace, runtime_maker: Maker, exported: InMemorySpanExporter
) -> None:
    llm = ScriptedLLM(
        call_tools(("utility_calculate", {"expression": EXPRESSION})), reply(ANSWER_MARKER)
    )
    await run(workspace, runtime_maker, llm, tools=[{"tool_key": "utility.calculate"}])
    everything = json.dumps([s.to_json() for s in exported.get_finished_spans()])
    for content in (MESSAGE_MARKER, ANSWER_MARKER, EXPRESSION, "7006652", "expression"):
        assert content not in everything, f"{content!r} appeared on a span"


async def test_a_failed_model_call_marks_its_span_failed_without_the_reason(
    workspace: Workspace, runtime_maker: Maker, exported: InMemorySpanExporter
) -> None:
    llm = ScriptedLLM(LLMError("The provider said: LEAKY-PROVIDER-TEXT-91ab"))
    await run(workspace, runtime_maker, llm, tools=[])
    (call,) = [s for s in exported.get_finished_spans() if s.name == "llm.call"]
    assert call.status.status_code.name == "ERROR" and call.status.description is None
    assert "LEAKY-PROVIDER-TEXT" not in json.dumps(
        [s.to_json() for s in exported.get_finished_spans()]
    )
    (root,) = [s for s in exported.get_finished_spans() if s.name == "run.execute"]
    assert attrs(root)["run.outcome"] == "llm_error"


async def test_a_tool_that_fails_marks_its_span_failed(
    workspace: Workspace, runtime_maker: Maker, exported: InMemorySpanExporter
) -> None:
    llm = ScriptedLLM(call_tools(("utility_calculate", {"expression": "1 +"})), reply("Sorry."))
    await run(workspace, runtime_maker, llm, tools=[{"tool_key": "utility.calculate"}])
    (tool,) = [s for s in exported.get_finished_spans() if s.name == "tool.call"]
    assert tool.status.status_code.name == "ERROR" and tool.status.description is None
    assert tool.events == ()


async def test_nothing_is_recorded_when_tracing_is_off(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    """With no provider configured the engine runs exactly as before."""
    run_id = await run(workspace, runtime_maker, ScriptedLLM(reply("Hi")), tools=[])
    assert (await workspace.detail(run_id))["status"] == "succeeded"
