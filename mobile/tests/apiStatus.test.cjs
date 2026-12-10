const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const ts = require('typescript');
const vm = require('node:vm');

// Render the real component with native primitives and React hooks as boundaries.
function statusCard(api) {
  const states = [];
  let cursor, previousDeps, pendingEffect, cleanup;
  const element = (type, props) => ({ type, props });
  const modules = {
    'react/jsx-runtime': { jsx: element, jsxs: element },
    react: {
      useState: initial => {
        const index = cursor++;
        if (!(index in states)) states[index] = initial;
        return [states[index], value => { states[index] = typeof value === 'function' ? value(states[index]) : value; }];
      },
      useEffect: (effect, deps) => {
        if (!previousDeps || deps.some((value, index) => value !== previousDeps[index])) {
          previousDeps = deps;
          pendingEffect = effect;
        }
      },
    },
    'react-native': { Pressable: 'Pressable', Text: 'Text', View: 'View' },
    '../../api': api,
    './ui': { ui: {} },
  };
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/components/ApiStatus.tsx', 'utf8'), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  }).outputText, { exports, AbortController, Error, require: name => modules[name] });
  return {
    render() {
      cursor = 0;
      const tree = exports.default();
      if (pendingEffect) { cleanup?.(); cleanup = pendingEffect(); pendingEffect = undefined; }
      const nodes = [], words = [];
      function visit(node) {
        if (Array.isArray(node)) return node.forEach(visit);
        if (typeof node === 'string') words.push(node);
        if (!node || typeof node !== 'object') return;
        nodes.push(node);
        visit(node.props?.children);
      }
      visit(tree);
      return { text: words.join(''), button: nodes.find(node => node.type === 'Pressable') };
    },
    unmount() { cleanup?.(); },
  };
}
const settle = () => new Promise(resolve => setImmediate(resolve));

test('database failure preserves API success and retry recovers both statuses', async () => {
  let available = false;
  const card = statusCard({ checkHealth: async () => 'ok', checkReadiness: async () => {
    if (!available) throw new Error('Database offline');
    return 'ok';
  } });
  assert.equal(card.render().button.props.disabled, true);
  await settle();
  let view = card.render();
  assert.match(view.text, /API: Connected/);
  assert.match(view.text, /Database: Unavailable/);
  assert.match(view.text, /Database offline/);
  assert.match(view.text, /API is running.*database is unavailable/);
  assert.match(view.text, /Retry connection/);
  available = true;
  view.button.props.onPress();
  assert.equal(card.render().button.props.disabled, true);
  await settle();
  view = card.render();
  assert.match(view.text, /Database: Reachable/);
  assert.doesNotMatch(view.text, /Database offline/);
  assert.equal(view.button.props.disabled, false);
  card.unmount();
});

test('API failure leaves database unchecked and offers retry', async () => {
  const card = statusCard({ checkHealth: async () => { throw new Error('Server offline'); },
    checkReadiness: async () => assert.fail('must not check database after API failure') });
  card.render();
  await settle();
  const view = card.render();
  assert.match(view.text, /API: Unavailable/);
  assert.match(view.text, /Database: Not checked/);
  assert.match(view.text, /Retry connection/);
  card.unmount();
});

test('unmount aborts the active check and ignores its late result', async () => {
  let finish, signal;
  const card = statusCard({ checkHealth: activeSignal => {
    signal = activeSignal;
    return new Promise(resolve => { finish = resolve; });
  }, checkReadiness: async () => assert.fail('must not check after unmount') });
  card.render();
  card.unmount();
  assert.equal(signal.aborted, true);
  finish('ok');
  await settle();
  assert.match(card.render().text, /API: Checking/);
});
