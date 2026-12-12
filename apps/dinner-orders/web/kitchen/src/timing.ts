import { list, text } from "./reading";

export type StepKind = "queue" | "menu" | "read" | "check" | "place" | "explain" | "other";

export const STEP: Record<StepKind, { label: string; color: string }> = {
  queue: { label: "In the queue", color: "#6b6660" },
  menu: { label: "Loading the menu", color: "#4aa3a2" },
  read: { label: "Model reading", color: "#f5b71f" },
  check: { label: "Checking", color: "#5b8def" },
  place: { label: "Placing", color: "#57b26a" },
  explain: { label: "Model explaining", color: "#c77dd8" },
  other: { label: "Overhead", color: "#3d3935" },
};

export type Segment = { kind: StepKind; ms: number; tokensOut: number | null };
export type Timing = { segments: Segment[]; totalMs: number };

const at = (when: unknown): number => {
  const date = new Date(text(when).replace(" ", "T"));
  return date.getTime();
};

/** `raw` is classify_order's `{ picked_at, finished_at, steps }`. */
export function toTiming(receivedAt: string | null, raw: Record<string, unknown> | null | undefined): Timing | null {
  if (!raw) return null;
  const segments: Segment[] = [];
  const received = at(receivedAt);
  const picked = at(raw.picked_at);
  const finished = at(raw.finished_at);
  if (picked > received) segments.push({ kind: "queue", ms: picked - received, tokensOut: null });
  let worked = 0;
  for (const s of list(raw.steps)) {
    const step = (s ?? {}) as Record<string, unknown>;
    const ms = typeof step.ms === "number" ? step.ms : 0;
    const kind = text(step.step);
    worked += ms;
    segments.push({
      kind: kind in STEP ? (kind as StepKind) : "other",
      ms,
      tokensOut: typeof step.tokens_out === "number" ? step.tokens_out : null,
    });
  }
  const rest = finished - picked - worked;
  if (rest > 50) segments.push({ kind: "other", ms: rest, tokensOut: null });
  const totalMs = segments.reduce((sum, s) => sum + s.ms, 0);
  return totalMs > 0 ? { segments, totalMs } : null;
}

export const seconds = (ms: number) => (ms < 950 ? `${Math.round(ms)} ms` : ms < 60_000 ? `${(ms / 1000).toFixed(1)} s` : `${Math.floor(ms / 60_000)}m ${Math.round((ms % 60_000) / 1000)}s`);
