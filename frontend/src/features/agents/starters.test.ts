import { describe, expect, it } from "vitest";

import { toAgentConfig, validateAgentForm } from "@/features/agents/agent-form-model";
import { STARTERS, starterById, starterValues, type Starter } from "@/features/agents/starters";

/** Filled in as a person would, with the integration's type standing in for its id. */
function filledIn(starter: Starter) {
  const values = starterValues(starter, {
    name: starter.name,
    facts: starter.question.example,
    channel: starter.tools.some((tool) => tool.provider === "slack") ? "C0123456789" : null,
  });
  return {
    ...values,
    tools: values.tools.map((tool) =>
      tool.provider ? { ...tool, config: { integration_id: tool.provider } } : tool,
    ),
  };
}

describe("the starter agents", () => {
  it("are what the API's own test creates (update the file with `npx vitest run starters -u`)", async () => {
    const requests = STARTERS.map((starter) => {
      const values = filledIn(starter);
      return {
        name: values.name,
        description: values.description,
        config: toAgentConfig(values),
      };
    });
    await expect(`${JSON.stringify(requests, null, 2)}\n`).toMatchFileSnapshot(
      "../../../../backend/tests/fixtures/starter_agents.json",
    );
  });

  it.each(STARTERS)("$name is complete once its question is answered", (starter) => {
    expect(validateAgentForm(filledIn(starter), "create")).toEqual({});
    expect(starter.example.trim()).not.toBe("");
    expect(starterById(starter.id)).toBe(starter);
  });

  it("ask before everything that leaves Ackgate", () => {
    const posting = STARTERS.flatMap((s) => s.tools).filter((t) => t.key === "slack.send_message");
    expect(posting.length).toBeGreaterThan(0);
    expect(posting.every((tool) => tool.requiresApproval)).toBe(true);
  });

  it("start with two that need nothing else", () => {
    expect(STARTERS.filter((s) => s.needs.length === 0).map((s) => s.id)).toEqual([
      "reply-drafter",
      "price-helper",
    ]);
  });

  it("leave no empty heading when the question is not answered", () => {
    const starter = starterById("reply-drafter")!;
    const values = starterValues(starter, { name: "A", facts: "  ", channel: null });
    expect(values.instructions).toBe(starter.instructions);
  });
});
