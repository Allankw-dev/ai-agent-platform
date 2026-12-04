import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { DeploymentsListPage } from "@/features/deployments/deployments-list-page";

export const metadata: Metadata = { title: "Deployments" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading deployments" />}>
      <DeploymentsListPage />
    </Suspense>
  );
}
