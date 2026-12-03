// Image tokens in a description: `![](image:<uuid>)` (spec §17 goal 3). The server
// cleans the text on save (lib/tokens.rhai); here we only find, add and swap tokens.

const TOKEN = /!\[\]\(image:([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\)/g;

export const token = (id: string) => `![](image:${id})`;

/** The image ids the description's tokens name, in order, each once. */
export function tokenIds(text: string): string[] {
  const seen = new Set<string>();
  for (const m of text.matchAll(TOKEN)) if (m[1]) seen.add(m[1]);
  return [...seen];
}

export type Part = { kind: "text"; text: string } | { kind: "image"; id: string };

/** The description cut into text and image tokens, for the view page to render. */
export function splitTokens(text: string): Part[] {
  const parts: Part[] = [];
  let at = 0;
  for (const m of text.matchAll(TOKEN)) {
    const start = m.index ?? 0;
    if (start > at) parts.push({ kind: "text", text: text.slice(at, start) });
    if (m[1]) parts.push({ kind: "image", id: m[1] });
    at = start + m[0].length;
  }
  if (at < text.length) parts.push({ kind: "text", text: text.slice(at) });
  return parts;
}

/** The text with the token of `id` taken out (and the line it leaves blank). */
export function removeToken(text: string, id: string): string {
  const t = token(id);
  // The token with the line break before it (appendToken's), else after it, else alone.
  return text.split(`\n${t}`).join("").split(`${t}\n`).join("").split(t).join("").trimEnd();
}

/** The text with the token of `id` appended on a line of its own. */
export function appendToken(text: string, id: string): string {
  const sep = text === "" || text.endsWith("\n") ? "" : "\n";
  return `${text}${sep}${token(id)}`;
}
