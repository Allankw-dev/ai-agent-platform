"use client";

import { startTransition, useState, ViewTransition } from "react";

import { Button } from "@/components/ui/button";
import { SAMPLES } from "@/features/home/samples";
import { cn } from "@/lib/utils";

import "./home.css";

type Decided = { id: string; approved: boolean };

const EARLIER = [
  { time: "10:03", who: "Daily figures", did: "started on its schedule" },
  { time: "09:10", who: "Amina", did: "saved a new version of Price list keeper" },
  { time: "08:42", who: "Brian", did: "joined as admin" },
];

/** Approvals on the left, the record on the right: deciding moves the same card across. */
export function DecideDemo() {
  const [decided, setDecided] = useState<Decided[]>([]);
  const waiting = SAMPLES.filter((sample) => !decided.some(({ id }) => id === sample.id));
  const decide = (id: string, approved: boolean) =>
    startTransition(() => setDecided((before) => [{ id, approved }, ...before]));

  return (
    <div className="demo">
      <section aria-label={`Waiting for you (${waiting.length})`} className="p-6 sm:p-8">
        <h3 className="mb-5 flex items-center gap-2.5 text-xl font-semibold">
          Waiting for you
          <span className="grid h-7 min-w-7 place-items-center rounded-full bg-waiting px-2 text-sm text-waiting-foreground">
            {waiting.length}
          </span>
        </h3>
        <ul className="space-y-3">
          {waiting.map(({ id, agent, wants, text }) => (
            <li key={id}>
              <ViewTransition name={`sample-${id}`} share="glide" default="none">
                <div className="rounded-2xl bg-background p-5">
                  <p>
                    <strong className="font-semibold">{agent}</strong>{" "}
                    <span className="text-muted-foreground">{wants}</span>
                  </p>
                  <p className="mb-4 mt-1.5">{text}</p>
                  <div className="flex gap-2">
                    <Button aria-label={`Approve ${agent}`} onClick={() => decide(id, true)}>
                      Approve
                    </Button>
                    <Button
                      variant="outline"
                      aria-label={`Reject ${agent}`}
                      onClick={() => decide(id, false)}
                    >
                      Reject
                    </Button>
                  </div>
                </div>
              </ViewTransition>
            </li>
          ))}
        </ul>
        {waiting.length === 0 && (
          <div className="space-y-4">
            <p className="text-muted-foreground">
              Nothing is waiting. Your agents can carry on with their work.
            </p>
            <Button variant="outline" onClick={() => startTransition(() => setDecided([]))}>
              Start the sample again
            </Button>
          </div>
        )}
      </section>
      <section aria-label="Activity" className="bg-muted/50 p-6 sm:p-8">
        <h3 className="mb-5 text-xl font-semibold">Activity</h3>
        <ul className="space-y-2">
          {decided.map(({ id, approved }) => (
            <li key={id}>
              <ViewTransition name={`sample-${id}`} share="glide" default="none">
                <div className="demo-row">
                  <span
                    aria-hidden="true"
                    className={cn("size-3 rounded-full", approved ? "bg-success" : "bg-danger")}
                  />
                  <span>
                    {`You ${approved ? "approved" : "rejected"} `}
                    <strong className="font-semibold">
                      {SAMPLES.find((sample) => sample.id === id)?.agent}
                    </strong>
                  </span>
                  <span className="text-sm text-muted-foreground">Just now</span>
                </div>
              </ViewTransition>
            </li>
          ))}
          {EARLIER.map(({ time, who, did }) => (
            <li key={time} className="demo-row">
              <span aria-hidden="true" className="size-3 rounded-full bg-border" />
              <span>
                <strong className="font-semibold">{who}</strong> {did}
              </span>
              <span className="text-sm text-muted-foreground">{time}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
