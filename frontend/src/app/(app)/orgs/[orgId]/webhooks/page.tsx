import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { WebhooksListPage } from "@/features/webhooks/webhooks-list-page";

export const metadata: Metadata = { title: "Webhooks" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading webhooks" />}>
      <WebhooksListPage />
    </Suspense>
  );
}
