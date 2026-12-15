"use client";

import { Ellipsis } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useDisclosure } from "@/lib/use-disclosure";

/** The actions used less often, out of the way of the main one. Their order is the caller's. */
export function MoreMenu({ children }: { children: (close: () => void) => React.ReactNode }) {
  const { open, box, button, toggle, close } = useDisclosure();
  return (
    <div ref={box} className="relative">
      <Button
        ref={button}
        variant="outline"
        size="icon"
        aria-label="More actions"
        aria-expanded={open}
        onClick={toggle}
      >
        <Ellipsis aria-hidden="true" className="size-5" />
      </Button>
      {open && (
        <div className="pop absolute left-0 top-full z-20 mt-2 flex min-w-52 flex-col gap-0.5 rounded-2xl border border-border bg-card p-1.5 shadow-xl [&>button]:justify-start [&>button]:rounded-xl">
          {children(close)}
        </div>
      )}
    </div>
  );
}
