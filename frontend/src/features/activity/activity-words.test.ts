import { describe, expect, it } from "vitest";

import { WORDS, describeActivity, type Part } from "@/features/activity/activity-words";
import { activityItem as item } from "@/test/activity";

const plain = (parts: Part[]) =>
  parts.map((part) => (typeof part === "string" ? part : part.name)).join("");
const says = (overrides: Parameters<typeof item>[0]) =>
  plain(describeActivity("org-1", item(overrides)).parts);
const link = (overrides: Parameters<typeof item>[0]) =>
  describeActivity("org-1", item(overrides)).link;

const calculator = {
  approval_id: "appr-1",
  tool_key: "utility.calculate",
  tool_name: "Calculator",
  trigger: null,
};

describe("activity in words", () => {
  it("has words for exactly what the server records", async () => {
    // The backend checks this list against its own code (tests/test_activity_actions.py).
    await expect(`${JSON.stringify(Object.keys(WORDS).sort(), null, 2)}\n`).toMatchFileSnapshot(
      "../../../../backend/tests/fixtures/activity_actions.json",
    );
  });

  it("tells the story of an approval", () => {
    const asked = { ...calculator, action: "approval.requested", person: null };
    expect(says({ ...asked, waiting: true })).toBe(
      "Price helper is waiting for someone to allow the calculator",
    );
    expect(link({ ...asked, waiting: true })).toEqual({
      label: "Review",
      href: "/orgs/org-1/approvals/appr-1",
    });
    expect(says(asked)).toBe("Price helper asked to use the calculator");
    expect(link(asked)).toBeNull();

    const approved = { ...calculator, action: "approval.approved" };
    expect(says(approved)).toBe("amina approved the calculator for Price helper");
    expect(link(approved)?.label).toBe("What was approved");

    const slack = { tool_key: "slack.send_message", tool_name: "Send Slack message" };
    const rejected = { ...calculator, ...slack, action: "approval.rejected", has_note: true };
    expect(says(rejected)).toBe("amina rejected a Slack message for Price helper, with a note");
    expect(link(rejected)?.label).toBe("Read the note");
    expect(link({ ...rejected, has_note: false })?.label).toBe("What was rejected");
  });

  it("names a tool it has no words for", () => {
    const other = { ...calculator, tool_key: "crm.update", tool_name: "Update CRM" };
    expect(says({ ...other, action: "approval.approved" })).toBe(
      "amina approved “Update CRM” for Price helper",
    );
    expect(says({ ...other, tool_name: null, action: "approval.requested" })).toBe(
      "Price helper asked to use “crm.update”",
    );
  });

  it.each([
    ["manual", "amina ran Price helper"],
    ["test", "amina ran Price helper"],
    ["schedule", "Price helper started on its schedule"],
    ["api", "Price helper was started with an API key"],
    ["webhook", "Price helper was started by a webhook"],
  ] as const)("says what started a %s run", (trigger, words) => {
    expect(
      says({ trigger, person: trigger === "manual" || trigger === "test" ? "amina" : null }),
    ).toBe(words);
    expect(link({ trigger })).toEqual({ label: "Open run", href: "/orgs/org-1/runs/run-1" });
  });

  it("says so when the log does not know who it was", () => {
    expect(says({ person: null })).toBe("Someone who has left ran Price helper");
  });

  it("links only to what still exists", () => {
    expect(describeActivity("org-1", item()).parts.at(-1)).toEqual({
      name: "Price helper",
      href: "/orgs/org-1/agents/agent-1",
    });
    const gone = { id: "agent-1", name: "Price helper", exists: false };
    expect(describeActivity("org-1", item({ agent: gone })).parts.at(-1)).toEqual({
      name: "Price helper",
    });
    const deployment = { id: "dep-1", name: "Shop", exists: true };
    const paused = { action: "deployment.paused", agent: null, run_id: null, subject: deployment };
    expect(describeActivity("org-1", item(paused)).parts.at(-1)).toEqual({
      name: "Shop",
      href: "/orgs/org-1/deployments/dep-1",
    });
    const member = { ...paused, action: "member.removed" };
    expect(describeActivity("org-1", item(member)).parts.at(-1)).toEqual({ name: "Shop" });
  });

  it("tells of a deleted account without saying whose", () => {
    expect(says({ action: "member.account_deleted", person: null, subject: null })).toBe(
      "A member deleted their account",
    );
  });

  it("says when what it was about is gone, name and all", () => {
    const gone = { agent: null, run_id: null, trigger: null, subject: null };
    expect(says({ ...gone, action: "schedule.updated" })).toBe(
      "amina changed the schedule (deleted since)",
    );
    expect(says({ ...gone, action: "credential.added" })).toBe(
      "amina added the key for a connection (deleted since)",
    );
  });

  it("describes people and settings", () => {
    const about = (name: string) => ({
      agent: null,
      run_id: null,
      trigger: null,
      subject: { id: "x", name, exists: true },
    });
    expect(says({ action: "agent.version_created", version: 2 })).toBe(
      "amina saved version 2 of Price helper",
    );
    expect(says({ ...about("Google Gemini"), action: "credential.added" })).toBe(
      "amina added the key for Google Gemini",
    );
    expect(says({ ...about("brian"), action: "member.role_changed", role: "admin" })).toBe(
      "amina changed the role of brian to admin",
    );
    expect(
      says({ ...about(""), subject: null, action: "invitation.accepted", role: "admin" }),
    ).toBe("amina joined as admin");
  });

  it("never leaves a gap when a name or number is missing", () => {
    const bare = { agent: null, subject: null, run_id: null, person: null, trigger: null };
    for (const action of [...Object.keys(WORDS), "something.added_later"]) {
      const words = says({ ...bare, action });
      expect(words, action).not.toMatch(/null|undefined|NaN| {2}|^ | $/);
    }
    expect(says({ ...bare, action: "something.added_later" })).toBe("A change was made");
    expect(says({ ...bare, person: "amina", action: "something.added_later" })).toBe(
      "amina made a change",
    );
  });
});
