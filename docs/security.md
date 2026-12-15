# Limits every request has

Three guards that apply to the whole product, on top of the rules each feature has (organizations,
roles, Row Level Security, approvals, the vault). Each has a test in `backend/tests/test_http_guard.py`
or `frontend/src/lib/security-headers.test.ts`, and the browser tests fail if the page rules block
anything the app needs.

## How many requests one person may make
- **300 a minute per signed-in person** (`USER_RATE_LIMIT_PER_MINUTE`, 60 to 6,000), counted in Redis by
  account, so it holds across every API process. The web app makes a few requests per page and checks
  what is waiting every few seconds, so a person working fast stays far below it. A script that loops
  does not.
- It is counted **after the sign-in token is checked and before the database is touched**. A missing or
  bad token is refused without being counted, so nobody can use up someone else's allowance.
- Over the limit: `429 rate_limited` with `Retry-After`. If Redis cannot be reached, requests go
  ahead and a warning is logged, as with API keys (see `docs/api-keys.md`): this protects the platform
  from a runaway client; it is not what keeps data apart.
- API keys and webhooks keep their own limits.

## How big a request may be
- **1 MB** (`MAX_REQUEST_BODY_BYTES`, 64 KB to 8 MB). The largest real request, an agent version, is a
  few tens of KB. Webhooks have their own 16 KB limit.
- A request that says it is larger is refused unread. One that leaves its size out, or understates it,
  is counted as it arrives and stopped at the limit. Both get `413 request_too_large`, with the CORS
  header, so the web app can show why.

## What every answer tells the browser
- **API:** `Cache-Control: no-store` (answers hold organization data; a shared computer's browser must
  not keep a copy), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`. A route that sets its own `Cache-Control` keeps it.
- **Web pages** (`frontend/src/lib/security-headers.ts`, wired in `next.config.ts`):
  - A Content Security Policy. The page may talk only to itself, the API and Supabase, may not be
    shown inside another site, and loads no script, font or image from elsewhere.
  - `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, a
    `Permissions-Policy` that turns off camera, microphone, location and payment, and HSTS (which
    browsers ignore on `http://localhost`).
  - Next.js no longer says it is Next.js (`X-Powered-By`).

## What is still open
- **Inline scripts are allowed.** Next.js writes its own, and so does the theme (`lib/theme.ts`). A
  nonce per page would close this, but it makes every page dynamic and loses the speed of prerendered
  pages. The policy still blocks scripts from other places and sending data to other places.
- **Nothing limits requests that are not signed in** by address (sign-in itself is Supabase's, which
  has its own limits). The hosting in front of the app should add one when it goes online.
- **No outside security review yet.** Our own attack tests and scans, and what they found, are in
  `docs/launch-testing.md`; an independent review is still needed before paying customers.
