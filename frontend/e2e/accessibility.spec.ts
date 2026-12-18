import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import { PUBLIC_PAGES } from "@/lib/site";

import { PAGES, signIn } from "./org-pages";

/** Every page, signed out and in, in both themes, on a desktop and a phone, checked against
 * WCAG 2.2 A and AA by axe. A failure lists each problem by page and element. */

const PUBLIC = [...PUBLIC_PAGES, "/login", "/register", "/forgot-password"];
const SIGNED_IN = ["/dashboard", "/profile", "/orgs/new", ...PAGES.map((p) => `/orgs/org-1${p}`)];

async function problems(page: Page, path: string): Promise<string[]> {
  await page.goto(path);
  await page.waitForLoadState("networkidle");
  const { violations } = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  return violations.flatMap((v) =>
    v.nodes.map((node) => `${path}: ${v.id} (${v.help}) at ${node.target.join(" ")}`),
  );
}

for (const theme of ["dark", "light"]) {
  for (const width of [1280, 360]) {
    test(`no accessibility problems: ${theme} theme, ${width} px`, async ({ page }) => {
      test.slow();
      await page.setViewportSize({ width, height: 800 });
      if (theme === "light")
        await page.addInitScript(() => localStorage.setItem("ackgate-theme", "light"));
      const found: string[] = [];
      for (const path of PUBLIC) found.push(...(await problems(page, path)));
      await signIn(page);
      for (const path of SIGNED_IN) found.push(...(await problems(page, path)));
      expect(found).toEqual([]);
    });
  }
}
