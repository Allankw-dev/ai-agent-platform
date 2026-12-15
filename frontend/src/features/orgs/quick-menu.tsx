"use client";

import { useEffect, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { pagesFor } from "@/features/orgs/org-pages";
import { useAgents } from "@/lib/api/queries";
import type { OrgRole } from "@/lib/api/types";
import { canManageAgents } from "@/lib/permissions";
import { cn } from "@/lib/utils";

type Props = { orgId: string; role: OrgRole };
type Choice = { href: string; label: string; kind?: string };

/** "Go to…": any page or agent by part of its name. Ctrl+K (or Cmd+K) from anywhere. */
export function QuickMenu({ orgId, role }: Props) {
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key.toLowerCase() !== "k" || !(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      setOpen((now) => !now);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <Button
        ref={button}
        variant="secondary"
        size="sm"
        className="md:w-full md:justify-start"
        onClick={() => setOpen(true)}
      >
        <Search aria-hidden="true" className="size-4" />
        Go to
        <kbd className="ml-auto hidden font-sans text-xs text-muted-foreground lg:inline">
          Ctrl K
        </kbd>
      </Button>
      {open && (
        <Finder
          orgId={orgId}
          role={role}
          close={() => {
            setOpen(false);
            button.current?.focus();
          }}
        />
      )}
    </>
  );
}

function Finder({ orgId, role, close }: Props & { close: () => void }) {
  const router = useRouter();
  const [text, setText] = useState("");
  const [index, setIndex] = useState(0);
  const agents = useAgents(orgId, { limit: 100 });

  const { main, groups } = pagesFor(orgId, role, 0);
  const all: Choice[] = [
    ...main,
    ...groups.flatMap((group) => group.pages),
    ...(canManageAgents(role) ? [{ href: `/orgs/${orgId}/agents/new`, label: "New agent" }] : []),
    ...(agents.data?.items ?? []).map((agent) => ({
      href: `/orgs/${orgId}/agents/${agent.id}`,
      label: agent.name,
      kind: "Agent",
    })),
  ];
  const wanted = text.trim().toLowerCase();
  const found = all.filter((choice) => choice.label.toLowerCase().includes(wanted));
  const chosen = Math.min(index, found.length - 1);

  function go(choice?: Choice) {
    if (!choice) return;
    close();
    router.push(choice.href);
  }

  function onKeyDown(event: ReactKeyboardEvent) {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && found.length) setIndex((chosen + step + found.length) % found.length);
    else if (event.key === "Enter") go(found[chosen]);
    else if (event.key === "Escape") close();
    // The box is the only thing to stop at in here, so Tab has nowhere else to go.
    else if (event.key !== "Tab") return;
    event.preventDefault();
  }

  return (
    <div
      className="finder-back"
      onPointerDown={(event) => event.target === event.currentTarget && close()}
    >
      <div role="dialog" aria-modal="true" aria-label="Go to" className="finder">
        <input
          autoFocus
          role="combobox"
          aria-label="Find a page or an agent"
          aria-expanded="true"
          aria-controls="finder-list"
          aria-activedescendant={found.length ? `finder-${chosen}` : undefined}
          autoComplete="off"
          placeholder="Find a page or an agent"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setIndex(0);
          }}
          onKeyDown={onKeyDown}
          className="h-14 w-full bg-transparent px-5 text-lg outline-none placeholder:text-muted-foreground"
        />
        <ul
          id="finder-list"
          role="listbox"
          aria-label="Pages and agents"
          className="max-h-[50vh] overflow-y-auto border-t border-border p-2 empty:hidden"
        >
          {found.map((choice, position) => (
            <li
              key={choice.href}
              id={`finder-${position}`}
              role="option"
              aria-selected={position === chosen}
              ref={(item) => {
                if (position === chosen) item?.scrollIntoView?.({ block: "nearest" });
              }}
              onPointerMove={() => position !== chosen && setIndex(position)}
              onClick={() => go(choice)}
              className={cn(
                "flex min-h-11 cursor-pointer items-center justify-between gap-4 rounded-xl px-3",
                position === chosen && "bg-muted",
              )}
            >
              <span className="truncate">{choice.label}</span>
              {choice.kind && <span className="text-sm text-muted-foreground"> {choice.kind}</span>}
            </li>
          ))}
        </ul>
        {found.length === 0 && (
          <p role="status" className="border-t border-border p-5 text-muted-foreground">
            {agents.isPending ? "Looking…" : `Nothing matches “${text.trim()}”.`}
          </p>
        )}
      </div>
    </div>
  );
}
