import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { ActivityPage } from "@/features/activity/activity-page";

export const metadata: Metadata = { title: "Activity" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading activity" />}>
      <ActivityPage />
    </Suspense>
  );
}
