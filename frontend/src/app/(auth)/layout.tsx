import type { Metadata } from "next";
import Link from "next/link";

import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";

// Sign-in forms are not search results; their links back to the site may still be followed.
export const metadata: Metadata = { robots: { index: false, follow: true } };

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex flex-1 flex-col">
      <header className="mx-auto flex h-16 w-full max-w-6xl items-center justify-between px-6">
        <Link href="/" className="rounded-lg">
          <Brand />
        </Link>
        <ThemeToggle />
      </header>
      <main className="grid flex-1 place-items-center px-6 pb-16">{children}</main>
    </div>
  );
}
