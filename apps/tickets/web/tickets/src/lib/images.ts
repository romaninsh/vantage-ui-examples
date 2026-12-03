import { useCollection } from "@vantage-ui/client/react";
import { useDb } from "../db";
import { media } from "../vantage.gen";

/** The images of these tickets the caller may see, oldest first: one `images` query,
 *  image_db's rule applied on the server. Call it inside an observer component. */
export function useTicketImages(ticketIds: string[]) {
  const db = useDb();
  // An empty `in` list renders `IN ()` on the server (FEEDBACK.md): -1 matches nothing.
  const ids = ticketIds.length ? ticketIds.map(Number) : [-1];
  return useCollection(db.images.where({ ticket_id: ids })).items;
}

/** A file's URL is the media route plus the row id. The API serves this page, so the
 *  path is relative; the browser sends the session cookie with it (`SignIn.tsx`). */
export const thumbSrc = (id: string) => media.thumbs + id;
export const imageSrc = (id: string) => media.images + id;
