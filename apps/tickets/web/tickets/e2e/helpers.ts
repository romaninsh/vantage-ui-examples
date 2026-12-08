import { expect, type Browser, type Page } from "@playwright/test";

// Sample data from tests/seed.sql: every password is the same demo one.
export const PASSWORD = "flags-demo-pw";
export const NAMES: Record<string, string> = { ada: "Ada Admin", ben: "Ben Brook", cleo: "Cleo Croft", dan: "Dan Doyle" };

// assets/logo.png (48x48), and a file that says PNG in its first bytes but isn't
// one: it passes confirm_upload's check and then ImageMagick fails on it.
const LOGO =
  "iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAAq0lEQVR42u3ZPQ6AMAiG4V7Gk3ltZxcPUVdjYn8o2ELeL2EzgWcyhZQIIarJOZ+lWm7gbb+OZ9UA7++XGVwKmAL5GmIE8Aui1FwDYAppaawFUEe0NtUEqCF6GmoDVBCuAb3NLABihKSRFUCEcA2QNrEEdCEAABgA1AaYXQAAAAAAwBbAnxgAAF5kawDcP+rZC60CcL9aDLHcDbFeD3HgCHNiCnHkC3NmJcR5bqOu8+MUIMuuAAAAAElFTkSuQmCC";
export const png = (name: string) => ({ name, mimeType: "image/png", buffer: Buffer.from(LOGO, "base64") });
export const brokenPng = (name: string) => ({
  name,
  mimeType: "image/png",
  buffer: Buffer.concat([Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]), Buffer.alloc(56, 7)]),
});

type Session = { token: string; me: string };

/** Sign in through the form once per login and keep the session (token and who). */
const sessions = new Map<string, Session>();
export async function sessionFor(browser: Browser, login: string): Promise<Session> {
  const cached = sessions.get(login);
  if (cached) return cached;
  const page = await browser.newPage();
  await signInWithForm(page, login);
  const s = await page.evaluate(() => ({
    token: sessionStorage.getItem("tickets.token"),
    me: sessionStorage.getItem("tickets.me"),
  }));
  await page.close();
  if (!s.token || !s.me) throw new Error(`no session for ${login}`);
  const session = { token: s.token, me: s.me };
  sessions.set(login, session);
  return session;
}

export async function signInWithForm(page: Page, login: string) {
  await page.goto("/");
  await page.getByLabel("Login").fill(login);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByTestId("me")).toHaveText(NAMES[login] ?? login);
}

/** A page that starts signed in as `login` (its token set before the app loads). */
export async function as(page: Page, browser: Browser, login: string) {
  const s = await sessionFor(browser, login);
  await page.addInitScript((v) => {
    sessionStorage.setItem("tickets.token", v.token);
    sessionStorage.setItem("tickets.me", v.me);
  }, s);
}
