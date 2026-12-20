export type Settings = { station?: string };

// Each station mounts its own /config/settings.json; with none, the page is Moscow.
export async function loadSettings(): Promise<Settings> {
  try {
    const res = await fetch("/config/settings.json", { cache: "no-store" });
    // With no file mounted, the server answers with index.html (status 200): check the type.
    if (!res.ok || !res.headers.get("content-type")?.includes("application/json")) return {};
    return (await res.json()) as Settings;
  } catch {
    return {};
  }
}
