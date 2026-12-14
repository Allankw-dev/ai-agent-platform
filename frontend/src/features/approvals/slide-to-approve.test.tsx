import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { SlideToApprove } from "@/features/approvals/slide-to-approve";

/** The track is 300 px wide and the handle 56 px, so the handle can travel 232 px. */
function show(disabled = false) {
  const onApprove = vi.fn();
  const view = render(<SlideToApprove disabled={disabled} onApprove={onApprove} />);
  const handle = screen.getByTestId("slide-handle");
  Object.defineProperty(handle.parentElement!, "clientWidth", { value: 300 });
  const drag = (to: number, end: "pointerUp" | "pointerCancel" = "pointerUp") => {
    fireEvent.pointerDown(handle, { clientX: 10, pointerId: 1 });
    fireEvent.pointerMove(handle, { clientX: 10 + to, pointerId: 1 });
    fireEvent[end](handle, { clientX: 10 + to, pointerId: 1 });
  };
  return { onApprove, drag, handle, ...view };
}

describe("sliding to approve", () => {
  it("approves once when the handle is dragged all the way", () => {
    const { onApprove, drag } = show();
    drag(232);
    expect(onApprove).toHaveBeenCalledTimes(1);
  });

  it("does nothing when let go early", () => {
    const { onApprove, drag } = show();
    drag(180);
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("does nothing when the phone interrupts the drag, even at the end", () => {
    const { onApprove, drag } = show();
    drag(232, "pointerCancel");
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("does nothing on a tap of the track or the handle", () => {
    const { onApprove, handle } = show();
    fireEvent.click(handle);
    fireEvent.pointerDown(handle.parentElement!, { clientX: 290, pointerId: 1 });
    fireEvent.pointerUp(handle.parentElement!, { clientX: 290, pointerId: 1 });
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("does nothing while a decision is being saved", () => {
    const { onApprove, drag } = show(true);
    drag(232);
    expect(onApprove).not.toHaveBeenCalled();
  });

  it("is hidden from screen readers, which use the Approve button instead", () => {
    const { container } = show();
    expect(container.firstElementChild).toHaveAttribute("aria-hidden", "true");
  });
});
