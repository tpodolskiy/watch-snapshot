import { test, expect } from '@playwright/test';
import { readFile } from 'node:fs/promises';

const snapshot = {
  schema_version: 1, source: 'garmin', generated_at: '2026-04-04T12:00:00Z',
  window: { start: '2026-04-01', end: '2026-04-03' },
  daily: [{ date: '2026-04-02', sleep_minutes: 450, hrv_ms: 56 }],
  activities: [
    { date: '2026-04-01', type: 'walking', duration_minutes: 16, distance_km: 1 },
    { date: '2026-04-02', type: 'running', duration_minutes: 33, distance_km: 5, avg_hr_bpm: 137 },
  ],
  warnings: [],
};
const selectFile = (page, name, buffer) => page.locator('#snapshot-file').setInputFiles({
  name, mimeType: 'application/json', buffer,
});

test('public synthetic dashboard, activity filter, and CSV export', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('#mode-tag')).toHaveText(/synthetic demo/i);
  await expect(page.locator('#workout-rows tr')).toHaveCount(45);
  await page.locator('#activity-type').selectOption('running');
  await expect(page.locator('#workout-rows tr')).toHaveCount(20);
  const [download] = await Promise.all([
    page.waitForEvent('download'),
    page.locator('#export-csv').click(),
  ]);
  const csv = await readFile(await download.path(), 'utf8');
  expect(csv).toContain('running');
  expect(csv).not.toContain('strength_training');
  expect(csv.trim().split(/\r?\n/)).toHaveLength(21);
});

test('a snapshot imports with the browser offline and reset removes it', async ({ page, context }) => {
  await page.goto('/');
  await expect(page.locator('#mode-tag')).toHaveText(/synthetic demo/i);
  const traffic = [];
  page.on('request', request => traffic.push(request.url()));
  await context.setOffline(true);
  await selectFile(page, 'sample.json', Buffer.from(JSON.stringify(snapshot)));
  await expect(page.locator('#workout-rows tr')).toHaveCount(2);
  await expect(page.locator('#workout-rows')).toContainText('2026-04-02');
  await page.locator('#activity-type').selectOption('running');
  await expect(page.locator('#workout-rows tr')).toHaveCount(1);
  await page.locator('#reset-demo').click();
  await expect(page.locator('#mode-tag')).toHaveText(/synthetic demo/i);
  await expect(page.locator('#workout-rows tr')).toHaveCount(45);
  expect(traffic).toEqual([]);
});

test('invalid import leaves the state and layout intact at mobile width', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await selectFile(page, 'wrong.json', Buffer.from(JSON.stringify({ schema_version: 999 })));
  await expect(page.locator('#mode-tag')).toHaveText(/synthetic demo/i);
  await expect(page.locator('#workout-rows tr')).toHaveCount(45);
  await expect(page.locator('#data-status')).toContainText(/invalid|schema|could not|unable|not supported/i);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test('daily calendar uses the trend selector and distinguishes missing sleep', async ({ page }) => {
  await page.goto('/');
  await selectFile(page, 'sample.json', Buffer.from(JSON.stringify(snapshot)));
  await page.locator('#metric').selectOption('sleep_minutes');
  await expect(page.locator('#calendar-caption')).toContainText('Sleep duration');
  await expect(page.locator('#calendar-grid .calendar-cell[data-level="missing"]')).toHaveCount(2);
  await expect(page.locator('#calendar-grid .calendar-cell[data-level="3"]')).toHaveCount(1);
});
