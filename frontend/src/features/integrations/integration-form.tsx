"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { TextareaField } from "@/components/ui/textarea";
import {
  AI_PROVIDERS,
  EMPTY_AI_FORM,
  EMPTY_FORM,
  KEY_PAGES,
  PROVIDER_LABELS,
  SERVICE_PROVIDERS,
  isAiProvider,
  isNewProvider,
  type CreatableProvider,
  type IntegrationFormValues,
} from "@/features/integrations/integration-form-model";
import type { Integration } from "@/lib/api/types";

type Props = {
  mode: "create" | "edit";
  /** When adding: an AI provider, or another service. */
  kind?: "ai" | "service";
  initial?: IntegrationFormValues;
  /** When editing: a key is saved, so an AI service's address cannot change. */
  keySaved?: boolean;
  pending: boolean;
  error: unknown;
  /** The connection that already has this name but no key, so the key can go there instead. */
  unfinished?: Integration;
  onFinish?: (integrationId: string, secret: string) => void;
  onSubmit: (values: IntegrationFormValues) => void;
  onCancel: () => void;
};

/**
 * Adds an integration or edits its settings. The secret box exists only when adding: after that,
 * a secret is replaced from its own form, because it can never be shown or edited in place.
 */
export function IntegrationForm({
  mode,
  kind = "service",
  initial,
  keySaved = false,
  pending,
  error,
  unfinished,
  onFinish,
  onSubmit,
  onCancel,
}: Props) {
  const [values, setValues] = useState<IntegrationFormValues>(
    initial ?? (kind === "ai" ? EMPTY_AI_FORM : EMPTY_FORM),
  );
  const [keyError, setKeyError] = useState<string | null>(null);
  const [addressError, setAddressError] = useState<string | null>(null);
  const ai = isAiProvider(values.provider) ? values.provider : null;
  const keyPage = ai && KEY_PAGES[ai];
  const [nameError, setNameError] = useState<string | null>(null);
  const idPrefix = mode === "create" ? "new-integration" : "edit-integration";

  function set<K extends keyof IntegrationFormValues>(key: K, value: IntegrationFormValues[K]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  function choose(provider: CreatableProvider) {
    setValues((current) => ({
      ...current,
      provider,
      // An AI connection is named after its provider until somebody types another name.
      name:
        kind === "ai" && current.name === PROVIDER_LABELS[current.provider]
          ? PROVIDER_LABELS[provider]
          : current.name,
    }));
  }

  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (values.name.trim().length < 2) {
          setNameError("Give it a name of at least 2 characters.");
          return;
        }
        setNameError(null);
        const noAddress = ai === "custom_ai" && !values.baseUrl.trim();
        setAddressError(noAddress ? "Enter the service's address." : null);
        const noKey = mode === "create" && ai !== null && !values.secret.trim();
        setKeyError(noKey ? "Paste your key." : null);
        if (noAddress || noKey) return;
        onSubmit({ ...values, name: values.name.trim() });
      }}
    >
      {mode === "create" && (
        <div className="space-y-1.5">
          <label htmlFor={`${idPrefix}-provider`} className="text-sm font-medium">
            {kind === "ai" ? "Provider" : "Type"}
          </label>
          <Select
            id={`${idPrefix}-provider`}
            className="w-full"
            value={values.provider}
            onChange={(event) => choose(event.target.value as CreatableProvider)}
          >
            {(kind === "ai" ? AI_PROVIDERS : SERVICE_PROVIDERS).map((provider) => (
              <option key={provider} value={provider}>
                {PROVIDER_LABELS[provider]}
              </option>
            ))}
          </Select>
        </div>
      )}

      <Field
        id={`${idPrefix}-name`}
        label="Name"
        value={values.name}
        error={nameError}
        maxLength={200}
        placeholder={values.provider === "slack" ? "Team Slack" : "Weather API"}
        onChange={(event) => set("name", event.target.value)}
      />

      {ai === "custom_ai" && (
        <Field
          id={`${idPrefix}-address`}
          type="url"
          label="Address"
          hint={
            keySaved
              ? "Remove the saved key to change the address. Otherwise the key would go to the new one."
              : "Where the service is reached, like https://api.example.com/v1. It must offer the OpenAI-style Chat Completions format on the public internet."
          }
          error={addressError}
          disabled={keySaved}
          spellCheck={false}
          value={values.baseUrl}
          onChange={(event) => set("baseUrl", event.target.value)}
        />
      )}

      {ai ? null : values.provider === "http" ? (
        <>
          <TextareaField
            id={`${idPrefix}-hosts`}
            label="Allowed hosts"
            hint="One host name per line, like api.example.com. Agents can only call these hosts."
            value={values.hosts}
            spellCheck={false}
            onChange={(event) => set("hosts", event.target.value)}
          />
          <div className="grid gap-4 sm:grid-cols-2">
            <Field
              id={`${idPrefix}-auth-header`}
              label="Header that carries the secret"
              value={values.authHeader}
              spellCheck={false}
              onChange={(event) => set("authHeader", event.target.value)}
            />
            <Field
              id={`${idPrefix}-auth-scheme`}
              label="Prefix before the secret"
              hint="Usually Bearer. Leave empty to send the secret alone."
              value={values.authScheme}
              spellCheck={false}
              onChange={(event) => set("authScheme", event.target.value)}
            />
          </div>
        </>
      ) : (
        <TextareaField
          id={`${idPrefix}-channels`}
          label="Allowed channels"
          hint="One Slack channel id per line, like C0123456789. Messages to other channels are refused."
          value={values.channels}
          spellCheck={false}
          onChange={(event) => set("channels", event.target.value)}
        />
      )}

      {mode === "create" && ai && (
        <>
          <Field
            id={`${idPrefix}-secret`}
            type="password"
            autoComplete="new-password"
            label="API key"
            hint="It is stored encrypted and can never be shown again."
            error={keyError}
            value={values.secret}
            onChange={(event) => set("secret", event.target.value)}
          />
          <p className="text-sm text-muted-foreground">
            {keyPage && (
              <>
                Get a key from{" "}
                <a
                  href={keyPage.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-accent underline"
                >
                  {keyPage.label}
                </a>
                .{" "}
              </>
            )}
            You pay the provider directly. Free plans may let the provider use what is sent to it,
            so check its terms before agents handle real customer data.
          </p>
          {isNewProvider(ai) && (
            <p className="text-sm text-muted-foreground">
              {PROVIDER_LABELS[ai]} is new in Ackgate. After connecting, press Test and try one run
              before you rely on it.
            </p>
          )}
        </>
      )}
      {mode === "create" && !ai && (
        <Field
          id={`${idPrefix}-secret`}
          type="password"
          autoComplete="new-password"
          label="Secret (optional)"
          hint={
            values.provider === "slack"
              ? "The bot token. It is stored encrypted and can never be shown again."
              : "An API key or token, if the service needs one. It is stored encrypted and can never be shown again."
          }
          value={values.secret}
          onChange={(event) => set("secret", event.target.value)}
        />
      )}

      <ErrorNotice error={error} />
      {unfinished &&
        onFinish &&
        unfinished.provider === values.provider &&
        unfinished.name === values.name.trim() && (
          <div className="space-y-2">
            <p className="text-sm">
              “{unfinished.name}” is in the list below, but it has no key yet.
            </p>
            <Button
              type="button"
              variant="outline"
              disabled={pending || !values.secret.trim()}
              onClick={() => onFinish(unfinished.id, values.secret.trim())}
            >
              Save this key in “{unfinished.name}”
            </Button>
          </div>
        )}
      <div className="flex gap-2">
        <Button type="submit" disabled={pending}>
          {pending
            ? "Saving…"
            : mode === "create"
              ? ai
                ? "Connect"
                : "Add integration"
              : "Save settings"}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
