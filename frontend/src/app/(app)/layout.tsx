import type { Metadata } from "next";
import { Suspense } from "react";

import { AppMain } from "@/components/app-main";
import { Spinner } from "@/components/ui/spinner";
import { RequireAuth } from "@/features/auth/require-auth";
import { AppHeader } from "@/features/orgs/app-header";

// Signed-in pages are private: never in search results, and nothing to follow from them.
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    // RequireAuth reads the current path, which is only known at request time.
    <Suspense
      fallback={
        <div className="grid min-h-64 place-items-center p-8">
          <Spinner />
        </div>
      }
    >
      <RequireAuth>
        <AppHeader />
        <AppMain>{children}</AppMain>
      </RequireAuth>
    </Suspense>
  );
}
