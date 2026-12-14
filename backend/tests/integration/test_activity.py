"""Activity: what the agents did and who allowed it, read from the audit log.

The audit log holds more than people should see (details, addresses), so these tests plant private
things and look for them in the raw answer.
"""

import uuid
from typing import Any

from sqlalchemy import Engine, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tests.integration.approval_helpers import decide, one_sum, start, waiting
from tests.integration.engine_helpers import (
    ADMIN,
    DEV,
    MEMBER,
    OWNER,
    STRANGER,
    Queue,
    Workspace,
)

Maker = async_sessionmaker[AsyncSession]
Item = dict[str, Any]


async def page(ws: Workspace, who: str = OWNER, **params: Any) -> dict[str, Any]:
    response = await ws.api.get(who, f"{ws.base}/activity", params=params)
    assert response.status_code == 200, response.text
    return dict(response.json())


async def items(ws: Workspace, who: str = OWNER, **params: Any) -> list[Item]:
    return list((await page(ws, who, **params))["items"])


async def newest(ws: Workspace, action: str) -> Item:
    return next(item for item in await items(ws, limit=100) if item["action"] == action)


def plant(ws: Workspace, count: int, action: str = "agent.updated", org_id: str = "") -> None:
    """Entries written in one instant, carrying things nobody may see."""
    ws.api.execute(
        "INSERT INTO audit_logs (org_id, action, resource_type, ip_address, details, created_at) "
        "SELECT :org, :action, 'agent', '203.0.113.77', "
        '\'{"note": "planted-secret", "email": "hidden@private.example"}\'::jsonb, '
        "'2030-01-01T00:00:00Z' FROM generate_series(1, :count)",
        org=uuid.UUID(org_id or ws.org_id),
        action=action,
        count=count,
    )


async def test_an_approval_reads_as_a_story(
    workspace: Workspace, queue: Queue, gemini_key: None, runtime_maker: Maker
) -> None:
    run_id = await start(workspace, runtime_maker, one_sum(), name="Price helper")
    approval_id = (await waiting(workspace, run_id))["id"]

    asked = (await items(workspace))[0]
    assert asked["action"] == "approval.requested" and asked["waiting"] is True
    assert asked["person"] is None and asked["agent"]["name"] == "Price helper"
    assert asked["tool_key"] == "utility.calculate" and asked["tool_name"]

    assert (await decide(workspace, approval_id, note="looks right")).status_code == 200
    approved, asked, ran = (await items(workspace))[:3]
    assert approved["action"] == "approval.approved"
    assert approved["person"] == "owner"
    assert approved["agent"]["name"] == "Price helper"
    assert approved["tool_key"] == "utility.calculate"
    assert approved["has_note"] is True
    assert (approved["approval_id"], approved["run_id"]) == (approval_id, run_id)
    assert asked["waiting"] is False
    assert ran["action"] == "run.created" and ran["trigger"] == "manual"
    assert (ran["person"], ran["run_id"]) == ("dev", run_id)
    # The note is the person's own words: it is read on the approval, not here.
    assert "looks right" not in str(await page(workspace, limit=100))


async def test_nothing_private_is_sent(workspace: Workspace, queue: Queue) -> None:
    await workspace.create_agent()
    invited = await workspace.api.post(
        OWNER,
        f"{workspace.base}/invitations",
        json={"email": "new.person@private.example", "role": "developer"},
    )
    assert invited.status_code == 201, invited.text
    plant(workspace, 1)
    response = await workspace.api.get(OWNER, f"{workspace.base}/activity?limit=100")
    assert response.status_code == 200
    for private in ("@", "private.example", "new.person", "203.0.113.77", "planted-secret"):
        assert private not in response.text, private
    assert "details" not in response.json()["items"][0]
    invitation = await newest(workspace, "invitation.created")
    assert (invitation["person"], invitation["role"]) == ("owner", "developer")


async def test_owners_admins_and_developers_see_it(workspace: Workspace) -> None:
    for who in (OWNER, ADMIN, DEV):
        assert await items(workspace, who)
    refused = await workspace.api.get(MEMBER, f"{workspace.base}/activity")
    assert refused.status_code == 403
    hidden = await workspace.api.get(STRANGER, f"{workspace.base}/activity")
    assert hidden.status_code == 404


async def test_another_organization_is_never_shown(workspace: Workspace) -> None:
    plant(workspace, 3, org_id=workspace.other_org_id)
    assert [item["action"] for item in await items(workspace)] == ["organization.created"]


async def test_paging_neither_skips_nor_repeats(workspace: Workspace) -> None:
    plant(workspace, 25)  # all in the same instant, so only the id tells them apart
    first = await page(workspace, limit=10)
    plant(workspace, 5, action="agent.created")  # more arrive while somebody reads
    ws = workspace
    ws.api.execute(
        "UPDATE audit_logs SET created_at = '2031-01-01T00:00:00Z' WHERE action = 'agent.created'"
    )
    seen, cursor = [item["id"] for item in first["items"]], first["next"]
    while cursor:
        more = await page(workspace, limit=10, before=cursor)
        seen += [item["id"] for item in more["items"]]
        cursor = more["next"]
    assert len(seen) == len(set(seen)) == 26  # the 25, and the organization being created


async def test_the_last_page_says_so(workspace: Workspace) -> None:
    plant(workspace, 1)
    assert (await page(workspace, limit=2))["next"] is None
    assert (await page(workspace, limit=1))["next"] is not None


async def test_a_made_up_position_is_refused(workspace: Workspace) -> None:
    good = str(uuid.uuid4())
    for bad in ("nonsense", "1.2", f"x.{good}", f"{10**30}.{good}", f"-{10**20}.{good}", "."):
        response = await workspace.api.get(
            OWNER, f"{workspace.base}/activity", params={"before": bad}
        )
        assert response.status_code == 422, bad


async def test_filters_split_everything_into_three(
    workspace: Workspace, queue: Queue, gemini_key: None, runtime_maker: Maker
) -> None:
    await start(workspace, runtime_maker, one_sum())
    plant(workspace, 1, action="something.added_later")  # never lost, even without its own words
    everything = {item["id"] for item in await items(workspace, limit=100)}
    parts = [
        await items(workspace, limit=100, about=about)
        for about in ("approvals", "runs", "settings")
    ]
    assert [len(part) > 0 for part in parts] == [True] * 3
    assert sum(len(part) for part in parts) == len(everything)
    assert {item["id"] for part in parts for item in part} == everything
    assert {item["action"] for item in parts[0]} == {"approval.requested"}
    assert {item["action"] for item in parts[1]} == {"run.created"}


async def test_what_is_gone_keeps_its_name(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent(name="Old helper")
    created = await newest(workspace, "agent.created")
    assert created["agent"] == {"id": agent_id, "name": "Old helper", "exists": True}
    deleted = await workspace.api.delete(DEV, f"{workspace.base}/agents/{agent_id}")
    assert deleted.status_code == 204
    gone = await newest(workspace, "agent.deleted")
    assert gone["agent"] == {"id": agent_id, "name": "Old helper", "exists": False}


async def test_a_deleted_connection_keeps_its_name(workspace: Workspace, vault_key: str) -> None:
    body = {"provider": "http", "name": "Stock service", "config": {"allowed_hosts": ["a.example"]}}
    made = await workspace.api.post(OWNER, f"{workspace.base}/integrations", json=body)
    assert made.status_code == 201, made.text
    subject = (await newest(workspace, "integration.created"))["subject"]
    assert subject == {"id": made.json()["id"], "name": "Stock service", "exists": True}
    path = f"{workspace.base}/integrations/{made.json()['id']}"
    assert (await workspace.api.delete(OWNER, path)).status_code == 204
    gone = (await newest(workspace, "integration.deleted"))["subject"]
    assert (gone["name"], gone["exists"]) == ("Stock service", False)


async def test_who_did_it_is_kept_after_they_leave(workspace: Workspace) -> None:
    await workspace.create_agent(who=DEV)
    member = f"{workspace.base}/members/{workspace.api.user_id(DEV)}"
    assert (await workspace.api.delete(OWNER, member)).status_code == 204
    assert (await newest(workspace, "agent.created"))["person"] == "dev"
    removed = await newest(workspace, "member.removed")
    assert (removed["person"], removed["subject"]["name"]) == ("owner", "dev")


async def test_entries_from_before_names_were_kept(workspace: Workspace) -> None:
    await workspace.create_agent(who=DEV)
    workspace.api.execute("UPDATE audit_logs SET actor_name = NULL")
    assert (await newest(workspace, "agent.created"))["person"] == "dev"
    workspace.api.execute(
        "DELETE FROM organization_members WHERE user_id = :u", u=workspace.api.user_id(DEV)
    )
    assert (await newest(workspace, "agent.created"))["person"] is None


async def test_the_real_name_is_preferred(workspace: Workspace) -> None:
    workspace.api.execute(
        "UPDATE users SET full_name = 'Amina Odhiambo' WHERE id = :u",
        u=workspace.api.user_id(DEV),
    )
    await workspace.create_agent(who=DEV)
    assert (await newest(workspace, "agent.created"))["person"] == "Amina Odhiambo"


async def test_names_are_not_fetched_row_by_row(workspace: Workspace) -> None:
    statements: list[str] = []

    def count(_c: Any, _cur: Any, statement: str, *_: Any) -> None:
        statements.append(statement)

    async def cost() -> int:
        statements.clear()
        event.listen(Engine, "before_cursor_execute", count)
        try:
            await items(workspace, limit=100)
        finally:
            event.remove(Engine, "before_cursor_execute", count)
        return len(statements)

    await workspace.create_agent(name="Agent 0")
    one = await cost()
    for number in range(1, 8):
        await workspace.create_agent(name=f"Agent {number}")
    assert 0 < await cost() == one


async def test_reading_a_page_uses_the_index(workspace: Workspace) -> None:
    plant(workspace, 20_000)
    with workspace.api.owner.begin() as conn:
        conn.execute(text("ANALYZE audit_logs"))
        plan = "\n".join(
            row[0]
            for row in conn.execute(
                text(
                    "EXPLAIN SELECT * FROM audit_logs WHERE org_id = :org "
                    "AND (created_at, id) < (now(), :id) "
                    "ORDER BY created_at DESC, id DESC LIMIT 31"
                ),
                {"org": workspace.org_id, "id": uuid.uuid4()},
            )
        )
    assert "ix_audit_logs_org_id_created_at" in plan, plan
