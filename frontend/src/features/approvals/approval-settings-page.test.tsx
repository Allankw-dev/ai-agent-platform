import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApprovalSettingsPage } from "@/features/approvals/approval-settings-page";
import type { ApprovalSettings, Integration, OrgRole } from "@/lib/api/types";
import { inOrg, pageOf } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { renderWithQuery } from "@/test/render";

vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const SETTINGS = "/organizations/org-1/approval-settings";
const CHANNEL_FIELD = "Send alerts to";
const SEPARATE_FIELD = "Require a different person to approve";

const off: ApprovalSettings = { require_separate_approver: false, slack: null };
const on: ApprovalSettings = {
  require_separate_approver: false,
  slack: {
    integration_id: "int-1",
    integration_name: "Team Slack",
    channel: "C0123456789",
    last_attempt_at: null,
    last_error: null,
  },
};

function integration(overrides: Partial<Integration> = {}): Integration {
  return {
    id: "int-1",
    provider: "slack",
    name: "Team Slack",
    status: "active",
    config: { allowed_channels: ["C0123456789", "C0999999999"] },
    has_credential: true,
    credential_set_by_id: null,
    credential_set_by_name: null,
    credential_updated_at: null,
    created_at: "2026-12-01T09:00:00Z",
    updated_at: "2026-12-01T09:00:00Z",
    ...overrides,
  };
}

/** A server that remembers what was saved, as the real one does. */
function serve(
  initial: ApprovalSettings,
  integrations: Integration[] = [integration()],
  test?: Error,
) {
  let current = initial;
  routeApi({
    [`GET ${SETTINGS}`]: () => current,
    [`PUT ${SETTINGS}`]: ({ body }: { body: ApprovalSettings }) => {
      current = {
        require_separate_approver: body.require_separate_approver,
        slack: body.slack ? { ...on.slack!, ...body.slack } : null,
      };
      return current;
    },
    [`POST ${SETTINGS}/test`]: () => {
      if (test) return test;
      current = {
        ...current,
        slack: { ...current.slack!, last_attempt_at: "2026-12-14T10:00:00Z" },
      };
      return current;
    },
    "GET /organizations/org-1/integrations": pageOf(integrations),
  });
}

const render = (role: OrgRole = "owner") => renderWithQuery(inOrg(role, <ApprovalSettingsPage />));
const saved = () => (callsTo("PUT", SETTINGS).at(-1)?.[1] as { body: unknown } | undefined)?.body;

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
});

describe("ApprovalSettingsPage", () => {
  it.each(["developer", "member"] as const)("shows a %s nothing to change", (role) => {
    render(role);
    expect(screen.getByText(/Only owners and admins can change/)).toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("turns alerts on for a channel of a Slack integration", async () => {
    serve(off);
    render();
    const user = userEvent.setup();
    await user.selectOptions(
      await screen.findByLabelText(CHANNEL_FIELD),
      "Team Slack · C0999999999",
    );
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(saved()).toEqual({
      require_separate_approver: false,
      slack: { integration_id: "int-1", channel: "C0999999999" },
    });
  });

  it("turns alerts off and requires a different approver", async () => {
    serve(on);
    render();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText(CHANNEL_FIELD), "Nowhere (alerts off)");
    await user.click(screen.getByLabelText(SEPARATE_FIELD));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Saved.");
    expect(saved()).toEqual({ require_separate_approver: true, slack: null });
  });

  it("offers only Slack integrations that can post, and says what to do when there are none", async () => {
    serve(off, [
      integration({ id: "a", name: "Web", provider: "http", config: {} }),
      integration({ id: "b", name: "No token", has_credential: false }),
      integration({ id: "c", name: "Switched off", status: "disabled" }),
    ]);
    render();
    const select = await screen.findByLabelText(CHANNEL_FIELD);
    expect(select.querySelectorAll("option")).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Integrations" })).toHaveAttribute(
      "href",
      "/orgs/org-1/integrations",
    );
  });

  it("keeps showing the saved channel when its integration can no longer post", async () => {
    serve(on, [integration({ status: "disabled" })]);
    render();
    expect(await screen.findByLabelText(CHANNEL_FIELD)).toHaveDisplayValue(
      "Team Slack · C0123456789",
    );
  });

  it("sends a test message, only for what is saved", async () => {
    serve(on);
    render();
    const user = userEvent.setup();
    const button = await screen.findByRole("button", { name: "Send a test message" });
    await user.selectOptions(screen.getByLabelText(CHANNEL_FIELD), "Team Slack · C0999999999");
    expect(button).toBeDisabled();
    await user.selectOptions(screen.getByLabelText(CHANNEL_FIELD), "Team Slack · C0123456789");
    await user.click(button);
    expect(await screen.findByText(/Test message sent/)).toBeInTheDocument();
  });

  it("shows why a test message failed", async () => {
    serve(on, undefined, apiError(502, "slack_alert_failed", "The Slack app is not there."));
    render();
    await userEvent
      .setup()
      .click(await screen.findByRole("button", { name: "Send a test message" }));
    expect(await screen.findByText("The Slack app is not there.")).toBeInTheDocument();
  });

  it("warns when the latest alert did not arrive", async () => {
    serve({
      ...on,
      slack: {
        ...on.slack!,
        last_attempt_at: "2026-12-14T10:00:00Z",
        last_error: "That Slack channel is archived.",
      },
    });
    render();
    await waitFor(() =>
      expect(screen.getByText(/That Slack channel is archived/)).toBeInTheDocument(),
    );
  });
});
