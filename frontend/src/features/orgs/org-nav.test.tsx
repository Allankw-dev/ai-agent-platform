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
const bar = () => within(screen.getByRole("navigation", { name: "Organization" }));
const names = (links: HTMLElement[]) => links.map((link) => link.textContent);
const open = (name: RegExp | string) => userEvent.click(screen.getByRole("button", { name }));

beforeEach(() => {
  resetNavigation();
  nav.pathname = "/orgs/org-1";
});

describe("the menu on a computer", () => {
  it("has five pages and two menus", () => {
    show();
    expect(names(bar().getAllByRole("link"))).toEqual([
      "Overview",
      "Agents",
      "Runs",
      "Approvals",
      "Activity",
    ]);
    expect(names(bar().getAllByRole("button"))).toEqual(["Automate", "Settings"]);
  });

  it("keeps every page where it was", async () => {
    show();
    await open("Automate");
    expect(
      bar()
        .getAllByRole("link")
        .slice(5)
        .map((link) => link.getAttribute("href")),
    ).toEqual(["/orgs/org-1/deployments", "/orgs/org-1/schedules", "/orgs/org-1/webhooks"]);
    await open("Settings");
    expect(
      bar()
        .getAllByRole("link")
        .slice(5)
        .map((link) => [link.textContent, link.getAttribute("href")]),
    ).toEqual([
      ["Connections", "/orgs/org-1/integrations"],
      ["Members", "/orgs/org-1/members"],
      ["Usage and limits", "/orgs/org-1/usage"],
      ["API keys", "/orgs/org-1/api-keys"],
    ]);
  });

  it.each([
    ["owner", ["Connections", "Members", "Usage and limits", "API keys"], true],
    ["admin", ["Connections", "Members", "Usage and limits", "API keys"], true],
    ["developer", ["Connections", "Members", "Usage and limits"], true],
    ["member", ["Members"], false],
  ] as const)("shows a %s only what they may open", async (role, settings, seesApprovals) => {
    show(role);
    expect(bar().queryByRole("link", { name: "Approvals" }) !== null).toBe(seesApprovals);
    expect(bar().queryByRole("link", { name: "Activity" }) !== null).toBe(seesApprovals);
    const pages = bar().getAllByRole("link").length;
    await open("Settings");
    expect(names(bar().getAllByRole("link").slice(pages))).toEqual(settings);
  });

  it.each([
    ["/orgs/org-1", "Overview"],
    ["/orgs/org-1/agents/agent-1/edit", "Agents"],
    ["/orgs/org-1/runs/run-9", "Runs"],
    ["/orgs/org-1/approvals/appr-1", "Approvals"],
    ["/orgs/org-1/activity", "Activity"],
  ])("on %s marks %s, and nothing else", (pathname, name) => {
    nav.pathname = pathname;
    show();
    const current = bar()
      .getAllByRole("link")
      .filter((link) => link.getAttribute("aria-current") === "page");
    expect(names(current)).toEqual([name]);
  });

  it.each([
    ["/orgs/org-1/schedules/sch-1", "Automate", "Schedules"],
    ["/orgs/org-1/members", "Settings", "Members"],
  ])("on %s marks the %s menu and the page in it", async (pathname, menu, page) => {
    nav.pathname = pathname;
    show();
    const button = screen.getByRole("button", { name: `${menu} (current page: ${page})` });
    await userEvent.click(button);
    expect(bar().getByRole("link", { name: page })).toHaveAttribute("aria-current", "page");
  });

  it("opens one menu at a time and says whether it is open", async () => {
    show();
    const automate = screen.getByRole("button", { name: "Automate" });
    expect(automate).toHaveAttribute("aria-expanded", "false");
    await userEvent.click(automate);
    expect(automate).toHaveAttribute("aria-expanded", "true");
    await open("Settings");
    expect(automate).toHaveAttribute("aria-expanded", "false");
    expect(bar().queryByRole("link", { name: "Schedules" })).toBeNull();
  });

  it("closes by pressing it again, pressing elsewhere, choosing a page or leaving it", async () => {
    show();
    const isOpen = () => bar().queryByRole("link", { name: "Schedules" }) !== null;
    await open("Automate");
    await open("Automate");
    expect(isOpen()).toBe(false);
    await open("Automate");
    await userEvent.click(screen.getByText("the page"));
    expect(isOpen()).toBe(false);
    await open("Automate");
    await userEvent.click(bar().getByRole("link", { name: "Schedules" }));
    expect(isOpen()).toBe(false);
  });

  it("works with the keyboard, and Escape returns to the button", async () => {
    show();
    const automate = screen.getByRole("button", { name: "Automate" });
    automate.focus();
    await userEvent.keyboard("{Enter}");
    await userEvent.tab();
    expect(bar().getByRole("link", { name: "Deployments" })).toHaveFocus();
    await userEvent.keyboard("{Escape}");
    expect(automate).toHaveFocus();
    expect(automate).toHaveAttribute("aria-expanded", "false");
  });

  it("says how many approvals are waiting, in words too", () => {
    show("owner", 3);
    expect(bar().getByRole("link", { name: "Approvals (3 waiting)" })).toHaveTextContent("3");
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
