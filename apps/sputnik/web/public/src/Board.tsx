import { useEffect, useRef, useState } from "react";
import { observer, useCollection, useVantage } from "@vantage-ui/client/react";
import type { Schema } from "./vantage.gen";
import { useStation } from "./settings";

const SLOGANS = [
  "Пятилетку по пискам — в четыре года!",
  "План по пискам перевыполнен!",
  "Писк наших спутников слышит весь мир!",
  "Слава труженикам Бюро орбитальных достижений!",
  "Каждый писк — удар по капитализму!",
  "Выше орбиты — громче писк!",
];

// What the page says, instead of the truth, about a satellite that has gone quiet.
const OFFICIAL = [
  "Спутник выполняет особо важное задание. Писки засекречены.",
  "Спутник пищит на частоте, недоступной капиталистическим приёмникам.",
  "Плановая профилактика. Писки будут перевыполнены позже.",
  "Спутник пролетает над братскими странами и пищит только для них.",
  "Тишина в эфире — происки западных глушилок.",
];

// A satellite with no new beep for this long is silent.
const SILENT_AFTER_MS = 3000;

const grouped = new Intl.NumberFormat("ru-RU");

function officialFor(id: string) {
  let h = 0;
  for (const c of id) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return OFFICIAL[h % OFFICIAL.length];
}

// The time on this phone, ticking four times a second, to notice silence.
function useNow() {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    const t = setInterval(() => setNow(performance.now()), 250);
    return () => clearInterval(t);
  }, []);
  return now;
}

// When this page last saw the count go up (the page's own clock, not the server's).
function useLastBeepAt(value: number | null | undefined) {
  const at = useRef(performance.now());
  const last = useRef(value);
  if (value != null && last.current != null && value > last.current) at.current = performance.now();
  last.current = value;
  return at.current;
}

// Rolls the shown number towards the target, like a mechanical counter.
function useRollingNumber(target: number | null) {
  const [shown, setShown] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    if (target == null) return;
    const start = from.current ?? target;
    if (start === target) { from.current = target; setShown(target); return; }
    const began = performance.now();
    let frame = 0;
    const step = (now: number) => {
      const t = Math.min(1, (now - began) / 800);
      const value = Math.round(start + (target - start) * (1 - Math.pow(1 - t, 3)));
      from.current = value;
      setShown(value);
      if (t < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target]);
  return shown;
}

// The station's marks (stars or hammer and sickle) scattered behind the page, placed the same way on every load.
function StarField() {
  const { mark } = useStation();
  const stars = Array.from({ length: 40 }, (_, i) => {
    const x = (i * 37.7) % 100;
    const y = (i * 61.3 + (i % 7) * 11) % 100;
    const size = 8 + ((i * 13) % 18);
    const delay = (i % 9) * 0.45;
    return <span key={i} style={{ left: `${x}%`, top: `${y}%`, fontSize: size, animationDelay: `${delay}s` }}>{mark}</span>;
  });
  return <div className="starfield" aria-hidden>{stars}</div>;
}

function SloganTicker() {
  const { mark } = useStation();
  const line = SLOGANS.map((s) => `${mark} ${s} `).join(" ");
  return (
    <div className="ticker" aria-label={SLOGANS.join(" ")}>
      <div className="ticker-track"><span>{line}</span><span aria-hidden>{line}</span></div>
    </div>
  );
}

type Row = { id: string; name?: string | null; beeps?: number | null; launched?: string | null };

const Total = observer(({ rows, complete }: { rows: readonly Row[]; complete: boolean }) => {
  // Every satellite is on the page and live, so their sum moves the moment one beeps.
  const live = complete ? rows.reduce((sum, r) => sum + (r.beeps ?? 0), 0) : null;
  const shown = useRollingNumber(live);
  const { mark } = useStation();
  return (
    <section className="total">
      <span className="total-label">{mark} Писков всего {mark}</span>
      <span className="total-value">{shown != null ? grouped.format(shown) : "—"}</span>
    </section>
  );
});

const SatelliteCard = observer(({ row, now }: { row: Row; now: number }) => {
  const lastBeepAt = useLastBeepAt(row.beeps);
  const silent = now - lastBeepAt > SILENT_AFTER_MS;
  return (
    <li className={silent ? "sat silent" : "sat"}>
      {/* Keyed by the count, so the lamp flashes again on every beep. */}
      <span key={silent ? "off" : row.beeps ?? 0} className="lamp" aria-hidden />
      <span className="year">{row.launched?.slice(0, 4)}</span>
      <span className="name">{row.name}</span>
      <span className="count">{row.beeps != null ? grouped.format(row.beeps) : "—"}</span>
      <span className="status">{silent ? officialFor(row.id) : "Пип! В эфире"}</span>
    </li>
  );
});

const Satellites = observer(({ items }: { items: readonly Row[] }) => {
  const now = useNow();
  return (
    <ol className="sats">
      {items.map((s) => <SatelliteCard key={s.id} row={s} now={now} />)}
    </ol>
  );
});

const Page = observer(() => {
  const db = useVantage<Schema>();
  // In launch order, which never changes: sorting by beeps would make the server
  // re-read the list on every beep and the cards jump when two swap places.
  const { items, loadState, error, total, totalExact } = useCollection(db.satellites.sort("launched", "asc"));
  const complete = loadState !== "loading" && totalExact && items.length === total;
  const { mark, name } = useStation();
  return (
    <main className="board">
      <header>
        <span className="star">{mark}</span>
        <div>
          <h1>Табло писков</h1>
          <p>Бюро орбитальных достижений</p>
          <p className="station">Передаёт радиостанция «{name}»</p>
        </div>
        <span className="star">{mark}</span>
      </header>

      <SloganTicker />
      <Total rows={items} complete={complete} />
      <div className="banner">План перевыполнен!</div>

      {error && <p role="alert">{error}</p>}
      {loadState === "loading" ? <p className="connecting">Слушаем эфир…</p> : <Satellites items={items} />}

      <footer>{mark} Слава спутникам Бюро! {mark}</footer>
    </main>
  );
});

export function Board() {
  return (
    <>
      <StarField />
      <Page />
    </>
  );
}
