import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

/** The top of a public page: its heading, one sentence, and the way in. */
export function PageIntro({
  title,
  children,
  crumb,
}: {
  title: string;
  children: React.ReactNode;
  crumb?: { href: string; label: string };
}) {
  return (
    <header>
      {crumb && (
        <nav aria-label="Breadcrumb" className="mb-4 text-sm">
          <Link href={crumb.href} className="text-muted-foreground underline underline-offset-4">
            {crumb.label}
          </Link>
        </nav>
      )}
      <h1 className="headline">{title}</h1>
      <div className="mt-5 max-w-[60ch] text-lg text-muted-foreground">{children}</div>
      <Link href="/register" className={cn(buttonVariants({ size: "lg" }), "mt-8")}>
        Try it free
      </Link>
    </header>
  );
}

export const PAGE = "mx-auto w-full max-w-4xl px-6 py-16 sm:py-24";
