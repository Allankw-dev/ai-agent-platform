import { LEGAL_UPDATED, type Operator } from "@/lib/legal";

/** A long document people read to the end: one column, a readable measure, plain headings. */
export function LegalPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <article className="mx-auto max-w-[70ch] px-6 py-16 md:py-24">
      <h1 className="headline">{title}</h1>
      <p className="mt-4 text-muted-foreground">Last updated {LEGAL_UPDATED}.</p>
      <div className="mt-10 space-y-10 leading-relaxed">{children}</div>
    </article>
  );
}

export function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="space-y-4">
      <h2 className="text-2xl font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

export function Mail({ address }: { address: string }) {
  return (
    <a href={`mailto:${address}`} className="underline underline-offset-4">
      {address}
    </a>
  );
}

/** Who runs this copy and how to reach them, or an honest line saying it was not set. */
export function Who({ operator }: { operator: Operator | null }) {
  if (!operator) {
    return (
      <p className="border-l-4 border-border pl-5">
        This copy of Ackgate has not been given its operator&apos;s name and contact address. Ask
        whoever gave you its address who runs it.
      </p>
    );
  }
  return (
    <p>
      Ackgate at this address is run by <strong>{operator.name}</strong>, in Kenya. Write to{" "}
      <Mail address={operator.email} /> about anything in this document.
    </p>
  );
}

export function List({ children }: { children: React.ReactNode }) {
  return <ul className="list-disc space-y-2 pl-6">{children}</ul>;
}
