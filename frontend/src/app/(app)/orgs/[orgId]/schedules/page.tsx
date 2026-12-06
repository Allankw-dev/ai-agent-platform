import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { SchedulesListPage } from "@/features/schedules/schedules-list-page";

export const metadata: Metadata = { title: "Schedules" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading schedules" />}>
      <SchedulesListPage />
    </Suspense>
  );
}
