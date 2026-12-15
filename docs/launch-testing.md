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

### Still to do
- **Production images** (part of hosting): slim final stage, a non-root user, system updates
  applied, no npm or build tools in the web image, and `next build` + `next start` instead of the
  development server. Then scan them again.
- **OWASP ZAP**, signed in, against a separate copy of the stack built from the production images
  (never the copy that holds real data), together with the load test's stack.
- **Watch `orjson`** for a fixed release. Dependabot opens a pull request when one appears.
- **An independent review** before paying customers. Start that person from `docs/security.md`
  and this file.
