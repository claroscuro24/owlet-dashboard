const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('app/night_page.py', 'utf8').replace(/\\\\/g, '\\').replace(/\r/g, '');
const cut = (from, to) => source.slice(source.indexOf(from), source.indexOf(to));
const MINUTE = 60 * 1000;

function timeline(startMinute) {
  const context = vm.createContext({ BUCKET_SEC: 300, fmtClock: String, classify: () => 'light', encodeURIComponent });
  vm.runInContext(cut('    function renderTimeline', '    function renderQuality'), context);
  const bucketsFrom = Date.UTC(2026, 0, 10, 19, 0);
  const buckets = Array.from({ length: 144 }, (_, i) => ({ bucket_start: new Date(bucketsFrom + i * 5 * MINUTE).toISOString() }));
  const start = new Date(Date.UTC(2026, 0, 10, 19, startMinute));
  const html = context.renderTimeline({ start, end: new Date(Date.UTC(2026, 0, 11, 7, 0)) }, buckets);
  return (html.match(/flex:1;background:var\(--sleep-light\)/g) || []).length;
}

test('the timeline finds its readings when the night starts on a five-minute mark', () => {
  assert.equal(timeline(0), 144);
});

test('the timeline finds its readings when the night starts between marks', () => {
  assert.equal(timeline(3), 144);
});

test('a server error is reported as such, not as a night without data', async () => {
  const lede = { textContent: '' };
  let rendered = false;
  const context = vm.createContext({
    rollups: [], deviceName: '', O2: null, NIGHT: null, nightOffset: 0, document: { hidden: false },
    el: () => lede, render: () => { rendered = true; }, setInterval() {}, nightWindowFrom: () => ({}),
    window: { owletFetch: async () => ({ ok: false, status: 500, json: async () => ({ detail: 'error' }) }) },
  });
  vm.runInContext(source.slice(source.indexOf('    // An error reply'), source.lastIndexOf('    boot();')), context);
  await context.boot();
  assert.equal(rendered, false);
  assert.match(lede.textContent, /Could not load readings/);
});
