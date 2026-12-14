import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { QuickMenu } from "@/features/orgs/quick-menu";
import type { OrgRole } from "@/lib/api/types";
import { agent, listItem, pageOf } from "@/test/agents";
import { apiFetch, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const show = (role: OrgRole = "owner") => renderWithQuery(<QuickMenu orgId="org-1" role={role} />);
const options = () => screen.queryAllByRole("option").map((option) => option.textContent);
const press = (keys: string) => userEvent.keyboard(keys);

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  routeApi({
    "GET /organizations/org-1/agents": () =>
      pageOf([listItem(agent({ id: "a1", name: "Price and VAT helper" }))]),
  });
});

describe("the quick menu", () => {
  it("asks the server for nothing until it is opened", () => {
    show();
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("opens with Ctrl+K and with its button, and closes with Escape", async () => {
    show();
    await press("{Control>}k{/Control}");
    expect(screen.getByRole("combobox")).toHaveFocus();
    await press("{Escape}");
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Go to/ }));
    expect(screen.getByRole("combobox")).toHaveFocus();
  });

  it("finds a page by part of its name and opens it with Enter", async () => {
    show();
    await press("{Control>}k{/Control}");
    await press("usage");
    expect(options()).toEqual(["Usage and limits"]);
    await press("{Enter}");
    expect(router.push).toHaveBeenCalledWith("/orgs/org-1/usage");
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
  });

  it("finds an agent", async () => {
    show();
    await press("{Control>}k{/Control}");
    await press("vat");
    await userEvent.click(await screen.findByRole("option", { name: /Price and VAT helper/ }));
    expect(router.push).toHaveBeenCalledWith("/orgs/org-1/agents/a1");
  });

  it("moves with the arrow keys and goes round at the ends", async () => {
    show();
    await press("{Control>}k{/Control}");
    const chosen = () => screen.getByRole("option", { selected: true }).textContent;
    expect(chosen()).toBe("Overview");
    await press("{ArrowDown}");
    expect(chosen()).toBe("Agents");
    await press("{ArrowUp}{ArrowUp}");
    expect(chosen()).toBe(options().at(-1));
  });

  it("offers only what the role may open", async () => {
    show("member");
    await press("{Control>}k{/Control}");
    expect(options()).not.toContain("Approvals");
    expect(options()).not.toContain("API keys");
    expect(options()).not.toContain("New agent");
  });

  it("says when nothing matches, and Enter then does nothing", async () => {
    show();
    await press("{Control>}k{/Control}");
    await press("zzz");
    expect(screen.getByText("Nothing matches “zzz”.")).toBeInTheDocument();
    await press("{Enter}");
    expect(router.push).not.toHaveBeenCalled();
  });
});
