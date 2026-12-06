import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { ScheduleDetailPage } from "@/features/schedules/schedule-detail-page";

export const metadata: Metadata = { title: "Schedule" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading schedule" />}>
      <ScheduleDetailPage />
    </Suspense>
  );
}
