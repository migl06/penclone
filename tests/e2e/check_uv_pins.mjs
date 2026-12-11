// Compares the pinned uv checksums in lib/uv.js with the `sha256.sum` that the uv release publishes (issue #79).
// Needs network access; CI runs it so that a typo in the table fails here, also for the targets CI cannot run on.
//
//   node tests/e2e/check_uv_pins.mjs
import assert from 'node:assert/strict';
import { UV_ASSETS, UV_RELEASE_URL, UV_VERSION } from '../../lib/uv.js';

const res = await fetch(`${UV_RELEASE_URL}/sha256.sum`, { signal: AbortSignal.timeout(60000) });
assert.ok(res.ok, `could not fetch ${UV_RELEASE_URL}/sha256.sum: HTTP ${res.status}`);
const published = new Map([...(await res.text()).matchAll(/^([0-9a-f]{64}) [ *](\S+)$/gm)].map(([, sum, file]) => [file, sum]));
for (const [target, { file, sha256 }] of Object.entries(UV_ASSETS)) {
  assert.equal(published.get(file), sha256, `${target}: ${file} differs from the uv ${UV_VERSION} release`);
}
console.log(`${Object.keys(UV_ASSETS).length} pinned checksums match the uv ${UV_VERSION} release`);
