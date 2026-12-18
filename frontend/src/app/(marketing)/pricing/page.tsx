import type { Metadata } from "next";

import { PAGE, PageIntro } from "@/features/marketing/page-intro";

export const metadata: Metadata = {
  title: "Pricing",
  description:
    "Ackgate is free while it is in beta. Approvals, limits and the emergency stop will be in every plan.",
  alternates: { canonical: "/pricing" },
};

/** The plans in docs/product-plan.md. Amounts are decided during the beta, from measured cost. */
const PLANS = [
  {
    name: "Free",
    for: "One person trying it",
    members: "1",
    automation: "Schedules and webhooks, limited",
  },
  {
    name: "Pro",
    for: "One person relying on it",
    members: "A few",
    automation: "Schedules and webhooks",
  },
  { name: "Team", for: "A company", members: "Many", automation: "Schedules and webhooks" },
];

export default function PricingPage() {
  return (
    <div className={PAGE}>
      <PageIntro title="Free while Ackgate is in beta">
        <p>
          There is nothing to pay during the beta. Paid plans come later, priced from what running
          agents really costs, and you will be told before anything changes.
        </p>
      </PageIntro>

      <section className="mt-16">
        <h2 className="text-2xl font-semibold tracking-tight">Plans to come</h2>
        <ul className="mt-6 grid gap-6 md:grid-cols-3">
          {PLANS.map((plan) => (
            <li key={plan.name} className="rounded-2xl bg-card p-6">
              <h3 className="text-lg font-semibold">{plan.name}</h3>
              <dl className="mt-3 space-y-2 text-sm">
                <div>
                  <dt className="text-muted-foreground">For</dt>
                  <dd>{plan.for}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Members</dt>
                  <dd>{plan.members}</dd>
                </div>
                <div>
                  <dt className="text-muted-foreground">Automation</dt>
                  <dd>{plan.automation}</dd>
                </div>
              </dl>
            </li>
          ))}
        </ul>
        <p className="mt-8 border-l-4 border-success pl-5 text-lg">
          Approvals, limits, the emergency stop and keeping each organization&apos;s data apart are
          in every plan. Safety is never an upgrade.
        </p>
      </section>
    </div>
  );
}
