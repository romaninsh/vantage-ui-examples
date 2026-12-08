import { Link, useNavigate } from "react-router";
import { observer, useCollection, useWindow } from "@vantage-ui/client/react";
import { ago, colorFor, initials, useDb, usePeopleNames } from "../db";
import { Top } from "../components/Top";
import { thumbSrc, useTicketImages } from "../lib/images";
import type { Members, Tickets } from "../vantage.gen";

const PAGE = 50;

/** Mockup a: each ticket with its thumbnail strip and member avatars. One images
 *  query and one members query per page; the thumbnails load from the media route. */
export const TicketList = observer(() => {
  const db = useDb();
  const navigate = useNavigate();
  const page = useWindow(db.tickets.sort("created_at", "desc"), 0, PAGE);
  const rows = page.items.filter((t): t is Tickets => t !== undefined);
  const ids = rows.map((t) => t.id);
  const images = useTicketImages(ids);
  // An empty `in` list renders `IN ()` on the server (FEEDBACK.md): -1 matches nothing.
  const members = useCollection(db.members.where({ ticket_id: ids.length ? ids.map(Number) : [-1] }));
  const names = usePeopleNames();

  return (
    <>
      <Top crumb={page.lengthExact ? `${page.length} tickets` : undefined}>
        <button className="primary" onClick={() => navigate("/new")}>New ticket</button>
      </Top>
      <main className="page">
        {page.error && <p className="error" role="alert">{page.error}</p>}
        {page.settled && rows.length === 0 && <p className="hint">No tickets yet.</p>}
        <ul className="rows">
          {rows.map((t) => (
            <Row
              key={t.id}
              ticket={t}
              names={names}
              thumbs={images.filter((i) => String(i.ticket_id) === t.id).map((i) => (i.thumb_size == null ? undefined : thumbSrc(i.id)))}
              members={members.items.filter((m) => String(m.ticket_id) === t.id)}
            />
          ))}
        </ul>
      </main>
    </>
  );
});

const Row = observer(
  ({
    ticket,
    names,
    thumbs,
    members,
  }: {
    ticket: Tickets;
    names: Map<string, string>;
    thumbs: (string | undefined)[];
    members: Members[];
  }) => {
    const reporter = names.get(String(ticket.reporter_id));
    const assignee = names.get(String(ticket.assignee_id));
    const shown = thumbs.filter(Boolean).slice(0, 3);
    const more = thumbs.length - shown.length;
    return (
      <li className="row" data-testid={`ticket-${ticket.id}`}>
        <span className="key">TCK-{ticket.id}</span>
        <Link className="main" to={`/t/${ticket.id}`}>
          <div className="title">{ticket.title}</div>
          <div className="sub">
            {reporter ?? "…"} ·{" "}
            {ticket.assignee_id == null ? "unassigned" : `assigned to ${assignee ?? "…"}`} · {ago(ticket.created_at)}
          </div>
        </Link>
        <div className="thumbs">
          {shown.map((src) => <img key={src} src={src} alt="" />)}
          {more > 0 && <span className="more">+{more}</span>}
        </div>
        <div className="avatars">
          {members.map((m) => (
            <span key={m.id} className="avatar" title={m["user.name"] ?? ""} style={{ background: colorFor(m.user_id) }}>
              {initials(m["user.name"])}
            </span>
          ))}
        </div>
      </li>
    );
  },
);
