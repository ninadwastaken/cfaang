const { test } = require('node:test');
const assert = require('node:assert/strict');
const ts = require('typescript');
const vm = require('node:vm');
const fs = require('node:fs');
const out = {};
vm.runInNewContext(ts.transpileModule(fs.readFileSync('src/utils/meetingCache.ts', 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS } }).outputText, { exports: out });
test('only reuses matching recent searches, and expires after five minutes', () => {
  const data = { Spots: [], count: 0, radius: 5000 };
  out.rememberMeeting('search-a', data, 1000);
  assert.equal(out.cachedMeeting('search-a', 2000), data);
  assert.equal(out.cachedMeeting('different-inputs', 2000), undefined);
  assert.equal(out.cachedMeeting('search-a', 301000), undefined);
  out.rememberMeeting('search-b', data, 400000);
  assert.equal(out.cachedMeeting('search-a', 400001), undefined);
  assert.equal(out.cachedMeeting('search-b', 400001), data);
});
