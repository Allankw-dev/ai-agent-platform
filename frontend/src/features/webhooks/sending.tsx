import { apiBaseUrl } from "@/lib/env";

export const SIGNING_SECRET_DESCRIPTION =
  "Give this secret to the system that sends events, and keep it somewhere safe. It will not be " +
  "shown again. If you lose it, rotate the secret: the old one stops working at once.";

/** The full address a sender posts to. */
export function deliveryUrl(path: string): string {
  return `${apiBaseUrl}${path}`;
}

const SIGNING_EXAMPLE = `t=$(date +%s)
id="evt_$(uuidgen)"
body='{"order": 42}'
sig=$(printf '%s' "$t.$id.$body" | openssl dgst -sha256 -hmac "$SECRET" -hex | sed 's/^.* //')
curl -X POST "$URL" \\
  -H "Content-Type: application/json" \\
  -H "X-Event-Id: $id" \\
  -H "X-Signature: t=$t,v1=$sig" \\
  -d "$body"`;

/** What a sender must do, with a copyable example. Nothing here is secret. */
export function HowToSend({ path }: { path: string }) {
  return (
    <div className="space-y-3 text-sm">
      <div>
        <p className="font-medium">Address</p>
        <code
          data-testid="webhook-url"
          className="mt-1 block select-all break-all rounded-md border border-border bg-muted px-3 py-2 font-mono text-sm"
        >
          {deliveryUrl(path)}
        </code>
      </div>
      <ul className="list-disc space-y-1 pl-5 text-muted-foreground">
        <li>
          Send JSON with <span className="font-mono">POST</span>, at most 16 KB.
        </li>
        <li>
          Give each event its own <span className="font-mono">X-Event-Id</span> (letters, digits and{" "}
          <span className="font-mono">. _ : -</span>, up to 128). Sending the same id again starts
          nothing and answers with the first run.
        </li>
        <li>
          Sign it:{" "}
          <span className="font-mono">X-Signature: t=&lt;unix time&gt;,v1=&lt;hex&gt;</span>, where
          the hex is HMAC-SHA256 with the secret over{" "}
          <span className="font-mono">&lt;t&gt;.&lt;event id&gt;.&lt;body&gt;</span>. The time must
          be within 5 minutes of the server&apos;s.
        </li>
        <li>
          Anything wrong (address, secret, time) gets the same 401, so the cause is never revealed.
          A 202 means a run started.
        </li>
      </ul>
      <pre
        tabIndex={0}
        role="region"
        aria-label="Example: sending a signed event"
        className="overflow-x-auto rounded-md border border-border bg-muted p-3 font-mono text-xs"
      >
        {SIGNING_EXAMPLE}
      </pre>
    </div>
  );
}
