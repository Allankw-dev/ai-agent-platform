import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, List, Section, Who } from "@/features/legal/legal-page";
import { operator } from "@/lib/legal";

export const metadata: Metadata = {
  title: "Terms of use",
  description:
    "The terms for using Ackgate: your account, your agents and what they do, fair use, and the law that applies.",
  alternates: { canonical: "/terms" },
};

export default function TermsPage() {
  const who = operator();
  return (
    <LegalPage title="Terms of use">
      <Section title="Who you are agreeing with">
        <Who operator={who} />
        <p>
          By creating an account or using Ackgate you agree to these terms and to the{" "}
          <Link href="/privacy" className="underline underline-offset-4">
            privacy policy
          </Link>
          . If you use it for an organization, you confirm you may agree for it. You must be 18 or
          older.
        </p>
      </Section>

      <Section title="The service">
        <p>
          Ackgate lets organizations build AI agents that use tools, and asks a person before an
          agent takes an action that changes something. It is in beta and free while it is. If paid
          plans come, you will be told before anything changes, and nothing will be charged without
          your agreement.
        </p>
      </Section>

      <Section title="Your account">
        <p>
          Keep your sign-in details to yourself; you are responsible for what is done with your
          account. Tell us at once if you think someone else has used it. You can delete your
          account at any time on your profile page.
        </p>
      </Section>

      <Section title="Your agents and what they do">
        <List>
          <li>
            Your organization decides what its agents may do, which actions wait for a person, and
            who may approve them. It is responsible for the actions it approves and for the actions
            it lets run without approval.
          </li>
          <li>
            AI models make mistakes. Check what an agent proposes before you approve it, and do not
            rely on its answers where a mistake would cause harm.
          </li>
          <li>
            Your organization owns what it puts into Ackgate and what its agents produce. You give
            us only the rights needed to store and process it to run the service.
          </li>
          <li>Connect only accounts and services you are allowed to, and follow their terms.</li>
        </List>
      </Section>

      <Section title="Fair use">
        <p>Do not use Ackgate to:</p>
        <List>
          <li>break the law, or help someone else break it;</li>
          <li>send spam or messages people did not agree to receive;</li>
          <li>collect or use other people&apos;s personal data without a lawful reason;</li>
          <li>get into systems or data you are not allowed to reach;</li>
          <li>get around its limits or its approvals, or overload it.</li>
        </List>
        <p>
          We may pause or close an account that does, and, where we can, we will tell you why first.
        </p>
      </Section>

      <Section title="Availability and liability">
        <p>
          Ackgate is provided as it is, during its beta, without a promise that it will always be
          available or free of faults. As far as the law allows, we are not liable for indirect
          losses, such as lost profits or data, from using it or from what an agent does. Nothing
          here limits rights the law does not let us limit.
        </p>
      </Section>

      <Section title="Ending">
        <p>
          You may stop at any time by deleting your account. We may end the service, or your access,
          with reasonable notice, and at once if these terms are seriously broken.
        </p>
      </Section>

      <Section title="The law that applies">
        <p>
          These terms are governed by the laws of Kenya, and disputes go to the courts of Kenya. If
          you live elsewhere, you keep the protections your own country&apos;s law gives you.
        </p>
      </Section>

      <Section title="Changes to these terms">
        <p>
          If we change these terms in a way that matters, we will tell signed-in users before the
          change takes effect. The date at the top shows the current version.
        </p>
      </Section>
    </LegalPage>
  );
}
