'use strict';
const {test} = require('node:test');
const a = require('node:assert/strict');
const model = require('./snapshot.js');
const sample = () => ({
  schema_version: 1, source: 'garmin', generated_at: '2026-03-02T12:00:00Z',
  window: {start: '2026-03-01', end: '2026-03-02'},
  daily: [{date: '2026-03-01', sleep_minutes: 0, hrv_ms: null, discarded_key: 'test'}],
  activities: [{date: '2026-03-01', type: 'running', duration_minutes: 45, distance_km: 0},
    {date: '2026-03-02', type: 'strength_training'}],
  warnings: [],
});
test('synthetic demo reproducible and labeled without a real account', () => {
  const d = model.demoData();
  a.deepEqual(d, model.demoData());
  a.equal(d.source, 'synthetic');
  a.equal(d.activities.length, 45);
  a.equal(d.daily.length, 70);
  a.equal(d.activities.filter((x) => x.type === 'running').length, 20);
});
test('validate projects only expected fields and distinguishes missing and zero', () => {
  const x = model.validate(sample());
  a.deepEqual(x.daily[0], {date: '2026-03-01', sleep_minutes: 0});
  a.equal(x.activities[1].distance_km, 0);
  a.equal(x.activities[0].duration_minutes, undefined);
});
test('reject unsupported versions and bad dates, duplicate days, and invalid numeric fields', () => {
  a.throws(() => model.validate({...sample(), schema_version: 2}), /version 1/);
  a.throws(() => model.validate({...sample(), window: {start: '2026-02-30', end: '2026-03-03'}}), /date range/);
  a.throws(() => model.validate({...sample(), daily: [sample().daily[0], sample().daily[0]]}), /duplicate/);
  a.throws(() => model.validate({...sample(), daily: [{date: '2026-03-01', sleep_score: 101}]}), /numeric/);
  a.throws(() => model.validate({...sample(), activities: [{date: '2026-03-03', type: 'running'}]}), /activity/);
});
test('date/activity filters preserve recovery data and exclude impossible ranges', () => {
  const x = model.validate(sample());
  const selection = model.filter(x, '2026-03-01', '2026-03-02', 'strength_training');
  a.equal(selection.activities.length, 1);
  a.equal(selection.daily.length, 1);
  a.equal(model.filter(x, '2026-03-03', '2026-03-02'), null);
});
test('chart keeps wellness gaps and unknown activity durations separate from zero', () => {
  const x = model.validate(sample());
  const selection = model.filter(x, '2026-03-01', '2026-03-02');
  a.deepEqual(model.trend(selection, 'sleep_minutes').points.map((p) => p.value), [0, null]);
  a.deepEqual(model.trend(selection, 'training').points.map((p) => p.value), [45, null]);
  const partial = model.validate({...sample(), warnings: ['Activity retrieval incomplete'], activities: []});
  a.deepEqual(model.trend(model.filter(partial, '2026-03-01', '2026-03-02'), 'training').points.map((p) => p.value), [null, null]);
  const completeEmpty = model.validate({...sample(), activities: []});
  a.deepEqual(model.trend(model.filter(completeEmpty, '2026-03-01', '2026-03-02'), 'training').points.map((p) => p.value), [0, 0]);
});
test('CSV uses allowlisted columns, preserves zero, and neutralizes formula text', () => {
  const csv = model.workoutCSV([{date: '2026-03-01', type: ' =evil()', duration_minutes: 0, other: 'omit'}], 'garmin');
  a.match(csv, /duration_minutes/);
  a.match(csv, /' =evil\(\)/);
  a.match(csv, /"0"/);
  a.match(csv, /"garmin"/);
  a.doesNotMatch(csv, /omit/);
});
const comparisonSample = () => model.validate({
  schema_version: 1, source: 'synthetic', generated_at: '2026-03-05T12:00:00Z',
  window: {start:'2026-03-01', end:'2026-03-04'},
  daily: [
    {date:'2026-03-01',sleep_minutes:360,hrv_ms:44}, {date:'2026-03-02',sleep_minutes:420,hrv_ms:42},
    {date:'2026-03-03',sleep_minutes:420,hrv_ms:45}, {date:'2026-03-04',sleep_minutes:480,hrv_ms:43},
  ],
  activities: [
    {date:'2026-03-01',type:'running',duration_minutes:40},
    {date:'2026-03-02',type:'cycling',duration_minutes:45},
    {date:'2026-03-03',type:'running',duration_minutes:20},
    {date:'2026-03-04',type:'running',duration_minutes:50},
  ],
  warnings: [],
});

test('period comparison matches previous dates, filters workouts only, and reports covered records', () => {
  const result = model.compare(comparisonSample(), '2026-03-03', '2026-03-04', 'running');
  a.deepEqual([result.previous.start, result.previous.end], ['2026-03-01', '2026-03-02']);
  a.deepEqual(result.deltas, {count: 1, duration: 30, sleep: 60, hrv: 1});
  a.equal(result.current.metrics.duration.recorded, 2);
  a.equal(result.current.metrics.sleep.recorded, 2);
});
test('period comparison with a partly covered prior window never uses the missing days as zero', () => {
  const result = model.compare(comparisonSample(), '2026-03-02', '2026-03-03', 'running');
  a.equal(result.previous.requestedDays, 2);
  a.equal(result.previous.coveredDays, 1);
  a.equal(result.previous.metrics.count.value, 1);
  a.deepEqual(result.deltas, {count: null, duration: null, sleep: null, hrv: null});
  const noPrior = model.compare(comparisonSample(), '2026-03-01', '2026-03-04');
  a.equal(noPrior.previous.metrics.count.value, null);
  a.equal(noPrior.previous.metrics.duration.value, null);
});
test('period comparison declines warning-marked or missing metric deltas but keeps true zero', () => {
  let d = comparisonSample();
  delete d.daily[2].hrv_ms;
  delete d.activities[0].duration_minutes;
  let p = model.compare(d, '2026-03-03', '2026-03-04', 'running');
  a.equal(p.deltas.duration, null);
  a.equal(p.deltas.hrv, null);
  a.equal(p.current.metrics.hrv.recorded, 1);
  a.equal(p.deltas.count, 1);
  a.equal(p.deltas.sleep, 60);
  p = model.compare(d, '2026-03-03', '2026-03-04', 'boxing');
  a.equal(p.deltas.count, 0);
  a.equal(p.deltas.duration, 0);
  d = comparisonSample();
  d.warnings.push('Activity fetching was incomplete');
  p = model.compare(d, '2026-03-03', '2026-03-04', 'running');
  a.equal(p.partial, true);
  a.deepEqual(p.deltas, {count: null, duration: null, sleep: null, hrv: null});
  a.equal(model.compare(d, '2026-03-04', '2026-03-03'), null);
});

test('daily calendar aligns Monday starts and distinguishes zero, gaps and values', () => {
  const selection = {start: '2026-05-04', end: '2026-05-06', partial: false,
    daily: [{date: '2026-05-04', steps: 0}, {date: '2026-05-06', steps: 4100}], activities: []};
  const heat = model.calendar(selection, 'steps');
  a.equal(heat.offset, 0);
  a.deepEqual(heat.points.map((p) => p.level), ['0', 'missing', '3']);
});
