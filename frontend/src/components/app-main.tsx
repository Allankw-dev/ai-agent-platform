"use client";

import { usePathname } from "next/navigation";

/** An organization's pages bring their own side menu and use the full width. */
export const isOrgPage = (path: string) => /^\/orgs\/(?!new(\/|$))[^/]+/.test(path);

export function AppMain({ children }: { children: React.ReactNode }) {
  const wide = isOrgPage(usePathname());
  return (
    <main className={wide ? "w-full flex-1" : "mx-auto w-full max-w-6xl flex-1 px-6 py-10"}>
      {children}
    </main>
  );
}
