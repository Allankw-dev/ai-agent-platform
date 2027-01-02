# Sign-in and sessions

## How it works

- Accounts live in **Supabase Auth**. The browser talks to Supabase directly to register, sign in,
  confirm email and reset passwords (PKCE flow). The API never sees passwords.
- After sign-in the browser holds a short-lived access token and a refresh token (managed by
  supabase-js, auto-refreshed). Every API call sends `Authorization: Bearer <access token>`.
- The API verifies the token against Supabase's published public keys, then loads or creates the
  local profile. See `docs/tenancy.md` for what happens next.
- If the API answers 401, the app signs the user out.

## Pages

| Route | Purpose |
| --- | --- |
| `/register`, `/login`, `/forgot-password` | Account creation, sign-in, reset request |
| `/auth/callback` | Landing page for email links: exchanges the one-time code, then continues to `next` |
| `/reset-password` | Choose a new password (needs the session created by the reset link) |
| `/dashboard`, `/orgs/...`, `/profile`, `/invite/[token]` | Signed-in app (guarded by `RequireAuth`) |

`next` parameters are only followed if they are paths inside this app (`lib/safe-redirect.ts`),
which prevents open redirects.

## Supabase dashboard settings

- **Authentication > URL Configuration**: Site URL `http://localhost:3000` and the redirect URL
  `http://localhost:3000/**` (add your production URL when you deploy). If you change `WEB_PORT` in
  `.env`, add `http://localhost:<your port>/**` here too, or links in Supabase's emails (confirm,
  reset password) will point at the old port. Signing in with a password works either way.
- Keep **email confirmation** on. Confirmation and reset links must be opened in the same browser
  that requested them (the PKCE verifier is stored there).
- Supabase's built-in email sender is rate limited and meant for development. Configure your own
  SMTP provider before real users sign up.

On a self-hosted server the same sign-in server runs beside the API and is set up by
`infrastructure/self-host/compose.yml`. `SUPABASE_URL` is then the site's own address, which tokens name
as their issuer, and `SUPABASE_INTERNAL_URL` is where the API itself reaches it (unset on Supabase).

## Email confirmation and invitations

An invitation is bound to an email address, so accepting one trusts "this person owns this
address". The access token's `email` claim does not prove that (it only says which address the
account was created with; Supabase puts no confirmation flag in the token). So
`POST /invitations/accept` also asks Supabase's Auth server for the user (`GET /auth/v1/user`,
using the user's own token and the publishable key) and requires `email_confirmed_at` to be set
and the account to match the token. It fails closed: if the Auth server cannot be reached the
answer is 503, never "allowed".

This keeps invitations safe even if email confirmation is ever switched off in the Supabase
project. Any new feature that grants access based on someone's email must use the
`ConfirmedUser` dependency (`app/api/deps.py`) rather than `CurrentUser`.

The API reads the publishable key from `SUPABASE_PUBLISHABLE_KEY` or, if that is unset, the same
`NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` the frontend uses, so no extra setting is needed.

## Deleting an account

A signed-in person deletes their own account on the profile page (`DELETE /api/v1/auth/me`, with
`{"confirm_email": "<their address>"}`). It happens in one transaction, or not at all:

- **Refused while they are the only owner of an organization** (409 `sole_owner`, naming the
  organizations): they make someone else an owner, or delete the organization, first. Nothing is
  ever deleted on their behalf. The check takes the same lock as a member leaving, so two owners
  cannot each leave the other as the last one.
- **What goes:** their profile and memberships; open and past invitations to their address; their
  name and address in the activity of every organization they belonged to; and, on Supabase, the
  sign-in account itself (`auth.users`), which also ends all of its sessions. Each of those
  organizations' Activity says "A member deleted their account".
- **What stays:** what they made or ran inside an organization (agents, runs, conversations,
  connections, keys) belongs to the organization and stays, without their name (`ON DELETE SET
  NULL`).
- **A sign-in token issued before the deletion stays valid until it expires** (Supabase access
  tokens are stateless). The account cannot come back through it: a marker in `deleted_accounts`
  (the id and the time, nothing else) makes the API answer 401 `account_deleted`. Markers go after
  30 days, longer than any token lives.

The runtime role still cannot delete people or change the audit log: the owner-run functions of
migration 0025 do only this, and only for the signed-in person (`app.user_id`).

**Keeping times.** A deleted organization's activity is kept 12 months after the deletion, so what
happened can still be looked into, and then removed. The worker does this every hour
(`retention.purge_expired`). Everything else is kept while the organization exists.

## Trade-offs to know

- Tokens are held by supabase-js in the browser's storage, so a cross-site scripting bug could
  read them. The mitigation is preventing XSS: React escapes output, and a strict
  Content-Security-Policy is planned for the hardening phase (Phase 8).
- Route guarding is client-side. That is acceptable because the API enforces authentication and
  authorization on every request; the guard only decides what to show.
- Never put a Supabase secret key in a `NEXT_PUBLIC_` variable. Only the publishable key belongs in
  the browser.
