import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DeleteAccount } from "@/features/profile/delete-account";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { renderWithQuery } from "@/test/render";
import { forgetSession } from "@/lib/supabase";

vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);
vi.mock("@/lib/supabase", async (importOriginal) =>
  (await import("@/test/supabase-mock")).supabaseFactory(importOriginal),
);

const replace = vi.fn();
const realLocation = window.location;

beforeEach(() => {
  apiFetch.mockReset();
  replace.mockReset();
  vi.mocked(forgetSession).mockClear();
  Object.defineProperty(window, "location", {
    configurable: true,
    value: { ...realLocation, replace },
  });
});

afterEach(() => {
  Object.defineProperty(window, "location", { configurable: true, value: realLocation });
});

async function typeAndDelete(typed: string) {
  renderWithQuery(<DeleteAccount email="me@example.com" />);
  const user = userEvent.setup();
  await user.type(screen.getByLabelText('Type "me@example.com" to confirm'), typed);
  await user.click(screen.getByRole("button", { name: "Delete my account" }));
}

describe("DeleteAccount", () => {
  it("stays off until the address is typed", async () => {
    renderWithQuery(<DeleteAccount email="me@example.com" />);
    await userEvent.setup().type(screen.getByLabelText(/to confirm/), "me@example");
    expect(screen.getByRole("button", { name: "Delete my account" })).toBeDisabled();
  });

  it("deletes the account, forgets the session and leaves", async () => {
    routeApi({ "DELETE /auth/me": undefined });
    await typeAndDelete("ME@example.com ");
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
    expect(callsTo("DELETE", "/auth/me")[0]?.[1]).toMatchObject({
      body: { confirm_email: "ME@example.com " },
    });
    expect(forgetSession).toHaveBeenCalled();
  });

  it("says why when the person is the only owner", async () => {
    routeApi({
      "DELETE /auth/me": apiError(
        409,
        "sole_owner",
        "You are the only owner of Kilimo Fresh. Make someone else an owner, or delete it, before you delete your account.",
      ),
    });
    await typeAndDelete("me@example.com");
    expect(await screen.findByText(/only owner of Kilimo Fresh/)).toBeInTheDocument();
    expect(forgetSession).not.toHaveBeenCalled();
    expect(replace).not.toHaveBeenCalled();
  });
});
