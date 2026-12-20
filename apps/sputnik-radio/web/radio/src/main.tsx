import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createVantage } from "@vantage-ui/client";
import { VantageProvider } from "@vantage-ui/client/react";
import { schema, type Schema } from "./vantage.gen";
import { ConnectionGate } from "./ConnectionGate";
import { Board } from "./Board";
import { loadSettings } from "./settings";
import "./style.css";

const db = createVantage<Schema>({ schema });

const SLOGANS = [
  "Слава советской науке!",
  "Первый в мире искусственный спутник Земли",
  "Слушай орбиту, товарищ!",
  "Вперёд, к звёздам!",
  "Бип-бип — голос Родины с орбиты",
];

function Ticker() {
  const line = SLOGANS.map((s) => `★ ${s} `).join("");
  return (
    <div className="ticker" aria-label={SLOGANS.join(". ")}>
      {/* two copies side by side so the loop has no gap */}
      <div className="ticker-track" aria-hidden="true">
        <span>{line}</span>
        <span>{line}</span>
      </div>
    </div>
  );
}

function render(station: string) {
  document.title = `Станция ${station} · Радио Спутник`;
  createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <VantageProvider db={db} fallback={<ConnectionGate />}>
      <Ticker />
      <main>
        <header>
          <div className="station">Станция {station}</div>
          <div className="star-big" aria-hidden="true">★</div>
          <h1>Радио Спутник</h1>
          <p className="subtitle">Писки с орбиты — в прямом эфире</p>
        </header>
        <ConnectionGate>
          <Board />
        </ConnectionGate>
        <footer>★ Бюро орбитальных достижений ★</footer>
      </main>
    </VantageProvider>
  </StrictMode>,
  );
}

loadSettings().then((settings) => render(settings.station?.trim() || "Москва"));
