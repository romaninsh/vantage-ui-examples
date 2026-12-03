import { useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { observer, useCollection, useRecord } from "@vantage-ui/client/react";
import { ago, colorFor, initials, useDb, usePeopleNames } from "../db";
import { Top } from "../components/Top";
import { ShareDialog } from "../components/ShareDialog";
import { useTicketImages } from "../lib/images";
import { splitTokens } from "../lib/tokens";

/** Mockup c: the description with each token swapped for its full-size image (one
 *  ticket_images call with `full`), and the members. */
export const TicketView = observer(() => {
  const { id = "" } = useParams();
  const db = useDb();
  const navigate = useNavigate();
  const ref = useMemo(() => db.tickets.ref(id), [db, id]);
  const { value: ticket, status, error } = useRecord(ref);
  const { images } = useTicketImages(db, [id], true, ticket?.epoch ?? 0);
  const members = useCollection(db.members.where({ ticket_id: Number(id) }));
  const names = usePeopleNames();
  const [sharing, setSharing] = useState(false);

  if (status === "missing") return <><Top crumb={`/ TCK-${id}`} /><p className="page">No such ticket, or it isn't shared with you.</p></>;
  if (status === "error") return <p className="page error" role="alert">{error}</p>;
  if (!ticket) return <><Top crumb={`/ TCK-${id}`} /><p className="page">Loading…</p></>;

  const urls = new Map(images.map((i) => [i.id, i.url]));
  const reporterId = String(ticket.reporter_id);
  const reporter = { id: reporterId, name: names.get(reporterId) };
  const assignee = { id: String(ticket.assignee_id) };

  return (
    <>
      <Top crumb={`/ TCK-${id}`}>
        <button onClick={() => setSharing(true)}>Share</button>
        <button onClick={() => navigate(`/t/${id}/edit`)}>Edit</button>
      </Top>
      <main className="page view">
        <article>
          <h2>{ticket.title}</h2>
          <div className="meta">Reported by {reporter.name ?? "…"} · {ago(ticket.created_at)} · epoch {ticket.epoch}</div>
          <div className="body" data-testid="ticket-body">
            {splitTokens(ticket.description ?? "").map((p, n) =>
              p.kind === "text" ? <span key={n}>{p.text}</span>
              : urls.get(p.id) ? <img key={n} src={urls.get(p.id)} alt="" data-image={p.id} />
              : <span key={n} className="hint">[image]</span>,
            )}
          </div>
        </article>
        <aside className="box">
          <h3>Members</h3>
          <Member name={reporter.name} id={reporter.id} role="reporter" />
          {members.items.map((m) => (
            <Member key={m.id} name={m["user.name"]} id={String(m.user_id)} role={String(m.user_id) === assignee.id ? "assignee" : undefined} />
          ))}
          <div className="actions"><button onClick={() => setSharing(true)}>+ Add people</button></div>
        </aside>
      </main>
      {sharing && <ShareDialog ticketId={id} reporterId={ticket.reporter_id} onClose={() => setSharing(false)} />}
    </>
  );
});

function Member({ name, id, role }: { name: string | null | undefined; id: string; role?: string }) {
  return (
    <div className="member" data-testid="member">
      <span className="avatar" style={{ background: colorFor(id), marginLeft: 0 }}>{initials(name)}</span>
      <span>{name}</span>
      {role && <span className="role">{role}</span>}
    </div>
  );
}
