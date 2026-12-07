import { Badge } from "@/components/ui/badge";
import type { FireOutcome } from "@/lib/api/types";

const LABELS: Record<FireOutcome, string> = {
  started: "Started",
  missed: "Missed",
  skipped: "Skipped",
  failed: "Failed",
};

const VARIANTS: Record<FireOutcome, "success" | "accent" | "muted" | "danger"> = {
  started: "success",
  missed: "accent",
  skipped: "muted",
  failed: "danger",
};

export function FireOutcomeBadge({ outcome }: { outcome: FireOutcome }) {
  return <Badge variant={VARIANTS[outcome]}>{LABELS[outcome]}</Badge>;
}
