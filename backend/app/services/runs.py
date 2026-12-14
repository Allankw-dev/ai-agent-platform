import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import structlog
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.context import (
    ApiKeyContext,
    OrgContext,
    Principal,
    ScheduleContext,
    WebhookContext,
    actor_user_id,
)
from app.core.config import get_settings
from app.core.errors import ApiError
from app.db.tenancy import use_tenant
from app.engine.limits import effective_limits
from app.models.enums import AgentStatus, LLMProvider, RunEventType, RunStatus, RunTrigger
from app.models.runs import AgentRun, RunStep
from app.repositories import agents as agent_repo
from app.repositories import approvals as approval_repo
from app.repositories import run_events
from app.repositories import runs as run_repo
from app.schemas.run import RunCreate, RunDetail, RunRead, RunStepRead
from app.services import approvals as approval_service
from app.services import audit
from app.services import quotas as quota_service

log = structlog.get_logger()

# Hands a queued run to a worker: (run_id, org_id). Replaceable in tests.
Dispatcher = Callable[[uuid.UUID, uuid.UUID], Awaitable[None]]

RUNNABLE = (AgentStatus.DRAFT, AgentStatus.ACTIVE)


@dataclass(frozen=True)
class DeploymentTarget:
    """A run started through a deployment: its agent, and the version the deployment pins."""

    deployment_id: uuid.UUID
    agent_id: uuid.UUID
    agent_version_id: uuid.UUID


MAX_IDEMPOTENCY_KEY = 200


async def celery_dispatcher(run_id: uuid.UUID, org_id: uuid.UUID) -> None:
    from app.workers.tasks import execute_run_task

    # `.delay` talks to the broker synchronously, so keep it off the event loop.
    await asyncio.to_thread(execute_run_task.delay, str(run_id), str(org_id))


def provider_ready(provider: LLMProvider) -> bool:
    """Fail fast at the API instead of queueing a run that can only fail in the worker."""
    settings = get_settings()
    if provider.value not in settings.enabled_llm_providers:
        return False
    if provider is LLMProvider.GEMINI:
        return settings.gemini_api_key is not None
    return False


def run_read(run: AgentRun, version_number: int, agent_name: str) -> RunRead:
    return RunRead(
        id=run.id,
        agent_id=run.agent_id,
        agent_name=agent_name,
        agent_version_id=run.agent_version_id,
        agent_version=version_number,
        deployment_id=run.deployment_id,
        status=run.status,
        trigger=run.trigger,
        input=run.input,
        output=run.output,
        error=run.error,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        cost_usd=float(run.cost_usd),
        attempt=run.attempt,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )


def step_read(step: RunStep) -> RunStepRead:
    return RunStepRead(
        id=step.id,
        sequence=step.sequence,
        step_type=step.step_type,
        status=step.status,
        name=step.name,
        tool_key=step.tool_key,
        input=step.input,
        output=step.output,
        error=step.error,
        input_tokens=step.input_tokens,
        output_tokens=step.output_tokens,
        attempts=step.attempts,
        started_at=step.started_at,
        finished_at=step.finished_at,
    )


async def reap_orphaned_runs(session: AsyncSession, ctx: Principal) -> None:
    """Keep runs honest on reads, without committing the request's transaction.

    Closes runs whose worker is gone, and expires approvals nobody decided in time (which stops
    their runs), so a run list never shows a stale "waiting" or "running".
    """
    await approval_service.sweep(session, ctx)
    cutoff = run_repo.orphan_cutoff(get_settings().agent_timeout_ceiling_seconds)
    maintenance_sessions = async_sessionmaker(bind=session.bind, expire_on_commit=False)
    async with maintenance_sessions() as maintenance_session:
        await use_tenant(maintenance_session, user_id=actor_user_id(ctx), org_id=ctx.org_id)
        if await run_repo.fail_orphaned(maintenance_session, ctx.org_id, started_before=cutoff):
            await maintenance_session.commit()


async def get_run_of_deployment(
    session: AsyncSession, ctx: ApiKeyContext, deployment_id: uuid.UUID, run_id: uuid.UUID
) -> RunRead:
    """A run as an API caller sees it. It must have been started through that deployment."""
    await reap_orphaned_runs(session, ctx)
    run = await run_repo.get(session, ctx.org_id, run_id)
    if run is None or run.deployment_id != deployment_id:
        raise ApiError(404, "run_not_found", "Run not found.")
    number, agent_name = await run_repo.labels(session, run)
    return run_read(run, number, agent_name)


async def require_run_of_deployment(
    session: AsyncSession, ctx: ApiKeyContext, deployment_id: uuid.UUID, run_id: uuid.UUID
) -> None:
    run = await run_repo.get(session, ctx.org_id, run_id)
    if run is None or run.deployment_id != deployment_id:
        raise ApiError(404, "run_not_found", "Run not found.")


async def get_run_detail(session: AsyncSession, ctx: OrgContext, run_id: uuid.UUID) -> RunDetail:
    await reap_orphaned_runs(session, ctx)
    run = await run_repo.get(session, ctx.org_id, run_id)
    if run is None:
        raise ApiError(404, "run_not_found", "Run not found.")
    number, agent_name = await run_repo.labels(session, run)
    steps = await run_repo.list_steps(session, run.id)
    waiting = None
    if run.status is RunStatus.AWAITING_APPROVAL:
        pending = await approval_repo.pending_for_run(session, run.id)
        if pending is not None:
            row = await approval_repo.get_row(session, ctx.org_id, pending.id)
            waiting = approval_service.summary_of(row) if row else None
    return RunDetail(
        **run_read(run, number, agent_name).model_dump(),
        steps=[step_read(s) for s in steps],
        pending_approval=waiting,
    )


async def create_run(
    session: AsyncSession,
    ctx: Principal,
    agent_id: uuid.UUID,
    body: RunCreate,
    idempotency_key: str | None,
    dispatch: Dispatcher,
    *,
    deployment: DeploymentTarget | None = None,
    trigger: RunTrigger | None = None,
    trigger_ref: uuid.UUID | None = None,
) -> tuple[RunRead, bool]:
    """Queue a run of the agent's current version, or of the version a deployment pins.

    Returns (run, created).
    """
    deployment_id = deployment.deployment_id if deployment else None
    if idempotency_key is not None and not (0 < len(idempotency_key) <= MAX_IDEMPOTENCY_KEY):
        raise ApiError(422, "invalid_idempotency_key", "The Idempotency-Key header is invalid.")

    if idempotency_key:
        existing = await run_repo.get_by_idempotency_key(session, ctx.org_id, idempotency_key)
        if existing is not None:
            return await _existing(session, existing, agent_id, deployment_id), False

    agent = await agent_repo.get(session, ctx.org_id, agent_id)
    if agent is None:
        raise ApiError(404, "agent_not_found", "Agent not found.")
    version_id = deployment.agent_version_id if deployment else agent.current_version_id
    if agent.status not in RUNNABLE or version_id is None:
        raise ApiError(409, "agent_not_runnable", "Only draft or active agents can be run.")
    version = await agent_repo.get_version_by_id(session, ctx.org_id, version_id)
    if version is None:  # pragma: no cover - the foreign key makes this impossible
        raise ApiError(409, "agent_not_runnable", "The agent has no version to run.")
    if not provider_ready(version.provider):
        raise ApiError(
            503,
            "ai_not_configured",
            f"The {version.provider.value} provider is not configured on this platform.",
        )

    # An approval nobody decided in time must not hold quota. Runs started by a schedule or a
    # webhook may have nobody reading pages, so the clock is checked here too, before the lock.
    await approval_service.sweep(session, ctx)

    # The organization's limits are checked and this run's share reserved under one lock, in the
    # same transaction that inserts the run, so simultaneous starts cannot exceed them.
    reservation = await quota_service.reserve_for_run(
        session, ctx.org_id, effective_limits(version.limits, get_settings()), version.model
    )
    run = AgentRun(
        org_id=ctx.org_id,
        agent_id=agent.id,
        agent_version_id=version_id,
        deployment_id=deployment_id,
        status=RunStatus.QUEUED,
        trigger=trigger or RunTrigger(body.trigger),
        trigger_ref=trigger_ref,
        reserved_tokens=reservation.tokens,
        reserved_cost_usd=reservation.cost_usd,
        input={"message": body.message},
        idempotency_key=idempotency_key or None,
        created_by_id=actor_user_id(ctx),
    )
    try:
        async with session.begin_nested():
            session.add(run)
            await session.flush()
    except IntegrityError:
        # Two requests with the same key raced; the other one won.
        existing = (
            await run_repo.get_by_idempotency_key(session, ctx.org_id, idempotency_key)
            if idempotency_key
            else None
        )
        if existing is None:
            raise
        return await _existing(session, existing, agent_id, deployment_id), False

    await run_events.emit(session, run.id, RunEventType.QUEUED)
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=actor_user_id(ctx),
        action="run.created",
        resource_type="run",
        resource_id=run.id,
        details={
            "agent_id": str(agent.id),
            "trigger": (trigger or RunTrigger(body.trigger)).value,
            **({"api_key_id": str(ctx.key_id)} if isinstance(ctx, ApiKeyContext) else {}),
            **({"schedule_id": str(ctx.schedule_id)} if isinstance(ctx, ScheduleContext) else {}),
            **({"webhook_id": str(ctx.webhook_id)} if isinstance(ctx, WebhookContext) else {}),
            **({"deployment_id": str(deployment_id)} if deployment_id else {}),
        },
    )
    await session.commit()  # the worker must be able to see the run before it is dispatched

    try:
        await dispatch(run.id, ctx.org_id)
    except Exception as exc:
        log.exception("runs.dispatch_failed", run_id=str(run.id))
        # Free the idempotency key so the caller can simply retry.
        failed = await session.execute(
            update(AgentRun)
            .where(AgentRun.id == run.id, AgentRun.status == RunStatus.QUEUED)
            .values(
                status=RunStatus.FAILED, error="The run could not be queued.", idempotency_key=None
            )
            .returning(AgentRun.id)
        )
        if failed.first() is not None:
            await run_events.emit(
                session, run.id, RunEventType.FINISHED, {"status": RunStatus.FAILED.value}
            )
        await session.commit()
        raise ApiError(503, "queue_unavailable", "The run could not be queued. Try again.") from exc

    number, agent_name = await run_repo.labels(session, run)
    return run_read(run, number, agent_name), True


async def _existing(
    session: AsyncSession, run: AgentRun, agent_id: uuid.UUID, deployment_id: uuid.UUID | None
) -> RunRead:
    if run.agent_id != agent_id:
        raise ApiError(
            409, "idempotency_key_reused", "That Idempotency-Key was used for a different agent."
        )
    if run.deployment_id != deployment_id:
        raise ApiError(
            409,
            "idempotency_key_reused",
            "That Idempotency-Key was used for a different deployment.",
        )
    number, agent_name = await run_repo.labels(session, run)
    return run_read(run, number, agent_name)


async def cancel_run(session: AsyncSession, ctx: OrgContext, run_id: uuid.UUID) -> RunRead:
    run = await run_repo.get(session, ctx.org_id, run_id)
    if run is None:
        raise ApiError(404, "run_not_found", "Run not found.")
    if not await run_repo.cancel(session, ctx.org_id, run_id):
        raise ApiError(409, "run_not_cancellable", "This run has already finished.")
    # Nobody should be asked to approve an action of a run that no longer exists.
    for approval_id in await approval_repo.cancel_for_run(session, ctx.org_id, run_id):
        await audit.record(
            session,
            org_id=ctx.org_id,
            actor_id=ctx.user.id,
            action="approval.cancelled",
            resource_type="approval",
            resource_id=approval_id,
            details={"run_id": str(run_id)},
        )
    await run_repo.end_awaiting_steps(session, [run_id], approval_service.ENDED_STEP)
    await run_events.emit(session, run_id, RunEventType.CANCELLED)  # always the last event
    await audit.record(
        session,
        org_id=ctx.org_id,
        actor_id=ctx.user.id,
        action="run.cancelled",
        resource_type="run",
        resource_id=run_id,
    )
    await session.commit()
    await session.refresh(run)
    number, agent_name = await run_repo.labels(session, run)
    return run_read(run, number, agent_name)
