import { useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { useNavigate, useParams } from "react-router";
import { observer, useCollection, useRecord } from "@vantage-ui/client/react";
import { call, useDb, type Db } from "../db";
import { Top } from "../components/Top";
import { thumbSrc, useTicketImages } from "../lib/images";
import { appendToken, removeToken, tokenIds } from "../lib/tokens";
import { putFile } from "../lib/upload";

/** One image in the editor: an image already attached to the ticket, or a draft this
 *  editor is uploading. */
type Item = {
  key: string;
  name: string;
  /** The draft's id once start_upload made it; an attached image's id. */
  id?: string;
  attached?: boolean;
  phase: "uploading" | "confirming" | "thumbnail" | "ready" | "failed";
  progress: number;
  /** It has a thumbnail, shown from the media route by id. A draft's is its
   *  uploader's alone until the ticket is saved; then it follows the ticket. */
  thumb?: boolean;
  error?: string;
  abort?: () => void;
};

const CONFLICT = "saved by someone else";

/** A card's one-line reason; the full text is in its tooltip. */
function shortError(error: string | undefined): string {
  if (!error) return "failed";
  if (/render_thumbnail|magick/i.test(error)) return "thumbnail failed";
  return error.length > 60 ? `${error.slice(0, 57)}…` : error;
}

/** Mockups b and d: title, assignee and a description with a drop zone. Each image
 *  goes start_upload → PUT with progress → confirm_upload → make_thumbnail, and its
 *  draft is followed by id for its live state. Save stays off until every image is
 *  ready; a save from a stale epoch shows the conflict banner and writes nothing. */
export const TicketEdit = observer(() => {
  const { id } = useParams();
  const db = useDb();
  const navigate = useNavigate();
  // A new ticket has no record; it follows id "0", which no ticket has.
  const ref = useMemo(() => db.tickets.ref(id ?? "0"), [db, id]);
  const record = useRecord(ref);
  const ticket = id ? record.value : undefined;

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [assignee, setAssignee] = useState<string>("");
  const [epoch, setEpoch] = useState<number | null>(id ? null : 0);
  const [items, setItems] = useState<Item[]>([]);
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [reloads, setReloads] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);

  const attached = useTicketImages(id ? [id] : []);
  // The rows as a value: the effect below runs when they change, not on every render.
  const attachedKey = attached.map((a) => `${a.id}:${a.thumb_size ?? ""}`).join(",");

  // Load the ticket once (and again on "Reload ticket"): the epoch is the one this
  // editor starts from, not the live one.
  useEffect(() => {
    if (!ticket || epoch !== null) return;
    setTitle(ticket.title ?? "");
    setDescription(ticket.description ?? "");
    setAssignee(ticket.assignee_id != null ? String(ticket.assignee_id) : "");
    setEpoch(ticket.epoch ?? 0);
  }, [ticket, epoch]);

  // The images the saved description already names (again after "Reload ticket").
  useEffect(() => {
    if (!id) return;
    setItems((cur) => [
      ...attached.map<Item>((a) => ({
        key: a.id, id: a.id, name: a.name ?? "", attached: true, phase: "ready", progress: 1, thumb: a.thumb_size != null,
      })),
      ...cur.filter((i) => !i.attached),
    ]);
    // `attachedKey` stands for `attached`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, attachedKey, reloads]);

  const patch = (key: string, p: Partial<Item>) =>
    setItems((cur) => cur.map((i) => (i.key === key ? { ...i, ...p } : i)));

  async function upload(file: File) {
    const key = `${Date.now()}-${Math.random()}`;
    setItems((cur) => [...cur, { key, name: file.name, phase: "uploading", progress: 0 }]);
    let draftId: string | undefined;
    try {
      const start = await call<{ id: string; put_url: string; headers: Record<string, string> }>(db, "start_upload", {
        name: file.name, content_type: file.type || "application/octet-stream", size: file.size,
      });
      draftId = start.id;
      patch(key, { id: draftId });
      // A functional update: several uploads can finish start_upload in one tick.
      const tokenId = draftId;
      setDescription((d) => appendToken(d, tokenId));
      const put = putFile(start.put_url, file, start.headers, (f) => patch(key, { progress: f }));
      patch(key, { abort: put.abort });
      await put.done;
      patch(key, { phase: "confirming", progress: 1, abort: undefined });
      await call(db, "confirm_upload", { id: draftId });
      patch(key, { phase: "thumbnail" });
      const thumb = await call<{ state: string; error?: string }>(db, "make_thumbnail", { id: draftId });
      if (thumb.state === "ready") patch(key, { phase: "ready", thumb: true });
      else patch(key, { phase: "failed", error: thumb.error ?? "thumbnail failed" });
    } catch (e) {
      patch(key, { phase: "failed", error: (e as Error).message, abort: undefined });
    }
  }

  async function remove(item: Item) {
    item.abort?.();
    setItems((cur) => cur.filter((i) => i.key !== item.key));
    if (item.id) setDescription((d) => removeToken(d, item.id!));
    // A draft goes now; an attached image goes when the ticket is saved without it.
    if (item.id && !item.attached) await call(db, "delete_draft", { id: item.id }).catch(() => undefined);
  }

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    for (const f of Array.from(e.dataTransfer.files)) void upload(f);
  };

  // Only images the description still names count.
  const named = new Set(tokenIds(description));
  const live = items.filter((i) => !i.id || named.has(i.id) || !i.attached);
  const waiting = live.filter((i) => i.phase !== "ready" && i.phase !== "failed").length;
  const failed = live.filter((i) => i.phase === "failed").length;
  const canSave = !saving && title.trim() !== "" && epoch !== null && waiting === 0 && failed === 0;

  async function save() {
    if (epoch === null) return;
    setSaving(true);
    setError(null);
    try {
      const r = await call<{ id: number }>(db, "save_ticket", {
        id: id ? Number(id) : undefined,
        title,
        description,
        assignee_id: assignee ? Number(assignee) : undefined,
        epoch,
      });
      navigate(`/t/${r.id}`);
    } catch (e) {
      const message = (e as Error).message;
      if (message.includes(CONFLICT)) setConflict(true);
      else setError(message);
    } finally {
      setSaving(false);
    }
  }

  function reload() {
    // Their version, plus this editor's drafts so nothing uploaded is lost.
    const drafts = items.filter((i) => i.id && !i.attached).map((i) => i.id!);
    setItems((cur) => cur.filter((i) => !i.attached));
    setEpoch(null);
    setConflict(false);
    setReloads((n) => n + 1);
    setTimeout(() => setDescription((d) => drafts.reduce((t, did) => (t.includes(did) ? t : appendToken(t, did)), d)));
  }

  if (id && record.status === "missing") return <p className="page">No such ticket.</p>;

  return (
    <>
      <Top crumb={id ? `/ TCK-${id} / Edit` : "/ New ticket"} />
      <main className="page">
        {conflict && (
          <div className="banner" role="alert" data-testid="conflict">
            <strong>Changes were saved by someone else.</strong>
            <span>Your text and images are still here; reload to see theirs, then apply your changes again.</span>
            <span className="spacer" />
            <button onClick={reload}>Reload ticket</button>
          </div>
        )}
        <div className="edit">
          <div>
            <label htmlFor="title">Title</label>
            <input id="title" value={title} onChange={(e) => setTitle(e.target.value)} />
            <label htmlFor="description">Description</label>
            <div className="desc" onDragOver={(e) => e.preventDefault()} onDrop={onDrop}>
              <textarea id="description" value={description} onChange={(e) => setDescription(e.target.value)} />
              <div className="cards">
                {live.map((i) => (
                  <Card key={i.key} item={i} db={db} onRemove={() => void remove(i)} onLive={(p) => patch(i.key, p)} />
                ))}
              </div>
              <div className="drop" onClick={() => fileInput.current?.click()}>Drop images here, or click to pick</div>
              <input
                ref={fileInput}
                data-testid="file-input"
                type="file"
                multiple
                hidden
                onChange={(e) => {
                  for (const f of Array.from(e.target.files ?? [])) void upload(f);
                  e.target.value = "";
                }}
              />
            </div>
          </div>
          <aside>
            <Assignee value={assignee} onChange={setAssignee} />
            <div className="actions">
              <button onClick={() => navigate(id ? `/t/${id}` : "/")}>Cancel</button>
              <button className="primary" disabled={!canSave} onClick={() => void save()}>Save</button>
            </div>
            <p className="hint" data-testid="save-hint">
              {waiting > 0 && `Waiting for ${waiting} image${waiting > 1 ? "s" : ""}. `}
              {failed > 0 && `Remove the failed image${failed > 1 ? "s" : ""} to save.`}
            </p>
            {error && <p className="error" role="alert">{error}</p>}
          </aside>
        </div>
      </main>
    </>
  );
});

/** One image card. A draft past its upload is followed by id through the `drafts`
 *  entity, so its state shows live whoever made the thumbnail. */
const Card = observer(
  ({ item, db, onRemove, onLive }: { item: Item; db: Db; onRemove: () => void; onLive: (p: Partial<Item>) => void }) => {
    const follow = !!item.id && !item.attached && (item.phase === "thumbnail" || item.phase === "confirming");
    const label =
      item.phase === "uploading" ? `uploading ${Math.round(item.progress * 100)}%`
      : item.phase === "confirming" ? "checking"
      : item.phase === "thumbnail" ? "making thumbnail"
      : item.phase;
    const pill = item.phase === "ready" ? "ready" : item.phase === "failed" ? "failed" : "busy";
    return (
      <div className="card" data-testid="image-card" data-state={item.phase}>
        {follow && <FollowDraft db={db} id={item.id!} onLive={onLive} />}
        <div className={`pic ${item.phase === "failed" ? "failed" : ""}`}>
          {item.thumb && item.id ? (
            <img src={thumbSrc(item.id)} alt={item.name} />
          ) : item.phase === "failed" ? (
            <span title={item.error}>{shortError(item.error)}</span>
          ) : (
            <span>{item.name}</span>
          )}
          {item.phase === "uploading" && <span className="bar" style={{ width: `${item.progress * 100}%` }} />}
        </div>
        <div className="foot">
          <span className={`pill ${pill}`}>{label}</span>
          <button className="link" onClick={onRemove}>{item.phase === "uploading" ? "Cancel" : "Remove"}</button>
        </div>
      </div>
    );
  },
);

/** Follows one draft by id (the `drafts` entity) while its thumbnail is being made,
 *  so the card turns ready or failed whoever made the thumbnail. */
const FollowDraft = observer(
  ({ db, id, onLive }: { db: Db; id: string; onLive: (p: Partial<Item>) => void }) => {
    const ref = useMemo(() => db.drafts.ref(id), [db, id]);
    const draft = useRecord(ref).value;
    const state = draft?.state;
    useEffect(() => {
      if (state === "failed") onLive({ phase: "failed", error: draft?.error ?? "thumbnail failed" });
      if (state === "ready") onLive({ phase: "ready", thumb: true });
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [state]);
    return null;
  },
);

const Assignee = observer(({ value, onChange }: { value: string; onChange: (v: string) => void }) => {
  const db = useDb();
  const people = useCollection(db.people.sort("name", "asc"));
  return (
    <>
      <label htmlFor="assignee">Assignee</label>
      <select id="assignee" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Unassigned</option>
        {people.items.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </>
  );
});
