import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Route, Routes } from "react-router";
import { createVantage } from "@vantage-ui/client";
import { VantageProvider } from "@vantage-ui/client/react";
import { schema, type Schema } from "./vantage.gen";
import { TOKEN_KEY } from "./db";
import { SignInGate } from "./SignIn";
import { TicketList } from "./pages/TicketList";
import { TicketEdit } from "./pages/TicketEdit";
import { TicketView } from "./pages/TicketView";
import "./styles.css";

// Signed out the connection is anonymous; the sign-in form stores the token here.
const db = createVantage<Schema>({ schema, token: () => sessionStorage.getItem(TOKEN_KEY) ?? undefined });

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <VantageProvider db={db}>
      <SignInGate>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<TicketList />} />
            <Route path="/new" element={<TicketEdit key="new" />} />
            <Route path="/t/:id" element={<TicketView />} />
            <Route path="/t/:id/edit" element={<TicketEdit key="edit" />} />
          </Routes>
        </BrowserRouter>
      </SignInGate>
    </VantageProvider>
  </StrictMode>,
);
