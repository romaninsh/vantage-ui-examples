import { useState } from "react";
import { Button, Group, NumberInput, Select, Stack, Text, Tooltip } from "@mantine/core";
import { IconAlertTriangle, IconCheck, IconRotateClockwise } from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { useDb } from "../db";
import type { Reading } from "../reading";
import { useTask } from "../task";
import type { Letters } from "../vantage.gen";

const COURSES = [
  { course: "starter", group: "Starters" },
  { course: "main", group: "Mains" },
];

/** The read order with a dish picker per line: staff swap what the kitchen can't make, then confirm. */
export const Resolve = observer(({ row, reading }: { row: Letters; reading: Reading }) => {
  const db = useDb();
  const menu = useCollection(db.menu.sort("name", "asc"));
  const [people, setPeople] = useState(reading.people);
  const confirm = useTask();
  const retry = useTask();

  const dishes = new Map(menu.items.map((dish) => [dish.id, dish]));
  const wanted = new Map<string, number>();
  for (const person of people) for (const line of person.lines) wanted.set(line.item, (wanted.get(line.item) ?? 0) + line.quantity);
  const left = (item: string) => dishes.get(item)?.stock ?? 0;
  const short = (item: string) => !dishes.has(item) || (wanted.get(item) ?? 0) > left(item);
  const blocked = people.some((person) => person.lines.some((line) => short(line.item)));

  const options = COURSES.map(({ course, group }) => ({
    group,
    items: menu.items
      .filter((dish) => dish.course === course)
      .map((dish) => ({ value: dish.id, label: dish.name ?? dish.id, disabled: (dish.stock ?? 0) <= 0 })),
  }));

  const change = (p: number, l: number, patch: { item?: string; quantity?: number }) =>
    setPeople(people.map((person, i) => (i !== p ? person : { ...person, lines: person.lines.map((line, j) => (j !== l ? line : { ...line, ...patch })) })));

  const act = (task: ReturnType<typeof useTask>, action: () => Promise<{ ok: true } | { ok: false; error: { message: string } }>) =>
    task.run(async () => {
      const result = await action();
      if (!result.ok) throw new Error(result.error.message);
    });
  const send = () =>
    act(confirm, () =>
      row.confirm_order({
        people: people.map((person) => ({
          name: person.name,
          allergies: person.allergies,
          lines: person.lines.map(({ item, quantity, note }) => ({ item, quantity, note })),
        })),
      }),
    );

  return (
    <Stack gap={6}>
      {people.map((person, p) => (
        <div key={p} className="person">
          <Group gap={6} wrap="nowrap">
            <Text className="person-name">{person.name}</Text>
            {person.allergies.length > 0 && (
              <Tooltip label={`Allergic to ${person.allergies.join(", ")}`}>
                <IconAlertTriangle size={14} className="allergy" aria-label={`Allergic to ${person.allergies.join(", ")}`} />
              </Tooltip>
            )}
          </Group>
          {person.lines.map((line, l) => (
            <Group key={l} gap={8} wrap="nowrap" className="line">
              <NumberInput
                size="xs"
                w={48}
                min={1}
                max={99}
                hideControls
                aria-label={`${person.name}: how many`}
                value={line.quantity}
                onChange={(n) => change(p, l, { quantity: Math.max(1, Math.round(Number(n)) || 1) })}
              />
              <Select
                size="xs"
                style={{ flex: 1 }}
                aria-label={`${person.name}: dish`}
                data={options}
                value={dishes.has(line.item) ? line.item : null}
                placeholder="Not on the menu"
                onChange={(item) => item && change(p, l, { item })}
                searchable
                allowDeselect={false}
                error={short(line.item)}
                comboboxProps={{ width: 280, position: "bottom-start" }}
              />
              <Tooltip label={short(line.item) ? `${wanted.get(line.item)} wanted, ${left(line.item)} left` : `${left(line.item)} left`}>
                <Text size="xs" ff="monospace" c={short(line.item) ? "red.4" : "dimmed"} className="left">
                  {left(line.item)}
                </Text>
              </Tooltip>
            </Group>
          ))}
        </div>
      ))}
      {(confirm.error ?? retry.error) && (
        <Text size="xs" c="red">
          {confirm.error ?? retry.error}
        </Text>
      )}
      <Group justify="flex-end" gap="xs" mt={4}>
        <Tooltip label="Read it again, once the stock is back">
          <Button size="compact-sm" variant="subtle" color="gray" leftSection={<IconRotateClockwise size={14} />} loading={retry.pending} onClick={() => void act(retry, () => row.send_back())}>
            Retry
          </Button>
        </Tooltip>
        <Tooltip label={blocked ? "Swap what the kitchen is out of first" : "Place it as shown"}>
          <Button size="compact-sm" color="green" leftSection={<IconCheck size={14} />} loading={confirm.pending} disabled={blocked} onClick={() => void send()}>
            Confirm
          </Button>
        </Tooltip>
      </Group>
    </Stack>
  );
});
