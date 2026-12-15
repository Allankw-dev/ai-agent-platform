# The look: the gate

Ackgate's promise is "AI agents that ask before they act", so the look has one idea: **a gate**. A
request waits at a striped barrier until a person decides.

## Colours
| Meaning | Token | Use it for |
|---|---|---|
| Waiting for a person | `waiting` (amber) | Only this. Counts of what waits, the barrier, a paused run |
| Go | `primary`, `success` (green) | The main button, approved, succeeded |
| Refused or failed | `danger` (coral) | Rejected, failed, errors |
| Links and focus | `accent`, `ring` (pale blue) | Links, information, the focus ring |

Dark is the default. The button in the header switches to light and the browser remembers it
(`lib/theme.ts`). Use the tokens in `globals.css`, never a fixed colour, so both themes work.

One typeface, Mona Sans: wide for headings, normal for everything else.

## Movement
- **It explains a change.** A decided card moves into Activity; the line under the menu slides to the
  page you opened; an approval in the list becomes the approval page.
- **Big only where it matters**: the home page and approvals. Screens used all day stay calm.
- React's `<ViewTransition>` with `share="glide" default="none"` does the moving. No animation library.
- Everything stops for people who ask their device for less movement, and the stream on the home page
  stops when it is out of sight.

## Use
- **Approving on a phone is a slide all the way across.** A stray tap cannot do it, so it stands in for
  Approve and the confirmation, and what is being approved is always shown above it. Screen readers and keyboards keep both buttons, as on a computer.
- **Go to** (Ctrl+K, or Cmd+K) opens any page or agent by part of its name. It lists only what the role
  may open, and up to 100 agents.
- An approval opened from the list shows at once from what the list has, while the latest is fetched.
  The server still decides whether it can be approved.
- The requests on the home page are made up, and the page says so.
- **Layout.** On a computer the organization menu is a side column with icons, grouped (Automate,
  Settings), with the waiting count on Approvals; on a phone it is the Menu button. The Overview is
  a dashboard: what is waiting, today's use against the limit, the latest runs and the agents.
  Renaming and deleting the organization live on Settings > General.
- **One main action per page.** Rarely used or risky actions (Disable, Duplicate, Delete on an agent)
  sit under **More actions**; Delete still asks to be confirmed.
- **Loading** shows grey placeholder bars, not a spinner. A run's steps are a timeline whose dot
  says how each ended; amber only for the step waiting for a person.

## Security headers
`THEME_SCRIPT` is an inline script, which the page policy allows (see `docs/security.md`). If a nonce is
ever added, this script needs it too.
