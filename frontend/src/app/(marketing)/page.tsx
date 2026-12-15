import type { Metadata } from "next";
import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { DecideDemo } from "@/features/home/decide-demo";
import { GateScene } from "@/features/home/gate-scene";
import { siteUrl, structuredData } from "@/lib/site";
import { cn } from "@/lib/utils";

const features = [
  {
    title: "Versioned agents",
    body: "Write instructions, pick a model and set limits. Every change is a version you can roll back.",
  },
  {
    title: "Controlled tools",
    body: "Agents only get the tools you grant: HTTP APIs, Slack and built-in utilities. Every call is checked before it runs.",
  },
  {
    title: "Human approvals",
    body: "Sending messages, deleting data or changing resources can pause for a person to approve or reject.",
  },
  {
    title: "Full execution history",
    body: "Inspect each step, tool call, error and duration of every run, live while it happens.",
  },
  {
    title: "Organization isolation",
    body: "Teams share a platform but never each other's data, enforced in the app and in the database.",
  },
  {
    title: "Usage and cost tracking",
    body: "See tokens and estimated cost per run and per agent, with limits that stop runaway executions.",
  },
];

const steps: { title: string; body: string; gate?: boolean }[] = [
  { title: "Define an agent", body: "Give it instructions, a model and a set of allowed tools." },
  {
    title: "Run a task",
    body: "Start it by hand, through the API, on a schedule or from a webhook.",
  },
  {
    title: "The agent works in a loop",
    body: "The model asks to use a tool; the platform validates the request, checks permissions and runs it.",
  },
  {
    title: "Approve what matters",
    gate: true,
    body: "Sensitive actions pause the run until a person decides.",
  },
  { title: "Review the result", body: "Every step, token and cost is recorded for inspection." },
];

const principles = [
  "Organization data is isolated in the application and again in the database.",
  "Model-generated tool arguments are never trusted; they are validated against each tool's schema.",
  "No AI-generated code or shell commands are ever executed.",
  "Saved keys and secrets are encrypted and never returned by the API.",
];

const WIDE = "mx-auto w-full max-w-7xl px-6";

export const metadata: Metadata = { alternates: { canonical: "/" } };

// JSON for search engines, not a script: "<" is escaped so the text can never end the tag.
const STRUCTURED = JSON.stringify(structuredData(siteUrl())).replace(/</g, "\\u003c");

export default function Home() {
  return (
    <div className="overflow-x-clip">
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: STRUCTURED }} />
      <section className={cn(WIDE, "flex min-h-[calc(100svh-4rem)] flex-col pb-6 pt-10")}>
        <h1 className="display">
          AI agents that ask <br className="max-sm:hidden" />
          before they act
        </h1>
        <div className="mt-6 flex flex-wrap items-center justify-between gap-x-10 gap-y-6">
          <p className="max-w-[46ch] text-lg text-muted-foreground">
            Your agent does the work, then waits at the gate. Nothing is sent, posted or changed
            until you let it through.
          </p>
          <div className="flex flex-wrap gap-3">
            <Link href="/register" className={buttonVariants({ size: "lg" })}>
              Get started
            </Link>
            <Link
              href="/#how-it-works"
              className={buttonVariants({ size: "lg", variant: "outline" })}
            >
              See how it works
            </Link>
          </div>
        </div>
        <GateScene />
      </section>

      <section className={cn(WIDE, "py-24 sm:py-32")}>
        <h2 className="headline">Decide here. It is on record there.</h2>
        <p className="mb-12 mt-5 max-w-[60ch] text-lg text-muted-foreground">
          Every decision is kept with the name of the person who made it. Approve one of these
          samples and watch where it goes.
        </p>
        <DecideDemo />
      </section>

      <section id="how-it-works" className="scroll-mt-20 bg-card">
        <div className={cn(WIDE, "py-24 sm:py-32")}>
          <h2 className="headline">How it works</h2>
          <ol className="mt-14 grid gap-x-8 gap-y-10 md:grid-cols-5">
            {steps.map((step, index) => (
              <li key={step.title}>
                <span
                  aria-hidden="true"
                  className={cn(
                    "mb-5 block h-2.5 rounded-full",
                    step.gate ? "stripes" : "bg-border",
                  )}
                />
                <h3 className="text-lg font-semibold">
                  {index + 1}. {step.title}
                </h3>
                <p className="mt-1.5 text-muted-foreground">{step.body}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section
        id="features"
        className={cn(WIDE, "grid scroll-mt-20 gap-12 py-24 sm:py-32 lg:grid-cols-[1fr_1.3fr]")}
      >
        <div className="lg:sticky lg:top-28 lg:self-start">
          <h2 className="headline">Built for real operations</h2>
          <p className="mt-5 max-w-[42ch] text-lg text-muted-foreground">
            Not a chatbot. A platform for agents that act on your systems, with the controls a
            business needs.
          </p>
        </div>
        <dl className="divide-y divide-border">
          {features.map(({ title, body }) => (
            <div key={title} className="grid gap-x-8 gap-y-1.5 py-6 sm:grid-cols-[14rem_1fr]">
              <dt className="text-lg font-semibold">{title}</dt>
              <dd className="text-muted-foreground">{body}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="security" className="scroll-mt-20 bg-card">
        <div className={cn(WIDE, "py-24 sm:py-32")}>
          <h2 className="headline">Designed for least privilege</h2>
          <ul className="mt-12 grid gap-x-16 gap-y-8 text-lg md:grid-cols-2">
            {principles.map((principle) => (
              <li key={principle} className="border-l-4 border-success pl-5">
                {principle}
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}
