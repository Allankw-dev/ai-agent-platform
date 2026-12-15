"""Attacks on every route: reaching another organization, and acting above one's role.

Both sweeps walk the API's own list of routes, so a route added later is attacked without anyone
remembering to add it here. The victim organization has a row in every tenant table (see
`seed.py`), so each route is tried with real ids of real things that belong to someone else.

What must happen (docs/roles.md, docs/tenancy.md):
- Someone outside an organization gets 404 for every one of its routes, learns nothing from the
  answer, and changes nothing.
- Inside their own organization, nobody reaches another organization's things by putting that
  organization's ids into their own organization's routes.
- A member changes nothing; a developer cannot do what only owners and admins may.
"""

import asyncio
import re
import uuid
from collections.abc import Iterable
from typing import Any

import httpx
import pytest
from sqlalchemy import text

from app.main import app
from tests.integration.api_helpers import Api
from tests.integration.seed import TENANT_TABLES, OrgData, seed_org, seed_tool

pytestmark = pytest.mark.usefixtures("queue")

ATTACKER = "mallory@elsewhere.example.com"
MEMBER = "member@victim.example.com"
DEVELOPER = "developer@victim.example.com"
WRITES = {"POST", "PUT", "PATCH", "DELETE"}
REFUSED = {403, 404}
# Longer than any honest answer takes; a stream that opened for an attacker would hang here.
TIMEOUT_S = 10

SPEC = app.openapi()
ROUTES: list[tuple[str, str]] = sorted(
    (method.upper(), path) for path, operations in SPEC["paths"].items() for method in operations
)
ORG_ROUTES = [(m, p) for m, p in ROUTES if p.startswith("/api/v1/organizations/{org_id}")]

# Where each id in a path comes from: one row of the victim's, by table.
CHILD_TABLES = {
    "agent_id": "agents",
    "run_id": "agent_runs",
    "deployment_id": "deployments",
    "key_id": "api_keys",
    "schedule_id": "schedules",
    "integration_id": "integrations",
    "approval_id": "approvals",
    "webhook_id": "webhooks",
    "invitation_id": "organization_invitations",
}

# What docs/roles.md reserves for owners and admins (a developer must be refused all of it).
OWNER_AND_ADMIN_ONLY = [
    ("PATCH", "/api/v1/organizations/{org_id}"),
    ("DELETE", "/api/v1/organizations/{org_id}"),
    ("PATCH", "/api/v1/organizations/{org_id}/members/{user_id}"),
    ("DELETE", "/api/v1/organizations/{org_id}/members/{user_id}"),
    ("GET", "/api/v1/organizations/{org_id}/invitations"),
    ("POST", "/api/v1/organizations/{org_id}/invitations"),
    ("DELETE", "/api/v1/organizations/{org_id}/invitations/{invitation_id}"),
    ("GET", "/api/v1/organizations/{org_id}/api-keys"),
    ("POST", "/api/v1/organizations/{org_id}/api-keys"),
    ("GET", "/api/v1/organizations/{org_id}/api-keys/{key_id}"),
    ("POST", "/api/v1/organizations/{org_id}/api-keys/{key_id}/rotate"),
    ("POST", "/api/v1/organizations/{org_id}/api-keys/{key_id}/revoke"),
    ("POST", "/api/v1/organizations/{org_id}/run-controls/stop"),
    ("POST", "/api/v1/organizations/{org_id}/run-controls/resume"),
    ("POST", "/api/v1/organizations/{org_id}/approvals/{approval_id}/approve"),
    ("POST", "/api/v1/organizations/{org_id}/approvals/{approval_id}/reject"),
    ("PUT", "/api/v1/organizations/{org_id}/approval-settings"),
    ("POST", "/api/v1/organizations/{org_id}/approval-settings/test"),
    ("POST", "/api/v1/organizations/{org_id}/integrations"),
    ("PATCH", "/api/v1/organizations/{org_id}/integrations/{integration_id}"),
    ("DELETE", "/api/v1/organizations/{org_id}/integrations/{integration_id}"),
    ("PUT", "/api/v1/organizations/{org_id}/integrations/{integration_id}/credential"),
    ("DELETE", "/api/v1/organizations/{org_id}/integrations/{integration_id}/credential"),
    ("PUT", "/api/v1/organizations/{org_id}/limits"),
    ("DELETE", "/api/v1/organizations/{org_id}/limits"),
]
# What docs/roles.md keeps from members, beyond every change (a member changes nothing).
HIDDEN_FROM_MEMBERS = [
    ("GET", "/api/v1/organizations/{org_id}/approvals"),
    ("GET", "/api/v1/organizations/{org_id}/approvals/{approval_id}"),
    ("GET", "/api/v1/organizations/{org_id}/approval-settings"),
    ("GET", "/api/v1/organizations/{org_id}/activity"),
    ("GET", "/api/v1/organizations/{org_id}/integrations"),
    ("GET", "/api/v1/organizations/{org_id}/integrations/{integration_id}"),
    ("GET", "/api/v1/organizations/{org_id}/integrations/{integration_id}/models"),
    ("GET", "/api/v1/organizations/{org_id}/usage"),
    ("GET", "/api/v1/organizations/{org_id}/limits"),
    ("GET", "/api/v1/organizations/{org_id}/invitations"),
    ("GET", "/api/v1/organizations/{org_id}/api-keys"),
    ("GET", "/api/v1/organizations/{org_id}/api-keys/{key_id}"),
]


def _seed(api: Api, slug: str) -> OrgData:
    with api.owner.begin() as conn:
        tool = conn.execute(text("SELECT id FROM tools WHERE key = 'test.probe'")).scalar()
        return seed_org(conn, slug, tool or seed_tool(conn))


def _ids(api: Api, org: OrgData) -> dict[str, str]:
    ids = {"org_id": str(org.org), "user_id": str(org.user), "number": "1"}
    for param, table in CHILD_TABLES.items():
        ids[param] = str(api.scalar(f"SELECT id FROM {table} WHERE org_id = :o LIMIT 1", o=org.org))
    return ids


def _fingerprint(api: Api, org_id: uuid.UUID) -> dict[str, str]:
    """A hash of every row the organization owns, table by table, and of the organization."""
    tables = {t: f"SELECT * FROM {t} WHERE org_id = :o" for t in TENANT_TABLES}
    tables["organizations"] = "SELECT * FROM organizations WHERE id = :o"
    return {
        name: api.scalar(
            f"SELECT md5(coalesce(string_agg(r::text, '|' ORDER BY r::text), '')) FROM ({sql}) r",
            o=org_id,
        )
        for name, sql in tables.items()
    }


def _example(schema: dict[str, Any]) -> Any:
    """The smallest value the API's own description accepts, so the route gets past its checks."""
    if "$ref" in schema:
        return _example(SPEC["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]])
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            options = [o for o in schema[key] if o.get("type") != "null"]
            return _example(options[0]) if options else None
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    if "default" in schema:
        return schema["default"]
    kind = schema.get("type")
    if kind == "object":
        return {name: _example(schema["properties"][name]) for name in schema.get("required", [])}
    if kind == "array":
        return [_example(schema["items"])] * schema.get("minItems", 0)
    if kind in ("integer", "number"):
        return max(1, schema.get("minimum", 1))
    if kind == "boolean":
        return False
    if schema.get("format") == "uuid":
        return str(uuid.uuid4())
    return "x" * max(1, schema.get("minLength", 1))


def _body(method: str, template: str) -> Any:
    operation = SPEC["paths"][template][method.lower()]
    content = operation.get("requestBody", {}).get("content", {}).get("application/json")
    if content is None:
        return {} if method in WRITES else None
    body = _example(content["schema"])
    if method == "PATCH" and body == {}:
        # A change must change something: send the name, which every editable thing has.
        body = {"name": "Renamed by an attacker"}
    return body


def _fill(path: str, ids: dict[str, str]) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: ids[m.group(1)], path)


async def _call(
    api: Api, email: str, method: str, path: str, template: str
) -> httpx.Response | None:
    body = _body(method, template)
    try:
        return await asyncio.wait_for(
            api.request(email, method, path, json=body), timeout=TIMEOUT_S
        )
    except TimeoutError:
        return None


def _leaks(response: httpx.Response, secrets: Iterable[str], path: str) -> list[str]:
    """Victim ids or names in an answer, other than ones the caller put in the address itself."""
    return [s for s in secrets if s in response.text and s not in path]


async def _victim(api: Api) -> tuple[OrgData, dict[str, str], list[str]]:
    victim = _seed(api, "victim-co")
    ids = _ids(api, victim)
    secrets = [v for k, v in ids.items() if k != "number"] + ["victim-co", "bot-prod"]
    return victim, ids, secrets


async def test_an_outsider_gets_404_from_every_route_of_another_organization(api: Api) -> None:
    victim, ids, secrets = await _victim(api)
    await api.create_org(ATTACKER, "Elsewhere Ltd")
    before = _fingerprint(api, victim.org)

    problems = []
    for method, template in ORG_ROUTES:
        path = _fill(template, ids)
        response = await _call(api, ATTACKER, method, path, template)
        if response is None:
            problems.append(f"{method} {template}: no answer within {TIMEOUT_S}s")
        elif response.status_code != 404:
            problems.append(f"{method} {template}: {response.status_code} {response.text[:120]}")
        elif leaked := _leaks(response, secrets, path):
            problems.append(f"{method} {template}: answer names {leaked}")

    assert problems == []
    assert _fingerprint(api, victim.org) == before


async def test_own_routes_never_reach_another_organizations_things(api: Api) -> None:
    """The attacker owns an organization and puts the victim's ids into its routes."""
    victim, ids, secrets = await _victim(api)
    own = await api.create_org(ATTACKER, "Elsewhere Ltd")
    before = _fingerprint(api, victim.org)

    problems, not_reached = [], []
    for method, template in ORG_ROUTES:
        has_child = template.count("{") > 1
        # Changing the attacker's own organization as a whole proves nothing about the victim.
        if method in WRITES and not has_child:
            continue
        path = _fill(template, {**ids, "org_id": own["id"]})
        response = await _call(api, ATTACKER, method, path, template)
        if response is None:
            problems.append(f"{method} {template}: no answer within {TIMEOUT_S}s")
            continue
        status = response.status_code
        if has_child and status == 422:
            not_reached.append(f"{method} {template}")
        elif has_child and status != 404:
            problems.append(f"{method} {template}: {status} {response.text[:120]}")
        elif leaked := _leaks(response, secrets, path):
            problems.append(f"{method} {template}: answer names {leaked}")

    assert problems == []
    assert not_reached == [], "refused the body before looking up the id:\n" + "\n".join(
        not_reached
    )
    assert _fingerprint(api, victim.org) == before


async def _insiders(api: Api) -> tuple[OrgData, dict[str, str]]:
    home = _seed(api, "home-co")
    await api.add_member(str(home.org), MEMBER, "member")
    await api.add_member(str(home.org), DEVELOPER, "developer")
    return home, _ids(api, home)


async def test_a_member_changes_nothing_and_sees_only_what_members_may(api: Api) -> None:
    home, ids = await _insiders(api)
    before = _fingerprint(api, home.org)

    attempts = [r for r in ORG_ROUTES if r[0] in WRITES] + HIDDEN_FROM_MEMBERS
    problems = []
    for method, template in attempts:
        response = await _call(api, MEMBER, method, _fill(template, ids), template)
        status = None if response is None else response.status_code
        if status not in REFUSED:
            problems.append(f"{method} {template}: {status}")

    assert problems == []
    assert _fingerprint(api, home.org) == before


async def test_a_developer_cannot_do_what_owners_and_admins_keep(api: Api) -> None:
    home, ids = await _insiders(api)
    before = _fingerprint(api, home.org)

    problems = []
    for method, template in OWNER_AND_ADMIN_ONLY:
        response = await _call(api, DEVELOPER, method, _fill(template, ids), template)
        status = None if response is None else response.status_code
        if status not in REFUSED:
            problems.append(f"{method} {template}: {status}")

    assert problems == []
    assert _fingerprint(api, home.org) == before


def test_the_lists_above_name_real_routes() -> None:
    """A renamed route must not quietly drop out of the role checks."""
    assert set(OWNER_AND_ADMIN_ONLY) <= set(ROUTES)
    assert set(HIDDEN_FROM_MEMBERS) <= set(ROUTES)
    assert len(ORG_ROUTES) > 80


OWNER = "owner@home.example.com"
PLANTED_TOKEN = "xoxb-9999-PLANTED-never-shown-again"


async def test_a_saved_secret_never_comes_back_from_any_route_or_record(
    api: Api, vault_key: str
) -> None:
    """Save or rotate every kind of secret, then read everything an owner can read."""
    home = _seed(api, "home-co")
    await api.add_member(str(home.org), OWNER, "owner")
    ids = _ids(api, home)
    base = f"/api/v1/organizations/{home.org}"

    saved = await api.put(
        OWNER,
        f"{base}/integrations/{ids['integration_id']}/credential",
        json={"secret": PLANTED_TOKEN},
    )
    assert saved.status_code == 200, saved.text
    hook = await api.post(OWNER, f"{base}/webhooks/{ids['webhook_id']}/rotate-secret")
    key = await api.post(OWNER, f"{base}/api-keys/{ids['key_id']}/rotate")
    assert hook.status_code == 200 and key.status_code == 201, (hook.text, key.text)
    # Each is shown once, to the person who made it; after that, never again.
    planted = [PLANTED_TOKEN, hook.json()["secret"], key.json()["secret"]]

    problems = []
    for method, template in ORG_ROUTES:
        if method != "GET" or template.endswith("/stream"):
            continue
        response = await _call(api, OWNER, method, _fill(template, ids), template)
        if response is None:
            problems.append(f"{template}: no answer")
        elif any(secret in response.text for secret in planted):
            problems.append(f"{template}: shows a secret")
    for table in TENANT_TABLES:
        rows = api.scalar(
            f"SELECT coalesce(string_agg(r::text, '|'), '') FROM {table} r WHERE org_id = :o",
            o=home.org,
        )
        if any(secret in rows for secret in planted):
            problems.append(f"table {table} holds a secret in plain text")

    assert problems == []
