import { expect, test } from "@playwright/test";

// The backend is stubbed at the network layer, so these tests need only the frontend.
const READY = { status: "ready", checks: { database: true, redis: true } };

test("landing page loads and navigates to the status page", async ({ page }) => {
  await page.route("**/api/v1/health/ready", (route) => route.fulfill({ json: READY }));

  await page.goto("/");
  await expect(
    page.getByRole("heading", { level: 1, name: /AI agents that ask before they act/ }),
  ).toBeVisible();

  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Status" })
    .click();
  await expect(page).toHaveURL(/\/status$/);
  await expect(page.getByRole("heading", { name: "System status" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("All systems operational");
});

test("status page reports a down dependency", async ({ page }) => {
  await page.route("**/api/v1/health/ready", (route) =>
    route.fulfill({
      status: 503,
      json: { status: "unavailable", checks: { database: true, redis: false } },
    }),
  );
  await page.goto("/status");
  await expect(page.getByRole("status")).toHaveText("Some services are down");
});

test("status page explains when the API is unreachable", async ({ page }) => {
  await page.route("**/api/v1/health/ready", (route) => route.abort());
  await page.goto("/status");
  await expect(page.getByRole("status")).toContainText("API unreachable");
});

test("check again button re-queries the API", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/v1/health/ready", (route) => {
    calls += 1;
    return route.fulfill({ json: READY });
  });
  await page.goto("/status");
  await expect(page.getByRole("status")).toHaveText("All systems operational");
  const before = calls;
  await page.getByRole("button", { name: "Check again" }).click();
  await expect.poll(() => calls).toBeGreaterThan(before);
});

test("landing page calls to action lead to account creation", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Get started" }).first().click();
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
});

test("pages carry the security headers and the policy blocks nothing the app needs", async ({
  page,
}) => {
  const blocked: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) blocked.push(message.text());
  });
  await page.route("**/api/v1/health/ready", (route) => route.fulfill({ json: READY }));
  for (const path of ["/", "/login", "/register", "/status"]) {
    const response = await page.goto(path);
    const headers = response!.headers();
    expect(headers["content-security-policy"], path).toContain("frame-ancestors 'none'");
    expect(headers["x-content-type-options"], path).toBe("nosniff");
    expect(headers["x-powered-by"], path).toBeUndefined();
    await page.waitForLoadState("networkidle");
  }
  await page.getByRole("link", { name: "Ackgate" }).first().click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  expect(blocked).toEqual([]);
});

test("the header does not move while the page wakes up, so an early tap still lands", async ({
  browser,
}) => {
  // Found on a phone-speed processor: the menu slid 34 px once the sign-in buttons appeared,
  // so a tap made while the page was waking up landed beside its link and did nothing.
  const statusLink = async (javaScriptEnabled: boolean) => {
    const context = await browser.newContext({
      javaScriptEnabled,
      viewport: { width: 1280, height: 720 },
    });
    const page = await context.newPage();
    await page.route("**/api/v1/health/ready", (route) => route.fulfill({ json: READY }));
    await page.goto("/");
    if (javaScriptEnabled)
      await page.getByRole("banner").getByRole("link", { name: "Sign in" }).waitFor();
    const box = await page
      .getByRole("navigation", { name: "Main" })
      .getByRole("link", { name: "Status" })
      .boundingBox();
    await context.close();
    return box;
  };
  expect(await statusLink(true)).toEqual(await statusLink(false));
});

test("a use case page exists only for a real starter agent", async ({ page }) => {
  expect((await page.goto("/use-cases/reply-drafter"))?.status()).toBe(200);
  await expect(page.locator('meta[name="robots"]')).toHaveCount(0);
  // The page frame streams before the page finds no starter, so the status is already 200 (Next.js
  // with Cache Components). Visitors see "not found" and search engines are told not to index it.
  await page.goto("/use-cases/not-a-starter");
  await expect(page.getByText(/could not be found/i).first()).toBeVisible();
  await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content", "noindex");
});
