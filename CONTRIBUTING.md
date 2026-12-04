# Contributing to AI Agent Platform

Thanks for helping. This is a small project, so for anything larger than a bug fix, please open an issue first
to agree on the approach.

Contributions are licensed under the [Apache License 2.0](LICENSE). Security problems go through
[`SECURITY.md`](SECURITY.md), never a public issue. Never commit secrets, `.env` files or personal data.

## Set up

```bash
cp .env.example .env
docker compose up --build        # API :8000, web :3000
docker compose exec api alembic upgrade head
```

Backend uses Python 3.12 with `uv`; the frontend uses Node 22. See `CLAUDE.md` and `docs/` for the architecture
and the rules every change must follow (tenant isolation, approvals, secrets).

## Before you open a pull request

Run the checks CI runs:

```bash
cd backend && uv run ruff check . && uv run mypy app tests && docker compose exec api pytest
cd frontend && npm run lint && npm run typecheck && npm run format:check && npm test && npm run build
```

Every change to a database model needs a migration (`alembic check` in CI enforces this).

## Pull requests
- Keep each PR small and focused, with a short description of what changed and why.
- Add or update tests for behaviour you change.
- Do not include unrelated formatting changes.
- Never include real credentials, even in tests; use obviously fake values.
