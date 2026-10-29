import { expect, test, type Page } from "@playwright/test";

// The verify-app journeys (docs/verification/2026-10-29-react-workbench.html), automated so the
// fixes stay fixed. Every journey also fails on any console error.
test.beforeEach(async ({ page }) => {
  page.on("console", (m) => { if (m.type() === "error") throw new Error(`console error: ${m.text()}`); });
});

const intake = (q: Record<string, string>) => `/cases/new?${new URLSearchParams(q)}`;

async function build(page: Page) {
  await page.getByRole("button", { name: "Build the brief" }).click();
  await expect(page).toHaveURL(/\/briefs\/\d+$/);
}

test("a rules case goes from intake to an approved brief, and the queue badge follows", async ({ page }) => {
  await page.goto(intake({ gene: "KRAS", text: "G12D", cancer: "lung adenocarcinoma", q: "Does the G12C evidence apply to G12D?" }));
  await expect(page.getByText("Understood")).toBeVisible();
  await build(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("KRAS G12D in Lung Adenocarcinoma");
  const badge = page.locator(".nav .badge");
  const before = Number(await badge.textContent());
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("Add your name.")).toBeVisible();
  await expect(page.getByText("Add a note saying why.")).toBeVisible();
  await page.getByLabel("Your name").fill("E2E reviewer");
  await page.getByLabel(/^Note/).fill("Counts match the preview.");
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText(/Approved by E2E reviewer/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Change decision" })).toBeVisible();
  if (before > 1) await expect(badge).toHaveText(String(before - 1));
  else await expect(badge).toHaveCount(0);
});

test("a case without a tumor type is completed from the brief", async ({ page }) => {
  await page.goto(intake({ gene: "BRAF", text: "V600E", cancer: "", q: "What evidence is there for BRAF V600E?" }));
  await build(page);
  await expect(page.getByText(/No brief yet: the tumor type is needed/)).toBeVisible();
  await page.getByLabel("Add the tumor type").fill("lung adenocarcinoma");
  await page.getByRole("button", { name: "Re-run with it" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("BRAF V600E in Lung Adenocarcinoma");
});

test("an unconfirmed finding stops and asks, in the rules", async ({ page }) => {
  await page.goto(intake({ gene: "ALK", text: "rearranged? (FISH equivocal)", cancer: "lung adenocarcinoma", q: "What applies?" }));
  await build(page);
  await expect(page.getByText(/marked as unconfirmed/)).toBeVisible();
});

test("an agent run opens its brief and shows how the agent read the case", async ({ page }) => {
  await page.goto(intake({ gene: "KRAS", text: "G12D", cancer: "lung adenocarcinoma", q: "What applies to G12D?" }));
  await page.getByRole("radio", { name: /Agent/ }).click();
  await build(page);
  await expect(page.getByRole("heading", { name: "How the agent read it" })).toBeVisible();
  await expect(page.getByText("“G12D” → KRAS G12D")).toBeVisible();
});

test("the library filters by review state and keeps the filter in the URL", async ({ page, request }) => {
  const body = { question: "q", gene: "EGFR", text: "L858R", cancer: "lung adenocarcinoma", stage: "", specimen: "", system: "template", negatives: [], prior: [] };
  const made = await (await request.post("/api/cases", { data: body })).json();
  await request.post(`/api/briefs/${made.run_id}/review`, { data: { decision: "rejected", reviewer: "E2E", note: "Filter check." } });
  await page.goto("/cases");
  await page.getByRole("button", { name: /^Rejected/ }).click();
  await expect(page).toHaveURL(/status=rejected/);
  await expect(page.locator("tbody tr")).toHaveCount(1);
  await page.getByRole("button", { name: /^All/ }).click();
  await expect(page).not.toHaveURL(/status=/);
});

test("the two explainer pages load their facts from the API", async ({ page }) => {
  await page.goto("/how-it-works");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("the way a cell reads");
  await expect(page.getByRole("heading", { level: 2 })).toContainText("5 exact, 20 broader, 249 set aside");
  await page.goto("/architecture");
  await expect(page.getByText("852 records in scope")).toBeVisible();
  await expect(page.getByRole("heading", { name: /Ten rules that hold the strand together/ })).toBeVisible();
});
