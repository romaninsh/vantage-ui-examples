import type { ReactNode } from "react";
import {
  ActionIcon,
  Badge,
  Group,
  HoverCard,
  List,
  Loader,
  Paper,
  Popover,
  RingProgress,
  ScrollArea,
  Stack,
  Text,
  ThemeIcon,
  Tooltip,
} from "@mantine/core";
import {
  IconAlertTriangle,
  IconCoin,
  IconInfoCircle,
  IconKeyboard,
  IconMessage2,
  IconWand,
} from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { useDb, useDishNames } from "../db";
import { SURE_ENOUGH, clock, percent, type Reading } from "../reading";
import { REASON, STATUS, type Ticket } from "../ticket";
import { Timeline } from "./Timeline";

const Sure = ({ confidence }: { confidence: number }) => (
  <Tooltip label={`${percent(confidence)} sure of its least certain line`}>
    <RingProgress
      size={22}
      thickness={3}
      roundCaps
      rootColor="dark.5"
      sections={[{ value: confidence * 100, color: confidence < SURE_ENOUGH ? "red.5" : "green.5" }]}
      aria-label={`${percent(confidence)} sure`}
    />
  </Tooltip>
);

const Origin = ({ origin, chaos }: { origin: string; chaos: number | null }) =>
  origin === "generated" ? (
    <Tooltip label={`Generated, chaos ${chaos ?? "?"} of 5`}>
      <ThemeIcon variant="transparent" color="saffron" size="sm" aria-label="Generated">
        <IconWand size={16} />
      </ThemeIcon>
    </Tooltip>
  ) : (
    <Tooltip label="Typed by the customer">
      <ThemeIcon variant="transparent" color="dark.2" size="sm" aria-label="Typed">
        <IconKeyboard size={16} />
      </ThemeIcon>
    </Tooltip>
  );

const Usage = ({ usage }: { usage: NonNullable<Ticket["usage"]> }) => (
  <Tooltip
    label={`${usage.tokensIn.toLocaleString()} tokens in, ${usage.tokensOut.toLocaleString()} out, $${usage.cost.toFixed(4)}`}
  >
    <ThemeIcon variant="transparent" color="dark.2" size="sm" aria-label="Model usage">
      <IconCoin size={16} />
    </ThemeIcon>
  </Tooltip>
);

const Message = ({ body }: { body: string }) => (
  <Popover width={420} position="bottom-end" shadow="xl" withArrow>
    <Popover.Target>
      <Tooltip label="The message as it came">
        <ActionIcon variant="subtle" color="dark.2" size="sm" aria-label="Show the message">
          <IconMessage2 size={16} />
        </ActionIcon>
      </Tooltip>
    </Popover.Target>
    <Popover.Dropdown>
      <ScrollArea.Autosize mah={320}>
        <Text className="message">{body}</Text>
      </ScrollArea.Autosize>
    </Popover.Dropdown>
  </Popover>
);

type Person = { name: string; allergies: string[]; lines: { key: string; quantity: number; dish: string; note: string; doubt: number | null }[] };

const People = ({ people }: { people: Person[] }) => (
  <Stack gap={6}>
    {people.map((person, i) => (
      <div key={i} className="person">
        <Group gap={6} wrap="nowrap">
          <Text className="person-name">{person.name}</Text>
          {person.allergies.length > 0 && (
            <Tooltip label={`Allergic to ${person.allergies.join(", ")}`}>
              <IconAlertTriangle size={14} className="allergy" aria-label={`Allergic to ${person.allergies.join(", ")}`} />
            </Tooltip>
          )}
        </Group>
        {person.lines.length === 0 ? (
          <Text size="sm" c="dimmed">
            Nothing ordered
          </Text>
        ) : (
          person.lines.map((line) => (
            <Group key={line.key} gap={8} wrap="nowrap" align="baseline" className="line">
              <Text className="qty">{line.quantity}×</Text>
              <Text size="sm" style={{ flex: 1 }}>
                {line.dish}
                {line.note && (
                  <Text span c="dimmed" fs="italic">
                    {" "}
                    {line.note}
                  </Text>
                )}
              </Text>
              {line.doubt !== null && (
                <Tooltip label={`Only ${percent(line.doubt)} sure`}>
                  <span className="doubt" aria-label={`Only ${percent(line.doubt)} sure`} />
                </Tooltip>
              )}
            </Group>
          ))
        )}
      </div>
    ))}
  </Stack>
);

const Read = observer(({ reading }: { reading: Reading }) => {
  const names = useDishNames();
  if (reading.people.length === 0) return null;
  return (
    <People
      people={reading.people.map((person) => ({
        name: person.name,
        allergies: person.allergies,
        lines: person.lines.map((line, i) => ({
          key: String(i),
          quantity: line.quantity,
          dish: names.get(line.item) ?? (line.item || "Not on the menu"),
          note: line.note,
          doubt: line.confidence !== null && line.confidence < SURE_ENOUGH ? line.confidence : null,
        })),
      }))}
    />
  );
});

const Order = observer(({ orderId }: { orderId: string }) => {
  const db = useDb();
  const { items, error } = useCollection(db.lines.where({ order_id: orderId }));
  if (error) return <Text c="red">{error}</Text>;
  const people = new Map<string, Person>();
  for (const line of items) {
    const name = line.person ?? "Someone";
    const person = people.get(name) ?? { name, allergies: [], lines: [] };
    person.lines.push({
      key: line.id,
      quantity: line.quantity ?? 1,
      dish: line.item.value?.name ?? "…",
      note: line.note ?? "",
      doubt: null,
    });
    people.set(name, person);
  }
  return <People people={[...people.values()]} />;
});

const Findings = ({ findings, guesses }: { findings: string[]; guesses: string[] }) => (
  <HoverCard width={380} shadow="xl" position="bottom-end" withArrow>
    <HoverCard.Target>
      <ActionIcon variant="transparent" color="red.4" size="sm" aria-label="What the checks found">
        <IconInfoCircle size={16} />
      </ActionIcon>
    </HoverCard.Target>
    <HoverCard.Dropdown>
      <List size="xs" spacing={4}>
        {[...findings, ...guesses.filter((g) => !findings.some((f) => f.includes(g)))].map((finding, i) => (
          <List.Item key={i}>{finding}</List.Item>
        ))}
      </List>
    </HoverCard.Dropdown>
  </HoverCard>
);

/** `desk` adds what only the kitchen sees: where the order came from and what reading it cost. */
export const TicketCard = observer(({ ticket, desk, actions, order }: { ticket: Ticket; desk?: boolean; actions?: ReactNode; order?: ReactNode }) => {
  const status = STATUS[ticket.status];
  const { reading, problem } = ticket;
  const busy = ticket.status === "reading" || ticket.status === "retrying";
  const details = [...(problem?.findings ?? []), ...(reading?.assumptions ?? [])];
  return (
    <Paper className={`ticket ticket-${ticket.status}`} p="md" radius="md">
      <Group justify="space-between" wrap="nowrap" align="flex-start" gap="xs">
        <div style={{ minWidth: 0 }}>
          <Text className="sender" truncate>
            {ticket.sender}
          </Text>
          <Group gap={8} mt={2}>
            {(!desk || busy) && (
              <Badge color={status.color} variant={ticket.status === "waiting" ? "outline" : "light"} size="sm" radius="sm">
                {status.label}
              </Badge>
            )}
            {busy && <Loader size={12} type="dots" color="blue" />}
            <Text size="xs" c="dimmed" ff="monospace">
              {clock(ticket.receivedAt)}
            </Text>
          </Group>
        </div>
        <Group gap={4} wrap="nowrap">
          {desk && ticket.origin && <Origin origin={ticket.origin} chaos={ticket.chaos} />}
          {ticket.confidence !== null && <Sure confidence={ticket.confidence} />}
          {desk && ticket.usage && <Usage usage={ticket.usage} />}
          <Message body={ticket.body} />
        </Group>
      </Group>

      {problem && (
        <Group className="problem" gap="xs" wrap="nowrap" align="flex-start" mt="sm">
          <Text size="sm" style={{ flex: 1 }}>
            <Text span fw={600} tt="uppercase" size="xs" className="reason">
              {REASON[problem.reason] ?? problem.reason}
            </Text>{" "}
            {problem.message || problem.findings[0] || "No explanation was recorded."}
          </Text>
          {desk && details.length > 0 && <Findings findings={problem.findings} guesses={reading?.assumptions ?? []} />}
        </Group>
      )}

      {(ticket.orderId || reading) && (
        <div className="order">
          {order ?? (ticket.orderId ? <Order orderId={ticket.orderId} /> : reading && <Read reading={reading} />)}
        </div>
      )}

      {!ticket.orderId && !reading && (
        <Text className="message excerpt" lineClamp={4} mt="sm">
          {ticket.body}
        </Text>
      )}

      {ticket.timing && <Timeline timing={ticket.timing} />}

      {actions && (
        <Group justify="flex-end" mt="sm" gap="xs">
          {actions}
        </Group>
      )}
    </Paper>
  );
});
