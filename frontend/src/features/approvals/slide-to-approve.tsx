"use client";

import { useRef, useState, type PointerEvent } from "react";
import { ChevronsRight } from "lucide-react";

import { cn } from "@/lib/utils";

const HANDLE = 56;
const GAP = 6;
/** How far the handle must be taken before letting go approves. */
const ENOUGH = 0.95;

type Props = { disabled: boolean; onApprove: () => void };

/**
 * For thumbs: a deliberate drag all the way, so a stray tap can never approve anything. It stands in
 * for both presses (Approve, then confirm). Screen readers and keyboards use the Approve button.
 */
export function SlideToApprove({ disabled, onApprove }: Props) {
  const start = useRef<number | null>(null);
  const [progress, setProgress] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [sent, setSent] = useState(false);

  const reach = (event: PointerEvent<HTMLElement>) => {
    const travel = event.currentTarget.parentElement!.clientWidth - HANDLE - GAP * 2;
    return Math.min(1, Math.max(0, (event.clientX - (start.current ?? event.clientX)) / travel));
  };
  const stop = () => {
    start.current = null;
    setDragging(false);
    setProgress(0);
  };

  const at = disabled && sent ? 1 : progress;
  return (
    <div
      aria-hidden="true"
      className={cn("slide", dragging && "slide-dragging", disabled && "opacity-70")}
      style={{ "--at": at } as React.CSSProperties}
    >
      <span className="slide-fill" />
      <span className="slide-words">{disabled && sent ? "Approving…" : "Slide to approve"}</span>
      <span
        data-testid="slide-handle"
        className="slide-handle"
        onPointerDown={(event) => {
          if (disabled) return;
          start.current = event.clientX;
          setSent(false);
          setDragging(true);
          event.currentTarget.setPointerCapture?.(event.pointerId);
        }}
        onPointerMove={(event) => {
          if (start.current !== null) setProgress(reach(event));
        }}
        onPointerUp={(event) => {
          if (start.current === null) return;
          const enough = reach(event) >= ENOUGH;
          stop();
          if (!enough) return;
          navigator.vibrate?.(20);
          setSent(true);
          onApprove();
        }}
        onPointerCancel={stop}
      >
        <ChevronsRight className="size-6" />
      </span>
    </div>
  );
}
