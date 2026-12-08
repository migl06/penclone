import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import * as C from '../lib/commands.js';

// Habit review is opt-in (issue #67); tests/experimental.test.mjs covers the switch itself.
process.env.PENCLONE_EXPERIMENTAL = '1';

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
  assert.equal(discovered.findings[0].occurrences, undefined);
  const listed = C.listHabits({ profile: 'demo' });
  assert.equal(listed.enabled, discovered.enabled);
  assert.deepEqual(listed.findings.map((f) => f.id), discovered.findings.map((f) => f.id));
  assert.equal(listed.findings[0].occurrences, undefined);

  const finding = discovered.findings.find((f) => f.pair === 'er');
  const inspected = C.inspectHabit({ profile: 'demo', id: finding.id });
  assert.equal(inspected.occurrences.length, finding.n);
  const firstOcc = inspected.occurrences[0];
  const corrected = C.correctHabitOccurrence({
    profile: 'demo', id: finding.id, occurrenceId: firstOcc.id, classification: 'uncertain',
  });
  assert.equal(corrected.occurrence.corrected, true);
  assert.equal(corrected.finding.counts.uncertain, finding.counts.uncertain + 1);
  assert.equal(corrected.finding.counts.visible_transition, finding.counts.visible_transition - 1);

  assert.equal(C.decideHabit({ profile: 'demo', id: finding.id, decision: 'adopt' }).finding.status, 'adopted');
  const rediscovered = C.discoverHabits({ profile: 'demo', text, occurrences });
  const retained = rediscovered.findings.find((f) => f.id === finding.id);
  assert.equal(retained.status, 'adopted');
  assert.equal(retained.counts.uncertain, finding.counts.uncertain + 1);

  assert.equal(C.setHabitsEnabled({ profile: 'demo', enabled: false }).enabled, false);
  assert.equal(C.listHabits({ profile: 'demo' }).enabled, false);

  rmSync(home, { recursive: true, force: true });
});
