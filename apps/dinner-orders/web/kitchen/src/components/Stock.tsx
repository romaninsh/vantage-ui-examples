import { ActionIcon, Button, Group, Text, Title, Tooltip } from "@mantine/core";
import { IconChefHat, IconPlus } from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { call, useDb } from "../db";
import { useTask } from "../task";
import type { Menu } from "../vantage.gen";

const LOW = 2;
const SHOWN = 10;

const Dish = observer(({ dish }: { dish: Menu }) => {
  const hustle = useTask();
  const left = dish.stock ?? 0;
  const top = () =>
    hustle.run(async () => {
      const result = await dish.restock();
      if (!result.ok) throw new Error(result.error.message);
    });
  return (
    <Group className={`dish ${left === 0 ? "out" : left <= LOW ? "low" : ""}`} gap="sm" wrap="nowrap">
      <Text className="left">{left}</Text>
      <Text size="sm" truncate style={{ flex: 1 }} title={dish.name ?? ""}>
        {dish.name}
      </Text>
      <Tooltip label={hustle.error ?? "Hustle the cook: 10 more"}>
        <ActionIcon
          variant="subtle"
          color={hustle.error ? "red" : "saffron"}
          size="sm"
          loading={hustle.pending}
          onClick={() => void top()}
          aria-label={`Hustle the cook for ${dish.name}`}
        >
          <IconPlus size={14} />
        </ActionIcon>
      </Tooltip>
    </Group>
  );
});

/** The ten dishes closest to running out. */
export const Stock = observer(() => {
  const db = useDb();
  const all = useTask();
  const { items, error } = useCollection(db.menu.sort("stock", "asc"));
  return (
    <aside className="stock">
      <Group justify="space-between" mb="xs">
        <Title order={4}>Stock</Title>
        <Tooltip label={all.error ?? "Every dish back to 10"}>
          <Button
            size="compact-sm"
            variant="light"
            color={all.error ? "red" : "saffron"}
            leftSection={<IconChefHat size={14} />}
            loading={all.pending}
            onClick={() => void all.run(async () => void (await call(db, "restock_all", {})))}
          >
            Hustle the cook
          </Button>
        </Tooltip>
      </Group>
      {error ? <Text c="red">{error}</Text> : items.slice(0, SHOWN).map((dish) => <Dish key={dish.id} dish={dish} />)}
    </aside>
  );
});
