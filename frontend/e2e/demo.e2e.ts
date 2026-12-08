// F-02: what a judge does in the demo, done by a real browser against a real (throwaway) backend.
import { expect, test, type Page } from "@playwright/test";

/** Act as the person on the Approvals page: answer questions with "Continue", approve every request
 *  (ticking "I have checked the details" for actions that cannot be undone). */
async function handleEverything(page: Page) {
  await page.goto("/approvals");
  for (let i = 0; i < 20; i++) {
    await page.waitForLoadState("networkidle");
    const cont = page.getByRole("button", { name: "Continue", exact: true }).first();
    const approve = page.getByRole("button", { name: "Approve", exact: true }).first();
    if (await cont.isVisible()) {
      await cont.click();
    } else if (await approve.isVisible()) {
      await approve.click();
      const confirm = page.getByRole("checkbox", { name: /I have checked the details/ });
      if (await confirm.isVisible()) {
        await confirm.check();
        await page.getByRole("button", { name: "Confirm & approve" }).click();
      }
    } else {
      return;
    }
    await page.waitForTimeout(300);
  }
}

async function startJob(page: Page, example: RegExp): Promise<string> {
  await page.goto("/new-job");
  await page.getByRole("button", { name: example }).click(); // one of the example instructions
  await page.getByRole("button", { name: "Start Job" }).click();
  await page.waitForURL(/\/jobs\/job_/);
  return page.url().split("/jobs/")[1];
}

test("demo path: new job -> approve -> 3 days pass -> completed with a report", async ({ page }) => {
  const id = await startJob(page, /more than seven days overdue/);
  await expect(page.getByText("Waiting for approval").first()).toBeVisible({ timeout: 30_000 });

  await handleEverything(page); // approve the follow-up emails
  await page.goto(`/job-journey?job=${id}`);
  for (let day = 0; day < 2; day++) {
    await page.getByRole("button", { name: "3 days pass" }).click();
    await expect(page.getByText(/Simulated time moved forward 3 day/).first()).toBeVisible({ timeout: 30_000 });
  }
  await handleEverything(page); // approve the record update the replies led to

  await page.goto(`/jobs/${id}`);
  await expect(page.getByRole("heading", { name: "Final Report" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/^Evidence$/).first()).toBeVisible();
  await expect(page.getByText(/replied by email|Reply from/).first()).toBeVisible();
});

test("the report cites the page and the exact words of the specification", async ({ page }) => {
  const id = await startJob(page, /switchgear procurement package/);
  await handleEverything(page);
  await page.goto(`/jobs/${id}`);
  await expect(page.getByRole("heading", { name: "Final Report" })).toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/Spec_26-23-00_LV_Switchgear\.pdf, p\.1: .Main busbar 4000 A minimum./).first())
    .toBeVisible();
});
