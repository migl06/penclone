// The opt-in switch for experimental features (issue #67): what is off by default, what turns it on, and that
// help, the MCP tool list and the shared functions agree.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HOME = mkdtempSync(join(tmpdir(), 'penclone-exp-'));
process.env.PENCLONE_HOME = HOME;
delete process.env.PENCLONE_EXPERIMENTAL;
const C = await import('../lib/commands.js');
const X = await import('../lib/experimental.js');
const BIN = join(dirname(fileURLToPath(import.meta.url)), '..', 'bin', 'penclone.js');

before(() => {
  const dir = join(HOME, 'profiles', 'demo');
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'profile.json'), JSON.stringify({ name: 'demo', version: 1, languages: ['de'], sources: [], overrides: {} }));
});
after(() => rmSync(HOME, { recursive: true, force: true }));

const HABIT_TOOLS = ['list_habits', 'discover_habits', 'decide_habit', 'set_habits_enabled'];
const on = (v = '1') => ({ ...process.env, PENCLONE_HOME: HOME, PENCLONE_EXPERIMENTAL: v });
const off = () => { const e = { ...process.env, PENCLONE_HOME: HOME }; delete e.PENCLONE_EXPERIMENTAL; return e; };
const cli = (args, env) => spawnSync(process.execPath, [BIN, ...args], { env, encoding: 'utf8' });
const mcp = (messages, env) => spawnSync(process.execPath, [BIN, 'mcp'], { env, encoding: 'utf8', input: messages.map((m) => JSON.stringify(m)).join('\n') + '\n' })
  .stdout.trim().split('\n').map((l) => JSON.parse(l));
const rpc = (id, method, params) => ({ jsonrpc: '2.0', id, method, params });

test('the switch reads PENCLONE_EXPERIMENTAL and the --experimental flag', () => {
  for (const [v, want] of [['1', true], ['true', true], [' YES ', true], ['on', true], ['0', false], ['', false], ['no', false], [undefined, false]]) {
    assert.equal(X.experimentalEnabled({ PENCLONE_EXPERIMENTAL: v }), want, String(v));
  }
  assert.equal(process.env.PENCLONE_EXPERIMENTAL, undefined);
  assert.deepEqual(X.takeExperimentalFlag(['habit', 'list', 'demo', '--experimental']), ['habit', 'list', 'demo']);
  assert.equal(process.env.PENCLONE_EXPERIMENTAL, '1');
  delete process.env.PENCLONE_EXPERIMENTAL;
  assert.deepEqual(X.takeExperimentalFlag(['help']), ['help']);
  assert.equal(process.env.PENCLONE_EXPERIMENTAL, undefined, 'without the flag nothing is switched on');
});

test('habit review, scan import and glyph set v3 refuse to run while the switch is off', async () => {
  const refused = (f, what) => assert.throws(f, (e) => e.code === 'PENCLONE_EXPERIMENTAL'
    && e.message.startsWith(`${what} is experimental and off by default (`) && /PENCLONE_EXPERIMENTAL=1 \(or add --experimental/.test(e.message), what);
  for (const f of [() => C.listHabits({ profile: 'demo' }), () => C.setHabitsEnabled({ profile: 'demo', enabled: false }),
    () => C.discoverHabits({ profile: 'demo' }), () => C.decideHabit({ profile: 'demo', id: 'x', decision: 'adopt' }),
    () => C.inspectHabit({ profile: 'demo', id: 'x' }),
    () => C.correctHabitOccurrence({ profile: 'demo', id: 'x', occurrenceId: 'y', classification: 'uncertain' })]) refused(f, 'handwriting habit review');
  writeFileSync(join(HOME, 'scan.png'), 'x');
  writeFileSync(join(HOME, 'sheet.json'), '{}');
  refused(() => C.importSamples({ profile: 'demo', pdf: join(HOME, 'scan.png'), manifest: join(HOME, 'sheet.json') }), 'scanned sample import');
  refused(() => C.importNotes({ profile: 'demo', file: join(HOME, 'scan.png'), text: join(HOME, 'sheet.json') }), 'import of your own notes');
  const v3 = await C.render({ text: 'a', profile: 'demo', glyphSet: 'v3', out: join(HOME, 'v3.pdf') }).then(() => null, (e) => e);
  assert.equal(v3?.code, 'PENCLONE_EXPERIMENTAL');
  assert.match(v3.message, /^glyph set v3 is experimental and off by default \(/);
});

test('with the switch on the same calls run', () => {
  process.env.PENCLONE_EXPERIMENTAL = '1';
  try {
    assert.deepEqual(C.listHabits({ profile: 'demo' }), { profile: 'demo', enabled: true, findings: [] });
    assert.equal(C.setHabitsEnabled({ profile: 'demo', enabled: false }).enabled, false);
    assert.throws(() => C.importSamples({ profile: 'demo', pdf: join(HOME, 'scan.png'), manifest: join(HOME, 'sheet.json') }),
      (e) => e.code !== 'PENCLONE_EXPERIMENTAL', 'passes the gate (it then fails on the fake file, not on the switch)');
  } finally { delete process.env.PENCLONE_EXPERIMENTAL; }
});

test('default help stays short and full help lists experimental features apart, with their limits', () => {
  const plain = cli(['help'], off()).stdout;
  assert.doesNotMatch(plain, /penclone habit|v3\b|scanned sample import|own notes/);
  const enabled = cli(['help'], on()).stdout;
  assert.match(enabled, /Experimental \(on because PENCLONE_EXPERIMENTAL=1 or --experimental is set\):/);
  assert.match(enabled, /penclone habit list\|discover/);
  const full = cli(['help', '--all'], off()).stdout;
  for (const text of [full, cli(['--experimental', 'help', '--all'], off()).stdout, cli(['help', '--experimental', '--all'], off()).stdout]) {
    assert.match(text, /Experimental \(requires PENCLONE_EXPERIMENTAL=1 or --experimental\):/);
    assert.match(text, /penclone habit list\|discover[^\n]*handwriting habit review: advisory only/);
    assert.match(text, /scanned sample import: print handwriting only[^\n]*no timing, pressure or tilt/);
    assert.match(text, /penclone import NAME NOTES\.pdf --text NOTES\.txt +import of your own notes: print handwriting/);
    assert.match(text, /--glyph-set v3 +glyph set v3: /);
  }
  for (const run of [cli(['help', '--all'], on()), cli(['--experimental', 'help', '--all'], off())]) {
    const text = run.stdout;
    assert.match(text, /\nExperimental \(requires PENCLONE_EXPERIMENTAL=1 or --experimental\):\n/);
    assert.match(text, /penclone habit list\|discover[^\n]*handwriting habit review: advisory only/);
    assert.match(text, /scanned sample import: print handwriting only[^\n]*no timing, pressure or tilt/);
    assert.match(text, /penclone import NAME NOTES\.pdf --text NOTES\.txt +import of your own notes: print handwriting/);
    assert.match(text, /--glyph-set v3 +glyph set v3: /);
  }
  assert.ok(plain.trim().split('\n').length <= 18);
});

test('the command line explains the switch instead of running an experimental command', () => {
  const r = cli(['habit', 'list', 'demo'], off());
  assert.equal(r.status, 1);
  assert.match(r.stderr, /^penclone: handwriting habit review is experimental and off by default \(.*\)\. To use it anyway, set PENCLONE_EXPERIMENTAL=1/);
  assert.equal(r.stdout, '');
  const ok = cli(['habit', 'list', 'demo', '--experimental'], off());
  assert.equal(ok.status, 0, ok.stderr);
  assert.equal(JSON.parse(ok.stdout).profile, 'demo');
  assert.equal(cli(['habit', 'list', 'demo'], on()).status, 0);
  assert.equal(cli(['habit', 'list', 'demo'], on('0')).status, 1, 'PENCLONE_EXPERIMENTAL=0 stays off');
});

test('MCP: tool list, instructions and calls follow the switch', () => {
  const [, plainList, plainCall] = mcp([rpc(1, 'initialize', { protocolVersion: '2025-06-18' }), rpc(2, 'tools/list'),
    rpc(3, 'tools/call', { name: 'list_habits', arguments: { profile: 'demo' } })], off());
  const plainNames = plainList.result.tools.map((t) => t.name);
  for (const t of HABIT_TOOLS) assert.ok(!plainNames.includes(t), `${t} is hidden`);
  assert.ok(plainNames.includes('render_handwriting') && plainNames.includes('import_samples'));
  assert.ok(plainList.result.tools.every((t) => !('experimental' in t) && !('run' in t)));
  const imp = plainList.result.tools.find((t) => t.name === 'import_samples');
  assert.doesNotMatch(JSON.stringify(imp), /scan/i);
  assert.equal(plainCall.result.isError, true, 'a hidden tool does not run when called anyway');
  assert.match(plainCall.result.content[0].text, /^penclone: handwriting habit review is experimental and off by default/);

  const [init, onList, onCall] = mcp([rpc(1, 'initialize', { protocolVersion: '2025-06-18' }), rpc(2, 'tools/list'),
    rpc(3, 'tools/call', { name: 'list_habits', arguments: { profile: 'demo' } })], on());
  const onNames = onList.result.tools.map((t) => t.name);
  for (const t of HABIT_TOOLS) assert.ok(onNames.includes(t), `${t} is listed`);
  assert.match(JSON.stringify(onList.result.tools.find((t) => t.name === 'import_samples')), /experimental scan as PDF\/image/);
  assert.match(init.result.instructions, /8\. Habit review/);
  assert.equal(onCall.result.isError, undefined);
  const [plainInit] = mcp([rpc(1, 'initialize', { protocolVersion: '2025-06-18' })], off());
  assert.doesNotMatch(plainInit.result.instructions, /Habit review|imported experimentally/);
  assert.equal(onNames.length - plainNames.length, HABIT_TOOLS.length, 'the switch adds the habit tools and nothing else');
});
