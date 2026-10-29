import { expect, test } from "@playwright/test";

test("on a phone the review bar leads to the review panel, then steps aside", async ({ page, request }) => {
  const body = { question: "q", gene: "KRAS", text: "G12D", cancer: "lung adenocarcinoma", stage: "", specimen: "", system: "template", negatives: [], prior: [] };
  const made = await (await request.post("/api/cases", { data: body })).json();
  await page.goto(`/briefs/${made.run_id}`);
  const bar = page.getByRole("link", { name: /Review this brief/ });
  await expect(bar).toBeVisible();
  await bar.click();
  await expect(page.locator("#review")).toBeInViewport();
  await expect(page.locator(".review-bar")).toHaveClass(/away/);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
