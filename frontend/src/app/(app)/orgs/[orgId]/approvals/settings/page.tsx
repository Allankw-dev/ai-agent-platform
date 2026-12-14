import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { ApprovalSettingsPage } from "@/features/approvals/approval-settings-page";

export const metadata: Metadata = { title: "Approval settings" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading approval settings" />}>
      <ApprovalSettingsPage />
    </Suspense>
  );
}
