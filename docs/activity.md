# Activity: what the agents did, and who allowed it

A page for owners, admins and developers (`activity:view`; the same people who may see approvals)
that tells the **audit log** in sentences, newest first, by day. It only reads. The application's
database role cannot change or delete audit entries, so neither can anybody using Ackgate.

`GET /organizations/{org}/activity?about=approvals|runs|settings&before=...&limit=30`

## What is sent, and what never is

The log keeps more than people should see. `services/activity.py` picks fields by name and passes
nothing else through: who, which agent, which tool, what it was about, version, role, what started a
run, and the ids needed to open the run or the approval.

- **Never:** the entry's `details`, IP addresses, email addresses, an approval's arguments or note
  (those are on the approval itself), the name of an API key.
- **People are shown by name.** Someone without a name is shown as the part of their address before
  the `@`. Two people can share that part, so it is a label and not proof of identity; the entry
  itself holds the user's id.
- **The name is written down with the entry** (`audit_logs.actor_name`). Row Level Security hides
  people who are no longer members, and the log must still say who allowed something after they leave.
  Entries older than that column look the person up instead, and say "Someone who has left" when
  the database no longer shows them.

## Reading it stays fast

- A page is read by position (`created_at` and `id`), never by page number, through the index on
  organization and time. Entries of one transaction share their time, which is why the id is part of
  the position.
- Names are fetched in one query per kind of thing, however many rows there are.
- Measured on 500,000 entries of one organization: under 1 ms for the first page and for a page
  300,000 entries back. The worst case is a filter whose matches are few and old, which has to look
  past everything newer: 116 ms. If that ever matters, add an index for the filter.

## Adding a new kind of entry

Every action the code records needs a sentence in `frontend/src/features/activity/activity-words.ts`.
Add it, then run `npx vitest run activity -u` in `frontend/`: that writes the list to
`backend/tests/fixtures/activity_actions.json`, and `tests/test_activity_actions.py` fails until it
matches what the backend records. An entry without a sentence still appears ("made a change").
