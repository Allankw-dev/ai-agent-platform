import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppHeader } from "@/features/orgs/app-header";
import { apiFetch, routeApi } from "@/test/api-mock";
import { authState, resetAuth } from "@/test/auth-mock";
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

const replace = vi.fn();
const realLocation = window.location;

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  routeApi({ "GET /organizations": { items: [], next_cursor: null } });
  replace.mockReset();
  Object.defineProperty(window, "location", {
    configurable: true,
    value: { ...realLocation, replace },
  });
});

afterEach(() => {
  Object.defineProperty(window, "location", { configurable: true, value: realLocation });
});

describe("AppHeader", () => {
  it("signs out first, then loads the home page afresh", async () => {
    let finishSignOut = () => {};
    authState.signOut.mockImplementation(
      () => new Promise<void>((resolve) => (finishSignOut = resolve)),
    );
    renderWithQuery(<AppHeader />);

    await userEvent.setup().click(screen.getByRole("button", { name: "Sign out" }));
    expect(authState.signOut).toHaveBeenCalled();
    // Leaving before the session is gone would let the sign-in guard send the person to /login.
    expect(replace).not.toHaveBeenCalled();
    expect(router.replace).not.toHaveBeenCalled();

    finishSignOut();
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(router.replace).not.toHaveBeenCalled();
  });
});
