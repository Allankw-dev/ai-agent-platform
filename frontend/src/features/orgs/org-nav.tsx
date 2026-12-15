"use client";

import { ViewTransition } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Bot,
  CalendarClock,
  Gauge,
  History,
  House,
  KeyRound,
  Menu,
  Play,
  Plug,
  Rocket,
  Settings2,
  ShieldCheck,
  Users,
  Webhook,
  X,
  type LucideIcon,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { pagesFor, type Group, type Page } from "@/features/orgs/org-pages";
import type { OrgRole } from "@/lib/api/types";
import { useDisclosure } from "@/lib/use-disclosure";
import { cn } from "@/lib/utils";

type Props = { orgId: string; role: OrgRole; waiting: number };

const ICONS: Record<string, LucideIcon> = {
  Overview: House,
  Agents: Bot,
  Runs: Play,
  Approvals: ShieldCheck,
  Activity: History,
  Deployments: Rocket,
  Schedules: CalendarClock,
  Webhooks: Webhook,
  General: Settings2,
  Connections: Plug,
  Members: Users,
  "Usage and limits": Gauge,
  "API keys": KeyRound,
};

/** The organization's menu: every page down the side on a computer, one button on a phone. */
export function OrgNav({ orgId, role, waiting }: Props) {
  const pathname = usePathname();
  const { main, groups } = pagesFor(orgId, role, waiting);
  const isCurrent = (page: Page) =>
    pathname === page.href || (!page.exact && pathname.startsWith(`${page.href}/`));
  const list = (pages: Page[]) => (
    <ul className="space-y-0.5">
      {pages.map((page) => {
        const Icon = ICONS[page.label] ?? House;
        const active = isCurrent(page);
        return (
          <li key={page.href}>
            <Link
              href={page.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative flex min-h-10 items-center gap-3 rounded-xl px-3 text-[0.95rem] transition-colors",
                "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                active
                  ? "font-semibold text-foreground"
                  : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
              )}
            >
              {active && <Highlight />}
              <Icon aria-hidden="true" className="relative size-[1.1rem] shrink-0" />
              <span className="relative">
                {page.label}
                <Waiting count={page.count} />
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );

  return (
    <>
      <nav aria-label="Organization" className="hidden space-y-6 md:block">
        {list(main)}
        {groups.map((group) => (
          <section key={group.label} aria-labelledby={`nav-${group.label}`}>
            <h2
              id={`nav-${group.label}`}
              className="mb-1.5 px-3 text-sm font-medium text-muted-foreground"
            >
              {group.label}
            </h2>
            {list(group.pages)}
          </section>
        ))}
      </nav>
      <PhoneMenu main={main} groups={groups} waiting={waiting} isCurrent={isCurrent} />
    </>
  );
}

/** One highlight for the whole menu: it slides from the last page to this one. */
function Highlight() {
  return (
    <ViewTransition name="org-tab" share="glide" default="none">
      <span aria-hidden="true" className="absolute inset-0 rounded-xl bg-muted" />
    </ViewTransition>
  );
}

function Waiting({ count }: { count?: number }) {
  if (!count) return null;
  return (
    <>
      <span
        aria-hidden="true"
        className="ml-1.5 rounded-full bg-waiting px-1.5 py-0.5 text-xs font-semibold text-waiting-foreground"
      >
        {count}
      </span>{" "}
      <span className="sr-only">({count} waiting)</span>
    </>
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
        "flex min-h-11 items-center rounded-xl px-3 text-[0.95rem] md:min-h-10",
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
          className="pop space-y-3 rounded-2xl border border-border bg-card p-2 pb-3"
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
