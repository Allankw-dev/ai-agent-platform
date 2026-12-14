import { describe, expect, it } from "vitest";

import {
  canAssign,
  canDeleteOrganization,
  canManage,
  canDecideApprovals,
  canManageAgents,
  canManageIntegrations,
  canRunAgents,
  canManageMembers,
  canUpdateOrganization,
  canViewActivity,
  canViewApprovals,
  canViewIntegrations,
  canViewUsage,
  canManageApiKeys,
  canManageDeployments,
  canManageLimits,
  canManageSchedules,
  canStopRuns,
  invitableRoles,
} from "@/lib/permissions";

// These tables mirror backend/tests/test_permissions.py. If one changes, change both.
describe("role rules (mirror of the API)", () => {
  it("organization-level permissions", () => {
    expect(canDeleteOrganization("owner")).toBe(true);
    for (const role of ["admin", "developer", "member"] as const) {
      expect(canDeleteOrganization(role)).toBe(false);
    }
    expect(["owner", "admin"].every((r) => canUpdateOrganization(r as never))).toBe(true);
    expect(["developer", "member"].some((r) => canUpdateOrganization(r as never))).toBe(false);
    expect(["owner", "admin"].every((r) => canManageMembers(r as never))).toBe(true);
    expect(["developer", "member"].some((r) => canManageMembers(r as never))).toBe(false);
  });

  it.each([
    ["owner", "owner", true],
    ["owner", "member", true],
    ["admin", "owner", false],
    ["admin", "admin", false],
    ["admin", "developer", true],
    ["admin", "member", true],
    ["developer", "member", true],
    ["member", "member", false],
    ["member", "developer", false],
  ] as const)("canManage(%s, %s) = %s", (actor, target, expected) => {
    expect(canManage(actor, target)).toBe(expected);
  });

  it.each([
    ["owner", "owner", true],
    ["owner", "admin", true],
    ["admin", "owner", false],
    ["admin", "admin", false],
    ["admin", "developer", true],
    ["admin", "member", true],
    ["developer", "member", true],
    ["developer", "developer", false],
  ] as const)("canAssign(%s, %s) = %s", (actor, role, expected) => {
    expect(canAssign(actor, role)).toBe(expected);
  });

  it("invitations never offer owner and never exceed the inviter's level", () => {
    expect(invitableRoles("owner")).toEqual(["admin", "developer", "member"]);
    expect(invitableRoles("admin")).toEqual(["developer", "member"]);
    expect(invitableRoles("member")).toEqual([]);
  });
});

describe("agent permissions (mirror of the API)", () => {
  it("owners, admins and developers manage agents; members only view them", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canManageAgents(role)).toBe(true);
    }
    expect(canManageAgents("member")).toBe(false);
  });
});

describe("run permissions (mirror of the API)", () => {
  it("owners, admins and developers start and cancel runs; members only view them", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canRunAgents(role)).toBe(true);
    }
    expect(canRunAgents("member")).toBe(false);
  });
});

describe("integration permissions (mirror of the API)", () => {
  it("owners, admins and developers see integrations; members do not", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canViewIntegrations(role)).toBe(true);
    }
    expect(canViewIntegrations("member")).toBe(false);
  });

  it("only owners and admins change integrations and their secrets", () => {
    for (const role of ["owner", "admin"] as const) {
      expect(canManageIntegrations(role)).toBe(true);
    }
    for (const role of ["developer", "member"] as const) {
      expect(canManageIntegrations(role)).toBe(false);
    }
  });
});

describe("usage and limits permissions (mirror of the API)", () => {
  it("owners, admins and developers see usage and limits; members do not", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canViewUsage(role)).toBe(true);
    }
    expect(canViewUsage("member")).toBe(false);
  });

  it("only owners and admins change the limits", () => {
    for (const role of ["owner", "admin"] as const) expect(canManageLimits(role)).toBe(true);
    for (const role of ["developer", "member"] as const) expect(canManageLimits(role)).toBe(false);
  });

  it("owners, admins and developers manage schedules; members only look", () => {
    for (const role of ["owner", "admin", "developer"] as const)
      expect(canManageSchedules(role)).toBe(true);
    expect(canManageSchedules("member")).toBe(false);
  });

  it("only owners and admins handle API keys", () => {
    for (const role of ["owner", "admin"] as const) expect(canManageApiKeys(role)).toBe(true);
    for (const role of ["developer", "member"] as const) expect(canManageApiKeys(role)).toBe(false);
  });

  it("owners, admins and developers manage deployments; members only look", () => {
    for (const role of ["owner", "admin", "developer"] as const)
      expect(canManageDeployments(role)).toBe(true);
    expect(canManageDeployments("member")).toBe(false);
  });

  it("only owners and admins stop all runs or let them start again", () => {
    for (const role of ["owner", "admin"] as const) expect(canStopRuns(role)).toBe(true);
    for (const role of ["developer", "member"] as const) expect(canStopRuns(role)).toBe(false);
  });
});

describe("approval permissions (mirror of the API)", () => {
  it("whoever sees approvals sees activity", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canViewActivity(role)).toBe(true);
    }
    expect(canViewActivity("member")).toBe(false);
  });

  it("owners, admins and developers see approvals; members do not", () => {
    for (const role of ["owner", "admin", "developer"] as const) {
      expect(canViewApprovals(role)).toBe(true);
    }
    expect(canViewApprovals("member")).toBe(false);
  });

  it("only owners and admins decide", () => {
    for (const role of ["owner", "admin"] as const) {
      expect(canDecideApprovals(role)).toBe(true);
    }
    for (const role of ["developer", "member"] as const) {
      expect(canDecideApprovals(role)).toBe(false);
    }
  });
});
