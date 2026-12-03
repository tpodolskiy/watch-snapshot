/* Pure snapshot model, shared by the browser and dependency-free Node tests. */
(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.WatchSnapshotModel = api;
})(globalThis, function () {
  'use strict';
  const MAX_BYTES = 5 * 1024 * 1024;
  const DAY = 86400000;
  const DAILY_KEYS = Object.freeze({
    sleep_minutes: ['Sleep duration', 'h', 24 * 60],
    sleep_score: ['Sleep score', 'pts', 100],
    hrv_ms: ['Overnight HRV', 'ms', 10000],
    body_battery_charged: ['Body Battery charged', 'pts', 1000],
    body_battery_drained: ['Body Battery drained', 'pts', 1000],
    resting_hr_bpm: ['Resting heart rate', 'bpm', 400],
    steps: ['Steps', 'steps', 1000000],
  });
  const ACTIVITY_KEYS = {
    duration_minutes: ['Duration', 'min', 525600], distance_km: ['Distance', 'km', 100000],
    avg_hr_bpm: ['Average heart rate', 'bpm', 400],
  };
  const METRICS = Object.freeze({ training: ['Workout time', 'min'], ...DAILY_KEYS });
  const finite = Number.isFinite;
  const isRecord = (x) => x !== null && typeof x === 'object' && !Array.isArray(x);
  const isDate = (s) => {
    if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
    const n = Date.parse(s + 'T00:00:00Z');
    return finite(n) && new Date(n).toISOString().slice(0, 10) === s;
  };
  const dateNumber = (s) => Date.parse(s + 'T00:00:00Z');
  const isoDate = (n) => new Date(n).toISOString().slice(0, 10);
  const addDays = (s, n) => isoDate(dateNumber(s) + n * DAY);
  const totalDays = (a, b) => Math.round((dateNumber(b) - dateNumber(a)) / DAY) + 1;
  function numericFields(obj, wanted) {
    const result = {};
    for (const [key, [, , max]] of Object.entries(wanted)) {
      const value = obj[key];
      if (value === null || value === undefined) continue;
      if (!finite(value) || value < 0 || value > max) throw new Error('A numeric metric has an invalid value.');
      result[key] = value;
    }
    return result;
  }
  function validate(input) {
    if (!isRecord(input) || input.schema_version !== 1) throw new Error('Expected a Watch Snapshot version 1 JSON file.');
    if (input.source !== 'garmin' && input.source !== 'synthetic') throw new Error('Unsupported snapshot source.');
    if (typeof input.generated_at !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}/.test(input.generated_at) || !finite(Date.parse(input.generated_at))) throw new Error('Invalid generation timestamp.');
    const w = input.window;
    if (!isRecord(w) || !isDate(w.start) || !isDate(w.end) || w.start > w.end || totalDays(w.start, w.end) > 3660) throw new Error('Invalid or excessively long snapshot date range.');
    if (!Array.isArray(input.daily) || input.daily.length > 3660 || !Array.isArray(input.activities) || input.activities.length > 15000) throw new Error('Invalid or excessively large snapshot record lists.');
    if (!Array.isArray(input.warnings) || input.warnings.length > 500 || input.warnings.some((s) => typeof s !== 'string' || s.length > 300)) throw new Error('Invalid snapshot warnings.');
    const inWindow = (x) => isDate(x) && x >= w.start && x <= w.end;
    const seen = new Set();
    const daily = input.daily.map((obj) => {
      if (!isRecord(obj) || !inWindow(obj.date) || seen.has(obj.date)) throw new Error('Invalid or duplicate daily date in snapshot.');
      seen.add(obj.date);
      return {date: obj.date, ...numericFields(obj, DAILY_KEYS)};
    }).sort((a, b) => a.date.localeCompare(b.date));
    const activities = input.activities.map((obj) => {
      if (!isRecord(obj) || !inWindow(obj.date) || typeof obj.type !== 'string' || !obj.type.trim() || obj.type.length > 80) throw new Error('Invalid activity in snapshot.');
      return {date: obj.date, type: obj.type.trim(), ...numericFields(obj, ACTIVITY_KEYS)};
    }).sort((a, b) => b.date.localeCompare(a.date));
    return {schema_version: 1, source: input.source, generated_at: input.generated_at,
      window: {start: w.start, end: w.end}, daily, activities, warnings: input.warnings.slice()};
  }
  function demoData() {
    const start = '2026-03-02', end = '2026-05-10';
    const daily = [], activities = [];
    const noise = (i, salt) => {
      let n = Math.imul(i + 71 * salt, 1664525) + 1013904223;
      n = Math.imul(n ^ (n >>> 16), 0x45d9f3b);
      return ((n ^ (n >>> 16)) >>> 0) % 101 / 100;
    };
    for (let i = 0; i < 70; i += 1) {
      const date = addDays(start, i);
      const u = (s) => noise(i, s), workDay = i % 7;
      const row = {date, sleep_minutes: Math.round(370 + 105 * u(1) + i / 3),
        sleep_score: Math.round(66 + 24 * u(2) + i / 15), hrv_ms: Math.round(34 + 17 * u(3) + i / 9),
        body_battery_charged: Math.round(35 + 40 * u(4)), body_battery_drained: Math.round(29 + 55 * u(5)),
        resting_hr_bpm: Math.round(60 + u(6) * 6 - i / 18), steps: Math.round(3750 + 8500 * u(7))};
      if (i % 19 === 10) delete row.hrv_ms;
      if (i % 23 === 18) delete row.sleep_minutes;
      daily.push(row);
      if (workDay === 1 || workDay === 5) activities.push({date, type: 'running', duration_minutes: Math.round(30 + 29 * u(8)),
        distance_km: +(4.7 + u(9) * 4.6).toFixed(2), avg_hr_bpm: Math.round(128 + 22 * u(10))});
      if (workDay === 2 || workDay === 4) activities.push({date, type: 'strength_training',
        duration_minutes: Math.round(33 + 28 * u(11)), avg_hr_bpm: Math.round(104 + 21 * u(12))});
      if (workDay === 6 && i % 2 === 0) activities.push({date, type: 'cycling',
        duration_minutes: Math.round(47 + 21 * u(13)), distance_km: +(12 + 12 * u(14)).toFixed(2)});
    }
    return validate({schema_version: 1, source: 'synthetic', generated_at: end + 'T12:00:00Z', window: {start, end},
      daily, activities, warnings: []});
  }
  function filter(snapshot, start, end, type = '') {
    if (!isDate(start) || !isDate(end) || start > end || start < snapshot.window.start || end > snapshot.window.end) return null;
    const inRange = (r) => r.date >= start && r.date <= end;
    return {start, end, partial: snapshot.warnings.length > 0, daily: snapshot.daily.filter(inRange), activities: snapshot.activities.filter((a) => inRange(a) && (!type || a.type === type))};
  }
  function mean(values) {
    const kept = values.filter(finite);
    return kept.length ? kept.reduce((s, x) => s + x, 0) / kept.length : null;
  }
  function compare(snapshot, start, end, type = '') {
    const selected = filter(snapshot, start, end, type);
    if (!selected) return null;
    const requestedDays = totalDays(start, end);
    const priorStart = addDays(start, -requestedDays);
    const priorEnd = addDays(start, -1);
    function period(first, last) {
      const left = first < snapshot.window.start ? snapshot.window.start : first;
      const right = last > snapshot.window.end ? snapshot.window.end : last;
      const observed = left <= right ? filter(snapshot, left, right, type) : null;
      const coveredDays = observed ? totalDays(left, right) : 0;
      const logs = observed?.activities ?? [];
      const daily = observed?.daily ?? [];
      const durations = logs.map((a) => a.duration_minutes).filter(finite);
      const sleep = daily.map((r) => r.sleep_minutes).filter(finite);
      const hrv = daily.map((r) => r.hrv_ms).filter(finite);
      const whole = coveredDays === requestedDays && snapshot.warnings.length === 0;
      return {start: first, end: last, requestedDays, coveredDays, metrics: {
        count: {value: observed ? logs.length : null, recorded: coveredDays, possible: requestedDays, complete: whole},
        duration: {value: durations.length ? durations.reduce((a, b) => a + b, 0) : whole && !logs.length ? 0 : null,
          recorded: durations.length, possible: logs.length, complete: whole && durations.length === logs.length},
        sleep: {value: mean(sleep), recorded: sleep.length, possible: requestedDays, complete: whole && sleep.length === requestedDays},
        hrv: {value: mean(hrv), recorded: hrv.length, possible: requestedDays, complete: whole && hrv.length === requestedDays},
      }};
    }
    const current = period(start, end), previous = period(priorStart, priorEnd);
    const deltas = {};
    for (const key of Object.keys(current.metrics)) {
      const a = current.metrics[key], b = previous.metrics[key];
      deltas[key] = a.complete && b.complete && finite(a.value) && finite(b.value) ? a.value - b.value : null;
    }
    return {current, previous, deltas, partial: snapshot.warnings.length > 0};
  }
  function trend(selection, metric, dailyOnly = false) {
    if (!Object.hasOwn(METRICS, metric)) throw new Error('Unknown metric.');
    const n = totalDays(selection.start, selection.end), bin = n > 90 && !dailyOnly ? 7 : 1;
    const lookup = new Map(selection.daily.map((d) => [d.date, d[metric]]));
    const sums = new Map();
    if (metric === 'training') for (const a of selection.activities) {
      if (!sums.has(a.date)) sums.set(a.date, []);
      sums.get(a.date).push(a.duration_minutes);
    }
    const points = [];
    for (let i = 0; i < n; i += bin) {
      const values = [];
      for (let j = i; j < Math.min(i + bin, n); j += 1) {
        const d = addDays(selection.start, j);
        if (metric === 'training') {
          // No matching logged activity is zero. If every matching duration
          // is unknown on a day, the day is missing rather than falsely zero.
          const durations = sums.get(d);
          if (!durations && !selection.partial) values.push(0);
          else if (durations && durations.some(finite)) values.push(durations.filter(finite).reduce((s, x) => s + x, 0));
        } else if (finite(lookup.get(d))) {
          values.push(metric === 'sleep_minutes' ? lookup.get(d) / 60 : lookup.get(d));
        }
      }
      const value = !values.length ? null : metric === 'training' ? values.reduce((s, x) => s + x, 0) : mean(values);
      points.push({date: addDays(selection.start, i), value, recordedDays: values.length});
    }
    return {weekly: bin === 7, points};
  }
  function calendar(selection, metric) {
    const points = trend(selection, metric, true).points.slice(-364);
    const values = points.map((p) => p.value).filter((v) => finite(v) && v > 0);
    const lo = values.length ? Math.min(...values) : 0, hi = values.length ? Math.max(...values) : 0;
    const offset = (new Date(dateNumber(points[0].date)).getUTCDay() + 6) % 7;
    return {offset, points: points.map((point) => ({
      ...point, level: point.value === null ? 'missing' : point.value === 0 ? '0'
        : String(hi === lo ? 3 : Math.min(4, 1 + Math.floor(4 * (point.value - lo) / (hi - lo)))),
    }))};
  }
  function csvCell(value) {
    if (value === undefined || value === null) return '';
    const string = String(value);
    const safe = typeof value === 'string' && (/^[\s\uFEFF]*[=+\-@]/.test(string) || /^[\t\r\n]/.test(string)) ? "'" + string : string;
    return '"' + safe.replaceAll('"', '""') + '"';
  }
  function workoutCSV(activities, source) {
    const order = ['date', 'type', 'duration_minutes', 'distance_km', 'avg_hr_bpm'];
    return [[...order, 'source'].join(','), ...activities.map((a) => [...order.map((key) => csvCell(a[key])), csvCell(source)].join(','))].join('\r\n') + '\r\n';
  }
  return Object.freeze({MAX_BYTES, DAILY_KEYS, METRICS, validate, demoData, filter, compare, trend, calendar, mean, workoutCSV, totalDays});
});
