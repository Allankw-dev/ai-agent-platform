import type { OrgRole } from "@/lib/api/types";

/**
 * Mirrors the API's rules so the interface only offers actions that can succeed. This is a
 * convenience, not security: the API enforces every rule and is the source of truth.
 */
export const ROLES: OrgRole[] = ["owner", "admin", "developer", "member"];

const RANK: Record<OrgRole, number> = { owner: 4, admin: 3, developer: 2, member: 1 };

export const ROLE_LABELS: Record<OrgRole, string> = {
  owner: "Owner",
  admin: "Admin",
  developer: "Developer",
  member: "Member",
};

export const canUpdateOrganization = (role: OrgRole) => role === "owner" || role === "admin";
export const canDeleteOrganization = (role: OrgRole) => role === "owner";
export const canManageMembers = (role: OrgRole) => role === "owner" || role === "admin";

/** May `actor` change or remove someone currently holding `target`? */
export const canManage = (actor: OrgRole, target: OrgRole) =>
  actor === "owner" || RANK[actor] > RANK[target];

/** May `actor` hand out `newRole`? */
export const canAssign = (actor: OrgRole, newRole: OrgRole) =>
  actor === "owner" || RANK[newRole] < RANK[actor];

/** Roles an invitation can carry: never owner. */
export const invitableRoles = (actor: OrgRole): OrgRole[] =>
  ROLES.filter((role) => role !== "owner" && canAssign(actor, role));

/** Create, edit, version, roll back, duplicate, enable/disable and delete agents. */
export const canManageAgents = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Start and cancel runs (everyone in the organization can view them). */
export const canRunAgents = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** See which integrations exist (never their secrets). Members cannot. */
export const canViewIntegrations = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Add, edit and delete integrations, and save or remove their secrets. */
export const canManageIntegrations = (role: OrgRole) => role === "owner" || role === "admin";

/** See token and cost usage, and the organization's run limits. Members cannot. */
export const canViewUsage = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Change or reset the organization's run limits. */
export const canManageLimits = (role: OrgRole) => role === "owner" || role === "admin";

/** Create, change, switch on and off, and delete schedules. Everyone can see them. */
export const canManageSchedules = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Create, change, rotate the secret of, switch on and off, and delete webhooks. Everyone can
 * see them; the secret is shown once, to whoever creates or rotates it. */
export const canManageWebhooks = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** See, create, rotate and revoke API keys. Keys act for the whole organization. */
export const canManageApiKeys = (role: OrgRole) => role === "owner" || role === "admin";

/** Publish, roll back, pause, resume and retire deployments. Everyone can see them. */
export const canManageDeployments = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Stop every run in the organization at once, and let runs start again. */
export const canStopRuns = (role: OrgRole) => role === "owner" || role === "admin";

/** See approval requests and their exact arguments. Members cannot. */
export const canViewApprovals = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** See what agents did and who allowed it. Members cannot. */
export const canViewActivity = (role: OrgRole) =>
  role === "owner" || role === "admin" || role === "developer";

/** Approve or reject an agent's action. */
export const canDecideApprovals = (role: OrgRole) => role === "owner" || role === "admin";
