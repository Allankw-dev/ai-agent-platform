# Ackgate

**AI agents that ask before they act.**

A multi-tenant SaaS where businesses create AI agents that do real work (send Slack messages, call
HTTP APIs) through controlled integrations, with humans approving anything sensitive.

## How it works

1. **Create an agent**: name, instructions, a model on your own AI account (Gemini, OpenRouter, Groq, Mistral, DeepSeek, or another service with the same format), and
   the tools it may use.
2. **Run it**: by hand, through the API with an API key, on a schedule, or from a signed webhook.
3. **The engine loops**: the model asks to use a tool, the platform validates the request, checks
   permissions and policy, runs it, and feeds the result back until the task is done or a limit hits.
4. **Approvals**: sensitive actions pause the run until a person approves or rejects.
5. **Monitor**: every step, tool call, token and cost estimate is recorded and visible.

## Quick start

Requires Docker Desktop.

```
cp .env.example .env
docker compose up --build
docker compose exec api alembic upgrade head
```

To save integration secrets (**Connections** page), generate an encryption key once and put it in `.env`
as `CREDENTIAL_ENCRYPTION_KEY` (never commit it), then recreate the containers:

```
docker compose exec api python -m app.core.vault
docker compose up -d --force-recreate api worker
```

- Web: http://localhost:3000 (create an account at /register; status page at /status)
- API docs: http://localhost:8000/api/docs
- Ports in use by another program? Set `WEB_PORT`, `API_PORT`, `DB_PORT` or `REDIS_PORT` in `.env`
  (see `.env.example`) and run `docker compose up -d`. The links above then use your port.
- Tests: `docker compose exec api pytest`

## Run it on your own server

The whole product on one machine, sign-in included, with no account at any other service:
[docs/self-hosting.md](docs/self-hosting.md). To try it on your computer:

```bash
cd infrastructure/self-host
bash setup.sh http://localhost:8080
docker compose up -d --build
```

## Status

Phases 1 (foundation), 2 (accounts, organizations, roles, invitations), 3 (agents, engine, runs)
and 4 (tools and approvals) are complete. Phase 5 (run reliability and quotas) is built: 5A (a live event log and
streaming for runs), 5B (organization limits, daily quotas, usage and provider limits), 5C (crash
recovery: a lost worker's runs are taken over and finished, no action is ever carried out twice),
5D (error reporting and traces that never carry what a person typed, and an audit-coverage
check) and 5E (an emergency stop that cancels every open run of an organization and refuses new
ones until resumed). Phase 6 is in progress: 6A (deployments), 6B (API keys), 6C (schedules) and the
webhooks part of 6D are built. See `CLAUDE.md` for conventions and commands,
and `docs/` for the architecture, ER diagram and the design of each phase.

## Contributing and licence

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems
privately, as [SECURITY.md](SECURITY.md) explains.

Ackgate is free software under the GNU Affero General Public License, version 3 only
([LICENSE](LICENSE)). You may use, change and share it. If you run a changed version as a
service for others, you must offer them its source code under the same licence.

## Structure

- `backend/`: FastAPI, SQLAlchemy, Alembic, Celery workers
- `frontend/`: Next.js app
- `infrastructure/`: Docker and deployment config; `self-host/` is a complete server
- `docs/`: architecture, ER diagram
