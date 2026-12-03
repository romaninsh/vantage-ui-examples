// End-to-end tests in the web-dev container's -playwright image, against the running
// `tickets` API (VANTAGE_URL). They write real rows (uploads, saves, members): load
// the sample data with `sh ingress.sh <project> seed` before and after a run.
//
//   npx playwright test --project tests         the browser tests
//   npx playwright test --project screenshots   screenshots/*.png, on freshly seeded data
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.e2e.ts",
  // Outside `/app`: results written inside it would set off the watch build.
  outputDir: "/tmp/playwright-results",
  reporter: [["list"], ["html", { outputFolder: "/tmp/playwright-report", open: "never" }]],
  // House rule: no test runs over 5 s.
  timeout: 5000,
  expect: { timeout: 4000 },
  workers: 1,
  fullyParallel: false,
  use: { baseURL: process.env.VANTAGE_URL, viewport: { width: 1200, height: 720 } },
  projects: [
    { name: "tests", testIgnore: "screenshots.e2e.ts" },
    { name: "screenshots", testMatch: "screenshots.e2e.ts", use: { viewport: { width: 1440, height: 900 } } },
  ],
});
