import type { ReactNode } from "react";
import { Link } from "react-router";
import { useMe } from "../db";

export function Top({ crumb, children }: { crumb?: ReactNode; children?: ReactNode }) {
  const me = useMe();
  return (
    <header className="top">
      <Link to="/"><h1>Tickets</h1></Link>
      {crumb && <span className="crumb">{crumb}</span>}
      <span className="spacer" />
      {children}
      <span className="me" data-testid="me">{me?.name}</span>
    </header>
  );
}
