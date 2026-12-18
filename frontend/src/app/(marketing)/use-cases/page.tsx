import type { Metadata } from "next";
import Link from "next/link";

import { STARTERS } from "@/features/agents/starters";
import { PAGE, PageIntro } from "@/features/marketing/page-intro";

export const metadata: Metadata = {
  title: "Use cases",
  description:
    "Ready-made AI agents for small businesses, from customer replies to daily figures. Each does the safe part itself and waits for you before anything is sent, posted or changed.",
  alternates: { canonical: "/use-cases" },
};

export default function UseCasesPage() {
  return (
    <div className={PAGE}>
      <PageIntro title="Agents you can start with today">
        <p>
          Each one is ready in a minute. It does the safe part by itself and waits for you before
          anything is sent, posted or changed.
        </p>
      </PageIntro>
      <ul className="mt-16 divide-y divide-border border-y border-border">
        {STARTERS.map((starter) => (
          <li key={starter.id} className="grid gap-x-8 gap-y-2 py-6 sm:grid-cols-[16rem_1fr]">
            <h2 className="text-lg font-semibold">
              <Link
                href={`/use-cases/${starter.id}`}
                className="underline decoration-border underline-offset-4 hover:decoration-foreground"
              >
                {starter.name}
              </Link>
            </h2>
            <div className="text-muted-foreground">
              <p>{starter.description}</p>
              <p className="mt-1.5 text-sm">Asks you first: {starter.asks}</p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
