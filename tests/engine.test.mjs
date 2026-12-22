// Engine tests with a synthetic glyph library (no real handwriting in the repository or in CI).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  inspectDocument, loadLibrary, hyphenator, render, toSVG, toPDF, toXournal, replaceWord, undoWordEdit, measured, shapeWord, splitWord, place, wordBreaks, resolve, LAYOUT,
} from '../engine/index.js';
import { inkGap, planUnits } from '../engine/shape.js';
import { simplify } from '../engine/layout.js';
import { prng } from '../engine/rng.js';

/** Zig-zag "letters": x-height 0.42 em, ascenders/capitals 0.62 em, descenders to +0.2 em; 3 variants each. */
function syntheticGlyphs() {
  const r = prng(42);
  const g = {};
  const chars = 'abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ0123456789.,:;!?-–„“\'()';
  for (const ch of chars) {
    const tall = /[A-ZÄÖÜbdfhklt0-9ß!?(“\']/.test(ch), desc = /[gjpqy,;(]/.test(ch), small = /[.,:;\-–„“\']/.test(ch);
    const top = small ? -0.12 : tall ? -0.62 : -0.42, bottom = desc ? 0.2 : 0;
    g[ch] = [0, 1, 2].map(() => {
      const w = small ? 0.08 : 0.22 + r() * 0.1;
      const s = [];
      for (let i = 0; i <= 6; i++) s.push([0.03 + (w * i) / 6 + (r() - 0.5) * 0.01, i % 2 ? bottom : top + (r() - 0.5) * 0.02]);
      return { adv: w + 0.06, s: [s] };
    });
  }
  return g;
}

const lib = loadLibrary(syntheticGlyphs());
const H = await hyphenator('de');
const opts = (o = {}) => ({ seed: 7, hyphenator: H, ...o });
const allPts = (doc) => doc.pages.flatMap((p) => p.lines.flatMap((l) => l.strokes.flatMap((s) => s.pts)));

test('x-height of the library is measured from the glyphs', () => {
  assert.ok(Math.abs(lib.xHeight - 0.42) < 0.02, String(lib.xHeight));
});

test('German hyphenation (Liang, de-1996 patterns)', () => {
  const show = (w) => {
    const b = new Set(wordBreaks(H, w).map((x) => x.at));
    return [...w].map((c, i) => (b.has(i) ? '-' : '') + c).join('');
  };
  assert.equal(show('Silbentrennung'), 'Sil-ben-tren-nung');
  assert.equal(show('Informationssicherheit'), 'In-for-ma-ti-ons-si-cher-heit');
  assert.equal(show('Zucker'), 'Zu-cker');
  assert.equal(show('Schifffahrt'), 'Schiff-fahrt');
  assert.equal(show('über'), 'über');                       // at least two letters on each side
  assert.equal(show('IT-Sicherheit,'), 'IT--Si-cher-heit,'); // break after the explicit hyphen, no extra hyphen
  assert.deepEqual(wordBreaks(H, 'IT-Sicherheit').find((b) => b.at === 3), { at: 3, hyphen: false });
});

test('same seed, same output; other seed, other output', () => {
  const t = 'Vertraulichkeit, Integrität und Verfügbarkeit.\nZweite Zeile.';
  const a = toSVG(render(lib, t, opts()))[0], b = toSVG(render(lib, t, opts()))[0];
  assert.equal(a, b);
  assert.notEqual(a, toSVG(render(lib, t, opts({ seed: 8 })))[0]);
});

test('one writer-observed position variant outranks untagged fallback forms', () => {
  const tagged = syntheticGlyphs();
  const finalN = structuredClone(tagged.n[0]);
  finalN.pos = 'final';
  finalN.s = finalN.s.map((stroke) => stroke.map(([x, y]) => [x, y * 0.5]));
  tagged.n = [...tagged.n, finalN];
  const shaped = shapeWord(loadLibrary(tagged), 'an', { seed: 7, key: ['an', 1], style: { jitter: 0, pressSd: 0, widthSd: 0 } });
  const n = shaped.placed[1].glyph;
  assert.ok(-Math.min(...n.polys.flatMap((p) => p.map(([, y]) => y))) < 0.3);
});

test('learned ordered pair height range avoids incompatible sentence forms', () => {
  const tagged = syntheticGlyphs();
  const yShift = (v, dy) => {
    const out = structuredClone(v);
    out.s = out.s.map((stroke) => stroke.map(([x, y]) => [x, y + dy]));
    return out;
  };
  const first = structuredClone(tagged.e[0]);
  first.pos = 'initial';
  const tooLow = yShift(tagged.n[0], 0);
  tooLow.pos = 'final';
  const inRange = yShift(tagged.n[1], -0.2);
  inRange.pos = 'final';
  tagged.e = [...tagged.e, first];
  tagged.n = [...tagged.n, tooLow, inRange];
  const model = { 'e>n@initial>final': { n: 9, range: [0.17, 0.23] } };
  const word = shapeWord(loadLibrary(tagged), 'en', {
    seed: 11, key: ['en', 1], style: { jitter: 0, pairHeight: model, pressSd: 0, widthSd: 0 },
  });
  const top = (g) => -Math.min(...g.polys.flatMap((p) => p.map(([, y]) => y)));
  const delta = top(word.placed[1].glyph) - top(word.placed[0].glyph);
  assert.ok(delta >= 0.15 && delta <= 0.25, `observed pair delta ${delta}`);
  const nearest = shapeWord(loadLibrary(tagged), 'en', {
    seed: 11, key: ['en', 2], style: { jitter: 0, pairHeight: { 'e>n@initial>final': { n: 9, range: [0.3, 0.4] } }, pressSd: 0, widthSd: 0 },
  });
  const nearestDelta = top(nearest.placed[1].glyph) - top(nearest.placed[0].glyph);
  assert.ok(nearestDelta >= 0.15 && nearestDelta <= 0.25, `closest available pair delta ${nearestDelta}`);
});

test('learned per-character position range filters extreme sentence heights', () => {
  const tagged = syntheticGlyphs();
  const short = structuredClone(tagged.n[0]);
  short.pos = 'final';
  const tall = structuredClone(tagged.n[1]);
  tall.pos = 'final';
  tall.s = tall.s.map((stroke) => stroke.map(([x, y]) => [x, y - 0.2]));
  tagged.n = [...tagged.n, short, tall];
  const word = shapeWord(loadLibrary(tagged), 'an', {
    seed: 5, key: ['an', 2], style: { jitter: 0, glyphHeight: { 'n@final': { n: 8, range: [0.58, 0.66] } } },
  });
  const top = -Math.min(...word.placed[1].glyph.polys.flatMap((p) => p.map(([, y]) => y)));
  assert.ok(top >= 0.55 && top <= 0.7, `position-specific top ${top}`);
});

test('editing a word leaves the other lines unchanged (randomness per position)', () => {
  const a = render(lib, 'eins zwei drei\nvier fünf sechs', opts());
  const b = render(lib, 'eins zwo drei\nvier fünf sechs', opts());
  assert.deepEqual(a.pages[0].lines[1], b.pages[0].lines[1]);
  assert.notDeepEqual(a.pages[0].lines[0], b.pages[0].lines[0]);
  // the shape of a word depends only on its text and which occurrence it is
  const s1 = shapeWord(lib, 'drei', { seed: 7, key: ['drei', 1] }), s2 = shapeWord(lib, 'drei', { seed: 7, key: ['drei', 1] });
  assert.deepEqual(s1, s2);
  assert.notDeepEqual(s1.placed, shapeWord(lib, 'drei', { seed: 7, key: ['drei', 2] }).placed);
});

test('word replacement preserves untouched ink and provides exact undo before editable export', () => {
  const options = opts();
  const original = render(lib, 'eins zwei drei', options);
  const before = original.pages[0].lines[0];
  assert.deepEqual(before.strokes, before.words.flatMap((word) => word.strokes));

  const edit = replaceWord(original, lib, 1, 'ab', options);
  const after = edit.document.pages[0].lines[0];
  assert.equal(after.text, 'eins ab drei');
  assert.strictEqual(after.words[0], before.words[0]);
  assert.strictEqual(after.words[2], before.words[2]);
  assert.deepEqual(after.words[0].strokes, before.words[0].strokes);
  assert.deepEqual(after.words[2].strokes, before.words[2].strokes);
  assert.equal((toXournal(edit.document).match(/<stroke /g) || []).length, after.strokes.length);
  assert.strictEqual(undoWordEdit(edit), original);
});

test('word replacement rejects overflow and unsupported characters without changing the source', () => {
  const options = opts();
  const original = render(lib, 'eins zwei drei', options);
  const snapshot = structuredClone(original);
  assert.throws(() => replaceWord(original, lib, 1, 'x'.repeat(500), options), /does not fit/);
  assert.throws(() => replaceWord(original, lib, 1, '@', options), /unsupported characters/);
  assert.deepEqual(original, snapshot);
});

test('word replacement can preserve an unrelated missing-character finding', () => {
  const options = opts();
  const original = render(lib, 'eins @ drei', options);
  const edit = replaceWord(original, lib, 2, 'ab', options);
  assert.deepEqual(edit.document.missing, original.missing);
  assert.strictEqual(edit.document.pages[0].lines[0].words[1], original.pages[0].lines[0].words[1]);
  assert.equal(edit.document.pages[0].lines[0].text, 'eins @ ab');
});

test('text stays inside the margins and lines do not overlap', () => {
  const text = 'Symmetrische Verschlüsselung nutzt einen gemeinsamen Schlüssel, asymmetrische ein Schlüsselpaar. '.repeat(12);
  const doc = render(lib, text, opts({ page: 'a5', margin: [15, 15, 15, 15] }));
  const xh = doc.xHeight, slack = 4 * LAYOUT.lineStartSd * xh;
  for (const [x] of allPts(doc)) {
    assert.ok(x >= 15 - slack && x <= 148 - 15 + slack, `x=${x}`);
  }
  assert.ok(doc.pages.length >= 1 && doc.overflow.length === 0);
  for (const pg of doc.pages) pg.lines.forEach((l, i) => i && assert.ok(l.rule > pg.lines[i - 1].rule));
});

test('long compounds are hyphenated at the end of a line', () => {
  const doc = render(lib, 'Die Donaudampfschifffahrtsgesellschaft und das Informationssicherheitsmanagementsystem',
    opts({ page: [80, 200], margin: [10, 10, 10, 10], hyphenMinGap: 2 }));
  const lines = doc.pages[0].lines.map((l) => l.text);
  assert.ok(lines.some((t) => /\p{L}-$/u.test(t)), lines.join(' | '));
  assert.equal(lines.join(' ').replace(/(\p{L})- /gu, '$1'),
    'Die Donaudampfschifffahrtsgesellschaft und das Informationssicherheitsmanagementsystem');
});

test('a word longer than a line without break points is reported, not lost', () => {
  const doc = render(lib, 'kurz xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx', opts({ page: [60, 100], margin: [10, 10, 10, 10] }));
  assert.deepEqual(doc.overflow, ['xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx']);
  const finding = inspectDocument(doc).find((f) => f.type === 'line-overflow');
  assert.deepEqual([finding.page, finding.line], [1, 2]);
  assert.match(finding.nextAction, /Shorten the word/);
});

test('quality check reports missing glyphs, clipping and overflow without judging clean output', () => {
  const doc = {
    pages: [{ width: 10, height: 10, lines: [{
      strokes: [{ pts: [[-1, 5], [2, 5]], w: 1, filled: false }], rule: 5, text: '§’', overflow: ['long'],
    }] }],
    missing: { '§': 1 }, substituted: { '’': 1 },
  };
  const findings = inspectDocument(doc);
  assert.deepEqual(findings.map((f) => f.type), ['missing-character', 'substituted-character', 'line-overflow', 'clipped-ink']);
  assert.ok(findings.every((f) => f.page === 1 && f.line === 1 && f.nextAction));
  assert.deepEqual(inspectDocument({
    pages: [{ width: 10, height: 10, lines: [] }], missing: {}, substituted: {},
  }), []);
});

test('quality check has no false alarms on a clean synthetic render', () => {
  const doc = render(lib, 'Hallo, Welt! 2026?', opts());
  assert.deepEqual(inspectDocument(doc), []);
});

test('quality check detects clipping on each edge but not ink that only touches an edge', () => {
  const line = (point) => ({ strokes: [{ pts: [point], w: 1, filled: false }], rule: 0, text: '' });
  const doc = {
    pages: [{
      width: 10, height: 10,
      lines: [
        line([-0.01, 5]), line([10.01, 5]), line([5, -0.01]), line([5, 10.01]),
        line([0.5, 5]), line([9.5, 5]), line([5, 0.5]), line([5, 9.5]),
      ],
    }],
    missing: {}, substituted: {},
  };
  assert.deepEqual(inspectDocument(doc).map(({ line: lineNumber, edges }) => [lineNumber, edges]), [
    [1, ['left']], [2, ['right']], [3, ['top']], [4, ['bottom']],
  ]);
});

test('missing characters are reported, look-alikes are used and reported', () => {
  assert.equal(resolve(lib, '’').kind, 'lookalike');                // ’ -> '
  assert.deepEqual(resolve(lib, 'é'), { draw: ['e'], kind: 'base' });   // accent missing -> base letter
  const doc = render(lib, 'a § b ’ é', opts());
  assert.deepEqual(doc.missing, { '§': 1 });
  assert.deepEqual(doc.substituted, { '’': 1, 'é': 1 });
  assert.deepEqual(inspectDocument(doc).map((finding) => finding.type), [
    'missing-character', 'substituted-character', 'substituted-character',
  ]);
});

test('empty lines stay empty, page breaks happen', () => {
  const doc = render(lib, 'a\n\nb', opts());
  assert.equal(doc.pages[0].lines.length, 3);
  assert.equal(doc.pages[0].lines[1].strokes.length, 0);
  const many = render(lib, Array.from({ length: 80 }, (_, i) => `Zeile ${i}`).join('\n'), opts());
  assert.ok(many.pages.length >= 3);
});

test('PDF: valid structure, offsets in the cross-reference table are correct', () => {
  const doc = render(lib, 'Hallo Welt.\nZweite Seite?', opts({ page: [100, 22], margin: [5, 5, 5, 5], lineSpacing: 8 }));
  assert.equal(doc.pages.length, 2);
  const pdf = toPDF(doc, { title: 'test' });
  const s = new TextDecoder('latin1').decode(pdf);
  assert.ok(s.startsWith('%PDF-1.4\n'));
  assert.ok(s.trimEnd().endsWith('%%EOF'));
  const startxref = Number(/startxref\n(\d+)/.exec(s)[1]);
  assert.equal(s.slice(startxref, startxref + 4), 'xref');
  const rows = s.slice(startxref).split('\n').slice(3).filter((l) => / n $/.test(l));
  rows.forEach((row, i) => {
    const off = Number(row.slice(0, 10));
    assert.equal(s.slice(off, off + `${i + 1} 0 obj`.length), `${i + 1} 0 obj`);
  });
  assert.match(s, /\/Count 2/);
  assert.match(s, /\nS\n/);
});

test('SVG: one document per page, a few paths per line (not one per letter)', () => {
  const text = 'Vertraulichkeit Integrität Verfügbarkeit Authentizität';
  const doc = render(lib, text, opts());
  const svg = toSVG(doc);
  assert.equal(svg.length, 1);
  const paths = (svg[0].match(/<path /g) || []).length;
  assert.ok(paths >= 1 && paths < [...text].length / 2, `${paths} paths`);
});

test('measured layout from a profile overrides the assumptions', () => {
  const form = {
    openTop: Array(11).fill(0.3), closeTop: Array(11).fill(0.5),
    openBottom: Array(11).fill(0.05), closeBottom: Array(11).fill(0.02),
    openWidth: Array(11).fill(0.07), closeWidth: Array(11).fill(0.1),
    topDelta: Array(11).fill(0.2), bottomDelta: Array(11).fill(-0.03),
    heightDelta: Array(11).fill(0.17), widthDelta: Array(11).fill(0.03),
    ranges: {
      openTop: [0.25, 0.35], closeTop: [0.45, 0.55],
      openBottom: [0.03, 0.07], closeBottom: [0.01, 0.04],
      openWidth: [0.06, 0.08], closeWidth: [0.09, 0.11],
      topDelta: [0.1, 0.3], bottomDelta: [-0.06, 0],
      heightDelta: [0.04, 0.3], widthDelta: [0.01, 0.05],
    },
  };
  const m = measured({
    x_height_pt: 6.6, word_gap: { n: 100, median: 1.5, q1: 1.2, q3: 1.8 }, baseline_offset: { n: 30, median: 0.25 },
    word_gap_types: {
      'num>op:divide': { n: 3, contexts: 2, ratio: 0.3 },
      'op:divide>num': { n: 3, contexts: 1, ratio: 0.4 },
    },
    word_vertical_types: {
      'op:dash': { n: 3, contexts: 2, median: 0.18 },
      'op:divide': { n: 3, contexts: 1, median: 0.3 },
    },
    line_slope_deg: { n: 30, mean: -0.1, sd: 0.2 }, drift: { model: 'exponential', drift_sd: 0.15, range: 4.2 },
    letter_spacing: {
      n: 100,
      punct: {
        n: 10, quantiles: Array(11).fill(0.6),
        by_pair: { '?>„': { n: 5, contexts: 4, quantiles: Array(11).fill(0.8) } },
        by_enclosure: { '„>“': { n: 5, contexts: 4, open: Array(11).fill(0.25), close: Array(11).fill(0.35), form } },
      },
      area: {
        n: 40, quantiles: Array(21).fill(0.3),
        by_pair: {
          'k>l': { n: 5, contexts: 4, quantiles: [0.2, 0.4] },
          'a>b': { n: 2, contexts: 1, quantiles: [0.3, 0.5] },
        },
        after: { k: { n: 5, contexts: 4, median: 0.35 } },
        before: { l: { n: 5, contexts: 4, median: 0.25 } },
      },
    },
  });
  assert.ok(Math.abs(m.xHeight - 6.6 * 25.4 / 72) < 1e-9);
  assert.deepEqual(m.wordGap, { median: 1.5, q1: 1.2, q3: 1.8 });
  assert.ok(Math.abs(m.wordGapTypes['num>op:divide'] - 0.7375) < 1e-12);
  assert.equal(m.wordGapTypes['op:divide>num'], undefined);
  assert.deepEqual(m.wordVerticalTypes, { 'op:dash': 0.18 });
  assert.deepEqual(m.drift, { sd: 0.15, range: 4.2 });
  assert.deepEqual(m.punctPairClearance['?>„'], { n: 5, contexts: 4, quantiles: Array(11).fill(0.8) });
  assert.deepEqual(m.punctEnclosureClearance['„>“'], {
    n: 5, contexts: 4, open: Array(11).fill(0.25), close: Array(11).fill(0.35), form,
  });
  assert.deepEqual(measured({
    letter_spacing: {
      punct: {
        by_enclosure: { '(>)': { n: 3, contexts: 2, open: [0.1, 0.2], close: [0.3, 0.4] } },
      },
    },
  }).punctEnclosureClearance, {
    '(>)': { n: 3, contexts: 2, open: [0.1, 0.2], close: [0.3, 0.4] },
  }, 'punctuation pair evidence loads without area-spacing measurements');
  const invalidForm = measured({
    letter_spacing: {
      punct: {
        by_enclosure: {
          '(>)': {
            n: 3, contexts: 2, open: [0.1, 0.2], close: [0.3, 0.4],
            form: { ...form, openTop: [Number.NaN] },
          },
        },
      },
    },
  }).punctEnclosureClearance['(>)'];
  assert.equal(invalidForm.form, undefined, 'malformed pair geometry is ignored while its valid gaps remain usable');
  assert.deepEqual(m.letterAreaClearance, Array(21).fill(0.3));
  assert.deepEqual(m.letterPairAreaClearance, { 'k>l': { n: 5, contexts: 4, quantiles: [0.2, 0.4] } });
  assert.deepEqual(m.letterAreaAfter, { k: { n: 5, contexts: 4, median: 0.35 } });
  assert.deepEqual(m.letterAreaBefore, { l: { n: 5, contexts: 4, median: 0.25 } });
  assert.deepEqual(measured({ word_gap: { n: 5, median: 9, q1: 9, q3: 9 } }), {});   // too few gaps: not used
});

test('area spacing uses ordered pair data, then character sides, then the profile prior', () => {
  const global = Array(21).fill(0.1), pair = Array(11).fill(0.8);
  const style = {
    clearance: global, areaClearance: global, pairAreaClearance: { 'k>l': { n: 20, quantiles: pair } },
    areaAfter: { k: { n: 4, shift: 0.4 } }, jitter: 0, pressSd: 0, widthSd: 0,
  };
  const shaped = (word) => shapeWord(lib, word, { seed: 7, key: [word, 1], style });
  const kl = shaped('kl'), reverse = shaped('lk'), sideOnly = shaped('ka');
  assert.ok(kl.spacing.clear[1] > reverse.spacing.clear[1] + 0.4, 'the supported ordered pair adjusts the area target');
  assert.ok(sideOnly.spacing.clear[1] > reverse.spacing.clear[1], 'an unseen pair falls back to its measured character side');
  assert.ok(kl.spacing.area[1] && reverse.spacing.area[1], 'measured area spacing is used for letter pairs');
});

test('render applies area spacing, shrinks pair estimates, and ignores unsupported pairs', () => {
  const common = {
    seed: 7, page: [100, 100], margin: [0, 0, 0, 0], rules: [50], xHeight: 1, lineSpacing: 8,
    lineStartSd: 0, slopeDeg: { mean: 0, sd: 0 }, drift: { sd: 0, range: 1 }, baselineOffset: 0, hyphenate: false,
    style: { jitter: 0, pressSd: 0, widthSd: 0 },
    letterClearance: Array(21).fill(0.1),
    letterAreaClearance: Array(21).fill(0.1),
  };
  const secondLetterX = (doc) => Math.min(...doc.pages[0].lines[0].strokes[1].pts.map(([x]) => x));
  const pooled = render(lib, 'kl', common);
  const paired = render(lib, 'kl', {
    ...common,
    letterPairAreaClearance: { 'k>l': { n: 20, contexts: 20, quantiles: Array(11).fill(0.8) } },
  });
  const unsupported = render(lib, 'kl', {
    ...common,
    letterPairAreaClearance: { 'k>l': { n: 2, contexts: 2, quantiles: Array(11).fill(0.8) } },
  });
  assert.ok(secondLetterX(paired) > secondLetterX(pooled) + 0.15,
    'supported pair spacing is blended with the profile-wide spacing');
  assert.equal(secondLetterX(unsupported), secondLetterX(pooled), 'unsupported pair spacing uses the pooled fallback');
});

test('operator word gaps use directional measurements and their measured vertical offset', () => {
  const operatorLib = loadLibrary({
    '8': [{ adv: 0.5, s: [[[0, 0], [0.2, -0.4], [0.4, 0]]] }],
    '-': [{ adv: 0.35, s: [[[0, -0.2], [0.35, -0.2]]] }],
    '2': [{ adv: 0.5, s: [[[0, -0.4], [0.4, 0]]] }],
  });
  const common = {
    seed: 7, page: [100, 100], margin: [0, 0, 0, 0], rules: [50], xHeight: 1, lineSpacing: 8,
    lineStartSd: 0, slopeDeg: { mean: 0, sd: 0 }, drift: { sd: 0, range: 1 }, baselineOffset: 0,
    hyphenate: false, simplify: 0, wordGap: { median: 1, q1: 1, q3: 1 },
  };
  const ordinary = render(operatorLib, '8 - 2', common).pages[0].lines[0].strokes;
  const measured = render(operatorLib, '8 - 2', {
    ...common, wordGapTypes: { 'num>op:dash': 0.4 }, wordVerticalTypes: { 'op:dash': 0.2 },
  }).pages[0].lines[0].strokes;
  assert.ok(measured[1].pts[0][0] < ordinary[1].pts[0][0] - 0.3, 'measured number/operator gaps tighten the tokens');
  const signAt = (wordGapTypes) => render(operatorLib, '8 - 2', { ...common, wordGapTypes }).pages[0].lines[0].strokes[1].pts[0][0];
  assert.equal(signAt({ 'num>mark': 0.4 }), signAt({ 'num>op:dash': 0.4 }), 'without the exact pair the pool of all signs decides');
  assert.equal(signAt({ 'num>mark': 0.4, 'num>op:dash': 0.8 }), signAt({ 'num>op:dash': 0.8 }), 'the exact pair goes first');
  for (const height of [0.2, 0.9]) {
    const dash = render(operatorLib, '8 - 2', { ...common, wordVerticalTypes: { 'op:dash': height } }).pages[0].lines[0].strokes[1].pts;
    assert.ok(Math.abs(50 - dash[0][1] - height) < 1e-9, 'a dash stands at the measured height, whatever the height of its glyph');
  }

  const taggedLib = loadLibrary({
    '8': [{ adv: 0.5, s: [[[0, 0], [0.2, -0.4], [0.4, 0]]] }],
    '-': [{ adv: 0.35, s: [[[0, -0.2], [0.35, -0.2]]], pos: 'single' }],
    '2': [{ adv: 0.5, s: [[[0, -0.4], [0.4, 0]]] }],
  });
  const taggedBase = render(taggedLib, '8 - 2', common).pages[0].lines[0].strokes[1].pts;
  const taggedMeasured = render(taggedLib, '8 - 2', {
    ...common, wordVerticalTypes: { 'op:dash': 0.2 },
  }).pages[0].lines[0].strokes[1].pts;
  assert.deepEqual(taggedMeasured, taggedBase, 'a sentence-positioned operator is not shifted a second time');
});

test('punctuation variants use boundary positions and ordered pair clearance', () => {
  const punctuationLib = loadLibrary({
    a: [{ adv: 0.5, s: [[[0, 0], [0.4, -0.4]]] }],
    '?': [
      { adv: 0.35, s: [[[0, -0.15], [0.25, 0]]], pos: 'medial' },
      { adv: 0.35, s: [[[0, -0.4], [0.25, 0]]], pos: 'final' },
    ],
    '„': [
      { adv: 0.2, s: [[[0, -0.05], [0.1, 0]]], pos: 'initial' },
      { adv: 0.2, s: [[[0, -0.35], [0.1, -0.25]]], pos: 'final' },
    ],
  });
  const style = { jitter: 0, widthSd: 0, pressSd: 0, punctClearance: Array(11).fill(0.1) };
  const start = shapeWord(punctuationLib, '„a', { seed: 3, key: ['start'], style });
  const end = shapeWord(punctuationLib, 'a„', { seed: 3, key: ['end'], style });
  const top = (word, i) => Math.min(...word.placed[i].glyph.polys.flatMap((stroke) => stroke.map(([, y]) => y)));
  assert.ok(top(start, 0) > top(end, 1), 'opening and closing punctuation choose their own observed position variants');

  const pooled = shapeWord(punctuationLib, 'a?„', { seed: 3, key: ['pair'], style });
  const paired = shapeWord(punctuationLib, 'a?„', {
    seed: 3, key: ['pair'], style: {
      ...style, punctPairClearance: { '?>„': { n: 20, quantiles: Array(11).fill(0.9) } },
    },
  });
  assert.ok(top(pooled, 1) > -0.25, 'a question mark before a closing quote uses its medial variant');
  assert.ok(paired.spacing.clear[2] > pooled.spacing.clear[2] + 0.3,
    'supported ordered punctuation clearance replaces the pooled target conservatively');
});

test('matched delimiters use a shared sample for both measured inner gaps', () => {
  const enclosureLib = loadLibrary({
    '(': [{ adv: 0.2, s: [[[0.05, 0], [0.05, -0.3]]] }],
    ')': [{ adv: 0.2, s: [[[0.05, 0], [0.05, -0.3]]] }],
    a: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
    b: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
  });
  const open = Array.from({ length: 11 }, (_, i) => 0.1 + i * 0.02);
  const close = open.map((v) => 0.5 - v);
  const supported = {
    jitter: 0, widthSd: 0, pressSd: 0, punctClearance: Array(11).fill(0.25),
    punctEnclosureClearance: { '(>)': { n: 20, contexts: 10, open, close } },
  };
  const paired = (seed) => shapeWord(enclosureLib, '(ab)', { seed, key: ['pair'], style: supported }).spacing.clear;
  const first = paired(1), second = paired(2);
  assert.ok(Math.abs(first[1] + first[3] - second[1] - second[3]) < 1e-9,
    'both sides use the same sampled point on the paired profile quantiles');

  const unsupported = shapeWord(enclosureLib, '(ab)', {
    seed: 1, key: ['pair'], style: {
      ...supported, punctEnclosureClearance: { '(>)': { n: 2, contexts: 2, open, close } },
    },
  });
  assert.deepEqual(unsupported.spacing.clear, shapeWord(enclosureLib, '(ab)', {
    seed: 1, key: ['pair'], style: { ...supported, punctEnclosureClearance: {} },
  }).spacing.clear, 'sparse delimiter evidence keeps the existing punctuation fallback');
});

test('matched delimiters select glyph variants by paired measured dimensions', () => {
  const enclosureLib = loadLibrary({
    '(': [
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.2]]] },
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.6]]] },
    ],
    ')': [
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.2]]] },
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.6]]] },
    ],
    a: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
    b: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
  });
  const form = {
    openTop: Array(11).fill(0.2), closeTop: Array(11).fill(0.6),
    openBottom: Array(11).fill(0), closeBottom: Array(11).fill(0),
    openWidth: Array(11).fill(0), closeWidth: Array(11).fill(0),
    topDelta: Array(11).fill(0.4), bottomDelta: Array(11).fill(0),
    heightDelta: Array(11).fill(0.4), widthDelta: Array(11).fill(0),
    ranges: {
      openTop: [0.19, 0.21], closeTop: [0.59, 0.61],
      openBottom: [0, 0], closeBottom: [0, 0], openWidth: [0, 0], closeWidth: [0, 0],
      topDelta: [0.39, 0.41], bottomDelta: [0, 0],
      heightDelta: [0.39, 0.41], widthDelta: [0, 0],
    },
  };
  const word = shapeWord(enclosureLib, '(ab)', {
    seed: 1, key: ['pair'],
    style: {
      jitter: 0, widthSd: 0, pressSd: 0, punctClearance: Array(11).fill(0.25),
      punctEnclosureClearance: {
        '(>)': { n: 20, contexts: 10, open: Array(11).fill(0.1), close: Array(11).fill(0.1), form },
      },
    },
  });
  const top = (glyph) => -Math.min(...glyph.polys.flatMap((stroke) => stroke.map(([, y]) => y)));
  assert.ok(Math.abs(top(word.placed[0].glyph) - 0.2) < 1e-9);
  assert.ok(Math.abs(top(word.placed[3].glyph) - 0.6) < 1e-9);
});

test('layout keeps matched punctuation spacing paired across word boundaries', () => {
  const enclosureLib = loadLibrary({
    '„': [
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.2]]] },
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.6]]] },
    ],
    '“': [
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.2]]] },
      { adv: 0.2, s: [[[0.05, 0], [0.05, -0.6]]] },
    ],
    a: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
    b: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
    c: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
    d: [{ adv: 0.3, s: [[[0.05, 0], [0.05, -0.42]]] }],
  });
  const pair = {
    n: 20, contexts: 10,
    open: Array.from({ length: 11 }, (_, i) => 0.1 + i * 0.02),
    close: Array.from({ length: 11 }, (_, i) => 0.3 - i * 0.02),
  };
  const xh = enclosureLib.xHeight;
  const q = (value) => Array(11).fill(value / xh);
  pair.form = {
    openTop: q(0.2), closeTop: q(0.6),
    openBottom: q(0), closeBottom: q(0), openWidth: q(0), closeWidth: q(0),
    topDelta: q(0.4), bottomDelta: q(0), heightDelta: q(0.4), widthDelta: q(0),
    ranges: {
      openTop: [0.19 / xh, 0.21 / xh], closeTop: [0.59 / xh, 0.61 / xh],
      openBottom: [0, 0], closeBottom: [0, 0], openWidth: [0, 0], closeWidth: [0, 0],
      topDelta: [0.39 / xh, 0.41 / xh], bottomDelta: [0, 0],
      heightDelta: [0.39 / xh, 0.41 / xh], widthDelta: [0, 0],
    },
  };
  const common = {
    seed: 7, page: [100, 100], margin: [0, 0, 0, 0], rules: [50], xHeight: 1, lineSpacing: 8,
    lineStartSd: 0, slopeDeg: { mean: 0, sd: 0 }, drift: { sd: 0, range: 1 }, baselineOffset: 0,
    hyphenate: false, simplify: 0, wordGap: { median: 1, q1: 1, q3: 1 },
    style: { jitter: 0, widthSd: 0, pressSd: 0, punctClearance: Array(11).fill(0.25) },
    punctEnclosureClearance: { '„>“': pair },
  };
  const gaps = (seed) => {
    const words = render(enclosureLib, '„ab cd“', { ...common, seed }).pages[0].lines[0].words;
    const bounds = (stroke) => [
      Math.min(...stroke.pts.map(([x]) => x)),
      Math.max(...stroke.pts.map(([x]) => x)),
    ];
    const left = words[0].strokes, right = words[1].strokes;
    return [bounds(left[1])[0] - bounds(left[0])[1], bounds(right[2])[0] - bounds(right[1])[1]];
  };
  const first = gaps(1), second = gaps(2);
  assert.ok(Math.abs(first[0] + first[1] - second[0] - second[1]) < 1e-8,
    'the opening and closing edges share one sampled enclosure target across tokens');
  const words = render(enclosureLib, '„ab cd“', { ...common, seed: 3 }).pages[0].lines[0].words;
  const height = (stroke) => Math.max(...stroke.pts.map(([, y]) => y)) - Math.min(...stroke.pts.map(([, y]) => y));
  assert.ok(height(words[1].strokes[2]) > height(words[0].strokes[0]) * 2.5,
    'the paired shape sample reaches both delimiters even when they are in separate tokens');
});

test('word splits preserve measured area spacing only within each piece', () => {
  const word = shapeWord(lib, 'klab', {
    seed: 7, key: ['klab', 1],
    style: {
      areaClearance: Array(21).fill(0.1),
      pairAreaClearance: {
        'k>l': { n: 20, quantiles: Array(11).fill(0.8) },
        'l>a': { n: 20, quantiles: Array(11).fill(0.6) },
        'a>b': { n: 20, quantiles: Array(11).fill(0.6) },
      },
      jitter: 0, pressSd: 0, widthSd: 0,
    },
  });
  const [head, tail] = splitWord(lib, word, 2, { seed: 7 });
  assert.equal(head.spacing.area[1], true);
  assert.equal(head.spacing.area[2], false, 'the inserted hyphen does not reuse the pair target across the break');
  assert.equal(head.spacing.clear[2], head.spacing.fallbackClear[2],
    'the inserted hyphen uses clearance fallback, not the original letter-pair target');
  assert.equal(tail.spacing.area[0], false, 'the new word start has no left-neighbour area target');
  assert.equal(tail.spacing.area[1], true, 'the original target inside the tail remains active');
});

test('area spacing falls back when glyphs share too few ink bands', () => {
  const leftR = Array(30).fill(null), rightL = Array(30).fill(null);
  leftR[5] = leftR[6] = 0.5;
  rightL[5] = rightL[6] = 0.1;
  const blank = Array(30).fill(null);
  const left = { ch: 'a', polys: [], filled: false, w: 0.05, W: 1, L: blank, R: leftR };
  const right = { ch: 'b', polys: [], filled: false, w: 0.05, W: 1, L: rightL, R: blank };
  const spacing = { clear: [undefined, 0.2], joined: [false, false], area: [false, true], fallbackClear: [undefined, 0.2] };
  const area = place([left, right], spacing);
  const clearance = place([left, right], { ...spacing, area: [false, false] });
  assert.equal(area[1].x, clearance[1].x);
});

test('area placement reaches its weighted white-space target', () => {
  const word = shapeWord(lib, 'kl', {
    seed: 7, key: ['kl', 1],
    style: {
      areaClearance: Array(21).fill(0.1),
      pairAreaClearance: { 'k>l': { n: 20, quantiles: Array(11).fill(0.8) } },
      jitter: 0, pressSd: 0, widthSd: 0,
    },
  });
  const [left, right] = word.placed;
  let total = 0, weightSum = 0;
  for (let i = 0; i < left.glyph.R.length; i++) {
    if (left.glyph.R[i] === null || right.glyph.L[i] === null) continue;
    const y = -1.1 + (i + 0.5) * 0.05;
    const weight = y >= -0.42 && y <= 0 ? 1 : 0.25;
    const gap = right.x + right.glyph.L[i] - left.x - left.glyph.R[i];
    total += Math.max(0, gap) * weight;
    weightSum += weight;
  }
  assert.ok(Math.abs(total / weightSum - word.spacing.clear[1]) < 0.001);
});

test('line simplification keeps the ends and stays within the tolerance', () => {
  const pts = Array.from({ length: 50 }, (_, i) => [i * 0.1, Math.sin(i / 5) * 0.5]);
  const s = simplify(pts, 0.02);
  assert.deepEqual(s[0], pts[0]);
  assert.deepEqual(s[s.length - 1], pts[pts.length - 1]);
  assert.ok(s.length < pts.length);
  // every dropped point is within 0.02 of the simplified polyline
  const dist = (p, a, b) => {
    const dx = b[0] - a[0], dy = b[1] - a[1], t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)));
    return Math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy);
  };
  for (const p of pts) {
    const d = Math.min(...s.slice(1).map((b, i) => dist(p, s[i], b)));
    assert.ok(d <= 0.02 + 1e-9, String(d));
  }
});

test('separate: no two neighbouring letters overlap, and the white between them is at least the given value', () => {
  // wide "letters" that would overlap with a negative measured clearance
  const widths = lib.chars.get('a')[0];
  const style = { separate: 0.025, clearance: [-0.2, -0.1, 0, 0.05] };
  for (const w of ['aaaa', 'abcde', 'mmnn', 'hello']) {
    const plain = shapeWord(lib, w, { seed: 3, key: [w, 1], style: { clearance: style.clearance } });
    const sep = shapeWord(lib, w, { seed: 3, key: [w, 1], style });
    for (let i = 1; i < sep.placed.length; i++) {
      const a = sep.placed[i - 1], b = sep.placed[i];
      assert.ok(inkGap(a.glyph, a.x, b.glyph, b.x) >= 0.025 - 1e-3, `${w}[${i}] keeps its distance`);
    }
    assert.ok(sep.width >= plain.width - 1e-9, 'separating never pulls letters closer');
  }
  assert.ok(widths);
});

test('no wobble by default: with the variation off a letter is a straight copy of its glyph (round 7)', () => {
  // the old default bent every letter with two sine waves (0.011 em, tripled by jitter 3): shaky strokes the writer never makes
  const w = shapeWord(lib, 'n', { seed: 3, key: ['n', 1], style: { jitter: 0, widthSd: 0, pressSd: 0 } });
  const src = lib.chars.get('n').map((v) => v.s[0]);
  const got = w.placed[0].glyph.polys[0];
  const same = src.some((s) => s.length === got.length && s.every((p, i) => i === 0 || Math.abs((p[0] - s[i - 1][0]) - (got[i][0] - got[i - 1][0])) < 1e-9 && Math.abs((p[1] - s[i - 1][1]) - (got[i][1] - got[i - 1][1])) < 1e-9));
  assert.ok(same, 'a letter without variation must be one of the glyphs, only moved');
  // with an explicit wobble the strokes do bend
  const b = shapeWord(lib, 'n', { seed: 3, key: ['n', 1], style: { jitter: 1, wobble: 0.03, widthSd: 0, pressSd: 0 } }).placed[0].glyph.polys[0];
  const d = src.map((s) => s.length === b.length ? Math.max(...s.map((p, i) => i ? Math.abs((p[1] - s[i - 1][1]) - (b[i][1] - b[i - 1][1])) : 0)) : Infinity);
  assert.ok(Math.min(...d) > 0.005, 'wobble 0.03 must change the shape');
});

test('punctuation pairs use their own clearance when the writer\'s is measured (round 7)', () => {
  const lay = measured({ x_height_pt: 7, letter_spacing: { n: 100, clearance: { quantiles: Array(21).fill(0.4) }, punct: { n: 20, quantiles: Array(11).fill(1.0) } } });
  assert.equal(lay.punctClearance.length, 11);
  const style = { clearance: Array(21).fill(0.4 * lib.xHeight), punctClearance: Array(11).fill(1.0 * lib.xHeight), separate: 0.02 };
  const g = (word) => shapeWord(lib, word, { seed: 5, key: [word, 1], style: { ...style, jitter: 0, widthSd: 0, pressSd: 0 } });
  const gap = (s, i) => s.placed[i].x - (s.placed[i - 1].x + s.placed[i - 1].glyph.W);
  assert.ok(gap(g('a,'), 1) > gap(g('ab'), 1) + 0.1, 'a comma stands farther from the letter than a letter does');
});

test('inspect: letters stay in their size range, capitals stay clearly higher than lower case (round 8)', () => {
  const top = (g) => -Math.min(...g.polys.flat().map((p) => p[1]));
  const run = (style) => {
    const rel = []; let capLow = 0, n = 0;
    const want = Math.max(...lib.chars.get('n').map((v) => -Math.min(...v.s.flat().map((p) => p[1]))));     // the glyphs' own height
    for (let i = 0; i < 300; i++) {
      const s = shapeWord(lib, 'Nn', { seed: 11, key: ['Nn', i], style: { jitter: 6, widthSd: 0, pressSd: 0, ...style } });
      const cap = top(s.placed[0].glyph), low = top(s.placed[1].glyph);
      rel.push(low / want); n++; if (cap < 1.3 * low) capLow++;
    }
    return { out: rel.filter((v) => v < 0.8 || v > 1.25).length / n, capLow: capLow / n };
  };
  const off = run({}), on = run({ inspect: { lo: 0.8, hi: 1.25 } });
  assert.ok(off.out > 0.1, `without inspect extremes are common (${off.out})`);
  assert.ok(on.out < 0.03, `with inspect they are rare (${on.out})`);
  assert.ok(on.capLow <= off.capLow, 'capitals do not get lower');
});

test('reroll: only the named word changes (round 8)', () => {
  const text = 'Das ist ein kleiner Test mit einem langen Wort';
  const a = render(lib, text, opts());
  const b = render(lib, text, opts({ rerolls: { kleiner: 1 } }));
  const same = (x, y) => JSON.stringify(x) === JSON.stringify(y);
  assert.ok(!same(allPts(a), allPts(b)), 'the drawn text must differ');
  const c = render(lib, text, opts({ rerolls: { kleiner: 2 } }));
  assert.ok(!same(allPts(b), allPts(c)), 'rerolling again gives another version');
  const d = render(lib, text, opts({ rerolls: { kleiner: 1 } }));
  assert.ok(same(allPts(b), allPts(d)), 'the same reroll is reproducible');
});

test('reroll list: a string is split at | so that words with a comma can be named', async () => {
  const { parseRerolls } = await import('../lib/commands.js');
  assert.deepEqual(parseRerolls('Brot,|kauft|kauft'), { 'Brot,': 1, kauft: 2 });
  assert.deepEqual(parseRerolls(['a', 'b#2']), { a: 1, 'b#2': 1 });
});

test('a word longer than a line does not leave an empty line behind it', () => {
  const lib = loadLibrary(syntheticGlyphs());
  const long = 'x'.repeat(200);
  const lines = (text) => render(lib, text).pages[0].lines.map((l) => l.text);
  assert.deepEqual(lines(`a\n${long}\nb`), ['a', long, 'b']);
  assert.deepEqual(lines(`a ${long} b`), ['a', long, 'b']);
});

/** Letters n, u, i with sources: `words` are written one after another, every letter is linked to the next one of its word. */
function linkedLibrary(words, { slant = () => 0, height = () => 0.42 } = {}) {
  const g = {};
  let id = 0;
  words.forEach((word, w) => [...word].forEach((ch, k) => {
    const h = height(w), dx = Math.tan(slant(w) * Math.PI / 180) * h;
    const v = { adv: 0.3, s: [[[0.03, 0], [0.03 + dx, -h], [0.25 + dx, -h], [0.25, 0]]], id: id++,
      pos: word.length === 1 ? 'single' : k === 0 ? 'initial' : k === word.length - 1 ? 'final' : 'medial' };
    if (k < word.length - 1) { v.nx = id; v.ng = 0.111; }
    (g[ch] ??= []).push(v);
  }));
  return g;
}
const seq = (text) => [...text].map((_, i) => (i === 0 ? 'initial' : i === text.length - 1 ? 'final' : 'medial'));

test('units: letters that were written together stay together', () => {
  const lib2 = loadLibrary(linkedLibrary(['nui', 'iun', 'uni', 'nnu', 'uin', 'niu']));
  let whole = 0, linked = 0, pairs = 0;
  for (let s = 0; s < 200; s++) {
    const plan = planUnits(lib2, [...'uni'], seq('uni'), prng(s));
    const vs = plan.map((j, k) => lib2.chars.get('uni'[k])[j]);
    const links = vs.slice(1).filter((v, k) => vs[k].nx === v.id).length;
    linked += links; pairs += 2; whole += links === 2;
  }
  assert.ok(whole / 200 > 0.6, `whole word ${whole}/200`);
  assert.ok(whole < 200, 'the choice stays random');
  assert.ok(linked / pairs > 0.7);
  // the real clearance of the source is used between linked letters (minus one pen width)
  const w = shapeWord(lib2, 'uni', { seed: 1, key: ['uni', 1], style: { units: true, jitter: 0, pressSd: 0, widthSd: 0 } });
  assert.ok(w.spacing.clear.slice(1).some((c) => Math.abs(c - (0.111 - 0.058)) < 1e-9));
});

test('units: separation leaves the distance of linked letters alone and keeps the others apart', () => {
  const g = linkedLibrary(['nu', 'n', 'u']);
  g.n[0].ng = 0.02;                                                    // the writer let these two touch (pen 0.058)
  const lib2 = loadLibrary(g), kinds = new Set();
  for (let s = 0; s < 60; s++) {
    const w = shapeWord(lib2, 'nu', { seed: s, key: ['nu', 1], style: { units: true, separate: 0.025, jitter: 0, pressSd: 0, widthSd: 0, clearance: [0.01, 0.02] } });
    const [a, b] = w.placed, gap = inkGap(a.glyph, a.x, b.glyph, b.x);
    kinds.add(!!b.linked);
    if (b.linked) assert.ok(gap < 0, `linked ${gap}`); else assert.ok(gap >= 0.02, `not linked ${gap}`);
  }
  assert.deepEqual([...kinds].sort(), [false, true]);
});

test('units: without a common source the neighbours fit in slant and height, and single letters are the fallback', () => {
  // even sources lean right and are tall, odd ones stand upright and are small; no source contains "un"
  const lib2 = loadLibrary(linkedLibrary(['u', 'u', 'n', 'n', 'u', 'u', 'n', 'n'], { slant: (w) => (w % 2 ? 0 : 25), height: (w) => (w % 2 ? 0.36 : 0.48) }));
  let same = 0;
  for (let s = 0; s < 300; s++) {
    const [a, b] = planUnits(lib2, ['u', 'n'], ['initial', 'final'], prng(s));
    same += a % 2 === b % 2;
  }
  assert.ok(same / 300 > 0.75, `alike in ${same}/300`);
  const plain = shapeWord(lib, 'Haus', { seed: 3, key: ['Haus', 1], style: { units: true } });      // a library without links or positions
  assert.equal(plain.placed.length, 4);
  assert.equal(plain.missing.length, 0);
});

test('units: a join is taken up by a letter that begins with one, and a double letter is not one drawing twice', () => {
  const g = linkedLibrary(['u', 'n', 'n', 'n', 'n']);
  g.u[0].jo = 0; g.n[2].ji = 0;                                     // u ends at y = 0; only the third n begins with a join there
  const lib2 = loadLibrary(g);
  let hit = 0;
  for (let s = 0; s < 200; s++) {
    hit += planUnits(lib2, ['u', 'n'], ['single', 'single'], prng(s), { joins: true })[1] === 2;
    const [a, b] = planUnits(lib2, ['n', 'n'], ['single', 'single'], prng(s));
    assert.notEqual(a, b);
  }
  assert.ok(hit / 200 > 0.45, `join taken up in ${hit}/200 (chance 0.25)`);
});

test('units: a letter that was joined in the source stands neither alone nor next to an unjoined letter', () => {
  const g = linkedLibrary(['un', 'un', 'nu', 'n', 'u']);
  g.u[0].jo = 0; g.n[0].ji = 0;                                     // the first "un" was written in one stroke
  const lib2 = loadLibrary(g);
  let both = 0;
  for (let s = 0; s < 200; s++) {
    const [u, n] = planUnits(lib2, ['u', 'n'], ['initial', 'final'], prng(s), { joins: true });
    assert.equal(u === 0, n === 0, 'both halves or none');
    both += u === 0;
    const [n1, u1] = planUnits(lib2, ['n', 'u'], ['initial', 'final'], prng(s), { joins: true });
    assert.ok(n1 !== 0 && u1 !== 0, 'no half join at the ends of a word');
  }
  assert.ok(both > 40 && both < 160, `one of two source pairs was joined, drawn ${both}/200`);
  // the page says which letters are joined, and the joined letters are one stroke
  for (const line of render(lib2, 'un un un un un un', opts({ style: { units: true, joins: true } })).pages[0].lines) {
    for (const w of line.words) assert.equal(w.strokes.length, 2 - w.joins.length);
    assert.ok(line.words.some((w) => w.joins.length) && line.words.some((w) => !w.joins.length));
  }
});

test('units: same seed, same page; editing a word leaves the other lines unchanged; off by default', () => {
  const lib2 = loadLibrary(syntheticGlyphs(), linkedLibrary(['nui', 'iun', 'uni', 'nnu', 'uin', 'niu']));
  const draw = (t, style) => render(lib2, t, opts({ style })).pages.flatMap((p) => p.lines.map((l) => JSON.stringify(l.strokes)));
  const u = { units: true, joins: true }, a = draw('uni nun\ninnu uni\nniu', u);
  assert.deepEqual(a, draw('uni nun\ninnu uni\nniu', u));
  const b = draw('uni nun\nnnnn uni\nniu', u);
  assert.equal(a[0], b[0]); assert.equal(a[2], b[2]); assert.notEqual(a[1], b[1]);
  assert.notDeepEqual(a, draw('uni nun\ninnu uni\nniu', { joins: true }));
});

test('wordSpacing: the gaps of a word are narrow or wide together, their overall distribution stays', () => {
  const q = Array.from({ length: 21 }, (_, i) => 0.1 + i * 0.01);
  const words = (wordSpacing) => Array.from({ length: 400 }, (_, i) => shapeWord(lib, 'nunmnu', {
    seed: 5, key: ['w', i], style: { clearance: q, areaClearance: q, jitter: 0, ...(wordSpacing ? { wordSpacing } : {}) },
  }).spacing.clear.slice(1));
  const mean = (a) => a.reduce((x, y) => x + y, 0) / a.length;
  const sd = (a) => { const m = mean(a); return Math.sqrt(mean(a.map((v) => (v - m) ** 2))); };
  const own = words(0), shared = words(0.5);
  assert.ok(sd(shared.map(mean)) > 1.4 * sd(own.map(mean)));
  assert.ok(Math.abs(mean(shared.flat()) - mean(own.flat())) < 0.005);
  assert.ok(Math.abs(sd(shared.flat()) / sd(own.flat()) - 1) < 0.1);
  assert.deepEqual(words(0.5), shared);
});
