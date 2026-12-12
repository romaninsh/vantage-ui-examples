import { createTheme, type MantineColorsTuple } from "@mantine/core";

const saffron: MantineColorsTuple = [
  "#fff7df",
  "#ffecb8",
  "#ffdd85",
  "#ffcf55",
  "#fcc233",
  "#f5b71f",
  "#d99c0e",
  "#b07c06",
  "#875e02",
  "#5e4100",
];

const charcoal: MantineColorsTuple = [
  "#ece8df",
  "#c9c5bb",
  "#a39f95",
  "#7d7a72",
  "#56544f",
  "#3a3936",
  "#2a2a28",
  "#1e1e1d",
  "#161615",
  "#0f0f0e",
];

export const theme = createTheme({
  primaryColor: "saffron",
  primaryShade: 5,
  autoContrast: true,
  colors: { saffron, dark: charcoal },
  fontFamily: '"IBM Plex Sans", sans-serif',
  fontFamilyMonospace: '"IBM Plex Mono", monospace',
  headings: { fontFamily: '"Barlow Condensed", sans-serif', fontWeight: "600" },
  defaultRadius: "sm",
  components: {
    Tooltip: { defaultProps: { withArrow: true, openDelay: 150 } },
  },
});
