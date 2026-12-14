# Roles and permissions

Roles within an organization: **owner > admin > developer > member**. A platform-level
`is_super_admin` flag exists on users for the future super administrator dashboard (Phase 8); it
grants nothing inside organizations today.

| Action | Owner | Admin | Developer | Member |
| --- | :-: | :-: | :-: | :-: |
| View the organization and its members | yes | yes | yes | yes |
| Rename the organization | yes | yes | no | no |
| Delete the organization | yes | no | no | no |
| Invite people, view and revoke invitations | yes | yes | no | no |
| Change roles / remove others | yes | below own level | no | no |
| View agents | yes | yes | yes | yes |
| Create, edit, version, roll back, duplicate, enable/disable, delete agents | yes | yes | yes | no |
| View runs and their steps | yes | yes | yes | yes |
| Start and cancel runs | yes | yes | yes | no |
| See deployments and their release history | yes | yes | yes | yes |
| Publish, roll back, pause, resume and retire deployments | yes | yes | yes | no |
| See, create, rotate and revoke API keys | yes | yes | no | no |
| See schedules and what happened at each moment | yes | yes | yes | yes |
| Create, change, switch on and off, and delete schedules | yes | yes | yes | no |
| See webhooks, their addresses and what was delivered (never the secret) | yes | yes | yes | yes |
| Create, change, rotate the secret of, switch on and off, and delete webhooks | yes | yes | yes | no |
| Emergency stop: cancel every open run and refuse new ones, and resume | yes | yes | no | no |
| See approval requests and their exact arguments | yes | yes | yes | no |
| Approve or reject an agent's action | yes | yes | no | no |
| See activity: what agents did and who allowed it | yes | yes | yes | no |
| See the approval settings (Slack alerts, separate approver) | yes | yes | yes | no |
| Change the approval settings and send a test alert | yes | yes | no | no |
| See which integrations exist (never their secrets) | yes | yes | yes | no |
| Add, edit, disable and delete integrations; save, replace or remove a secret | yes | yes | no | no |
| Leave the organization | yes* | yes | yes | yes |

\* unless they are the last owner.

## Hierarchy rules

- You can only change or remove someone ranked **below** you. Owners can manage anyone, including
  other owners.
- You can only grant roles ranked **below** your own. Only owners can create admins or owners.
- Nobody can change their own role.
- An organization always keeps at least one owner; the last owner cannot leave or be demoted.
- Ownership cannot be granted by invitation: invite as admin or lower, then promote.
- Non-members receive `404 organization_not_found` for every organization route, so organization
  ids cannot be probed.

## Invitations

- The owner or an admin creates one; the response contains a one-time link
  (`<FRONTEND_URL>/invite/<token>`). Only a SHA-256 hash of the token is stored, so the link
  cannot be shown again. Email delivery is not built yet: share the link yourself.
- Invitations expire after 7 days (`INVITATION_TTL_DAYS`).
- To accept, the person signs in with the **same email** the invitation was sent to, and that email
  must be confirmed: the API checks this with Supabase's Auth server (see `docs/auth.md`).
- One open invitation per email per organization; expired ones no longer block a new one.

Every change above is written to the audit log.
