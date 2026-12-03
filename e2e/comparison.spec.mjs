import {expect, test} from '@playwright/test';

const fixture = {
  schema_version: 1, source: 'synthetic', generated_at: '2026-08-07T08:00:00Z',
  window: {start: '2026-08-01', end: '2026-08-06'},
  daily: [
    {date:'2026-08-03',sleep_minutes:400,hrv_ms:44}, {date:'2026-08-04',sleep_minutes:420,hrv_ms:48},
    {date:'2026-08-05',sleep_minutes:450,hrv_ms:51}, {date:'2026-08-06',sleep_minutes:500},
  ],
  activities: [
    {date:'2026-08-04',type:'running',duration_minutes:30},
    {date:'2026-08-05',type:'running',duration_minutes:45},
    {date:'2026-08-06',type:'running',duration_minutes:45},
    {date:'2026-08-06',type:'cycling',duration_minutes:120},
  ],
  warnings: [],
};

const row = (p, key) => p.locator(`#comparison-rows tr[data-metric="${key}"]`);
const importSnapshot = (page, first) => page.locator('#snapshot-file').setInputFiles({
  name: 'comparison.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(first)),
});

test('compares the previous equal period while filtering workouts, not sleep or HRV', async ({page}) => {
  await page.goto('/');
  await importSnapshot(page, fixture);
  await expect(page.locator('#mode-tag')).toHaveText('Local snapshot');
  await page.locator('#start-date').fill('2026-08-05');
  await page.locator('#activity-type').selectOption('running');
  await expect(page.locator('#comparison-range')).toHaveText(/Selected: 2026-08-05 to 2026-08-06.+Previous: 2026-08-03 to 2026-08-04/);
  await expect(row(page, 'count').locator('td').last()).toHaveText('+1');
  await expect(row(page, 'duration').locator('td').last()).toHaveText('+1 h');
  await expect(row(page, 'sleep').locator('td').first()).toContainText('2/2 nights recorded');
  await expect(row(page, 'hrv').locator('td').first()).toContainText('1/2 nights recorded');
  await expect(row(page, 'hrv').locator('td').last()).toHaveText('Not comparable');
  await page.locator('#start-date').fill('2026-08-04');
  await expect(row(page, 'count').locator('td').last()).not.toHaveText('Not comparable');
  await page.locator('#start-date').fill('2026-08-03');
  await expect(page.locator('#comparison-note')).toContainText('extends beyond the snapshot');
  await expect(row(page, 'count').locator('td').last()).toHaveText('Not comparable');
});

test('shows observed values but withholds all changes in a warning-marked snapshot', async ({page}) => {
  await page.goto('/');
  await importSnapshot(page, {...fixture, warnings: ['Activity coverage is incomplete']});
  await expect(page.locator('#mode-tag')).toHaveText('Local snapshot');
  await page.locator('#start-date').fill('2026-08-05');
  await expect(page.locator('#comparison-note')).toContainText('has warnings');
  await expect(row(page, 'count').locator('td').last()).toHaveText('Not comparable');
  await expect(row(page, 'duration').locator('td').first()).toContainText('3/3 workouts with time');
  await expect(row(page, 'sleep').locator('td').last()).toHaveText('Not comparable');
});
