import type { OrgRole } from "@/lib/api/types";
import {
  canManageApiKeys,
  canViewActivity,
  canViewApprovals,
  canViewIntegrations,
  canViewUsage,
} from "@/lib/permissions";

export type Page = { href: string; label: string; exact?: boolean; count?: number };
export type Group = { label: string; pages: Page[] };

/** The pages this role may open: the everyday ones, and the rest in two menus. */
export function pagesFor(
  orgId: string,
  role: OrgRole,
  waiting: number,
): { main: Page[]; groups: Group[] } {
  const to = (path: string, label: string, allowed = true): Page[] =>
    allowed ? [{ href: `/orgs/${orgId}/${path}`, label }] : [];
  return {
    main: [
      { href: `/orgs/${orgId}`, label: "Overview", exact: true },
      ...to("agents", "Agents"),
      ...to("runs", "Runs"),
      ...to("approvals", "Approvals", canViewApprovals(role)).map((p) => ({
        ...p,
        count: waiting,
      })),
      ...to("activity", "Activity", canViewActivity(role)),
    ],
    groups: [
      {
        label: "Automate",
        pages: [
          ...to("deployments", "Deployments"),
          ...to("schedules", "Schedules"),
          ...to("webhooks", "Webhooks"),
        ],
      },
      {
        label: "Settings",
        pages: [
          ...to("general", "General"),
          // The address keeps its old name, so saved links go on working.
          ...to("integrations", "Connections", canViewIntegrations(role)),
          ...to("members", "Members"),
          ...to("usage", "Usage and limits", canViewUsage(role)),
          ...to("api-keys", "API keys", canManageApiKeys(role)),
        ],
      },
    ],
  };
}
