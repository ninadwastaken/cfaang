const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const vm = require('node:vm');
const fs = require('node:fs');
const exportsForTest = {};
vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/utils/savedPlaces.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, { exports: exportsForTest });
const { snapshotPlace, decodePlaces, placeKey } = exportsForTest;
const place = { name: 'Cafe', lat: 40.7, lon: -74, properties: { amenity: 'cafe' }, walk_min_1: 20, dist_1: 1000, gap: 3 };
test('snapshot excludes all search-specific distances and copies properties', () => {
  const saved = snapshotPlace(place);
  assert.deepEqual(Object.keys(saved).sort(), ['lat', 'lon', 'name', 'properties']);
  saved.properties.amenity = 'bar';
  assert.equal(place.properties.amenity, 'cafe');
});
test('saved places round trip and deduplicate without retaining search fields', () => {
  const saved = decodePlaces(JSON.stringify([place, place]));
  assert.equal(saved.length, 1);
  assert.equal(saved[0].walk_min_1, undefined);
  assert.equal(placeKey(saved[0]), placeKey(place));
});
test('invalid or corrupt storage cannot become navigable places', () => {
  for (const raw of ['{', '{}', '[null]', JSON.stringify([{ ...place, lat: 100 }]), JSON.stringify([{ ...place, properties: { a: 3 } }])]) assert.throws(() => decodePlaces(raw));
  assert.equal(decodePlaces(null).length, 0);
});
