import { Badge } from "@/components/ui/badge";
import type { DeploymentStatus } from "@/lib/api/types";

const LABELS: Record<DeploymentStatus, string> = {
  active: "Active",
  paused: "Paused",
  retired: "Retired",
};

const VARIANTS: Record<DeploymentStatus, "success" | "accent" | "muted"> = {
  active: "success",
  paused: "accent",
  retired: "muted",
};

export function DeploymentStatusBadge({ status }: { status: DeploymentStatus }) {
  return <Badge variant={VARIANTS[status]}>{LABELS[status]}</Badge>;
}
