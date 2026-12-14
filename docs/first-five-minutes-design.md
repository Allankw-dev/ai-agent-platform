# The first five minutes: design

Status: **approved** (2026-12-14), all five decisions as recommended. Step 3 of `docs/product-plan.md`.
Mockups (private to the owner until shared): https://claude.ai/artifact/LtzmxeoGDZmYNp1AU2NSMr

## Why

The engine works, but a new person meets an empty page. The owner's own first session showed where
people get stuck:

| What happened | Cause |
| --- | --- |
| The question was typed into Instructions | Nothing explains the difference, and the message box is on a later page |
| "An integration of that type with that name already exists", with no way on | Connecting is two requests. The second failed and left half a connection |
| Only a few of the 51 models appeared | The suggestion list shows only names that match what is already typed |
| The first run failed because the model was overloaded | New agents start on a preview model |
| Nobody can see who approved what | It is recorded, but no screen reads it |

## Goals

- From sign-up to a useful answer within five minutes, given an AI key.
- The first session shows an agent stopping to ask. That is the product's promise.
- Everything above can be done on a phone.

## Not in this step

New tools, reading from Slack, public template pages (product plan step 4), conversations, sending
anything by itself.

**What would make it a failure:** a demo that is not real, or approvals weakened to look faster.

## What limits the starter agents

- Slack can only **post**. A "daily summary" therefore reads from an API the person names, not from
  Slack.
- Setting up Slack takes six steps outside Ackgate, and web tools need a list of allowed addresses.
  Neither fits in five minutes, so the first starters must need only the AI key.

| Starter | Needs | Does on its own | Stops and asks |
| --- | --- | --- | --- |
| Reply drafter | Nothing | Writes a reply | Nothing. It cannot send |
| Price and VAT helper | Nothing | Explains the result | Before using the calculator |
| Announcement writer | Slack | Writes the post | Before posting |
| Website check | Website address, Slack | Reads the listed pages | Before posting |
| Daily figures | API address, Slack | Reads the API, adds up | Before posting |

The calculator is harmless and does not need approval. This starter asks anyway, says why, and it can
be switched off. It is a real approval in the first session, not a simulation.

## Approaches considered

1. **Starters as prepared forms (chosen).** They live in one frontend file and fill in the normal
   "create agent" request, so every existing check, permission and audit entry applies. A test
   compares their tool names with the backend's catalogue.
2. Starters in the database. Editable without a release, but needs a table, an admin screen and
   protection for them, for five entries that change rarely.
3. A chat assistant that builds the agent. Impressive, but it spends the person's tokens before they
   have seen any value, and can get it wrong. Worth revisiting after the beta.

## What gets built

### Connecting an AI account
- Creating a connection accepts the secret in the same request. Both are saved or neither is. The
  secret stays write-only and is never in a response, log or audit entry.
- If the name is taken, the message names the connection. If that connection has no key yet, the form
  offers to save the typed key there.

### Choosing a model
- A searchable list: recommended first, then everything else the key can use. A name can still be
  typed.
- Models that only make images, speech or embeddings are left out. Preview models say "Preview".
- A new agent starts on the first recommended model **the key really offers**. If there is none, the
  person chooses. Saved agents are not changed.
- Recommendations are a short list per provider, in code. For an unknown provider there is none, and
  the page does not invent one.

### Guided setup (Overview)
- Three steps: connect an AI account, pick a starter, try it.
- Progress is worked out from facts (a usable connection, an agent, a finished run), not stored, so it
  cannot be wrong. It disappears after the first successful run.
- People who may not connect or create see who can, not a button that fails.
- Connecting happens on the Integrations page, which then shows the way back to the setup or to the
  starter the person came from.

### Try it
- After creating, the agent page opens with a message box and an example already in it.
- The answer, and any approval, appear on the same page through the existing live events, with a link
  to every step.
- Beside it: **Instructions: its permanent job** and **Message: one task**.
- Approving follows today's rules exactly: only owners and admins, the separate-approver setting, and
  the second confirmation for actions that change something outside.

### When a model is overloaded
- A failed run records a short machine-readable reason (new nullable column, no text from the
  provider). The run page then offers **Switch model and run again**.
- Switching saves a new agent version, so history stays exact. It happens only when pressed: a run
  never changes model by itself.
- **If the run had already carried out an approved action, running again could repeat it.** The page
  then says so and asks for confirmation. Runs of a deployment keep their fixed version, so they
  offer only "Run again".

### Activity
- One list of what agents did and who allowed it, newest first, by day. Filters: Everything,
  Approvals, Runs, People and settings.
- The server sends only chosen fields (who, what, when, links). Raw audit details, email addresses and
  IP addresses are never sent.
- Visible to owners, admins and developers, through a new permission. Members do not see it.
- Read-only. No export yet.

### Menu and phone
- Eleven tabs become five (Overview, Agents, Runs, Approvals, Activity) plus two menus: **Automate**
  (Deployments, Schedules, Webhooks) and **Settings** (Connections, Members, Usage and limits, API
  keys). Addresses of pages do not change. "Integrations" is renamed "Connections".
- On a phone there is one **Menu** button, which shows how many approvals are waiting.
- The approval page keeps Approve and Reject at the bottom of the screen, within reach, with the exact
  action above them.

## Speed

- Setup progress is one request with three "does one exist" checks, made only on the Overview.
- Activity reads 30 rows at a time by position, not by page number, so old pages are as fast as new
  ones. It uses the index that already exists on organization and time. Names are fetched in one
  query per kind, never one per row.
- The model list is fetched once when the agent form opens, because the starting model comes from it,
  and reused for a few minutes.
- Starters add no requests.

## Steps, one pull request each

| Step | Contents | Database change |
| --- | --- | --- |
| A | Connect in one request, model list, steadier default, switch model after overload | One column |
| B | Starter agents, guided setup, Try it | None |
| C | Activity (see `docs/activity.md`) | One column: people who leave would otherwise lose their name in the log |
| D | Grouped menu, phone layout (`frontend/src/features/orgs/org-nav.tsx`, checked by `frontend/e2e/phone.spec.ts`) | None |

A comes first because B relies on connecting and choosing a model without dead ends.

## How it is tested

- Each step test-first, as before, with the full backend and frontend suites before handing over.
- A: a failed save leaves nothing behind; the key is in no response, log or audit entry; the failure
  reason is recorded for an overload and not for other errors.
- B: every starter is accepted by the real "create agent" endpoint; each role sees only what it may do.
- C: another organization's activity is never returned; planted emails, IPs and details never appear;
  paging neither skips nor repeats rows written in the same instant.
- D: pages at 360 px wide have no sideways scrolling; everything is reachable by keyboard.
- At the end, the owner does the whole path on a real phone with a new organization, timed.

## Decisions

1. Starters live in the frontend, not the database.
2. The Price and VAT helper asks before calculating, to show a real approval.
3. Activity is for owners, admins and developers, not members.
4. Eleven tabs become five plus two menus, and "Integrations" becomes "Connections".
5. Switching model after an overload saves a new version and always needs a press.

## Known gap

Approvals show a Slack channel's id (`C0123456789`), because Ackgate stores no channel names. Letting
people label a channel when they allow it would make approvals easier to judge. Not in this step.
