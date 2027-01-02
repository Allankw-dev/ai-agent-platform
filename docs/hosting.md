# Hosting

Where each part of Ackgate runs, and how to set it up. Everything here is on free plans; each
can move to a paid plan, or to a server of our own, without code changes.

| Part | Where | Notes |
|---|---|---|
| Website | Vercel, `https://ackgate.vercel.app` | Hobby plan: not for commercial use. Move to Pro, or onto our own server, before charging. |
| Database and sign-in | Supabase, Frankfurt (eu-central-1) | The existing Ackgate project. |
| API, worker and scheduler | Render, Frankfurt, free plan | A stopgap, below. |
| Queue | Render Key Value, free plan | Same region as the API. |
| Monitoring | UptimeRobot (website and API), Sentry (`agent-platform-api`) | |

## The Render stopgap

`render.yaml` describes the backend: one free web service that runs the API, the worker and the
scheduler together (`backend/deploy/start-all.sh`, image `backend/Dockerfile.prod`), and a free
Key Value store for the queue. Render gives no free worker services, which is why the three share
one container; on a server of our own they run as three services, as in `docker-compose.yml`.

What the free plan means for people using Ackgate:

- **It sleeps after 15 minutes without visitors** and takes about a minute to wake. The
  UptimeRobot monitor calls the health check every 5 minutes, which keeps it awake (it uses about
  730 of the 750 free hours a month: keep only one free service in the Render workspace).
- **A tenth of a processor and 512 MB of memory.** Measured locally under the same limits
  (2026-12-19, fake AI, the load test's script with 5 people for 2.5 minutes): ready 70 seconds
  after starting; 283 MB in use when idle, 361 MB at most; 7 runs, 6 finished (7.1 s on average,
  21.3 s at most) and 1 waiting for approval, as it should. One run is worked on at a time
  (`WORKER_CONCURRENCY=1`). Fine for the first few businesses, not for many more.
- **The queue keeps nothing over a restart.** A run that was queued but not started when the
  queue restarts stays queued until crash recovery finds it (`RUN_RECOVERY_INTERVAL_SECONDS`).
- **Render may restart the service at any time**; crash recovery takes over runs in progress, as
  tested in `docs/launch-testing.md`, part 2.
- Outgoing mail ports are blocked (Ackgate sends no mail itself: Supabase sends sign-in mail).

### Database connection

Supabase's direct database address is IPv6 only and Render cannot reach it, so the server uses
Supabase's **session pooler** (IPv4), as the runtime role `agent_app`, never as `postgres`:

```
postgresql+psycopg://agent_app.<project ref>:<agent_app password>@aws-0-eu-central-1.pooler.supabase.com:5432/postgres
```

Copy the exact host from Supabase, **Connect**, **Session pooler**, and change the user from
`postgres.<ref>` to `agent_app.<ref>`. Session mode keeps one connection per client, which the
per-transaction `SET LOCAL app.org_id` needs; do not use the transaction pooler (port 6543). The
pools are kept small (`DB_POOL_SIZE=3`, `DB_MAX_OVERFLOW=2`) because the free pooler allows only
a few connections per project.

## Setting it up

Do these once, in order. Never paste a password or key into a chat, an issue or a commit.

1. **Supabase, settings.** Authentication, URL Configuration: Site URL
   `https://ackgate.vercel.app`; Redirect URLs `https://ackgate.vercel.app/**` (keep
   `http://localhost:3000/**` while the project is also used for development). Keep "Confirm
   email" on. Integrations, Data API: off.
2. **Supabase, runtime role.** SQL Editor: paste `infrastructure/supabase/setup.sql`, put a new
   password where it says, run it. Keep that password for `DATABASE_URL` only.
3. **Migrations, from your computer**, as the owner through the session pooler:

   ```powershell
   docker build -f backend/Dockerfile.prod -t ackgate-api backend
   $env:MIG = Read-Host "Session pooler address as postgres (from Supabase, Connect)"
   docker run --rm -e MIGRATION_DATABASE_URL=$env:MIG ackgate-api alembic upgrade head
   Remove-Item Env:MIG
   ```

   Use `postgresql+psycopg://` at the start of the address instead of `postgresql://`.
4. **Supabase, check.** SQL Editor: run `infrastructure/supabase/check.sql`. Every query must
   return no rows.
5. **Render.** New, Blueprint, connect the GitHub repository, branch `main`. Render reads
   `render.yaml` and asks for the values marked `sync: false`:
   - `DATABASE_URL`: the address above, as `agent_app`.
   - `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`: the same values as the website's
     `NEXT_PUBLIC_SUPABASE_URL` and publishable key.
   - `CREDENTIAL_ENCRYPTION_KEY`: a new key, made with
     `docker run --rm ackgate-api python -m app.core.vault`. Keep a copy somewhere safe (a
     password manager): if it is lost, saved connection secrets cannot be read again.
   - There is no platform AI key: in production each organization connects its own AI account
     (sharing one would need `GEMINI_API_KEY` and `SHARE_PLATFORM_AI_KEY=true` added by hand).
   - `SENTRY_DSN`: from Sentry, project `agent-platform-api`, Client Keys.
6. **Check the API.** `https://<service>.onrender.com/api/v1/health/ready` must answer
   `{"status":"ready",...}`.
7. **Vercel.** Set `NEXT_PUBLIC_API_URL` to `https://<service>.onrender.com` and redeploy (the
   page security policy picks the address up from it).
8. **UptimeRobot.** A monitor on `/api/v1/health/ready` every 5 minutes.

**The privacy policy and terms** name who runs the site. In Vercel, **Settings**, **Environment
Variables**, for Production, set `LEGAL_OPERATOR_NAME` (the operator's full name) and
`LEGAL_CONTACT_EMAIL` (the address people write to about their data). Set both **before** merging
the pull request that adds the pages: a production build without them stops, and the site that is
already live stays as it is. They are not secret, since the pages show them, but they are kept out
of the public code.

Render redeploys on every merge to `main` that changes `backend/`. Migrations are not run by
Render (the free plan has no pre-deploy step): run step 3 again before merging a pull request
that adds one.

## Backups

Supabase's free plan keeps none. Run `.\scripts\backup.ps1 -Setup` once: your computer then makes an
encrypted one every day and proves that it can be restored (`docs/backups.md`). Make one by hand with
`.\scripts\backup.ps1` before every migration.

## Moving to a server of our own

`infrastructure/self-host/` is a complete server, with its own database and sign-in
(`docs/self-hosting.md`). To move only the backend and keep Supabase, when the Oracle account works
(home region **Germany Central (Frankfurt)**, next to Supabase): copy its `api`, `worker`, `scheduler`,
`redis` and `proxy` into a compose file with the environment values Render has now; then point
`NEXT_PUBLIC_API_URL` at the new address and delete the Render services.
