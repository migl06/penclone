import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const BIN = join(ROOT, 'bin', 'penclone.js');

function cli(...args) {
  const r = spawnSync(process.execPath, [BIN, ...args], { cwd: ROOT, encoding: 'utf8' });
  return { status: r.status, text: r.stdout + r.stderr };
}

test('default help is a short everyday path and full help names advanced commands', () => {
  const short = cli('--help');
  assert.equal(short.status, 0);
  assert.match(short.text, /penclone setup/);
  assert.match(short.text, /penclone sample-sheet/);
  assert.match(short.text, /penclone render/);
  assert.ok(short.text.trim().split('\n').length <= 18);
  assert.doesNotMatch(short.text, /penclone fill|penclone validate|penclone mcp/);

  const full = cli('help', '--all');
  assert.equal(full.status, 0);
  for (const command of ['check', 'fill', 'profile', 'correction', 'report', 'validate', 'mcp', 'habit']) {
    assert.match(full.text, new RegExp(`\\b${command}\\b`));
  }
});

test('every top-level command gives command-specific help and existing names stay available', () => {
  const cases = [
    ['setup', 'Usage: penclone setup', '--managed'],
    ['status', 'Usage: penclone status', '--profile'],
    ['init', 'Usage: penclone init', '--profile'],
    ['render', 'Usage: penclone render', '--glyph-set'],
    ['check', 'Usage: penclone check', '--no-hyphenation'],
    ['fill', 'Usage: penclone fill', '--fields'],
    ['sample-sheet', 'Usage: penclone sample-sheet', '--chars'],
    ['import', 'Usage: penclone import', '--manifest'],
    ['capture', 'Usage: penclone capture', '--port'],
    ['prefs', 'Usage: penclone prefs', 'key=value'],
    ['template', 'Usage: penclone template', '--line-spacing'],
    ['styles', 'Usage: penclone styles', '--profile'],
    ['report', 'Usage: penclone report', '--sheet'],
    ['validate', 'Usage: penclone validate', 'anonymous'],
    ['correction', 'Usage: penclone correction', '--confirm'],
    ['profile', 'Usage: penclone profile', 'Subcommands:'],
    ['use', 'Usage: penclone use', 'active profile'],
    ['mcp', 'Usage: penclone mcp', 'stdin/stdout'],
    ['habit', 'Usage: penclone habit', '--experimental'],
  ];
  for (const [command, usage, option] of cases) {
    const r = cli(command, '--help');
    assert.equal(r.status, 0, `${command}: ${r.text}`);
    assert.ok(r.text.startsWith(usage), `${command}: ${r.text}`);
    assert.ok(r.text.includes(option), `${command}: ${r.text}`);
  }
  for (const [subcommand, required] of [
    ['create', '--lang'], ['add-sample', '--manifest'], ['add-notes', '--text'], ['list', 'List profiles'],
    ['show', 'metadata'], ['build', '--only'], ['export', 'ZIP'], ['import', '--name'], ['sources', 'written sheets'],
    ['remove-source', '--confirm'], ['override', 'clean-dots or align-cap'], ['block', '--why'], ['unblock', '--why'],
  ]) {
    const r = cli('profile', subcommand, '--help');
    assert.equal(r.status, 0, `profile ${subcommand}: ${r.text}`);
    assert.ok(r.text.startsWith(`Usage: penclone profile ${subcommand}`), r.text);
    assert.ok(r.text.includes(required), r.text);
  }
  assert.match(cli('profile', '--help').text, /^Usage: penclone profile/);
  assert.match(cli('render', '--help').text, /Usage: penclone render/);
  assert.match(cli('sample-sheet', '--help').text, /Usage: penclone sample-sheet/);
  const removed = cli('fill', 'sheet.pdf', '--fields', 'fields.json', '--page', 'a4');
  assert.equal(removed.status, 2);
  assert.match(removed.text, /does not use --page; use --sheet-page to select the scan page/);
});
