// Ordinary mistakes of a new user (#152): one sentence that names the cause and the next step, no traceback, a failing exit
// status, and nothing left behind. Runs the real command with a synthetic profile in a temporary PENCLONE_HOME.
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const BIN = join(import.meta.dirname, '..', 'bin', 'penclone.js');
const ROOT = mkdtempSync(join(tmpdir(), 'penclone-mistakes-'));
const HOME = join(ROOT, 'data', 'home');                // two levels deep, so that ../../x would land in ROOT
const PROFILES = join(HOME, 'profiles');
const at = (...p) => join(ROOT, 'work', ...p);
const python = spawnSync('python3', ['-c', 'import numpy, scipy, PIL, pypdfium2']).status === 0;
const needsPython = { skip: !python && 'needs Python with numpy, scipy, pillow and pypdfium2' };

function run(args, input) {
  const { PENCLONE_EXPERIMENTAL, PENCLONE_PROFILE, ...env } = process.env;
  const r = spawnSync(process.execPath, [BIN, ...args], { cwd: at(), encoding: 'utf8', input, env: { ...env, PENCLONE_HOME: HOME } });
  return { status: r.status, said: r.stdout + r.stderr };
}
/** The command must fail with this message, in a few lines and without the insides of Node or Python. */
function refuses(args, message, input) {
  const { status, said } = run(args, input);
  const label = `penclone ${args.join(' ')}\n${said}`;
  assert.notEqual(status, 0, label);
  assert.match(said, message, label);
  assert.doesNotMatch(said, /Traceback|ENOENT|Unexpected token|must be of type|profiles\.py/, label);
  assert.ok(said.trim().split('\n').length <= 4, label);
}

before(() => {
  mkdirSync(at(), { recursive: true });
  const d = join(PROFILES, 'me');
  mkdirSync(d, { recursive: true });
  writeFileSync(join(d, 'profile.json'), JSON.stringify({ name: 'me', version: 1, languages: ['de'], sources: [{ id: 'alphabet-v1', sheet: 'alphabet-v1' }], overrides: {} }));
  const glyph = { adv: 0.3, s: [[[0.03, 0], [0.12, -0.42], [0.24, 0]]] };
  writeFileSync(join(d, 'glyphs.json'), JSON.stringify(Object.fromEntries([...'Halo'].map((c) => [c, [glyph]]))));
  writeFileSync(at('notes.txt'), 'Hallo');
  writeFileSync(at('fields.json'), JSON.stringify({ fields: [{ box: [10, 10, 50, 20], text: 'Hallo' }] }));
});
after(() => rmSync(ROOT, { recursive: true, force: true }));

test('a profile name cannot leave the profiles folder or nest in it', needsPython, () => {
  for (const name of ['../../evil', '..', 'a/b', 'a\\b', '.hidden', ' me', 'x.', 'c:x', '']) {
    refuses(['profile', 'create', name], /cannot be a profile name; use letters and digits/);
  }
  assert.equal(run(['profile', 'export', 'me', at('me.zip')]).status, 0);
  refuses(['profile', 'import', at('me.zip'), '--name', '../../evil'], /cannot be a profile name/);
  assert.deepEqual(readdirSync(ROOT).sort(), ['data', 'work']);
  assert.deepEqual(readdirSync(PROFILES), ['me'], 'nothing is left behind');
  for (const name of ['Jörg', 'my notes', 'v1.2']) assert.equal(run(['profile', 'create', name]).status, 0, name);
  assert.equal(run(['profile', 'import', at('me.zip'), '--name', 'copy']).status, 0);
  assert.deepEqual(readdirSync(PROFILES).sort(), ['Jörg', 'copy', 'me', 'my notes', 'v1.2'].sort());
  for (const name of ['Jörg', 'my notes', 'v1.2', 'copy']) rmSync(join(PROFILES, name), { recursive: true });
});

test('create_profile and init use the same rule for names', async () => {
  const { checkProfileName } = await import('../lib/commands.js');
  for (const name of ['..', '.', '../x', 'a/b', 'a\\b', '-x', ' x', 'x ', 'x.', '', undefined, 'a\nb']) assert.throws(() => checkProfileName(name), /cannot be a profile name/, String(name));
  for (const name of ['me', 'M', 'Jörg', 'my notes', 'my-notes', 'v1.2']) checkProfileName(name);
});

test('profile import refuses what is not an exported profile and leaves nothing behind', needsPython, () => {
  refuses(['profile', 'import', at('nothing.zip')], /file not found: .*nothing\.zip/);
  refuses(['profile', 'import', at('notes.txt')], /notes\.txt is not a penclone profile archive/);
  assert.equal(spawnSync('python3', ['-c', 'import sys, zipfile; zipfile.ZipFile(sys.argv[1], "w").writestr("other/a.txt", "x")', at('other.zip')]).status, 0);
  refuses(['profile', 'import', at('other.zip')], /other\.zip is not a penclone profile archive/);
  assert.deepEqual(readdirSync(PROFILES), ['me']);
});

test('a profile that does not exist or has no samples: the command that helps', needsPython, () => {
  for (const args of [['profile', 'show', 'nobody'], ['profile', 'build', 'nobody'], ['report', 'nobody'], ['validate', 'nobody']]) {
    refuses(args, /profile not found: nobody \(create it with: penclone profile create nobody\)/);
  }
  assert.equal(run(['profile', 'create', 'empty']).status, 0);
  refuses(['render', '--text', 'Hallo', '--profile', 'empty', '-o', at('x.pdf')], /profile empty has no handwriting yet: write a sample sheet and import it first/);
  rmSync(join(PROFILES, 'empty'), { recursive: true });
});

test('text to write: a missing, empty or binary file is named', () => {
  refuses(['render', 'nothing.txt', '-o', 'x.pdf'], /file not found: nothing\.txt/);
  refuses(['check', 'nothing.txt'], /file not found: nothing\.txt/);
  refuses(['render', at(), '-o', 'x.pdf'], /is a folder, not a file/);
  writeFileSync(at('empty.txt'), ' \n');
  refuses(['render', 'empty.txt', '-o', 'x.pdf'], /empty\.txt is empty: there is nothing to write/);
  refuses(['render', '-', '-o', 'x.pdf'], /the text on stdin is empty/, '');
  writeFileSync(at('letter.docx'), Buffer.from([0x50, 0x4b, 3, 4, 0, 0, 0xff, 0xfe]));
  refuses(['render', 'letter.docx', '-o', 'x.pdf'], /letter\.docx is not plain text; save it as a text file/);
  writeFileSync(at('latin1.txt'), Buffer.from('K\xe4se', 'latin1'));
  refuses(['render', 'latin1.txt', '-o', 'x.pdf'], /latin1\.txt is not plain text; .*UTF-8/);
  assert.equal(existsSync(at('x.pdf')), false);
  writeFileSync(at('bom.txt'), '\ufeffHallo');           // Windows Notepad
  const r = run(['render', 'bom.txt', '-o', 'bom.pdf']);
  assert.equal(r.status, 0, `a byte order mark is not a missing character: ${r.said}`);
});

test('an output folder that does not exist is named before any work', () => {
  for (const args of [['render', 'notes.txt', '-o', 'no/x.pdf'], ['sample-sheet', '--out', 'no/x.pdf'], ['report', 'me', '--sheet', 'no/x.png']]) {
    refuses(args, /the folder .*no does not exist; create it first or choose another place for x\.(pdf|png)/);
  }
  refuses(['sample-sheet', '--out', 'sheet'], /its name must end in \.pdf, got sheet/);
  assert.equal(existsSync(at('she.json')), false);
});

test('worksheets and paper: missing and unreadable files', needsPython, () => {
  writeFileSync(at('form.png'), 'not an image');
  refuses(['fill', 'nothing.pdf', '--fields', 'fields.json'], /file not found: nothing\.pdf/);
  refuses(['fill', 'form.png', '--fields', 'nothing.json'], /file not found: nothing\.json/);
  refuses(['fill', 'form.png', '--fields', 'notes.txt'], /notes\.txt is not a JSON file with the answer boxes/);
  refuses(['fill', 'form.png', '--fields', 'fields.json'], /cannot read form\.png as an image/);
  refuses(['template', 'add', 'pad', '--from', 'form.png'], /cannot read form\.png as an image/);
  assert.equal(existsSync(join(PROFILES, 'me', 'templates', 'pad')), false, 'no half-made template');
  const r = run(['template', 'add', 'pad']);
  assert.equal(r.status, 0, `without --profile the active handwriting is used: ${r.said}`);
});

test('import: the wrong manifest, and the empty sheet instead of the written one', needsPython, () => {
  assert.equal(run(['sample-sheet', '--lines', '10', '--out', 'sheet.pdf']).status, 0);
  assert.equal(run(['profile', 'create', 'new']).status, 0);
  const profile = readFileSync(join(PROFILES, 'new', 'profile.json'), 'utf8');
  writeFileSync(at('list.json'), '[]');
  refuses(['import', 'new', 'nothing.pdf', '--manifest', 'sheet.json'], /file not found: nothing\.pdf/);
  refuses(['import', 'new', 'sheet.pdf', '--manifest', 'notes.txt'], /notes\.txt is not the manifest of a sample sheet; use the \.json file/);
  refuses(['import', 'new', 'sheet.pdf', '--manifest', 'list.json'], /list\.json is not the manifest of a sample sheet/);
  const { status, said } = run(['import', 'new', 'sheet.pdf', '--manifest', 'sheet.json']);
  assert.equal(status, 1);
  assert.match(said, /page 1 of the PDF has no pen strokes that penclone can read\. Export the pages you wrote on \(not the empty sheet\)/);
  assert.match(said, /the profile is exactly as it was before/);
  assert.doesNotMatch(said, /added sample-v2|Traceback/);
  assert.equal(readFileSync(join(PROFILES, 'new', 'profile.json'), 'utf8'), profile);
  rmSync(join(PROFILES, 'new'), { recursive: true });
});

test('wrong usage exits with status 2, asking for help with 0', () => {
  for (const args of [['import', 'me', 'x.pdf'], ['fill'], ['capture'], ['correction'], ['template'], ['prefs'], ['check'], ['sample-sheet', '--chars', ' ']]) {
    const { status, said } = run(args);
    assert.equal(status, 2, `${args.join(' ')}: ${said}`);
    assert.match(said, /^usage: penclone /);
  }
  for (const args of [['--help'], ['help']]) {
    const { status, said } = run(args);
    assert.equal(status, 0, args.join(' '));
    assert.match(said, /^penclone - text in your own handwriting/);
  }
  for (const args of [['import', '--help'], ['fill', '-h'], ['mcp', '--help']]) {
    const { status, said } = run(args);
    assert.equal(status, 0, args.join(' '));
    assert.match(said, /^Usage: penclone (import|fill|mcp)/, args.join(' '));
  }
});
