"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

type Props = {
  title: string;
  secret: string;
  onDone: () => void;
  /** What the secret is, as in "Copy this key now". */
  noun?: string;
  /** Why it cannot be shown again and what to do if it is lost. */
  description?: string;
  testId?: string;
};

const KEY_DESCRIPTION =
  "Copy this key now and keep it somewhere safe, such as a secret manager. It will not be shown " +
  "again. If you lose it, create or rotate a key.";

/**
 * Shows a new secret (an API key, a webhook's signing secret). This is the only time it is ever
 * shown, so the person must copy it now. It lives only in this component's state.
 */
export function SecretReveal({
  title,
  secret,
  onDone,
  noun = "key",
  description = KEY_DESCRIPTION,
  testId = "api-key-secret",
}: Props) {
  const [copied, setCopied] = useState<"yes" | "no" | "failed">("no");

  async function copy() {
    try {
      await navigator.clipboard.writeText(secret);
      setCopied("yes");
    } catch {
      setCopied("failed"); // for example a browser that blocks the clipboard: select it by hand
    }
  }

  return (
    <Card className="border-accent/50">
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <code
          data-testid={testId}
          className="block select-all break-all rounded-md border border-border bg-muted px-3 py-2 font-mono text-sm"
        >
          {secret}
        </code>
        <div className="flex flex-wrap items-center gap-3">
          <Button type="button" variant="outline" onClick={copy}>
            Copy {noun}
          </Button>
          <Button type="button" onClick={onDone}>
            I have saved it
          </Button>
          <span role="status" className="text-sm text-muted-foreground">
            {copied === "yes" && "Copied."}
            {copied === "failed" && `Could not copy. Select the ${noun} and copy it by hand.`}
          </span>
        </div>
      </CardContent>
    </Card>
  );
}
