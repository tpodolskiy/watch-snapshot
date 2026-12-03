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
