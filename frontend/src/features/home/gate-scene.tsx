"use client";

import { useEffect, useReducer, useRef } from "react";

import { Button } from "@/components/ui/button";
import { startStream, type Stream } from "@/features/home/gate-stream";
import { SAMPLES } from "@/features/home/samples";
import { prefersLessMotion } from "@/lib/motion";

import "./home.css";

type Phase = "waiting" | "open" | "landed" | "shut" | "leaving";
type State = { index: number; phase: Phase; arrived: boolean };
type Action = "approve" | "reject" | "next";

/** What follows by itself, and after how long. Waiting has no end: only a person can end it. */
const NEXT: Partial<Record<Phase, [ms: number, phase: Phase]>> = {
  open: [750, "landed"],
  landed: [2_700, "leaving"],
  shut: [1_300, "leaving"],
  leaving: [380, "waiting"],
};
const SAYS: Record<Phase, string> = {
  waiting: "Waiting for you",
  open: "You approved it",
  landed: "You approved it",
  shut: "You rejected it",
  leaving: "",
};

function step(state: State, action: Action): State {
  if (action === "approve" || action === "reject")
    return state.phase === "waiting"
      ? { ...state, phase: action === "approve" ? "open" : "shut" }
      : state;
  const phase = NEXT[state.phase]?.[1] ?? state.phase;
  if (phase === "landed") return { ...state, phase, arrived: true };
  if (phase === "waiting" && state.phase === "leaving")
    return { index: (state.index + 1) % SAMPLES.length, phase, arrived: false };
  return { ...state, phase };
}

/** The product in one picture: a request waits at the gate until the visitor lets it through. */
export function GateScene() {
  const [{ index, phase, arrived }, send] = useReducer(step, {
    index: 0,
    phase: "waiting",
    arrived: false,
  });
  const canvas = useRef<HTMLCanvasElement>(null);
  const gate = useRef<HTMLDivElement>(null);
  const stream = useRef<Stream | null>(null);
  const sample = SAMPLES[index];
  const isOpen = phase === "open" || phase === "landed";

  useEffect(() => {
    if (prefersLessMotion() || !canvas.current || !gate.current) return;
    stream.current = startStream(canvas.current, gate.current);
    return () => stream.current?.stop();
  }, []);

  useEffect(() => {
    stream.current?.setMode(isOpen ? "open" : phase === "shut" ? "back" : "shut");
  }, [isOpen, phase]);

  useEffect(() => {
    const wait = NEXT[phase]?.[0];
    if (wait === undefined) return;
    const timer = setTimeout(() => send("next"), wait);
    return () => clearTimeout(timer);
  }, [phase]);

  return (
    <div className="scene" data-phase={phase}>
      <canvas ref={canvas} aria-hidden="true" className="scene-stream" />
      <div className="scene-card scene-from">
        <p className="text-sm text-muted-foreground">
          {sample.agent} {sample.wants}
        </p>
        <p className="mt-2">{sample.text}</p>
      </div>
      <div className="scene-middle">
        <div ref={gate} className="scene-gate" aria-hidden="true">
          <span className="scene-arm" />
          <span className="scene-post" />
        </div>
        <div className="scene-ask">
          <p role="status" className="h-6 font-semibold">
            {SAYS[phase]}
          </p>
          <div className="scene-buttons">
            <Button
              variant="outline"
              className="bg-background"
              aria-disabled={phase !== "waiting"}
              onClick={() => send("reject")}
            >
              Reject
            </Button>
            <Button aria-disabled={phase !== "waiting"} onClick={() => send("approve")}>
              Approve
            </Button>
          </div>
          <p className="mt-3 text-sm text-muted-foreground">Try it. This is a sample.</p>
        </div>
      </div>
      <div className="scene-card scene-to" data-testid="arrived" data-arrived={arrived}>
        <p className="text-sm text-muted-foreground">{sample.goesTo}</p>
        <p
          key={String(arrived)}
          className={arrived ? "scene-landed mt-2" : "mt-2 text-muted-foreground"}
        >
          {arrived ? sample.text : "Nothing arrives yet."}
        </p>
      </div>
    </div>
  );
}
