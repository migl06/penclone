import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as C from '../lib/commands.js';

test('habits remain reviewable, persistent and do not change rendering', () => {
  const home = mkdtempSync(join(tmpdir(), 'penclone-habits-'));
  process.env.PENCLONE_HOME = join(home, 'penclone');
  const profile = join(process.env.PENCLONE_HOME, 'profiles', 'demo');
  mkdirSync(profile, { recursive: true });
  writeFileSync(join(profile, 'profile.json'), JSON.stringify({
    name: 'demo', version: 1, languages: ['de'], sources: [], overrides: {},
  }));

  const text = join(home, 'text.txt');
  writeFileSync(text, 'er er\nother er\nthree er\nother th\nthree th\nmore th\n');
  const occurrences = join(home, 'occurrences.json');
  const rows = [];
  for (const [li, textLine] of ['er er', 'other er', 'three er', 'other th', 'three th', 'more th'].entries()) {
    for (const [wi, word] of textLine.split(' ').entries()) {
      for (let ci = 0; ci < word.length; ci++) {
        rows.push({
          word: [li, wi], ci, char: word[ci],
          source: 'tablet',
          evidence: (word === 'er' || word === 'th') ? 'visible_transition' : 'uncertain',
        });
      }
    }
  }
  writeFileSync(occurrences, JSON.stringify(rows));

  const discovered = C.discoverHabits({ profile: 'demo', text, occurrences });
  assert.ok(discovered.findings.some((f) => f.pair === 'er'));
  assert.ok(discovered.findings.some((f) => f.pair === 'th'));
  const listed = C.listHabits({ profile: 'demo' });
  assert.equal(listed.enabled, discovered.enabled);
  assert.deepEqual(listed.findings.map((f) => f.id), discovered.findings.map((f) => f.id));

  const finding = discovered.findings[0];
  assert.equal(C.decideHabit({ profile: 'demo', id: finding.id, decision: 'adopt' }).finding.status, 'adopted');
  assert.equal(C.setHabitsEnabled({ profile: 'demo', enabled: false }).enabled, false);
  assert.equal(C.listHabits({ profile: 'demo' }).enabled, false);

  rmSync(home, { recursive: true, force: true });
});
