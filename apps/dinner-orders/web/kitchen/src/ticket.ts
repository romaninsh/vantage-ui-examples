import type { Inbox, Letters, Placed, Waiting } from "./vantage.gen";
import { list, lowestConfidence, parseJson, text, toReading, type Reading } from "./reading";
import { toTiming, type Timing } from "./timing";

export type Status = "waiting" | "reading" | "retrying" | "placed" | "person" | "served" | "closed";

export const STATUS: Record<Status, { label: string; color: string }> = {
  waiting: { label: "Waiting", color: "gray" },
  reading: { label: "Reading", color: "blue" },
  retrying: { label: "Retrying", color: "blue" },
  placed: { label: "Placed", color: "green" },
  person: { label: "Needs a person", color: "red" },
  served: { label: "Served", color: "gray" },
  closed: { label: "Closed", color: "gray" },
};

export const REASON: Record<string, string> = {
  review: "Check",
  rule: "Kitchen rule",
  invalid: "Unreadable",
  attempts: "Failed",
};

export type Problem = { reason: string; message: string; findings: string[] };

/** One request as a card shows it, whichever table it was read from. */
export type Ticket = {
  id: string;
  sender: string;
  body: string;
  receivedAt: string | null;
  status: Status;
  origin: string | null;
  chaos: number | null;
  confidence: number | null;
  reading: Reading | null;
  orderId: string | null;
  problem: Problem | null;
  usage: { tokensIn: number; tokensOut: number; cost: number } | null;
  timing: Timing | null;
};

const usageOf = (row: { tokens_in: number | null; tokens_out: number | null; cost: number | null }) =>
  (row.tokens_in ?? 0) > 0 ? { tokensIn: row.tokens_in ?? 0, tokensOut: row.tokens_out ?? 0, cost: row.cost ?? 0 } : null;

function problemOf(letter: Letters): Problem {
  const details = parseJson(letter.details);
  return {
    reason: letter.reason ?? "",
    message: text(details?.message),
    findings: list(details?.problems).map(text).filter(Boolean),
  };
}

export function fromWaiting(row: Waiting): Ticket {
  return {
    id: row.id,
    sender: row.sender ?? "",
    body: row.body ?? "",
    receivedAt: row.received_at,
    status: (row.attempts ?? 0) > 0 ? "retrying" : row.picked_at ? "reading" : "waiting",
    origin: row.origin,
    chaos: row.chaos,
    confidence: null,
    reading: null,
    orderId: null,
    problem: null,
    usage: usageOf(row),
    timing: null,
  };
}

export function fromPlaced(row: Placed): Ticket {
  return {
    id: row.id,
    sender: row.sender ?? "",
    body: row.body ?? "",
    receivedAt: row.received_at,
    status: "placed",
    origin: row.origin,
    chaos: row.chaos,
    confidence: row.confidence,
    reading: null,
    orderId: row.order_id,
    problem: null,
    usage: usageOf(row),
    timing: toTiming(row.received_at, parseJson(row.timing)),
  };
}

/** A dead letter carries the request as it came (`payload`) and what was read (`details`). */
export function fromLetter(letter: Letters): Ticket {
  const request = parseJson(letter.payload) ?? {};
  const details = parseJson(letter.details);
  const reading = toReading(details?.reading);
  return {
    id: letter.id,
    sender: text(request.sender),
    body: text(request.body),
    receivedAt: text(request.received_at) || null,
    status: "person",
    origin: text(request.origin) || null,
    chaos: typeof request.chaos === "number" ? request.chaos : null,
    confidence: lowestConfidence(reading),
    reading,
    orderId: null,
    problem: problemOf(letter),
    usage: usageOf(letter),
    timing: toTiming(text(request.received_at) || null, details?.timing as Record<string, unknown> | undefined),
  };
}

export function fromInbox(row: Inbox): Ticket {
  const problem = parseJson(row.problem);
  const placed = row.state === "placed";
  const status: Status = row.archived_at
    ? placed
      ? "served"
      : "closed"
    : placed
      ? "placed"
      : row.dead_at
        ? "person"
        : (row.attempts ?? 0) > 0
          ? "retrying"
          : row.picked_at
            ? "reading"
            : "waiting";
  return {
    id: row.id,
    sender: row.sender ?? "",
    body: row.body ?? "",
    receivedAt: row.received_at,
    status,
    origin: null,
    chaos: null,
    confidence: status === "waiting" || status === "reading" ? null : row.confidence,
    reading: placed ? null : toReading(parseJson(row.reading)),
    orderId: placed ? row.order_id : null,
    problem:
      status === "person" && problem
        ? { reason: text(problem.reason), message: text(problem.message), findings: list(problem.problems).map(text).filter(Boolean) }
        : null,
    usage: null,
    timing: status === "waiting" || status === "reading" || status === "retrying" ? null : toTiming(row.received_at, parseJson(row.timing)),
  };
}
