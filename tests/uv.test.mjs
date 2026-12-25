// A private Python without a system Python (issue #79): which uv is chosen, that the download is checked against the pinned
// checksum, and that `penclone setup` falls back to it. No network: a local HTTP server stands in for GitHub, and a shell
// script stands in for uv and for Python, so the test needs neither.
import { test, before, after, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { delimiter, join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { gzipSync } from 'node:zlib';

const HOME = mkdtempSync(join(tmpdir(), 'penclone-uv-'));
process.env.PENCLONE_HOME = HOME;
const U = await import('../lib/uv.js');
const E = await import('../lib/environment.js');

const skipWindows = process.platform === 'win32' && 'the fakes are shell scripts';
const TARGET = 'x86_64-unknown-linux-gnu';

test('every supported computer maps to one pinned uv build', () => {
  assert.equal(U.uvTarget('linux', 'x64', true), 'x86_64-unknown-linux-gnu');
  assert.equal(U.uvTarget('linux', 'arm64', true), 'aarch64-unknown-linux-gnu');
  assert.equal(U.uvTarget('linux', 'x64', false), 'x86_64-unknown-linux-musl', 'Alpine has no glibc');
  assert.equal(U.uvTarget('linux', 'arm64', false), 'aarch64-unknown-linux-musl');
  assert.equal(U.uvTarget('darwin', 'arm64'), 'aarch64-apple-darwin');
  assert.equal(U.uvTarget('darwin', 'x64'), 'x86_64-apple-darwin');
  assert.equal(U.uvTarget('win32', 'x64'), 'x86_64-pc-windows-msvc');
  assert.equal(U.uvTarget('win32', 'arm64'), 'aarch64-pc-windows-msvc');
  assert.equal(U.uvTarget('linux', 'ia32'), null, '32-bit has no pinned build, so only a system Python works');
  assert.equal(U.uvTarget('freebsd', 'x64'), null);
  for (const [platform, arch] of [['linux', 'x64'], ['linux', 'arm64'], ['darwin', 'x64'], ['darwin', 'arm64'], ['win32', 'x64'], ['win32', 'arm64']]) {
    assert.ok(U.UV_ASSETS[U.uvTarget(platform, arch, true)], `${platform} ${arch}`);
    assert.ok(U.UV_ASSETS[U.uvTarget(platform, arch, false)], `${platform} ${arch} without glibc`);
  }
});

test('the pin is complete: version, Python minor version, and one SHA-256 per archive', () => {
  assert.match(U.UV_VERSION, /^\d+\.\d+\.\d+$/);
  assert.match(U.PRIVATE_PYTHON, /^3\.\d+$/);
  assert.equal(U.UV_RELEASE_URL, `https://github.com/astral-sh/uv/releases/download/${U.UV_VERSION}`);
  for (const [target, a] of Object.entries(U.UV_ASSETS)) {
    assert.match(a.sha256, /^[0-9a-f]{64}$/, target);
    assert.equal(a.file, `uv-${target}.${target.includes('windows') ? 'zip' : 'tar.gz'}`);
  }
  assert.equal(new Set(Object.values(U.UV_ASSETS).map((a) => a.sha256)).size, Object.keys(U.UV_ASSETS).length, 'no copy-paste duplicates');
});

// ---- fakes -----------------------------------------------------------------------------------------------------------------

const PROBE_JSON = JSON.stringify({
  executable: '/fake/python', version: [3, 12, 16],
  packages: Object.fromEntries(E.PACKAGES.map((p) => [p.name, { ok: true, version: '1.0' }])),
});

/** Shell tools the fakes use, so PATH can be reduced to a folder that holds no Python at all. */
const TOOLBOX = (() => {
  const dir = join(HOME, 'toolbox');
  mkdirSync(dir, { recursive: true });
  for (const tool of ['tar', 'mkdir', 'cp', 'chmod', 'cat', 'rm']) {
    const found = spawnSync('sh', ['-c', `command -v ${tool}`], { encoding: 'utf8' }).stdout?.trim();
    if (found) symlinkSync(found, join(dir, tool));
  }
  return dir;
})();
const toolbox = () => TOOLBOX;

/** What a Python answers: "3 12" for the version question, the probe for the environment, pip and venv succeed (or pip fails). */
const pythonScript = ({ version = '3 12', pipFails = false, pipSays = 'ERROR: no matching distribution (no wheels)' } = {}) => `#!/bin/sh
case "$1" in
  -m) case "$2" in
        venv) mkdir -p "$3/bin" && cp "$0" "$3/bin/python" && chmod +x "$3/bin/python";;
        pip) ${pipFails ? `echo "${pipSays}" >&2; exit 1` : 'exit 0'};;
      esac;;
  -c) case "$2" in
        *version_info\\[:3\\]*) echo '${PROBE_JSON}';;
        *) echo "${version}";;
      esac;;
esac
`;

/** A uv that only knows `--version` and `venv --python X --managed-python ... DIR`, which makes DIR hold a working "Python". */
const UV_SCRIPT = `#!/bin/sh
case "$1" in
  --version) echo "uv ${U.UV_VERSION}";;
  venv) for last; do :; done; mkdir -p "$last/bin" && cat > "$last/bin/python" <<'PY'
${pythonScript()}PY
        chmod +x "$last/bin/python"; echo "$@" > "$last/uv-args";;
  *) exit 2;;
esac
`;

/** tar.gz with `uv-TARGET/uv` made by the system tar, plus the matching asset table. */
function release(script = UV_SCRIPT) {
  const dir = mkdtempSync(join(HOME, 'release-'));
  mkdirSync(join(dir, `uv-${TARGET}`));
  writeFileSync(join(dir, `uv-${TARGET}`, 'uv'), script);
  chmodSync(join(dir, `uv-${TARGET}`, 'uv'), 0o755);
  assert.equal(spawnSync('tar', ['-cf', 'uv.tar', `uv-${TARGET}`], { cwd: dir }).status, 0);
  const bytes = gzipSync(readFileSync(join(dir, 'uv.tar')));
  const file = `uv-${TARGET}.tar.gz`;
  return { bytes, file, assets: { [TARGET]: { file, sha256: createHash('sha256').update(bytes).digest('hex') } } };
}

let server, base, served, requests;
before(async () => {
  requests = [];
  server = createServer((req, res) => {
    requests.push(req.url);
    if (!served || !req.url.endsWith(served.file)) { res.writeHead(404).end('no'); return; }
    res.writeHead(200).end(served.bytes);
  });
  await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
  base = `http://127.0.0.1:${server.address().port}`;
});
const originalPath = process.env.PATH;
afterEach(() => {
  process.env.PATH = originalPath;
  delete process.env.PYTHON;
  requests.length = 0;
  for (const f of ['venv', 'uv']) rmSync(join(HOME, f), { recursive: true, force: true });
});
after(async () => {
  await new Promise((ok) => server.close(ok));
  rmSync(HOME, { recursive: true, force: true });
});

const uvOptions = (rel) => ({ base, assets: rel.assets, target: TARGET });

// ---- the download -----------------------------------------------------------------------------------------------------------

test('uv is downloaded once, checked, unpacked into the data folder and reused', { skip: skipWindows }, async () => {
  process.env.PATH = toolbox();
  served = release();
  const home = join(HOME, 'uv');
  const lines = [];
  const exe = await U.ensureUv({ home, log: (l) => lines.push(l), ...uvOptions(served) });
  assert.equal(exe, join(home, U.UV_VERSION, 'uv'));
  assert.match(lines.join('\n'), /Downloading uv .* from http:\/\/127\.0\.0\.1/);
  assert.match(spawnSync(exe, ['--version'], { encoding: 'utf8' }).stdout, new RegExp(`uv ${U.UV_VERSION}`));
  assert.deepEqual(readdirSync(home), [U.UV_VERSION], 'no temporary folder is left behind');
  assert.equal(requests.length, 1);
  assert.equal(await U.ensureUv({ home, ...uvOptions(served) }), exe);
  assert.equal(requests.length, 1, 'a second call does not download again');
});

test('unpacking does not restore the owners of the archive (root in a user namespace cannot)', { skip: skipWindows }, async () => {
  const path = toolbox();
  const real = spawnSync('/bin/sh', ['-c', 'command -v tar'], { encoding: 'utf8' }).stdout.trim();
  const bin = mkdtempSync(join(HOME, 'tar-'));
  writeFileSync(join(bin, 'tar'), `#!/bin/sh\ncase " $* " in *" -o "*) exec ${real} "$@";; esac\necho "Cannot change ownership" >&2; exit 2\n`);
  chmodSync(join(bin, 'tar'), 0o755);
  served = release();
  process.env.PATH = `${bin}${delimiter}${path}`;
  await U.ensureUv({ home: join(HOME, 'uv'), ...uvOptions(served) });
});

test('a download with the wrong checksum is refused and leaves nothing behind', { skip: skipWindows }, async () => {
  process.env.PATH = toolbox();
  const real = release();
  served = { ...release('#!/bin/sh\necho "uv 9.9.9, not what was pinned"\n'), file: real.file };
  const home = join(HOME, 'uv');
  await assert.rejects(U.ensureUv({ home, base, assets: real.assets, target: TARGET }), /wrong checksum \(expected [0-9a-f]{64}, got [0-9a-f]{64}\); it was discarded/);
  assert.equal(existsSync(join(home, U.UV_VERSION)), false);
  assert.deepEqual(existsSync(home) ? readdirSync(home) : [], []);
});

test('no network and a missing release give one clear sentence', async () => {
  const rel = release();
  served = null;
  const offline = () => Promise.reject(Object.assign(new TypeError('fetch failed'), { cause: new Error('getaddrinfo ENOTFOUND github.com') }));
  await assert.rejects(U.ensureUv({ home: join(HOME, 'uv'), base, assets: rel.assets, target: TARGET, fetchImpl: offline }), /could not download http:\/\/127\.0\.0\.1.*getaddrinfo ENOTFOUND github\.com/);
  await assert.rejects(U.ensureUv({ home: join(HOME, 'uv'), base, assets: rel.assets, target: TARGET }), /could not download .*HTTP 404/);
  await assert.rejects(U.ensureUv({ home: join(HOME, 'uv'), target: null }), /no pinned uv build for/);
});

// ---- penclone setup ---------------------------------------------------------------------------------------------------------

function fakeSystemPython(options) {
  const bin = mkdtempSync(join(HOME, 'bin-'));
  writeFileSync(join(bin, 'python3'), pythonScript(options));
  chmodSync(join(bin, 'python3'), 0o755);
  return bin;
}

test('setup with no Python on the computer installs a private one with uv', { skip: skipWindows }, async () => {
  process.env.PATH = toolbox();
  served = release();
  const lines = [];
  const env = await E.setup({ log: (l) => lines.push(l), uvOptions: uvOptions(served) });
  const said = lines.join('\n');
  assert.match(said, /Python 3 was not found\. penclone sets up a private Python instead\./);
  assert.match(said, /Downloading uv/);
  assert.match(said, /Installing Python 3\.12 with uv/);
  assert.equal(env.ok, true);
  assert.equal(env.python.source, 'private environment');
  const args = readFileSync(join(HOME, 'venv', 'uv-args'), 'utf8');
  assert.match(args, new RegExp(`--python ${U.PRIVATE_PYTHON.replace('.', '\\.')} --managed-python --seed --no-config`), 'the pinned Python, never a system one');
  assert.ok(existsSync(join(HOME, 'uv', U.UV_VERSION, 'uv')));
  assert.equal(E.pythonCommand().source, 'private environment', 'the private environment is what runs from now on');
});

test('setup uses the system Python when it is fine and downloads nothing', { skip: skipWindows }, async () => {
  process.env.PATH = `${fakeSystemPython()}${delimiter}${toolbox()}`;
  served = release();
  const env = await E.setup({ uvOptions: uvOptions(served) });
  assert.equal(env.ok, true);
  assert.equal(requests.length, 0);
  assert.equal(existsSync(join(HOME, 'uv')), false);
});

test('a Python that is too old or too new for the wheels is replaced by the private one', { skip: skipWindows }, async () => {
  served = release();
  process.env.PATH = `${fakeSystemPython({ version: '3 8' })}${delimiter}${toolbox()}`;
  let lines = [];
  assert.equal((await E.setup({ log: (l) => lines.push(l), uvOptions: uvOptions(served) })).ok, true);
  assert.match(lines.join('\n'), /Python 3\.8 is too old; penclone needs 3\.9 or newer\. penclone sets up a private Python instead\./);
  rmSync(join(HOME, 'venv'), { recursive: true, force: true });
  process.env.PATH = `${fakeSystemPython({ pipFails: true })}${delimiter}${toolbox()}`;
  lines = [];
  assert.equal((await E.setup({ log: (l) => lines.push(l), uvOptions: uvOptions(served) })).ok, true, 'pip found no wheels, the private Python is the way out');
  assert.match(lines.join('\n'), /The system Python could not be used \(pip could not install the packages/);
  assert.match(lines.join('\n'), /no matching distribution \(no wheels\)/, 'the reason pip gave is not hidden');
});

test('a full disk is named as the cause, and no second download is tried (#152)', { skip: skipWindows }, async () => {
  served = release();
  for (const pipSays of ['ERROR: Could not install packages due to an OSError: [Errno 28] No space left on device', 'OSError: [Errno 122] Disk quota exceeded']) {
    process.env.PATH = `${fakeSystemPython({ pipFails: true, pipSays })}${delimiter}${toolbox()}`;
    await assert.rejects(E.setup({ uvOptions: uvOptions(served) }), (e) => {
      assert.match(e.message, /^The disk is full: .*Fix: free some space .*then run: penclone setup$/);
      assert.doesNotMatch(e.message, /internet/);
      return true;
    });
    assert.equal(requests.length, 0);
    assert.equal(existsSync(join(HOME, 'venv')), false, 'no half-made environment');
  }
  // the same while the private Python is unpacked
  process.env.PATH = toolbox();
  served = release(`#!/bin/sh\ncase "$1" in --version) echo "uv ${U.UV_VERSION}";; *) echo "Disk quota exceeded (os error 122)" >&2; exit 2;; esac\n`);
  await assert.rejects(E.setup({ uvOptions: uvOptions(served) }), /^Error: The disk is full: /);
});

test('--managed skips the system Python, --python never downloads, and the two exclude each other', { skip: skipWindows }, async () => {
  served = release();
  process.env.PATH = `${fakeSystemPython()}${delimiter}${toolbox()}`;
  assert.equal((await E.setup({ managed: true, uvOptions: uvOptions(served) })).python.source, 'private environment');
  assert.equal(requests.length, 1, 'uv was fetched although the system Python is fine');
  await assert.rejects(E.setup({ python: 'python3', managed: true }), /exclude each other/);
  rmSync(join(HOME, 'venv'), { recursive: true, force: true });
  requests.length = 0;
  await assert.rejects(E.setup({ python: join(HOME, 'nothing-here'), uvOptions: uvOptions(served) }), /Python 3 was not found \(".*nothing-here" does not start\)\. Fix: /);
  assert.equal(requests.length, 0, 'a named Python is used or refused, never replaced');
});

test('offline with no usable Python: both reasons, and the ways out', { skip: skipWindows }, async () => {
  process.env.PATH = toolbox();
  served = null;
  await assert.rejects(
    E.setup({ uvOptions: { ...uvOptions(release()), fetchImpl: () => Promise.reject(new TypeError('fetch failed', { cause: new Error('getaddrinfo ENOTFOUND github.com') })) } }),
    (e) => {
      assert.match(e.message, /^Python 3 was not found\. A private Python could not be set up: could not download .*ENOTFOUND github\.com/);
      assert.match(e.message, /connect to the internet and run `penclone setup` again, or install Python yourself/);
      assert.match(e.message, /--python PATH/);
      return true;
    },
  );
  assert.equal(existsSync(join(HOME, 'venv')), false, 'no half-made environment');
});

test('status points to `penclone setup` when Python is missing, because setup can now fix it', { skip: skipWindows }, () => {
  process.env.PATH = toolbox();
  const python = E.inspectEnvironment().problems.find((p) => p.part === 'python');
  assert.equal(python.say, 'Python 3 was not found.');
  assert.equal(python.fix, U.uvTarget() ? 'penclone setup' : E.systemFix());
});
