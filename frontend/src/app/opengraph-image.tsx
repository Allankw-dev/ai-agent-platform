import { ImageResponse } from "next/og";

/** The picture shown when a link to Ackgate is shared (WhatsApp, LinkedIn, X, Slack). */

export const alt = "Ackgate: AI agents that ask before they act";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

// The dark theme's tokens (globals.css): an image cannot read CSS variables, and a test keeps
// these in step with the stylesheet.
export const COLORS = {
  background: "#07232d",
  card: "#0e3340",
  foreground: "#ecf7f4",
  muted: "#a3c4c7",
  primary: "#35e6a0",
  // The gate's arm is the brand's sign; amber is otherwise kept for "waiting for a person".
  waiting: "#ffb61e",
} as const;

export default function Image() {
  return new ImageResponse(
    <div
      style={{
        width: "100%",
        height: "100%",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        padding: 80,
        background: COLORS.background,
        color: COLORS.foreground,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 24 }}>
        <div style={{ position: "relative", width: 96, height: 96, display: "flex" }}>
          <div
            style={{
              position: "absolute",
              left: 10,
              top: 29,
              width: 26,
              height: 61,
              borderRadius: 10,
              background: COLORS.foreground,
            }}
          />
          <div
            style={{
              position: "absolute",
              left: 16,
              top: 35,
              width: 77,
              height: 19,
              borderRadius: 10,
              background: COLORS.waiting,
            }}
          />
        </div>
        <div style={{ fontSize: 64, fontWeight: 700 }}>Ackgate</div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 24 }}>
        <div style={{ fontSize: 76, fontWeight: 700, lineHeight: 1.05, maxWidth: 900 }}>
          AI agents that ask before they act
        </div>
        <div style={{ fontSize: 32, color: COLORS.muted, maxWidth: 940 }}>
          Build agents, connect your tools, and approve what matters before anything changes.
        </div>
      </div>
      <div
        style={{
          display: "flex",
          alignSelf: "flex-start",
          padding: "14px 28px",
          borderRadius: 999,
          background: COLORS.card,
          color: COLORS.primary,
          fontSize: 28,
        }}
      >
        Every action checked, permissioned and logged
      </div>
    </div>,
    size,
  );
}
