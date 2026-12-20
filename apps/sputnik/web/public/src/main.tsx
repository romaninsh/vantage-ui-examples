import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createVantage } from "@vantage-ui/client";
import { VantageProvider } from "@vantage-ui/client/react";
import { schema, type Schema } from "./vantage.gen";
import { ConnectionGate } from "./ConnectionGate";
import { Board } from "./Board";
import { loadStation, StationContext } from "./settings";
import "./board.css";

const db = createVantage<Schema>({ schema });

loadStation().then((station) => {
  document.body.dataset.station = station.key;
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <StationContext.Provider value={station}>
        <VantageProvider db={db} fallback={<ConnectionGate />}>
          <ConnectionGate>
            <Board />
          </ConnectionGate>
        </VantageProvider>
      </StationContext.Provider>
    </StrictMode>,
  );
});
