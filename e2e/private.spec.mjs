import { test, expect } from '@playwright/test';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdtemp, rename, rm, unlink, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

test('private app follows an atomic snapshot refresh, preserves its view and pauses on demo', async ({page}) => {
  const directory = await mkdtemp(join(tmpdir(), 'watch-snapshot-fixture-'));
  const path = join(directory, 'snapshot.json'), staging = join(directory, 'new.json');
  const data = {schema_version: 1, source: 'garmin', generated_at: '2026-04-06T11:00:00Z',
    window: {start: '2026-04-01', end: '2026-04-06'}, daily: [],
    activities: [{date: '2026-04-03', type: 'running', duration_minutes: 30}], warnings: []};
  async function write() {
    await writeFile(staging, JSON.stringify(data), {mode: 0o600});
    await rename(staging, path);
  }
  const code = 'import sys; from watchsnapshot.local import make_server; s = make_server(0, sys.argv[1]); print(s.server_port, flush=True); s.serve_forever()';
  const server = spawn('python3', ['-c', code, path], {stdio: ['ignore', 'pipe', 'inherit']});
  const ended = once(server, 'exit');
  try {
    const [port] = await Promise.race([once(server.stdout, 'data'), ended.then(() => { throw Error('Fixture server exited'); })]);
    await page.clock.install();
    await page.goto('http://127.0.0.1:' + String(port).trim());
    await expect(page.locator('#data-status')).toContainText('No private snapshot yet');
    await write();
    await page.clock.fastForward(31000);
    await expect(page.locator('#mode-tag')).toHaveText('Private auto-view');
    await expect(page.locator('#workout-rows tr')).toHaveCount(1);
    await page.locator('#start-date').fill('2026-04-03');
    data.window.end = '2026-04-07';
    data.generated_at = '2026-04-07T11:00:00Z';
    data.activities.push({date: '2026-04-07', type: 'walking'});
    await write();
    await page.clock.fastForward(31000);
    await expect(page.locator('#workout-rows tr')).toHaveCount(2);
    await expect(page.locator('#start-date')).toHaveValue('2026-04-03');
    await expect(page.locator('#end-date')).toHaveValue('2026-04-07');
    await unlink(path);
    await page.clock.fastForward(31000);
    await expect(page.locator('#data-status')).toContainText('Showing the last private snapshot');
    await expect(page.locator('#workout-rows tr')).toHaveCount(2);
    await page.locator('#reset-demo').click();
    await write();
    await page.clock.fastForward(31000);
    await expect(page.locator('#mode-tag')).toHaveText('Synthetic demo');
    await page.locator('#reload-private').click();
    await expect(page.locator('#mode-tag')).toHaveText('Private auto-view');
  } finally {
    server.kill();
    await ended;
    await rm(directory, {recursive: true, force: true});
  }
});
