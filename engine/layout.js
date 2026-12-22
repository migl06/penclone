// @ts-check
/* Page layout: text -> lines -> pages, with hyphenation and a line model. No DOM; output is plain geometry in mm.
 *
 * Every number has a source (docs/decisions.md §5). "measured" values are read from the profile's layout.json, which
 * pipeline/measure_layout.py writes from the writer's own sample sheet v2; the fallbacks below are used only when a
 * profile has no such measurement and are marked as assumptions. */
import { stream, gauss } from './rng.js';
import {
  PUNCTUATION_CLOSE_TO_OPEN, PUNCTUATION_OPEN_TO_CLOSE, punctuationEnclosureTargets, shapeWord, splitWord, SHAPE,
} from './shape.js';
import { wordBreaks } from './hyphenate.js';
import { resolvePaper, writingArea } from './paper.js';

/** Length (x-heights) over which the two ends of a join are bent towards each other. */
const JOIN_SPAN = 0.4;

export const PAGES = { a4: [210, 297], a5: [148, 210], letter: [215.9, 279.4] };   // mm (ISO 216, ANSI)

export const LAYOUT = {
  page: 'a4',
  margin: [20, 20, 20, 20],      // top, right, bottom, left in mm (assumption)
  xHeight: 2.5,                  // mm; fallback when the profile has no measured x-height (assumption)
  lineSpacing: 8,                // mm (assumption: between US college ruling 7.1 mm and German Lineatur 27, 9 mm)
  // fallbacks for the measured line habits, in x-heights (assumptions; replaced by layout.json when present)
  wordGap: { median: 1.4, q1: 1.15, q3: 1.75 },
  baselineOffset: 0.2,           // writing sits this far above the line
  slopeDeg: { mean: 0, sd: 0.25 },
  drift: { sd: 0.15, range: 4 }, // slow baseline drift: Ornstein-Uhlenbeck process (exponential covariance)
  lineStartSd: 0.15,             // where a line starts, relative to the margin (assumption, not measurable on sheet v2)
  hyphenate: true,
  hyphenMinGap: 6,
  simplify: 0.02,                // mm; points closer than this to the simplified line are dropped (a quarter pixel at
                                 // 300 dpi, a sixteenth of the stroke width - invisible; keeps files small)               // hyphenate only if otherwise at least this much space (x-heights) stays empty (assumption)
};

const validQuantiles = (q) => Array.isArray(q) && q.length >= 2
  && q.every((v, i) => Number.isFinite(v) && (!i || v >= q[i - 1]));
const enclosureFormMetrics = [
  'openTop', 'closeTop', 'openBottom', 'closeBottom', 'openWidth', 'closeWidth',
  'topDelta', 'bottomDelta', 'heightDelta', 'widthDelta',
];
const validEnclosureForm = (form, length) => !!form && typeof form === 'object'
  && enclosureFormMetrics.every((key) => Array.isArray(form[key]) && form[key].length === length
    && form[key].every(Number.isFinite))
  && !!form.ranges && typeof form.ranges === 'object'
  && enclosureFormMetrics.every((key) => Array.isArray(form.ranges[key]) && form.ranges[key].length === 2
    && form.ranges[key].every(Number.isFinite) && form.ranges[key][0] <= form.ranges[key][1]);

/** Merge the measured habits from a profile's layout.json into layout options. */
export function measured(layoutJson) {
  if (!layoutJson) return {};
  const m = {};
  if (layoutJson.x_height_pt) m.xHeight = layoutJson.x_height_pt * 25.4 / 72;
  const wg = layoutJson.word_gap;
  if (wg && wg.n >= 30) m.wordGap = { median: wg.median, q1: wg.q1, q3: wg.q3 };
  if (wg && layoutJson.word_gap_types) {
    m.wordGapTypes = {};
    for (const [k, v] of Object.entries(layoutJson.word_gap_types)) {
      if (v.n >= 3 && v.contexts >= 2 && Number.isFinite(v.ratio)) m.wordGapTypes[k] = (v.n * v.ratio + 5) / (v.n + 5);
    }
  }
  const vertical = layoutJson.word_vertical_types;
  if (vertical) {
    const supported = Object.entries(vertical).filter(([, v]) =>
      v.n >= 3 && v.contexts >= 2 && Number.isFinite(v.median));
    if (supported.length) m.wordVerticalTypes = Object.fromEntries(supported.map(([k, v]) => [k, v.median]));
  }
  const bo = layoutJson.baseline_offset;
  if (bo && bo.n >= 10) m.baselineOffset = bo.median;
  const sl = layoutJson.line_slope_deg;
  if (sl && sl.n >= 10) m.slopeDeg = { mean: sl.mean, sd: sl.sd };
  const d = layoutJson.drift;
  if (d && d.model === 'exponential') m.drift = { sd: d.drift_sd, range: d.range };
  const ls = layoutJson.letter_spacing;
  if (ls && ls.n >= 30 && ls.clearance?.quantiles) m.letterClearance = ls.clearance.quantiles;
  if (ls && ls.punct?.n >= 8 && ls.punct.quantiles) m.punctClearance = ls.punct.quantiles;
  const punctPairs = Object.entries(ls?.punct?.by_pair ?? {}).filter(([key, p]) =>
    key.includes('>') && Number.isInteger(p?.n) && p.n >= 3 && Number.isInteger(p.contexts) && p.contexts >= 2
    && validQuantiles(p.quantiles));
  if (punctPairs.length) m.punctPairClearance = Object.fromEntries(punctPairs);
  const enclosurePairs = Object.entries(ls?.punct?.by_enclosure ?? {}).filter(([key, pair]) =>
    key.includes('>') && Number.isInteger(pair?.n) && pair.n >= 3
    && Number.isInteger(pair.contexts) && pair.contexts >= 2
    && Array.isArray(pair.open) && pair.open.length >= 2 && pair.open.every(Number.isFinite)
    && Array.isArray(pair.close) && pair.close.length === pair.open.length && pair.close.every(Number.isFinite));
  if (enclosurePairs.length) m.punctEnclosureClearance = Object.fromEntries(enclosurePairs.map(([key, pair]) => {
    const { form, ...stats } = pair;
    return [key, { ...stats, ...(validEnclosureForm(form, pair.open.length) ? { form } : {}) }];
  }));
  const area = ls?.area;
  if (area?.n >= 30 && validQuantiles(area.quantiles)) m.letterAreaClearance = area.quantiles;
  if (area?.by_pair) {
    const pairs = Object.entries(area.by_pair).filter(([key, p]) =>
      key.includes('>') && Number.isInteger(p?.n) && p.n >= 3 && Number.isInteger(p.contexts) && p.contexts >= 2
      && validQuantiles(p.quantiles));
    if (pairs.length) m.letterPairAreaClearance = Object.fromEntries(pairs);
  }
  for (const [source, target] of [['after', 'letterAreaAfter'], ['before', 'letterAreaBefore']]) {
    if (!area?.[source]) continue;
    const sides = Object.entries(area[source]).filter(([, s]) =>
      Number.isInteger(s?.n) && s.n >= 3 && Number.isInteger(s.contexts) && s.contexts >= 2 && Number.isFinite(s.median));
    if (sides.length) m[target] = Object.fromEntries(sides);
  }
  return m;
}

/**
 * Join the entry stroke `b` onto the exit stroke `a` (both in mm, a ends where b starts up to a small offset): the ends
 * are bent towards each other over `span` mm with a raised-cosine weight, so the joint has no kink, then concatenated.
 */
export function joinStrokes(a, b, span) {
  const e = a[a.length - 1], s = b[0];
  const dx = (s[0] - e[0]) / 2, dy = (s[1] - e[1]) / 2;
  const bend = (pts, sx, sy) => {
    let d = 0;
    return pts.map((p, i) => {
      if (i) d += Math.hypot(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]);
      const w = d >= span ? 0 : 0.5 * (1 + Math.cos(Math.PI * d / span));
      return [p[0] + sx * w, p[1] + sy * w];
    });
  };
  const a2 = bend([...a].reverse(), dx, dy).reverse(), b2 = bend(b, -dx, -dy);
  return [...a2, ...b2.slice(1)];
}

/** Log-normal draw with the given median and quartiles (sigma from the interquartile range). */
function lognormal(r, { median, q1, q3 }) {
  const sigma = Math.log(q3 / q1) / 1.349;
  return median * Math.exp(gauss(r) * sigma);
}

/** Baseline drift along one line: Ornstein-Uhlenbeck process on a fixed grid (x-heights), linearly interpolated. */
function driftFn(r, { sd, range }, lengthXh) {
  const step = 0.5, n = Math.ceil(lengthXh / step) + 2;
  const rho = Math.exp(-step / range), s = sd * Math.sqrt(1 - rho * rho);
  const v = [gauss(r) * sd];
  for (let i = 1; i < n; i++) v.push(v[i - 1] * rho + gauss(r) * s);
  return (x) => {
    const t = Math.max(0, Math.min(n - 1.001, x / step)), i = Math.floor(t), f = t - i;
    return v[i] * (1 - f) + v[i + 1] * f;
  };
}

/** Ramer-Douglas-Peucker simplification of a polyline (Ramer 1972; Douglas & Peucker 1973). */
export function simplify(pts, eps) {
  if (pts.length < 3 || eps <= 0) return pts;
  const keep = new Uint8Array(pts.length);
  keep[0] = keep[pts.length - 1] = 1;
  const stack = [[0, pts.length - 1]];
  while (stack.length) {
    const [a, b] = /** @type {number[]} */ (stack.pop());
    const [ax, ay] = pts[a], [bx, by] = pts[b];
    const dx = bx - ax, dy = by - ay, len = Math.hypot(dx, dy);
    let dmax = -1, imax = -1;
    for (let i = a + 1; i < b; i++) {
      const [px, py] = pts[i];
      const d = len > 1e-12 ? Math.abs(dx * (py - ay) - dy * (px - ax)) / len : Math.hypot(px - ax, py - ay);
      if (d > dmax) { dmax = d; imax = i; }
    }
    if (dmax > eps) { keep[imax] = 1; stack.push([a, imax], [imax, b]); }
  }
  return pts.filter((_, i) => keep[i]);
}

/**
 * @typedef {{pts: number[][], w: number, filled: boolean}} Stroke
 * @typedef {{text: string, x: number, advance: number, strokes: Stroke[], joins: number[], missing: string[], substituted: string[]}} WordInk
 * @typedef {{strokes: Stroke[], rule: number, text: string, words: WordInk[], startX: number, availableWidth: number,
 *   overflow?: string[]}} Line
 * @typedef {{width: number, height: number, lines: Line[], paper?: import('./paper.js').Paper, top?: number}} Page
 * @typedef {{pages: Page[], missing: Record<string, number>, substituted: Record<string, number>, overflow: string[],
 *   xHeight: number, lineSpacing: number, unplaced: string[]}} Document
 */

/**
 * Lay out text. Every newline starts a new line; an empty line stays empty.
 * @param {import('./glyphs.js').Library} lib
 * @param {string} text
 * @param {Partial<typeof LAYOUT> & {seed?: string|number, hyphenator?: any, positions?: boolean,
 *   style?: import('./shape.js').Style, letterClearance?: number[], letterAreaClearance?: number[],
 *   letterPairAreaClearance?: Record<string, {n: number, contexts: number, quantiles: number[]}>,
 *   letterAreaAfter?: Record<string, {n: number, contexts: number, median: number}>,
 *   letterAreaBefore?: Record<string, {n: number, contexts: number, median: number}>,
 *   wordGapTypes?: Record<string, number>,
 *   punctClearance?: number[], punctPairClearance?: Record<string, {n: number, contexts: number, quantiles: number[]}>,
 *   punctEnclosureClearance?: Record<string, {n: number, contexts: number, open: number[], close: number[],
 *     form?: import('./shape.js').EnclosureFormProfile}>,
 *   wordVerticalTypes?: Record<string, number>, rerolls?: Record<string, number>, measuredSpacing?: boolean,
 *   paper?: string|import('./paper.js').Paper, grid?: number, penScale?: number, rules?: number[], maxPages?: number}} [options]
 *   paper: built-in name or scan template; rules: explicit baselines (one page, e.g. a worksheet field);
 *   maxPages: stop after this many pages and return the rest as `unplaced`.
 * @returns {Document}
 */
export function layout(lib, text, options = {}) {
  const o = { ...LAYOUT, ...options };
  const seed = o.seed ?? 1;
  const [pw, ph] = typeof o.page === 'string' ? PAGES[o.page] : o.page;
  const [mt, mr, mb, ml] = o.margin;
  const xh = o.xHeight, k = xh / lib.xHeight;          // mm per em
  const paper = resolvePaper(o.paper, { lineSpacing: options.lineSpacing, grid: o.grid });
  const area = writingArea(paper, { width: pw, height: ph, margin: o.margin, lineSpacing: o.lineSpacing, xHeight: xh });
  const rules = o.rules ?? area.rules;
  if (!rules.length) throw new Error('no room for a single line: check page size, margins and line spacing');
  const left = o.rules ? ml : area.left;
  const maxW = (o.rules ? pw - mr : area.right) - left;
  const penScale = o.penScale ?? 1;
  const style = { ...(o.style ?? {}) };
  if (style.clearance === undefined && o.letterClearance && o.measuredSpacing !== false) {
    style.clearance = o.letterClearance.map((v) => v * lib.xHeight);
    if (style.separate !== undefined) {
      // letters of one word stand together: the rare very wide gaps of the writer's distribution would tear a word apart
      const q = o.letterClearance, cap = q[Math.min(q.length - 1, Math.floor((q.length - 1) * 0.85))] * lib.xHeight;
      style.clearance = style.clearance.map((v) => Math.min(v, cap));
    }
    if (style.clearanceScale) style.clearance = style.clearance.map((v) => v * style.clearanceScale);
    // pairs with a punctuation mark: the writer's own distribution for them (more white than between letters)
    if (style.punctClearance === undefined && o.punctClearance && style.punct !== false) style.punctClearance = o.punctClearance.map((v) => v * lib.xHeight);
  }
  if (style.areaClearance === undefined && o.letterAreaClearance && o.measuredSpacing !== false) {
    const q = o.letterAreaClearance;
    const scale = (style.clearanceScale || 1) * lib.xHeight;
    /** @param {number[]} values @param {number} p */
    const at = (values, p) => {
      const t = p * (values.length - 1), i = Math.floor(t), f = t - i;
      return values[i] + (values[Math.min(i + 1, values.length - 1)] - values[i]) * f;
    };
    const median = at(q, 0.5);
    style.areaClearance = q.map((v) => v * scale);
    style.areaAfter = Object.fromEntries(Object.entries(o.letterAreaAfter ?? {})
      .filter(([, side]) => side.contexts >= 2 && side.n >= 3)
      .map(([ch, side]) => [ch, { n: side.contexts, shift: (side.median - median) * scale }]));
    style.areaBefore = Object.fromEntries(Object.entries(o.letterAreaBefore ?? {})
      .filter(([, side]) => side.contexts >= 2 && side.n >= 3)
      .map(([ch, side]) => [ch, { n: side.contexts, shift: (side.median - median) * scale }]));
    style.pairAreaClearance = Object.fromEntries(Object.entries(o.letterPairAreaClearance ?? {})
      .filter(([, pair]) => pair.n >= 3 && pair.contexts >= 2 && pair.quantiles.length >= 2)
      .map(([key, pair]) => [key, { n: pair.contexts, quantiles: pair.quantiles.map((v) => v * scale) }]));
    if (style.separate !== undefined) {
      style.areaCap = q[Math.min(q.length - 1, Math.floor((q.length - 1) * 0.85))] * scale;
    }
  }
  if (o.measuredSpacing !== false && style.punct !== false) {
    const scale = (style.clearanceScale || 1) * lib.xHeight;
    if (style.punctPairClearance === undefined && o.punctPairClearance) {
      style.punctPairClearance = Object.fromEntries(Object.entries(o.punctPairClearance)
        .filter(([, pair]) => pair.n >= 3 && pair.contexts >= 2 && validQuantiles(pair.quantiles))
        .map(([key, pair]) => [key, { n: pair.n, quantiles: pair.quantiles.map((v) => v * scale) }]));
    }
    if (style.punctEnclosureClearance === undefined && o.punctEnclosureClearance) {
      style.punctEnclosureClearance = Object.fromEntries(Object.entries(o.punctEnclosureClearance)
        .filter(([, pair]) => pair.n >= 3 && pair.contexts >= 2
          && Array.isArray(pair.open) && pair.open.length >= 2 && pair.open.every(Number.isFinite)
          && Array.isArray(pair.close) && pair.close.length === pair.open.length && pair.close.every(Number.isFinite))
        .map(([key, pair]) => [key, {
          n: pair.n, contexts: pair.contexts,
          open: pair.open.map((v) => v * scale), close: pair.close.map((v) => v * scale),
          ...(validEnclosureForm(pair.form, pair.open.length) ? {
            form: {
              ...Object.fromEntries(enclosureFormMetrics.map((metric) => [
                metric, pair.form[metric].map((v) => v * lib.xHeight),
              ])),
              ranges: Object.fromEntries(enclosureFormMetrics.map((metric) => [
                metric, pair.form.ranges[metric].map((v) => v * lib.xHeight),
              ])),
            },
          } : {}),
        }]));
    }
  }
  const missing = {}, substituted = {}, overflow = [];
  const seen = new Map();
  const uses = style.deck ? new Map() : undefined;
  const shape = (w, punctuationSpacing, punctuationFormTargets) => {
    const n = (seen.get(w) ?? 0) + 1;
    seen.set(w, n);
    // rerolls: words that were asked to be drawn again ('word' = every occurrence, 'word#2' = the second one); the count is how often
    const rr = o.rerolls?.[`${w}#${n}`] ?? o.rerolls?.[w] ?? 0;
    const s = shapeWord(lib, w, {
      seed, key: rr ? [w, n, 'again', rr] : [w, n], positions: o.positions, style, uses,
      punctuationSpacing, punctuationFormTargets,
    });
    for (const c of s.missing) missing[c] = (missing[c] ?? 0) + 1;
    for (const c of s.substituted) substituted[c] = (substituted[c] ?? 0) + 1;
    return s;
  };
  /** @param {string[]} tokens @param {number} lineIndex */
  const pairedSpacingFor = (tokens, lineIndex) => {
    const spacing = tokens.map(() => ({}));
    const forms = tokens.map(() => ({}));
    if (!style.punctEnclosureClearance) return { spacing, forms };
    const position = (chars, index) => chars.length === 1
      ? 'single' : index === 0 ? 'initial' : index === chars.length - 1 ? 'final' : 'medial';
    const stack = [];
    tokens.forEach((token, tokenIndex) => {
      const chars = [...token];
      const letters = chars.map((char, i) => (/\p{L}|\p{N}/u.test(char) ? i : -1)).filter((i) => i >= 0);
      if (!letters.length) return;
      const first = letters[0], last = letters.at(-1);
      chars.forEach((char, charIndex) => {
        if (charIndex < first && PUNCTUATION_OPEN_TO_CLOSE[char]) stack.push({ char, tokenIndex, charIndex });
        if (charIndex <= last || !PUNCTUATION_CLOSE_TO_OPEN[char]
          || stack.at(-1)?.char !== PUNCTUATION_CLOSE_TO_OPEN[char]) return;
        const opening = stack.pop();
        const openChars = [...tokens[opening.tokenIndex]];
        const innerOpening = openChars[opening.charIndex + 1], innerClosing = chars[charIndex - 1];
        if (innerOpening === undefined || innerClosing === undefined) return;
        const targets = punctuationEnclosureTargets(
          opening.char, char, innerOpening, innerClosing, style,
          stream(seed, 'punct-enclosure', lineIndex, opening.tokenIndex, opening.charIndex, tokenIndex, charIndex),
        );
        if (!targets) return;
        spacing[opening.tokenIndex][opening.charIndex + 1] = targets.open;
        spacing[tokenIndex][charIndex] = targets.close;
        if (targets.form) {
          const pair = {
            ...targets.form,
            openChar: opening.char,
            closeChar: char,
            openPos: position(openChars, opening.charIndex),
            closePos: position(chars, charIndex),
          };
          forms[opening.tokenIndex][opening.charIndex] = { pair, side: 'open' };
          forms[tokenIndex][charIndex] = { pair, side: 'close' };
        }
      });
    });
    return { spacing, forms };
  };
  // measured word gaps are between the centre lines of the ink; glyph boxes include half a pen width on each side
  const penBox = style.centreGaps ? SHAPE.pen * k : 0;
  // with separated letters a word gap is also never smaller than three quarters of the writer's lower quartile: a gap
  // as small as the white between letters would glue two words together
  const gapFloor = style.separate !== undefined ? 0.75 * o.wordGap.q1 * xh : 0;
  const kind = (t) => {
    const operators = {
      '-': 'op:dash', '−': 'op:dash', '–': 'op:dash', '—': 'op:dash',
      '/': 'op:divide', '÷': 'op:divide', '*': 'op:multiply', '×': 'op:multiply',
      '+': 'op:add', '=': 'op:relation', '<': 'op:relation', '>': 'op:relation',
      '≤': 'op:relation', '≥': 'op:relation', '≠': 'op:relation',
    };
    if (operators[t]) return operators[t];
    if (/^\d+$/u.test(t)) return 'num';
    if (!/[\p{L}\p{N}_]/u.test(t)) return 'sym';
    return /[\p{N}]/u.test(t) && !/[\p{L}]/u.test(t) ? 'num' : 'word';
  };
  // the exact pair of kinds, else what the writer leaves between a number and any sign (measure_layout.py gap_types), else a word gap
  const pooled = (k) => (k === 'sym' || k.startsWith('op:') ? 'mark' : k);
  const gapType = (a, b) => o.wordGapTypes?.[`${a}>${b}`] ?? o.wordGapTypes?.[`${pooled(a)}>${pooled(b)}`] ?? 1;
  const typeFactor = (prev, word) => (style.gapTypes !== false && o.wordGapTypes && prev ? gapType(kind(prev.text), kind(word.text)) : 1);
  const gapOf = (word, prev) => { const f = typeFactor(prev, word); return Math.max(lognormal(stream(seed, 'gap', ...word.key), o.wordGap) * xh * f, gapFloor * f) - penBox; };

  // 1. break into lines: [{words: [{word, x}], empty}] with x in mm from the line start
  /** @type {{words: {word: any, x: number}[], overflow: string[]}[]} */
  const lines = [];
  for (const [lineIndex, src] of text.replace(/\r\n?/g, '\n').split('\n').entries()) {
    let cur = { words: [], overflow: [] }, x = 0;
    lines.push(cur);
    const tokens = src.split(/[ \t ]+/).filter(Boolean);
    const pairedTargets = pairedSpacingFor(tokens, lineIndex);
    const queue = tokens.map((token, i) => shape(token, pairedTargets.spacing[i], pairedTargets.forms[i]));
    while (queue.length) {
      const w = /** @type {any} */ (queue.shift());
      const gap = cur.words.length ? gapOf(w, cur.words[cur.words.length - 1].word) : 0;
      const wmm = w.width * k;
      if (x + gap + wmm <= maxW) { cur.words.push({ word: w, x: x + gap }); x += gap + wmm; continue; }
      const room = maxW - x - gap;
      const lineEmpty = !cur.words.length;
      // hyphenate if the word would leave a large gap, or if it does not fit on a line of its own
      if (o.hyphenate && o.hyphenator && (lineEmpty || room >= o.hyphenMinGap * xh)) {
        const breaks = wordBreaks(o.hyphenator, w.text).reverse();
        let done = false;
        for (const b of breaks) {
          const [head, tail] = splitWord(lib, w, b.at, { seed, hyphen: b.hyphen });
          if (head.width * k <= (lineEmpty ? maxW : room)) {
            cur.words.push({ word: head, x: lineEmpty ? 0 : x + gap });
            queue.unshift(tail);
            done = true;
            break;
          }
        }
        if (done) { cur = { words: [], overflow: [] }; x = 0; lines.push(cur); continue; }
      }
      if (lineEmpty) {             // longer than a line and no break point: write it anyway, report it
        overflow.push(w.text);
        cur.overflow.push(w.text);
        cur.words.push({ word: w, x: 0 });
        if (queue.length) { cur = { words: [], overflow: [] }; x = 0; lines.push(cur); }   // else the next source line starts one
        continue;
      }
      cur = { words: [], overflow: [] }; x = 0; lines.push(cur);
      queue.unshift(w);
    }
  }
  while (lines.length > 1 && !lines[lines.length - 1].words.length) lines.pop();

  // 2. place lines on the rules of the pages and turn glyphs into strokes in mm
  /** @type {Page[]} */ const pages = [];
  const unplaced = [];
  const perPage = rules.length;
  lines.forEach((ln, i) => {
    const pi = Math.floor(i / perPage), li = i % perPage;
    if (o.maxPages && pi >= o.maxPages) { unplaced.push(ln.words.map((w) => w.word.text).join(' ')); return; }
    if (!pages[pi]) pages.push({ width: pw, height: ph, lines: [], paper, top: mt });
    const rule = rules[li];
    const r = stream(seed, 'line', pi, li);
    const x0 = left + gauss(r) * o.lineStartSd * xh;
    const slope = Math.tan((o.slopeDeg.mean + gauss(r) * o.slopeDeg.sd) * Math.PI / 180);
    const drift = driftFn(r, o.drift, maxW / xh);
    const base = rule - o.baselineOffset * xh;
    /** @type {WordInk[]} */ const words = [];
    for (const { word, x } of ln.words) {
      const positionTagged = word.placed.some(({ glyph }) => typeof glyph.pos === 'string');
      // measured: how far (x-heights) the sign stands above its neighbours. Its glyph already has a height of its own, so only the
      // difference is added; letters cut from sentences (tagged with a position) keep the height at which they stood.
      const measuredHeight = positionTagged ? undefined : o.wordVerticalTypes?.[kind(word.text)];
      const ownHeight = () => -Math.max(...word.placed.flatMap(({ glyph }) => glyph.polys.flatMap((q) => q.map((pt) => pt[1])))) * k / xh;
      const verticalOffset = measuredHeight === undefined || !word.placed.length ? 0 : measuredHeight - ownHeight();
      /** @type {Stroke[]} */ const raw = [];
      /** @type {Stroke|null} */ let exit = null;      // the previous letter's stroke that runs on into the next letter
      /** @type {number[]} */ const joins = [];        // letters written on from the previous one without lifting the pen
      for (const [index, { glyph, x: gx, join }] of word.placed.entries()) {
        const gl = x + gx * k;
        const center = gl + glyph.W * k / 2;
        const y0 = base - verticalOffset * xh + drift(center / xh) * xh + center * slope;
        /** @type {Stroke|null} */ let myExit = null;
        glyph.polys.forEach((q, qi) => {
          const pts = q.map(([px, py]) => [x0 + gl + px * k, y0 + py * k]);
          if (join && exit && qi === glyph.ji) {
            exit.pts = joinStrokes(exit.pts, pts, JOIN_SPAN * xh);
            joins.push(index);
            if (qi === glyph.jo) myExit = exit;
            return;
          }
          const s = { pts, w: glyph.w * k * penScale, filled: glyph.filled };
          raw.push(s);
          if (qi === glyph.jo) myExit = s;
        });
        exit = myExit;
      }
      const strokes = raw.map((s) => (s.filled ? s : { ...s, pts: simplify(s.pts, o.simplify) }));
      words.push({
        text: word.text,
        x: x0 + left + x,
        advance: word.width * k,
        strokes,
        joins,
        missing: word.missing,
        substituted: word.substituted,
      });
    }
    pages[pi].lines.push({
      strokes: words.flatMap((word) => word.strokes),
      rule,
      text: ln.words.map((w) => w.word.text).join(' '),
      words,
      startX: x0 + left,
      availableWidth: maxW,
      overflow: ln.overflow,
    });
  });
  if (!pages.length) pages.push({ width: pw, height: ph, lines: [], paper, top: mt });
  while (unplaced.length && !unplaced[unplaced.length - 1]) unplaced.pop();
  return { pages, missing, substituted, overflow, unplaced, xHeight: xh, lineSpacing: rules.length > 1 ? rules[1] - rules[0] : o.lineSpacing };
}
