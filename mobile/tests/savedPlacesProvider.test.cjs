const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), ts = require('typescript'), vm = require('node:vm');
const settle = () => new Promise(resolve => setImmediate(resolve));
function harness(storage) {
  const slots = []; let cursor, pending = [];
  function load(path, modules) {
    const exports = {};
    vm.runInNewContext(ts.transpileModule(fs.readFileSync(path, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText, { exports, require: name => modules[name] });
    return exports;
  }
  const utils = load('src/utils/savedPlaces.ts', {});
  const { SavedPlacesProvider } = load('src/state/SavedPlacesProvider.tsx', {
    '@react-native-async-storage/async-storage': storage, '../utils/savedPlaces': utils,
    'react/jsx-runtime': { jsx: (type, props) => ({ props }) },
    react: {
      createContext: () => ({ Provider: 'Provider' }),
      useState: initial => { const i = cursor++; slots[i] ??= { value: initial }; return [slots[i].value, next => { slots[i].value = typeof next === 'function' ? next(slots[i].value) : next; }]; },
      useRef: initial => { const i = cursor++; slots[i] ??= { current: initial }; return slots[i]; },
      useEffect: (fn, deps) => { const i = cursor++, old = slots[i]; if (!old || deps.some((v, n) => v !== old.deps[n])) { slots[i] = { deps, cleanup: old?.cleanup }; pending.push(() => { slots[i].cleanup?.(); slots[i].cleanup = fn(); }); } },
    },
  });
  return () => { cursor = 0; const value = SavedPlacesProvider({ children: null }).props.value; const effects = pending; pending = []; effects.forEach(fn => fn()); return value; };
}
const place = { name: 'Cafe', lat: 40.7, lon: -74, properties: {} };
test('restores saved places, removes them, and persists bookmarks without walking estimates', async () => {
  let raw = JSON.stringify([place]);
  const render = harness({ getItem: async () => raw, setItem: async (_, value) => { raw = value; } });
  assert.equal(render().ready, false); await settle(); let value = render(); await settle();
  assert.equal(value.places.length, 1);
  value.toggle(place); render(); await settle(); assert.equal(JSON.parse(raw).length, 0);
  value = render(); value.toggle({ ...place, walk_min_1: 30 }); render(); await settle();
  assert.equal(JSON.parse(raw)[0].walk_min_1, undefined);
});
test('failed restore blocks writes until retry recovers the existing collection', async () => {
  let fail = true, writes = 0;
  const render = harness({ getItem: async () => { if (fail) throw Error(); return JSON.stringify([place]); }, setItem: async () => { writes++; } });
  render(); await settle(); let value = render();
  assert.equal(value.ready, false); assert.match(value.error, /restore/);
  value.toggle(place); render(); await settle(); assert.equal(writes, 0);
  fail = false; value.retry(); render(); await settle(); value = render();
  assert.equal(value.ready, true); assert.equal(value.places.length, 1);
});
test('failed save retains session changes and retry writes the latest collection', async () => {
  let fail = true, raw;
  const render = harness({ getItem: async () => null, setItem: async (_, value) => { if (fail) throw Error(); raw = value; } });
  render(); await settle(); let value = render(); await settle();
  value.toggle(place); render(); await settle(); value = render();
  assert.equal(value.places.length, 1); assert.match(value.error, /session/);
  fail = false; value.retry(); render(); await settle(); value = render();
  assert.equal(value.error, ''); assert.equal(JSON.parse(raw).length, 1);
});
