export type GateState = "waiting" | "open" | "shut";

/** A picture of where a request stands. The words beside it say the same, so it is hidden here. */
export function GateArm({ state }: { state: GateState }) {
  return (
    <div aria-hidden="true" data-state={state} className="gate">
      <span className="gate-post" />
      <span className="gate-arm" />
    </div>
  );
}
