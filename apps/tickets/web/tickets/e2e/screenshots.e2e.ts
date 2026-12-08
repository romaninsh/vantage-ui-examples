// The key states as screenshots into screenshots/ (for the PR), from the sample data
// plus three generated pictures (e2e/fixtures). Writes rows: reseed afterwards.
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { as, brokenPng } from "./helpers";

const picture = (name: string) => ({
  name: `${name}.jpg`,
  mimeType: "image/jpeg",
  buffer: readFileSync(new URL(`./fixtures/${name}.jpg`, import.meta.url)),
});
const shot = (page: Page, name: string) => page.screenshot({ path: `screenshots/${name}.png` });

test.describe.configure({ mode: "serial" });
let ticketUrl = "";

test("sign-in with the demo users", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: /Cleo Croft/ })).toBeVisible();
  await shot(page, "1-sign-in");
});

test("the editor with images ready and one failed", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/new");
  await page.getByLabel("Title").fill("Broken window latch, 2nd floor");
  await page.getByLabel("Description").fill("The latch on the window by desk 14 doesn't close any more. Photos:");
  await page.getByLabel("Assignee").selectOption({ label: "Cleo Croft" });
  await page.getByTestId("file-input").setInputFiles([picture("window"), picture("frame"), brokenPng("handle.png")]);
  await expect(page.locator('[data-testid="image-card"][data-state="ready"]')).toHaveCount(2);
  await expect(page.locator('[data-testid="image-card"][data-state="failed"]')).toHaveCount(1);
  await expect(page.locator(".card img")).toHaveCount(2);
  await shot(page, "3-editor");
  await page.locator('[data-testid="image-card"][data-state="failed"]').getByRole("button", { name: "Remove" }).click();
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/t\/\d+$/);
  ticketUrl = new URL(page.url()).pathname;
});

test("the ticket page with its images in place of the tokens", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto(ticketUrl);
  const imgs = page.getByTestId("ticket-body").locator("img");
  await expect(imgs).toHaveCount(2);
  await expect.poll(() => imgs.evaluateAll((els) => els.every((e) => (e as HTMLImageElement).naturalWidth > 0))).toBe(true);
  await shot(page, "4-view");
});

test("the list with thumbnails and members", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/");
  // The new ticket's two, and the seed's two on ticket 1.
  const thumbs = page.locator(".thumbs img");
  await expect(thumbs).toHaveCount(4);
  await expect.poll(() => thumbs.evaluateAll((els) => els.every((e) => (e as HTMLImageElement).naturalWidth > 0))).toBe(true);
  await shot(page, "2-list");
});

test("the share dialog", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto(ticketUrl);
  await page.getByRole("button", { name: "Share" }).first().click();
  const dialog = page.getByRole("dialog");
  await dialog.getByPlaceholder("Add people by name").fill("da");
  await dialog.getByText("Dan Doyle").click();
  await expect(dialog.getByRole("button", { name: "Add Dan Doyle" })).toBeEnabled();
  await shot(page, "6-share");
});

test("the epoch-conflict banner", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/t/1/edit");
  await expect(page.getByLabel("Title")).toHaveValue(/Login page is/);
  const cleo = await browser.newPage();
  await as(cleo, browser, "cleo");
  await cleo.goto("/t/1/edit");
  await expect(cleo.getByLabel("Title")).toHaveValue(/Login page is/);
  await cleo.getByLabel("Description").fill("It takes 12 s to sign in now.");
  await cleo.getByRole("button", { name: "Save" }).click();
  await expect(cleo).toHaveURL(/\/t\/1$/);
  await cleo.close();
  await page.getByLabel("Description").fill("It takes 8 s to sign in, on every browser.");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("conflict")).toBeVisible();
  await shot(page, "5-conflict");
});
