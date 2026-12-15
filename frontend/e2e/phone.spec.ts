import { expect, test, type Page, type Route } from "@playwright/test";

import { activityItem } from "@/test/activity";
import {
  CATALOG_WITH_HTTP,
  agent,
  aiConnection,
  listItem,
  pageOf,
  summary,
  version,
} from "@/test/agents";
import { apiKey } from "@/test/api-keys";
import { approval } from "@/test/approvals";
import { deployment, release } from "@/test/deployments";
import { run, runDetail, STEPS } from "@/test/runs";
import { fire, preview, schedule } from "@/test/schedules";
import { delivery, webhook } from "@/test/webhooks";

import { organization, passwordGrantResponse, profile } from "./fixtures";

/** Every page of an organization on a small phone, with names longer than the screen. */
const EMAIL = "a.person.with.a.very.long.address@a-long-company-name.example.com";
const LONG = "Announcement writer for the whole company newsletter";
const UNBROKEN = "Averyveryverylongnamewithoutasinglespaceanywhereinitatall";
const ORG = { ...organization, id: "org-1", name: `${UNBROKEN} Ltd` };
const PENDING = approval({
  agent_name: LONG,
  expires_at: new Date(Date.now() + 9e5).toISOString(),
});
const LIMITS = {
  max_concurrent_runs: 10,
  daily_token_quota: 1_000_000,
  daily_cost_quota_usd: null,
  customized: false,
  updated_at: null,
};

const named = agent({ name: UNBROKEN });
const ANSWERS: [RegExp, unknown][] = [
  [/\/auth\/me$/, profile(EMAIL)],
  [/\/organizations$/, pageOf([ORG])],
  [/\/org-1$/, ORG],
  [
    /\/run-controls$/,
    { stopped: true, stopped_at: null, stopped_by_id: null, stopped_by_name: EMAIL },
  ],
  [/\/ai-status$/, { platform_key: false, connected: false }],
  [/\/setup$/, { ai_ready: true, agent_id: null, answered: false }],
  [/\/tools$/, CATALOG_WITH_HTTP],
  [/\/models$/, { models: [], recommended: [] }],
  [
    /\/activity$/,
    {
      items: [
        activityItem({ agent: { id: "a", name: UNBROKEN, exists: true } }),
        activityItem({
          id: "2",
          action: "approval.requested",
          tool_key: "slack.send_message",
          approval_id: "p",
          waiting: true,
          agent: { id: "a", name: LONG, exists: true },
        }),
      ],
      next: "x",
    },
  ],
  [/\/agents$/, pageOf([listItem(named), listItem(agent({ id: "2", name: LONG }))])],
  [/\/agents\/[^/]+\/versions$/, pageOf([summary(version(2)), summary(version(1))])],
  [/\/agents\/[^/]+\/versions\/\d+$/, version(2)],
  [/\/agents\/[^/]+$/, named],
  [/\/runs$/, pageOf([run({ agent_name: UNBROKEN }), run({ id: "2", agent_name: LONG })])],
  [/\/runs\/[^/]+$/, runDetail({ agent_name: UNBROKEN, steps: STEPS })],
  [/\/approvals$/, pageOf([PENDING])],
  [/\/approval-settings$/, { require_separate_approver: false, slack: null }],
  [/\/approvals\/[^/]+$/, PENDING],
  [/\/deployments$/, pageOf([deployment({ name: UNBROKEN })])],
  [/\/deployments\/[^/]+\/releases$/, pageOf([release(1)])],
  [/\/deployments\/[^/]+$/, deployment({ name: UNBROKEN })],
  [/\/schedules$/, pageOf([schedule({ name: UNBROKEN })])],
  [/\/schedules\/preview$/, preview()],
  [/\/schedules\/[^/]+\/fires$/, pageOf([fire("f1")])],
  [/\/schedules\/[^/]+$/, schedule({ name: UNBROKEN })],
  [/\/webhooks$/, pageOf([webhook({ name: UNBROKEN })])],
  [/\/webhooks\/[^/]+\/deliveries$/, pageOf([delivery("d1")])],
  [/\/webhooks\/[^/]+$/, webhook({ name: UNBROKEN })],
  [
    /\/integrations$/,
    pageOf([
      aiConnection({ name: UNBROKEN }),
      aiConnection({
        id: "2",
        provider: "slack",
        name: LONG,
        config: { allowed_channels: ["C0123456789", "C9876543210"] },
      }),
    ]),
  ],
  [/\/api-keys$/, pageOf([apiKey({ name: UNBROKEN })])],
  [
    /\/members$/,
    pageOf([
      {
        user_id: "u",
        email: EMAIL,
        full_name: null,
        role: "owner",
        joined_at: "2026-11-01T00:00:00Z",
      },
    ]),
  ],
  [
    /\/invitations$/,
    pageOf([
      {
        id: "i",
        email: EMAIL,
        role: "developer",
        status: "pending",
        expires_at: "2027-01-01T00:00:00Z",
        created_at: "2026-12-01T00:00:00Z",
      },
    ]),
  ],
  [
    /\/usage$/,
    {
      limits: LIMITS,
      today: {
        input_tokens: 1200,
        output_tokens: 10,
        cost_usd: 0.1,
        unpriced_tokens: 0,
        reserved_tokens: 0,
        busy_runs: 0,
        resets_at: "2026-12-16T00:00:00Z",
      },
      days: [
        {
          day: "2026-12-14",
          input_tokens: 1_000_000,
          output_tokens: 200_000,
          cost_usd: 12.5,
          unpriced_tokens: 0,
          runs: 120,
        },
      ],
      by_agent: [
        {
          agent_id: "a",
          agent_name: UNBROKEN,
          input_tokens: 1,
          output_tokens: 1,
          cost_usd: 1,
          unpriced_tokens: 0,
          runs: 1,
        },
      ],
    },
  ],
];

const CORS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "*",
  "access-control-allow-methods": "*",
};

async function signIn(page: Page) {
  await page.route("**/auth/v1/**", (route) =>
    route.fulfill({ headers: CORS, json: passwordGrantResponse(EMAIL) }),
  );
  await page.route("**/api/v1/**", (route: Route) => {
    const path = new URL(route.request().url()).pathname;
    const answer = ANSWERS.find(([pattern]) => pattern.test(path));
    if (route.request().method() === "OPTIONS")
      return route.fulfill({ status: 204, headers: CORS });
    return answer
      ? route.fulfill({ headers: CORS, json: answer[1] })
      : route.fulfill({
          status: 404,
          headers: CORS,
          json: { error: { code: "no_stub", message: `No stub for ${path}` } },
        });
  });
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill("a-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/dashboard$/);
}

test.use({ viewport: { width: 360, height: 740 } });

const PAGES = [
  "",
  "/agents",
  "/agents/new",
  "/agents/new?starter=price-helper",
  "/agents/new?starter=blank",
  "/agents/agent-1",
  "/agents/agent-1/edit",
  "/runs",
  "/runs/run-1",
  "/approvals",
  "/approvals/appr-1",
  "/approvals/settings",
  "/activity",
  "/deployments",
  "/deployments/dep-1",
  "/schedules",
  "/schedules/sch-1",
  "/webhooks",
  "/webhooks/wh-1",
  "/integrations",
  "/general",
  "/members",
  "/usage",
  "/api-keys",
];

test("no page scrolls sideways on a phone", async ({ page }) => {
  test.slow();
  // Every page of the app, signed in: none may be blocked by the security policy either.
  const blocked: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) blocked.push(message.text());
  });
  await signIn(page);
  for (const path of [
    "/dashboard",
    "/profile",
    "/orgs/new",
    ...PAGES.map((p) => `/orgs/org-1${p}`),
  ]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    await expect(page.getByText("No stub for"), path).toHaveCount(0);
    // What sticks out, by name, so that a failure says what to fix.
    const wide = await page.evaluate(() =>
      document.documentElement.scrollWidth <= innerWidth
        ? []
        : [...document.querySelectorAll("body *")]
            .filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && !e.children.length)
            .map((e) => `${e.tagName} ${e.textContent?.trim().slice(0, 40)}`)
            .slice(0, 5),
    );
    expect.soft(wide, path).toEqual([]);
    expect.soft(blocked, path).toEqual([]);
    if (process.env.SHOTS) {
      const name = path.replace(/\W+/g, "_");
      await page.screenshot({ path: `${process.env.SHOTS}/phone${name}.png`, fullPage: true });
    }
  }
});

test("the phone menu reaches every page", async ({ page }) => {
  await signIn(page);
  await page.goto("/orgs/org-1");
  await page.getByRole("button", { name: "Menu (1 waiting)" }).click();
  const menu = page.getByRole("navigation", { name: "Menu" });
  await expect(menu.getByRole("link")).toHaveCount(13);
  await menu.getByRole("link", { name: "Connections" }).click();
  await expect(page).toHaveURL(/\/integrations$/);
  await expect(menu).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Connections" })).toBeVisible();
});

test("a phone approves by sliding, and a short slide does nothing", async ({ page }) => {
  await signIn(page);
  const sent: string[] = [];
  await page.route(/\/approvals\/appr-1\/(approve|reject)$/, (route) => {
    if (route.request().method() === "POST") sent.push(route.request().url());
    return route.fulfill({ headers: CORS, json: { ...PENDING, status: "approved" } });
  });
  await page.goto("/orgs/org-1/approvals/appr-1");
  await expect(page.getByRole("button", { name: "Reject" })).toBeInViewport();
  const handle = page.getByTestId("slide-handle");
  await expect(handle).toBeInViewport();
  // What is being approved is in sight with the slide, wherever the page is scrolled to.
  const action = page.getByTestId("slide-action");
  await expect(action).toBeInViewport();
  await expect(action).toContainText("Deploy finished");

  // Nothing ends up hidden behind the buttons at the end of the page.
  await page.evaluate(() => scrollTo(0, document.body.scrollHeight));
  const note = (await page.getByLabel("Note (optional)").boundingBox())!;
  const spot = (await handle.boundingBox())!;
  expect(note.y + note.height).toBeLessThan((await action.boundingBox())!.y);

  const slide = async (distance: number) => {
    await page.mouse.move(spot.x + 28, spot.y + 28);
    await page.mouse.down();
    await page.mouse.move(spot.x + 28 + distance, spot.y + 28, { steps: 8 });
    await page.mouse.up();
  };
  await slide(120);
  await page.waitForTimeout(700);
  expect(sent).toHaveLength(0);
  await slide(320);
  await expect.poll(() => sent.length).toBe(1);
  expect(sent[0]).toMatch(/\/approve$/);
});

test("the Approve button is still there for a screen reader or a keyboard", async ({ page }) => {
  await signIn(page);
  await page.goto("/orgs/org-1/approvals/appr-1");
  await page.getByRole("button", { name: "Approve" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("button", { name: "Yes, approve and run it" })).toBeInViewport();
});

test("the home page gate lets a request through only when approved", async ({ page }) => {
  await page.goto("/");
  const arrived = page.getByTestId("arrived");
  await expect(arrived).toContainText("Nothing arrives yet");
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await expect(arrived).toContainText("14 orders");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);
});
