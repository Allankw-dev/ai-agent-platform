"""How far an organization has come with its first agent: worked out from facts, never stored."""

import uuid
from typing import Any

from sqlalchemy import text

from tests.integration.engine_helpers import ADMIN, DEV, MEMBER, OWNER, STRANGER, Workspace
from tests.integration.test_ai_connections import change, connect, no_shared_key

__all__ = ["no_shared_key"]  # a fixture


async def setup(ws: Workspace, who: str = MEMBER) -> dict[str, Any]:
    response = await ws.api.get(who, f"{ws.base}/setup")
    assert response.status_code == 200, response.text
    return dict(response.json())


def finish(ws: Workspace, run_id: str, status: str) -> None:
    with ws.api.owner.begin() as conn:
        conn.execute(
            text("UPDATE agent_runs SET status = :status, finished_at = now() WHERE id = :id"),
            {"status": status, "id": uuid.UUID(run_id)},
        )


async def test_it_follows_the_three_steps(workspace: Workspace, gemini_key: None) -> None:
    assert await setup(workspace) == {"ai_ready": True, "agent_id": None, "answered": False}

    agent_id = await workspace.create_agent()
    assert await setup(workspace) == {"ai_ready": True, "agent_id": agent_id, "answered": False}

    run_id = await workspace.new_run(agent_id)
    assert (await setup(workspace))["answered"] is False
    finish(workspace, run_id, "failed")
    assert (await setup(workspace))["answered"] is False
    finish(workspace, run_id, "succeeded")
    assert (await setup(workspace))["answered"] is True


async def test_an_account_counts_only_while_it_can_be_used(
    workspace: Workspace, no_shared_key: None, vault_key: str
) -> None:
    assert (await setup(workspace))["ai_ready"] is False
    connection_id = await connect(workspace)
    assert (await setup(workspace))["ai_ready"] is True
    await change(workspace, connection_id, status="disabled")
    assert (await setup(workspace))["ai_ready"] is False


async def test_the_agent_to_try_is_the_newest_that_can_run(workspace: Workspace) -> None:
    first = await workspace.create_agent(name="First")
    second = await workspace.create_agent(name="Second")
    assert (await setup(workspace))["agent_id"] == second
    agents = f"{workspace.base}/agents"
    disabled = await workspace.api.patch(DEV, f"{agents}/{second}", json={"status": "disabled"})
    assert disabled.status_code == 200
    assert (await setup(workspace))["agent_id"] == first
    assert (await workspace.api.delete(DEV, f"{agents}/{first}")).status_code == 204
    assert (await setup(workspace))["agent_id"] is None


async def test_every_member_may_ask_and_nobody_else(workspace: Workspace) -> None:
    for who in (OWNER, ADMIN, DEV, MEMBER):
        await setup(workspace, who)
    refused = await workspace.api.get(STRANGER, f"{workspace.base}/setup")
    assert refused.status_code == 404


async def test_another_organizations_progress_is_not_counted(
    workspace: Workspace, gemini_key: None
) -> None:
    other = Workspace(
        api=workspace.api, org_id=workspace.other_org_id, other_org_id=workspace.org_id
    )
    agent_id = await other.create_agent(who=STRANGER)
    started = await other.start_run(agent_id, who=STRANGER)
    assert started.status_code == 201, started.text
    finish(other, started.json()["id"], "succeeded")
    mine = await setup(workspace)
    assert mine["agent_id"] is None and mine["answered"] is False
