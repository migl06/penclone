// Dependency checks (issue #60): what status reports, and that a Python step stops before it changes anything.
// A fake "Python" script stands in for a Python that lacks packages, so the test needs no Python at all.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const HOME = mkdtempSync(join(tmpdir(), 'penclone-env-'));
process.env.PENCLONE_HOME = HOME;
const C = await import('../lib/commands.js');
const E = await import('../lib/environment.js');

const skipWindows = process.platform === 'win32' && 'the fake Python is a shell script';

/** A script that answers the environment probe as if it were a Python with these packages. */
function fakePython(name, { version = [3, 12, 1], missing = [] } = {}) {
  const info = {
    executable: `/fake/${name}`, version,
    packages: Object.fromEntries(E.PACKAGES.map((p) => [p.name, { ok: !missing.includes(p.name), version: missing.includes(p.name) ? null : '1.0' }])),
  };
  const file = join(HOME, name);
  writeFileSync(file, `#!/bin/sh\necho '${JSON.stringify(info)}'\n`);
  chmodSync(file, 0o755);
  return file;
}

const profileFile = (name) => join(HOME, 'profiles', name, 'profile.json');
const sourcesOf = (name) => JSON.parse(readFileSync(profileFile(name), 'utf8')).sources.length;

before(() => {
  for (const [name, sources] of [['demo', [{ id: 'sample-v2', sheet: 'sample-v2', file: 'written.pdf' }]], ['empty', []]]) {
    mkdirSync(join(HOME, 'profiles', name), { recursive: true });
    writeFileSync(profileFile(name), JSON.stringify({ name, version: 1, languages: ['de'], sources, overrides: {} }));
  }
});
after(() => rmSync(HOME, { recursive: true, force: true }));

test('the fix names the install command of the detected system', () => {
  assert.equal(E.systemFix('darwin'), 'brew install python');
  assert.equal(E.systemFix('linux', 'debian '), 'sudo apt install python3 python3-venv');
  assert.equal(E.systemFix('linux', 'fedora '), 'sudo dnf install python3');
  assert.equal(E.systemFix('linux', 'arch '), 'sudo pacman -S python');
  assert.equal(E.systemFix('linux', 'opensuse-tumbleweed suse opensuse'), 'sudo zypper install python3');
  assert.match(E.systemFix('linux', 'someos '), /package manager/);
  assert.match(E.systemFix('win32'), /winget install Python/);
});

test('each pipeline step names what it needs', () => {
  const core = ['numpy', 'scipy', 'pillow'];
  const withPdf = [...core, 'pypdfium2'];
  assert.deepEqual(E.needsOf('pipeline/make_sheet.py', ['--out', 'a.pdf']).packages, []);
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['create', 'x']).packages, []);
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['list']).packages, []);
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['export', 'x', 'x.zip']).packages, []);
  const add = E.needsOf('pipeline/profiles.py', ['add-sample', 'x', '--pdf', 'w.PDF', '--manifest', 's.json']);
  assert.deepEqual(add.packages, withPdf);
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['add-sample', 'x', '--pdf', 'w.json', '--manifest', 's.json']).packages, core, 'a capture needs no PDF reader');
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['add-sample', 'x', '--pdf', 'w.png', '--manifest', 's.json']).packages, core);
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['build', 'demo']).packages, withPdf, 'demo has a PDF source');
  assert.deepEqual(E.needsOf('pipeline/profiles.py', ['build', 'nobody']).packages, core);
  assert.deepEqual(E.needsOf('tools/glyph_report.py', ['--profile', 'x']).packages, core);
  assert.deepEqual(E.needsOf('tools/glyph_report.py', ['--profile', 'x', '--sheet', 'a.png']).packages, [...core, 'matplotlib']);
  assert.deepEqual(E.needsOf('pipeline/scan_paper.py', ['--input', 'a.pdf']).packages, withPdf);
  assert.deepEqual(E.needsOf('pipeline/scan_paper.py', ['--input', 'a.png']).packages, core);
});

test('a Python without numpy: one problem with the fix, and the step stops before it starts', { skip: skipWindows }, () => {
  process.env.PYTHON = fakePython('py-no-numpy', { missing: ['numpy', 'scipy'] });
  const env = E.inspectEnvironment();
  const bad = env.problems.filter((p) => p.required);
  assert.deepEqual(bad.map((p) => p.part), ['python-packages']);
  assert.match(bad[0].say, /numpy, scipy/);
  assert.match(bad[0].fix, /-m pip install -r ".*requirements\.txt"/);
  assert.equal(env.python.source, 'PYTHON');
  const fails = (f) => { try { f(); } catch (e) { return e; } return assert.fail('should have thrown'); };
  const e = fails(() => C.python('pipeline/profiles.py', ['add-sample', 'demo', '--pdf', 'w.json', '--manifest', 's.json']));
  assert.match(e.message, /^Python packages numpy, scipy are missing; needed to import a written sample sheet\. Fix: /);
  assert.ok(!/Traceback|ModuleNotFoundError/.test(e.message));
  assert.equal(e.code, 'PENCLONE_ENVIRONMENT');
  writeFileSync(join(HOME, 'written.pdf'), '%PDF-1.4\n');
  writeFileSync(join(HOME, 'sheet.json'), JSON.stringify({ sheet: 'sample-v2', lines: [] }));
  const imported = fails(() => C.importSamples({ profile: 'demo', pdf: join(HOME, 'written.pdf'), manifest: join(HOME, 'sheet.json') }));
  assert.match(imported.message, /numpy/);
  assert.equal(sourcesOf('demo'), 1, 'profile untouched');
  // steps that need no package still run (the fake script just prints its answer)
  assert.match(C.python('pipeline/profiles.py', ['list']), /executable/);
});

test('a Python without pypdfium2 stops PDF import only; captures and PNG scans still run', { skip: skipWindows }, () => {
  process.env.PYTHON = fakePython('py-no-pdfium', { missing: ['pypdfium2'] });
  const env = E.inspectEnvironment();
  assert.deepEqual(env.problems.filter((p) => p.required).map((p) => p.part), ['python-packages']);
  assert.match(env.problems[0].say, /Python packages missing: pypdfium2/);
  const stops = () => { try { C.python('pipeline/profiles.py', ['add-sample', 'empty', '--pdf', 'w.pdf', '--manifest', 's.json']); } catch (e) { return e; } return assert.fail('should have thrown'); };
  assert.match(stops().message, /^Python package pypdfium2 is missing; needed to import a written sample sheet\. Fix: /);
  assert.match(C.python('pipeline/profiles.py', ['add-sample', 'empty', '--pdf', 'w.json', '--manifest', 's.json']), /executable/, 'a capture needs no PDF reader');
});

test('a Python that is too old, and a PYTHON that does not start', { skip: skipWindows }, () => {
  process.env.PYTHON = fakePython('py-old', { version: [3, 8, 10] });
  const old = E.inspectEnvironment().problems.find((p) => p.part === 'python');
  assert.match(old.say, /Python 3\.8\.10 is too old; penclone needs 3\.9 or newer/);
  process.env.PYTHON = join(HOME, 'does-not-exist');
  const gone = E.inspectEnvironment();
  assert.equal(gone.python.found, false);
  assert.match(gone.problems.find((p) => p.part === 'python').say, /PYTHON is set but ".*does-not-exist" does not start/);
  assert.throws(() => C.python('pipeline/profiles.py', ['build', 'demo']), /does not start\. It is needed to build a profile from its samples\. Fix: /);
});

test('status makes a missing piece the next step before the first import, never after', () => {
  const required = { problems: [{ part: 'python', required: true, say: 'Python 3 was not found.', fix: 'sudo apt install python3 python3-venv' }] };
  const st = C.status({ profile: 'empty', environment: required });
  assert.equal(st.next.id, 'fix-environment');
  assert.equal(st.next.cli, 'sudo apt install python3 python3-venv');
  assert.equal(st.ready, false);
  assert.equal(C.status({ profile: 'empty', environment: { problems: [] } }).next.id, 'write-samples');
  const optional = { problems: [{ part: 'platform', required: false, say: 'Windows is not tested yet.', fix: 'use WSL' }] };
  assert.equal(C.status({ profile: 'empty', environment: optional }).next.id, 'write-samples', 'optional problems never block');
});

test('the real status of this computer lists every part and never throws', () => {
  delete process.env.PYTHON;
  const st = C.status({ profile: 'empty' });
  assert.deepEqual(st.environment.packages.map((p) => p.name), ['numpy', 'scipy', 'pillow', 'pypdfium2', 'matplotlib']);
  assert.equal('poppler' in st.environment, false, 'poppler is no longer needed (#78)');
  assert.equal(st.environment.node.ok, true);
  assert.match(E.describeEnvironment(st.environment), /^Node \d+\./);
});

test('setup with PYTHON set does not make a second environment', { skip: skipWindows }, async () => {
  process.env.PYTHON = fakePython('py-no-pillow', { missing: ['pillow'] });
  const lines = [];
  const env = await E.setup({ log: (l) => lines.push(l) });
  assert.match(lines.join('\n'), /PYTHON is set, so penclone uses .*py-no-pillow/);
  assert.match(lines.join('\n'), /-m pip install -r/);
  assert.equal(env.ok, false);
});

test('setup with --python stops with the install command when that Python is missing or too old', { skip: skipWindows }, async () => {
  delete process.env.PYTHON;
  await assert.rejects(E.setup({ python: join(HOME, 'nothing-here') }), /Python 3 was not found \(".*nothing-here" does not start\)\. Fix: .*then run: penclone setup/);
  const old = join(HOME, 'old-python');
  writeFileSync(old, '#!/bin/sh\necho "3 8"\n');
  chmodSync(old, 0o755);
  await assert.rejects(E.setup({ python: old }), /Python 3\.8 is too old; penclone needs 3\.9 or newer/);
});
