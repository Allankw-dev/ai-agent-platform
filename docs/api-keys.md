# API keys and the deployment API (Phase 6B)

An **API key** lets a program start and follow runs of your **deployments** without a person signing
in. Keys are created by owners and admins, belong to one organization, and act for it.

## The key

`apk_ab12cd34_` followed by 43 random characters (32 random bytes). The first 12 characters are a
public **prefix** shown in the list so keys can be told apart. The rest is secret.

- It is shown **once**, in the response that creates or rotates it. The server keeps only a SHA-256
  hash, so it cannot show it again. If it is lost, create or rotate a key.
- A plain hash is enough because the key is long and random: there is nothing to guess or
  brute-force. The hash is also how the key is found (see below).
- The key never appears in a list or read, an audit entry (not even its hash), or a response other
  than the one that created it. Tests check each.
- A key is **revoked, never deleted** (the database role cannot delete it), so the history stays.

## What a key may do

- **Scopes:** `runs:create` (start runs) and `runs:read` (read a run and its events).
- **Deployments:** every deployment of the organization (including ones published later), or a fixed
  list chosen when the key is made. A restricted key calling any other deployment gets the same
  `404` as one that does not exist. To change the list, rotate.
- **Expiry** (optional): the key stops working at that time.
- **Rate limit** (optional): requests per minute, up to the platform maximum
  (`API_KEY_MAX_RATE_LIMIT_PER_MINUTE`, default 1200); the default is
  `API_KEY_DEFAULT_RATE_LIMIT_PER_MINUTE` (60).

## Managing keys (signed-in owners and admins)

Under `/api/v1/organizations/{org}/api-keys`.

| Request | What it does |
|---|---|
| `POST` | Create. Body: `name`, `scopes`, optional `deployment_ids`, `expires_at`, `rate_limit_per_minute`. Answers `201` with the key in `secret`. |
| `GET`, `GET /{id}` | List and read. Never the key. `status` is `active`, `revoked` or `expired`. |
| `POST /{id}/rotate` | A new key with the **same settings** (name, scopes, deployments, expiry, limit). The old key keeps working until you revoke it, so a program can be switched over without a gap. Answers `201` with the new key. Not allowed for a revoked or expired key. |
| `POST /{id}/revoke` | Stops the key now and for good. Repeating it changes nothing. |

At most 100 active keys per organization. Audited: `api_key.created`, `.rotated`, `.revoked`.

## Calling a deployment

Send the key as a bearer token. The organization is the key's; the deployment is named by its
**slug**.

```bash
# Start a run. Answers 202 straight away.
curl -X POST "$API/api/v1/deployments/support-prod/runs" \
  -H "Authorization: Bearer $API_KEY" \
  -H "Idempotency-Key: order-1042" \
  -H "Content-Type: application/json" \
  -d '{"message": "Where is my order?"}'
# {"id": "...", "status": "queued", "created_at": "...",
#  "links": {"run": "/api/v1/deployments/support-prod/runs/<id>",
#            "events": ".../events", "stream": ".../events/stream"}}

# Read it (needs runs:read): status, and the output once finished.
curl -H "Authorization: Bearer $API_KEY" "$API/api/v1/deployments/support-prod/runs/$RUN_ID"

# Its events, oldest first; pass the last seq you saw as ?after= to page on.
curl -H "Authorization: Bearer $API_KEY" "$API/api/v1/deployments/support-prod/runs/$RUN_ID/events"

# Live as server-sent events. After a dropped connection, reconnect with ?after=<seq> or Last-Event-ID.
curl -N -H "Authorization: Bearer $API_KEY" "$API/api/v1/deployments/support-prod/runs/$RUN_ID/events/stream"
```

A run through a key uses the version the deployment runs **now** and is recorded as started by the
API: `trigger = api`, no user, the key's id in `trigger_ref`, and in the audit trail.

**Idempotency.** Send `Idempotency-Key` (1 to 128 characters) so a retry cannot start a second run:
the same key returns the original run with `200` instead of `202`. Keys are **private to each API
key**: another key sending the same text starts its own run and is never handed yours.

A key can read only runs started through a deployment it may call, and only under that deployment's
slug.

## Answers

| Status | Code | Meaning |
|---|---|---|
| `401` | `invalid_api_key` | The key is missing, malformed, unknown, revoked or expired. **The same answer for all of them**, so a guesser learns nothing. |
| `403` | `insufficient_scope` | The key is genuine but lacks `runs:create` or `runs:read`. |
| `404` | `deployment_not_found`, `run_not_found` | No such deployment or run, **or** the key may not reach it. |
| `409` | `deployment_paused`, `deployment_retired`, `org_runs_stopped`, `agent_not_runnable`, `idempotency_key_reused` | The run cannot start. The organization's emergency stop applies to keys too. |
| `422` | `invalid_idempotency_key` | The header is empty or over 128 characters. |
| `429` | `rate_limited` | Too many requests for this key; wait `Retry-After` seconds. |

Responses carry `X-RateLimit-Limit` and `X-RateLimit-Remaining`.

## How a request is checked

1. The key's hash is computed and the database session is given it in a transaction-local setting
   (`app.api_key_hash`). A row level security policy shows the one `api_keys` row with that hash
   (the same mechanism invitations use), so the key can be found before anything is known about its
   organization. Nothing else is visible: a test checks that.
2. Missing, malformed, unknown, revoked or expired keys are refused with the one `401`.
3. From then on the session is scoped to the key's organization like any other request, so row level
   security applies to everything the call touches.
4. The rate limit is counted, then the scope is checked.
5. `last_used_at` is updated at most once a minute, in its own transaction so reads count too.

## Limits and honest caveats

- **The rate limit protects the platform from a looping client; it is not a security control.** It
  is a one-minute window counted in Redis. **If Redis cannot be reached the request goes ahead** and
  a warning is logged, because quotas, scopes and revocation are enforced in the database and a
  Redis blip should not take every integration offline. A window boundary can let a burst through
  once at the edge.
- Requests with an **invalid** key are not counted against any key (there is no key to count them
  against). Flooding the endpoint with bad keys costs one indexed lookup each; limiting by address
  belongs at the proxy or load balancer, and is not built here.
- No IP allow-list per key, and no per-key usage reports yet.
- Starting runs is still bounded by the organization's quotas and the emergency stop.
