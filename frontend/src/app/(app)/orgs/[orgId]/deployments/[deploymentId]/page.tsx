import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { DeploymentDetailPage } from "@/features/deployments/deployment-detail-page";

export const metadata: Metadata = { title: "Deployment" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading deployment" />}>
      <DeploymentDetailPage />
    </Suspense>
  );
}
