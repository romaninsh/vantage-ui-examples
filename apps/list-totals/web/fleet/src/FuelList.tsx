import { useState } from "react";
import { observer, useVantage, useWindow } from "@vantage-ui/client/react";
import type { Schema } from "./vantage.gen";

const PAGE = 50;
const VANS = ["van-1", "van-2", "van-3", "van-4", "van-5"];

export const FuelList = observer(() => {
  const db = useVantage<Schema>();
  const [vehicle, setVehicle] = useState<string | null>(null);
  const [start, setStart] = useState(0);

  // ?plain=1 reads the same rows without the total columns, to compare the load.
  const plain = new URLSearchParams(location.search).has("plain");
  const withTotals = db.fuel.sort("filled_on", "asc");
  const base = plain ? (db.fuel_plain.sort("filled_on", "asc") as unknown as typeof withTotals) : withTotals;
  const list = vehicle ? base.where({ vehicle }) : base;
  const page = useWindow(list, start, PAGE);
  const first = page.items.find((r) => r != null) as { total_litres?: number | null; total_cost?: number | null } | undefined;
  const lastStart = page.lengthExact ? Math.max(0, Math.floor((page.length - 1) / PAGE) * PAGE) : null;

  const pick = (v: string | null) => {
    setVehicle(v);
    setStart(0);
  };

  return (
    <main style={{ fontFamily: "system-ui, sans-serif", padding: 16, maxWidth: 720 }}>
      <h1 style={{ fontSize: 20 }}>Fuel entries</h1>
      <nav style={{ display: "flex", gap: 6, marginBottom: 8 }}>
        <button aria-pressed={vehicle === null} onClick={() => pick(null)}>All</button>
        {VANS.map((v) => (
          <button key={v} aria-pressed={vehicle === v} onClick={() => pick(v)}>{v}</button>
        ))}
      </nav>
      {page.error && <p role="alert">{page.error}</p>}
      <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
        <thead>
          <tr><th align="left">Vehicle</th><th align="left">Filled on</th><th align="right">Litres</th><th align="right">Cost</th></tr>
        </thead>
        <tbody>
          {page.items.slice(0, 10).map((r, i) => (
            <tr key={start + i}>
              <td>{r?.vehicle ?? "…"}</td><td>{r?.filled_on ?? ""}</td>
              <td align="right">{r?.litres ?? ""}</td><td align="right">{r?.cost ?? ""}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr data-testid="totals" style={{ fontWeight: 600, borderTop: "2px solid #333" }}>
            <td colSpan={2}>Total of the list</td>
            <td align="right" data-testid="total-litres">{first?.total_litres ?? "…"}</td>
            <td align="right" data-testid="total-cost">{first?.total_cost ?? "…"}</td>
          </tr>
        </tfoot>
      </table>
      <p data-testid="position" style={{ fontSize: 12, color: "#555" }}>
        Rows {start + 1}–{start + page.items.length} of {page.lengthExact ? page.length : `${page.length}+`}
      </p>
      <div style={{ display: "flex", gap: 6 }}>
        <button disabled={start === 0} onClick={() => setStart(Math.max(0, start - PAGE))}>Previous</button>
        <button disabled={page.lengthExact && start + PAGE >= page.length} onClick={() => setStart(start + PAGE)}>Next</button>
        <button disabled={lastStart === null} onClick={() => lastStart !== null && setStart(lastStart)}>Last page</button>
      </div>
    </main>
  );
});
