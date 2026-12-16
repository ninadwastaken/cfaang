const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const vm = require('node:vm');
function load(file) {
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync(file, 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS },
  }).outputText, { exports, process: { env: {} }, require: name => load(path.resolve(path.dirname(file), name) + '.ts') });
  return exports;
}
const { encodeSearch, decodeSearch } = load('src/utils/savedSearch.ts');
const draft = { person1: { name: 'My map pin', lat: 40.74234567, lon: -73.98765432 },
  person2: { name: 'Grand Central', lat: 40.7527, lon: -73.9772 }, category: 'Parks', sort: 'closest', maxWalk: null, openNow: false };
test('restores both precise starting points, category, and sort across serialization', () => {
  assert.equal(JSON.stringify(decodeSearch(encodeSearch(draft))), JSON.stringify(draft));
});
test('ignores corrupt or incompatible saved searches instead of crashing startup', () => {
  for (const raw of [null, '', 'broken json', 'null', '{}', JSON.stringify({ version: 2, ...draft }),
    JSON.stringify({ version: 1, ...draft, category: 'invalid' }),
    JSON.stringify({ version: 1, ...draft, sort: 'invalid' }),
    JSON.stringify({ version: 1, ...draft, person1: { name: 'Outside area', lat: 42, lon: -74 } }),
    JSON.stringify({ version: 1, ...draft, person2: null })]) assert.equal(decodeSearch(raw), null);
});

test('restores new categories without breaking existing saved searches', () => {
  for (const category of ['Cafés', 'Parks', 'Museums', 'Restaurants', 'Bars', 'Libraries', 'Galleries']) {
    assert.equal(decodeSearch(encodeSearch({ ...draft, category })).category, category);
  }
});

test('restores every walking-limit choice with the rest of the saved search', () => {
  for (const maxWalk of [null, 15, 30, 45]) {
    const expected = { ...draft, maxWalk };
    assert.equal(JSON.stringify(decodeSearch(encodeSearch(expected))), JSON.stringify(expected));
  }
});
test('older saved searches migrate to Unlimited without losing locations or preferences', () => {
  const legacy = { ...draft };
  delete legacy.maxWalk;
  const restored = decodeSearch(JSON.stringify({ version: 1, ...legacy }));
  assert.equal(restored.maxWalk, null);
  assert.equal(restored.person1.lat, draft.person1.lat);
  assert.equal(restored.person2.lon, draft.person2.lon);
  assert.equal(restored.category, draft.category);
  assert.equal(restored.sort, draft.sort);
});
test('rejects unsupported or corrupt saved walking limits', () => {
  for (const maxWalk of [0, -1, '30', 20, {}, []]) {
    assert.equal(decodeSearch(JSON.stringify({ version: 1, ...draft, maxWalk })), null);
  }
});
test('restores the open-now filter and defaults older searches to any time', () => {
  for (const openNow of [true, false]) {
    assert.equal(JSON.stringify(decodeSearch(encodeSearch({ ...draft, openNow }))), JSON.stringify({ ...draft, openNow }));
  }
  const legacy = { version: 1, ...draft };
  delete legacy.openNow;
  assert.equal(decodeSearch(JSON.stringify(legacy)).openNow, false);
  for (const openNow of ['true', 1, null]) {
    assert.equal(decodeSearch(JSON.stringify({ version: 1, ...draft, openNow })), null);
  }
});
