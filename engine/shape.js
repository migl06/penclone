// @ts-check
/* Word shaping: pick a variant for every character, vary it slightly, and space the letters by their ink.
 *
 * Coordinates are in em (glyph units), x from the left edge of the word's ink, y = 0 on the baseline, y down.
 * The line level (baseline drift, slope, word gaps) is applied later in layout.js.
 *
 * Provenance of the numbers (docs/decisions.md, evidence policy):
 *   - variant choice, damped random walk of size and rotation, pressure per word and per letter, ink-profile spacing:
 *     taken over from the earlier browser renderer (engine/handwriting.js), whose approach follows published projects
 *     (Text2Hand, bodiman/Handwritten); the numeric values were set by eye -> assumptions, to be measured in P4.
 *   - no per-letter baseline jitter: the glyphs already keep the vertical jitter of the letters they were cut from
 *     (pipeline/measure_layout.py splits the writer's baseline variation into that jitter and a slow drift, which
 *     layout.js adds). */
import { stream, gauss } from './rng.js';
import { resolve } from './glyphs.js';

export const SHAPE = {
  pen: 0.058,          // stroke width, em (assumption: earlier renderer)
  bold: 1.45,          // bold = wider stroke (retracing is planned for P3, docs/known-issues.md B5)
  clear: 0.05,         // minimum white between the ink of neighbouring letters, em (assumption)
  minGap: -0.10,       // letters may move closer than their boxes, em (assumption)
  pressSd: 0.07, pressMin: 0.85, pressMax: 1.18,   // pen pressure per word (assumption)
  widthSd: 0.045,      // stroke width per letter (assumption)
  sizeKeep: 0.7, sizeSd: 0.022, sizeMin: 0.9, sizeMax: 1.1,   // damped random walk of the size within a word
  rotKeep: 0.6, rotSd: 0.012, rotMax: 0.06,                    // ... and of the rotation (radians)
  sxSd: 0.03, sySd: 0.035, rotJitter: 0.012, shearSd: 0.03,    // per letter
  wobble: 0,           // amplitude of the two sine deformations, em; 0 since round 7: the writer's strokes are smooth, the earlier 0.011 was an assumption of the old renderer and, tripled by jitter 3, made strokes shaky
};

// ink profile: leftmost / rightmost ink per horizontal band, used to space letters so that they never touch
const NB = 30, BY0 = -1.1, BH = 0.05, MIN_AREA_BANDS = 3;

/** @type {Record<string, string>} */
export const PUNCTUATION_OPEN_TO_CLOSE = Object.freeze({
  '(': ')', '[': ']', '{': '}', '„': '“', '‚': '‘', '“': '”', '‘': '’', '"': '"', "'": "'",
});
/** @type {Record<string, string>} */
export const PUNCTUATION_CLOSE_TO_OPEN = Object.freeze(
  Object.fromEntries(Object.entries(PUNCTUATION_OPEN_TO_CLOSE).map(([open, close]) => [close, open])),
);

/** @typedef {{openTop: number[], closeTop: number[], openBottom: number[], closeBottom: number[],
 *   openWidth: number[], closeWidth: number[], topDelta: number[], bottomDelta: number[],
 *   heightDelta: number[], widthDelta: number[], ranges: Record<string, [number, number]>}} EnclosureFormProfile */
/** @typedef {{open: {top: number, bottom: number, width: number}, close: {top: number, bottom: number, width: number},
 *   ranges: Record<string, [number, number]>, openChar?: string, closeChar?: string, openPos?: string, closePos?: string,
 *   selected?: {openIndex: number, closeIndex: number, score: number}}} EnclosureFormTarget */

/**
 * @typedef {{ch: string, polys: number[][][], filled: boolean, w: number, W: number, L: (number|null)[], R: (number|null)[], pos?: string}} Glyph
 * @typedef {{glyph: Glyph, x: number, join?: boolean, linked?: boolean}} Placed
 * @typedef {{text: string, placed: Placed[], charStart: number[], width: number, missing: string[], substituted: string[], key: string[],
 *   spacing: {clear: (number|undefined)[], joined: boolean[], area?: boolean[], fallbackClear?: (number|undefined)[], linked?: boolean[], separate?: number}}} Word
 * @typedef {{clearance?: number[], areaClearance?: number[], pairAreaClearance?: Record<string, {n: number, quantiles: number[]}>,
 *   glyphHeight?: Record<string, {n: number, range: [number, number]}>, pairHeight?: Record<string, {n: number, range: [number, number]}>,
 *   areaAfter?: Record<string, {n: number, shift: number}>, areaBefore?: Record<string, {n: number, shift: number}>, areaCap?: number,
 *   joins?: boolean, widthSd?: number, pressSd?: number, jitter?: number, wobble?: number, punctClearance?: number[],
 *   punctPairClearance?: Record<string, {n: number, quantiles: number[]}>,
 *   punctEnclosureClearance?: Record<string, {n: number, contexts: number, open: number[], close: number[],
 *     form?: EnclosureFormProfile}>,
 *   punct?: boolean, inspect?: boolean|{lo?: number, hi?: number}, continuation?: boolean,
 *   deck?: boolean, centreGaps?: boolean, separate?: number, clearanceScale?: number, units?: boolean, wordSpacing?: number}} Style
 *   clearance: quantiles (em) of the white between neighbouring letters, measured from the writer (else a fixed minimum);
 *   areaClearance / pairAreaClearance: quantiles (em) of weighted white area across shared ink bands;
 *   joins: join letters where the writer's variants were joined; widthSd / pressSd: pen width variation per letter / word;
 *   jitter: factor on every per-use shape variation (size, scale, rotation, shear, wobble), 1 = the values above; wobble: amplitude
 *   (em) of the two sine bends of every letter, default SHAPE.wobble (0);
 *   inspect: draw a letter again (up to 8 times) when its height is outside lo..hi (default 0.7..1.4; the writer's own heights lie between 0.67 and 1.31 in 90 % of the cases) times the typical height of
 *   its character in the library, or when a capital is lower than 0.85 times the typical capital;
 *   continuation: when the previous letter's source word went on with the needed character, use that occurrence with its
 *   original clearance and join (unit selection as in Haines et al. 2016);
 *   deck: use every variant of a character once before any is used twice (in document order; editing a word then also
 *   changes the choice of later letters of the same characters);
 *   units: choose the variants of a word together (planUnits): letters that followed each other in the writer's own words stay
 *   together with their real distance and join, other neighbours must fit in height, slant and join. Replaces `continuation`;
 *   needs a library with links (build_glyphs_v2.build with links), without them only the fit counts;
 *   wordSpacing: 0 to 1, how much of the variation of the white between letters belongs to the whole word (0: every gap on its own);
 *   clearanceScale: factor on the measured clearances (calibration, e.g. for a library whose letters are narrower than the
 *   ones the clearance was measured on);
 *   separate: white (em) that the ink of a letter keeps from the previous one at least; no letter overlaps the one before
 *   that either (letters joined on purpose, and linked letters of `units`, excepted). Off when undefined;
 *   centreGaps: word gaps measured between the centre lines of the ink are applied as such (else between glyph boxes,
 *   which adds one pen width to every gap).
 */

/**
 * Typical height above the baseline (em) of every character of the library (median over its variants), and of the capitals.
 * Used by `style.inspect`. Cached per library.
 */
const TOPS = new WeakMap();
function libTops(lib) {
  let t = TOPS.get(lib);
  if (t) return t;
  const med = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : 0; };
  const top = new Map(), caps = [];
  for (const [c, vs] of lib.chars) {
    const m = med(vs.map((v) => { let y = Infinity; for (const st of v.s) for (const p of st) if (p[1] < y) y = p[1]; return -y; }));
    top.set(c, m);
    if (/\p{Lu}/u.test(c)) caps.push(m);
  }
  t = { top, cap: med(caps) };
  TOPS.set(lib, t);
  return t;
}

/** Height above the baseline (em) of a prepared glyph. */
function glyphTop(g) {
  let y = Infinity;
  for (const q of g.polys) for (const p of q) if (p[1] < y) y = p[1];
  return -y;
}

/** Entry / exit point of a variant's join (glyph units), or null. */
const joinPoint = (v, which) => {
  const k = which === 'in' ? v.ji : v.jo;
  if (k === undefined || !v.s[k]) return null;
  const st = v.s[k];
  return which === 'in' ? st[0] : st[st.length - 1];
};
const sourceTop = (v) => -Math.min(...v.s.flatMap((stroke) => stroke.map((p) => p[1])));
const rangeDistance = (x, [lo, hi]) => x < lo ? lo - x : x > hi ? x - hi : 0;

/**
 * Choose a variant. `join`: the exit point of the previous letter if it runs on into this one (then only variants that
 * start with a join are used, preferring entries at the same height), false if the previous letter ends freely (then
 * variants with an entry join are avoided), undefined to ignore joins.
 */
function pickVariant(variants, pos, r, avoid, join, uses, previous, previousChar, char, glyphHeight, pairHeight) {
  let pool = variants.map((v, i) => i);
  if (pos) {
    const same = pool.filter((i) => variants[i].pos === pos);
    // One writer-observed form is still stronger evidence than any generic
    // form when it was written in this exact word position.
    if (same.length) pool = same;
  }
  if (pos && glyphHeight) {
    const model = glyphHeight[`${char}@${pos}`];
    if (model) {
      const [lo, hi] = model.range;
      const fit = pool.filter((i) => {
        const top = sourceTop(variants[i]);
        return top >= lo && top <= hi;
      });
      if (fit.length) pool = fit;
      else {
        const best = Math.min(...pool.map((i) => rangeDistance(sourceTop(variants[i]), model.range)));
        pool = pool.filter((i) => rangeDistance(sourceTop(variants[i]), model.range) <= best + 1e-9);
      }
    }
  }
  if (previous?.pos && pos && previousChar && pairHeight) {
    const model = pairHeight[`${previousChar}>${char}@${previous.pos}>${pos}`];
    if (model) {
      const [lo, hi] = model.range;
      const fit = pool.filter((i) => {
        const delta = sourceTop(variants[i]) - sourceTop(previous);
        return delta >= lo && delta <= hi;
      });
      // Apply a learned constraint only when the current library has an
      // observed candidate for it; otherwise choose the closest available fit.
      if (fit.length) pool = fit;
      else {
        const best = Math.min(...pool.map((i) => rangeDistance(sourceTop(variants[i]) - sourceTop(previous), model.range)));
        pool = pool.filter((i) => rangeDistance(sourceTop(variants[i]) - sourceTop(previous), model.range) <= best + 1e-9);
      }
    }
  }
  if (join !== undefined) {
    const want = !!join;
    const fit = pool.filter((i) => (variants[i].ji !== undefined) === want);
    if (fit.length) pool = fit;
  }
  if (pool.length > 1 && avoid !== undefined) pool = pool.filter((i) => i !== avoid);
  if (uses && pool.length > 1) {
    // deck: only the least used variants are candidates, so every shape is used once before any is used twice
    const m = Math.min(...pool.map((i) => uses[i] ?? 0));
    pool = pool.filter((i) => (uses[i] ?? 0) === m);
  }
  if (join && pool.length > 1) {
    // entries close to the height of the exit are likelier (the writer's own joins meet at the same height)
    const wts = pool.map((i) => {
      const p = joinPoint(variants[i], 'in');
      return p ? Math.exp(-(((p[1] - join[1]) / 0.06) ** 2)) + 1e-6 : 1e-6;
    });
    let u = r() * wts.reduce((a, b) => a + b, 0);
    for (let k = 0; k < pool.length; k++) { u -= wts[k]; if (u <= 0) return pool[k]; }
  }
  return pool[Math.floor(r() * pool.length)];
}

/**
 * Weights of the unit selection (style.units), in the cost of one break between two source words (= 1). All are assumptions:
 * the idea is unit selection as in concatenative speech synthesis and Haines et al. 2016, the numbers are not from a source.
 */
export const UNITS = {
  pos: 0.6,            // variant written in another position of the word
  untagged: 0.3,       // position unknown (alphabet sheet)
  height: 1.5,         // per unit of relative height difference (1.1 x its usual height next to 0.9 x: 0.2)
  slant: 0.03,         // per degree of slant difference, each letter against the usual slant of its character
  halfJoin: 5,         // one letter runs on, the other does not take it up: half of a pen stroke, only when nothing else is there
  joinDy: 4,           // per em of height between exit and entry of a join
  spread: 0.35,        // scale of the random part, so that equal words are not drawn equally
};

/** Relative height and slant of every variant against the median of its character. Cached per library. */
const FORMS = new WeakMap();
function libForms(lib) {
  let f = FORMS.get(lib);
  if (f) return f;
  f = new Map();
  const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
  for (const [c, vs] of lib.chars) {
    const raw = vs.map((v) => {
      const P = v.s.flat(), n = P.length;
      const mx = P.reduce((a, p) => a + p[0], 0) / n, my = P.reduce((a, p) => a + p[1], 0) / n;
      let xy = 0, yy = 0;
      for (const [x, y] of P) { xy += (x - mx) * (y - my); yy += (y - my) ** 2; }
      return { top: sourceTop(v), slant: yy > 1e-6 ? Math.atan(-xy / yy) * 180 / Math.PI : 0 };
    });
    const top = med(raw.map((q) => q.top)), slant = med(raw.map((q) => q.slant));
    f.set(c, raw.map((q) => ({ h: top > 0.05 ? q.top / top : 1, sl: Math.max(-30, Math.min(30, q.slant - slant)) })));
  }
  FORMS.set(lib, f);
  return f;
}

/**
 * Choose the variants of a run of letters together: the cheapest path through all variants (dynamic programming).
 * @param {import('./glyphs.js').Library} lib
 * @param {string[]} chars  letters that are all in the library
 * @param {(string|undefined)[]} pos  position of each letter in the word
 * @param {() => number} r
 * @param {{joins?: boolean, uses?: Map<string, number[]>}} [o]
 * @returns {number[]} variant index per letter
 */
export function planUnits(lib, chars, pos, r, o = {}) {
  const forms = libForms(lib), back = [];
  let prev = /** @type {number[]} */ ([]), pv = /** @type {import('./glyphs.js').Variant[]} */ ([]), pf = [];
  chars.forEach((c, k) => {
    const vs = /** @type {import('./glyphs.js').Variant[]} */ (lib.chars.get(c)), fs = forms.get(c), used = o.uses?.get(c);
    const least = used ? Math.min(...vs.map((_, i) => used[i] ?? 0)) : 0;
    const from = [];
    const cost = vs.map((v, j) => {
      // Gumbel noise: the cheapest of the noisy costs is a draw that favours low costs (softmax)
      const node = (v.pos === undefined ? UNITS.untagged : v.pos === pos[k] ? 0 : UNITS.pos)
        + (used ? (used[j] ?? 0) - least : 0) + (o.joins && ((!k && joinPoint(v, 'in')) || (k === chars.length - 1 && joinPoint(v, 'out'))) ? UNITS.halfJoin : 0)
        + UNITS.spread * Math.log(-Math.log(Math.max(r(), 1e-12)) + 1e-12);
      if (!k) return node;
      let best = Infinity, arg = 0;
      for (let i = 0; i < prev.length; i++) {
        if (prev[i] >= best) continue;                                          // cannot win: no transition costs less than 0
        const a = pv[i];
        let e = 0;
        if (a.nx === undefined || a.nx !== v.id) {
          e = 1 + UNITS.height * Math.abs(pf[i].h - fs[j].h) + UNITS.slant * Math.abs(pf[i].sl - fs[j].sl);
          if (o.joins) {
            const x = joinPoint(a, 'out'), y = joinPoint(v, 'in');
            e += x && y ? UNITS.joinDy * Math.abs(x[1] - y[1]) : x || y ? UNITS.halfJoin : 0;
          }
          if (a === v) e += 10;                                                 // a double letter is not one drawing twice
        }
        if (prev[i] + e < best) { best = prev[i] + e; arg = i; }
      }
      from[j] = arg;
      return node + best;
    });
    back.push(from); prev = cost; pv = vs; pf = fs;
  });
  const out = new Array(chars.length);
  let j = prev.indexOf(Math.min(...prev));
  for (let k = chars.length - 1; k >= 0; k--) { out[k] = j; j = back[k][j]; }
  return out;
}

/** The standard normal distribution function (Abramowitz and Stegun 26.2.17). */
function normalCdf(z) {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const tail = Math.exp(-z * z / 2) / Math.sqrt(2 * Math.PI)
    * t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  return z > 0 ? 1 - tail : tail;
}

/** Uniform draws that belong together: `share` of their (normal scale) variance is common to all of them, so that a word is written
 * narrow or wide as a whole. Each single draw stays uniform, so the measured distribution is kept. */
function sharedUniform(r, common, share) {
  return normalCdf(Math.sqrt(share) * common + Math.sqrt(1 - share) * gauss(r));
}

/** A value from measured quantiles (equally spaced probabilities from 0 to 1), linearly interpolated. */
export function fromQuantiles(r, q) {
  const u = r() * (q.length - 1), i = Math.floor(u), f = u - i;
  return q[i] + (q[Math.min(i + 1, q.length - 1)] - q[i]) * f;
}

/** Transform one variant and compute its ink profile. */
function prepare(ch, v, r, walk, penW, widthSd = SHAPE.widthSd, jitter = 1, wobble = SHAPE.wobble) {
  const j = jitter;
  walk.sz = Math.max(SHAPE.sizeMin, Math.min(SHAPE.sizeMax, 1 + (walk.sz - 1) * SHAPE.sizeKeep + gauss(r) * SHAPE.sizeSd * j));
  walk.rot = Math.max(-SHAPE.rotMax, Math.min(SHAPE.rotMax, walk.rot * SHAPE.rotKeep + gauss(r) * SHAPE.rotSd * j));
  const sx = walk.sz * (1 + gauss(r) * SHAPE.sxSd * j), sy = walk.sz * (1 + gauss(r) * SHAPE.sySd * j);
  const rot = walk.rot + gauss(r) * SHAPE.rotJitter * j, sh = gauss(r) * SHAPE.shearSd * j;
  const k1 = 5 + r() * 5, k2 = 5 + r() * 5, p1 = r() * 6.2832, p2 = r() * 6.2832;
  const a1 = wobble * j * (0.4 + r()), a2 = wobble * j * (0.4 + r());
  const cx = v.adv / 2, cr = Math.cos(rot), sr = Math.sin(rot);
  // rotate around the middle of the x-height so that letters do not jump off the baseline
  const T = ([x, y]) => {
    let u = (x - cx) * sx + y * sh, w = y * sy;
    u += a1 * Math.sin(y * k1 + p1); w += a2 * Math.sin(x * k2 + p2);
    return [cx + cr * u - sr * (w + 0.2), sr * u + cr * (w + 0.2) - 0.2];
  };
  const w = penW * (1 + gauss(r) * widthSd), hw = w / 2;
  let polys = v.s.map((st) => st.map(T));
  let minX = Infinity, maxX = -Infinity;
  for (const q of polys) for (const p of q) { if (p[0] < minX) minX = p[0]; if (p[0] > maxX) maxX = p[0]; }
  const shift = hw - minX;
  polys = polys.map((q) => q.map((p) => [p[0] + shift, p[1]]));
  const W = maxX - minX + w;
  /** @type {(number|null)[]} */ const L = new Array(NB).fill(null);
  /** @type {(number|null)[]} */ const R = new Array(NB).fill(null);
  const mark = (x, y) => {
    const b = Math.floor((y - BY0) / BH);
    if (b < 0 || b >= NB) return;
    const lb = L[b], rb = R[b];
    if (lb === null || x - hw < lb) L[b] = x - hw;
    if (rb === null || x + hw > rb) R[b] = x + hw;
  };
  for (const q of polys) for (let i = 0; i < q.length; i++) {
    mark(q[i][0], q[i][1]);
    if (i) {
      const dx = q[i][0] - q[i - 1][0], dy = q[i][1] - q[i - 1][1], n = Math.ceil(Math.hypot(dx, dy) / 0.015);
      for (let k = 1; k < n; k++) mark(q[i - 1][0] + dx * k / n, q[i - 1][1] + dy * k / n);
    }
  }
  return { ch, polys, filled: !!v.f, w, W, L, R, ji: v.ji, jo: v.jo, pts: samplePoints(polys, 0.03) };
}

/** Points along the strokes, at most `step` em apart (for exact distances between neighbouring letters). */
function samplePoints(polys, step) {
  const out = [];
  for (const q of polys) {
    for (let i = 0; i < q.length; i++) {
      if (!i) { out.push(q[0]); continue; }
      const dx = q[i][0] - q[i - 1][0], dy = q[i][1] - q[i - 1][1], n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / step));
      for (let k = 1; k <= n; k++) out.push([q[i - 1][0] + dx * k / n, q[i - 1][1] + dy * k / n]);
    }
  }
  return out;
}

/** Smallest white between the ink of glyph `a` at x = xa and glyph `b` at x = xb (em; negative where they overlap). */
export function inkGap(a, xa, b, xb) {
  let m = Infinity;
  const pw = (a.w + b.w) / 2;
  for (const [ax, ay] of a.pts) for (const [bx, by] of b.pts) {
    const dx = ax + xa - bx - xb, dy = ay - by;
    const d2 = dx * dx + dy * dy;
    if (d2 < m) m = d2;
  }
  return Math.sqrt(m) - pw;
}

/** Space after `prev` so that the ink of `g` keeps at least `clear` away from it (neighbouring bands included).
 * minGap: how far the boxes may overlap. */
function gapBetween(prev, g, clear = SHAPE.clear, minGap = SHAPE.minGap) {
  let mn = Infinity;
  for (let b = 0; b < NB; b++) {
    const pr = prev.R[b];
    if (pr === null) continue;
    const dR = prev.W - pr;
    for (let b2 = b - 1; b2 <= b + 1; b2++) {
      const l = b2 >= 0 && b2 < NB ? g.L[b2] : null;
      if (l !== null && dR + l < mn) mn = dR + l;
    }
  }
  return mn === Infinity ? 0 : Math.max(minGap, clear - mn);
}

/** Box gap that makes the weighted mean white width across shared bands reach `target`. */
function areaGapBetween(prev, g, target, minGap = WIDE_MIN_GAP) {
  const bands = [];
  for (let i = 0; i < NB; i++) {
    if (prev.R[i] === null || g.L[i] === null) continue;
    const y = BY0 + (i + 0.5) * BH;
    bands.push({ gap: prev.W - prev.R[i] + g.L[i], weight: y >= -0.42 && y <= 0 ? 1 : 0.25 });
  }
  if (bands.length < MIN_AREA_BANDS) return undefined;
  const totalWeight = bands.reduce((sum, b) => sum + b.weight, 0);
  const mean = (offset) => bands.reduce((sum, b) => sum + Math.max(0, b.gap + offset) * b.weight, 0) / totalWeight;
  let lo = minGap, hi = Math.max(lo, target - Math.min(...bands.map((b) => b.gap)));
  for (let i = 0; i < 24; i++) {
    const mid = (lo + hi) / 2;
    if (mean(mid) < target) lo = mid;
    else hi = mid;
  }
  return Math.max(hi, gapBetween(prev, g, SHAPE.clear, minGap));
}

function quantileAt(q, p) {
  const t = p * (q.length - 1), i = Math.floor(t), f = t - i;
  return q[i] + (q[Math.min(i + 1, q.length - 1)] - q[i]) * f;
}

/** Global area prior, adjusted by measured glyph sides and then by a supported ordered pair. */
function areaQuantiles(left, right, style) {
  const global = style.areaClearance;
  if (!global?.length) return undefined;
  const shifts = [];
  for (const side of [style.areaAfter?.[left], style.areaBefore?.[right]]) {
    if (side?.n > 0) shifts.push(side.shift * side.n / (side.n + 8));
  }
  const fallback = global.map((v) => v + (shifts.length ? shifts.reduce((a, b) => a + b, 0) / shifts.length : 0));
  const pair = style.pairAreaClearance?.[`${left}>${right}`];
  if (!pair) return fallback.map((v) => Math.min(v, style.areaCap ?? Infinity));
  const weight = pair.n / (pair.n + 8);
  return pair.quantiles.map((v, i) => {
    const base = quantileAt(fallback, pair.quantiles.length > 1 ? i / (pair.quantiles.length - 1) : 0.5);
    return Math.min(base + (v - base) * weight, style.areaCap ?? Infinity);
  });
}

/** Punctuation pairs use ordered profile evidence shrunk toward the pooled punctuation or letter clearance. */
function punctuationQuantiles(left, right, style) {
  const fallback = style.punctClearance?.length ? style.punctClearance : style.clearance;
  const pair = style.punctPairClearance?.[`${left}>${right}`];
  if (!pair?.quantiles?.length) return fallback;
  if (!fallback?.length) return pair.quantiles;
  const weight = pair.n / (pair.n + 8);
  return pair.quantiles.map((v, i) => {
    const base = quantileAt(fallback, pair.quantiles.length > 1 ? i / (pair.quantiles.length - 1) : 0.5);
    return base + (v - base) * weight;
  });
}

/**
 * @param {string} open
 * @param {string} close
 * @param {string|undefined} first
 * @param {string|undefined} last
 * @param {Style} style
 * @param {() => number} random
 * @returns {{open: number, close: number, form?: EnclosureFormTarget}|undefined}
 * Sample both inner edges and paired glyph dimensions at the same profile quantile.
 */
export function punctuationEnclosureTargets(open, close, first, last, style, random) {
  const pair = style.punctEnclosureClearance?.[`${open}>${close}`];
  if (style.punct === false || !pair || pair.n < 3 || pair.contexts < 2
    || !Array.isArray(pair.open) || !Array.isArray(pair.close)
    || pair.open.length < 2 || pair.open.length !== pair.close.length
    || !pair.open.every(Number.isFinite) || !pair.close.every(Number.isFinite)) return undefined;
  const fallbackOpen = punctuationQuantiles(open, first, style);
  const fallbackClose = punctuationQuantiles(last, close, style);
  const weight = pair.n / (pair.n + 8);
  /** @param {number[]} values @param {number[]|undefined} fallback */
  const blend = (values, fallback) => values.map((value, i) => {
    if (!fallback?.length) return value;
    const base = quantileAt(fallback, i / (values.length - 1));
    return base + (value - base) * weight;
  });
  const opening = blend(pair.open, fallbackOpen), closing = blend(pair.close, fallbackClose);
  const u = random();
  let form;
  const formKeys = [
    'openTop', 'closeTop', 'openBottom', 'closeBottom', 'openWidth', 'closeWidth',
    'topDelta', 'bottomDelta', 'heightDelta', 'widthDelta',
  ];
  if (pair.form && formKeys.every((key) => Array.isArray(pair.form[key])
    && pair.form[key].length === pair.open.length && pair.form[key].every(Number.isFinite))
    && pair.form.ranges && formKeys.every((key) => Array.isArray(pair.form.ranges[key])
      && pair.form.ranges[key].length === 2 && pair.form.ranges[key].every(Number.isFinite))) {
    form = {
      open: {
        top: quantileAt(pair.form.openTop, u),
        bottom: quantileAt(pair.form.openBottom, u),
        width: quantileAt(pair.form.openWidth, u),
      },
      close: {
        top: quantileAt(pair.form.closeTop, u),
        bottom: quantileAt(pair.form.closeBottom, u),
        width: quantileAt(pair.form.closeWidth, u),
      },
      ranges: pair.form.ranges,
    };
  }
  return { open: quantileAt(opening, u), close: quantileAt(closing, u), ...(form ? { form } : {}) };
}

const sourceDimensions = (variant) => {
  const points = variant.s.flat();
  const xs = points.map((point) => point[0]), ys = points.map((point) => point[1]);
  return {
    top: -Math.min(...ys),
    bottom: Math.max(...ys),
    width: Math.max(...xs) - Math.min(...xs),
  };
};

const rangeScale = (range) => Math.max(range[1] - range[0], 0.025);

function enclosurePairScore(opening, closing, form) {
  const a = sourceDimensions(opening), b = sourceDimensions(closing);
  const target = form;
  const scalar = [
    ['openTop', a.top, target.open.top], ['closeTop', b.top, target.close.top],
    ['openBottom', a.bottom, target.open.bottom], ['closeBottom', b.bottom, target.close.bottom],
    ['openWidth', a.width, target.open.width], ['closeWidth', b.width, target.close.width],
  ];
  let score = 0;
  for (const [key, actual, wanted] of scalar) {
    score += ((actual - wanted) / rangeScale(target.ranges[key])) ** 2;
  }
  const deltas = [
    ['topDelta', b.top - a.top, target.close.top - target.open.top],
    ['bottomDelta', b.bottom - a.bottom, target.close.bottom - target.open.bottom],
    ['heightDelta', b.top + b.bottom - a.top - a.bottom,
      target.close.top + target.close.bottom - target.open.top - target.open.bottom],
    ['widthDelta', b.width - a.width, target.close.width - target.open.width],
  ];
  for (const [key, actual, wanted] of deltas) {
    const scale = rangeScale(target.ranges[key]);
    score += 2 * ((actual - wanted) / scale) ** 2;
    const [lo, hi] = target.ranges[key];
    const outside = actual < lo ? lo - actual : actual > hi ? actual - hi : 0;
    score += 2 * (outside / scale) ** 2;
  }
  return score;
}

function variantCandidates(lib, char, pos, uses) {
  const resolved = resolve(lib, char);
  if (resolved.kind !== 'exact' || resolved.draw.length !== 1 || resolved.draw[0] !== char) return null;
  const variants = /** @type {import('./glyphs.js').Variant[]} */ (lib.chars.get(char));
  if (!variants?.length) return null;
  let indices = variants.map((_, i) => i);
  if (pos) {
    const same = indices.filter((i) => variants[i].pos === pos);
    if (same.length) indices = same;
  }
  const counts = uses?.get(char);
  if (counts && indices.length > 1) {
    const minimum = Math.min(...indices.map((i) => counts[i] ?? 0));
    indices = indices.filter((i) => (counts[i] ?? 0) === minimum);
  }
  return { variants, indices };
}

function chooseEnclosureVariantPair(lib, pair, openPos, closePos, r, uses) {
  const opening = variantCandidates(lib, pair.openChar, openPos, uses);
  const closing = variantCandidates(lib, pair.closeChar, closePos, uses);
  if (!opening || !closing) return undefined;
  const candidates = [];
  for (const openIndex of opening.indices) for (const closeIndex of closing.indices) {
    candidates.push({
      openIndex, closeIndex,
      score: enclosurePairScore(opening.variants[openIndex], closing.variants[closeIndex], pair),
    });
  }
  const minimumUsage = uses ? Math.min(...candidates.map(({ openIndex, closeIndex }) =>
    (uses.get(pair.openChar)?.[openIndex] ?? 0) + (uses.get(pair.closeChar)?.[closeIndex] ?? 0))) : 0;
  const balanced = candidates.filter(({ openIndex, closeIndex }) => !uses
    || (uses.get(pair.openChar)?.[openIndex] ?? 0) + (uses.get(pair.closeChar)?.[closeIndex] ?? 0) === minimumUsage);
  const best = Math.min(...balanced.map((candidate) => candidate.score));
  const tied = balanced.filter((candidate) => candidate.score <= best + 1e-9);
  return tied[Math.floor(r() * tied.length)];
}

/**
 * Positions of glyphs placed one after another.
 * @param {Glyph[]} glyphs
 * @param {{clear?: (number|undefined)[], joined?: boolean[], area?: boolean[], fallbackClear?: (number|undefined)[], linked?: boolean[], separate?: number}} [o] separate: see below; linked: the pair stood together in the source (style.units); clear: target white gap for the ink of glyph i-1 and i (em) per glyph;
 *   joined: glyph i continues the exit stroke of glyph i-1 (its entry point is put on that exit point).
 */
export function place(glyphs, o = {}) {
  /** @type {Placed[]} */ const out = [];
  let x = 0;
  // `separate`: letters never touch. The ink of a letter keeps at least this much white (em) from the previous one, and
  // does not overlap the one before that. Pairs that are joined on purpose, or that the writer wrote next to each other at
  // this very distance (linked), are left alone.
  const apart = (i, xi) => {
    const sep = o.separate;
    for (let it = 0; it < 12; it++) {
      let need = 0;
      for (const j of [i - 1, i - 2]) {
        if (j < 0 || glyphs[i].pts === undefined || glyphs[j].pts === undefined) continue;
        need = Math.max(need, (j === i - 1 ? sep : 0) - inkGap(glyphs[j], out[j].x, glyphs[i], xi));
      }
      if (need <= 1e-4) break;
      xi += need + 0.002;
    }
    return xi;
  };
  glyphs.forEach((g, i) => {
    if (i) {
      const p = glyphs[i - 1];
      if (o.joined?.[i] && p.jo !== undefined && g.ji !== undefined) {
        const e = p.polys[p.jo], s = g.polys[g.ji];
        x += e[e.length - 1][0] - s[0][0];
      } else if (o.area?.[i]) {
        const areaGap = areaGapBetween(p, g, o.clear?.[i] ?? 0, WIDE_MIN_GAP);
        x += p.W + (areaGap ?? gapBetween(p, g, o.fallbackClear?.[i] ?? SHAPE.clear, WIDE_MIN_GAP));
      } else if (o.clear?.[i] !== undefined) {
        x += p.W + gapBetween(p, g, o.clear[i], WIDE_MIN_GAP);
      } else {
        x += p.W + gapBetween(p, g);
      }
      if (o.separate !== undefined && !o.linked?.[i] && !(o.joined?.[i] && p.jo !== undefined && g.ji !== undefined)) x = apart(i, x);
    }
    const at = { glyph: g, x, ...(o.linked?.[i] ? { linked: true } : {}) };
    out.push(o.joined?.[i] && i > 0 && glyphs[i - 1].jo !== undefined && g.ji !== undefined ? { ...at, join: true } : at);
  });
  return out;
}

/** Largest height difference (em) between the exit of one letter and the entry of the next that is still joined. */
const MAX_JOIN_DY = 0.15;

/** With measured spacing, boxes may overlap more (the writer's own letters interleave, e.g. T and o). */
const WIDE_MIN_GAP = -0.25;

const wordWidth = (placed) => (placed.length ? placed[placed.length - 1].x + placed[placed.length - 1].glyph.W : 0);

/**
 * Shape one word (no spaces).
 * @param {import('./glyphs.js').Library} lib
 * @param {string} text
 * @param {{seed: string|number, key: (string|number)[], bold?: boolean, positions?: boolean, style?: Style,
 *   punctuationSpacing?: Record<number, number>,
 *   punctuationFormTargets?: Record<number, {pair: EnclosureFormTarget, side: 'open'|'close'}>,
 *   uses?: Map<string, number[]>}} o  uses: how often each variant was used so far in the document (style.deck)
 *        key names this word uniquely and stably, e.g. [text, n] for the n-th occurrence of the text in the document.
 * @returns {Word}
 */
export function shapeWord(lib, text, o) {
  const st = o.style ?? {};
  const r = stream(o.seed, 'word', ...o.key);
  const rs = stream(o.seed, 'space', ...o.key);       // own stream: spacing does not change the letter shapes
  const wordWide = st.wordSpacing ? gauss(stream(o.seed, 'space-word', ...o.key)) : 0;
  const press = Math.max(SHAPE.pressMin, Math.min(SHAPE.pressMax, 1 + gauss(r) * (st.pressSd ?? SHAPE.pressSd)));
  const penW = SHAPE.pen * (o.bold ? SHAPE.bold : 1) * press;
  const walk = { sz: 1, rot: 0 };
  const last = {};
  /** @type {Glyph[]} */ const glyphs = [];
  /** @type {(number|undefined)[]} */ const clear = [];
  /** @type {boolean[]} */ const joined = [];
  /** @type {boolean[]} */ const area = [];
  /** @type {(number|undefined)[]} */ const fallbackClear = [];
  /** @type {boolean[]} */ const linked = [];
  let prevV = null, prevLetter = false, prevChar = '';
  const charStart = [], missing = [], substituted = [];
  const chars = [...text];
  const delimiters = [];
  const enclosureStack = [];
  const punctuationPosition = (i) => chars.length === 1
    ? 'single' : i === 0 ? 'initial' : i === chars.length - 1 ? 'final' : 'medial';
  const firstText = chars.findIndex((c) => /\p{L}|\p{N}/u.test(c));
  const lastText = chars.findLastIndex((c) => /\p{L}|\p{N}/u.test(c));
  if (firstText >= 0) {
    for (let i = 0; i < chars.length; i++) {
      if (i < firstText && PUNCTUATION_OPEN_TO_CLOSE[chars[i]]) enclosureStack.push([chars[i], i]);
      if (i > lastText && PUNCTUATION_CLOSE_TO_OPEN[chars[i]]
        && enclosureStack.at(-1)?.[0] === PUNCTUATION_CLOSE_TO_OPEN[chars[i]]) {
        const [open, openIndex] = enclosureStack.pop();
        delimiters.push([open, chars[i], openIndex, i]);
      }
    }
  }
  const pairedSpacing = { ...o.punctuationSpacing };
  const pairedForms = { ...o.punctuationFormTargets };
  for (const [open, close, openIndex, closeIndex] of delimiters) {
    if (pairedForms[openIndex] || pairedForms[closeIndex]
      || pairedSpacing[openIndex + 1] !== undefined || pairedSpacing[closeIndex] !== undefined) continue;
    const targets = punctuationEnclosureTargets(
      open, close, chars[openIndex + 1], chars[closeIndex - 1], st,
      stream(o.seed, 'punct-enclosure', ...o.key, openIndex, closeIndex),
    );
    if (!targets) continue;
    pairedSpacing[openIndex + 1] = targets.open;
    pairedSpacing[closeIndex] = targets.close;
    if (targets.form) {
      const pair = {
        ...targets.form,
        openChar: open,
        closeChar: close,
        openPos: punctuationPosition(openIndex),
        closePos: punctuationPosition(closeIndex),
      };
      pairedForms[openIndex] = { pair, side: 'open' };
      pairedForms[closeIndex] = { pair, side: 'close' };
    }
  }
  // Letter positions ignore surrounding punctuation; punctuation uses its actual position in the token.
  const letterIdx = chars.map((c, i) => (/\p{L}|\p{N}/u.test(c) ? i : -1)).filter((i) => i >= 0);
  const first = letterIdx[0], lastL = letterIdx[letterIdx.length - 1];
  // units: every run of letters gets its variants at once; the own random stream keeps the other decisions unchanged
  /** @type {Map<number, number>} */ const plan = new Map();
  if (st.units) {
    const ru = stream(o.seed, 'units', ...o.key);
    for (let i = 0; i < chars.length; i++) {
      let e = i;
      while (e < chars.length && /\p{L}|\p{N}/u.test(chars[e]) && lib.chars.has(chars[e])) e++;
      if (e === i) continue;
      const pos = chars.slice(i, e).map((_, k) => (first === lastL ? 'single' : i + k === first ? 'initial' : i + k === lastL ? 'final' : 'medial'));
      planUnits(lib, chars.slice(i, e), o.positions === false ? pos.map(() => undefined) : pos, ru, { joins: st.joins, uses: o.uses })
        .forEach((v, k) => plan.set(i + k, v));
      i = e;
    }
  }
  chars.forEach((ch, i) => {
    charStart.push(glyphs.length);
    const res = resolve(lib, ch);
    if (res.kind === 'missing') { missing.push(ch); return; }
    if (res.kind !== 'exact') substituted.push(ch);
    for (const c of res.draw) {
      const vs = /** @type {import('./glyphs.js').Variant[]} */ (lib.chars.get(c));
      const sourceLetter = /\p{L}|\p{N}/u.test(ch);
      const pos = o.positions === false ? undefined : sourceLetter
        ? first === lastL && i === first ? 'single' : i === first ? 'initial' : i === lastL ? 'final' : 'medial'
        : punctuationPosition(i);
      const letter = /\p{L}|\p{N}/u.test(c);
      const exit = st.joins && prevV && prevLetter && letter ? joinPoint(prevV, 'out') : null;
      // continuation: the previous letter's source word went on with this very character -> take that occurrence
      const link = (st.continuation || st.units) && prevV?.nx !== undefined && prevLetter && letter ? lib.byId?.get(prevV.nx) : undefined;
      const cont = !!link && link.c === c && (st.units ? link.i === plan.get(i) : link.i !== last[c]);
      let used;
      if (o.uses) { used = o.uses.get(c); if (!used) { used = []; o.uses.set(c, used); } }
      let pairedVariant;
      const formTarget = pairedForms[i];
      if (formTarget?.pair?.selected) {
        pairedVariant = formTarget.pair.selected[formTarget.side === 'open' ? 'openIndex' : 'closeIndex'];
      } else if (formTarget?.side === 'open' && formTarget.pair?.open && formTarget.pair?.close) {
        const selected = chooseEnclosureVariantPair(
          lib, formTarget.pair, formTarget.pair.openPos, formTarget.pair.closePos,
          stream(o.seed, 'punct-enclosure-form', ...o.key, i), o.uses,
        );
        if (selected) {
          formTarget.pair.selected = selected;
          pairedVariant = selected.openIndex;
        }
      }
      const vi = cont && link ? link.i : pairedVariant !== undefined
        ? pairedVariant
        : plan.has(i) ? /** @type {number} */ (plan.get(i)) : pickVariant(vs, pos, r, last[c], st.joins ? (exit ?? false) : undefined,
          used, prevV, prevChar, c, st.glyphHeight, st.pairHeight);
      last[c] = vi;
      if (used) used[vi] = (used[vi] ?? 0) + 1;
      // inspect: a letter whose size lands too far from its character's typical size (a capital as small as a lower-case letter,
      // a bracket half as high) is drawn again, up to 8 times; the writer's capitals and brackets never look like that
      const w0 = { sz: walk.sz, rot: walk.rot };
      let g = prepare(c, vs[vi], r, walk, penW, st.widthSd, st.jitter ?? 1, st.wobble);
      if (st.inspect) {
        const T = libTops(lib), want = T.top.get(c), lo = st.inspect?.lo ?? 0.7, hi = st.inspect?.hi ?? 1.4;
        const cap = /\p{Lu}/u.test(c);
        const bad = (gg) => {
          if (!(want > 0.05)) return 0;
          const t = glyphTop(gg);
          return Math.max(lo - t / want, t / want - hi, cap ? 0.85 - t / T.cap : 0, 0);      // capitals stay clearly higher than lower case
        };
        let best = { g, w: { sz: walk.sz, rot: walk.rot }, v: bad(g) };
        for (let k = 0; k < 8 && best.v > 0; k++) {
          Object.assign(walk, w0);
          const g2 = prepare(c, vs[vi], r, walk, penW, st.widthSd, st.jitter ?? 1, st.wobble), v2 = bad(g2);
          if (v2 < best.v) best = { g: g2, w: { sz: walk.sz, rot: walk.rot }, v: v2 };
        }
        g = best.g;
        Object.assign(walk, best.w);
      }
      if (o.positions !== false && vs[vi].pos === pos) g.pos = pos;
      let jn = cont ? prevV?.jo !== undefined && vs[vi].ji !== undefined && !!st.joins : !!exit && vs[vi].ji !== undefined;
      if (jn) {
        // a join that would have to bridge a large height difference looks drawn, not written: lift the pen instead
        const pg = glyphs[glyphs.length - 1], e = pg.polys[pg.jo ?? -1], sIn = g.polys[g.ji ?? -1];
        if (!e || !sIn || Math.abs(e[e.length - 1][1] - sIn[0][1]) > MAX_JOIN_DY) jn = false;
      }
      joined.push(jn);
      // measured clearance is between centre lines; the ink profile includes the pen, so subtract one pen width
      const pq = !letter || !prevLetter ? punctuationQuantiles(prevChar, c, st) : st.clearance;
      const sampled = pq ? fromQuantiles(rs, pq) - penW : undefined;
      const pairedSample = pairedSpacing[i] === undefined ? sampled : pairedSpacing[i] - penW;
      const continuationClear = cont && prevV?.ng !== undefined ? prevV.ng - penW : undefined;
      const areaQ = letter && prevLetter && continuationClear === undefined ? areaQuantiles(prevChar, c, st) : undefined;
      const areaSample = areaQ ? (st.wordSpacing ? quantileAt(areaQ, sharedUniform(rs, wordWide, st.wordSpacing)) : fromQuantiles(rs, areaQ)) - penW : undefined;
      clear.push(continuationClear ?? areaSample ?? pairedSample);
      area.push(areaSample !== undefined);
      fallbackClear.push(sampled);
      linked.push(!!st.units && continuationClear !== undefined);
      glyphs.push(g);
      prevV = vs[vi]; prevLetter = letter; prevChar = c;
    }
  });
  const spacing = { clear, joined, area, fallbackClear, ...(st.units ? { linked } : {}), separate: st.separate };
  const placed = place(glyphs, spacing);
  return { text, placed, charStart, width: wordWidth(placed), missing, substituted, key: o.key.map(String), spacing };
}

/**
 * Split a shaped word before character `at` and add a hyphen to the first part (unless the text already ends with one).
 * The letters keep their shapes; only the hyphen is new (its own random stream, so it is stable as well).
 * @param {import('./glyphs.js').Library} lib
 * @param {Word} word
 * @param {number} at
 * @param {{seed: string|number, hyphen?: boolean}} o
 * @returns {[Word, Word]}
 */
export function splitWord(lib, word, at, o) {
  const gi = word.charStart[at];
  const chars = [...word.text];
  const headG = word.placed.slice(0, gi).map((p) => p.glyph);
  const tailG = word.placed.slice(gi).map((p) => p.glyph);
  let headText = chars.slice(0, at).join('');
  const tailText = chars.slice(at).join('');
  const cs = (from, to) => word.charStart.slice(from, to).map((g) => g - word.charStart[from]);
  const headStart = cs(0, at);
  let addedHyphen = false;
  if (o.hyphen !== false && !/[-‐‑–]$/.test(headText)) {
    const res = resolve(lib, '-');
    if (res.kind !== 'missing') {
      const r = stream(o.seed, 'hyphen', ...word.key, at);
      const c = res.draw[0];
      const vs = /** @type {import('./glyphs.js').Variant[]} */ (lib.chars.get(c));
      const press = headG.length ? headG[headG.length - 1].w / SHAPE.pen : 1;
      headStart.push(headG.length);
      headG.push(prepare(c, vs[Math.floor(r() * vs.length)], r, { sz: 1, rot: 0 }, SHAPE.pen * press));
      headText += '-';
      addedHyphen = true;
    }
  }
  const sp = word.spacing ?? { clear: [], joined: [] };
  const headSp = {
    clear: sp.clear.slice(0, gi), joined: sp.joined.slice(0, gi), area: sp.area?.slice(0, gi),
    fallbackClear: sp.fallbackClear?.slice(0, gi), linked: sp.linked?.slice(0, gi), separate: sp.separate,
  };
  while (headSp.clear.length < headG.length) {
    headSp.clear.push(addedHyphen ? sp.fallbackClear?.[gi] : sp.clear[gi]); headSp.joined.push(false);
    headSp.area?.push(addedHyphen ? false : (sp.area?.[gi] ?? false)); headSp.fallbackClear?.push(sp.fallbackClear?.[gi]);
  }
  const tailSp = {
    clear: [undefined, ...sp.clear.slice(gi + 1)], joined: [false, ...sp.joined.slice(gi + 1)],
    area: [false, ...(sp.area?.slice(gi + 1) ?? [])],
    fallbackClear: [undefined, ...(sp.fallbackClear?.slice(gi + 1) ?? [])],
    linked: [false, ...(sp.linked?.slice(gi + 1) ?? [])], separate: sp.separate,
  };
  const head = place(headG, headSp), tail = place(tailG, tailSp);
  return [
    { ...word, text: headText, placed: head, width: wordWidth(head), charStart: headStart, spacing: headSp },
    { ...word, text: tailText, placed: tail, width: wordWidth(tail), charStart: cs(at, chars.length), key: [...word.key, 'tail', String(at)], spacing: tailSp },
  ];
}
