import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DecideDemo } from "@/features/home/decide-demo";
import { GateScene } from "@/features/home/gate-scene";

describe("the gate on the home page", () => {
  beforeEach(() => void vi.useFakeTimers());
  afterEach(() => void vi.useRealTimers());
  const press = (name: string) => act(() => screen.getByRole("button", { name }).click());
  const pass = (ms: number) => act(() => vi.advanceTimersByTime(ms));
  const arrived = () => screen.getByTestId("arrived").textContent;

  it("lets nothing through until the visitor approves", () => {
    render(<GateScene />);
    pass(60_000);
    expect(arrived()).toContain("Nothing arrives yet");
    press("Approve");
    pass(1_000);
    expect(arrived()).toContain("14 orders");
    expect(screen.getByRole("status")).toHaveTextContent("You approved it");
  });

  it("lets nothing through when the visitor rejects, then shows the next request", () => {
    render(<GateScene />);
    press("Reject");
    pass(1_000);
    expect(arrived()).toContain("Nothing arrives yet");
    pass(3_000);
    pass(3_000);
    expect(screen.getByText(/Price list keeper/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Waiting for you");
  });

  it("says it is a sample", () => {
    render(<GateScene />);
    expect(screen.getByText(/sample/i)).toBeInTheDocument();
  });
});

describe("the sample approvals", () => {
  const waiting = () => screen.getByRole("region", { name: /Waiting for you/ });
  const record = () => screen.getByRole("region", { name: "Activity" });

  it("moves a decided request into Activity", async () => {
    render(<DecideDemo />);
    await userEvent.click(within(waiting()).getAllByRole("button", { name: /^Approve/ })[0]);
    expect(within(record()).getByText(/You approved/)).toBeInTheDocument();
    expect(within(waiting()).getAllByRole("button", { name: /^Approve/ })).toHaveLength(2);
    await userEvent.click(within(waiting()).getAllByRole("button", { name: /^Reject/ })[0]);
    expect(within(record()).getByText(/You rejected/)).toBeInTheDocument();
  });

  it("can be started again once everything is decided", async () => {
    render(<DecideDemo />);
    for (let i = 0; i < 3; i++)
      await userEvent.click(within(waiting()).getAllByRole("button", { name: /^Approve/ })[0]);
    expect(within(waiting()).getByText(/Nothing is waiting/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Start the sample again" }));
    expect(within(waiting()).getAllByRole("button", { name: /^Approve/ })).toHaveLength(3);
    expect(within(record()).queryByText(/You approved/)).not.toBeInTheDocument();
  });
});
