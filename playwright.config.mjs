import { defineConfig } from '@playwright/test';

const host = '127.0.0.1';
const port = 8766;
export default defineConfig({
  testDir: 'e2e',
  forbidOnly: !!process.env.CI,
  use: {
    baseURL: `http://${host}:${port}`, browserName: 'chromium',
    launchOptions: process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {},
  },
  webServer: {
    command: `python3 -m http.server --bind ${host} --directory web ${port}`,
    url: `http://${host}:${port}/`,
    reuseExistingServer: false,
  },
});
