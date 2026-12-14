"""Approval alerts in Slack, and requiring a different person to approve (Phase 6D).

The whole path runs for real: the API, the database as the restricted role, the vault, the engine
pausing a run, and an HTTPS request to a local stand-in for slack.com.
"""

import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.tools import slack as slack_tools
from tests.fakes import ScriptedLLM, reply
from tests.integration.approval_helpers import (
    CALC,
    Maker,
    decide,
    one_sum,
    resume,
    start,
    waiting,
)
from tests.integration.engine_helpers import ADMIN, DEV, MEMBER, OWNER, STRANGER, Queue, Workspace
from tests.integration.test_slack_tool_db import CHANNEL, ENDPOINT, TOKEN, make_integration
from tests.tls_server import LocalHttpsServer, Reply, local_fetcher


@pytest.fixture(autouse=True)
def _ready(gemini_key: None, queue: Queue, vault_key: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRONTEND_URL", "https://app.example.com/")
    get_settings.cache_clear()


@pytest.fixture
async def slack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[LocalHttpsServer]:
    local = LocalHttpsServer(tmp_path)
    await local.start()
    local.on(ENDPOINT, Reply(body=json.dumps({"ok": True, "ts": "1700000000.000100"})))
    monkeypatch.setattr(slack_tools, "new_fetcher", lambda: local_fetcher(local))
    yield local
    await local.stop()


def url(ws: Workspace) -> str:
    return f"{ws.base}/approval-settings"


async def save(
    ws: Workspace,
    *,
    who: str = ADMIN,
    separate: bool = False,
    slack: dict[str, Any] | None = None,
) -> Any:
    return await ws.api.put(
        who, url(ws), json={"require_separate_approver": separate, "slack": slack}
    )


async def turn_on(ws: Workspace) -> str:
    integration_id = await make_integration(ws)
    response = await save(ws, slack={"integration_id": integration_id, "channel": CHANNEL})
    assert response.status_code == 200, response.text
    return integration_id


async def current(ws: Workspace) -> dict[str, Any]:
    response = await ws.api.get(OWNER, url(ws))
    assert response.status_code == 200, response.text
    return dict(response.json())


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


# ---------- the settings ----------


async def test_everything_is_off_until_someone_turns_it_on(workspace: Workspace) -> None:
    assert await current(workspace) == {"require_separate_approver": False, "slack": None}


async def test_saving_and_turning_alerts_off_again(workspace: Workspace) -> None:
    integration_id = await turn_on(workspace)
    assert (await current(workspace))["slack"] == {
        "integration_id": integration_id,
        "integration_name": "Team Slack",
        "channel": CHANNEL,
        "last_attempt_at": None,
        "last_error": None,
    }
    assert (await save(workspace, separate=True)).json() == {
        "require_separate_approver": True,
        "slack": None,
    }


@pytest.mark.parametrize(("who", "read", "write"), [(DEV, 200, 403), (MEMBER, 403, 403)])
async def test_only_owners_and_admins_change_the_settings(
    workspace: Workspace, who: str, read: int, write: int
) -> None:
    assert (await workspace.api.get(who, url(workspace))).status_code == read
    assert (await save(workspace, who=who, separate=True)).status_code == write
    assert (await workspace.api.post(who, f"{url(workspace)}/test")).status_code == write


async def test_another_organization_sees_nothing(workspace: Workspace) -> None:
    assert (await workspace.api.get(STRANGER, url(workspace))).status_code == 404


async def test_alerts_need_a_working_slack_integration_and_an_allowed_channel(
    workspace: Workspace,
) -> None:
    async def refused(integration_id: str, channel: str = CHANNEL) -> bool:
        body = {"integration_id": integration_id, "channel": channel}
        response = await save(workspace, slack=body)
        return response.status_code == 422 and code_of(response) == "invalid_slack_alert"

    good = await make_integration(workspace)
    http = await make_integration(
        workspace, provider="http", config={"allowed_hosts": ["api.example.com"]}, name="Web"
    )
    no_token = await make_integration(workspace, secret=None, name="No token")
    assert await refused(str(uuid.uuid4()))
    assert await refused(http)
    assert await refused(no_token)
    assert await refused(good, "C0999999999")  # not on the integration's list
    assert (await current(workspace))["slack"] is None


async def test_deleting_the_integration_turns_alerts_off_but_keeps_the_separate_approver(
    workspace: Workspace,
) -> None:
    integration_id = await make_integration(workspace)
    await save(
        workspace, separate=True, slack={"integration_id": integration_id, "channel": CHANNEL}
    )
    await workspace.api.delete(ADMIN, f"{workspace.base}/integrations/{integration_id}")
    assert await current(workspace) == {"require_separate_approver": True, "slack": None}


async def test_changes_are_audited(workspace: Workspace) -> None:
    await save(workspace, separate=True)
    details = workspace.api.scalar(
        "SELECT details::text FROM audit_logs WHERE action = 'approval_settings.updated'"
    )
    assert json.loads(str(details)) == {
        "from": {"require_separate_approver": False, "slack_channel": None},
        "to": {"require_separate_approver": True, "slack_channel": None},
    }


# ---------- the alert ----------


async def test_a_paused_run_sends_one_alert_with_names_and_a_link_only(
    workspace: Workspace, runtime_maker: Maker, slack: LocalHttpsServer
) -> None:
    await turn_on(workspace)
    run_id = await start(
        workspace, runtime_maker, one_sum("SECRET REASON"), message="SECRET MESSAGE"
    )
    approval = await waiting(workspace, run_id)
    (seen,) = slack.seen
    sent = json.loads(seen.body)
    link = f"https://app.example.com/orgs/{workspace.org_id}/approvals/{approval['id']}"
    assert sent["channel"] == CHANNEL
    assert sent["text"] == (
        "Helper is asking to use Calculator. Nothing happens until someone decides.\n"
        f"<{link}|Open the request>"
    )
    for private in ("1 + 1", "SECRET", TOKEN):
        assert private not in seen.body.decode()
    state = (await current(workspace))["slack"]
    assert state["last_attempt_at"] is not None and state["last_error"] is None


async def test_a_name_cannot_ping_or_disguise_a_link(
    workspace: Workspace, runtime_maker: Maker, slack: LocalHttpsServer
) -> None:
    await turn_on(workspace)
    await start(workspace, runtime_maker, one_sum(), name="@channel <https://evil.example|ok>")
    text = json.loads(slack.seen[0].body)["text"]
    assert "@channel" not in text and "<https://evil.example" not in text


async def test_no_alert_when_it_is_off_or_nothing_needs_approval(
    workspace: Workspace, runtime_maker: Maker, slack: LocalHttpsServer
) -> None:
    await start(workspace, runtime_maker, one_sum())
    await turn_on(workspace)
    await start(workspace, runtime_maker, ScriptedLLM(reply("Done.")), tools=[], name="Plain")
    assert slack.seen == []


@pytest.mark.parametrize("problem", ["slack_refuses", "slack_is_down", "integration_disabled"])
async def test_a_failed_alert_never_touches_the_run_and_is_shown_to_admins(
    workspace: Workspace, runtime_maker: Maker, slack: LocalHttpsServer, problem: str
) -> None:
    integration_id = await turn_on(workspace)
    if problem == "slack_refuses":
        slack.on(ENDPOINT, Reply(body=json.dumps({"ok": False, "error": "not_in_channel"})))
    elif problem == "slack_is_down":
        slack.on(ENDPOINT, Reply(status=503))
    else:
        await workspace.api.patch(
            ADMIN, f"{workspace.base}/integrations/{integration_id}", json={"status": "disabled"}
        )
    llm = one_sum()
    run_id = await start(workspace, runtime_maker, llm)
    assert (await workspace.detail(run_id))["status"] == "awaiting_approval"
    error = (await current(workspace))["slack"]["last_error"]
    assert error and TOKEN not in error

    await decide(workspace, (await waiting(workspace, run_id))["id"])
    await resume(workspace, runtime_maker, llm, run_id)
    assert (await workspace.detail(run_id))["status"] == "succeeded"


async def test_an_unexpected_crash_while_alerting_never_touches_the_run(
    workspace: Workspace, runtime_maker: Maker, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode() -> Any:
        raise RuntimeError("boom xoxb-secret")

    monkeypatch.setattr(slack_tools, "new_fetcher", explode)
    await turn_on(workspace)
    run_id = await start(workspace, runtime_maker, one_sum())
    assert (await workspace.detail(run_id))["status"] == "awaiting_approval"
    assert "boom" not in (await current(workspace))["slack"]["last_error"]


# ---------- the test button ----------


async def test_sending_a_test_message(workspace: Workspace, slack: LocalHttpsServer) -> None:
    nothing_set = await workspace.api.post(ADMIN, f"{url(workspace)}/test")
    assert nothing_set.status_code == 409 and code_of(nothing_set) == "slack_alert_not_set"

    await turn_on(workspace)
    sent = await workspace.api.post(ADMIN, f"{url(workspace)}/test")
    assert sent.status_code == 200, sent.text
    assert sent.json()["slack"]["last_attempt_at"] is not None
    assert "test" in json.loads(slack.seen[0].body)["text"].lower()

    slack.on(ENDPOINT, Reply(body=json.dumps({"ok": False, "error": "not_in_channel"})))
    failed = await workspace.api.post(ADMIN, f"{url(workspace)}/test")
    assert failed.status_code == 502 and code_of(failed) == "slack_alert_failed"
    assert "Invite it there first" in failed.json()["error"]["message"]
    assert "Invite it there first" in (await current(workspace))["slack"]["last_error"]


# ---------- a different person must approve ----------


async def paused_run_of(ws: Workspace, maker: Maker, who: str, name: str = "Helper") -> str:
    from app.engine.executor import execute_run

    agent_id = await ws.create_agent(name=name, tools=[CALC])
    response = await ws.start_run(agent_id, who=who)
    assert response.status_code == 201, response.text
    run_id = str(response.json()["id"])
    await execute_run(uuid.UUID(run_id), uuid.UUID(ws.org_id), maker=maker, llm=one_sum())
    return run_id


async def test_by_default_the_person_who_started_a_run_may_approve_it(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    run_id = await paused_run_of(workspace, runtime_maker, ADMIN)
    approval = await waiting(workspace, run_id, who=ADMIN)
    assert approval["needs_other_approver"] is False
    assert (await decide(workspace, approval["id"], who=ADMIN)).status_code == 200


async def test_when_required_someone_else_must_approve(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    await save(workspace, separate=True)
    run_id = await paused_run_of(workspace, runtime_maker, ADMIN)
    mine = await waiting(workspace, run_id, who=ADMIN)
    assert mine["needs_other_approver"] is True
    refused = await decide(workspace, mine["id"], who=ADMIN)
    assert refused.status_code == 403 and code_of(refused) == "separate_approver_required"
    assert queue.resumes == []

    theirs = await waiting(workspace, run_id, who=OWNER)
    assert theirs["needs_other_approver"] is False
    assert (await decide(workspace, theirs["id"], who=OWNER)).status_code == 200


async def test_when_required_you_may_still_reject_your_own_run(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    await save(workspace, separate=True)
    run_id = await paused_run_of(workspace, runtime_maker, ADMIN)
    approval = await waiting(workspace, run_id)
    assert (await decide(workspace, approval["id"], "reject", who=ADMIN)).status_code == 200


async def test_when_required_a_run_nobody_started_can_be_approved_by_anyone_allowed(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    await save(workspace, separate=True)
    run_id = await paused_run_of(workspace, runtime_maker, ADMIN)
    # What a schedule, a webhook or an API key leaves behind: no person on the run.
    workspace.api.execute("UPDATE agent_runs SET created_by_id = NULL WHERE id = :r", r=run_id)
    approval = await waiting(workspace, run_id, who=ADMIN)
    assert approval["needs_other_approver"] is False
    assert (await decide(workspace, approval["id"], who=ADMIN)).status_code == 200
