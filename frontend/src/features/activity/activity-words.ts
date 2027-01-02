import type { ActivityItem, ActivityThing } from "@/lib/api/types";
import { ROLE_LABELS } from "@/lib/permissions";

/** A name in a sentence, with the page it opens if there is one. */
export type Name = { name: string; href?: string };
export type Part = string | Name;
export type Link = { label: string; href: string };
export type Described = { parts: Part[]; link: Link | null };

type Words = (line: Line) => Part[];

/** What a sentence can be made of: every piece has a fallback, so no sentence has a gap. */
type Line = {
  item: ActivityItem;
  who: Name;
  agent: Name;
  subject: Name;
  /** "the calculator", as in "approved the calculator". */
  tool: string;
  /** "use the calculator", as in "asked to use the calculator". */
  use: string;
  role: string;
  version: string;
};

const TOOLS: Record<string, { tool: string; use: string }> = {
  "utility.calculate": { tool: "the calculator", use: "use the calculator" },
  "utility.current_time": { tool: "the clock", use: "look at the clock" },
  "slack.send_message": { tool: "a Slack message", use: "post a Slack message" },
  "http.get": { tool: "a web lookup", use: "read from a web service" },
  "http.request": { tool: "a web request", use: "send a web request" },
};

/** Pages a subject can be opened on, by the first part of the action. */
const PAGES: Record<string, (thing: ActivityThing) => string> = {
  deployment: (thing) => `deployments/${thing.id}`,
  schedule: (thing) => `schedules/${thing.id}`,
  webhook: (thing) => `webhooks/${thing.id}`,
  integration: () => "integrations",
  credential: () => "integrations",
};

/** "amina added the connection Shop": a person did something to the subject. */
const did =
  (what: string): Words =>
  ({ who, subject }) => [who, ` ${what} `, subject];
const didToAgent =
  (what: string): Words =>
  ({ who, agent }) => [who, ` ${what} `, agent];
/** The whole sentence after the person's name. */
const just =
  (what: string): Words =>
  ({ who }) => [who, ` ${what}`];

const STARTED: Partial<Record<NonNullable<ActivityItem["trigger"]>, string>> = {
  schedule: " started on its schedule",
  api: " was started with an API key",
  webhook: " was started by a webhook",
};

/**
 * A sentence for everything the server records. The backend compares this list with its own code
 * (tests/test_activity_actions.py), so a new kind of entry cannot be forgotten here.
 */
export const WORDS: Record<string, Words> = {
  "approval.requested": ({ item, agent, tool, use }) =>
    item.waiting
      ? [agent, ` is waiting for someone to allow ${tool}`]
      : [agent, ` asked to ${use}`],
  "approval.approved": ({ who, agent, tool }) => [who, ` approved ${tool} for `, agent],
  "approval.rejected": ({ item, who, agent, tool }) => [
    who,
    ` rejected ${tool} for `,
    agent,
    ...(item.has_note ? [", with a note"] : []),
  ],
  "approval.expired": ({ agent, use }) => [agent, ` asked to ${use}, and nobody answered in time`],
  "approval.cancelled": ({ agent, use }) => [
    agent,
    ` no longer needs an answer: it asked to ${use}, but its run was stopped`,
  ],

  "run.created": ({ item, who, agent }) => {
    const started = item.trigger && STARTED[item.trigger];
    return started ? [agent, started] : [who, " ran ", agent];
  },
  "run.cancelled": didToAgent("cancelled a run of"),
  "run.recovered": ({ agent }) => [agent, " was picked up again after its run was interrupted"],
  "run.recovery_failed": ({ agent }) => [agent, " failed: its run kept being interrupted"],
  "org.runs_stopped": just("stopped every run"),
  "org.runs_resumed": just("let runs start again"),

  "agent.created": didToAgent("created"),
  "agent.updated": didToAgent("changed the details of"),
  "agent.enabled": didToAgent("turned on"),
  "agent.disabled": didToAgent("turned off"),
  "agent.version_created": ({ who, agent, version }) => [who, ` saved ${version} of `, agent],
  "agent.rolled_back": ({ who, agent, version }) => [who, ` went back to ${version} of `, agent],
  "agent.duplicated": ({ who, agent }) => [who, " made ", agent, " by copying an agent"],
  "agent.deleted": didToAgent("deleted"),

  "api_key.created": just("created an API key"),
  "api_key.rotated": just("replaced an API key"),
  "api_key.revoked": just("revoked an API key"),

  "approval_settings.updated": just("changed the approval settings"),
  "approval_settings.test_sent": just("sent a test approval alert"),

  "credential.added": did("added the key for"),
  "credential.replaced": did("replaced the key for"),
  "credential.removed": did("removed the key for"),
  "integration.created": did("added the connection"),
  "integration.updated": did("changed the connection"),
  "integration.deleted": did("deleted the connection"),

  "deployment.created": did("created the deployment"),
  "deployment.released": ({ who, subject, version }) => [
    who,
    ` published ${version} on the deployment `,
    subject,
  ],
  "deployment.updated": did("renamed the deployment"),
  "deployment.paused": did("paused the deployment"),
  "deployment.resumed": did("resumed the deployment"),
  "deployment.retired": did("retired the deployment"),

  "schedule.created": did("created the schedule"),
  "schedule.updated": did("changed the schedule"),
  "schedule.enabled": did("turned on the schedule"),
  "schedule.disabled": did("turned off the schedule"),
  "schedule.deleted": did("deleted the schedule"),

  "webhook.created": did("created the webhook"),
  "webhook.updated": did("changed the webhook"),
  "webhook.enabled": did("turned on the webhook"),
  "webhook.disabled": did("turned off the webhook"),
  "webhook.secret_rotated": did("replaced the secret of the webhook"),
  "webhook.deleted": did("deleted the webhook"),

  "invitation.created": ({ who, role }) => [who, ` invited someone${role}`],
  "invitation.revoked": just("withdrew an invitation"),
  "invitation.accepted": ({ who, role }) => [who, ` joined${role}`],
  "member.left": just("left"),
  "member.account_deleted": () => ["A member deleted their account"],
  "member.removed": did("removed"),
  "member.role_changed": ({ item, who, subject }) => [
    who,
    " changed the role of ",
    subject,
    ...(item.role ? [` to ${ROLE_LABELS[item.role].toLowerCase()}`] : []),
  ],

  "org.limits_updated": just("changed the run limits"),
  "org.limits_reset": just("put the run limits back to the standard ones"),
  "organization.created": just("created this organization"),
  "organization.updated": just("renamed this organization"),
  "organization.deleted": just("deleted this organization"),
};

const unknown: Words = ({ item, who }) =>
  item.person ? [who, " made a change"] : ["A change was made"];

function linkOf(base: string, item: ActivityItem): Link | null {
  if (item.approval_id) {
    const label = item.waiting
      ? "Review"
      : item.has_note
        ? "Read the note"
        : item.action === "approval.approved"
          ? "What was approved"
          : item.action === "approval.rejected"
            ? "What was rejected"
            : null;
    return label && { label, href: `${base}/approvals/${item.approval_id}` };
  }
  return item.run_id ? { label: "Open run", href: `${base}/runs/${item.run_id}` } : null;
}

/** One entry as a sentence, and the one place worth opening from it. */
export function describeActivity(orgId: string, item: ActivityItem): Described {
  const base = `/orgs/${orgId}`;
  const named = (thing: ActivityThing | null, missing: string, page?: string): Name => ({
    name: thing?.name || missing,
    ...(thing?.exists && page ? { href: `${base}/${page}` } : {}),
  });
  const kind = item.action.split(".")[0]!;
  const quoted = `“${item.tool_name ?? item.tool_key ?? "a tool"}”`;
  const words = WORDS[item.action] ?? unknown;

  const parts = words({
    item,
    who: { name: item.person ?? "Someone who has left" },
    agent: named(item.agent, "An agent", item.agent ? `agents/${item.agent.id}` : undefined),
    subject: named(
      item.subject,
      kind === "member"
        ? "a member"
        : kind === "credential"
          ? "a connection (deleted since)"
          : "(deleted since)",
      item.subject ? PAGES[kind]?.(item.subject) : undefined,
    ),
    ...(TOOLS[item.tool_key ?? ""] ?? { tool: quoted, use: `use ${quoted}` }),
    role: item.role ? ` as ${ROLE_LABELS[item.role].toLowerCase()}` : "",
    version: item.version === null ? "a version" : `version ${item.version}`,
  });
  return { parts, link: linkOf(base, item) };
}
