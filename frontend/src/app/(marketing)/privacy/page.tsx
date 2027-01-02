import type { Metadata } from "next";
import Link from "next/link";

import { LegalPage, List, Mail, Section, Who } from "@/features/legal/legal-page";
import { operator } from "@/lib/legal";

export const metadata: Metadata = {
  title: "Privacy policy",
  description:
    "What Ackgate collects, why, who else handles it, how long it is kept, and how to see, correct or delete it.",
  alternates: { canonical: "/privacy" },
};

/**
 * Every promise here is something the product does. Keep it in step with the code: the keeping
 * times come from backend migration 0025 (docs/auth.md, "Deleting an account").
 */
export default function PrivacyPage() {
  const who = operator();
  return (
    <LegalPage title="Privacy policy">
      <Section title="Who is responsible">
        <Who operator={who} />
        <p>
          For your account, the operator decides how your details are used (the &ldquo;data
          controller&rdquo; under Kenya&apos;s Data Protection Act, 2019, and the EU&apos;s GDPR).
          For what an organization puts into Ackgate, such as its agents&apos; instructions and the
          messages and records its agents work on, the organization decides what goes in and why,
          and Ackgate handles it on the organization&apos;s behalf.
        </p>
      </Section>

      <Section title="What we collect">
        <List>
          <li>
            <strong>Your account:</strong> your email address, and the name you give, if any. Your
            password is kept by our sign-in provider as a one-way hash; Ackgate never sees it.
          </li>
          <li>
            <strong>What your organization stores:</strong> agents and their instructions, runs
            (what an agent was asked, each step it took and its answer), approvals and their notes,
            schedules, webhooks and connections. Keys and passwords for connections are encrypted
            and never shown again, in any answer, log or record.
          </li>
          <li>
            <strong>An activity record</strong> for each organization: who did what, and when, so
            its members can see who approved an action or changed a setting.
          </li>
          <li>
            <strong>Technical records:</strong> error reports contain ids, names of actions and
            counts, never what anyone typed. Our hosting providers keep short request logs, which
            include your IP address.
          </li>
        </List>
        <p>
          There are no advertising or tracking cookies, and no analytics service. Your browser keeps
          your sign-in session and your light or dark choice in its own storage, on your device.
        </p>
      </Section>

      <Section title="Why we use it">
        <List>
          <li>
            To run the service you signed up for: your account, your organizations and agents.
          </li>
          <li>
            To keep it safe: to stop misuse, limit how often it can be called, and find faults.
          </li>
          <li>To tell you about your account, such as confirming your address.</li>
        </List>
        <p>
          We do not sell your data, use it for advertising, or use what you store to train AI
          models.
        </p>
      </Section>

      <Section title="Who else handles it">
        <p>These providers handle data for us, each only for the job named:</p>
        <List>
          <li>
            <strong>Supabase</strong>: the database and sign-in, in Frankfurt, Germany. It also
            sends the sign-in emails.
          </li>
          <li>
            <strong>Render</strong>: runs the application and its agents, in Frankfurt, Germany.
          </li>
          <li>
            <strong>Vercel</strong>: serves this website, from servers around the world.
          </li>
          <li>
            <strong>Sentry</strong>: error reports, in the EU, without anything a person typed.
          </li>
          <li>
            <strong>The AI provider your organization chooses</strong>, such as Google Gemini:
            receives what an agent sends it while it runs, under that provider&apos;s own terms.
            Some providers&apos; free plans allow them to use what is sent to improve their
            products; an organization can connect its own paid account instead.
          </li>
          <li>
            <strong>Services your organization connects</strong>, such as Slack or an address an
            agent is allowed to call: receive what an agent sends them, when your organization set
            it up to.
          </li>
        </List>
        <p>
          Your data is stored in the European Union, outside Kenya, with providers that protect it
          under their own data-protection commitments. The one exception is backup copies of the
          database: they are encrypted, and the person responsible keeps them in Kenya too, so that
          a fault at a provider cannot lose your data.
        </p>
      </Section>

      <Section title="How long it is kept">
        <List>
          <li>Your account: until you delete it.</li>
          <li>
            An organization&apos;s agents, runs and other records: while the organization exists.
            Deleting the organization removes them at once.
          </li>
          <li>
            A deleted organization&apos;s activity record: 12 months after the deletion, so what
            happened can still be looked into, then it is removed.
          </li>
          <li>
            A note that an account was deleted (its id and the time, nothing else), which stops an
            old sign-in from bringing it back: 30 days.
          </li>
          <li>
            If the database has backups, deleted data leaves them within 30 days, as they are
            replaced.
          </li>
        </List>
      </Section>

      <Section title="Deleting your account">
        <p>
          You can delete your account yourself, on your <Link href="/profile">profile page</Link>.
          Your profile, your sign-in and your memberships go at once, and your name and email
          address are removed from the activity of the organizations you belonged to. What you made
          inside an organization belongs to it and stays, without your name. If you are the only
          owner of an organization, make someone else an owner or delete the organization first.
        </p>
      </Section>

      <Section title="Your rights">
        <p>
          You may ask to see the personal data we hold about you, to have it corrected, to have it
          deleted, to receive a copy in a common format, and to object to how it is used.
          {who ? (
            <>
              {" "}
              Write to <Mail address={who.email} />; we answer within 30 days.
            </>
          ) : null}
        </p>
        <p>
          If you think we have handled your data wrongly, you may complain to Kenya&apos;s Office of
          the Data Protection Commissioner, or, in the EU, to your country&apos;s data-protection
          authority.
        </p>
      </Section>

      <Section title="Security">
        <p>
          Every organization&apos;s data is kept apart twice: by the application, and by the
          database itself, which refuses to show one organization&apos;s rows to another. Keys and
          passwords for connections are encrypted. Everything travels over encrypted connections. No
          system is perfectly safe; if a breach puts your data at risk, we will tell you and the
          Data Protection Commissioner as the law requires.
        </p>
      </Section>

      <Section title="Children">
        <p>Ackgate is for businesses and adults. It is not meant for anyone under 18.</p>
      </Section>

      <Section title="Changes to this policy">
        <p>
          If we change this policy in a way that matters, we will tell signed-in users before the
          change takes effect. The date at the top shows the current version.
        </p>
      </Section>
    </LegalPage>
  );
}
