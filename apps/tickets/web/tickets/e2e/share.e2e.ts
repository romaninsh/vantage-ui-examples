import { expect, test } from "@playwright/test";
import { as } from "./helpers";

test("Ben shares his ticket with Dan; nobody gets a remove button", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/t/1");
  await page.getByRole("button", { name: "Share" }).first().click();
  const dialog = page.getByRole("dialog", { name: "Share TCK-1" });
  await expect(dialog.getByTestId("with-access")).toContainText("Cleo Croft");
  await dialog.getByPlaceholder("Add people by name").fill("da");
  await dialog.getByText("Dan Doyle").click();
  await dialog.getByRole("button", { name: "Add Dan Doyle" }).click();
  await expect(dialog.getByTestId("with-access")).toContainText("Dan Doyle");
  await expect(dialog.getByRole("button", { name: /remove/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /remove/i })).toHaveCount(0);
});
