import { useEffect, useState } from "react";
import { call, type Db } from "../db";
import { sameOrigin } from "./upload";

export type TicketImage = { ticket_id: number; id: string; url?: string; thumb_url?: string };

/** The attached images of `ids`, in one ticket_images call (ADR 0022: URLs come from
 *  actions). `full` adds each original's URL (the ticket page); without it only
 *  thumbnails are signed (the list), which halves the server's per-URL reads. A ticket
 *  the caller can't read gives nothing. URLs are kept as same-origin paths. */
export function useTicketImages(db: Db, ids: string[], full: boolean, refresh = 0) {
  const key = ids.join(",");
  const [images, setImages] = useState<TicketImage[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (ids.length === 0) {
      setImages([]);
      return;
    }
    let live = true;
    call<{ images: Array<Record<string, unknown>> }>(db, "ticket_images", { ids, full })
      .then((r) => {
        if (!live) return;
        setImages(
          r.images.map((i) => ({
            ticket_id: Number(i.ticket_id),
            id: String(i.id),
            url: sameOrigin(i.url as string | null),
            thumb_url: sameOrigin(i.thumb_url as string | null),
          })),
        );
        setError(null);
      })
      .catch((e: Error) => live && setError(e.message));
    return () => {
      live = false;
    };
    // `key` stands for `ids`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [db, key, full, refresh]);
  return { images, error };
}
