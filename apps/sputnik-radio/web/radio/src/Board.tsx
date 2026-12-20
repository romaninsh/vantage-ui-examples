import { observer, useCollection, useVantage } from "@vantage-ui/client/react";
import type { Schema } from "./vantage.gen";

const launchDate = (value: unknown) =>
  value
    ? new Date(String(value)).toLocaleDateString("ru-RU", { day: "numeric", month: "long", year: "numeric" })
    : "—";

export const Board = observer(() => {
  const db = useVantage<Schema>();
  const { items, loadState, error } = useCollection(db.satellites.sort("launched", "asc"));
  if (error) return <p role="alert" className="notice">{error}</p>;
  if (loadState === "loading") return <p className="notice">Настраиваем антенну…</p>;
  if (items.length === 0) return <p className="notice">Эфир молчит. Ждём старта с Тюратама.</p>;
  return (
    <ul className="board">
      {items.map((sat) => (
        <li key={sat.id} className="card">
          {/* keyed by the count, so the lamp and counter replay their flash on every beep */}
          <div className="lamp" key={`lamp-${String(sat.beeps)}`} aria-hidden="true" />
          <h2>{sat.name}</h2>
          <p className="launched">Запуск: {launchDate(sat.launched)}</p>
          <div className="counter" key={`count-${String(sat.beeps)}`} aria-live="polite">
            {Number(sat.beeps ?? 0).toLocaleString("ru-RU")}
          </div>
          <p className="unit">писков принято</p>
        </li>
      ))}
    </ul>
  );
});
