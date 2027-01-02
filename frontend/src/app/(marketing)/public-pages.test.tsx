import { render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ApprovalsPage, { metadata as approvalsMetadata } from "@/app/(marketing)/approvals/page";
import PricingPage, { metadata as pricingMetadata } from "@/app/(marketing)/pricing/page";
import { metadata as privacyMetadata } from "@/app/(marketing)/privacy/page";
import { metadata as termsMetadata } from "@/app/(marketing)/terms/page";
import UseCasePage, {
  generateMetadata,
  generateStaticParams,
} from "@/app/(marketing)/use-cases/[id]/page";
import UseCasesPage, { metadata as useCasesMetadata } from "@/app/(marketing)/use-cases/page";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { STARTERS } from "@/features/agents/starters";
import { PUBLIC_PAGES } from "@/lib/site";

// The header shows sign-in links; these tests are about the page links, so nobody is signed in.
vi.mock("@/features/auth/auth-provider", () => ({
  useAuth: () => ({ status: "unauthenticated" }),
}));

const params = (id: string) => ({
  params: Promise.resolve({ id }),
  searchParams: Promise.resolve({}),
});

describe("the public pages", () => {
  it("are all listed for search engines, one page per starter agent", () => {
    expect(PUBLIC_PAGES).toEqual([
      "/",
      "/use-cases",
      ...STARTERS.map((starter) => `/use-cases/${starter.id}`),
      "/approvals",
      "/pricing",
      "/status",
      "/privacy",
      "/terms",
    ]);
  });

  it("each name one address as their own", async () => {
    expect(useCasesMetadata.alternates?.canonical).toBe("/use-cases");
    expect(approvalsMetadata.alternates?.canonical).toBe("/approvals");
    expect(pricingMetadata.alternates?.canonical).toBe("/pricing");
    expect(privacyMetadata.alternates?.canonical).toBe("/privacy");
    expect(termsMetadata.alternates?.canonical).toBe("/terms");
    for (const starter of STARTERS) {
      const meta = await generateMetadata(params(starter.id));
      expect(meta.alternates?.canonical).toBe(`/use-cases/${starter.id}`);
    }
  });

  it("are reachable from every page: the header and the footer link to them", () => {
    render(<SiteHeader />);
    const menu = screen.getByRole("navigation", { name: "Main" });
    for (const [name, href] of [
      ["Use cases", "/use-cases"],
      ["Approvals", "/approvals"],
      ["Pricing", "/pricing"],
      ["Status", "/status"],
    ])
      expect(within(menu).getByRole("link", { name })).toHaveAttribute("href", href);

    render(<SiteFooter />);
    const footer = screen.getByRole("navigation", { name: "Site" });
    const hrefs = within(footer)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(hrefs).toEqual([
      "/use-cases",
      "/approvals",
      "/pricing",
      "/status",
      "/privacy",
      "/terms",
    ]);
  });
});

describe("a use case page", () => {
  it("exists for every starter agent and for nothing else", async () => {
    expect(await generateStaticParams()).toEqual(STARTERS.map(({ id }) => ({ id })));
    await expect(UseCasePage(params("not-a-starter"))).rejects.toThrow();
  });

  it.each(STARTERS)("says what $name does alone and where it waits", async (starter) => {
    render(await UseCasePage(params(starter.id)));
    expect(screen.getByRole("heading", { level: 1, name: starter.name })).toBeInTheDocument();
    expect(screen.getByText(starter.description)).toBeInTheDocument();
    for (const step of starter.alone) expect(screen.getByText(step)).toBeInTheDocument();
    expect(screen.getByText(starter.asks)).toBeInTheDocument();
    expect(screen.getByText(starter.example, { exact: false })).toBeInTheDocument();
    for (const need of starter.needs)
      expect(screen.getAllByText(need, { exact: false }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "Try it free" })).toHaveAttribute("href", "/register");
  });

  it("shows the exact instructions the agent starts with", async () => {
    const [starter] = STARTERS;
    const { container } = render(await UseCasePage(params(starter.id)));
    expect(container.querySelector("pre")?.textContent).toBe(starter.instructions);
  });

  it("is titled and described for search results by the starter itself", async () => {
    const [starter] = STARTERS;
    const meta = await generateMetadata(params(starter.id));
    expect(meta.title).toBe(starter.name);
    expect(meta.description).toBe(starter.description);
  });
});

describe("the use cases page", () => {
  it("links to every starter agent", () => {
    render(<UseCasesPage />);
    for (const starter of STARTERS)
      expect(screen.getByRole("link", { name: new RegExp(starter.name) })).toHaveAttribute(
        "href",
        `/use-cases/${starter.id}`,
      );
  });
});

describe("the pricing page", () => {
  it("says it is free during the beta, and names no amount that was never decided", () => {
    const { container } = render(<PricingPage />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/free/i);
    // Prices are decided during the beta from measured cost (docs/product-plan.md).
    expect(container).not.toHaveTextContent(/[$€£]|\bKES\b|\bKSh\b|\bUSD\b|per month|\/mo\b/i);
  });

  it("keeps safety in every plan", () => {
    render(<PricingPage />);
    expect(screen.getByText(/in every plan/i)).toBeInTheDocument();
  });
});

describe("the approvals page", () => {
  it("explains each part of the safety the product has today", () => {
    render(<ApprovalsPage />);
    expect(screen.getByRole("heading", { level: 1 })).toBeInTheDocument();
    for (const name of [
      "What waits for you",
      "Who decides",
      "Never twice",
      "Limits",
      "One button stops everything",
      "A record of every decision",
    ])
      expect(screen.getByRole("heading", { level: 2, name })).toBeInTheDocument();
  });

  it("claims nothing that is not built", () => {
    const { container } = render(<ApprovalsPage />);
    // Email and phone alerts wait for an email provider; Slack is the only channel today.
    expect(container).not.toHaveTextContent(/\bemail\b|\bSMS\b|WhatsApp|push notification/i);
  });
});
