import { cn } from "@/lib/utils";

/** Loading: a few grey lines where the page will be, and the words for screen readers. */
export function Spinner({ className, label = "Loading" }: { className?: string; label?: string }) {
  return (
    <div role="status" className={cn("w-full max-w-2xl space-y-3 py-2", className)}>
      <span className="sr-only">{label}…</span>
      <span aria-hidden="true" className="skeleton block h-7 w-2/5" />
      <span aria-hidden="true" className="skeleton block h-4 w-4/5" />
      <span aria-hidden="true" className="skeleton block h-24 w-full" />
    </div>
  );
}
