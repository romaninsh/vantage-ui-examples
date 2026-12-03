import { useState } from "react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { call, colorFor, initials, useDb, useMe } from "../db";

/** Mockup e: add a user to the ticket. People narrow as you type (on the server).
 *  There is no remove button: only an admin removes members, and nobody removes
 *  themselves. */
export const ShareDialog = observer(
  ({ ticketId, reporterId, onClose }: { ticketId: string; reporterId: number | null; onClose: () => void }) => {
    const db = useDb();
    const me = useMe();
    const [query, setQuery] = useState("");
    const [picked, setPicked] = useState<{ id: string; name: string } | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [busy, setBusy] = useState(false);
    const people = useCollection(
      query.trim() === ""
        ? db.people.sort("name", "asc")
        : // `like` means "contains" (the server adds the wildcards and escapes `%`).
          db.people.where({ name: { like: query.trim() } }).sort("name", "asc"),
    );
    const members = useCollection(db.members.where({ ticket_id: Number(ticketId) }));
    const onTicket = new Set([String(reporterId), ...members.items.map((m) => String(m.user_id))]);

    async function add() {
      if (!picked) return;
      setBusy(true);
      setError(null);
      try {
        await call(db, "add_member", { ticket_id: Number(ticketId), user_id: Number(picked.id) });
        setPicked(null);
        setQuery("");
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    }

    return (
      <div className="overlay" onClick={onClose}>
        <div className="dialog" role="dialog" aria-label={`Share TCK-${ticketId}`} onClick={(e) => e.stopPropagation()}>
          <header>Share TCK-{ticketId}</header>
          <div className="content">
            <input placeholder="Add people by name" value={query} onChange={(e) => setQuery(e.target.value)} autoFocus />
            <ul className="options">
              {people.items
                .filter((p) => !onTicket.has(p.id))
                .slice(0, 5)
                .map((p) => (
                  <li
                    key={p.id}
                    className={picked?.id === p.id ? "picked" : ""}
                    onClick={() => setPicked({ id: p.id, name: p.name ?? "" })}
                  >
                    <span className="avatar" style={{ background: colorFor(p.id), marginLeft: 0, display: "inline-grid" }}>{initials(p.name)}</span>{" "}
                    {p.name} <span className="hint">{p.login}</span>
                  </li>
                ))}
            </ul>
            <label>People with access</label>
            <div data-testid="with-access">
              {members.items.map((m) => (
                <div key={m.id} className="member">
                  {m["user.name"]}
                  {String(m.user_id) === me?.id && <span className="role">(you)</span>}
                </div>
              ))}
            </div>
            {error && <p className="error" role="alert">{error}</p>}
          </div>
          <footer>
            <button onClick={onClose}>Close</button>
            <button className="primary" disabled={!picked || busy} onClick={() => void add()}>
              {picked ? `Add ${picked.name}` : "Add"}
            </button>
          </footer>
        </div>
      </div>
    );
  },
);
