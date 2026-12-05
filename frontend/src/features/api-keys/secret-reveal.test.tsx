import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SecretReveal } from "@/features/api-keys/secret-reveal";
import { SECRET } from "@/test/api-keys";

describe("SecretReveal", () => {
  it("shows the key with a warning that it will not be shown again", () => {
    render(<SecretReveal title="Your new key" secret={SECRET} onDone={() => {}} />);
    expect(screen.getByRole("heading", { name: "Your new key" })).toBeInTheDocument();
    expect(screen.getByTestId("api-key-secret")).toHaveTextContent(SECRET);
    expect(screen.getByText(/It will not be shown again/)).toBeInTheDocument();
  });

  it("copies the key to the clipboard", async () => {
    const user = userEvent.setup();
    render(<SecretReveal title="Key" secret={SECRET} onDone={() => {}} />);
    await user.click(screen.getByRole("button", { name: "Copy key" }));
    expect(await screen.findByText("Copied.")).toBeInTheDocument();
    expect(await navigator.clipboard.readText()).toBe(SECRET);
  });

  it("says so when the browser will not let it copy", async () => {
    const user = userEvent.setup();
    vi.spyOn(navigator.clipboard, "writeText").mockRejectedValueOnce(new Error("blocked"));
    render(<SecretReveal title="Key" secret={SECRET} onDone={() => {}} />);
    await user.click(screen.getByRole("button", { name: "Copy key" }));
    expect(await screen.findByText(/Could not copy/)).toBeInTheDocument();
  });

  it("tells the page when it has been saved", async () => {
    const user = userEvent.setup();
    const done = vi.fn();
    render(<SecretReveal title="Key" secret={SECRET} onDone={done} />);
    await user.click(screen.getByRole("button", { name: "I have saved it" }));
    expect(done).toHaveBeenCalledTimes(1);
  });
});
