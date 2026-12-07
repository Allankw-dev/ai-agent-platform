"""Managing schedules (Phase 6C): create, change, switch on and off, delete, look at the history."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text

from app.core import cron
from app.core.config import get_settings
from tests.integration.engine_helpers import (
    ADMIN,
    DEV,
    MEMBER,
    OWNER,
    STRANGER,
    Queue,
    Workspace,
)
from tests.integration.test_deployments import deploy


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


@pytest.fixture(autouse=True)
def _fresh_settings() -> Any:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def url(ws: Workspace, suffix: str = "") -> str:
    return f"{ws.base}/schedules{suffix}"


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


async def make_deployment(
    ws: Workspace, slug: str = "support", name: str = "Support"
) -> dict[str, Any]:
    agent_id = await ws.create_agent(name=name)
    return await deploy(ws, agent_id, slug=slug)


async def make(ws: Workspace, deployment_id: str, who: str = DEV, **body: Any) -> dict[str, Any]:
    payload = {
        "deployment_id": deployment_id,
        "name": "Morning report",
        "cron": "0 9 * * MON-FRI",
        "timezone": "Africa/Nairobi",
        "message": "Summarize yesterday.",
        **body,
    }
    response = await ws.api.post(who, url(ws), json=payload)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def audit_count(ws: Workspace, action: str) -> int:
    return int(
        ws.api.scalar(
            "SELECT count(*) FROM audit_logs WHERE org_id = :o AND action = :a",
            o=ws.org_id,
            a=action,
        )
    )


def indexed(ws: Workspace, schedule_id: str) -> int:
    return int(
        ws.api.scalar("SELECT count(*) FROM schedule_due WHERE schedule_id = :s", s=schedule_id)
    )


# ---------- who may do what ----------


async def test_everyone_can_look_but_only_developers_and_up_change_schedules(
    workspace: Workspace,
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"])
    body = {
        "deployment_id": deployment["id"],
        "name": "x",
        "cron": "0 9 * * *",
        "timezone": "UTC",
        "message": "hi",
    }

    for who in (OWNER, ADMIN, DEV, MEMBER):
        assert (await workspace.api.get(who, url(workspace))).status_code == 200, who
        assert (
            await workspace.api.get(who, url(workspace, f"/{schedule['id']}"))
        ).status_code == 200
        assert (
            await workspace.api.get(who, url(workspace, f"/{schedule['id']}/fires"))
        ).status_code == 200
        preview = await workspace.api.get(
            who, url(workspace, "/preview"), params={"cron": "0 9 * * *", "timezone": "UTC"}
        )
        assert preview.status_code == 200, who
    denied = [
        await workspace.api.post(MEMBER, url(workspace), json=body),
        await workspace.api.patch(MEMBER, url(workspace, f"/{schedule['id']}"), json={"name": "y"}),
        await workspace.api.post(MEMBER, url(workspace, f"/{schedule['id']}/disable")),
        await workspace.api.post(MEMBER, url(workspace, f"/{schedule['id']}/enable")),
        await workspace.api.delete(MEMBER, url(workspace, f"/{schedule['id']}")),
    ]
    assert [r.status_code for r in denied] == [403] * 5
    assert (await workspace.api.get(STRANGER, url(workspace))).status_code == 404
    assert (
        await workspace.api.get(STRANGER, url(workspace, f"/{schedule['id']}"))
    ).status_code == 404


# ---------- creating ----------


async def test_creating_works_out_the_next_moment_in_the_schedules_own_zone(
    workspace: Workspace,
) -> None:
    deployment = await make_deployment(workspace)
    before = datetime.now(UTC)
    schedule = await make(workspace, deployment["id"], cron="  0   9 * * MON-FRI ", name=" Report ")

    assert schedule["name"] == "Report" and schedule["cron"] == "0 9 * * MON-FRI"
    assert schedule["enabled"] is True and schedule["catch_up"] == "skip"
    assert schedule["deployment_slug"] == "support" and schedule["last_fire"] is None
    assert schedule["missed_total"] == 0 and schedule["last_fire_at"] is None

    next_fire = datetime.fromisoformat(schedule["next_fire_at"])
    assert next_fire > before and next_fire - before < timedelta(days=4)
    assert next_fire == cron.next_after("0 9 * * MON-FRI", "Africa/Nairobi", before)
    assert next_fire.hour == 6 and next_fire.weekday() < 5  # 09:00 in Nairobi is 06:00 UTC
    assert schedule["next_fire_local"].endswith("+03:00")
    assert datetime.fromisoformat(schedule["next_fire_local"]) == next_fire
    assert indexed(workspace, schedule["id"]) == 1
    assert audit_count(workspace, "schedule.created") == 1


async def test_a_schedule_can_be_created_switched_off(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"], enabled=False, catch_up="run_once")
    assert schedule["enabled"] is False and schedule["next_fire_at"] is None
    assert schedule["next_fire_local"] is None and schedule["catch_up"] == "run_once"
    assert indexed(workspace, schedule["id"]) == 0


async def test_creating_refuses_what_cannot_be_a_schedule(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    retired = await make_deployment(workspace, slug="old", name="Old")
    await workspace.api.post(OWNER, f"{workspace.base}/deployments/{retired['id']}/retire")

    async def create(**body: Any) -> Any:
        payload = {
            "deployment_id": deployment["id"],
            "name": "n",
            "cron": "0 9 * * *",
            "timezone": "UTC",
            "message": "hi",
            **body,
        }
        return await workspace.api.post(DEV, url(workspace), json=payload)

    for bad, expected in (
        ({"cron": "* * * *"}, "invalid_schedule"),
        ({"cron": "61 * * * *"}, "invalid_schedule"),
        ({"cron": "@daily"}, "invalid_schedule"),
        ({"timezone": "Mars/Olympus"}, "invalid_schedule"),
        ({"cron": "* * * * *"}, "schedule_too_frequent"),
        ({"cron": "*/2 * * * *"}, "schedule_too_frequent"),
        ({"cron": "0,3 9 * * *"}, "schedule_too_frequent"),
    ):
        response = await create(**bad)
        assert response.status_code == 422 and code_of(response) == expected, (bad, response.text)
    # A reason a person can act on.
    assert "five fields" in (await create(cron="* * * *")).json()["error"]["message"]
    assert "at least 5 minutes" in (await create(cron="* * * * *")).json()["error"]["message"]
    assert "Mars/Olympus" in (await create(timezone="Mars/Olympus")).json()["error"]["message"]

    bad_fields: list[dict[str, Any]] = [
        {"name": " "},
        {"message": "  "},
        {"catch_up": "sometimes"},
        {"surprise": 1},
    ]
    for bad_field in bad_fields:
        assert (await create(**bad_field)).status_code == 422, bad_field
    missing = await create(deployment_id="00000000-0000-0000-0000-000000000000")
    assert missing.status_code == 404 and code_of(missing) == "deployment_not_found"
    gone = await create(deployment_id=retired["id"])
    assert gone.status_code == 409 and code_of(gone) == "deployment_retired"
    assert int(workspace.api.scalar("SELECT count(*) FROM schedules")) == 0


async def test_the_number_of_schedules_is_capped(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAX_SCHEDULES_PER_ORG", "2")
    get_settings.cache_clear()
    deployment = await make_deployment(workspace)
    first = await make(workspace, deployment["id"])
    await make(workspace, deployment["id"], name="Second")
    full = await workspace.api.post(
        DEV,
        url(workspace),
        json={
            "deployment_id": deployment["id"],
            "name": "Third",
            "cron": "0 9 * * *",
            "timezone": "UTC",
            "message": "hi",
        },
    )
    assert full.status_code == 409 and code_of(full) == "schedule_limit_reached"
    await workspace.api.delete(DEV, url(workspace, f"/{first['id']}"))
    assert (await make(workspace, deployment["id"], name="Third"))["enabled"] is True


async def test_the_shortest_allowed_interval_is_a_setting(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SCHEDULE_MIN_INTERVAL_SECONDS", "3600")
    get_settings.cache_clear()
    deployment = await make_deployment(workspace)
    refused = await workspace.api.post(
        DEV,
        url(workspace),
        json={
            "deployment_id": deployment["id"],
            "name": "n",
            "cron": "*/30 * * * *",
            "timezone": "UTC",
            "message": "hi",
        },
    )
    assert refused.status_code == 422 and code_of(refused) == "schedule_too_frequent"
    assert "at least 60 minutes" in refused.json()["error"]["message"]


# ---------- previewing ----------


async def test_a_preview_shows_the_next_moments_on_both_clocks(workspace: Workspace) -> None:
    response = await workspace.api.get(
        MEMBER,
        url(workspace, "/preview"),
        params={"cron": " 30  8 * * * ", "timezone": "America/New_York", "count": 3},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["cron"] == "30 8 * * *" and body["timezone"] == "America/New_York"
    assert len(body["moments"]) == 3
    for moment in body["moments"]:
        utc = datetime.fromisoformat(moment["utc"])
        local = datetime.fromisoformat(moment["local"])
        assert local == utc and local.hour == 8 and local.minute == 30
        assert moment["local"][-6:] in ("-05:00", "-04:00")  # New York, with its daylight saving
    # Nothing was saved.
    assert int(workspace.api.scalar("SELECT count(*) FROM schedules")) == 0

    bad_previews: list[tuple[dict[str, Any], str]] = [
        ({"cron": "nope", "timezone": "UTC"}, "invalid_schedule"),
        ({"cron": "* * * * *", "timezone": "UTC"}, "schedule_too_frequent"),
    ]
    for bad, expected in bad_previews:
        refused = await workspace.api.get(MEMBER, url(workspace, "/preview"), params=bad)
        assert refused.status_code == 422 and code_of(refused) == expected
    too_many = await workspace.api.get(
        MEMBER,
        url(workspace, "/preview"),
        params={"cron": "0 9 * * *", "timezone": "UTC", "count": 11},
    )
    assert too_many.status_code == 422


# ---------- changing ----------


async def test_changing_the_time_works_out_the_next_moment_afresh(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"], cron="0 9 * * *", timezone="UTC")

    changed = await workspace.api.patch(
        DEV,
        url(workspace, f"/{schedule['id']}"),
        json={"cron": "30 18 * * *", "timezone": "Africa/Nairobi"},
    )
    assert changed.status_code == 200, changed.text
    body = changed.json()
    assert body["cron"] == "30 18 * * *" and body["timezone"] == "Africa/Nairobi"
    next_fire = datetime.fromisoformat(body["next_fire_at"])
    assert (next_fire.hour, next_fire.minute) == (15, 30)  # 18:30 in Nairobi
    assert body["next_fire_local"].endswith("+03:00")
    assert audit_count(workspace, "schedule.updated") == 1


async def test_changing_only_the_message_keeps_the_next_moment(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"])
    changed = await workspace.api.patch(
        DEV,
        url(workspace, f"/{schedule['id']}"),
        json={"message": "A secret instruction.", "name": "Renamed", "catch_up": "run_once"},
    )
    body = changed.json()
    assert body["next_fire_at"] == schedule["next_fire_at"]
    assert (body["message"], body["name"], body["catch_up"]) == (
        "A secret instruction.",
        "Renamed",
        "run_once",
    )
    # The audit entry says which fields changed, never what the message says.
    details = workspace.api.scalar(
        "SELECT details::text FROM audit_logs WHERE action = 'schedule.updated' AND org_id = :o",
        o=workspace.org_id,
    )
    assert "message" in details and "A secret instruction" not in details


async def test_updates_are_checked(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"])
    path = url(workspace, f"/{schedule['id']}")
    assert (await workspace.api.patch(DEV, path, json={})).status_code == 422
    assert (await workspace.api.patch(DEV, path, json={"name": None})).status_code == 422
    assert (await workspace.api.patch(DEV, path, json={"cron": "* * * * *"})).status_code == 422
    assert (
        await workspace.api.patch(DEV, path, json={"timezone": "Nowhere/Land"})
    ).status_code == 422
    assert (
        await workspace.api.patch(DEV, path, json={"enabled": False})
    ).status_code == 422  # not here
    assert (await workspace.api.get(DEV, path)).json()["cron"] == "0 9 * * MON-FRI"  # unchanged
    missing = await workspace.api.patch(
        DEV, url(workspace, "/00000000-0000-0000-0000-000000000000"), json={"name": "x"}
    )
    assert missing.status_code == 404 and code_of(missing) == "schedule_not_found"


# ---------- switching on and off ----------


async def test_switching_off_and_on(workspace: Workspace) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"])
    base = url(workspace, f"/{schedule['id']}")

    off = (await workspace.api.post(DEV, f"{base}/disable")).json()
    assert off["enabled"] is False and off["next_fire_at"] is None
    assert indexed(workspace, schedule["id"]) == 0
    again = await workspace.api.post(DEV, f"{base}/disable")  # harmless, and not audited twice
    assert again.status_code == 200 and audit_count(workspace, "schedule.disabled") == 1

    before = datetime.now(UTC)
    on = (await workspace.api.post(DEV, f"{base}/enable")).json()
    assert on["enabled"] is True and datetime.fromisoformat(on["next_fire_at"]) > before
    assert indexed(workspace, schedule["id"]) == 1
    assert audit_count(workspace, "schedule.enabled") == 1


# ---------- deleting ----------


async def test_deleting_removes_the_schedule_and_its_history_but_not_its_runs(
    workspace: Workspace,
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"])
    with workspace.api.owner.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO schedule_fires (org_id, schedule_id, scheduled_for, outcome) "
                "VALUES (:o, :s, now(), 'missed')"
            ),
            {"o": workspace.org_id, "s": schedule["id"]},
        )

    assert (
        await workspace.api.delete(DEV, url(workspace, f"/{schedule['id']}"))
    ).status_code == 204
    assert (await workspace.api.get(DEV, url(workspace, f"/{schedule['id']}"))).status_code == 404
    assert int(workspace.api.scalar("SELECT count(*) FROM schedule_fires")) == 0
    assert indexed(workspace, schedule["id"]) == 0
    assert audit_count(workspace, "schedule.deleted") == 1
    again = await workspace.api.delete(DEV, url(workspace, f"/{schedule['id']}"))
    assert again.status_code == 404


async def test_a_retired_deployment_switches_its_schedules_off(workspace: Workspace) -> None:
    keep = await make_deployment(workspace, slug="keep", name="Keep")
    drop = await make_deployment(workspace, slug="drop", name="Drop")
    kept = await make(workspace, keep["id"])
    dropped = await make(workspace, drop["id"])

    await workspace.api.post(OWNER, f"{workspace.base}/deployments/{drop['id']}/retire")

    after = (await workspace.api.get(OWNER, url(workspace, f"/{dropped['id']}"))).json()
    assert after["enabled"] is False and after["next_fire_at"] is None
    assert (await workspace.api.get(OWNER, url(workspace, f"/{kept['id']}"))).json()[
        "enabled"
    ] is True
    assert indexed(workspace, dropped["id"]) == 0
    reason = workspace.api.scalar(
        "SELECT details->>'reason' FROM audit_logs WHERE action = 'schedule.disabled' AND org_id = :o",
        o=workspace.org_id,
    )
    assert reason == "deployment_retired"
    # And it cannot be switched back on.
    again = await workspace.api.post(OWNER, url(workspace, f"/{dropped['id']}/enable"))
    assert again.status_code == 409 and code_of(again) == "deployment_retired"


async def test_deleting_an_agent_switches_off_the_schedules_of_its_deployments(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id, slug="gone")
    schedule = await make(workspace, deployment["id"])

    assert (
        await workspace.api.delete(OWNER, f"{workspace.base}/agents/{agent_id}")
    ).status_code == 204

    after = (await workspace.api.get(OWNER, url(workspace, f"/{schedule['id']}"))).json()
    assert after["enabled"] is False and indexed(workspace, schedule["id"]) == 0


# ---------- listing ----------


async def test_schedules_can_be_listed_and_filtered_by_deployment(workspace: Workspace) -> None:
    one = await make_deployment(workspace, slug="one", name="One")
    two = await make_deployment(workspace, slug="two", name="Two")
    await make(workspace, one["id"], name="A")
    await make(workspace, one["id"], name="B")
    await make(workspace, two["id"], name="C")

    everything = (await workspace.api.get(OWNER, url(workspace))).json()
    assert everything["total"] == 3 and [s["name"] for s in everything["items"]] == ["C", "B", "A"]
    assert everything["items"][0]["deployment_slug"] == "two"
    only_one = (
        await workspace.api.get(OWNER, url(workspace), params={"deployment_id": one["id"]})
    ).json()
    assert {s["name"] for s in only_one["items"]} == {"A", "B"}
    page = (await workspace.api.get(OWNER, url(workspace), params={"limit": 1, "offset": 1})).json()
    assert page["total"] == 3 and [s["name"] for s in page["items"]] == ["B"]
