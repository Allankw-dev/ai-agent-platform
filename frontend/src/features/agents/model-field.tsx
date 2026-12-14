"use client";

import { useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import type { ModelChoice } from "@/lib/api/types";
import { cn } from "@/lib/utils";

/** Some services offer hundreds of models. Drawing them all is slow and nobody reads them. */
const MAX_SHOWN = 50;

type Props = {
  value: string;
  /** What the chosen connection's key can use, recommended ones first. */
  models: ModelChoice[];
  loading: boolean;
  /** Why the models could not be listed. */
  problem?: string;
  error?: string;
  onChange: (model: string) => void;
};

function hintFor({ value, models, loading, problem }: Props): string {
  if (problem) return `The models could not be listed: ${problem} You can still type a name.`;
  if (loading) return "Loading the models your key can use…";
  if (models.find((model) => model.id === value)?.preview) {
    return "This is a preview model. It can change or be busy without notice.";
  }
  if (models.length === 0) return "Type the model's exact name.";
  return value
    ? "Choose another from the list, or type any model name."
    : "Choose a model from the list, or type its name.";
}

/** The agent's model: a box that takes any name, and a list of what the key can really use. */
export function ModelField(props: Props) {
  const { value, models, error, onChange } = props;
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const toggle = useRef<HTMLButtonElement>(null);

  const words = search.trim().toLowerCase();
  const matching = models.filter((model) =>
    `${model.id}\n${model.name}`.toLowerCase().includes(words),
  );
  const shown = matching.slice(0, MAX_SHOWN);

  function pick(model: string) {
    onChange(model);
    setOpen(false);
    setSearch("");
    toggle.current?.focus();
  }

  const group = (label: string, items: ModelChoice[]) =>
    items.length > 0 && (
      <div className="space-y-1">
        <p className="px-1 text-sm font-medium">{label}</p>
        <ul aria-label={label} className="divide-y divide-border rounded-lg border border-border">
          {items.map((model) => (
            <li key={model.id}>
              <button
                type="button"
                aria-pressed={model.id === value}
                onClick={() => pick(model.id)}
                className={cn(
                  "flex min-h-11 w-full items-center justify-between gap-3 px-3 py-2 text-left hover:bg-muted",
                  model.id === value && "bg-muted",
                )}
              >
                <span className="min-w-0">
                  <code className="block text-sm break-all">{model.id}</code>
                  {model.name !== model.id && (
                    <span className="block text-xs text-muted-foreground">{model.name}</span>
                  )}
                </span>
                {model.preview && <Badge variant="muted">Preview</Badge>}
              </button>
            </li>
          ))}
        </ul>
      </div>
    );

  return (
    <div className="space-y-2">
      <Field
        id="agent-model"
        label="Model"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        error={error}
        hint={hintFor(props)}
        autoComplete="off"
        spellCheck={false}
      />
      {models.length > 0 && (
        <Button
          ref={toggle}
          type="button"
          variant="outline"
          size="sm"
          aria-expanded={open}
          aria-controls="agent-model-list"
          onClick={() => setOpen((current) => !current)}
        >
          {open
            ? "Close the list"
            : `Choose from ${models.length} ${models.length === 1 ? "model" : "models"}`}
        </Button>
      )}
      {open && models.length > 0 && (
        <section id="agent-model-list" aria-label="Models" className="space-y-3">
          <Field
            id="agent-model-search"
            type="search"
            label="Search models"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            onKeyDown={(event) => {
              // Enter would save the whole form.
              if (event.key === "Enter") event.preventDefault();
            }}
            autoComplete="off"
          />
          <div className="max-h-80 space-y-3 overflow-y-auto">
            {group(
              "Recommended",
              shown.filter((model) => model.recommended),
            )}
            {group(
              "Everything else your key can use",
              shown.filter((model) => !model.recommended),
            )}
          </div>
          {shown.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No model matches “{search.trim()}”. You can type any name in the Model box.
            </p>
          )}
          {matching.length > shown.length && (
            <p className="text-sm text-muted-foreground">
              Showing {shown.length} of {matching.length}. Search to find the others.
            </p>
          )}
        </section>
      )}
    </div>
  );
}
