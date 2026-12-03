/* The public build makes no data requests. Private mode reads its own loopback origin only. */
'use strict';
(() => {
  const m = globalThis.WatchSnapshotModel;
  const el = (id) => document.getElementById(id);
  const privateMode = document.querySelector('meta[name="watch-snapshot-mode"]')?.content === 'private'
    && location.protocol === 'http:' && location.hostname === '127.0.0.1';
  let followPrivate = privateMode, fromServer = false, privateVersion = null;
  let snapshot = m.demoData(), demoMode = true, generation = 0, view = null;
  const nfmt = new Intl.NumberFormat(undefined, {maximumFractionDigits: 1});
  const fmt = (x) => Number.isFinite(x) ? nfmt.format(x) : '—';
  const title = (type) => type.replace(/_/g, ' ').replace(/^\p{L}/u, (s) => s.toUpperCase());
  const element = (tag, text, cls) => {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (cls) item.className = cls;
    return item;
  };
  const option = (value, text) => {
    const item = element('option', text);
    item.value = value;
    return item;
  };
  const status = (message, error = false) => {
    el('data-status').textContent = message;
    el('data-status').dataset.error = String(error);
  };
  function setSnapshot(next, demo, live = false) {
    const priorWindow = snapshot.window;
    const keep = live && fromServer;
    const priorStart = el('start-date').value, priorEnd = el('end-date').value;
    const priorType = el('activity-type').value;
    fromServer = live;
    snapshot = next;
    demoMode = demo;
    el('mode-tag').textContent = demo ? 'Synthetic demo' : live ? 'Private auto-view' : 'Local snapshot';
    el('reset-demo').disabled = demo;
    el('data-source').hidden = next.source !== 'garmin';
    el('data-source').textContent = next.source === 'garmin' ? 'Source: Garmin' : '';
    for (const [id, value] of [['start-date', next.window.start], ['end-date', next.window.end]]) {
      const input = el(id);
      input.min = next.window.start;
      input.max = next.window.end;
      const selected = id === 'start-date' ? priorStart : priorEnd;
      const edge = id === 'start-date' ? priorWindow.start : priorWindow.end;
      input.value = keep && selected !== edge && selected >= input.min && selected <= input.max ? selected : value;
    }
    const types = [...new Set(next.activities.map((a) => a.type))].sort();
    el('activity-type').replaceChildren(option('', 'All activities'), ...types.map((x) => option(x, title(x))));
    if (keep && types.includes(priorType)) el('activity-type').value = priorType;
    el('source-note').textContent = next.source === 'synthetic'
      ? 'This dataset is entirely synthetic. No athlete or Garmin account is represented.'
      : live ? 'Source: Garmin Connect Personal API. Served only on the machine running Watch Snapshot or via your private SSH tunnel.'
        : 'Source: Garmin Connect Personal API. Imported data remains in the browser tab.';
    el('warnings-list').hidden = next.warnings.length === 0;
    el('warnings-list').replaceChildren(...next.warnings.map((w) => element('li', w)));
    const when = new Date(next.generated_at).toLocaleString();
    status((demo ? 'Showing synthetic demo' : live ? 'Private snapshot' : 'Local snapshot opened') + ' · ' + next.window.start + ' through ' + next.window.end
      + (demo ? '' : ' · Generated ' + when));
    render();
  }
  function tableRow(values, header = false) {
    const row = element('tr');
    for (const value of values) {
      const cell = element(header ? 'th' : 'td', String(value));
      if (header) cell.scope = 'col';
      row.append(cell);
    }
    return row;
  }
  const NS = 'http://www.w3.org/2000/svg';
  const svg = (kind, attrs = {}, content) => {
    const node = document.createElementNS(NS, kind);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, String(value));
    if (content !== undefined) node.textContent = String(content);
    return node;
  };
  function chart(selection) {
    const metric = el('metric').value;
    const {weekly, points} = m.trend(selection, metric);
    const [name, unit] = m.METRICS[metric];
    const data = points.map((p) => p.value).filter(Number.isFinite);
    el('chart').replaceChildren();
    el('chart-table').replaceChildren();
    if (!data.length) {
      el('chart-caption').textContent = 'No recorded values for this metric in the selected dates.';
      return;
    }
    const step = weekly ? '7-day bins' : 'Daily'; const unitLabel = unit === 'min' && weekly ? 'min per 7-day bin' : unit;
    const count = data.length + ' of ' + points.length + ' plotted ' + (weekly ? 'bins' : 'days');
    el('chart-caption').textContent = step + ' · ' + count + ' · Data is shown only where present.';
    const w = 760, h = 225;
    const x = (i) => points.length === 1 ? 399 : 58 + i * 678 / (points.length - 1);
    const lo = metric === 'training' ? 0 : Math.min(...data);
    const hi = Math.max(...data);
    const pad = Math.max((hi - lo) / 10, 0.1);
    const min = metric === 'training' ? 0 : Math.max(0, lo - pad);
    const max = hi + pad;
    const y = (v) => 176 - 150 * (v - min) / (max - min);
    const graph = svg('svg', {viewBox: `0 0 ${w} ${h}`, role: 'img', 'aria-labelledby': 'chart-svg-title'});
    graph.append(svg('title', {id: 'chart-svg-title'}, name + ' (' + unitLabel + '). Values are also available in the table below.'));
    for (let i = 0; i < 4; i += 1) {
      const v = min + (max - min) * i / 3, yy = y(v);
      graph.append(svg('line', {x1: 56, y1: yy, x2: 738, y2: yy, class: 'grid'}),
        svg('text', {x: 51, y: yy + 5, 'text-anchor': 'end'}, fmt(v)));
    }
    let prev = null;
    points.forEach((p, i) => {
      if (!Number.isFinite(p.value)) { prev = null; return; }
      const cx = x(i), cy = y(p.value);
      if (prev) graph.append(svg('line', {x1: prev.cx, y1: prev.cy, x2: cx, y2: cy, class: 'series'}));
      const mark = svg('circle', {cx, cy, r: points.length > 75 ? 2.1 : 3.7, class: 'point'});
      mark.append(svg('title', {}, p.date + ': ' + fmt(p.value) + ' ' + unitLabel));
      graph.append(mark);
      prev = {cx, cy};
    });
    for (const i of new Set([0, Math.floor(points.length / 2), points.length - 1])) {
      const align = points.length === 1 ? 'middle' : i === 0 ? 'start' : i === points.length - 1 ? 'end' : 'middle';
      graph.append(svg('text', {x: x(i), y: 211, 'text-anchor': align}, points[i].date));
    }
    el('chart').append(graph);
    const table = element('table');
    const head = element('thead'); head.append(tableRow([weekly ? 'Bin starts' : 'Date', name + ' (' + unitLabel + ')', 'Recorded days'], true));
    const body = element('tbody'); body.append(...points.map((p) => tableRow([p.date, fmt(p.value), p.recordedDays])));
    table.append(head, body); el('chart-table').append(table);
  }
  function renderComparison(comparison) {
    const rows = el('comparison-rows'), range = el('comparison-range'), note = el('comparison-note');
    rows.replaceChildren();
    if (!comparison) {
      range.textContent = 'Select a valid date range to compare.';
      note.textContent = '';
      return;
    }
    const {current, previous, deltas, partial} = comparison;
    range.textContent = `Selected: ${current.start} to ${current.end} · Previous: ${previous.start} to ${previous.end}`;
    const fields = [
      ['count', 'Logged workouts', '', 'days in snapshot', 1],
      ['duration', 'Recorded workout time', ' h', 'workouts with time', 60],
      ['sleep', 'Average sleep', ' h', 'nights recorded', 60],
      ['hrv', 'Average overnight HRV', ' ms', 'nights recorded', 1],
    ];
    for (const [key, label, unit, description, divisor] of fields) {
      const row = element('tr');
      row.dataset.metric = key;
      const th = element('th', label); th.scope = 'row'; row.append(th);
      for (const period of [current, previous]) {
        const v = period.metrics[key];
        const cell = element('td');
        cell.append(element('span', Number.isFinite(v.value) ? fmt(v.value / divisor) + unit : '—'));
        const coverage = !period.coveredDays ? 'Outside snapshot'
          : `${v.recorded}/${v.possible} ${description}`;
        cell.append(element('small', coverage, 'period-coverage'));
        if (key === 'duration' && period.coveredDays && period.coveredDays < period.requestedDays) {
          cell.append(element('small', `${period.coveredDays}/${period.requestedDays} days in snapshot`, 'period-coverage'));
        }
        row.append(cell);
      }
      const delta = deltas[key];
      const difference = Number.isFinite(delta) ? (delta > 0 ? '+' : delta < 0 ? '−' : '') + fmt(Math.abs(delta) / divisor) + unit : 'Not comparable';
      row.append(element('td', difference, Number.isFinite(delta) ? 'period-delta' : 'muted'));
      rows.append(row);
    }
    const bothInside = [current, previous].every((p) => p.coveredDays === p.requestedDays);
    note.textContent = partial
      ? 'This snapshot has warnings, so changes are hidden. Values shown only describe the records present.'
      : !bothInside
        ? 'At least one period extends beyond the snapshot. Changes are hidden rather than counting those days as zero.'
        : 'Changes are shown only for metrics with complete coverage in both periods. Sleep and HRV averages describe recorded nights only.';
  }
  function renderCalendar(selection) {
    const grid = el('calendar-grid');
    grid.replaceChildren();
    if (!selection) {
      el('calendar-caption').textContent = 'Select a valid date range.';
      return;
    }
    const metric = el('metric').value, [label, unit] = m.METRICS[metric];
    const {offset, points} = m.calendar(selection, metric);
    el('calendar-caption').textContent = label + ' · Monday to Sunday in each column · '
      + points[0].date + ' to ' + points.at(-1).date + (m.totalDays(selection.start, selection.end) > 364 ? ' · Most recent 52 weeks shown' : '');
    const nodes = Array.from({length: offset}, () => element('span'));
    for (const point of points) {
      const cell = element('span', undefined, 'calendar-cell');
      cell.dataset.level = point.level;
      cell.title = point.date + ': ' + (point.value === null ? 'Not recorded' : fmt(point.value) + ' ' + unit);
      nodes.push(cell);
    }
    grid.append(...nodes);
  }
  function render() {
    view = m.filter(snapshot, el('start-date').value, el('end-date').value, el('activity-type').value);
    renderCalendar(view);
    renderComparison(view && m.compare(snapshot, view.start, view.end, el('activity-type').value));
    el('filter-error').hidden = Boolean(view);
    el('filter-error').textContent = view ? '' : 'Select a valid date range within the snapshot.';
    el('export-csv').disabled = !view || view.activities.length === 0;
    if (!view) {
      for (const id of ['summary-cards', 'workout-rows', 'chart', 'chart-table', 'coverage-list']) el(id).replaceChildren();
      el('chart-caption').textContent = 'No valid date range selected.';
      el('workout-count').textContent = '';
      return;
    }
    const {daily, activities} = view;
    const avg = (key) => m.mean(daily.map((x) => x[key]));
    const durations = activities.map((a) => a.duration_minutes).filter(Number.isFinite);
    const hours = durations.length ? durations.reduce((sum, d) => sum + d, 0) / 60 : (activities.length || view.partial ? null : 0);
    const sleep = avg('sleep_minutes');
    const cards = [
      ['Logged workouts', activities.length, '', 'Selected activity and dates'],
      ['Recorded workout time', hours, ' h', `${durations.length} of ${activities.length} have a duration`],
      ['Average sleep', sleep === null ? null : sleep / 60, ' h', 'Recorded nights only'],
      ['Average overnight HRV', avg('hrv_ms'), ' ms', 'Recorded nights only'],
    ];
    el('summary-cards').replaceChildren(...cards.map(([label, value, suffix, detail]) => {
      const card = element('div', undefined, 'card');
      card.append(element('span', label), element('strong', fmt(value) + (value === null ? '' : suffix)), element('small', detail));
      return card;
    }));
    el('workout-count').textContent = activities.length ? `${activities.length} matching activities. “—” means not recorded.` : 'No logged activities match this selection.';
    el('workout-rows').replaceChildren(...activities.map((a) => tableRow([
      a.date, title(a.type), fmt(a.duration_minutes), fmt(a.distance_km), fmt(a.avg_hr_bpm),
    ])));
    const dates = m.totalDays(view.start, view.end);
    el('coverage-list').replaceChildren(...Object.entries(m.DAILY_KEYS).map(([key, [label]]) => element('li',
      label + ': ' + daily.filter((d) => Number.isFinite(d[key])).length + ' of ' + dates + ' selected days')));
    chart(view);
  }
  for (const [key, [label]] of Object.entries(m.METRICS)) el('metric').append(option(key, label));
  for (const id of ['start-date', 'end-date', 'activity-type', 'metric']) el(id).addEventListener('change', render);
  el('snapshot-file').addEventListener('change', async (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    followPrivate = false;
    const request = ++generation;
    try {
      if (file.size > m.MAX_BYTES) throw new Error('Choose a JSON file under 5 MiB.');
      let raw;
      try { raw = JSON.parse(await file.text()); } catch { throw new Error('This file could not be read as JSON.'); }
      const next = m.validate(raw);
      if (request === generation) setSnapshot(next, false);
    } catch (err) {
      if (request === generation) status('Could not open snapshot. ' + (err instanceof Error ? err.message : 'Invalid file.'), true);
    }
  });
  el('reset-demo').addEventListener('click', () => {
    followPrivate = false;
    generation += 1;
    el('snapshot-file').value = '';
    setSnapshot(m.demoData(), true);
  });
  el('export-csv').addEventListener('click', () => {
    if (!view?.activities.length) return;
    const blob = new Blob([m.workoutCSV(view.activities, snapshot.source)], {type: 'text/csv;charset=utf-8'});
    const url = URL.createObjectURL(blob), a = element('a');
    a.href = url;
    a.download = 'watch-snapshot-workouts.csv';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  async function readPrivate(explicit = false) {
    const request = ++generation;
    try {
      const response = await fetch('/api/snapshot', {cache: 'no-store', redirect: 'error'});
      if (!response.ok) throw new Error();
      const next = m.validate(await response.json());
      if (request !== generation) return;
      if (explicit || privateVersion !== next.generated_at || !fromServer) {
        privateVersion = next.generated_at;
        setSnapshot(next, false, true);
      } else if (el('data-status').dataset.error === 'true') {
        status('Private snapshot available · Generated ' + new Date(next.generated_at).toLocaleString());
      }
    } catch {
      if (request === generation) {
        status(fromServer ? 'Showing the last private snapshot. Latest snapshot is unavailable.'
          : 'No private snapshot yet. The dashboard can still show the demo or open a file.', true);
      }
    }
  }
  setSnapshot(snapshot, demoMode);
  if (privateMode) {
    el('reload-private').hidden = false;
    el('privacy').textContent = 'The private view reads your local snapshot. Files you open by hand stay in this tab.';
    el('reload-private').addEventListener('click', () => { followPrivate = true; readPrivate(true); });
    readPrivate();
    setInterval(() => { if (followPrivate) readPrivate(); }, 30000);
  }
})();
