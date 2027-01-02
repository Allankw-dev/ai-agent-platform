# Testing before launch

What was tested before Ackgate is offered to businesses, how, and what was found. It contains only
results that were measured. The plan was agreed on 2026-12-15:
1. security
2. load
3. crash recovery, backups, phones and browsers

This is our own testing. It is **not** an independent review (see "Still to do").

## 1. Security (2026-12-15)

Machine: the development computer (Windows 11, Docker Desktop), the Compose stack, a fresh database
for each test.

### Attacks written as tests (`backend/tests/integration/test_attacks.py`)
These tests walk the API's own list of routes (96 at the time of writing). A route added later is
attacked too, without anyone listing it. The victim organization has a row in every tenant table,
so each route is tried with the real ids of someone else's things. Each request gets a valid body,
built from the API's own description, so it reaches the id lookup instead of stopping at input
checks.

| Attack | Result |
|---|---|
| A signed-in outsider calls every route of another organization | 404 from all of them; the answers name nothing of the victim's; the victim's data is byte-for-byte unchanged |
| An owner puts another organization's ids (agents, runs, approvals, keys, webhooks, …) into their own organization's routes | 404 from all of them; nothing changed |
| A member calls every route that changes something, and every page members may not see | Refused from all of them; nothing changed |
| A developer calls everything `docs/roles.md` keeps for owners and admins | Refused from all of them; nothing changed |
| A Slack token, a webhook secret and an API key are saved or rotated, then every page an owner can read is read, and every tenant table is searched | None of the three appears in any answer or in plain text in any table |

Existing tests already cover the rest of the plan, and they pass in the full backend suite:

| Attack | Where |
|---|---|
| Sign-in tokens with no signature, `alg: none`, expired, or from another issuer or audience | `tests/test_security.py` |
| Tools aimed at private addresses, cloud metadata, redirects to unlisted hosts, names that resolve inside | `tests/test_netsafety.py`, `tests/test_http_tool.py`, `tests/integration/test_http_tool_engine.py` |
| Webhooks with a bad signature, an old timestamp, a replay, or racing copies | `tests/test_webhook_signature.py`, `tests/integration/test_webhooks.py` |
| Approving twice, approving after expiry, a separate approver, resuming twice | `tests/integration/test_approvals.py`, `test_approvals_rules.py` |
| Revoked API keys and keys used outside their scope | `tests/integration/test_api_keys.py` |
| Too many requests from one person; a body that is too large | `tests/test_http_guard.py` |
| Hostile text from outside (webhook data) | Marked as untrusted data in the agent's input (`test_webhooks.py`) |

**Hostile instructions in content.** No test can stop a model from being talked into *asking*. What
Ackgate guarantees is that it cannot *act* on its own. Slack messages and HTTP requests that change
something always pause for a person, whatever led the model to ask, and nothing is sent before
approval. This is tested in `test_slack_tool_db.py` and `test_http_tool_engine.py`, and the
database refuses a retry of such a tool.

### Scanners

| Scanner | Result |
|---|---|
| gitleaks, the whole git history (112 commits) | No secret on any branch. Two hits were test values (`sb_publishable_e2e_…`, `sk-live-VERY-SECRET-key-123`). **`.env` was found in local checkpoint snapshots made by an AI agent tool on 2026-11-27 and 28** (`refs/agents/…`). They are not on GitHub. The keys in them should be replaced and the snapshots deleted. |
| npm audit, the packages the web app ships | 0 |
| npm audit, developer tools | 8 (ESLint's helpers: `cross-spawn`, `minimatch`); fixed with `npm audit fix` |
| pip-audit, the 115 locked Python packages | `orjson` 3.13.0 has 4 reports (GHSA-gxwc-9pfr-x84p, GHSA-xx49-6mph-j9xm, GHSA-8w9h-qcf8-jg86, GHSA-x24x-6cph-g679), and no fixed version exists yet. It arrives through `langsmith` and `langgraph-sdk`. It is loaded but not used: across 90 tests that run agents, approvals and the run pages it was called 0 times (LangSmith tracing, its main user, is never switched on). |
| Trivy, the server image (high and critical) | 56 in Debian system packages, none critical; 6 have fixes (glibc, OpenSSL, zstd) that a rebuild with a fresh base picks up |
| Trivy, the web image | Debian 12 packages, plus npm's own bundled tools (`cross-spawn`, `pacote`, `sigstore`); this is the development image |

### OWASP ZAP (2026-12-18)

Run against throwaway copies, never a copy that holds real data. Reports are not kept in the repo.

| Scan | Result |
|---|---|
| API, signed in (`zap-api-scan.py` with the API's own OpenAPI description: 94 routes, 232 addresses), against the load test's stack (development mode, fake AI) | 0 failures, 118 checks passed, 2 low warnings, no server error (500) in the API's log. **`Cross-Origin-Resource-Policy` was missing: now sent on every answer** (`core/http_guard.py`). The other warning is dates in the OpenAPI document, which are examples (that document is off in production). |
| Website, passive (`zap-baseline.py`, 40 addresses), against `next build` + `next start` | 0 failures, 63 checks passed, 5 warnings. **`Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy` were missing: now sent on every page** (`lib/security-headers.ts`). `'unsafe-inline'` for scripts and styles stays, on purpose: a nonce would make every page dynamic (see `docs/security.md`). `Cross-Origin-Embedder-Policy` stays off: it blocks any outside file that does not opt in, for a protection nothing here needs. The rest are notes about caching and a single-page app. A second scan after the fix: both warnings gone, nothing new. |

## 2. Load and crash recovery (2026-12-15)

Machine: the development computer, AMD Ryzen 7 PRO 5850U (8 cores, 16 threads), 15 GB of memory,
Docker Desktop with 16 CPUs and 5.8 GB. The whole stack and the load generator (Locust) share it, and
the AI is a fake that answers at once, so these numbers show where the code slows down, not what the
hosted service will do. Details and every run: `loadtest/RESULTS.md`.

| Test | Result |
|---|---|
| Steady: 200 people, 15 minutes (API 4 processes, worker 12 slots), after three fixes | 61,671 requests, 4 failed (0.01%). Pages p95 0.35-0.47 s, p50 0.04-0.08 s. A run waits p95 0.91 s to start. 2,264 runs finished; none lost, none run twice, no organization past its quota |
| Crash: 60 people for 9 minutes while the worker, the database and the API are each killed (SIGKILL) | No run lost, no tool call run twice, no organization past its quota. The three runs earlier attempts lost are each fixed with a test that failed first (#56) |

Page p95 under 0.5 s was accepted for the laptop. It is measured again on the server.

## 3. Phones, browsers and accessibility (2026-12-16 to 18)

| Check | How | Result |
|---|---|---|
| Accessibility | axe (`@axe-core/playwright`), WCAG 2.2 AA, every public page and every organization page, dark and light, 1280 px and 360 px wide (`e2e/accessibility.spec.ts`, part of the browser tests) | Found and fixed: links in sentences told apart by colour alone (3), scrolling boxes a keyboard could not reach (3: the API key and webhook examples, the usage table), starter buttons whose name did not start with the words they show. Now 0 |
| A slow phone | Chromium slowed 4 and 6 times, on "Slow 4G" (150 ms, 1.6 Mbit/s) | The home page header grew as the page woke up, so a tap in that moment landed beside the link: 5 of 5 taps were lost. Fixed, with a test (`smoke.spec.ts`). Sign-in and register waited for every script before showing the form (3.2-3.6 s); they now arrive with the page (1.4-1.8 s), with a test (`auth.spec.ts`). Text typed before the page wakes up is kept (3 of 3) |
| Safari | Playwright WebKit (Desktop Safari), the smoke tests 3 times | 21 of 21 passed. The lost taps above happened in WebKit too, and the fix holds there |
| Search engines | robots.txt, sitemap, titles, descriptions, share cards, against `next build` | Pass. Organization pages, the dashboard and invitations are not indexed. `NEXT_PUBLIC_SITE_URL` must be set when hosting, or the links in them point to localhost |
| FastAPI 0.167.0 (Dependabot #18) | The full server suite after the upgrade | 1,785 passed, 2 skipped |

These are emulations on the development computer, not real phones. A real low-cost Android phone
on a Kenyan mobile network is checked once the service is hosted.

## 4. Still to do

- **Production images** (part of hosting): slim final stage, a non-root user, system updates
  applied, no npm or build tools in the web image, and `next build` + `next start` instead of the
  development server. Then scan them again, and run ZAP again against them.
- **The rest of the load plan**, which needs the machine for hours: a rush (600 people arriving 10 a
  second, 15 minutes), a spike (2,000 people at 50 a second, 2 minutes) and a soak (200 people for 2
  hours). Commands are in `loadtest/run.ps1`. Then the steady test again on the server.
- **A backup and a drill of the hosted database**, timed: `.\scripts\backup.ps1 -Setup` does both
  and then repeats them every day (`docs/backups.md`). CI tests them on a made-up database.
- **Watch `orjson`** for a fixed release. Dependabot opens a pull request when one appears.
- **An independent review** before paying customers. Start that person from `docs/security.md`
  and this file.
