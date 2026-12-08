import { expect, test } from "@playwright/test";

test("completes the synthetic compliance workflow against the running API", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Turn enterprise knowledge into actionable compliance intelligence." })).toBeVisible();
  await page.getByRole("link", { name: "Launch Interactive Demo" }).click();
  await expect(page.getByRole("heading", { name: "Command Center" })).toBeVisible();
  await expect(page.getByText("Indexed documents", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Knowledge Base", exact: true }).click();
  await page.getByRole("textbox", { name: "Filter documents by name" }).fill("Customer Data Retention Policy");
  await page.getByRole("link", { name: "Customer Data Retention Policy", exact: false }).first().click();
  await expect(page.getByRole("heading", { name: "Indexed chunks", exact: true })).toBeVisible();

  await page.getByRole("link", { name: "AI Assistant", exact: true }).click();
  await page.getByRole("textbox", { name: "Policy question" }).fill("What is the current data retention period for customer records?");
  await page.getByRole("button", { name: "Find supporting evidence" }).click();
  const citations = page.locator(".citation-list");
  await expect(citations.getByText("Verified", { exact: true }).first()).toBeVisible();
  await citations.getByRole("link", { name: "Customer Data Retention Policy" }).click();
  await expect(page.getByText("Cited source")).toBeVisible();
  await expect(page.locator("mark")).toContainText("365 days");

  await page.getByRole("link", { name: "Command Center", exact: true }).click();
  await page.getByRole("button", { name: "Run Enterprise Compliance Assessment" }).click();
  await expect(page.getByText("Assessment complete")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Assessment findings" })).toBeVisible();
  await page.getByRole("link", { name: "Policy Conflicts", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Side-by-side policy comparison" })).toBeVisible();
  await expect(page.locator(".policy-excerpt")).toHaveCount(2);

  await page.getByRole("link", { name: "Human Reviews", exact: true }).click();
  await page.getByRole("combobox", { name: "Decision", exact: true }).selectOption("Remediation Required");
  await page.getByRole("textbox", { name: "Remediation owner" }).fill("Security Operations");
  await page.locator('input[name="due_date"]').fill("2027-01-15");
  await page.getByRole("textbox", { name: "Reason for decision" }).fill("Collect the missing synthetic evidence.");
  await page.getByRole("button", { name: "Save review decision" }).click();
  await expect(page.getByRole("heading", { name: "Review history" })).toBeVisible();

  await page.getByRole("link", { name: "Audit Preparation", exact: true }).click();
  await page.getByRole("button", { name: "Generate report" }).click();
  await expect(page.getByRole("heading", { name: /Aster Vale Cloud.*Internal Audit Preparation/ })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toBe("complianceiq-audit-preparation.csv");

  await page.getByRole("link", { name: "Execution Traces", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Execution", exact: true }).locator("option")).toHaveCount(3);
  await expect(page.getByText("Inspect structured execution record")).toBeVisible();
});

test("handles restricted documents, unavailable evidence, and error states", async ({ page }) => {
  await page.goto("/demo?view=knowledge");
  await page.getByRole("textbox", { name: "Filter documents by name" }).fill("Emergency Privileged Access Register");
  await page.getByRole("link", { name: /Emergency Privileged Access Register/ }).first().click();
  await expect(page.getByRole("heading", { name: /Emergency Privileged Access Register/ })).toBeVisible();

  await page.getByRole("combobox", { name: "Sandbox role", exact: true }).selectOption("employee");
  await expect(page.getByRole("alert").filter({ hasText: "Document was not found" })).toBeVisible();
  await page.getByRole("link", { name: "AI Assistant", exact: true }).click();
  await page.getByRole("textbox", { name: "Policy question" }).fill("Who approved the satellite propulsion subsystem?");
  await page.getByRole("button", { name: "Find supporting evidence" }).click();
  await expect(page.getByText("Insufficient evidence", { exact: true })).toBeVisible();
  await expect(page.locator(".citation-list")).toHaveCount(0);
});

test("renders executed evaluation results and responsive workspace navigation", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/demo?view=evaluation");
  await expect(page.getByRole("heading", { name: "Evaluation Lab", exact: true })).toBeVisible();
  const table = page.getByRole("heading", { name: "Retrieval performance" });
  await expect(table.or(page.getByText("Run an evaluation to populate measured results."))).toBeVisible();
  if (!(await table.isVisible())) await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(table).toBeVisible();
  await expect(page.getByText("Citation validity", { exact: true })).toBeVisible();
  await expect(page.getByText("Control evidence accuracy", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Open navigation menu" }).click();
  await page.getByRole("link", { name: "Architecture", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Evidence and assessment pipeline" })).toBeVisible();
  await page.getByRole("button", { name: /Verify evidence/ }).click();
  await expect(page.getByRole("button", { name: /Verify evidence/ })).toHaveAttribute("aria-pressed", "true");
  await expect.poll(async () => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("indexes a synthetic document and clears it on sandbox reset", async ({ page }) => {
  await page.goto("/demo?view=knowledge");
  await page.getByRole("button", { name: "Upload synthetic document" }).click();
  await page.getByLabel("Document file").setInputFiles({
    name: "synthetic-quality-workflow.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Synthetic Quality Workflow\n\nThe test workspace archives fictional product review notes each Friday."),
  });
  await page.getByLabel("Title", { exact: true }).fill("Synthetic Quality Workflow");
  await page.getByRole("button", { name: "Upload and index" }).click();
  const documentTitle = page.getByRole("link", { name: /Synthetic Quality Workflow/ });
  await expect(documentTitle.first()).toBeVisible();

  await page.getByRole("button", { name: "Reset demo", exact: true }).click();
  await page.getByRole("button", { name: "Reset this session", exact: true }).click();
  await expect(page.getByText("The sandbox was reset. Synthetic documents are ready.")).toBeVisible();
  await page.getByRole("link", { name: "Knowledge Base", exact: true }).click();
  await page.getByRole("textbox", { name: "Filter documents by name" }).fill("Synthetic Quality Workflow");
  await expect(page.getByText("No documents match the current filters.")).toBeVisible();
});

test("compares live retrieval modes and displays original and reranked positions", async ({ page }) => {
  await page.goto("/demo?view=retrieval");
  await page.getByRole("textbox", { name: "Search query" }).fill("customer production data retention");
  const modeToggle = page.getByRole("checkbox", { name: "Compare available modes" });
  await expect(modeToggle).toBeVisible();
  await expect.poll(async () => {
    const response = await page.request.get("/api/v1/capabilities");
    return (await response.json()).modes.length;
  }).toBeGreaterThanOrEqual(1);
  const capabilities = await (await page.request.get("/api/v1/capabilities")).json();
  if (capabilities.modes.length > 1) {
    await modeToggle.check();
  } else {
    await expect(modeToggle).toBeDisabled();
  }
  await page.getByRole("button", { name: "Run retrieval" }).click();
  await expect(page.getByRole("heading", { name: "Lexical results", exact: true })).toBeVisible();
  if (capabilities.modes.includes("hybrid")) {
    await expect(page.getByRole("heading", { name: "Hybrid results", exact: true })).toBeVisible();
    await expect(page.getByText("Fused rank 1", { exact: true }).first()).toBeVisible();
  }
  await expect(page.getByText("Original rank 1", { exact: true }).first()).toBeVisible();
});
