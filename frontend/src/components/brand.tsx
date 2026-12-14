import { cn } from "@/lib/utils";

/** The name with its sign: a gate that lifts when pointed at. */
export function Brand({ shortOnPhone = false }: { shortOnPhone?: boolean }) {
  return (
    <span className="brand inline-flex items-center gap-2 text-lg font-bold">
      <svg aria-hidden="true" viewBox="0 0 30 30" className="size-7">
        <rect x="3" y="9" width="8" height="19" rx="3" fill="currentColor" />
        <rect className="brand-arm" x="5" y="11" width="24" height="6" rx="3" />
      </svg>
      <span className={cn(shortOnPhone && "max-sm:sr-only")}>Ackgate</span>
    </span>
  );
}
