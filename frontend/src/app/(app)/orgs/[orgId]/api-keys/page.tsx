import { Suspense } from "react";
import type { Metadata } from "next";

import { Spinner } from "@/components/ui/spinner";
import { ApiKeysPage } from "@/features/api-keys/api-keys-page";

export const metadata: Metadata = { title: "API keys" };

export default function Page() {
  return (
    <Suspense fallback={<Spinner label="Loading API keys" />}>
      <ApiKeysPage />
    </Suspense>
  );
}
