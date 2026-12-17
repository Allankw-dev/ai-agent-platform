"use client";

import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { useAuth } from "@/features/auth/auth-provider";

const SIGN_IN = buttonVariants({ size: "sm", variant: "ghost" });
const GET_STARTED = buttonVariants({ size: "sm" });

/** Sign in / Get started for visitors; a Dashboard link for people who are signed in.
 *
 * The slot is always as wide as the visitor's two buttons (an invisible copy sets its width), so
 * nothing in the header moves when we find out who is here. Before, the menu slid sideways as the
 * page woke up, and on a slow phone a tap made in that moment landed beside its link. */
export function HeaderAuthLinks() {
  const { status } = useAuth();
  return (
    <div className="grid justify-items-end *:[grid-area:1/1]">
      <div aria-hidden className="invisible flex items-center gap-2">
        <span className={SIGN_IN}>Sign in</span>
        <span className={GET_STARTED}>Get started</span>
      </div>
      {status === "authenticated" && (
        <Link href="/dashboard" className={GET_STARTED}>
          Dashboard
        </Link>
      )}
      {status === "unauthenticated" && (
        <div className="flex items-center gap-2">
          <Link href="/login" className={SIGN_IN}>
            Sign in
          </Link>
          <Link href="/register" className={GET_STARTED}>
            Get started
          </Link>
        </div>
      )}
    </div>
  );
}
