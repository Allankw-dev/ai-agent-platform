"""Deployments (Phase 6A): publish an agent version under a stable name, pin it, roll it back.

These drive the real API and database. What matters most: a deployment keeps running the version
it was published with while the agent changes, history is never rewritten, and a paused, retired or
stopped deployment refuses runs from every direction.
"""

import asyncio
from typing import Any

import pytest

from tests.integration.engine_helpers import (
    ADMIN,
    DEV,
    MEMBER,
    OWNER,
    STRANGER,
    Queue,
    Workspace,
    agent_config,
)


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


def url(ws: Workspace, suffix: str = "") -> str:
    return f"{ws.base}/deployments{suffix}"


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


async def new_version(
    ws: Workspace, agent_id: str, instructions: str, who: str = OWNER
) -> dict[str, Any]:
    """Add a version to the agent (which also becomes its current version)."""
    response = await ws.api.post(
        who,
        f"{ws.base}/agents/{agent_id}/versions",
        json={"config": agent_config(system_instructions=instructions)},
    )
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def deploy(
    ws: Workspace, agent_id: str, name: str = "Support bot", who: str = DEV, **extra: Any
) -> dict[str, Any]:
    response = await ws.api.post(who, url(ws), json={"agent_id": agent_id, "name": name, **extra})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def run_through(
    ws: Workspace, deployment_id: str, who: str = DEV, headers: dict[str, str] | None = None
) -> Any:
    return await ws.api.post(
        who, url(ws, f"/{deployment_id}/runs"), json={"message": "Hello"}, headers=headers
    )


def audit_count(ws: Workspace, action: str) -> int:
    return int(
        ws.api.scalar(
            "SELECT count(*) FROM audit_logs WHERE org_id = :org AND action = :action",
            org=ws.org_id,
            action=action,
        )
    )


async def releases(ws: Workspace, deployment_id: str) -> list[dict[str, Any]]:
    response = await ws.api.get(OWNER, url(ws, f"/{deployment_id}/releases"))
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


# ---------- who may do what ----------


async def test_everyone_can_read_deployments_but_only_developers_and_up_change_them(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    created = await workspace.api.post(
        MEMBER, url(workspace), json={"agent_id": agent_id, "name": "Nope"}
    )
    assert created.status_code == 403
    deployment = await deploy(workspace, agent_id, who=DEV)

    for who in (OWNER, ADMIN, DEV, MEMBER):
        assert (await workspace.api.get(who, url(workspace))).status_code == 200, who
        one = await workspace.api.get(who, url(workspace, f"/{deployment['id']}"))
        assert one.status_code == 200, who
        assert (
            await workspace.api.get(who, url(workspace, f"/{deployment['id']}/releases"))
        ).status_code == 200

    for action in ("pause", "resume", "retire", "rollback"):
        denied = await workspace.api.post(
            MEMBER, url(workspace, f"/{deployment['id']}/{action}"), json={}
        )
        assert denied.status_code == 403, action
    assert (await run_through(workspace, deployment["id"], who=MEMBER)).status_code == 403

    assert (await workspace.api.get(STRANGER, url(workspace))).status_code == 404
    assert (
        await workspace.api.get(STRANGER, url(workspace, f"/{deployment['id']}"))
    ).status_code == 404


# ---------- creating ----------


async def test_creating_publishes_the_agents_current_version_under_a_slug(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent(name="Helper")
    v2 = await new_version(workspace, agent_id, "Version two.")

    deployment = await deploy(workspace, agent_id, name="Support Bot (EU)!", note="first")

    assert deployment["slug"] == "support-bot-eu"  # derived from the name
    assert deployment["status"] == "active"
    assert deployment["agent_id"] == agent_id and deployment["agent_name"] == "Helper"
    assert deployment["version_id"] == v2["id"] and deployment["version"] == v2["version"]
    history = await releases(workspace, deployment["id"])
    assert [(r["sequence"], r["action"], r["note"], r["is_current"]) for r in history] == [
        (1, "publish", "first", True)
    ]
    assert audit_count(workspace, "deployment.created") == 1


async def test_a_specific_version_and_slug_can_be_chosen(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    first = (await workspace.api.get(OWNER, f"{workspace.base}/agents/{agent_id}")).json()
    await new_version(workspace, agent_id, "Version two.")

    deployment = await deploy(
        workspace, agent_id, slug="eu-1", version_id=first["current_version"]["id"]
    )
    assert deployment["slug"] == "eu-1"
    assert deployment["version"] == first["current_version"]["version"]


async def test_creating_is_refused_for_bad_input(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    other_agent = await workspace.create_agent(name="Another")
    other_version = await new_version(workspace, other_agent, "Other.")
    await deploy(workspace, agent_id, slug="taken")

    async def create(**body: Any) -> Any:
        return await workspace.api.post(OWNER, url(workspace), json=body)

    duplicate = await create(agent_id=agent_id, name="Again", slug="taken")
    assert duplicate.status_code == 409 and code_of(duplicate) == "deployment_slug_taken"
    for bad in ("Has Caps", "-leading", "trailing-", "has_underscore", "x" * 64, ""):
        assert (await create(agent_id=agent_id, name="N", slug=bad)).status_code == 422, bad
    assert (await create(agent_id=agent_id, name="   ")).status_code == 422
    missing = await create(agent_id="00000000-0000-0000-0000-000000000000", name="N")
    assert missing.status_code == 404 and code_of(missing) == "agent_not_found"
    foreign = await create(agent_id=agent_id, name="N", slug="n", version_id=other_version["id"])
    assert foreign.status_code == 404 and code_of(foreign) == "version_not_found"
    extra = await create(agent_id=agent_id, name="N", surprise=1)
    assert extra.status_code == 422


async def test_slugs_are_per_organization_and_a_retired_slug_stays_reserved(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    first = await deploy(workspace, agent_id, slug="prod")
    assert (
        await workspace.api.post(OWNER, url(workspace, f"/{first['id']}/retire"))
    ).status_code == 200

    again = await workspace.api.post(
        OWNER, url(workspace), json={"agent_id": agent_id, "name": "Prod again", "slug": "prod"}
    )
    assert again.status_code == 409 and code_of(again) == "deployment_slug_taken"

    # The other organization can use the same slug freely.
    other = Workspace(workspace.api, workspace.other_org_id, workspace.org_id)
    other_agent = await other.create_agent(who=STRANGER)
    ok = await other.api.post(
        STRANGER, url(other), json={"agent_id": other_agent, "name": "Prod", "slug": "prod"}
    )
    assert ok.status_code == 201, ok.text


# ---------- pinning ----------


async def test_a_deployment_keeps_running_its_version_while_the_agent_moves_on(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    v1 = (await workspace.api.get(OWNER, f"{workspace.base}/agents/{agent_id}")).json()[
        "current_version"
    ]
    deployment = await deploy(workspace, agent_id)
    v2 = await new_version(workspace, agent_id, "Version two, still being worked on.")

    through = await run_through(workspace, deployment["id"])
    assert through.status_code == 201, through.text
    body = through.json()
    assert body["agent_version_id"] == v1["id"] and body["agent_version"] == v1["version"]
    assert body["deployment_id"] == deployment["id"]
    assert body["trigger"] == "manual" and body["status"] == "queued"

    direct = await workspace.start_run(agent_id)
    assert direct.json()["agent_version_id"] == v2["id"]
    assert direct.json()["deployment_id"] is None

    # Runs can be listed by deployment.
    listed = await workspace.api.get(
        OWNER, f"{workspace.base}/runs", params={"deployment_id": deployment["id"]}
    )
    assert [r["id"] for r in listed.json()["items"]] == [body["id"]]
    assert audit_count(workspace, "run.created") == 2


async def test_running_through_a_deployment_is_idempotent_and_keys_do_not_cross(
    workspace: Workspace, queue: Queue
) -> None:
    agent_id = await workspace.create_agent()
    first = await deploy(workspace, agent_id, slug="one")
    second = await deploy(workspace, agent_id, slug="two")

    created = await run_through(workspace, first["id"], headers={"Idempotency-Key": "k1"})
    again = await run_through(workspace, first["id"], headers={"Idempotency-Key": "k1"})
    assert created.status_code == 201 and again.status_code == 200
    assert again.json()["id"] == created.json()["id"]
    assert len(queue.calls) == 1

    elsewhere = await run_through(workspace, second["id"], headers={"Idempotency-Key": "k1"})
    assert elsewhere.status_code == 409 and code_of(elsewhere) == "idempotency_key_reused"
    direct = await workspace.start_run(agent_id, headers={"Idempotency-Key": "k1"})
    assert direct.status_code == 409 and code_of(direct) == "idempotency_key_reused"


# ---------- publishing and rolling back ----------


async def test_publishing_moves_the_deployment_and_keeps_history(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    v2 = await new_version(workspace, agent_id, "Version two.")

    published = await workspace.api.post(
        DEV,
        url(workspace, f"/{deployment['id']}/releases"),
        json={"version_id": v2["id"], "note": "ship it"},
    )
    assert published.status_code == 201, published.text
    assert published.json()["version_id"] == v2["id"]

    run = await run_through(workspace, deployment["id"])
    assert run.json()["agent_version_id"] == v2["id"]

    history = await releases(workspace, deployment["id"])
    assert [(r["sequence"], r["action"], r["agent_version"], r["is_current"]) for r in history] == [
        (2, "publish", v2["version"], True),
        (1, "publish", 1, False),
    ]
    assert history[0]["note"] == "ship it" and history[0]["released_by_name"] == DEV
    assert audit_count(workspace, "deployment.released") == 1

    same = await workspace.api.post(
        DEV, url(workspace, f"/{deployment['id']}/releases"), json={"version_id": v2["id"]}
    )
    assert same.status_code == 409 and code_of(same) == "version_already_current"
    missing = await workspace.api.post(
        DEV,
        url(workspace, f"/{deployment['id']}/releases"),
        json={"version_id": "00000000-0000-0000-0000-000000000000"},
    )
    assert missing.status_code == 404 and code_of(missing) == "version_not_found"


async def test_rolling_back_publishes_the_earlier_version_again_and_never_edits_history(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    v1_id = deployment["version_id"]
    v2 = await new_version(workspace, agent_id, "Version two.")
    v3 = await new_version(workspace, agent_id, "Version three.")
    for version in (v2, v3):
        await workspace.api.post(
            OWNER,
            url(workspace, f"/{deployment['id']}/releases"),
            json={"version_id": version["id"]},
        )

    # A plain rollback goes back one release.
    back = await workspace.api.post(OWNER, url(workspace, f"/{deployment['id']}/rollback"), json={})
    assert back.status_code == 200, back.text
    assert back.json()["version_id"] == v2["id"]
    assert (await run_through(workspace, deployment["id"])).json()["agent_version_id"] == v2["id"]

    history = await releases(workspace, deployment["id"])
    assert [(r["sequence"], r["action"], r["is_current"]) for r in history] == [
        (4, "rollback", True),
        (3, "publish", False),
        (2, "publish", False),
        (1, "publish", False),
    ]
    assert "Rolled back to release 2" in history[0]["note"]

    # Or to a chosen release.
    first_release = history[-1]["id"]
    far = await workspace.api.post(
        OWNER,
        url(workspace, f"/{deployment['id']}/rollback"),
        json={"release_id": first_release, "note": "back to the start"},
    )
    assert far.status_code == 200 and far.json()["version_id"] == v1_id
    assert (await releases(workspace, deployment["id"]))[0]["note"] == "back to the start"
    assert len(await releases(workspace, deployment["id"])) == 5
    assert audit_count(workspace, "deployment.released") == 4  # two publishes, two rollbacks


async def test_rolling_back_is_refused_when_there_is_nothing_sensible_to_go_back_to(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    rollback = url(workspace, f"/{deployment['id']}/rollback")

    only = await workspace.api.post(OWNER, rollback, json={})
    assert only.status_code == 409 and code_of(only) == "nothing_to_roll_back"

    current = (await releases(workspace, deployment["id"]))[0]
    already = await workspace.api.post(OWNER, rollback, json={"release_id": current["id"]})
    assert already.status_code == 409 and code_of(already) == "version_already_current"
    unknown = await workspace.api.post(
        OWNER, rollback, json={"release_id": "00000000-0000-0000-0000-000000000000"}
    )
    assert unknown.status_code == 404 and code_of(unknown) == "release_not_found"


async def test_simultaneous_publishes_never_collide(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    versions = [await new_version(workspace, agent_id, f"Version {n}.") for n in range(2, 6)]

    async def publish(version_id: str) -> Any:
        return await workspace.api.post(
            OWNER, url(workspace, f"/{deployment['id']}/releases"), json={"version_id": version_id}
        )

    results = await asyncio.gather(*(publish(v["id"]) for v in versions))
    assert [r.status_code for r in results] == [201, 201, 201, 201], [r.text for r in results]
    history = await releases(workspace, deployment["id"])
    assert sorted(r["sequence"] for r in history) == [1, 2, 3, 4, 5]
    assert sum(r["is_current"] for r in history) == 1 and history[0]["is_current"]

    # The same version published twice at once: one wins, the other is told it is already current.
    one_more = await new_version(workspace, agent_id, "Version 6.")
    twice = await asyncio.gather(publish(one_more["id"]), publish(one_more["id"]))
    assert sorted(r.status_code for r in twice) == [201, 409]


# ---------- pausing, resuming, retiring ----------


async def test_a_paused_deployment_refuses_runs_until_it_is_resumed(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    base = url(workspace, f"/{deployment['id']}")

    assert (await workspace.api.post(DEV, f"{base}/pause")).json()["status"] == "paused"
    refused = await run_through(workspace, deployment["id"])
    assert refused.status_code == 409 and code_of(refused) == "deployment_paused"

    # A paused deployment can still be fixed: publish or roll back while it is paused.
    v2 = await new_version(workspace, agent_id, "Fixed.")
    assert (
        await workspace.api.post(DEV, f"{base}/releases", json={"version_id": v2["id"]})
    ).status_code == 201

    assert (await workspace.api.post(DEV, f"{base}/resume")).json()["status"] == "active"
    ok = await run_through(workspace, deployment["id"])
    assert ok.status_code == 201 and ok.json()["agent_version_id"] == v2["id"]
    assert audit_count(workspace, "deployment.paused") == 1
    assert audit_count(workspace, "deployment.resumed") == 1


async def test_a_retired_deployment_is_final(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    base = url(workspace, f"/{deployment['id']}")
    v2 = await new_version(workspace, agent_id, "Version two.")

    assert (await workspace.api.post(OWNER, f"{base}/retire")).json()["status"] == "retired"

    refused = await run_through(workspace, deployment["id"])
    assert refused.status_code == 409 and code_of(refused) == "deployment_retired"
    for method, suffix, body in (
        ("post", "/resume", None),
        ("post", "/pause", None),
        ("post", "/retire", None),
        ("post", "/releases", {"version_id": v2["id"]}),
        ("post", "/rollback", {}),
    ):
        response = await getattr(workspace.api, method)(OWNER, f"{base}{suffix}", json=body)
        assert response.status_code == 409 and code_of(response) == "deployment_retired", suffix
    # It is still listed, with its history.
    assert (await workspace.api.get(OWNER, base)).json()["status"] == "retired"
    assert len(await releases(workspace, deployment["id"])) == 1
    assert audit_count(workspace, "deployment.retired") == 1


async def test_only_the_right_states_can_be_paused_or_resumed(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    base = url(workspace, f"/{deployment['id']}")

    resume_active = await workspace.api.post(OWNER, f"{base}/resume")
    assert resume_active.status_code == 409 and code_of(resume_active) == "invalid_deployment_state"
    await workspace.api.post(OWNER, f"{base}/pause")
    pause_paused = await workspace.api.post(OWNER, f"{base}/pause")
    assert pause_paused.status_code == 409 and code_of(pause_paused) == "invalid_deployment_state"
    # A paused deployment can be retired.
    assert (await workspace.api.post(OWNER, f"{base}/retire")).status_code == 200


# ---------- other ways a run can be refused ----------


async def test_the_organizations_emergency_stop_applies_to_deployments_too(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    stop = await workspace.api.post(ADMIN, f"{workspace.base}/run-controls/stop")
    assert stop.status_code == 200

    refused = await run_through(workspace, deployment["id"])
    assert refused.status_code == 409 and code_of(refused) == "org_runs_stopped"


async def test_a_disabled_agent_cannot_be_run_through_its_deployment(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id)
    patched = await workspace.api.patch(
        OWNER, f"{workspace.base}/agents/{agent_id}", json={"status": "disabled"}
    )
    assert patched.status_code == 200, patched.text

    refused = await run_through(workspace, deployment["id"])
    assert refused.status_code == 409 and code_of(refused) == "agent_not_runnable"


async def test_deleting_an_agent_retires_its_deployments(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    other_agent = await workspace.create_agent(name="Untouched")
    one = await deploy(workspace, agent_id, slug="one")
    two = await deploy(workspace, agent_id, slug="two")
    await workspace.api.post(OWNER, url(workspace, f"/{two['id']}/pause"))
    kept = await deploy(workspace, other_agent, slug="kept")

    deleted = await workspace.api.delete(OWNER, f"{workspace.base}/agents/{agent_id}")
    assert deleted.status_code == 204

    for retired in (one, two):
        read = await workspace.api.get(OWNER, url(workspace, f"/{retired['id']}"))
        assert read.json()["status"] == "retired"
        refused = await run_through(workspace, retired["id"])
        assert refused.status_code == 409 and code_of(refused) == "deployment_retired"
    assert (await workspace.api.get(OWNER, url(workspace, f"/{kept['id']}"))).json()[
        "status"
    ] == "active"
    assert audit_count(workspace, "deployment.retired") == 2
    reason = workspace.api.scalar(
        "SELECT details->>'reason' FROM audit_logs WHERE org_id = :org "
        "AND action = 'deployment.retired' LIMIT 1",
        org=workspace.org_id,
    )
    assert reason == "agent_deleted"


# ---------- reading ----------


async def test_deployments_can_be_listed_filtered_and_renamed(workspace: Workspace) -> None:
    first_agent = await workspace.create_agent(name="First")
    second_agent = await workspace.create_agent(name="Second")
    await deploy(workspace, first_agent, slug="a")
    b = await deploy(workspace, first_agent, slug="b")
    c = await deploy(workspace, second_agent, slug="c")
    await workspace.api.post(OWNER, url(workspace, f"/{b['id']}/pause"))

    everything = (await workspace.api.get(OWNER, url(workspace))).json()
    assert everything["total"] == 3
    assert [d["slug"] for d in everything["items"]] == ["c", "b", "a"]  # newest first
    of_first = (
        await workspace.api.get(OWNER, url(workspace), params={"agent_id": first_agent})
    ).json()
    assert {d["slug"] for d in of_first["items"]} == {"a", "b"}
    paused = (await workspace.api.get(OWNER, url(workspace), params={"status": "paused"})).json()
    assert [d["slug"] for d in paused["items"]] == ["b"]
    page = (await workspace.api.get(OWNER, url(workspace), params={"limit": 1, "offset": 1})).json()
    assert page["total"] == 3 and [d["slug"] for d in page["items"]] == ["b"]

    renamed = await workspace.api.patch(
        OWNER, url(workspace, f"/{c['id']}"), json={"name": "Renamed"}
    )
    assert renamed.status_code == 200 and renamed.json()["name"] == "Renamed"
    assert renamed.json()["slug"] == "c"  # the slug never changes
    blank = await workspace.api.patch(OWNER, url(workspace, f"/{c['id']}"), json={"name": " "})
    assert blank.status_code == 422
    assert audit_count(workspace, "deployment.updated") == 1


async def test_unknown_deployments_are_404(workspace: Workspace) -> None:
    missing = "00000000-0000-0000-0000-000000000000"
    for suffix in ("", "/releases"):
        assert (
            await workspace.api.get(OWNER, url(workspace, f"/{missing}{suffix}"))
        ).status_code == 404
    refused = await run_through(workspace, missing)
    assert refused.status_code == 404 and code_of(refused) == "deployment_not_found"
