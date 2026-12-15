import { Suspense } from "react";
import type { Metadata } from "next";

import { OrgGeneralPage } from "@/features/orgs/org-general-page";

export const metadata: Metadata = { title: "General" };

export default function Page() {
  return (
    <Suspense>
      <OrgGeneralPage />
    </Suspense>
  );
}
