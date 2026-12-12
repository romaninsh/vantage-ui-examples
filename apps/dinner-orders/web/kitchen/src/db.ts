import { useCollection, useVantage } from "@vantage-ui/client/react";
import type { ProjectActions, Schema } from "./vantage.gen";

export const useDb = () => useVantage<Schema>();
export type Db = ReturnType<typeof useDb>;

/** Run a project action and wait for its result; a refusal throws with the server's
 *  words (an action body's `fail(..)` message). */
export async function call<R, K extends keyof ProjectActions>(
  db: Db,
  name: K,
  args: ProjectActions[K]["args"],
): Promise<R> {
  const run = db.run[name].start(args as never);
  const outcome = await run.done;
  if (!outcome.ok) throw new Error(outcome.error?.message ?? `${String(name)} failed`);
  return outcome.value as R;
}

/** Dish names by menu code. The menu is an `instant` entity, so it is already
 *  loaded. Call it inside an observer component. */
export function useDishNames(): Map<string, string> {
  const db = useDb();
  const menu = useCollection(db.menu.sort("name", "asc"));
  return new Map(menu.items.map((dish) => [dish.id, dish.name ?? dish.id]));
}
