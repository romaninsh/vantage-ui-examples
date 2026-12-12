import { useState } from "react";
import { ScrollArea, Text, TextInput, Title } from "@mantine/core";
import { IconSearch } from "@tabler/icons-react";
import { observer, useCollection } from "@vantage-ui/client/react";
import { useDb } from "../db";

const COURSES = [
  { course: "starter", title: "Starters" },
  { course: "main", title: "Mains" },
];

export const MenuCard = observer(() => {
  const db = useDb();
  const menu = useCollection(db.menu.sort("name", "asc"));
  const [find, setFind] = useState("");
  const needle = find.trim().toLowerCase();
  const shown = menu.items.filter((dish) => needle === "" || `${dish.name} ${dish.allergens}`.toLowerCase().includes(needle));
  return (
    <aside className="menu-card" aria-label="Menu">
      <Title order={4} mb="xs">
        Tonight
      </Title>
      <TextInput size="xs" mb="sm" aria-label="Find a dish" placeholder="Find a dish" leftSection={<IconSearch size={14} />} value={find} onChange={(e) => setFind(e.currentTarget.value)} />
      <ScrollArea.Autosize mah="calc(100vh - 16rem)" offsetScrollbars>
        {COURSES.map(({ course, title }) => {
          const dishes = shown.filter((dish) => dish.course === course);
          if (dishes.length === 0) return null;
          return (
            <section key={course}>
              <Text className="course">{title}</Text>
              {dishes.map((dish) => (
                <div key={dish.id} className={(dish.stock ?? 0) <= 0 ? "dish out" : "dish"}>
                  <Text size="sm">{dish.name}</Text>
                  <Text size="xs" c="dimmed">
                    {(dish.stock ?? 0) <= 0 ? "Sold out" : dish.allergens}
                  </Text>
                </div>
              ))}
            </section>
          );
        })}
      </ScrollArea.Autosize>
    </aside>
  );
});
