import type { ReactNode } from "react";
import { Link } from "react-router";
import { signOut, useDb, useMe } from "../db";

export function Top({ crumb, children }: { crumb?: ReactNode; children?: ReactNode }) {
  const db = useDb();
  const me = useMe();
  return (
    <header className="top">
      <Link to="/"><h1>Tickets</h1></Link>
      {crumb && <span className="crumb">{crumb}</span>}
      <span className="spacer" />
      {children}
      <span className="me" data-testid="me">{me?.name}</span>
      <button className="link" onClick={() => void signOut(db)}>Sign out</button>
    </header>
  );
}
