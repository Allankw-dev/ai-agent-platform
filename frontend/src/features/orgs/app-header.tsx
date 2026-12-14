"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { Brand } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { useAuth } from "@/features/auth/auth-provider";
import { OrgSwitcher } from "@/features/orgs/org-switcher";

export function AppHeader() {
  const router = useRouter();
  const { user, signOut } = useAuth();

  return (
    <header className="sticky top-0 z-20 border-b border-border/60 bg-background/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-2 px-6 sm:gap-4">
        <div className="flex min-w-0 items-center gap-2 sm:gap-4">
          <Link href="/dashboard" className="rounded-lg">
            <Brand shortOnPhone />
          </Link>
          <OrgSwitcher />
        </div>
        <nav aria-label="Account" className="flex shrink-0 items-center gap-1 text-sm sm:gap-2">
          <Link
            href="/profile"
            className="hidden max-w-48 truncate text-muted-foreground hover:text-foreground sm:inline"
          >
            {user?.email}
          </Link>
          <ThemeToggle />
          <Button
            variant="outline"
            size="sm"
            onClick={async () => {
              router.replace("/");
              await signOut();
            }}
          >
            Sign out
          </Button>
        </nav>
      </div>
    </header>
  );
}
