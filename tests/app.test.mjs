// Commands, paper, pens, formats and the MCP server - with a synthetic profile in a temporary PENCLONE_HOME.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { prng } from '../engine/rng.js';
import { loadProfile } from '../engine/node.js';
import { loadLibrary, layout, outline, writingArea, resolvePaper, toXournal, toInkML, toExcalidraw, toSVG } from '../engine/index.js';

const HOME = mkdtempSync(join(tmpdir(), 'penclone-test-'));
process.env.PENCLONE_HOME = HOME;
process.env.PENCLONE_OUT = join(HOME, 'out');
const C = await import('../lib/commands.js');
const hasPython = !spawnSync('python3', ['-c', 'import numpy, PIL']).status;
const hasMatplotlib = spawnSync('python3', ['-c', 'import matplotlib']).status === 0;

function glyphs() {
  const r = prng(1), g = {};
  for (const ch of 'abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?-') {
    const top = /[A-Zbdfhklt0-9!?]/.test(ch) ? -0.62 : /[.,:;-]/.test(ch) ? -0.12 : -0.42;
    g[ch] = [0, 1].map(() => ({ adv: 0.3, s: [[[0.03, 0], [0.12 + r() * 0.02, top], [0.24, 0]]] }));
  }
  return g;
}

async function serveMcp(messages) {
  const p = spawn(process.execPath, [join(import.meta.dirname, '..', 'bin', 'penclone.js'), 'mcp'], { env: process.env });
  p.stdin.end(messages.map((m) => JSON.stringify(m)).join('\n') + '\n');
  let out = '';
  for await (const chunk of p.stdout) out += chunk;
  return Object.fromEntries(out.trim().split('\n').map((l) => JSON.parse(l)).map((m) => [m.id, m]));
}

before(() => {
  const d = join(HOME, 'profiles', 'demo');
  mkdirSync(d, { recursive: true });
  writeFileSync(join(d, 'profile.json'), JSON.stringify({ name: 'demo', version: 1, languages: ['de'], sources: [{ id: 'alphabet-v1', sheet: 'alphabet-v1' }], overrides: {} }));
  writeFileSync(join(d, 'glyphs.json'), JSON.stringify(glyphs()));
});
after(() => rmSync(HOME, { recursive: true, force: true }));

test('PNG output is made in Node: the page size at the dpi, one file per page, ink on white (#78)', async () => {
  mkdirSync(join(HOME, 'png'));
  const size = (file) => { const b = readFileSync(file); return [b.readUInt32BE(16), b.readUInt32BE(20)]; };
  const one = await C.render({ text: 'Hallo Welt § @', out: join(HOME, 'png', 'one.png'), allowMissing: true });
  assert.deepEqual(one.files.map((f) => f.split('/').pop()), ['one.png']);
  assert.deepEqual(size(one.files[0]), [1654, 2339], 'A4 at 200 dpi');
  assert.deepEqual([...readFileSync(one.files[0]).subarray(0, 4)], [0x89, 0x50, 0x4e, 0x47]);
  const blank = await C.render({ text: ' ', out: join(HOME, 'png', 'blank.png'), allowMissing: true });
  assert.notDeepEqual(readFileSync(one.files[0]), readFileSync(blank.files[0]), 'the handwriting is drawn');
  const many = await C.render({ text: 'Hallo Welt. '.repeat(900), out: join(HOME, 'png', 'many.png'), allowMissing: true });
  assert.ok(many.files.length > 1);
  assert.deepEqual(many.files.map((f) => f.split('/').pop().replace(/\d+/, 'N')), many.files.map(() => 'many-N.png'));
  for (const style of [{ pen: 'pencil', output: 'ipad' }, { paper: 'squared' }]) {
    const r = await C.render({ text: 'Hallo', out: join(HOME, 'png', `${style.pen ?? style.paper}.png`), allowMissing: true, ...style });
    assert.ok(readFileSync(r.files[0]).length > 1000, JSON.stringify(style));
  }
});

test('status: ready, with optional steps for preferences and missing common characters', () => {
  const st = C.status({ environment: { problems: [] } });           // independent of what this computer has installed
  assert.equal(st.profile, 'demo');
  assert.equal(st.ready, true);
  assert.equal(st.next.id, 'ready');
  assert.ok(st.missingCommonChars.includes('§'));
  assert.deepEqual(st.optional.map((x) => x.id).sort(), ['measure', 'missing-chars', 'preferences']);
});

test('several written sheets: status asks for a build when a sheet is newer than the glyphs; sources are listed', () => {
  const d = join(HOME, 'profiles', 'multi');
  try {
    mkdirSync(join(d, 'samples', 'sample-v2'), { recursive: true });
    mkdirSync(join(d, 'samples', 'sample-v2-2'), { recursive: true });
    writeFileSync(join(d, 'profile.json'), JSON.stringify({
      name: 'multi', version: 1, languages: ['de'], overrides: {},
      sources: [
        { id: 'sample-v2', sheet: 'sample-v2', file: 'written.pdf', pages: 3, sentences: 34, added: '2026-12-08', sha256: 'a'.repeat(64) },
        { id: 'sample-v2-2', sheet: 'sample-v2', file: 'written.pdf', pages: 1, sentences: 10, added: '2026-12-09' },
      ],
    }));
    writeFileSync(join(d, 'samples', 'sample-v2', 'sheet.json'), '{}');
    writeFileSync(join(d, 'glyphs-v2.json'), JSON.stringify(glyphs()));
    writeFileSync(join(d, 'layout.json'), '{}');
    writeFileSync(join(d, 'samples', 'sample-v2-2', 'sheet.json'), '{}');
    const env = { environment: { problems: [] } };
    const old = new Date(Date.now() - 60000);
    utimesSync(join(d, 'glyphs-v2.json'), old, old);
    assert.equal(C.status({ profile: 'multi', ...env }).next.id, 'build', 'the second sheet is newer than the glyphs');
    const now = new Date(Date.now() + 5000);
    utimesSync(join(d, 'glyphs-v2.json'), now, now);
    assert.equal(C.status({ profile: 'multi', ...env }).next.id, 'ready');
    const r = C.listSources({ profile: 'multi' });
    assert.deepEqual(r.sources.map((x) => [x.id, x.sheet, x.sentences]), [['sample-v2', 'sample-v2', 34], ['sample-v2-2', 'sample-v2', 10]]);
    assert.equal(r.sources[0].sha256, 'aaaaaaaaaaaa', 'only a short hash is shown');
    assert.throws(() => C.removeSource({ profile: 'multi', id: 'sample-v2-2' }), /explicit user confirmation/);
    assert.ok(existsSync(join(d, 'samples', 'sample-v2-2')), 'nothing removed without confirmation');
  } finally { rmSync(d, { recursive: true, force: true }); }
});

test('status recommends a guided sheet for characters with few variants; sample-sheet --next writes it (#64)', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const d = join(HOME, 'profiles', 'guided');
  const env = { environment: { problems: [] } };
  const step = (id) => C.status({ profile: 'guided', ...env }).optional.find((x) => x.id === id);
  const library = (n, but = {}, chars = C.BASIC_CHARS) => writeFileSync(join(d, 'glyphs-v2.json'), JSON.stringify(Object.fromEntries(
    [...chars].map((c) => [c, Array(but[c] ?? n).fill({ adv: 0.3, s: [[[0, 0], [0.1, -0.4]]] })]).filter(([, v]) => v.length))));
  try {
    mkdirSync(join(d, 'samples', 'sample-v2'), { recursive: true });
    writeFileSync(join(d, 'profile.json'), JSON.stringify({ name: 'guided', version: 1, languages: ['de'], overrides: {}, sources: [{ id: 'sample-v2', sheet: 'sample-v2' }] }));
    writeFileSync(join(d, 'samples', 'sample-v2', 'sheet.json'), JSON.stringify({ lines: [{ page: 1, text: 'wwwwwwwwwwww' }] }));
    library(6, { Q: 2, e: 5, '§': 0 });
    assert.equal(C.status({ profile: 'guided', ...env }).thinCommonChars, 'eQ§');
    assert.match(step('more-samples').cli, /sample-sheet --next --profile guided/);
    const out = join(HOME, 'more.pdf');
    const sheet = C.sampleSheet({ out, profile: 'guided', next: true });
    const manifest = JSON.parse(readFileSync(sheet.manifest, 'utf8')), text = manifest.lines.map((l) => l.text).join(' ');
    assert.ok(manifest.guided && manifest.sheet === 'sample-v2' && manifest.minutes <= 15, sheet.output);
    assert.ok(/Q/.test(text) && /§/.test(text), text);
    assert.match(readFileSync(out, 'latin1'), new RegExp(`About ${manifest.minutes} minutes? in total`));
    library(8, { w: 1 });
    assert.equal(step('more-samples'), undefined);
    assert.match(step('stuck-chars').cli, /--chars 'w'/);
    assert.throws(() => C.sampleSheet({ out, profile: 'guided', next: true }), /no further sentences are needed/);
    assert.throws(() => C.sampleSheet({ out, profile: 'demo', next: true }), /first sample sheet/);
    assert.throws(() => C.sampleSheet({ out, profile: 'guided', next: true, chars: '§' }), /chooses its own sentences/);
    const py = JSON.parse(spawnSync('python3', ['-c', 'import json, guided_sheet as g; print(json.dumps([g.COMMON, g.FREQUENT, sorted(g.SETS), g.MIN[True], g.MIN[False], *g.STUCK]))'],
      { cwd: join(import.meta.dirname, '..', 'pipeline'), encoding: 'utf8' }).stdout);
    assert.deepEqual(py[2], C.SHEET_LANGUAGES);
    for (const lang of C.SHEET_LANGUAGES) {
      assert.deepEqual([[...py[0][lang]].sort(), py[1][lang]], [[...C.LANGUAGE_CHARS[lang].common].sort(), C.LANGUAGE_CHARS[lang].frequent], lang);
    }
    assert.deepEqual(py.slice(3), [C.MIN_VARIANTS.frequent, C.MIN_VARIANTS.other, C.STUCK.written, C.STUCK.share], 'status and the sheet use the same limits');
    // English: its own characters and sentences
    const profile = (languages) => writeFileSync(join(d, 'profile.json'), JSON.stringify({ name: 'guided', version: 1, languages, overrides: {}, sources: [{ id: 'sample-v2', sheet: 'sample-v2' }] }));
    profile(['en']);
    library(6, { Q: 2, y: 5, v: 3, $: 0 }, C.LANGUAGE_CHARS.en.common);
    const st = C.status({ profile: 'guided', ...env });
    assert.deepEqual([st.thinCommonChars, st.missingCommonChars], ['yQ$', '$'], 'no umlauts, ß, „ or §');
    assert.match(step('more-samples').cli, /sample-sheet --next --profile guided/);
    const en = JSON.parse(readFileSync(C.sampleSheet({ out, profile: 'guided', next: true }).manifest, 'utf8')), said = en.lines.map((l) => l.text).join(' ');
    assert.ok(en.guided && en.lang === 'en' && en.minutes <= 15 && /Q/.test(said) && /\$/.test(said) && !/[äöüß„§]/i.test(said), said);
    assert.match(readFileSync(out, 'latin1'), new RegExp(`About ${en.minutes} minutes? in total`));
    const { startCapture } = await import('../lib/capture.js');
    const c = await startCapture({ profile: 'guided', next: true, port: 0, host: '127.0.0.1' });
    try {
      assert.deepEqual((await (await fetch(c.url + 'sheet.json')).json()).lines, en.lines, 'the capture page shows the same sheet');
    } finally { c.stop(); }
    profile(['fr']);
    assert.equal(step('more-samples'), undefined, 'no sentences in this language');
  } finally { rmSync(d, { recursive: true, force: true }); }
});

test('auto is the combined library when experimental glyph sets are present', () => {
  const d = join(HOME, 'profiles', 'demo');
  for (const file of ['glyphs.json', 'glyphs-v2.json', 'glyphs-v3.json']) {
    writeFileSync(join(d, file), JSON.stringify(glyphs()));
  }
  writeFileSync(join(d, 'report-v3.json'), JSON.stringify({ render_model: {
    glyph_top: { 'e@medial': { n: 8, range: [0.3, 0.4] } },
    pair_top_delta: { 'e>n@medial>final': { n: 8, range: [0.1, 0.2] } },
  } }));
  assert.equal(loadProfile('demo').glyphSet, 'combined');
  assert.equal(loadProfile('demo', { glyphSet: 'v1' }).glyphSet, 'v1');
  assert.deepEqual(loadProfile('demo', { glyphSet: 'v3' }).glyphFiles, ['glyphs-v3.json']);
  assert.equal(loadProfile('demo', { glyphSet: 'v3' }).renderModel.pair_top_delta['e>n@medial>final'].n, 8);
  assert.equal(loadProfile('demo', { glyphSet: 'v3' }).renderModel.glyph_top['e@medial'].n, 8);
  assert.deepEqual(C.listProfiles()[0].glyphs, ['glyphs.json', 'glyphs-v2.json', 'glyphs-v3.json']);
});

test('the combined library is the same kind for every profile: sentence letters, thin characters filled up (#65)', async () => {
  const g = (n, x, more = {}) => Array.from({ length: n }, (_, i) => ({ adv: 0.3, s: [[[x + i / 100, 0], [0.12, -0.42], [0.24, 0]]], ...more }));
  const cuts = { a: g(4, 0, { id: 7, nx: 8, pos: 'initial' }), b: g(1, 0, { id: 8 }) };
  const chars = { a: g(3, 0.05), b: [...cuts.b, ...g(1, 0.05, { id: 8 })], '@': g(3, 0.05, { id: 9 }) };
  const v1 = { a: g(3, 0.1), b: g(3, 0.1), Q: g(3, 0.1) };
  const kinds = {
    new: [{ 'glyphs-combined.json': cuts, 'glyphs-chars.json': chars }, { a: 4, b: 2, '@': 3 }],
    unbuilt: [{ 'glyphs-v2.json': cuts, 'glyphs-chars.json': chars }, { a: 4, b: 2, '@': 3 }],
    sentences: [{ 'glyphs-combined.json': cuts, 'glyphs-v2.json': cuts }, { a: 4, b: 1 }],
    old: [{ 'glyphs.json': v1 }, { a: 3, b: 3, Q: 3 }],
    both: [{ 'glyphs.json': v1, 'glyphs-combined.json': cuts, 'glyphs-chars.json': chars }, { a: 4, b: 5, Q: 3, '@': 3 }],
    fitted: [{ 'glyphs.json': v1, 'glyphs-v2.json': v1, 'glyphs-combined.json': cuts, 'glyphs-v3.json': { ...v1, b: g(6, 0.2) } }, { a: 4, b: 7, Q: 3 }],
  };
  try {
    for (const [name, [files, want]] of Object.entries(kinds)) {
      const d = join(HOME, 'combined', name);
      mkdirSync(d, { recursive: true });
      writeFileSync(join(d, 'profile.json'), JSON.stringify({ name, version: 1, sources: [] }));
      for (const [f, json] of Object.entries(files)) writeFileSync(join(d, f), JSON.stringify(json));
      writeFileSync(join(d, 'layout.json'), JSON.stringify({ drift: { model: 'exponential', drift_sd: 0.2, range: 3 }, combined: { drift_sd: 0.1 } }));
      const S = loadProfile(d, { glyphSet: 'combined' });
      assert.deepEqual(Object.fromEntries([...S.lib.chars].map(([c, vs]) => [c, vs.length])), want, name);
      assert.equal(S.layout.drift.sd, 0.1, 'the cuts carry the rest of the drift');
      assert.equal(loadProfile(d).layout.drift.sd, 0.1, 'auto is the combined library');
      if (files['glyphs.json']) assert.equal(loadProfile(d, { glyphSet: 'v1' }).layout.drift.sd, 0.2, 'the other libraries are drawn as before');
      const ids = [...S.lib.chars.values()].flat().filter((v) => v.id !== undefined);
      assert.equal(ids.length, name === 'old' ? 0 : 5, `${name}: only sentence letters keep their links`);
      const render = (out) => C.render({ text: 'ab ba ab', profile: d, glyphSet: 'combined', out: join(d, out) });
      if (name === 'unbuilt') {      // it loads (as `auto` would have to), but asking for it by name says what is missing
        await assert.rejects(render('out.svg'), /not built yet \(run: penclone profile build .*\)/);
        continue;
      }
      const r = await render('out.svg');
      assert.equal(r.glyphSet, 'combined');
      assert.deepEqual(r.missing, {});
      const again = await render('again.svg');
      assert.equal(readFileSync(r.files[0], 'utf8'), readFileSync(again.files[0], 'utf8'), 'deterministic');
      if (hasPython) {
        const py = spawnSync('python3', ['-c', 'import json, sys, profiles; print(json.dumps(profiles.combined_library({"_dir": sys.argv[1]})))', d],
          { cwd: join(import.meta.dirname, '..', 'pipeline'), encoding: 'utf8' });
        assert.deepEqual(JSON.parse(py.stdout), Object.fromEntries(S.lib.chars), `${name}: pipeline and engine build the same library`);
      }
    }
    assert.equal((await C.render({ text: 'ab', profile: 'demo', out: join(HOME, 'named.svg') })).glyphSet, 'combined', 'the result names the library');
    assert.throws(() => loadProfile('demo', { glyphSet: /** @type {any} */ ('constructor') }), /unknown glyph set/);
    if (hasPython) {
      const report = spawnSync('python3', [join(import.meta.dirname, '..', 'tools', 'glyph_report.py'), '--profile', 'demo', '--auto', 'combined'], { encoding: 'utf8' });
      assert.match(report.stdout, /auto renders with: combined/);
    }
  } finally {
    rmSync(join(HOME, 'combined'), { recursive: true, force: true });
  }
});

test('lined paper: baselines sit on the rules', () => {
  const lib = loadLibrary(glyphs());
  const doc = layout(lib, 'eins\nzwei\ndrei', { paper: 'lined-college', margin: [20, 20, 20, 20], baselineOffset: 0 });
  const rules = doc.pages[0].lines.map((l) => l.rule);
  assert.deepEqual(rules.map((r) => +r.toFixed(2)), [27.1, 34.2, 41.3]);
  // squared 5 mm: every second grid line (line distance at least the natural 8 mm)
  const area = writingArea(resolvePaper('squared'), { width: 210, height: 297, margin: [20, 20, 20, 20], lineSpacing: 8, xHeight: 2.5 });
  assert.equal(+(area.rules[1] - area.rules[0]).toFixed(6), 10);
  assert.equal(+(((area.rules[0] - 6) / 5) % 1).toFixed(6), 0);     // on a grid line
  // Lineatur 27: margin lines limit the writing
  const a27 = writingArea(resolvePaper('lin27'), { width: 210, height: 297, margin: [20, 10, 20, 10], lineSpacing: 8, xHeight: 2.5 });
  assert.ok(a27.left >= 20 && a27.right <= 190);
});

test('render with preferences, own parametric template and every format', async () => {
  C.setPreferences({ profile: 'demo', paper: 'dotted', pen: 'fineliner' });
  const out = join(HOME, 'a.pdf');
  const r = await C.render({ text: 'Hallo Welt § @', out });
  assert.equal(r.paper, 'dotted');
  assert.equal(r.pen, 'fineliner');
  assert.deepEqual(Object.keys(r.missing), ['§', '@']);
  assert.equal(r.confirmationRequired, true);
  assert.deepEqual(r.files, []);
  assert.equal(existsSync(out), false);
  assert.match(r.missingAdvice.ask_user, /Ask the user/);
  const allowed = await C.render({ text: 'Hallo Welt § @', out, allowMissing: true });
  assert.equal(allowed.confirmationRequired, undefined);
  assert.ok(existsSync(out));
  assert.ok(readFileSync(out).subarray(0, 8).toString().startsWith('%PDF-1.4'));
  C.addTemplate({ profile: 'demo', name: 'mein-block', type: 'lined', lineSpacing: '7mm', margins: ['left'] });
  const r2 = await C.render({ text: 'eins zwei', out: join(HOME, 'b.svg'), paper: 'mein-block' });
  assert.match(r2.paper, /own template/);
  assert.equal(r2.lineSpacingMm, 7);
  for (const f of ['xopp', 'inkml', 'excalidraw', 'svg']) {
    const r3 = await C.render({ text: 'eins zwei', out: join(HOME, `c.${f}`), output: f === 'svg' ? 'ipad' : 'paper' });
    assert.ok(existsSync(r3.files[0]), f);
  }
  assert.match(gunzipSync(readFileSync(join(HOME, 'c.xopp'))).toString(), /<xournal[\s\S]*<stroke tool="pen"/);
  assert.match(readFileSync(join(HOME, 'c.inkml'), 'utf8'), /<ink xmlns="http:\/\/www.w3.org\/2003\/InkML">[\s\S]*<trace /);
  assert.ok(JSON.parse(readFileSync(join(HOME, 'c.excalidraw'), 'utf8')).elements.some((e) => e.type === 'freedraw'));
  assert.match(readFileSync(join(HOME, 'c.svg'), 'utf8'), /<path fill="#111111" stroke="none"/);   // iPad: filled outlines
  C.setPreferences({ profile: 'demo', paper: '', pen: '' });
  assert.throws(() => C.setPreferences({ profile: 'demo', pen: 'kuli' }), /does not exist/);
});

test('local check reports advisory findings and does not keep its temporary render', async () => {
  const r = await C.check({ text: 'Hallo §', profile: 'demo' });
  assert.equal(r.pages, 1);
  assert.equal(r.findings[0].type, 'missing-character');
  assert.match(r.limitations, /does not judge legibility/);
  assert.deepEqual((await C.check({ text: 'Hallo', profile: 'demo' })).findings, []);
  await assert.rejects(C.check({ text: 'Hallo', profile: 'demo', out: join(HOME, 'unexpected.pdf') }), /temporary render/);
  assert.equal(existsSync(join(HOME, 'unexpected.pdf')), false);
});

test('confirmed corrections are reported, applied, removable, and optional for older profiles', async () => {
  assert.deepEqual(C.listCorrections({ profile: 'demo' }).corrections, []);
  assert.throws(
    () => C.addCorrection({ profile: 'demo', word: 'Hallo', why: 'confirmed preview fix', confirmed: false }),
    /explicit user confirmation/,
  );

  const baseline = join(HOME, 'correction-before.pdf');
  const before = await C.render({ text: 'Hallo Hallo', profile: 'demo', out: baseline });
  assert.deepEqual(before.correctionsApplied, []);

  const added = C.addCorrection({
    profile: 'demo', word: 'Hallo', occurrence: 2, rerolls: 1, why: 'the second word looked too small', confirmed: true,
  });
  const expected = { id: added.correction.id, word: 'Hallo', occurrence: 2, rerolls: 1, why: 'the second word looked too small' };
  assert.equal(added.correction.occurrence, 2);
  assert.equal(C.listCorrections({ profile: 'demo' }).corrections[0].why, 'the second word looked too small');

  const corrected = await C.render({ text: 'Hallo Hallo', profile: 'demo', out: join(HOME, 'correction-after.pdf') });
  assert.deepEqual(corrected.correctionsApplied, [expected]);
  assert.notDeepEqual(readFileSync(corrected.files[0]), readFileSync(baseline));
  assert.deepEqual((await C.check({ text: 'Hallo Hallo', profile: 'demo' })).correctionsApplied, [expected]);

  assert.equal(C.removeCorrection({ profile: 'demo', id: added.correction.id }).removed.id, added.correction.id);
  assert.deepEqual(C.listCorrections({ profile: 'demo' }).corrections, []);
  const restored = await C.render({ text: 'Hallo Hallo', profile: 'demo', out: join(HOME, 'correction-restored.pdf') });
  assert.deepEqual(readFileSync(restored.files[0]), readFileSync(baseline));
  assert.throws(() => C.removeCorrection({ profile: 'demo', id: added.correction.id }), /correction not found/);

  const cli = [process.execPath, join(import.meta.dirname, '..', 'bin', 'penclone.js')];
  const saved = spawnSync(cli[0], [...cli.slice(1), 'correction', 'add', 'demo', 'Hallo', '--why', 'confirmed CLI correction', '--confirm'], {
    env: process.env, encoding: 'utf8',
  });
  assert.equal(saved.status, 0, saved.stderr);
  const correction = JSON.parse(saved.stdout).correction;
  const listed = spawnSync(cli[0], [...cli.slice(1), 'correction', 'list', 'demo'], { env: process.env, encoding: 'utf8' });
  assert.equal(listed.status, 0, listed.stderr);
  assert.equal(JSON.parse(listed.stdout).corrections[0].id, correction.id);
  const removed = spawnSync(cli[0], [...cli.slice(1), 'correction', 'remove', 'demo', correction.id], { env: process.env, encoding: 'utf8' });
  assert.equal(removed.status, 0, removed.stderr);
});

test('length and page options parse units and reject malformed input', async () => {
  assert.equal(C.mm(' 12,5 cm '), 125);
  assert.equal(C.mm('20 PT'), 20 * 25.4 / 72);
  assert.throws(() => C.mm(`9${' '.repeat(20_000)}x`), /length: not a length/);

  const rendered = await C.render({
    text: 'Hallo',
    profile: 'demo',
    out: join(HOME, 'dimensions.svg'),
    page: '210mmX297mm',
  });
  assert.ok(rendered.files.length);
  await assert.rejects(
    C.render({ text: 'Hallo', profile: 'demo', out: join(HOME, 'invalid-page.svg'), page: '210mmx297mmx' }),
    /page: not a length/,
  );
});

test('iPad outline: closed shape, tapered ends, wider in the middle', () => {
  const pts = Array.from({ length: 30 }, (_, i) => [i * 0.2, Math.sin(i / 4)]);
  const poly = outline(pts, 0.4);
  assert.ok(poly.length > 2 * 30);
  const mid = pts[15], end = pts[29];
  const near = (p, q) => Math.min(...poly.map((a) => Math.hypot(a[0] - q[0], a[1] - q[1])));
  assert.ok(near(poly, mid) > near(poly, end) * 1.2, 'ends thinner than the middle');
});

test('editable formats keep every stroke', () => {
  const lib = loadLibrary(glyphs());
  const doc = layout(lib, 'abc def', {});
  const n = doc.pages[0].lines.reduce((a, l) => a + l.strokes.length, 0);
  assert.equal((toXournal(doc).match(/<stroke /g) || []).length, n);
  assert.equal((toInkML(doc).match(/<trace /g) || []).length, n);
  assert.equal(JSON.parse(toExcalidraw(doc)).elements.filter((e) => e.type === 'freedraw').length, n);
  assert.match(toSVG(doc, { pen: 'pencil' })[0], /filter="url\(#grain\)"/);
});

test('Xournal++ preserves filled glyph strokes', () => {
  const lib = loadLibrary(glyphs());
  const doc = structuredClone(layout(lib, 'abc', {}));
  doc.pages[0].lines[0].strokes[0].filled = true;
  const xml = toXournal(doc);
  assert.equal((xml.match(/<stroke\b[^>]* fill="255"/g) || []).length, 1);
});

test('worksheet: text fitted into boxes, overflow reported', { skip: !hasPython && 'needs Python with numpy and pillow' }, async () => {
  const png = join(HOME, 'sheet.png');
  const py = `
from PIL import Image, ImageDraw
p = 150 / 25.4; im = Image.new('L', (int(210 * p), int(297 * p)), 250); d = ImageDraw.Draw(im)
for y in (60, 68, 76): d.line([20 * p, y * p, 190 * p, y * p], fill=120, width=2)
im.save(${JSON.stringify(png)}, dpi=(150, 150))`;
  assert.equal(spawnSync('python3', ['-c', py]).status, 0);
  const firstOut = join(HOME, 'filled.pdf');
  const r = await C.fill({
    sheet: png, out: firstOut,
    fields: [{ box: [18, 52, 175, 28], text: 'eins zwei §' }, { box: [20, 150, 20, 6], text: 'viel zu langer Text für dieses kleine Feld' }],
  });
  assert.equal(r.confirmationRequired, true);
  assert.deepEqual(r.files, []);
  assert.equal(existsSync(firstOut), false);
  const allowed = await C.fill({
    sheet: png, out: firstOut, allowMissing: true,
    fields: [{ box: [18, 52, 175, 28], text: 'eins zwei §' }, { box: [20, 150, 20, 6], text: 'viel zu langer Text für dieses kleine Feld' }],
  });
  assert.ok(existsSync(allowed.files[0]));
  assert.equal(allowed.fields[0].fits, true);
  assert.equal(allowed.fields[0].onRuledLines, true);
  assert.equal(allowed.fields[1].fits, false);
  assert.match(allowed.fields[1].advice, /did not fit/);
});

test('MCP server: handshake, tools, a call, errors', async () => {
  mkdirSync(join(HOME, 'out'), { recursive: true });
  const msgs = [
    { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 't', version: '0' } } },
    { jsonrpc: '2.0', method: 'notifications/initialized' },
    { jsonrpc: '2.0', id: 2, method: 'tools/list' },
    { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'render_handwriting', arguments: { text: 'Hallo §', out: join(HOME, 'out', 'mcp-no-preview.pdf') } } },
    { jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'render_handwriting', arguments: { text: 'Hallo §', out: join(HOME, 'out', 'mcp-preview.pdf'), preview: true, allow_missing: true } } },
    { jsonrpc: '2.0', id: 5, method: 'tools/call', params: { name: 'render_handwriting', arguments: { text: 'x', output: 'tablet' } } },
    { jsonrpc: '2.0', id: 6, method: 'unknown/method' },
    { jsonrpc: '2.0', id: 7, method: 'tools/call', params: { name: 'glyph_report', arguments: { profile: 'demo' } } },
    { jsonrpc: '2.0', id: 8, method: 'tools/call', params: { name: 'glyph_report', arguments: { profile: 'demo', preview: hasMatplotlib } } },
    { jsonrpc: '2.0', id: 9, method: 'tools/call', params: { name: 'check_handwriting', arguments: { text: 'Hallo §', profile: 'demo' } } },
    { jsonrpc: '2.0', id: 10, method: 'tools/call', params: { name: 'check_handwriting', arguments: { text: 'Hallo', profile: 'not-a-profile' } } },
  ];
  const res = await serveMcp(msgs);
  assert.equal(res[1].result.protocolVersion, '2025-06-18');
  assert.equal(res[1].result.serverInfo.name, 'penclone');
  const names = res[2].result.tools.map((t) => t.name);
  for (const n of ['get_status', 'render_handwriting', 'check_handwriting', 'fill_page', 'glyph_report', 'create_sample_sheet', 'import_samples', 'add_template', 'set_preferences']) assert.ok(names.includes(n), n);
  const c3 = res[3].result.content;
  const noConsent = JSON.parse(c3[0].text);
  assert.equal(noConsent.confirmationRequired, true);
  assert.deepEqual(noConsent.files, []);
  assert.equal(existsSync(join(HOME, 'out', 'mcp-no-preview.pdf')), false);
  assert.match(c3[1].text, /Ask the user/);
  assert.equal(c3.some((c) => c.type === 'image'), false);
  const c4 = res[4].result.content;
  assert.ok(c4.some((c) => c.type === 'image'), 'the preview is a PNG image');
  const { files: files3, ...data3 } = noConsent;
  const { files: files4, ...data4 } = JSON.parse(c4[0].text);
  delete data3.confirmationRequired;
  assert.deepEqual(data3, data4);
  assert.equal(files3.length, 0);
  assert.equal(files4.length, 1);
  assert.ok(existsSync(files4[0]));
  assert.equal(res[5].result.isError, true);
  assert.equal(res[6].error.code, -32601);
  assert.equal(res[7].result.content.some((c) => c.type === 'image'), false);
  assert.equal(res[8].result.content.some((c) => c.type === 'image'), hasMatplotlib);
  assert.deepEqual(JSON.parse(res[9].result.content[0].text), await C.check({ text: 'Hallo §', profile: 'demo' }));
  assert.equal(res[9].result.content.some((c) => c.type === 'image'), false);
  assert.equal(res[10].result.isError, true);
  assert.match(res[10].result.content[0].text, /profile not found/);
  assert.equal(Object.keys(res).length, 10);          // no answer to the notification
});

test('MCP corrections require explicit confirmation and can be listed and removed', async () => {
  const res = await serveMcp([
    { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'save_correction', arguments: { profile: 'demo', word: 'Hallo', why: 'preview fix', confirmed: false } } },
    { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'save_correction', arguments: { profile: 'demo', word: 'Hallo', why: 'preview fix', confirmed: true } } },
    { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'list_corrections', arguments: { profile: 'demo' } } },
  ]);
  assert.equal(res[1].result.isError, true);
  assert.match(res[1].result.content[0].text, /explicit user confirmation/);
  assert.equal(res[2].result.isError, undefined);
  const saved = JSON.parse(res[2].result.content[0].text).correction;
  assert.equal(JSON.parse(res[3].result.content[0].text).corrections[0].id, saved.id);

  const removed = await serveMcp([
    { jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'remove_correction', arguments: { profile: 'demo', id: saved.id } } },
    { jsonrpc: '2.0', id: 5, method: 'tools/call', params: { name: 'list_corrections', arguments: { profile: 'demo' } } },
  ]);
  assert.equal(JSON.parse(removed[4].result.content[0].text).removed.id, saved.id);
  assert.deepEqual(JSON.parse(removed[5].result.content[0].text).corrections, []);
});

test('MCP fill omits preview and literal unplaced text by default', { skip: !hasPython && 'needs Python with numpy and pillow' }, async () => {
  const sheet = join(HOME, 'mcp-sheet.png');
  const py = `
from PIL import Image, ImageDraw
p = 150 / 25.4; im = Image.new('L', (int(210 * p), int(297 * p)), 250); d = ImageDraw.Draw(im)
for y in (60, 68, 76): d.line([20 * p, y * p, 190 * p, y * p], fill=120, width=2)
im.save(${JSON.stringify(sheet)}, dpi=(150, 150))`;
  assert.equal(spawnSync('python3', ['-c', py]).status, 0);
  const token = 'UNPLACED-PRIVATE-TOKEN-938';
  const fields = [
    { box: [18, 52, 175, 28], text: 'ordinary § answer' },
    { box: [20, 150, 20, 6], text: token },
  ];
  const firstOut = join(HOME, 'out', 'fill-no-preview.pdf');
  const res = await serveMcp([
    { jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name: 'fill_page', arguments: { sheet, fields, out: firstOut } } },
    { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'fill_page', arguments: { sheet, fields, out: join(HOME, 'out', 'fill-preview.pdf'), preview: true, allow_missing: true } } },
  ]);
  const c1 = res[1].result.content, c2 = res[2].result.content;
  assert.equal(c1.some((c) => c.type === 'image'), false);
  assert.ok(c2.some((c) => c.type === 'image'), 'the preview is a PNG image');
  const json1 = JSON.parse(c1[0].text), json2 = JSON.parse(c2[0].text);
  assert.equal(json1.confirmationRequired, true);
  assert.deepEqual(json1.files, []);
  assert.equal(existsSync(firstOut), false);
  assert.equal(json1.fields[1].fits, false);
  assert.ok(json1.fields[1].notWrittenCharacters > 0);
  assert.equal('notWritten' in json1.fields[1], false);
  assert.equal(JSON.stringify(c1).includes(token), false);
  const { files: files1, ...data1 } = json1;
  const { files: files2, ...data2 } = json2;
  delete data1.confirmationRequired;
  assert.deepEqual(data1, data2);
  assert.equal(files1.length, 0);
  assert.equal(files2.length, 1);
  assert.ok(existsSync(files2[0]));
});

test('MCP habit review exposes aggregate findings only and does not alter rendering', { skip: !hasPython && 'needs Python' }, async () => {
  process.env.PENCLONE_EXPERIMENTAL = '1';          // habit review is opt-in (#67)
  try {
    await habitReviewTest();
  } finally { delete process.env.PENCLONE_EXPERIMENTAL; }
});

async function habitReviewTest() {
  const habitDir = join(HOME, 'habit-mcp');
  mkdirSync(habitDir, { recursive: true });
  const text = join(habitDir, 'known.txt');
  const lines = ['er er', 'other er', 'three er', 'other th', 'three th', 'more th'];
  writeFileSync(text, `${lines.join('\n')}\n`);
  const occurrences = join(habitDir, 'occurrences.json');
  const rows = [];
  for (const [li, textLine] of lines.entries()) {
    for (const [wi, word] of textLine.split(' ').entries()) {
      for (let ci = 0; ci < word.length; ci += 1) {
        rows.push({
          word: [li, wi],
          ci,
          char: word[ci],
          source: 'tablet',
          evidence: (word === 'er' || word === 'th') ? 'visible_transition' : 'uncertain',
          strokes: [[[1.2, 3.4], [5.6, 7.8]]],
          crop: '/tmp/private-crop-938.png',
          image: 'data:image/png;base64,PRIVATE938',
        });
      }
    }
  }
  writeFileSync(occurrences, JSON.stringify(rows));

  const beforeRender = join(habitDir, 'before.svg');
  const afterRender = join(habitDir, 'after.svg');
  const first = await serveMcp([
    { jsonrpc: '2.0', id: 1, method: 'tools/list' },
    { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'render_handwriting', arguments: { text: 'other er', profile: 'demo', format: 'svg', seed: 7, out: beforeRender } } },
    { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'discover_habits', arguments: { profile: 'demo', text, occurrences } } },
    { jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'list_habits', arguments: { profile: 'demo' } } },
  ]);

  const toolNames = first[1].result.tools.map((t) => t.name);
  for (const n of ['list_habits', 'discover_habits', 'decide_habit', 'set_habits_enabled']) {
    assert.ok(toolNames.includes(n), n);
  }
  assert.equal(toolNames.includes('inspect_habit'), false);
  assert.equal(toolNames.includes('correct_habit_occurrence'), false);

  for (const id of [3, 4]) {
    const content = first[id].result.content;
    assert.equal(content.some((c) => c.type === 'image'), false);
    const raw = JSON.stringify(content);
    for (const secret of ['"strokes"', '"occurrences"', 'private-crop-938', 'PRIVATE938', '"sources"', '"overrides"']) {
      assert.equal(raw.includes(secret), false, `unexpected private field ${secret} in MCP response ${id}`);
    }
  }

  const discovered = JSON.parse(first[3].result.content[0].text);
  assert.ok(discovered.pair_occurrences > 0);
  const erFinding = discovered.findings.find((f) => f.pair === 'er');
  const thFinding = discovered.findings.find((f) => f.pair === 'th');
  assert.ok(erFinding);
  assert.ok(thFinding);
  assert.equal(erFinding.occurrences, undefined);

  const second = await serveMcp([
    { jsonrpc: '2.0', id: 5, method: 'tools/call', params: { name: 'decide_habit', arguments: { profile: 'demo', id: erFinding.id, decision: 'adopt' } } },
    { jsonrpc: '2.0', id: 6, method: 'tools/call', params: { name: 'set_habits_enabled', arguments: { profile: 'demo', enabled: false } } },
    { jsonrpc: '2.0', id: 7, method: 'tools/call', params: { name: 'discover_habits', arguments: { profile: 'demo', text, occurrences } } },
    { jsonrpc: '2.0', id: 8, method: 'tools/call', params: { name: 'list_habits', arguments: { profile: 'demo' } } },
    { jsonrpc: '2.0', id: 9, method: 'tools/call', params: { name: 'render_handwriting', arguments: { text: 'other er', profile: 'demo', format: 'svg', seed: 7, out: afterRender } } },
  ]);

  for (const id of [5, 6, 7, 8]) {
    assert.equal(second[id].result.content.some((c) => c.type === 'image'), false);
    const raw = JSON.stringify(second[id].result.content);
    assert.equal(raw.includes('"occurrences"'), false);
    assert.equal(raw.includes('private-crop-938'), false);
  }
  assert.equal(JSON.parse(second[5].result.content[0].text).finding.status, 'adopted');
  assert.equal(JSON.parse(second[6].result.content[0].text).enabled, false);
  const rediscovered = JSON.parse(second[7].result.content[0].text);
  assert.equal(rediscovered.enabled, false);
  assert.equal(rediscovered.findings.find((f) => f.id === erFinding.id).status, 'adopted');
  assert.equal(JSON.parse(second[8].result.content[0].text).enabled, false);
  assert.equal(readFileSync(beforeRender, 'utf8'), readFileSync(afterRender, 'utf8'));
}

test('MCP server: invalid JSON values return Invalid Request and do not stop later lines', () => {
  const p = spawnSync(process.execPath, [join(import.meta.dirname, '..', 'bin', 'penclone.js'), 'mcp'], {
    env: process.env,
    encoding: 'utf8',
    input: [null, 42, true, 'not a request', {}, { jsonrpc: '2.0', id: 1, method: 'ping' }]
      .map((msg) => JSON.stringify(msg)).join('\n') + '\n',
  });
  assert.equal(p.status, 0, p.stderr);
  const responses = p.stdout.trim().split('\n').map((line) => JSON.parse(line));
  for (const response of responses.slice(0, 5)) {
    assert.equal(response.id, null);
    assert.equal(response.error.code, -32600);
  }
  assert.deepEqual(responses[5], { jsonrpc: '2.0', id: 1, result: {} });
});

test('CLI check exposes findings as JSON', () => {
  const r = spawnSync(process.execPath, [join(import.meta.dirname, '..', 'bin', 'penclone.js'), 'check', '--text', 'Hallo §', '--profile', 'demo', '--json'], {
    env: process.env, encoding: 'utf8',
  });
  assert.equal(r.status, 0, r.stderr);
  const report = JSON.parse(r.stdout);
  assert.equal(report.findings[0].type, 'missing-character');
  assert.equal(report.findings[0].page, 1);
  assert.equal(report.findings[0].line, 1);
});

test('CLI render refuses missing characters unless explicitly allowed', () => {
  const cli = [process.execPath, join(import.meta.dirname, '..', 'bin', 'penclone.js'), 'render', '--text', 'Hallo §', '--profile', 'demo'];
  const out = join(HOME, 'missing-confirmation.pdf');
  const nonInteractive = spawnSync(cli[0], [...cli.slice(1), '--out', out], { env: process.env, encoding: 'utf8' });
  assert.equal(nonInteractive.status, 1);
  assert.match(nonInteractive.stdout, /No output was saved/);
  assert.equal(existsSync(out), false);

  const preview = spawnSync(cli[0], [...cli.slice(1), '--out', out, '--json'], { env: process.env, encoding: 'utf8' });
  assert.equal(preview.status, 0, preview.stderr);
  const pending = JSON.parse(preview.stdout);
  assert.equal(pending.confirmationRequired, true);
  assert.deepEqual(pending.files, []);
  assert.equal(existsSync(out), false);

  const accepted = spawnSync(cli[0], [...cli.slice(1), '--out', out, '--allow-missing'], { env: process.env, encoding: 'utf8' });
  assert.equal(accepted.status, 0, accepted.stderr);
  assert.ok(existsSync(out));
});

test('sample sheet instructions describe experimental scan import and its limits only when it is on', { skip: !hasPython && 'needs Python' }, () => {
  assert.doesNotMatch(C.sampleSheet({ out: join(HOME, 'no-scan-guidance.pdf') }).howToWrite, /scan/i);
  process.env.PENCLONE_EXPERIMENTAL = '1';
  const sheet = (() => { try { return C.sampleSheet({ out: join(HOME, 'scan-guidance.pdf') }); } finally { delete process.env.PENCLONE_EXPERIMENTAL; } })();
  assert.match(sheet.howToWrite, /Experimental paper path/);
  assert.match(sheet.howToWrite, /Import the scanned PDF or image with this sheet manifest/);
  assert.match(sheet.howToWrite, /approximate centre lines only/);
  assert.match(sheet.howToWrite, /joined cursive is unsupported/);
});

test('capture page: secret link, rejects bad uploads, imports a written character sheet', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const { startCapture } = await import('../lib/capture.js');
  const c = await startCapture({ profile: 'demo', chars: '§', port: 0, host: '127.0.0.1' });
  try {
    assert.match(c.url, /^http:\/\/127\.0\.0\.1:\d+\/[0-9a-f]{32}\/$/);
    assert.match(await (await fetch(c.url)).text(), /mit dem Stift/);
    assert.equal((await fetch(c.url.replace(/[0-9a-f]{32}/, '0'.repeat(32)))).status, 404);
    const man = await (await fetch(c.url + 'sheet.json')).json();
    assert.deepEqual(man.lines.map((l) => l.text), ['n§n n§n n§n']);
    assert.equal((await fetch(c.url + 'upload', { method: 'POST', body: '{"format":"other"}' })).status, 400);
    // synthetic writer: "n" = two strokes of x-height, "§" = a taller zigzag, points [x, y, t, pressure, tiltX, tiltY] in pt
    const ln = man.lines[0], xh = 7, strokes = [];
    let x = ln.x0 + 6, t = 0;
    const pt = (px, py) => [px, py, (t += 8), 0.5, 0, 0];
    const n = () => { strokes.push([pt(x, ln.baseline), pt(x, ln.baseline - xh)], [pt(x, ln.baseline - xh), pt(x + 4, ln.baseline - xh), pt(x + 4, ln.baseline)]); x += 7; };
    for (let g = 0; g < 3; g++) {
      n();
      strokes.push([0, 1, 2, 3, 4, 5].map((i) => pt(x + (i % 2) * 4, ln.baseline - 1.5 * xh + i * 0.3 * xh)));
      x += 7;
      n();
      x += 18;
    }
    const r = await (await fetch(c.url + 'upload', { method: 'POST', body: JSON.stringify({ format: 'penclone-capture', version: 1, pages: { 1: strokes } }) })).json();
    assert.equal(r.ok, true, r.error);
    assert.ok((await c.done).ok);
    const chars = JSON.parse(readFileSync(join(HOME, 'profiles', 'demo', 'glyphs-chars.json'), 'utf8'));
    assert.equal(chars['§'].length, 3);
    const rendered = await C.render({ text: '§', profile: 'demo', out: join(HOME, 'captured-char.pdf') });
    assert.deepEqual(rendered.missing, {});
    assert.ok(existsSync(rendered.files[0]));
  } finally {
    c.stop();
  }
});

test('CLI core workflow: create profile, build a captured character and render it', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const profile = 'workflow';
  const dir = join(HOME, 'profiles', profile);
  try {
    C.createProfile({ name: profile });
    const sheet = C.sampleSheet({ out: join(HOME, 'workflow-sheet.pdf'), chars: '§' });
    const man = JSON.parse(readFileSync(sheet.manifest, 'utf8'));
    const ln = man.lines[0], xh = 7, strokes = [];
    let x = ln.x0 + 6, t = 0;
    const pt = (px, py) => [px, py, (t += 8), 0.5, 0, 0];
    const n = () => {
      strokes.push([pt(x, ln.baseline), pt(x, ln.baseline - xh)]);
      strokes.push([pt(x, ln.baseline - xh), pt(x + 4, ln.baseline - xh), pt(x + 4, ln.baseline)]);
      x += 7;
    };
    for (let i = 0; i < 3; i++) {
      n();
      strokes.push([0, 1, 2, 3, 4, 5].map((j) => pt(x + (j % 2) * 4, ln.baseline - 1.5 * xh + j * 0.3 * xh)));
      x += 7;
      n();
      x += 18;
    }
    const capture = join(HOME, 'workflow-capture.json');
    writeFileSync(capture, JSON.stringify({ format: 'penclone-capture', version: 1, pages: { 1: strokes } }));
    C.importSamples({ profile, pdf: capture, manifest: sheet.manifest });
    const result = await C.render({ text: '§', profile, out: join(HOME, 'workflow.pdf') });
    assert.deepEqual(result.missing, {});
    assert.ok(existsSync(result.files[0]));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('fit to N pages: smaller writing, never more pages than asked', async () => {
  const text = Array.from({ length: 70 }, (_, i) => `Zeile ${i} mit etwas Text`).join('\n');
  const free = await C.render({ text, out: join(HOME, 'p.pdf'), page: 'a5' });
  assert.ok(free.pages >= 3);
  const two = await C.render({ text, out: join(HOME, 'p2.pdf'), page: 'a5', pages: 2 });
  assert.equal(two.pages, 2);
  assert.ok(two.fitted.xHeightMm < two.fitted.natural);
  await assert.rejects(C.render({ text: text.repeat(40), out: join(HOME, 'p3.pdf'), page: 'a5', pages: 1 }), /does not fit/);
});

test('several handwritings: switch the active one, it stays until switched again', async () => {
  const d2 = join(HOME, 'profiles', 'zweite');
  mkdirSync(d2, { recursive: true });
  writeFileSync(join(d2, 'profile.json'), JSON.stringify({ name: 'zweite', version: 1, languages: ['de'], sources: [{ id: 'alphabet-v1', sheet: 'alphabet-v1' }], overrides: {} }));
  writeFileSync(join(d2, 'glyphs.json'), JSON.stringify(glyphs()));
  try {
    // two profiles and none chosen: render asks for a choice once, status says how
    assert.equal(C.useProfile().active, null);
    await assert.rejects(C.render({ text: 'Hallo', out: join(HOME, 'x.svg') }), /penclone use NAME/);
    assert.equal(C.status().next.id, 'choose-profile');
    // choose one: it is used from now on without --profile
    assert.equal(C.useProfile({ name: 'zweite' }).active, 'zweite');
    assert.equal(C.status().profile, 'zweite');
    assert.ok((await C.render({ text: 'Hallo', out: join(HOME, 'x.svg') })).files.length);
    assert.deepEqual(C.listProfiles().filter((p) => p.active).map((p) => p.name), ['zweite']);
    // --profile is a one-off; the active one stays
    assert.equal(C.status({ profile: 'demo' }).profile, 'demo');
    assert.equal(C.useProfile().active, 'zweite');
    assert.equal(C.useProfile({ name: 'demo' }).active, 'demo');
    assert.throws(() => C.useProfile({ name: 'gibtsnicht' }), /profile not found/);
  } finally {
    rmSync(d2, { recursive: true, force: true });
    rmSync(join(HOME, 'config.json'), { force: true });
  }
});

test('English: sample sheet, capture page and next-step command follow the language', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const d = join(HOME, 'profiles', 'english');
  mkdirSync(d, { recursive: true });
  writeFileSync(join(d, 'profile.json'), JSON.stringify({ name: 'english', version: 1, languages: ['en'], sources: [], overrides: {} }));
  const { startCapture } = await import('../lib/capture.js');
  try {
    assert.equal(C.profileLanguage('english'), 'en');
    assert.equal(C.profileLanguage('demo'), 'de');
    const env = { environment: { problems: [] } };
    assert.match(C.status({ profile: 'english', ...env }).next.cli, /sample-sheet --lang en --out sheet\.pdf/);
    assert.doesNotMatch(C.status({ profile: 'demo', ...env }).next.cli, /--lang/);
    // sheet: --lang or the profile's language chooses the sentences, the manifest records it
    const manifestOf = (o) => JSON.parse(readFileSync(C.sampleSheet(o).manifest, 'utf8'));
    const en = manifestOf({ out: join(HOME, 'sheet-en.pdf'), lang: 'en' });
    assert.equal(en.lang, 'en');
    assert.ok(en.lines.some((l) => /\bthe\b/.test(l.text)) && !en.lines.some((l) => /[äöüß]/.test(l.text)));
    assert.equal(manifestOf({ out: join(HOME, 'sheet-profile.pdf'), profile: 'english' }).lang, 'en');
    assert.equal(manifestOf({ out: join(HOME, 'sheet-de.pdf'), lang: 'de' }).lang, 'de');
    assert.equal(manifestOf({ out: join(HOME, 'sheet-default.pdf') }).lang, 'de', 'German stays the default');
    assert.throws(() => C.sampleSheet({ out: join(HOME, 'x.pdf'), lang: 'fr' }), /no sample sentences for language "fr"; use de or en/);
    // capture: an English profile gets an English page and English sentences; --lang overrides
    const c = await startCapture({ profile: 'english', port: 0, host: '127.0.0.1' });
    try {
      const page = await (await fetch(c.url)).text();
      assert.match(page, /<html lang="en">/);
      assert.match(page, /Write each sentence on the line below it with the pen/);
      assert.match(page, /<button id="done" class="primary">Done<\/button>/);
      assert.doesNotMatch(page, /Schreibprobe|Rückgängig/);
      const man = await (await fetch(c.url + 'sheet.json')).json();
      assert.equal(man.lang, 'en');
      assert.equal(c.doneLabel, 'Done');
    } finally { c.stop(); }
    const de = await startCapture({ profile: 'english', lang: 'de', port: 0, host: '127.0.0.1' });
    try {
      assert.match(await (await fetch(de.url)).text(), /<html lang="de">[\s\S]*Schreibprobe/);
      assert.equal((await (await fetch(de.url + 'sheet.json')).json()).lang, 'de');
    } finally { de.stop(); }
    await assert.rejects(startCapture({ profile: 'english', lang: 'fr', port: 0, host: '127.0.0.1' }), /no capture page for language "fr"/);
  } finally {
    rmSync(d, { recursive: true, force: true });
  }
});

test('capture falls back to a free port when default port is taken', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const { createServer } = await import('node:net');
  const { startCapture } = await import('../lib/capture.js');
  const blocker = createServer();
  const occupied = await new Promise((res) => {
    blocker.once('error', () => res(false));
    blocker.listen(8765, '127.0.0.1', () => res(true));
  });
  try {
    if (occupied) {
      const c = await startCapture({ profile: 'demo', chars: '§', host: '127.0.0.1' });
      try {
        assert.notEqual(c.port, 8765);
        assert.ok(c.port > 0);
        assert.ok(c.url.includes(`:${c.port}/`));
      } finally {
        c.stop();
      }
    }
    const busy = createServer();
    await new Promise((res) => busy.listen(0, '127.0.0.1', res));
    const busyPort = /** @type {import('node:net').AddressInfo} */ (busy.address()).port;
    try {
      await assert.rejects(
        startCapture({ profile: 'demo', chars: '§', port: busyPort, host: '127.0.0.1' }),
        /--port 0/,
      );
    } finally {
      await new Promise((res) => busy.close(res));
    }
  } finally {
    if (occupied) await new Promise((res) => blocker.close(res));
  }
});

test('suggested sample-sheet commands quote special shell characters safely', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const tricky = `'"$\\€`;
  const r = await C.render({ text: `Hallo ${tricky}`, out: join(HOME, 'quoted.pdf') });
  assert.ok(r.missingAdvice?.cli);
  const cmd = r.missingAdvice.cli.split('#')[0].trim();
  assert.match(cmd, /^penclone\s/);
  // Run the advice unchanged. The `penclone` function points at this checkout through the environment,
  // so no file system path is spliced into the shell command string.
  const script = `penclone() { node "$PENCLONE_BIN" "$@"; }\n${cmd}`;
  const work = mkdtempSync(join(HOME, 'shell-quote-'));
  try {
    const env = { ...process.env, PENCLONE_HOME: HOME, PENCLONE_BIN: join(process.cwd(), 'bin', 'penclone.js') };
    const res = spawnSync('sh', ['-c', script], { cwd: work, env, encoding: 'utf8' });
    assert.equal(res.status, 0, res.stderr || res.stdout);
    const man = JSON.parse(readFileSync(join(work, 'missing.json'), 'utf8'));
    const chars = new Set(man.lines.map((l) => l.text.slice(1, 2)));
    for (const ch of tricky) assert.ok(chars.has(ch), `expected ${ch} in generated sheet`);
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
});

test('import omits build hint when built automatically and help aligns check', { skip: !hasPython && 'needs Python with numpy' }, () => {
  const profile = 'import-msg';
  const dir = join(HOME, 'profiles', profile);
  try {
    C.createProfile({ name: profile });
    const sheet = C.sampleSheet({ out: join(HOME, 'msg-sheet.pdf'), chars: '§' });
    const man = JSON.parse(readFileSync(sheet.manifest, 'utf8'));
    const ln = man.lines[0], xh = 7, strokes = [];
    let x = ln.x0 + 6, t = 0;
    const pt = (px, py) => [px, py, (t += 8), 0.5, 0, 0];
    const n = () => { strokes.push([pt(x, ln.baseline), pt(x, ln.baseline - xh)], [pt(x, ln.baseline - xh), pt(x + 4, ln.baseline - xh), pt(x + 4, ln.baseline)]); x += 7; };
    for (let g = 0; g < 3; g++) {
      n();
      strokes.push([0, 1, 2, 3, 4, 5].map((i) => pt(x + (i % 2) * 4, ln.baseline - 1.5 * xh + i * 0.3 * xh)));
      x += 7;
      n();
      x += 18;
    }
    const capture = join(HOME, 'msg-capture.json');
    writeFileSync(capture, JSON.stringify({ format: 'penclone-capture', version: 1, pages: { 1: strokes } }));
    const builtOut = C.importSamples({ profile, pdf: capture, manifest: sheet.manifest });
    assert.doesNotMatch(builtOut, /now run: build/);
    assert.throws(() => C.importSamples({ profile, pdf: capture, manifest: sheet.manifest, build: false }), /already in profile import-msg as chars-1/);
    const second = join(HOME, 'msg-capture-2.json');                                   // another write-up of the same characters
    writeFileSync(second, JSON.stringify({ format: 'penclone-capture', version: 1, device: 'second', pages: { 1: strokes } }));
    const unbuiltOut = C.importSamples({ profile, pdf: second, manifest: sheet.manifest, build: false });
    assert.match(unbuiltOut, /added chars-2 .*now run: build/);
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
  const help = spawnSync('node', ['bin/penclone.js', 'help'], { encoding: 'utf8' });
  assert.equal(help.status, 0);
  const renderLine = help.stdout.split('\n').find((l) => l.includes('penclone render'));
  assert.ok(renderLine?.startsWith('  penclone render '), `expected 2-space indent, got: ${renderLine}`);
});

test('glyph report and profile list handle v1-only, v2-only, and v1+v2 profiles', { skip: !hasPython && 'needs Python with numpy' }, async () => {
  const mk = (name, files, sources) => {
    const d = join(HOME, 'profiles', name);
    mkdirSync(d, { recursive: true });
    writeFileSync(join(d, 'profile.json'), JSON.stringify({ name, version: 1, languages: ['de'], sources, overrides: {} }));
    for (const f of files) writeFileSync(join(d, f), JSON.stringify(glyphs()));
    return d;
  };
  const dV2 = mk('only-v2', ['glyphs-v2.json'], [{ id: 'sample-v2', sheet: 'sample-v2' }]);
  const dBoth = mk('both-v1-v2', ['glyphs.json', 'glyphs-v2.json'], [{ id: 'alphabet-v1', sheet: 'alphabet-v1' }, { id: 'sample-v2', sheet: 'sample-v2' }]);
  const dUnbuilt = mk('unbuilt-v2', [], [{ id: 'sample-v2', sheet: 'sample-v2' }]);
  try {
    // CLI / C.glyphReport for v1-only, v2-only, and v1+v2
    const sheetV1 = hasMatplotlib ? join(HOME, 'sheet-v1.png') : undefined;
    const r1 = C.glyphReport({ profile: 'demo', sheet: sheetV1 });
    assert.match(r1, /Glyph sets: v1 \(glyphs\.json\)/);
    assert.match(r1, /auto renders with: combined/);
    if (sheetV1) assert.ok(existsSync(sheetV1));

    const sheetV2 = hasMatplotlib ? join(HOME, 'sheet-v2.png') : undefined;
    const r2 = C.glyphReport({ profile: 'only-v2', sheet: sheetV2 });
    assert.match(r2, /Glyph sets: v2 \(glyphs-v2\.json\)/);
    assert.match(r2, /auto renders with: combined/);
    assert.match(r2, /=== v2 \(glyphs-v2\.json\) ===/);
    if (sheetV2) assert.ok(existsSync(sheetV2));

    const rBoth = C.glyphReport({ profile: 'both-v1-v2' });
    assert.match(rBoth, /Glyph sets: v1 \(glyphs\.json\), v2 \(glyphs-v2\.json\)/);
    assert.match(rBoth, /auto renders with: combined/);
    assert.match(rBoth, /=== v1 \(glyphs\.json\) ===/);
    assert.match(rBoth, /=== v2 \(glyphs-v2\.json\) ===/);

    // MCP glyph_report on v2-only and v1+v2
    const mcpLines = [
      { jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-11-25', capabilities: {}, clientInfo: { name: 't', version: '1' } } },
      { jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'glyph_report', arguments: { profile: 'only-v2', preview: hasMatplotlib } } },
      { jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'glyph_report', arguments: { profile: 'both-v1-v2' } } },
    ].map((m) => JSON.stringify(m)).join('\n') + '\n';
    const mcpRes = spawnSync('node', ['bin/penclone.js', 'mcp'], { input: mcpLines, env: { ...process.env, PENCLONE_HOME: HOME }, encoding: 'utf8' });
    assert.equal(mcpRes.status, 0, mcpRes.stderr);
    const msgs = mcpRes.stdout.trim().split('\n').map((l) => JSON.parse(l));
    const resV2 = msgs.find((m) => m.id === 2);
    assert.equal(resV2.result.isError, undefined);
    assert.match(resV2.result.content[0].text, /auto renders with: combined/);
    if (hasMatplotlib) assert.ok(resV2.result.content.some((c) => c.type === 'image'));
    const resBoth = msgs.find((m) => m.id === 3);
    assert.equal(resBoth.result.isError, undefined);
    assert.match(resBoth.result.content[0].text, /auto renders with: combined/);

    // profile list reports built state per glyph set
    const listRes = spawnSync('python3', ['pipeline/profiles.py', 'list'], { env: { ...process.env, PENCLONE_HOME: HOME }, encoding: 'utf8' });
    assert.equal(listRes.status, 0, listRes.stderr);
    assert.match(listRes.stdout, /demo\b.*built: v1/);
    assert.match(listRes.stdout, /only-v2\b.*built: v2/);
    assert.match(listRes.stdout, /both-v1-v2\b.*built: v1, v2/);
    assert.match(listRes.stdout, /unbuilt-v2\b.*not built \(v2\)/);
  } finally {
    rmSync(dV2, { recursive: true, force: true });
    rmSync(dBoth, { recursive: true, force: true });
    rmSync(dUnbuilt, { recursive: true, force: true });
  }
});

test('zero, negative and malformed lengths are rejected by name before anything is written (#117)', async () => {
  const out = join(HOME, 'rejected.pdf');
  for (const [option, message] of [
    [{ lineSpacing: 0 }, /line spacing: must be more than 0/], [{ lineSpacing: '-5' }, /line spacing:/],
    [{ paper: 'squared', grid: '-5' }, /grid:/], [{ size: 0 }, /size:/], [{ size: '-2' }, /size:/],
    [{ width: '-1' }, /width:/], [{ width: '0' }, /width:/], [{ margin: '-30' }, /margin: must be 0 or more/],
    [{ page: '0x297' }, /page:/], [{ page: [210, -1] }, /page:/], [{ pages: 1.5 }, /whole number/], [{ pages: 0 }, /whole number/],
  ]) {
    await assert.rejects(C.render({ text: 'Hallo', out, ...option }), message, JSON.stringify(option));
  }
  assert.equal(existsSync(out), false);
  assert.equal((await C.render({ text: 'Hallo', out: join(HOME, 'margin0.pdf'), margin: 0 })).pages, 1);

  assert.throws(() => C.addTemplate({ profile: 'demo', name: 'bad', type: 'lined', lineSpacing: '0' }), /line spacing:/);
  assert.throws(() => C.addTemplate({ profile: 'demo', name: 'bad', type: 'squared', grid: -5 }), /grid:/);
  assert.equal(existsSync(join(HOME, 'profiles', 'demo', 'templates', 'bad')), false);

  const sheet = join(HOME, 'profiles', 'demo', 'profile.json');     // any existing file: the boxes are checked before it is read
  for (const [field, message] of [
    [{ text: 'a' }, /field 1: box must be/], [{ box: [1, 2, 3], text: 'a' }, /box must be/],
    [{ box: [10, 10, 0, 10], text: 'a' }, /box width:/], [{ box: [10, 10, 50, -10], text: 'a' }, /box height:/],
    [{ box: [10, 10, 50, 10], size: -2, text: 'a' }, /field 1 size:/],
  ]) {
    await assert.rejects(C.fill({ sheet, fields: [field] }), message, JSON.stringify(field));
  }
});
