import { expect, test } from "@playwright/test";

import { PUBLIC_PAGES } from "@/lib/site";

import { CORS, PAGES, PENDING, signIn } from "./org-pages";

test.use({ viewport: { width: 360, height: 740 } });

test("no page scrolls sideways on a phone", async ({ page }) => {
  test.slow();
  // Every public page and every page of the app, signed in: none may be blocked by the security
  // policy either.
  const blocked: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) blocked.push(message.text());
  });
  await signIn(page);
  for (const path of [
    ...PUBLIC_PAGES,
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
