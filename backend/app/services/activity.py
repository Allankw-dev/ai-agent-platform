"""The Activity page: the audit log, told in fields that are safe to show.

The log keeps more than people should see (details, addresses). Nothing is passed through: each
field below is picked by name and checked for its type.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.context import OrgContext
from app.core.errors import ApiError
from app.models.enums import OrgRole
from app.models.usage import AuditLog
from app.repositories import activity as activity_repo
from app.schemas.activity import ActivityAbout, ActivityItem, ActivityPage, ActivityThing

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_APPROVALS = ("approval.",)
_RUNS = ("run.", "org.runs_")


def _filter(about: ActivityAbout | None) -> tuple[tuple[str, ...], bool]:
    if about is ActivityAbout.APPROVALS:
        return _APPROVALS, False
    if about is ActivityAbout.RUNS:
        return _RUNS, False
    if about is ActivityAbout.SETTINGS:
        return (*_APPROVALS, *_RUNS), True  # whatever is left, so nothing can fall in between
    return (), False


def _position(entry: AuditLog) -> str:
    return f"{(entry.created_at - _EPOCH) // timedelta(microseconds=1)}.{entry.id}"


def _read_position(value: str) -> tuple[datetime, uuid.UUID]:
    micros, _, entry_id = value.partition(".")
    try:
        return _EPOCH + timedelta(microseconds=int(micros)), uuid.UUID(entry_id)
    except (ValueError, OverflowError) as exc:
        raise ApiError(422, "invalid_position", "This place in the list does not exist.") from exc


def _id(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _role(details: dict[str, Any]) -> OrgRole | None:
    value = details.get("to", details.get("role"))
    return OrgRole(value) if value in {role.value for role in OrgRole} else None


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _number(value: object) -> int | None:
    return value if isinstance(value, int) else None


async def read(
    session: AsyncSession,
    ctx: OrgContext,
    *,
    about: ActivityAbout | None,
    before: str | None,
    limit: int,
) -> ActivityPage:
    prefixes, exclude = _filter(about)
    entries = await activity_repo.entries(
        session,
        ctx.org_id,
        prefixes=prefixes,
        exclude=exclude,
        before=_read_position(before) if before is not None else None,
        limit=limit + 1,  # one more than asked, to know whether there is more
    )
    more = len(entries) > limit
    entries = entries[:limit]
    return ActivityPage(
        items=await _describe(session, ctx.org_id, entries),
        next=_position(entries[-1]) if more else None,
    )


async def _describe(
    session: AsyncSession, org_id: uuid.UUID, entries: list[AuditLog]
) -> list[ActivityItem]:
    """Find every name the page needs, one query per kind of thing, then write the lines."""
    about: dict[str, set[uuid.UUID]] = {}
    for entry in entries:
        if (thing := _id(entry.resource_id)) is not None:
            about.setdefault(entry.resource_type, set()).add(thing)

    approvals = await activity_repo.approvals(session, org_id, about.get("approval", set()))
    run_ids = about.get("run", set()) | {approval.run_id for approval in approvals.values()}
    runs = await activity_repo.runs(session, org_id, run_ids)
    agent_ids = about.get("agent", set()) | {run.agent_id for run in runs.values()}
    agents = await activity_repo.agents(session, org_id, agent_ids)
    nameless = {
        entry.actor_user_id for entry in entries if entry.actor_user_id and not entry.actor_name
    }
    people = await activity_repo.people(session, nameless | about.get("user", set()))
    names = {"user": people}
    for kind in ("deployment", "integration", "schedule", "webhook"):
        names[kind] = await activity_repo.named(session, org_id, kind, about.get(kind, set()))

    def agent(agent_id: uuid.UUID) -> ActivityThing:
        found = agents.get(agent_id)
        return ActivityThing(
            id=agent_id,
            name=found.name if found else None,
            exists=found is not None and not found.deleted,
        )

    def started(item: ActivityItem, run_id: uuid.UUID) -> None:
        item.run_id = run_id
        if (run := runs.get(run_id)) is not None:
            item.agent = agent(run.agent_id)

    def line(entry: AuditLog) -> ActivityItem:
        details = entry.details
        item = ActivityItem(
            id=entry.id,
            at=entry.created_at,
            action=entry.action,
            person=entry.actor_name
            or (people.get(entry.actor_user_id) if entry.actor_user_id else None),
            version=_number(details.get("version", details.get("to_version"))),
        )
        thing = _id(entry.resource_id)
        if thing is None:
            return item
        match entry.resource_type:
            case "agent":
                item.agent = agent(thing)
            case "run":
                started(item, thing)
                item.trigger = runs[thing].trigger if thing in runs else None
            case "approval":
                item.approval_id = thing
                item.has_note = details.get("has_note") is True
                if (approval := approvals.get(thing)) is not None:
                    item.tool_key, item.tool_name = approval.tool_key, approval.tool_name
                    item.waiting = approval.waiting
                    started(item, approval.run_id)
            case "user" | "invitation":
                item.role = _role(details)
                if entry.resource_type == "user":
                    item.subject = ActivityThing(
                        id=thing,
                        name=people.get(thing) or _text(details.get("name")),
                        exists=thing in people,
                    )
            case "deployment" | "integration" | "schedule" | "webhook" as kind:
                # The name now, or the one it had when it was deleted.
                name = names[kind].get(thing)
                item.subject = ActivityThing(
                    id=thing, name=name or _text(details.get("name")), exists=name is not None
                )
        return item

    return [line(entry) for entry in entries]
