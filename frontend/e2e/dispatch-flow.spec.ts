/**
 * End-to-end flow (PROJECT_SPEC.md §11):
 *   reset DB -> type §1.1 sentence -> extract -> dispatch
 *   -> AMB-03 shows as assigned in the fleet table
 *   -> release -> AMB-03 available again
 */
import { expect, test } from "@playwright/test";

const SPEC_SENTENCE =
  "Fire on the 14th floor of a building in Blue Area, 2 people injured and one trapped";

test("extract, dispatch, inspect assigned unit, and release", async ({
  page,
  request,
}) => {
  const reset = await request.post("http://127.0.0.1:8000/api/dev/reset");
  expect(reset.ok()).toBeTruthy();

  await page.goto("/");
  await page.getByLabel("Operator report").fill(SPEC_SENTENCE);
  await page.getByRole("button", { name: "Extract" }).click();

  await expect(page.getByTitle("type = fire")).toBeVisible();
  await expect(page.getByTitle("location = Blue Area")).toBeVisible();

  await page.getByRole("button", { name: "Dispatch units" }).click();
  await expect(page.getByTestId("dispatch-result")).toContainText("INC-0001");
  await expect(page.getByTestId("dispatch-result")).toContainText("AMB-03");

  await page.getByRole("link", { name: "Fleet & queue" }).click();
  const ambRow = page.getByTestId("unit-row-AMB-03");
  await expect(ambRow).toContainText("Assigned");
  await expect(ambRow).toContainText("INC-0001");

  await page
    .getByTestId("incident-row-INC-0001")
    .getByRole("button", { name: "Release" })
    .click();

  await expect(ambRow).toContainText("Available");
});
