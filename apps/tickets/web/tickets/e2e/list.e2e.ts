import { expect, test } from "@playwright/test";
import { signInWithForm } from "./helpers";

test("Cleo signs in and sees the tickets she reads, with their members", async ({ page }) => {
  await signInWithForm(page, "cleo");
  // Seed: ticket 1 is Ben's with Cleo as a member; ticket 2 is Cleo's.
  // (The editor spec may have renamed ticket 1 already.)
  await expect(page.getByTestId("ticket-1")).toContainText(/Login page is/);
  await expect(page.getByTestId("ticket-1")).toContainText("Ben Brook · assigned to Cleo Croft");
  await expect(page.getByTestId("ticket-2")).toContainText("Logo is blurry");
  await expect(page.getByTestId("ticket-1").locator(".avatar").first()).toHaveText("CC");
});

test("a demo user signs in with one click; Dan, on no ticket, sees none", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: /Dan Doyle/ }).click();
  await expect(page.getByTestId("me")).toHaveText("Dan Doyle");
  await expect(page.getByText("No tickets yet.")).toBeVisible();
});
