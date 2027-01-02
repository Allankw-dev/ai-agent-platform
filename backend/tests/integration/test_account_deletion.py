"""Deleting your own account (DELETE /auth/me), against a real database as the runtime role.

What goes: the profile, the memberships, open invitations to the address, and the person's name and
address in the activity of their organizations. What stays: the work they did in an organization,
which belongs to it. See docs/auth.md, "Deleting an account".
"""

import json
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from tests.integration.api_helpers import Api

ME = "/api/v1/auth/me"


async def _delete(api: Api, email: str, confirm: str | None = None) -> tuple[int, dict[str, str]]:
    response = await api.delete(email, ME, json={"confirm_email": confirm or email})
    body = response.json().get("error", {}) if response.content else {}
    return response.status_code, body


def _users(api: Api) -> int:
    return int(api.scalar("SELECT count(*) FROM users"))


async def test_deleting_the_account_removes_the_profile(api: Api) -> None:
    assert (await api.get("ada@example.com", ME)).status_code == 200

    status, _ = await _delete(api, "ada@example.com")

    assert status == 204
    assert _users(api) == 0


async def test_the_address_must_be_typed_to_confirm(api: Api) -> None:
    assert (await api.get("ada@example.com", ME)).status_code == 200

    status, error = await _delete(api, "ada@example.com", confirm="someone@example.com")

    assert status == 422
    assert error["code"] == "confirmation_mismatch"
    assert _users(api) == 1


async def test_the_confirmation_ignores_case_and_spaces(api: Api) -> None:
    assert (await api.get("ada@example.com", ME)).status_code == 200

    status, _ = await _delete(api, "ada@example.com", confirm="  ADA@Example.com ")

    assert status == 204


async def test_the_only_owner_must_hand_over_or_delete_first(api: Api) -> None:
    org = await api.create_org("ada@example.com", name="Kilimo Fresh")

    status, error = await _delete(api, "ada@example.com")

    assert status == 409
    assert error["code"] == "sole_owner"
    assert "Kilimo Fresh" in error["message"]
    assert _users(api) == 1
    assert api.scalar("SELECT count(*) FROM organization_members WHERE org_id = :o", o=org["id"])


async def test_one_of_two_owners_may_go(api: Api) -> None:
    org = await api.create_org("ada@example.com")
    await api.add_member(org["id"], "brian@example.com", "owner")

    status, _ = await _delete(api, "brian@example.com")

    assert status == 204
    assert (
        api.scalar("SELECT count(*) FROM organization_members WHERE org_id = :o", o=org["id"]) == 1
    )


async def test_the_organization_keeps_its_work_and_is_told(api: Api) -> None:
    org = await api.create_org("ada@example.com")
    await api.add_member(org["id"], "brian@example.com", "developer")
    brian = api.user_id("brian@example.com")
    api.execute("UPDATE organizations SET created_by_id = :u WHERE id = :o", u=brian, o=org["id"])

    status, _ = await _delete(api, "brian@example.com")

    assert status == 204
    assert api.scalar("SELECT count(*) FROM organizations WHERE id = :o", o=org["id"]) == 1
    assert api.scalar("SELECT created_by_id FROM organizations WHERE id = :o", o=org["id"]) is None
    activity = await api.get("ada@example.com", f"/api/v1/organizations/{org['id']}/activity")
    latest = activity.json()["items"][0]
    assert latest["action"] == "member.account_deleted"
    assert latest["person"] is None


async def test_a_token_still_valid_cannot_bring_the_account_back(api: Api) -> None:
    assert (await api.get("ada@example.com", ME)).status_code == 200
    assert (await _delete(api, "ada@example.com"))[0] == 204

    response = await api.get("ada@example.com", ME)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "account_deleted"
    assert _users(api) == 0


async def test_name_and_address_leave_the_activity_and_invitations(api: Api) -> None:
    org = await api.create_org("ada@example.com")
    await api.add_member(org["id"], "brian@example.com", "member")
    brian = api.user_id("brian@example.com")
    api.execute("UPDATE users SET full_name = 'Brian Otieno' WHERE id = :u", u=brian)
    api.execute(
        "INSERT INTO audit_logs (org_id, actor_user_id, actor_name, action, resource_type, details)"
        " VALUES (:o, :u, 'Brian Otieno', 'agent.created', 'agent', '{}')",
        o=org["id"],
        u=brian,
    )
    api.execute(
        "INSERT INTO audit_logs (org_id, action, resource_type, details) VALUES "
        "(:o, 'invitation.created', 'invitation', :d)",
        o=org["id"],
        d=json.dumps({"email": "Brian@Example.com", "role": "member"}),
    )
    api.execute(
        "INSERT INTO audit_logs (org_id, action, resource_type, resource_id, details) VALUES "
        "(:o, 'member.role_changed', 'user', :u, :d)",
        o=org["id"],
        u=str(brian),
        d=json.dumps({"name": "Brian Otieno", "from": "member", "to": "admin"}),
    )
    api.execute(
        "INSERT INTO organization_invitations (org_id, email, role, token_hash, expires_at) "
        "VALUES (:o, 'brian@example.com', 'member', :h, now() + interval '1 day')",
        o=org["id"],
        h=uuid.uuid4().hex + uuid.uuid4().hex,
    )

    assert (await _delete(api, "brian@example.com"))[0] == 204

    text_of_log = api.scalar(
        "SELECT string_agg(coalesce(actor_name, '') || details::text, ' ') FROM audit_logs"
    )
    assert "Brian" not in text_of_log
    assert "brian@" not in text_of_log.lower()
    assert api.scalar("SELECT count(*) FROM organization_invitations") == 0
    # What was done stays: only who did it is gone.
    assert api.scalar("SELECT count(*) FROM audit_logs WHERE action = 'agent.created'") == 1


async def test_the_sign_in_account_goes_where_supabase_keeps_it(api: Api) -> None:
    api.execute("CREATE SCHEMA auth")
    api.execute("CREATE TABLE auth.users (id uuid PRIMARY KEY)")
    assert (await api.get("ada@example.com", ME)).status_code == 200
    api.execute("INSERT INTO auth.users VALUES (:u)", u=api.user_id("ada@example.com"))

    assert (await _delete(api, "ada@example.com"))[0] == 204

    assert api.scalar("SELECT count(*) FROM auth.users") == 0


async def test_without_a_signed_in_person_the_database_deletes_nobody(
    api: Api, runtime_url: str
) -> None:
    assert (await api.get("ada@example.com", ME)).status_code == 200
    runtime = create_engine(runtime_url)
    try:
        with pytest.raises(DBAPIError), runtime.begin() as conn:
            conn.execute(text("SELECT app_delete_current_user()"))
    finally:
        runtime.dispose()
    assert _users(api) == 1
