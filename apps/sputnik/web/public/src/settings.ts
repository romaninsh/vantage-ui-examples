import { createContext, useContext } from "react";

// Each station's server mounts its own /config/settings.json, e.g. {"station": "Ленинград"}.
// Without the file the page is Moscow's.
export type Station = { name: string; mark: string; key: "moscow" | "leningrad" };

const MOSCOW: Station = { name: "Москва", mark: "★", key: "moscow" };
const LENINGRAD: Station = { name: "Ленинград", mark: "☭", key: "leningrad" };

export async function loadStation(): Promise<Station> {
  try {
    const res = await fetch("/config/settings.json", { cache: "no-store" });
    // With no file mounted, the server answers with index.html (status 200): check the type.
    if (!res.ok || !res.headers.get("content-type")?.includes("application/json")) return MOSCOW;
    const { station } = (await res.json()) as { station?: string };
    return station?.trim().toLowerCase() === "ленинград" ? LENINGRAD : MOSCOW;
  } catch {
    return MOSCOW;
  }
}

export const StationContext = createContext<Station>(MOSCOW);
export const useStation = () => useContext(StationContext);
