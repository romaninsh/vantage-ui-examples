import { useState } from "react";
import { Button, Group, NumberInput, Popover, Select, Stack, Text, TextInput, Textarea, Title } from "@mantine/core";
import { IconSend, IconWand } from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { call, useDb } from "../db";
import { useTask } from "../task";
import { MenuCard } from "../components/MenuCard";
import { TicketCard } from "../components/TicketCard";
import { fromInbox } from "../ticket";

const STYLES = [
  { value: "1", label: "Tidy list" },
  { value: "2", label: "Mostly tidy" },
  { value: "3", label: "Chatty" },
  { value: "4", label: "Messy" },
  { value: "5", label: "Chaos" },
];

/** The server keeps `inbox` to what this visitor's session placed. */
const MyOrders = observer(() => {
  const db = useDb();
  const { items, error } = useCollection(db.inbox.sort("received_at", "desc"));
  if (error) return <Text c="red">{error}</Text>;
  if (items.length === 0) return null;
  return (
    <section className="mine" aria-label="Your orders">
      <Title order={4} mb="sm">
        Your orders
      </Title>
      <div className="mine-row">
        {items.map((request) => (
          <TicketCard key={request.id} ticket={fromInbox(request)} />
        ))}
      </div>
    </section>
  );
});

export const Customer = observer(() => {
  const db = useDb();
  const [body, setBody] = useState("");
  const [sender, setSender] = useState("");
  const [size, setSize] = useState(4);
  const [style, setStyle] = useState("3");
  // The chaos setting of the draft in the box; null once the order is typed from scratch.
  const [drafted, setDrafted] = useState<number | null>(null);
  const [asking, setAsking] = useState(false);
  const draft = useTask();
  const place = useTask();
  const service = useCollection(db.service.all);

  const write = () =>
    draft.run(async () => {
      const chaos = Number(style);
      const made = await call<{ text: string }, "draft_order">(db, "draft_order", { size, chaos, instructions: "" });
      setBody(made.text);
      setDrafted(chaos);
      setAsking(false);
    });
  const send = () =>
    place.run(async () => {
      await call(db, "submit_request", {
        body,
        sender,
        origin: drafted === null ? "typed" : "generated",
        chaos: drafted ?? 0,
      });
      setBody("");
      setDrafted(null);
    });

  const kitchen = service.items[0];
  if (kitchen && !kitchen.open) {
    return (
      <main className="customer">
        <MyOrders />
        <section className="closed" aria-label="The kitchen is closed">
          <div className="door-sign">
            <svg viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true">
              <path d="M10 24 L50 2 L90 24" />
            </svg>
            <i aria-hidden="true" />
            <span>Sorry</span>
            <strong>We're closed</strong>
            <span>Back for dinner soon</span>
          </div>
        </section>
      </main>
    );
  }

  return (
    <main className="customer">
      <MyOrders />
      <section className="compose">
        <Title order={1}>Dinner for the team</Title>
        <Text c="dimmed" mb="lg">
          Who wants what, in your own words. A starter and a main each.
        </Text>
        <TextInput
          mb="sm"
          label="From"
          required
          value={sender}
          onChange={(e) => setSender(e.currentTarget.value)}
          placeholder="Your company or name"
        />
        <Textarea
          aria-label="Your order"
          value={body}
          onChange={(e) => {
            setBody(e.currentTarget.value);
            if (e.currentTarget.value === "") setDrafted(null);
          }}
          autosize
          minRows={9}
          maxRows={18}
          placeholder={"Peter: the chicken, no starter.\nJack: olives, then the curry. Allergic to nuts."}
          classNames={{ input: "message" }}
        />
        <Group mt="md" justify="space-between">
          <Popover opened={asking} onChange={setAsking} position="bottom-start" shadow="xl" withArrow trapFocus>
            <Popover.Target>
              <Button variant="subtle" color="gray" leftSection={<IconWand size={16} />} onClick={() => setAsking((o) => !o)}>
                Write one for me
              </Button>
            </Popover.Target>
            <Popover.Dropdown>
              <Stack gap="xs" w={200}>
                <NumberInput label="People" min={1} max={50} value={size} onChange={(v) => setSize(Number(v) || 1)} />
                <Select label="Style" data={STYLES} value={style} onChange={(v) => setStyle(v ?? "3")} allowDeselect={false} comboboxProps={{ withinPortal: false }} />
                <Button loading={draft.pending} onClick={() => void write()}>
                  Write
                </Button>
                {draft.error && (
                  <Text size="xs" c="red">
                    {draft.error}
                  </Text>
                )}
              </Stack>
            </Popover.Dropdown>
          </Popover>
          <Button
            size="md"
            rightSection={<IconSend size={16} />}
            loading={place.pending}
            disabled={body.trim() === "" || sender.trim() === ""}
            onClick={() => void send()}
          >
            Place order
          </Button>
        </Group>
        {place.error && (
          <Text c="red" mt="xs" ta="right">
            {place.error}
          </Text>
        )}
      </section>
      <MenuCard />
    </main>
  );
});
