import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { STARTERS, starterById } from "@/features/agents/starters";
import { PAGE, PageIntro } from "@/features/marketing/page-intro";
import { cn } from "@/lib/utils";

/** One page per starter agent, written from the starter itself, so it can only say what it does. */

// Cache Components renders an unknown id on request (no dynamicParams): notFound() answers 404.
export async function generateStaticParams() {
  return STARTERS.map(({ id }) => ({ id }));
}

export async function generateMetadata({
  params,
}: PageProps<"/use-cases/[id]">): Promise<Metadata> {
  const starter = starterById((await params).id);
  if (!starter) return {};
  return {
    title: starter.name,
    description: starter.description,
    alternates: { canonical: `/use-cases/${starter.id}` },
  };
}

export default async function UseCasePage({ params }: PageProps<"/use-cases/[id]">) {
  const starter = starterById((await params).id);
  if (!starter) notFound();
  const needs = ["Your AI account (Google Gemini today)", ...starter.needs];
  const waits = starter.tools.some((tool) => tool.requiresApproval);

  return (
    <article className={PAGE}>
      <PageIntro title={starter.name} crumb={{ href: "/use-cases", label: "Use cases" }}>
        <p>{starter.description}</p>
      </PageIntro>

      <div className="mt-16 grid gap-6 sm:grid-cols-2">
        <section className="rounded-2xl bg-card p-6">
          <h2 className="text-lg font-semibold">Does on its own</h2>
          <ul className="mt-3 list-disc space-y-1.5 pl-5 text-muted-foreground">
            {starter.alone.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ul>
        </section>
        <section className="overflow-hidden rounded-2xl bg-card">
          {/* Amber means "waiting for a person" (docs/look.md): only where something waits. */}
          <span aria-hidden="true" className={cn("block h-2", waits ? "stripes" : "bg-border")} />
          <div className="p-6 pt-4">
            <h2 className="text-lg font-semibold">Asks you first</h2>
            <p className="mt-3 text-muted-foreground">{starter.asks}</p>
          </div>
        </section>
      </div>

      <section className="mt-16">
        <h2 className="text-2xl font-semibold tracking-tight">What it needs</h2>
        <ul className="mt-4 list-disc space-y-1.5 pl-5 text-muted-foreground">
          {needs.map((need) => (
            <li key={need} className="first-letter:uppercase">
              {need}
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-16">
        <h2 className="text-2xl font-semibold tracking-tight">Try it with a message like this</h2>
        <blockquote className="mt-4 border-l-4 border-border pl-5 text-lg">
          {starter.example}
        </blockquote>
      </section>

      <section className="mt-16">
        <h2 className="text-2xl font-semibold tracking-tight">The instructions it starts with</h2>
        <p className="mt-3 text-muted-foreground">
          Word for word. You can change them after you create the agent.
        </p>
        <details className="mt-4 rounded-2xl bg-card p-6">
          <summary className="cursor-pointer font-medium">Show the instructions</summary>
          <pre className="mt-4 whitespace-pre-wrap break-words font-mono text-sm text-muted-foreground">
            {starter.instructions}
          </pre>
        </details>
      </section>
    </article>
  );
}
