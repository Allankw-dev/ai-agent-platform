import { Suspense } from "react";
import type { Metadata } from "next";

import { LoginForm } from "@/features/auth/login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function Page({ searchParams }: PageProps<"/login">) {
  return (
    <Suspense>
      {searchParams.then(({ next }) => (
        <LoginForm next={typeof next === "string" ? next : null} />
      ))}
    </Suspense>
  );
}
