# Deployments (Phase 6A)

A **deployment** publishes one version of an agent under a stable name. It always runs the version
in its newest release, so editing the agent, even saving a new current version, changes nothing for
a deployment until someone publishes that version to it. This is what will make it safe to point
unattended triggers (API calls from 6B, schedules, webhooks; 6C and 6D) at an agent.

## Model

- `deployments`: organization, agent, `slug` (unique per organization, lowercase letters, digits and
  hyphens, up to 63 characters, never changes), `name`, `status`.
- `deployment_releases`: every publishing of a version to a deployment, numbered `sequence` 1, 2, 3.
  The highest is current. **Append-only**: the application database role has no `UPDATE` or `DELETE`
  on it (a test proves this), so history cannot be rewritten.
- `agent_runs.deployment_id`: set when a run was started through a deployment.

Status is `active`, `paused` or `retired`. A deployment is never deleted: retiring is permanent and
its slug stays reserved.

## Operations

All under `/api/v1/organizations/{org}/deployments`. Everyone in the organization can read; owners,
admins and developers (`deployments:manage`) can change.

| Request | What it does |
|---|---|
| `POST` | Publish an agent's current version (or a chosen one) as release 1. Slug from the name if not given. |
| `GET`, `GET /{id}` | List (filter by agent or status) and read, with the version it runs now. |
| `PATCH /{id}` | Rename. The slug does not change. |
| `POST /{id}/releases` | Publish another version of the same agent. Refused if it is already the current one. |
| `POST /{id}/rollback` | Go back: publishes the version of an earlier release again (the previous one by default) as a **new** release marked `rollback`. |
| `GET /{id}/releases` | The history, newest first. |
| `POST /{id}/pause`, `/resume` | A paused deployment refuses new runs (`409 deployment_paused`) but can still be fixed: publish or roll back while paused. |
| `POST /{id}/retire` | Permanent (`409 deployment_retired` for everything afterwards). |
| `POST /{id}/runs` | Start a run of the version the deployment runs now. Needs `runs:create`. Supports `Idempotency-Key` like the agent run endpoint. |

A run through a deployment records the version it ran (`agent_version_id`) and the deployment
(`deployment_id`); `GET /runs?deployment_id=` lists them. A run already started keeps its version
when the deployment moves on.

## Rules worth knowing

- Concurrent publishes to one deployment are serialized by a row lock, so release numbers never
  collide. Publishing the same version twice at once gives one release and one
  `409 version_already_current`.
- The organization's **emergency stop** applies: a stopped organization refuses runs through a
  deployment like any other (`409 org_runs_stopped`).
- An Idempotency-Key used for an agent run cannot be reused for a deployment run, nor for another
  deployment (`409 idempotency_key_reused`).
- **Deleting an agent retires its deployments** in the same transaction (audited with
  `reason: agent_deleted`). A disabled agent cannot be run through a deployment either
  (`409 agent_not_runnable`).
- The paused or retired check and the creation of the run are separate steps, so a run started in
  the instant a deployment is being paused can still go through. Pausing is an operational control,
  not a security boundary; the emergency stop is the hard one.
- At most 100 deployments per organization (a constant in `services/deployments.py`).
- Audited: `deployment.created`, `.updated`, `.released` (with `action` publish or rollback),
  `.paused`, `.resumed`, `.retired`.

## Not in 6A

Programs can call a deployment with an API key since 6B (see `docs/api-keys.md`); schedules run a
deployment on a cron schedule since 6C (see `docs/schedules.md`); webhooks come in 6D. There is no screen for renaming (the API supports it) and no per-organization limit
setting for the number of deployments.
