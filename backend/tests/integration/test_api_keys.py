"""API keys and the public deployment API (Phase 6B).

These drive the real API and database as a program would: with `Authorization: Bearer apk_...` and
no signed-in person. What matters most: a key is shown once and never stored, every way a key can
be bad gets the same answer, a key reaches only what it was given, and revoking is immediate.
"""

import hashlib
import re
from typing import Any

import pytest
from sqlalchemy import text

from app.core.rate_limit import RedisRateLimiter, get_rate_limiter
from app.main import app
from app.services import api_keys as key_service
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

KEY_FORMAT = re.compile(r"^apk_[0-9a-f]{8}_[A-Za-z0-9_-]{43}$")
BOTH = ["runs:create", "runs:read"]


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


def keys_url(ws: Workspace, suffix: str = "") -> str:
    return f"{ws.base}/api-keys{suffix}"


def public(slug: str, suffix: str = "") -> str:
    return f"/api/v1/deployments/{slug}/runs{suffix}"


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


async def make_key(ws: Workspace, who: str = ADMIN, **body: Any) -> dict[str, Any]:
    payload = {"name": "CI", "scopes": BOTH, **body}
    response = await ws.api.post(who, keys_url(ws), json=payload)
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


async def call(ws: Workspace, secret: str | None, method: str, path: str, **kw: Any) -> Any:
    headers = dict(kw.pop("headers", None) or {})
    if secret is not None:
        headers["Authorization"] = f"Bearer {secret}"
    return await ws.api.client.request(method, path, headers=headers, **kw)


async def start(ws: Workspace, secret: str, slug: str, message: str = "Hello", **kw: Any) -> Any:
    return await call(ws, secret, "POST", public(slug), json={"message": message}, **kw)


def sql(ws: Workspace, statement: str, **params: object) -> None:
    with ws.api.owner.begin() as conn:
        conn.execute(text(statement), params)


def audit_count(ws: Workspace, action: str) -> int:
    return int(
        ws.api.scalar(
            "SELECT count(*) FROM audit_logs WHERE org_id = :org AND action = :a",
            org=ws.org_id,
            a=action,
        )
    )


async def setup(ws: Workspace, slug: str = "support") -> tuple[str, dict[str, Any]]:
    agent_id = await ws.create_agent()
    return agent_id, await deploy(ws, agent_id, slug=slug)


# ---------- managing keys ----------


async def test_only_owners_and_admins_manage_keys(workspace: Workspace) -> None:
    made = await make_key(workspace, who=OWNER)
    for who in (DEV, MEMBER):
        assert (await workspace.api.get(who, keys_url(workspace))).status_code == 403, who
        assert (
            await workspace.api.get(who, keys_url(workspace, f"/{made['id']}"))
        ).status_code == 403
        denied = await workspace.api.post(
            who, keys_url(workspace), json={"name": "x", "scopes": BOTH}
        )
        assert denied.status_code == 403, who
        for action in ("rotate", "revoke"):
            path = keys_url(workspace, f"/{made['id']}/{action}")
            assert (await workspace.api.post(who, path)).status_code == 403, (who, action)
    for who in (OWNER, ADMIN):
        assert (await workspace.api.get(who, keys_url(workspace))).status_code == 200
    assert (await workspace.api.get(STRANGER, keys_url(workspace))).status_code == 404


async def test_a_key_is_shown_once_and_never_stored(workspace: Workspace) -> None:
    made = await make_key(workspace, name="  Production  ")
    secret = made["secret"]
    assert KEY_FORMAT.fullmatch(secret)
    assert made["prefix"] == secret[:12] and made["name"] == "Production"
    assert made["status"] == "active" and made["deployment_ids"] is None
    assert made["scopes"] == BOTH and made["created_by_name"] == ADMIN

    # Not in a later read of it, nor in the list.
    one = await workspace.api.get(ADMIN, keys_url(workspace, f"/{made['id']}"))
    everything = await workspace.api.get(ADMIN, keys_url(workspace))
    for response in (one, everything):
        assert secret not in response.text and "secret" not in response.json()
    assert one.json()["prefix"] == made["prefix"]

    # Only its hash is stored, and the row has no trace of the key.
    row = workspace.api.scalar("SELECT api_keys::text FROM api_keys WHERE id = :i", i=made["id"])
    assert secret not in row
    stored = workspace.api.scalar("SELECT key_hash FROM api_keys WHERE id = :i", i=made["id"])
    assert stored == hashlib.sha256(secret.encode()).hexdigest()
    # Nor in the audit trail, not even as a hash.
    trail = workspace.api.scalar(
        "SELECT coalesce(string_agg(details::text, ' '), '') FROM audit_logs WHERE org_id = :o",
        o=workspace.org_id,
    )
    assert secret not in trail and stored not in trail
    assert audit_count(workspace, "api_key.created") == 1


async def test_creating_a_key_refuses_bad_input(workspace: Workspace) -> None:
    _, deployment = await setup(workspace)
    retired = await deploy(workspace, await workspace.create_agent(name="Old"), slug="old")
    await workspace.api.post(OWNER, f"{workspace.base}/deployments/{retired['id']}/retire")
    future = "2099-01-01T00:00:00Z"

    async def create(**body: Any) -> Any:
        return await workspace.api.post(
            ADMIN, keys_url(workspace), json={"name": "k", "scopes": BOTH, **body}
        )

    bad_bodies: list[dict[str, Any]] = [
        {"scopes": []},
        {"scopes": ["runs:delete"]},
        {"name": " "},
        {"expires_at": "2000-01-01T00:00:00Z"},
        {"expires_at": "2099-01-01T00:00:00"},  # no time zone
        {"deployment_ids": []},
        {"rate_limit_per_minute": 0},
        {"surprise": 1},
    ]
    for bad in bad_bodies:
        assert (await create(**bad)).status_code == 422, bad
    assert code_of(await create(rate_limit_per_minute=10_000)) == "rate_limit_too_high"
    missing = await create(deployment_ids=["00000000-0000-0000-0000-000000000000"])
    assert missing.status_code == 404 and code_of(missing) == "deployment_not_found"
    gone = await create(deployment_ids=[retired["id"]])
    assert gone.status_code == 409 and code_of(gone) == "deployment_retired"

    ok = await create(
        scopes=["runs:read", "runs:read"],
        deployment_ids=[deployment["id"], deployment["id"]],
        expires_at=future,
        rate_limit_per_minute=5,
    )
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert body["scopes"] == ["runs:read"] and body["deployment_ids"] == [deployment["id"]]
    assert body["rate_limit_per_minute"] == 5 and body["expires_at"].startswith("2099-01-01")


async def test_the_number_of_active_keys_is_capped(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(key_service, "MAX_ACTIVE_KEYS_PER_ORG", 2)
    first = await make_key(workspace)
    await make_key(workspace)
    full = await workspace.api.post(
        ADMIN, keys_url(workspace), json={"name": "third", "scopes": BOTH}
    )
    assert full.status_code == 409 and code_of(full) == "api_key_limit_reached"
    await workspace.api.post(ADMIN, keys_url(workspace, f"/{first['id']}/revoke"))
    assert (await make_key(workspace))["status"] == "active"  # a revoked key frees a place


# ---------- calling a deployment ----------


async def test_a_key_starts_a_run_of_the_pinned_version_and_follows_it(
    workspace: Workspace, queue: Queue
) -> None:
    agent_id, deployment = await setup(workspace)
    key = await make_key(workspace)
    from tests.integration.test_deployments import new_version

    await new_version(workspace, agent_id, "A newer version the deployment does not run.")

    started = await start(workspace, key["secret"], "support", "What is 2+2?")
    assert started.status_code == 202, started.text
    body = started.json()
    run_id = body["id"]
    assert body["status"] == "queued"
    assert body["links"] == {
        "run": f"/api/v1/deployments/support/runs/{run_id}",
        "events": f"/api/v1/deployments/support/runs/{run_id}/events",
        "stream": f"/api/v1/deployments/support/runs/{run_id}/events/stream",
    }
    assert len(queue.calls) == 1
    assert started.headers["X-RateLimit-Limit"] == "60"

    # Recorded as the API's doing, not a person's, and on the pinned version.
    row = workspace.api.scalar(
        "SELECT trigger || '|' || coalesce(created_by_id::text, 'none') || '|' || trigger_ref "
        "|| '|' || deployment_id || '|' || agent_version_id FROM agent_runs WHERE id = :i",
        i=run_id,
    )
    assert row == f"api|none|{key['id']}|{deployment['id']}|{deployment['version_id']}"
    actor = workspace.api.scalar(
        "SELECT coalesce(actor_user_id::text, 'none') || '|' || (details->>'api_key_id') "
        "FROM audit_logs WHERE action = 'run.created' AND resource_id = :i",
        i=run_id,
    )
    assert actor == f"none|{key['id']}"

    # The links work.
    got = await call(workspace, key["secret"], "GET", body["links"]["run"])
    assert got.status_code == 200
    assert got.json()["id"] == run_id and got.json()["input"] == {"message": "What is 2+2?"}
    assert got.json()["agent_version_id"] == deployment["version_id"]
    events = await call(workspace, key["secret"], "GET", body["links"]["events"])
    assert [e["type"] for e in events.json()["items"]] == ["run.queued"]
    listed = await workspace.api.get(
        OWNER, f"{workspace.base}/runs", params={"deployment_id": deployment["id"]}
    )
    assert [r["id"] for r in listed.json()["items"]] == [run_id]  # people see it too


async def test_the_event_stream_works_with_a_key(workspace: Workspace) -> None:
    await setup(workspace)
    key = await make_key(workspace)
    run_id = (await start(workspace, key["secret"], "support")).json()["id"]
    # Cancel the run so the stream ends by itself instead of waiting for a worker.
    assert (
        await workspace.api.post(DEV, f"{workspace.base}/runs/{run_id}/cancel")
    ).status_code == 200

    streamed = await call(
        workspace, key["secret"], "GET", public("support", f"/{run_id}/events/stream")
    )
    assert streamed.status_code == 200
    assert streamed.headers["content-type"].startswith("text/event-stream")
    assert "event: run.cancelled" in streamed.text and "id: 1" in streamed.text
    # Reconnecting after the last event seen receives nothing old.
    again = await call(
        workspace,
        key["secret"],
        "GET",
        public("support", f"/{run_id}/events/stream"),
        headers={"Last-Event-ID": "2"},
    )
    assert "event: run.queued" not in again.text


# ---------- authentication ----------


async def test_every_way_a_key_can_be_bad_gets_the_same_answer(workspace: Workspace) -> None:
    await setup(workspace)
    good = await make_key(workspace)
    revoked = await make_key(workspace)
    expired = await make_key(workspace)
    await workspace.api.post(ADMIN, keys_url(workspace, f"/{revoked['id']}/revoke"))
    sql(
        workspace,
        "UPDATE api_keys SET expires_at = now() - interval '1 minute' WHERE id = :i",
        i=expired["id"],
    )
    assert (await start(workspace, good["secret"], "support")).status_code == 202

    well_formed_but_unknown = "apk_00000000_" + "A" * 43
    attempts: dict[str, Any] = {
        "no header": await call(workspace, None, "POST", public("support"), json={"message": "x"}),
        "wrong scheme": await call(
            workspace,
            None,
            "POST",
            public("support"),
            json={"message": "x"},
            headers={"Authorization": f"Basic {good['secret']}"},
        ),
        "garbage": await start(workspace, "not-a-key", "support", "x"),
        "unknown": await start(workspace, well_formed_but_unknown, "support", "x"),
        "one character off": await start(
            workspace,
            good["secret"][:-1] + ("A" if good["secret"][-1] != "A" else "B"),
            "support",
            "x",
        ),
        "revoked": await start(workspace, revoked["secret"], "support", "x"),
        "expired": await start(workspace, expired["secret"], "support", "x"),
        "a user's sign-in token": await call(
            workspace, workspace.api.token(OWNER), "POST", public("support"), json={"message": "x"}
        ),
    }
    answers = {
        name: (r.status_code, r.text, r.headers.get("www-authenticate"))
        for name, r in attempts.items()
    }
    assert {name: a[0] for name, a in answers.items()} == dict.fromkeys(attempts, 401)
    assert len(set(answers.values())) == 1, answers  # not one word differs
    assert code_of(attempts["revoked"]) == "invalid_api_key"
    assert answers["revoked"][2] == 'Bearer realm="api"'
    # None of them started a run, and the good key still works.
    assert int(workspace.api.scalar("SELECT count(*) FROM agent_runs WHERE trigger = 'api'")) == 1


async def test_a_key_cannot_be_used_for_the_signed_in_api(workspace: Workspace) -> None:
    key = await make_key(workspace)
    for path in (f"{workspace.base}/agents", "/api/v1/auth/me", keys_url(workspace)):
        response = await call(workspace, key["secret"], "GET", path)
        assert response.status_code == 401, path


async def test_a_key_needs_the_right_scope(workspace: Workspace) -> None:
    await setup(workspace)
    create_only = await make_key(workspace, scopes=["runs:create"])
    read_only = await make_key(workspace, scopes=["runs:read"])

    run_id = (await start(workspace, create_only["secret"], "support")).json()["id"]
    cannot_read = await call(
        workspace, create_only["secret"], "GET", public("support", f"/{run_id}")
    )
    assert cannot_read.status_code == 403 and code_of(cannot_read) == "insufficient_scope"
    for path in (f"/{run_id}/events", f"/{run_id}/events/stream"):
        assert (
            await call(workspace, create_only["secret"], "GET", public("support", path))
        ).status_code == 403
    cannot_start = await start(workspace, read_only["secret"], "support")
    assert cannot_start.status_code == 403 and code_of(cannot_start) == "insufficient_scope"
    assert (
        await call(workspace, read_only["secret"], "GET", public("support", f"/{run_id}"))
    ).status_code == 200


# ---------- reaching only what the key was given ----------


async def test_a_restricted_key_reaches_only_its_deployments(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    one = await deploy(workspace, agent_id, slug="one")
    await deploy(workspace, agent_id, slug="two")
    everything = await make_key(workspace)
    only_one = await make_key(workspace, deployment_ids=[one["id"]])

    run_two = (await start(workspace, everything["secret"], "two")).json()["id"]
    assert (await start(workspace, only_one["secret"], "one")).status_code == 202

    # Another deployment looks exactly like one that does not exist.
    refused = await start(workspace, only_one["secret"], "two")
    missing = await start(workspace, only_one["secret"], "no-such-deployment")
    assert refused.status_code == 404 and code_of(refused) == "deployment_not_found"
    assert (refused.status_code, refused.text) == (missing.status_code, missing.text)
    # Nor can it read that deployment's runs, by any slug.
    for slug in ("one", "two"):
        got = await call(workspace, only_one["secret"], "GET", public(slug, f"/{run_two}"))
        assert got.status_code == 404, slug
    # A run is only found under the deployment it was started through.
    assert (
        await call(workspace, everything["secret"], "GET", public("one", f"/{run_two}"))
    ).status_code == 404
    assert (
        await call(workspace, everything["secret"], "GET", public("two", f"/{run_two}"))
    ).status_code == 200


async def test_keys_never_cross_organizations(workspace: Workspace) -> None:
    await setup(workspace, slug="support")
    mine = await make_key(workspace)
    run_id = (await start(workspace, mine["secret"], "support")).json()["id"]

    other = Workspace(workspace.api, workspace.other_org_id, workspace.org_id)
    other_agent = await other.create_agent(who=STRANGER)
    await deploy(other, other_agent, slug="support", who=STRANGER)  # the same slug, elsewhere
    theirs = await other.api.post(
        STRANGER, keys_url(other), json={"name": "theirs", "scopes": BOTH}
    )
    assert theirs.status_code == 201, theirs.text

    # Their key resolves "support" in their own organization, and cannot see our run.
    got = await call(workspace, theirs.json()["secret"], "GET", public("support", f"/{run_id}"))
    assert got.status_code == 404
    ours = await start(workspace, theirs.json()["secret"], "support")
    assert ours.status_code == 202
    assert (
        int(
            workspace.api.scalar(
                "SELECT count(*) FROM agent_runs WHERE org_id = :o", o=other.org_id
            )
        )
        == 1
    )
    # A key for a deployment that exists only in another organization finds nothing.
    only_ours = await make_key(workspace)
    await deploy(workspace, await workspace.create_agent(name="Second"), slug="mine-only")
    assert (await start(other, theirs.json()["secret"], "mine-only")).status_code == 404
    assert only_ours["status"] == "active"


# ---------- revoking, rotating, expiring ----------


async def test_revoking_takes_effect_on_the_very_next_call(workspace: Workspace) -> None:
    await setup(workspace)
    key = await make_key(workspace)
    run_id = (await start(workspace, key["secret"], "support")).json()["id"]

    revoked = await workspace.api.post(ADMIN, keys_url(workspace, f"/{key['id']}/revoke"))
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "revoked" and revoked.json()["revoked_at"]

    assert (await start(workspace, key["secret"], "support")).status_code == 401
    assert (
        await call(workspace, key["secret"], "GET", public("support", f"/{run_id}"))
    ).status_code == 401
    # Revoking again changes nothing and is not audited twice.
    again = await workspace.api.post(ADMIN, keys_url(workspace, f"/{key['id']}/revoke"))
    assert again.status_code == 200 and again.json()["revoked_at"] == revoked.json()["revoked_at"]
    assert audit_count(workspace, "api_key.revoked") == 1
    unknown = await workspace.api.post(
        ADMIN, keys_url(workspace, "/00000000-0000-0000-0000-000000000000/revoke")
    )
    assert unknown.status_code == 404


async def test_rotating_makes_a_new_key_and_leaves_the_old_one_working(
    workspace: Workspace,
) -> None:
    _, deployment = await setup(workspace)
    old = await make_key(
        workspace,
        name="Billing",
        scopes=["runs:create"],
        deployment_ids=[deployment["id"]],
        expires_at="2099-01-01T00:00:00Z",
        rate_limit_per_minute=30,
    )

    rotated = await workspace.api.post(ADMIN, keys_url(workspace, f"/{old['id']}/rotate"))
    assert rotated.status_code == 201, rotated.text
    new = rotated.json()
    assert new["id"] != old["id"] and new["secret"] != old["secret"]
    assert KEY_FORMAT.fullmatch(new["secret"])
    for field in ("name", "scopes", "deployment_ids", "expires_at", "rate_limit_per_minute"):
        assert new[field] == old[field], field
    assert new["rotated_from_id"] == old["id"]

    # Both work, so a program can be switched over without a gap; then the old one is revoked.
    assert (await start(workspace, old["secret"], "support")).status_code == 202
    assert (await start(workspace, new["secret"], "support")).status_code == 202
    await workspace.api.post(ADMIN, keys_url(workspace, f"/{old['id']}/revoke"))
    assert (await start(workspace, old["secret"], "support")).status_code == 401
    assert (await start(workspace, new["secret"], "support")).status_code == 202
    assert audit_count(workspace, "api_key.rotated") == 1
    assert old["secret"] not in workspace.api.scalar(
        "SELECT coalesce(string_agg(details::text, ' '), '') FROM audit_logs"
    )


async def test_a_revoked_or_expired_key_cannot_be_rotated(workspace: Workspace) -> None:
    revoked = await make_key(workspace)
    expired = await make_key(workspace)
    await workspace.api.post(ADMIN, keys_url(workspace, f"/{revoked['id']}/revoke"))
    sql(
        workspace,
        "UPDATE api_keys SET expires_at = now() - interval '1 minute' WHERE id = :i",
        i=expired["id"],
    )

    gone = await workspace.api.post(ADMIN, keys_url(workspace, f"/{revoked['id']}/rotate"))
    assert gone.status_code == 409 and code_of(gone) == "api_key_revoked"
    late = await workspace.api.post(ADMIN, keys_url(workspace, f"/{expired['id']}/rotate"))
    assert late.status_code == 409 and code_of(late) == "api_key_expired"
    listed = {
        k["id"]: k["status"]
        for k in (await workspace.api.get(ADMIN, keys_url(workspace))).json()["items"]
    }
    assert listed == {revoked["id"]: "revoked", expired["id"]: "expired"}


async def test_using_a_key_records_when_it_was_last_used(workspace: Workspace) -> None:
    await setup(workspace)
    key = await make_key(workspace)
    assert key["last_used_at"] is None
    await start(workspace, key["secret"], "support")
    used = (await workspace.api.get(ADMIN, keys_url(workspace, f"/{key['id']}"))).json()
    assert used["last_used_at"] is not None
    # A read that never commits records it too.
    other = await make_key(workspace)
    run_id = (await start(workspace, other["secret"], "support")).json()["id"]
    sql(workspace, "UPDATE api_keys SET last_used_at = NULL WHERE id = :i", i=other["id"])
    await call(workspace, other["secret"], "GET", public("support", f"/{run_id}"))
    assert (await workspace.api.get(ADMIN, keys_url(workspace, f"/{other['id']}"))).json()[
        "last_used_at"
    ]


# ---------- retries, refusals and limits ----------


async def test_a_retry_with_the_same_idempotency_key_returns_the_same_run(
    workspace: Workspace, queue: Queue
) -> None:
    await setup(workspace)
    key = await make_key(workspace)
    other = await make_key(workspace, name="Another program")
    send = {"Idempotency-Key": "order-1042"}

    first = await start(workspace, key["secret"], "support", headers=send)
    again = await start(workspace, key["secret"], "support", headers=send)
    assert (first.status_code, again.status_code) == (202, 200)
    assert again.json()["id"] == first.json()["id"] and len(queue.calls) == 1

    # The same text from another key is a different request and is never handed this key's run.
    theirs = await start(workspace, other["secret"], "support", headers=send)
    assert theirs.status_code == 202 and theirs.json()["id"] != first.json()["id"]
    assert len(queue.calls) == 2
    # What is stored is private to the key.
    stored = workspace.api.scalar(
        "SELECT idempotency_key FROM agent_runs WHERE id = :i", i=first.json()["id"]
    )
    assert stored == f"{key['id']}:order-1042"

    for bad in ("", "x" * 129):
        refused = await start(workspace, key["secret"], "support", headers={"Idempotency-Key": bad})
        assert refused.status_code == 422 and code_of(refused) == "invalid_idempotency_key", len(
            bad
        )


async def test_runs_are_refused_while_stopped_paused_or_retired(workspace: Workspace) -> None:
    _, deployment = await setup(workspace)
    key = await make_key(workspace)
    base = f"{workspace.base}/deployments/{deployment['id']}"

    await workspace.api.post(DEV, f"{base}/pause")
    paused = await start(workspace, key["secret"], "support")
    assert paused.status_code == 409 and code_of(paused) == "deployment_paused"
    await workspace.api.post(DEV, f"{base}/resume")

    await workspace.api.post(ADMIN, f"{workspace.base}/run-controls/stop")
    stopped = await start(workspace, key["secret"], "support")
    assert stopped.status_code == 409 and code_of(stopped) == "org_runs_stopped"
    await workspace.api.post(ADMIN, f"{workspace.base}/run-controls/resume")

    assert (await start(workspace, key["secret"], "support")).status_code == 202
    await workspace.api.post(OWNER, f"{base}/retire")
    retired = await start(workspace, key["secret"], "support")
    assert retired.status_code == 409 and code_of(retired) == "deployment_retired"


async def test_a_key_that_asks_too_often_is_slowed_down(workspace: Workspace) -> None:
    await setup(workspace)
    key = await make_key(workspace, rate_limit_per_minute=2)
    unlimited = await make_key(workspace, name="Other")

    answers = [await start(workspace, key["secret"], "support", f"m{i}") for i in range(6)]
    statuses = [r.status_code for r in answers]
    # A fixed window can roll over mid-test, but six quick calls against a limit of two cannot all pass.
    assert 429 in statuses and statuses.count(202) >= 2, statuses
    limited = answers[statuses.index(429)]
    assert code_of(limited) == "rate_limited"
    assert 1 <= int(limited.headers["Retry-After"]) <= 60
    assert (
        limited.headers["X-RateLimit-Limit"] == "2"
        and limited.headers["X-RateLimit-Remaining"] == "0"
    )
    # Limits are per key: another key is unaffected.
    assert (await start(workspace, unlimited["secret"], "support")).status_code == 202


async def test_when_the_limiter_cannot_reach_redis_calls_go_through(workspace: Workspace) -> None:
    await setup(workspace)
    key = await make_key(workspace, rate_limit_per_minute=1)
    app.dependency_overrides[get_rate_limiter] = lambda: RedisRateLimiter("redis://127.0.0.1:1/0")

    for i in range(3):
        response = await start(workspace, key["secret"], "support", f"m{i}")
        assert response.status_code == 202, (
            response.text
        )  # fails open: the limit of 1 is not applied
