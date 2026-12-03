import { expect, test } from "@playwright/test";
import { as, brokenPng, png } from "./helpers";

test("three images: two get thumbnails, one fails; Save waits for all and for the failed one's removal", async ({
  page,
  browser,
}) => {
  await as(page, browser, "ben");
  await page.goto("/new");
  await page.getByLabel("Title").fill("Broken window latch, 2nd floor");
  await page.getByTestId("file-input").setInputFiles([png("latch.png"), png("frame.png"), brokenPng("handle.png")]);
  const save = page.getByRole("button", { name: "Save" });
  const cards = page.getByTestId("image-card");
  await expect(cards).toHaveCount(3);
  // While any image is on its way, Save stays off.
  await expect(save).toBeDisabled();
  await expect(page.locator('[data-testid="image-card"][data-state="ready"]')).toHaveCount(2);
  const failed = page.locator('[data-testid="image-card"][data-state="failed"]');
  await expect(failed).toHaveCount(1);
  await expect(save).toBeDisabled();
  await expect(page.getByTestId("save-hint")).toContainText("Remove the failed image");
  // Each upload put its token into the description.
  await expect(page.getByLabel("Description")).toHaveValue(/(!\[\]\(image:[0-9a-f-]{36}\)\s*){3}/);
  await failed.getByRole("button", { name: "Remove" }).click();
  await expect(cards).toHaveCount(2);
  await expect(save).toBeEnabled();
  await expect(page.getByLabel("Description")).toHaveValue(/^(!\[\]\(image:[0-9a-f-]{36}\)\s*){2}$/);
});

test("a saved ticket shows its images in place of the tokens", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/new");
  await page.getByLabel("Title").fill("Kitchen tap drips");
  await page.getByLabel("Description").fill("Drips every few seconds:");
  await page.getByTestId("file-input").setInputFiles([png("tap.png")]);
  await expect(page.locator('[data-testid="image-card"][data-state="ready"]')).toHaveCount(1);
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/t\/\d+$/);
  const body = page.getByTestId("ticket-body");
  await expect(body).toContainText("Drips every few seconds:");
  await expect(body).not.toContainText("![](image:");
  const img = body.locator("img");
  await expect(img).toHaveCount(1);
  await expect(img).toHaveAttribute("src", /^\/media\/images\/[0-9a-f-]{36}$/);
  await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth)).toBe(48);
});

test("a save from an old epoch shows the conflict banner and writes nothing", async ({ page, browser }) => {
  // Ben opens his ticket 1's editor; Cleo, a member, edits it too.
  await as(page, browser, "ben");
  await page.goto("/t/1/edit");
  await expect(page.getByLabel("Title")).toHaveValue("Login page is slow");

  // Cleo saves the same ticket first.
  const cleo = await browser.newPage();
  await as(cleo, browser, "cleo");
  await cleo.goto("/t/1/edit");
  await expect(cleo.getByLabel("Title")).toHaveValue("Login page is slow");
  await cleo.getByLabel("Title").fill("Login page is very slow");
  await cleo.getByRole("button", { name: "Save" }).click();
  await expect(cleo).toHaveURL(/\/t\/1$/);
  await cleo.close();

  await page.getByLabel("Title").fill("Login takes 8 seconds");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByTestId("conflict")).toContainText("Changes were saved by someone else");
  // Nothing was written: the editor still holds Ben's text, the ticket Cleo's.
  await expect(page.getByLabel("Title")).toHaveValue("Login takes 8 seconds");
  await page.getByRole("button", { name: "Reload ticket" }).click();
  await expect(page.getByLabel("Title")).toHaveValue("Login page is very slow");
});
