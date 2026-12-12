export type ReadLine = { item: string; quantity: number; note: string; confidence: number | null };
export type Reading = {
  people: { name: string; allergies: string[]; lines: ReadLine[] }[];
  assumptions: string[];
};

type Json = Record<string, unknown>;

export function parseJson(text: string | null | undefined): Json | null {
  if (!text) return null;
  try {
    const value: unknown = JSON.parse(text);
    return value && typeof value === "object" ? (value as Json) : null;
  } catch {
    return null;
  }
}

export const list = (value: unknown): unknown[] => (Array.isArray(value) ? value : []);
export const text = (value: unknown): string => (typeof value === "string" ? value : "");

// The model wrote this JSON: nothing about its shape is taken on trust.
export function toReading(raw: unknown): Reading | null {
  if (!raw || typeof raw !== "object") return null;
  const reading = raw as Json;
  return {
    people: list(reading.people).map((p) => {
      const person = (p ?? {}) as Json;
      return {
        name: text(person.name) || "Someone",
        allergies: list(person.allergies).map(text).filter(Boolean),
        lines: list(person.lines).map((l) => {
          const line = (l ?? {}) as Json;
          return {
            item: text(line.item),
            quantity: typeof line.quantity === "number" ? line.quantity : 1,
            note: text(line.note),
            confidence: typeof line.confidence === "number" ? line.confidence : null,
          };
        }),
      };
    }),
    assumptions: list(reading.assumptions).map(text).filter(Boolean),
  };
}

export function lowestConfidence(reading: Reading | null): number | null {
  let lowest: number | null = null;
  for (const person of reading?.people ?? []) {
    for (const line of person.lines) {
      if (line.confidence !== null && (lowest === null || line.confidence < lowest)) lowest = line.confidence;
    }
  }
  return lowest;
}

/** classify_order's `sure_enough`. */
export const SURE_ENOUGH = 0.75;

export const percent = (confidence: number) => `${Math.round(confidence * 100)}%`;

export function clock(when: string | null | undefined): string {
  if (!when) return "";
  const date = new Date(when.includes("T") ? when : when.replace(" ", "T"));
  if (Number.isNaN(date.getTime())) return when;
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
