const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/rhythms_page.py', 'utf8');
const context = vm.createContext({});
vm.runInContext(source.slice(source.indexOf('    function weeklyOxygen'), source.indexOf('    function renderTiles')), context);
vm.runInContext('avg = values => values.length ? values.reduce((a, b) => a + b, 0) / values.length : null', context);
const HALF_HOUR = 30 * 60 * 1000, DAY = 48 * HALF_HOUR;
const END = Date.UTC(2026, 0, 15);

// Two weeks of half-hours: 94% in the first one, 98% in the second.
function rows(hoursPerDay) {
  const out = [];
  for (let t = END - 14 * DAY; t < END; t += HALF_HOUR) {
    if ((t % DAY) / (2 * HALF_HOUR) >= hoursPerDay && t !== END - HALF_HOUR) continue;
    out.push({ bucket_start: new Date(t).toISOString(), avg_oxygen_saturation: t < END - 7 * DAY ? 94 : 98 });
  }
  return out;
}

test('each week is averaged on its own when the sock is always on', () => {
  assert.deepEqual({ ...context.weeklyOxygen(rows(24)) }, { o2Week: 98, o2Prior: 94 });
});

test('each week is averaged on its own when the sock is on half the day', () => {
  assert.deepEqual({ ...context.weeklyOxygen(rows(12)) }, { o2Week: 98, o2Prior: 94 });
});

test('no readings give no average', () => {
  assert.deepEqual({ ...context.weeklyOxygen([]) }, { o2Week: null, o2Prior: null });
});
