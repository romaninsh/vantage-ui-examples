import { useState } from "react";
import { Badge, Button, Group, Switch, Tabs, Text } from "@mantine/core";
import { IconCheck, IconChecks, IconX } from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { call, useDb } from "../db";
import { useTask } from "../task";
import { Resolve } from "../components/Resolve";
import { Stock } from "../components/Stock";
import { TicketCard } from "../components/TicketCard";
import { fromLetter, fromPlaced, fromWaiting } from "../ticket";
import type { Letters, Placed } from "../vantage.gen";

type RowAction = () => Promise<{ ok: true } | { ok: false; error: { message: string } }>;

const Act = ({ label, icon, color, action }: { label: string; icon: React.ReactNode; color: string; action: RowAction }) => {
  const task = useTask();
  const run = () =>
    task.run(async () => {
      const result = await action();
      if (!result.ok) throw new Error(result.error.message);
    });
  return (
    <>
      {task.error && (
        <Text size="xs" c="red">
          {task.error}
        </Text>
      )}
      <Button size="compact-sm" variant="light" color={color} leftSection={icon} loading={task.pending} onClick={() => void run()}>
        {label}
      </Button>
    </>
  );
};

const Served = observer(({ row }: { row: Placed }) => (
  <Act label="Served" icon={<IconCheck size={14} />} color="green" action={() => row.serve_order()} />
));

const Dismiss = observer(({ row }: { row: Letters }) => (
  <Act label="Dismiss" icon={<IconX size={14} />} color="gray" action={() => row.dismiss_letter()} />
));

const Empty = ({ children }: { children: string }) => (
  <Text c="dimmed" py="xl" ta="center">
    {children}
  </Text>
);

export const Desk = observer(() => {
  const db = useDb();
  const [tab, setTab] = useState<string | null>("waiting");
  const clear = useTask();
  // Open collections, not counts: the classifier moves requests between the
  // queues from the server, and only an open collection is kept current.
  const waiting = useCollection(db.waiting.sort("received_at", "asc"));
  const letters = useCollection(db.letters.sort("failed_at", "desc"));
  const placed = useCollection(db.placed.sort("received_at", "desc"));
  const service = useCollection(db.service.all);
  const kitchen = service.items[0];
  const open = !kitchen || Boolean(kitchen.open);
  const toggle = useTask();
  const error = waiting.error ?? letters.error ?? placed.error ?? toggle.error;

  const count = (n: number, color: string) => (
    <Badge size="sm" variant={n > 0 ? "filled" : "default"} color={color} circle={n < 10}>
      {n}
    </Badge>
  );

  return (
    <main className="desk">
      <section>
        {error && <Text c="red">{error}</Text>}
        <Tabs value={tab} onChange={setTab} variant="pills" radius="xl" keepMounted={false}>
          <Group justify="space-between" mb="md">
            <Tabs.List>
              <Tabs.Tab value="waiting" rightSection={count(waiting.length, "blue")}>
                Waiting
              </Tabs.Tab>
              <Tabs.Tab value="person" rightSection={count(letters.length, "red")}>
                Needs a person
              </Tabs.Tab>
              <Tabs.Tab value="placed" rightSection={count(placed.length, "green")}>
                Placed
              </Tabs.Tab>
            </Tabs.List>
            <Switch
              ml="auto"
              color="green"
              label={open ? "Open" : "Closed"}
              checked={open}
              onChange={(e) => {
                const next = e.currentTarget.checked;
                void toggle.run(async () => void (await call(db, "set_open", { open: next })));
              }}
            />
            {tab === "placed" && placed.length > 0 && (
              <Button
                size="compact-sm"
                variant="subtle"
                color="gray"
                leftSection={<IconChecks size={14} />}
                loading={clear.pending}
                onClick={() => void clear.run(async () => void (await call(db, "clear_served", {})))}
              >
                All served
              </Button>
            )}
          </Group>

          <Tabs.Panel value="waiting">
            {waiting.length === 0 ? (
              <Empty>Nothing is waiting.</Empty>
            ) : (
              <div className="board">
                {waiting.items.map((row) => (
                  <TicketCard key={row.id} ticket={fromWaiting(row)} desk />
                ))}
              </div>
            )}
          </Tabs.Panel>
          <Tabs.Panel value="person">
            {letters.length === 0 ? (
              <Empty>Nobody is needed.</Empty>
            ) : (
              <div className="board">
                {letters.items.map((row) => {
                  const ticket = fromLetter(row);
                  return (
                    <TicketCard
                      key={row.id}
                      ticket={ticket}
                      desk
                      order={ticket.reading && ticket.reading.people.length > 0 ? <Resolve row={row} reading={ticket.reading} /> : undefined}
                      actions={<Dismiss row={row} />}
                    />
                  );
                })}
              </div>
            )}
          </Tabs.Panel>
          <Tabs.Panel value="placed">
            {placed.length === 0 ? (
              <Empty>No orders on the pass.</Empty>
            ) : (
              <div className="board">
                {placed.items.map((row) => (
                  <TicketCard key={row.id} ticket={fromPlaced(row)} desk actions={<Served row={row} />} />
                ))}
              </div>
            )}
          </Tabs.Panel>
        </Tabs>
      </section>
      <Stock />
    </main>
  );
});
