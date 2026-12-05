import { Badge } from "@/components/ui/badge";
import type { ApiKeyStatus } from "@/lib/api/types";

const LABELS: Record<ApiKeyStatus, string> = {
  active: "Active",
  revoked: "Revoked",
  expired: "Expired",
};

const VARIANTS: Record<ApiKeyStatus, "success" | "danger" | "muted"> = {
  active: "success",
  revoked: "danger",
  expired: "muted",
};

export function ApiKeyStatusBadge({ status }: { status: ApiKeyStatus }) {
  return <Badge variant={VARIANTS[status]}>{LABELS[status]}</Badge>;
}
