import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router";
import { MantineProvider } from "@mantine/core";
import { createVantage } from "@vantage-ui/client";
import { VantageProvider } from "@vantage-ui/client/react";
import "@mantine/core/styles.css";
import "@fontsource/barlow-condensed/500.css";
import "@fontsource/barlow-condensed/600.css";
import "@fontsource/ibm-plex-sans/400.css";
import "@fontsource/ibm-plex-sans/600.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/600.css";
import "./styles.css";
import { schema, type Schema } from "./vantage.gen";
import { theme } from "./theme";
import { ConnectionGate } from "./ConnectionGate";
import { Customer } from "./pages/Customer";
import { Desk } from "./pages/Desk";

const db = createVantage<Schema>({ schema });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MantineProvider theme={theme} forceColorScheme="dark">
      <VantageProvider db={db} fallback={<ConnectionGate />}>
        <ConnectionGate>
          <BrowserRouter>
            <header className="top">
              <span className="brand">
                <b>Pass</b> dinner orders
              </span>
              <nav>
                <NavLink to="/" end>
                  Order
                </NavLink>
                <NavLink to="/desk">Kitchen</NavLink>
              </nav>
            </header>
            <Routes>
              <Route path="/" element={<Customer />} />
              <Route path="/desk" element={<Desk />} />
            </Routes>
          </BrowserRouter>
        </ConnectionGate>
      </VantageProvider>
    </MantineProvider>
  </StrictMode>,
);
