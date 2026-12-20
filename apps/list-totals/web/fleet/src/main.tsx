import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createVantage } from "@vantage-ui/client";
import { VantageProvider } from "@vantage-ui/client/react";
import { schema, type Schema } from "./vantage.gen";
import { ConnectionGate } from "./ConnectionGate";
import { FuelList } from "./FuelList";

// The person's token arrives once as ?token=… and is kept for the tab.
const fromUrl = new URLSearchParams(location.search).get("token");
if (fromUrl) sessionStorage.setItem("vantage.token", fromUrl);

const db = createVantage<Schema>({
  schema,
  token: () => sessionStorage.getItem("vantage.token") ?? undefined,
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <VantageProvider db={db} fallback={<ConnectionGate />}>
      <ConnectionGate>
        <FuelList />
      </ConnectionGate>
    </VantageProvider>
  </StrictMode>,
);
