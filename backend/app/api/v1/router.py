from fastapi import APIRouter

from app.api.v1 import (
    activity,
    agents,
    ai_status,
    api_keys,
    approval_settings,
    approvals,
    auth,
    deployment_api,
    deployments,
    health,
    integrations,
    invitations,
    organizations,
    quotas,
    run_controls,
    runs,
    schedules,
    setup,
    tools,
    webhook_hooks,
    webhooks,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(invitations.router)
api_router.include_router(agents.router)
api_router.include_router(runs.router)
api_router.include_router(deployments.router)
api_router.include_router(api_keys.router)
api_router.include_router(schedules.router)
api_router.include_router(deployment_api.router)
api_router.include_router(run_controls.router)
api_router.include_router(integrations.router)
api_router.include_router(ai_status.router)
api_router.include_router(setup.router)
api_router.include_router(activity.router)
api_router.include_router(approvals.router)
api_router.include_router(approval_settings.router)
api_router.include_router(tools.router)
api_router.include_router(quotas.router)
api_router.include_router(webhooks.router)
api_router.include_router(webhook_hooks.router)
