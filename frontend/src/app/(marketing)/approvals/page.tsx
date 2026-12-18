import type { Metadata } from "next";

import { PAGE, PageIntro } from "@/features/marketing/page-intro";

export const metadata: Metadata = {
  title: "How approvals work",
  description:
    "An Ackgate agent stops before it sends, posts or changes anything, and waits for a person. Who can decide, what is limited, and what is kept on record.",
  alternates: { canonical: "/approvals" },
};

/** Only what is built and tested (docs/product-plan.md, "The promise"). */
const SECTIONS: { title: string; body: string[] }[] = [
  {
    title: "What waits for you",
    body: [
      "Reading a page, looking something up or working out a sum happens straight away. Anything that changes something outside Ackgate, such as posting to Slack or calling a service that changes data, stops the run and waits.",
      "You see exactly what the agent wants to do and the reason it gives. You can make any tool wait for approval, even a harmless one.",
    ],
  },
  {
    title: "Who decides",
    body: [
      "Owners and admins of the organization approve or reject. Switch on “a different person must approve” and whoever started a run cannot approve its actions.",
      "Alerts can go to a Slack channel. They carry names only, never what the agent wants to send. On a phone you approve by sliding all the way across, so a stray tap cannot do it.",
      "A request that nobody decides expires after 24 hours, and the run stops.",
    ],
  },
  {
    title: "Never twice",
    body: [
      "An approved action is carried out once. If a server fails in the middle of a run, the run is picked up again: steps that only read may be repeated, but an action that needed approval never is.",
    ],
  },
  {
    title: "Limits",
    body: [
      "Each organization has daily limits on runs and AI use. They are checked before a run starts, also when many start at the same moment. At the limit, a new run is refused with a clear message, never charged as a surprise.",
      "Each agent also has a step limit and a time limit for every run.",
    ],
  },
  {
    title: "One button stops everything",
    body: [
      "Owners and admins can stop all runs at once. Running and waiting runs are cancelled, and new ones are refused until someone resumes.",
    ],
  },
  {
    title: "A record of every decision",
    body: [
      "Every approval and rejection is kept with the name of the person who made it and when. Activity shows what happened, in plain sentences.",
    ],
  },
];

export default function ApprovalsPage() {
  return (
    <div className={PAGE}>
      <PageIntro title="How approvals work">
        <p>
          An agent does the work, then stops at the gate. Nothing is sent, posted or changed until a
          person lets it through.
        </p>
      </PageIntro>
      <div className="mt-16 divide-y divide-border border-y border-border">
        {SECTIONS.map((section) => (
          <section
            key={section.title}
            className="grid gap-x-8 gap-y-3 py-8 sm:grid-cols-[16rem_1fr]"
          >
            <h2 className="text-lg font-semibold">{section.title}</h2>
            <div className="space-y-3 text-muted-foreground">
              {section.body.map((paragraph) => (
                <p key={paragraph}>{paragraph}</p>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  );
}
