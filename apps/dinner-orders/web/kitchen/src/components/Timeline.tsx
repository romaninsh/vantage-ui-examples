import { Group, Stack, Text, Tooltip } from "@mantine/core";
import { STEP, seconds, type Timing } from "../timing";

export const Timeline = ({ timing }: { timing: Timing }) => (
  <Group className="timeline" gap="xs" wrap="nowrap" mt="sm">
    <div className="timeline-bar" role="img" aria-label={`Took ${seconds(timing.totalMs)}`}>
      {timing.segments.map((segment, i) => (
        <Tooltip
          key={i}
          label={
            <Stack gap={0}>
              <Text size="xs" fw={600}>
                {STEP[segment.kind].label}
              </Text>
              <Text size="xs" ff="monospace">
                {seconds(segment.ms)} · {Math.round((segment.ms / timing.totalMs) * 100)}%
                {segment.tokensOut !== null && ` · ${segment.tokensOut.toLocaleString()} tokens out`}
              </Text>
            </Stack>
          }
        >
          <span style={{ flexGrow: segment.ms, background: STEP[segment.kind].color }} />
        </Tooltip>
      ))}
    </div>
    <Text size="xs" ff="monospace" c="dimmed" className="timeline-total">
      {seconds(timing.totalMs)}
    </Text>
  </Group>
);
