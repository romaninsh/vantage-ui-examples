import { expect, test } from "@playwright/test";
import { as, png, signInWithForm } from "./helpers";

// Seed: attached.png on ticket 1 (Ben's, Cleo is a member); Dan is on no ticket.
const ATTACHED = "019a0000-0000-7000-8000-00000000a0a1";
const THUMB = `/media/thumbs/${ATTACHED}`;
const FULL = `/media/images/${ATTACHED}`;
const baseURL = process.env.VANTAGE_URL;

test("a member gets the files; a stranger gets 404; no cookie gets 401", async ({ page, browser, playwright }) => {
  await as(page, browser, "cleo");
  await page.goto("/");
  const img = page.getByTestId("ticket-1").locator(`.thumbs img[src="${THUMB}"]`);
  await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth)).toBe(48);
  const thumb = await page.request.get(THUMB);
  expect(thumb.status()).toBe(200);
  expect(thumb.headers()["content-type"]).toBe("image/png");
  expect((await page.request.get(FULL)).status()).toBe(200);

  const dan = await browser.newPage();
  await as(dan, browser, "dan");
  await dan.goto("/");
  await expect(dan.getByText("No tickets yet.")).toBeVisible();
  expect((await dan.request.get(THUMB)).status()).toBe(404);
  await dan.close();

  const anonymous = await playwright.request.newContext({ baseURL });
  expect((await anonymous.get(THUMB)).status()).toBe(401);
  await anonymous.dispose();
});

test("after sign-out the URL gives 401, even with the old cookie sent again", async ({ page, playwright }) => {
  await signInWithForm(page, "ben");
  expect((await page.request.get(THUMB)).status()).toBe(200);
  const cookie = (await page.context().cookies()).find((c) => c.name.endsWith("vantage_session"));
  expect(cookie?.httpOnly).toBe(true);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByLabel("Login")).toBeVisible();
  // DELETE /v1/session/cookie cleared it, before any media request could.
  expect((await page.context().cookies()).filter((c) => c.name.endsWith("vantage_session"))).toEqual([]);
  expect((await page.request.get(THUMB)).status()).toBe(401);
  const replay = await playwright.request.newContext({
    baseURL,
    extraHTTPHeaders: { Cookie: `${cookie!.name}=${cookie!.value}` },
  });
  expect((await replay.get(THUMB)).status()).toBe(401);
  await replay.dispose();
});

// The draft tests run in order: the second checks the image the first saved.
let draftSrc = "";

test("a draft's thumbnail is its uploader's alone", async ({ page, browser }) => {
  await as(page, browser, "ben");
  await page.goto("/new");
  await page.getByLabel("Title").fill("Desk fan rattles");
  await page.getByLabel("Assignee").selectOption({ label: "Cleo Croft" });
  await page.getByTestId("file-input").setInputFiles([png("fan.png")]);
  const pic = page.locator('[data-testid="image-card"][data-state="ready"] img');
  await expect(pic).toHaveAttribute("src", /^\/media\/thumbs\/[0-9a-f-]{36}$/);
  const src = (await pic.getAttribute("src"))!;
  expect((await page.request.get(src)).status()).toBe(200);

  const dan = await browser.newPage();
  await as(dan, browser, "dan");
  await dan.goto("/");
  await expect(dan.getByText("No tickets yet.")).toBeVisible();
  expect((await dan.request.get(src)).status()).toBe(404);
  await dan.close();
  const cleo = await browser.newPage();
  await as(cleo, browser, "cleo");
  await cleo.goto("/");
  await expect(cleo.getByTestId("ticket-1")).toBeVisible();
  expect((await cleo.request.get(src)).status()).toBe(404);
  await cleo.close();

  // Saved with Cleo as the assignee, so she becomes a member.
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(/\/t\/\d+$/);
  draftSrc = src;
});

test("once saved, the draft's thumbnail follows the ticket", async ({ page }) => {
  test.skip(!draftSrc, "needs the draft the previous test saved");
  // The server keeps Cleo's 404 above for that session up to 30 s (the decision
  // cache), so she signs in again: a new session.
  await signInWithForm(page, "cleo");
  await expect(page.getByText("Desk fan rattles")).toBeVisible();
  expect((await page.request.get(draftSrc)).status()).toBe(200);
});
