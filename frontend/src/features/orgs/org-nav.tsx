"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Menu, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import type { OrgRole } from "@/lib/api/types";
import {
  canManageApiKeys,
  canViewActivity,
  canViewApprovals,
  canViewIntegrations,
  canViewUsage,
} from "@/lib/permissions";
import { cn } from "@/lib/utils";

type Page = { href: string; label: string; exact?: boolean; count?: number };
type Group = { label: string; pages: Page[] };

/** The pages this role may open: the everyday ones, and the rest in two menus. */
function pagesFor(
  orgId: string,
  role: OrgRole,
  waiting: number,
): { main: Page[]; groups: Group[] } {
  const to = (path: string, label: string, allowed = true): Page[] =>
    allowed ? [{ href: `/orgs/${orgId}/${path}`, label }] : [];
  return {
    main: [
      { href: `/orgs/${orgId}`, label: "Overview", exact: true },
      ...to("agents", "Agents"),
      ...to("runs", "Runs"),
      ...to("approvals", "Approvals", canViewApprovals(role)).map((p) => ({
        ...p,
        count: waiting,
      })),
      ...to("activity", "Activity", canViewActivity(role)),
    ],
    groups: [
      {
        label: "Automate",
        pages: [
          ...to("deployments", "Deployments"),
          ...to("schedules", "Schedules"),
          ...to("webhooks", "Webhooks"),
        ],
      },
      {
        label: "Settings",
        pages: [
          // The address keeps its old name, so saved links go on working.
          ...to("integrations", "Connections", canViewIntegrations(role)),
          ...to("members", "Members"),
          ...to("usage", "Usage and limits", canViewUsage(role)),
          ...to("api-keys", "API keys", canManageApiKeys(role)),
        ],
      },
    ],
  };
}

type Props = { orgId: string; role: OrgRole; waiting: number };

/** The organization's menu: a bar on a computer, one button on a phone. */
export function OrgNav({ orgId, role, waiting }: Props) {
  const pathname = usePathname();
  const { main, groups } = pagesFor(orgId, role, waiting);
  const isCurrent = (page: Page) =>
    pathname === page.href || (!page.exact && pathname.startsWith(`${page.href}/`));

  return (
    <>
      <nav
        aria-label="Organization"
        className="hidden flex-wrap gap-x-1 border-b border-border md:flex"
      >
        {main.map((page) => (
          <Link
            key={page.href}
            href={page.href}
            aria-current={isCurrent(page) ? "page" : undefined}
            className={barItem(isCurrent(page))}
          >
            {page.label}
            <Waiting count={page.count} />
          </Link>
        ))}
        {groups.map((group) => (
          <GroupMenu key={group.label} group={group} isCurrent={isCurrent} />
        ))}
      </nav>
      <PhoneMenu main={main} groups={groups} waiting={waiting} isCurrent={isCurrent} />
    </>
  );
}

const barItem = (active: boolean) =>
  cn(
    "-mb-px border-b-2 px-3 py-2 text-sm transition-colors",
    "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
    active
      ? "border-accent text-foreground"
      : "border-transparent text-muted-foreground hover:text-foreground",
  );

function Waiting({ count }: { count?: number }) {
  if (!count) return null;
  return (
    <>
      <span
        aria-hidden="true"
        className="ml-1.5 rounded-full bg-accent px-1.5 py-0.5 text-xs font-medium text-background"
      >
        {count}
      </span>{" "}
      <span className="sr-only">({count} waiting)</span>
    </>
  );
}

/** Open or closed, and closed again by Escape (back to the button) or by pressing elsewhere. */
function useDisclosure() {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      button.current?.focus();
    };
    const onPress = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [open]);

  return { open, box, button, toggle: () => setOpen((now) => !now), close: () => setOpen(false) };
}

function GroupMenu({ group, isCurrent }: { group: Group; isCurrent: (page: Page) => boolean }) {
  const { open, box, button, toggle, close } = useDisclosure();
  const current = group.pages.find(isCurrent);
  return (
    <div ref={box} className="relative flex">
      <button
        ref={button}
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className={cn("inline-flex items-center gap-1", barItem(current !== undefined))}
      >
        {group.label}
        {current && (
          <>
            {" "}
            <span className="sr-only">(current page: {current.label})</span>
          </>
        )}
        <ChevronDown
          aria-hidden="true"
          className={cn("size-4 transition-transform", open && "rotate-180")}
        />
      </button>
      {open && (
        <ul className="absolute left-0 top-full z-10 mt-1 min-w-44 rounded-lg border border-border bg-card p-1">
          {group.pages.map((page) => (
            <li key={page.href}>
              <MenuLink page={page} active={isCurrent(page)} onChoose={close} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function MenuLink({
  page,
  active,
  onChoose,
}: {
  page: Page;
  active: boolean;
  onChoose: () => void;
}) {
  return (
    <Link
      href={page.href}
      aria-current={active ? "page" : undefined}
      onClick={onChoose}
      className={cn(
        "flex min-h-11 items-center rounded-md px-3 text-sm md:min-h-9",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        active
          ? "bg-muted text-foreground"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      {page.label}
      <Waiting count={page.count} />
    </Link>
  );
}

function PhoneMenu({
  main,
  groups,
  waiting,
  isCurrent,
}: {
  main: Page[];
  groups: Group[];
  waiting: number;
  isCurrent: (page: Page) => boolean;
}) {
  const { open, box, button, toggle, close } = useDisclosure();
  const Icon = open ? X : Menu;
  const list = (pages: Page[]) => (
    <ul>
      {pages.map((page) => (
        <li key={page.href}>
          <MenuLink page={page} active={isCurrent(page)} onChoose={close} />
        </li>
      ))}
    </ul>
  );
  return (
    <div ref={box} className="space-y-2 md:hidden">
      <Button
        ref={button}
        variant="outline"
        aria-expanded={open}
        onClick={toggle}
        className="h-11 w-full justify-start"
      >
        <Icon aria-hidden="true" className="size-4" />
        <span>
          Menu
          <Waiting count={waiting} />
        </span>
      </Button>
      {open && (
        <nav
          aria-label="Menu"
          className="space-y-3 rounded-lg border border-border bg-card p-2 pb-3"
        >
          {list(main)}
          {groups.map((group) => (
            <div key={group.label}>
              <p className="px-3 pb-1 text-xs text-muted-foreground">{group.label}</p>
              {list(group.pages)}
            </div>
          ))}
        </nav>
      )}
    </div>
  );
}
