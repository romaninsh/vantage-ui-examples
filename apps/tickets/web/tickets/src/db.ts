import { useCollection, useConnection, useVantage } from "@vantage-ui/client/react";
import type { ProjectActions, Schema } from "./vantage.gen";

export const useDb = () => useVantage<Schema>();
export type Db = ReturnType<typeof useDb>;

export const TOKEN_KEY = "tickets.token";
/** Who signed in, as sign_in returned it: `{ id, name }` as JSON. */
export const ME_KEY = "tickets.me";

/** Run a project action and wait for its result; a refusal throws with the server's
 *  words (an action body's `fail(..)` message). */
export async function call<R = Record<string, unknown>, K extends keyof ProjectActions = keyof ProjectActions>(
  db: Db,
  name: K,
  args: ProjectActions[K]["args"],
): Promise<R> {
  const run = db.run[name].start(args as never);
  const outcome = await run.done;
  if (!outcome.ok) throw new Error(outcome.error?.message ?? `${String(name)} failed`);
  return outcome.value as R;
}

/** `<img>` can't send the token, so the media routes also take it from a cookie
 *  (`vantage_session`, HttpOnly). The API serves this page, so the endpoint is on
 *  this origin. */
export async function setMediaCookie(token: string) {
  const r = await fetch("/v1/session/cookie", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
  if (!r.ok) throw new Error(`The image cookie was refused (${r.status})`);
}

/** End the session, clear the media cookie, and go back to the anonymous connection. */
export async function signOut(db: Db) {
  // The server closes this session's sockets as it ends it, so the run can end with
  // the socket closing ("signed out"); that is the expected case. Anything else is a
  // real refusal: the page signs out locally anyway, and says so in the console.
  try {
    await call(db, "sign_out", {});
  } catch (e) {
    const message = (e as Error).message;
    if (!/signed out|closed|disconnect/i.test(message)) console.warn(`sign_out failed: ${message}`);
  }
  const cleared = await fetch("/v1/session/cookie", { method: "DELETE" });
  if (cleared.status !== 204) console.warn(`clearing the image cookie answered ${cleared.status}`);
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(ME_KEY);
  await db.reconnect();
}

export type Me = { id: string; name: string };

/** Who is signed in: the person sign_in returned, once the connection runs as a
 *  signed-in session (its principal is the person's name; an anonymous one isn't). */
export function useMe(): Me | null {
  const { status, principal } = useConnection();
  if (status !== "open" || !principal || principal === "anonymous") return null;
  const stored = sessionStorage.getItem(ME_KEY);
  if (!stored) return null;
  try {
    return JSON.parse(stored) as Me;
  } catch {
    return null;
  }
}

/** People's names by id, from one read of the (small) people table. A model's
 *  `reporter`/`assignee` reference would load by id, but the client sends an integer
 *  key as a number and the server refuses the frame (FEEDBACK.md). Call it inside an
 *  observer component. */
export function usePeopleNames(): Map<string, string> {
  const db = useDb();
  const people = useCollection(db.people.sort("name", "asc"));
  return new Map(people.items.map((p) => [p.id, p.name ?? ""]));
}

export const initials =(name: string | null | undefined) =>
  (name ?? "?")
    .split(/\s+/)
    .map((w) => w[0] ?? "")
    .join("")
    .slice(0, 2)
    .toUpperCase();

const COLORS = ["#e8927c", "#7cb08a", "#a78bda", "#d9a05b", "#6aa6d8", "#d97ba5"];
export const colorFor = (id: string | number | null | undefined) =>
  COLORS[Math.abs(Number(id ?? 0)) % COLORS.length] ?? COLORS[0];

export function ago(when: string | null | undefined): string {
  if (!when) return "";
  const s = (Date.now() - new Date(when).getTime()) / 1000;
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  const d = Math.round(s / 86400);
  return d === 1 ? "yesterday" : `${d} days ago`;
}
