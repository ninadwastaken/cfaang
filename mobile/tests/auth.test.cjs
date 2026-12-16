const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), ts = require('typescript'), vm = require('node:vm');
function apiClient(fetch) {
  const exports = {};
  vm.runInNewContext(ts.transpileModule(fs.readFileSync('api.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, {
    exports, process: { env: { EXPO_PUBLIC_API_URL: 'https://api.example.test' } }, fetch, URLSearchParams, AbortController, setTimeout, clearTimeout,
  });
  return exports;
}
const tokenReply = { access_token: 'secret-test-token', token_type: 'Bearer', expires_at: new Date(Date.now() + 60000).toISOString() };
const p = { lat: 40.74, lon: -73.98 };
const response = { midpoint: p, radius: 5000, Spots: [], count: 0 };
test('signed-out searches never send requests; credentials go only to token endpoint', async () => {
  const calls = [];
  const api = apiClient(async (url, init) => { calls.push({ url, init }); return { ok: true, json: async () => url.endsWith('/token') ? tokenReply : response }; });
  await assert.rejects(api.getMeetingSpots(p, p, 'Cafés'), /Sign in/);
  assert.equal(calls.length, 0);
  await api.signIn(' alice ', 'private-password');
  assert.deepEqual(JSON.parse(calls[0].init.body), { username: 'alice', password: 'private-password', name: 'Meet Me app' });
  assert.equal(calls[0].init.headers.Authorization, undefined);
  await api.getMeetingSpots(p, p, 'Cafés');
  assert.equal(calls[1].init.headers.Authorization, 'Bearer secret-test-token');
  assert.equal(calls[1].init.body, undefined);
  await api.checkHealth().catch(() => {});
  assert.equal(calls[2].init.headers.Authorization, undefined);
});
test('authorization rejection clears the session and notifies the login gate', async () => {
  const api = apiClient(async url => url.endsWith('/token') ? { ok: true, json: async () => tokenReply } : { ok: false, status: 403, json: async () => ({ message: 'Forbidden' }) });
  let changes = 0; const unsubscribe = api.subscribeSession(() => changes++);
  await api.signIn('alice', 'password');
  await assert.rejects(api.getMeetingSpots(p, p, 'Cafés'), /Forbidden/);
  assert.equal(api.getSession(), null); assert.equal(changes, 2); unsubscribe();
});
test('logout revokes the current token and clears local session even on network failure', async () => {
  let deleted;
  const api = apiClient(async (_, init) => {
    if (init.method === 'DELETE') { deleted = init; throw new TypeError('offline'); }
    return { ok: true, json: async () => tokenReply };
  });
  await api.signIn('alice', 'password');
  await assert.rejects(api.signOut());
  assert.equal(deleted.headers.Authorization, 'Bearer secret-test-token');
  assert.equal(api.getSession(), null);
});
test('malformed and expired sign-in replies do not authenticate', async () => {
  for (const data of [{}, { ...tokenReply, expires_at: 'bad' }, { ...tokenReply, expires_at: '2020-01-01' }, { ...tokenReply, access_token: '' }]) {
    const api = apiClient(async () => ({ ok: true, json: async () => data }));
    await assert.rejects(api.signIn('alice', 'password'), /invalid sign-in/);
    assert.equal(api.getSession(), null);
  }
});
