import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { WebhookDetailPage } from "@/features/webhooks/webhook-detail-page";

export const metadata: Metadata = { title: "Webhook" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading webhook" />}>
      <WebhookDetailPage />
    </Suspense>
  );
}
