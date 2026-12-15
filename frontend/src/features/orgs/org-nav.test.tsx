import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { OrgNav } from "@/features/orgs/org-nav";
import type { OrgRole } from "@/lib/api/types";
import { nav, resetNavigation } from "@/test/next-navigation";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);

const show = (role: OrgRole = "owner", waiting = 0) =>
  render(
    <>
      <OrgNav orgId="org-1" role={role} waiting={waiting} />
      <p>the page</p>
    </>,
  );
const names = (links: HTMLElement[]) => links.map((link) => link.textContent);
const open = (name: RegExp | string) => userEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  resetNavigation();
  nav.pathname = "/orgs/org-1";
});

describe("the side menu on a computer", () => {
  const side = () => within(screen.getByRole("navigation", { name: "Organization" }));

  it("lists every page at once, in three groups, with nothing to open first", () => {
    show();
    expect(names(side().getAllByRole("link"))).toEqual([
      "Overview",
      "Agents",
      "Runs",
      "Approvals",
      "Activity",
      "Deployments",
      "Schedules",
      "Webhooks",
      "General",
      "Connections",
      "Members",
      "Usage and limits",
      "API keys",
    ]);
    expect(side().queryAllByRole("button")).toEqual([]);
    for (const name of ["Automate", "Settings"])
      expect(side().getByRole("heading", { name })).toBeInTheDocument();
  });

  it("keeps every page where it was", () => {
    show();
    const href = (name: string) => side().getByRole("link", { name }).getAttribute("href");
    expect(href("Connections")).toBe("/orgs/org-1/integrations");
    expect(href("General")).toBe("/orgs/org-1/general");
    expect(href("Webhooks")).toBe("/orgs/org-1/webhooks");
  });

  it("marks the page you are on, also inside a page", () => {
    nav.pathname = "/orgs/org-1/agents/a1/edit";
    show();
    expect(side().getByRole("link", { name: "Agents" })).toHaveAttribute("aria-current", "page");
    expect(side().getByRole("link", { name: "Overview" })).not.toHaveAttribute("aria-current");
  });

  it("shows a member only what a member may open", () => {
    show("member");
    const shown = names(side().getAllByRole("link"));
    for (const hidden of ["Approvals", "Activity", "Connections", "Usage and limits", "API keys"])
      expect(shown).not.toContain(hidden);
    expect(shown).toContain("General");
  });

  it("says how many approvals are waiting, in words too", () => {
    show("owner", 3);
    expect(side().getByRole("link", { name: "Approvals (3 waiting)" })).toBeInTheDocument();
  });
});

describe("the menu on a phone", () => {
  it("is one button that says how many approvals are waiting", () => {
    show("owner", 2);
    expect(screen.getByRole("button", { name: "Menu (2 waiting)" })).toHaveAttribute(
      "aria-expanded",
      "false",
    );
    expect(screen.queryByRole("navigation", { name: "Menu" })).toBeNull();
  });

  it("opens to every page at once, grouped, and closes when one is chosen", async () => {
    show("admin");
    await open("Menu");
    const menu = within(screen.getByRole("navigation", { name: "Menu" }));
    expect(names(menu.getAllByRole("link"))).toEqual([
      "Overview",
      "Agents",
      "Runs",
      "Approvals",
      "Activity",
      "Deployments",
      "Schedules",
      "Webhooks",
      "General",
      "Connections",
      "Members",
      "Usage and limits",
      "API keys",
    ]);
    expect(menu.getByText("Automate")).toBeInTheDocument();
    await userEvent.click(menu.getByRole("link", { name: "Webhooks" }));
    expect(screen.queryByRole("navigation", { name: "Menu" })).toBeNull();
  });

  it("closes with Escape and returns to the button", async () => {
    show();
    await open("Menu");
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("navigation", { name: "Menu" })).toBeNull();
    expect(screen.getByRole("button", { name: "Menu" })).toHaveFocus();
  });
});
