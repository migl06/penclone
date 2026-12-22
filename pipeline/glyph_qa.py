"""Quality gate for glyphs cut out of sentences, and the combined library of a profile.

The letters written one by one on sample sheet v1 are known to be right: the writer wrote each one on purpose. Letters cut
out of sentences (sheet v2) bring the writer's habits in running text (sizes, proportions, shapes of joined letters), but the
cutting is done by an algorithm and sometimes goes wrong: a part of the next letter hangs on, a stroke is missing, a letter is
cut so that it looks like another one. A wrong letter in the output is worse than a missing variant, so:

  * every sentence variant has to pass structural checks (no stub, no extra part, plausible size against the other variants
    of the same character and against sheet v1) before it may be used;
  * characters without enough passing variants come from sheet v1 only; punctuation is sheet-v1 only unless its
    explicitly enabled sentence variants pass the same structural and recognition checks;
  * the sheet-v1 letters are scaled to the proportions the writer shows in sentences (a capital K against the x-height,
    the height of an ascender, ...), so that both sources fit together.

curate(v1, sentences) -> (library, report). Units: em, baseline y = 0, y down (as everywhere in the pipeline).
"""
import copy

import numpy as np
from scipy.ndimage import gaussian_filter

# characters that have small strokes on purpose (dots, accents, punctuation marks, ...)
DOTTED = set('ijäöüÄÖÜ!?:;.,"\'„“”‚‘’=%…·-–—+*/')
MIN_RECOGNISED = 0.8           # share of the nearest sheet-v1 look-alikes that must be the same character
CASE_PAIRS = 'cmopsuvwxyz'     # letters that differ from their capital only in size: either counts as the same character
SMALL = 0.07                   # em: a stroke shorter than this is a stub (dot, cut-off end)
NR, NC = 22, 16               # raster for recognition: y from -1.1 to 0.5 em, 1 em wide around the ink centre
LETTER_RE = 'abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ0123456789'


def _arr(v):
    return [np.asarray(s, float) for s in v['s']]


def _plen(s):
    return float(np.hypot(*np.diff(s, axis=0).T).sum()) if len(s) > 1 else 0.0


def measures(v):
    """Height above the baseline, depth below, width, ink length and number of strokes / stubs of a glyph."""
    S = _arr(v)
    P = np.concatenate(S)
    lens = [_plen(s) for s in S]
    return {'top': float(-P[:, 1].min()), 'bottom': float(P[:, 1].max()), 'w': float(np.ptp(P[:, 0])),
            'ink': float(sum(lens)), 'n': len(S), 'stubs': int(sum(1 for L in lens if L < SMALL))}


def _med(x):
    return float(np.median(x))


def _mad(x):
    return float(np.median(np.abs(np.asarray(x) - np.median(x)))) * 1.4826


def robust_range(values, floor, min_n=5):
    """Trim gross outliers by median/MAD, then keep the observed central 90% range."""
    values = np.asarray(values, dtype=float)
    if len(values) < min_n:
        return None
    med, spread = float(np.median(values)), max(_mad(values), floor)
    kept = values[np.abs(values - med) <= 3.5 * spread]
    # Permit one rejected outlier once the raw sample met its minimum count.
    if len(kept) < max(3, min_n - 1):
        return None
    lo, hi = np.percentile(kept, [5, 95])
    return {'n': int(len(kept)), 'median': round(float(np.median(kept)), 4),
            'range': [round(float(lo), 4), round(float(hi), 4)]}


def check_sentence_variants(ch, vs, v1vs):
    """(accepted indices, {index: reason}) for the sentence variants `vs` of character `ch`."""
    ref = [measures(v) for v in v1vs]
    m = [measures(v) for v in vs]
    why = {}
    max_n = max((r['n'] for r in ref), default=2)
    ref_stubs = max((r['stubs'] for r in ref), default=0)
    for i, x in enumerate(m):
        if ch not in DOTTED and x['stubs'] > 0:
            why[i] = 'stub'
        elif ch in DOTTED and x['stubs'] > max(ref_stubs, 1):
            why[i] = 'too many stubs'
        elif x['n'] > max_n + (1 if ch in 'ijäöüÄÖÜ' else 0):
            why[i] = 'extra part'
        elif ref:
            # against sheet v1: not a fragment, not several letters in one
            if x['w'] > 2.2 * max(r['w'] for r in ref) + 0.1 or x['ink'] < 0.45 * min(r['ink'] for r in ref):
                why[i] = 'size against sheet v1'
    ok = [i for i in range(len(vs)) if i not in why]
    # outliers among the variants of the same character (needs some of them)
    if len(ok) >= 6:
        for key, lim in (('top', 3.0), ('bottom', 3.0), ('w', 3.0), ('ink', 3.0), ('slant', 3.5)):
            vals = [(slant_deg(vs[i]) if key == 'slant' else m[i][key]) for i in ok]
            measured = [(i, x) for i, x in zip(ok, vals) if x is not None]
            if len(measured) < 6:
                continue
            md = _med([x for _, x in measured])
            sd = max(_mad([x for _, x in measured]), 1.0 if key == 'slant' else 0.02)
            for i, value in measured:
                if abs(value - md) / sd > lim + 0.5:
                    why[i] = f'outlier in {key}'
                    ok.remove(i)
    return ok, why


def _raster(S):
    img = np.zeros((NR, NC))
    for s in S:
        s = np.asarray(s, float)
        if len(s) < 2:
            P = s
        else:
            P = np.concatenate([np.linspace(a, b, max(2, int(np.hypot(*(b - a)) * 150))) for a, b in zip(s[:-1], s[1:])])
        cx = 0.5 * (P[:, 0].min() + P[:, 0].max())
        i = ((P[:, 1] + 1.1) / 1.6 * NR).astype(int)
        j = ((P[:, 0] - cx + 0.5) * NC).astype(int)
        m = (i >= 0) & (i < NR) & (j >= 0) & (j < NC)
        img[i[m], j[m]] = 1
    return img


def _desc(S, ref_centre=None):
    img = np.zeros((NR, NC))
    allp = np.concatenate([np.asarray(s, float) for s in S])
    cx = 0.5 * (allp[:, 0].min() + allp[:, 0].max()) if ref_centre is None else ref_centre
    for s in S:
        s = np.asarray(s, float)
        P = s if len(s) < 2 else np.concatenate([np.linspace(a, b, max(2, int(np.hypot(*(b - a)) * 150))) for a, b in zip(s[:-1], s[1:])])
        i = ((P[:, 1] + 1.1) / 1.6 * NR).astype(int)
        j = ((P[:, 0] - cx + 0.5) * NC).astype(int)
        m = (i >= 0) & (i < NR) & (j >= 0) & (j < NC)
        img[i[m], j[m]] = 1
    img = gaussian_filter(img, 0.9)
    n = np.linalg.norm(img)
    return (img / n if n else img).ravel()


def _augment(S, rng):
    a = np.concatenate(S)
    cx = a[:, 0].mean()
    sx, sy, sh, th = rng.uniform(0.8, 1.25), rng.uniform(0.85, 1.18), rng.uniform(-0.25, 0.25), rng.normal(0, 0.07)
    c, s_ = np.cos(th), np.sin(th)
    out = []
    for s in S:
        s = np.asarray(s, float)
        x = (s[:, 0] - cx) * sx + s[:, 1] * sh
        y = s[:, 1] * sy
        out.append(np.stack([c * x - s_ * y + cx, s_ * x + c * y], 1) + rng.normal(0, 0.006, s.shape))
    return out


class Recogniser:
    """Does a cut-out look like the character it should be? Nearest neighbours among the writer's own separately written
    letters (sheet v1), each deformed 60 times (size, slant, rotation, tremor). Returns the share of the 15 nearest that
    are the same character (a capital and its small letter count as the same where they differ only in size)."""

    def __init__(self, v1, copies=60, k=15, seed=0):
        rng = np.random.default_rng(seed)
        self.k = k
        X, y = [], []
        for c, vs in v1.items():
            if not c.isalnum():
                continue
            for v in vs:
                S = _arr(v)
                X.append(_desc(S)); y.append(c)
                for _ in range(copies):
                    X.append(_desc(_augment(S, rng))); y.append(c)
        self.X, self.y = np.array(X), np.array(y)

    def same(self, a, b):
        return a == b or (a.lower() == b.lower() and a.lower() in CASE_PAIRS)

    def score(self, ch, v):
        sim = self.X @ _desc(_arr(v))
        top = np.argsort(-sim)[:self.k]
        return float(np.mean([self.same(self.y[i], ch) for i in top]))


def class_of(ch):
    # f varies across writers and can occupy both x-height and ascender space;
    # it needs its own cuts rather than either pooled height.
    if ch == 'f':
        return 'all-zone'
    if ch in 'bdhkl':
        return 'ascender'
    if ch in 'gjpqy':
        return 'descender'
    if ch in 'ijtß' or ch in 'äöü':
        return 'other-lower'
    if ch.islower():
        return 'x'
    if ch.isupper():
        return 'capital'
    if ch.isdigit():
        return 'digit'
    return 'other'


def scale_variant(v, f, fx=None, fd=None, shear=0.0):
    """Scale a glyph by f; fx scales it horizontally instead (default f) and fd the part below the baseline (default f).
    shear: degrees; the glyph leans that much further to the right, around the baseline (negative: to the left)."""
    fx = f if fx is None else fx
    fd = f if fd is None else fd
    t = float(np.tan(np.radians(shear))) if shear else 0.0
    w = copy.deepcopy(v)
    w['s'] = [[[x * fx - y * (f if y <= 0 else fd) * t, y * (f if y <= 0 else fd)] for x, y in s] for s in v['s']]
    w['adv'] = v['adv'] * fx
    return w


def fit_vertical(v, top, bottom):
    """Stretch a glyph vertically so that it reaches `top` em above the baseline and `bottom` em below it (brackets)."""
    S = _arr(v)
    y0, y1 = min(s[:, 1].min() for s in S), max(s[:, 1].max() for s in S)
    if y1 - y0 < 1e-6:
        return v
    a = (top + bottom) / (y1 - y0)
    w = copy.deepcopy(v)
    w['s'] = [[[x, (y - y0) * a - top] for x, y in s] for s in v['s']]
    return w


DOT_MARKS = '.:;!?…·'
MIN_DOT_CUTS = 8               # assumption, like the pooled digits


def _dot_size(s):
    """Diagonal of a dot (em), None for a stroke that is no dot: a comma tail, a stem."""
    w, h = np.ptp(np.asarray(s, float), axis=0)
    size = float(np.hypot(w, h))
    return size if size <= 0.35 and min(w, h) >= 0.4 * max(w, h) else None


def dot_limit(periods):
    """The largest usual dot of the writer in sentences (em): the 90th percentile of the period cuts, None with too few."""
    sizes = [np.hypot(*np.ptp(np.asarray(v['s'][0], float), axis=0)) for v in periods if len(v['s']) == 1]
    return float(np.percentile(sizes, 90)) if len(sizes) >= MIN_DOT_CUTS else None


def shrink_dots(v, limit):
    """Shrink every dot larger than `limit` to it, around its centre; other strokes stay as written."""
    w = copy.deepcopy(v)
    for i, s in enumerate(v['s']):
        size = _dot_size(s)
        if size is None or size <= limit:
            continue
        a = np.asarray(s, float)
        c = (a.min(axis=0) + a.max(axis=0)) / 2
        w['s'][i] = ((a - c) * (limit / size) + c).tolist()
    return w


def slant_deg(v):
    """Slant of a glyph: the mean direction of its near-vertical stroke parts (within 55 degrees of the vertical), weighted by
    length; degrees, positive = leaning right (the top of a stem is to the right of its foot). None without such parts."""
    num = den = 0.0
    for s in v['s']:
        s = np.asarray(s, float)
        if len(s) < 2:
            continue
        d = np.diff(s, axis=0)
        for (dx, dy), l in zip(d, np.hypot(*d.T)):
            if l < 1e-6:
                continue
            a = float(np.degrees(np.arctan2(dx, -dy)))
            a = a - 180 if a > 90 else a + 180 if a < -90 else a
            if abs(a) < 55:
                num += l * a
                den += l
    return num / den if den > 0 else None


HABIT_PRIOR = 3                # a character counts like this many cuts of its class when it has few of its own (shrinkage)
WIDTH_CLIP, DEPTH_CLIP, SHEAR_CLIP = (0.8, 1.8), (0.7, 2.2), (-10.0, 40.0)


def habit_factors(passing, v1):
    """How the writer's letters in running text differ in width and in depth below the baseline from the same letters written one
    by one, per character: {'fx': {char: factor}, 'fd': {char: factor}, 'n': {char: cuts used}}.
    Median over the sentence cuts of the character (cuts joined to a neighbour are left out: their strokes reach into the next
    letter), so single wrong cuts hardly matter; characters with few cuts are drawn towards the median of their class (or of all
    letters if the class has too few), characters without cuts get that median. The ratios are of sentence against sheet v1."""
    wr, dr, sr, cnt = {}, {}, {}, {}
    for ch, vs in passing.items():
        if ch not in LETTER_RE or ch not in v1:
            continue
        vs = [v for v in vs if v.get('ji') is None and v.get('jo') is None]
        if len(vs) < 4:
            continue
        m, m1 = [measures(v) for v in vs], [measures(v) for v in v1[ch]]
        a, b = _med([x['w'] for x in m]), _med([x['w'] for x in m1])
        if a > 0.05 and b > 0.05:
            wr[ch] = a / b
            cnt[ch] = len(vs)
        a, b = _med([x['bottom'] for x in m]), _med([x['bottom'] for x in m1])
        if b > 0.05 and a > 0.0:
            dr[ch] = a / b
        sa = [x for x in (slant_deg(v) for v in vs) if x is not None]
        if len(sa) >= 4:
            angles = np.asarray(sa)
            med, spread = float(np.median(angles)), max(_mad(angles), 1.0)
            sr[ch] = _med(angles[np.abs(angles - med) <= 3.5 * spread])

    def shrink(table, clip):
        out = {}
        # If this character has no reliable sentence measurements, keep its
        # separately written size. Do not copy another character's habit.
        for ch in table:
            n = cnt.get(ch, 0)
            out[ch] = float(np.clip((n * table[ch] + HABIT_PRIOR) / (n + HABIT_PRIOR), *clip))
        return out
    return {'fx': shrink(wr, WIDTH_CLIP), 'fd': shrink(dr, DEPTH_CLIP),
            'sh': {ch: float(np.clip(v, *SHEAR_CLIP)) for ch, v in sr.items() if cnt.get(ch, 0) >= 4}, 'n': cnt}


def _resample(s, n=32):
    s = np.asarray(s, float)
    if len(s) < 2:
        return np.repeat(s[:1], n, axis=0)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]
    if d[-1] <= 0:
        return np.repeat(s[:1], n, axis=0)
    u = np.linspace(0, d[-1], n)
    return np.stack([np.interp(u, d, s[:, 0]), np.interp(u, d, s[:, 1])], 1)


def morph(a, b, t, max_dist=0.12):
    """A glyph between the variants `a` and `b` of one character (None if they do not have the same structure).
    Strokes are matched by position (either direction), resampled and blended point by point."""
    # Position is observed evidence too: never blend an initial form with a
    # medial/final form and then lose the distinction.
    if a.get('pos') != b.get('pos'):
        return None
    A, B = _arr(a), _arr(b)
    if len(A) != len(B) or any(len(x) < 2 for x in A + B):
        return None
    free = list(range(len(B)))
    out = []
    for sa in A:
        ra = _resample(sa)
        best = None
        for j in free:
            rb = _resample(B[j])
            for rev in (False, True):
                rr = rb[::-1] if rev else rb
                d = float(np.hypot(*(ra - rr).T).mean())
                if best is None or d < best[0]:
                    best = (d, j, rr)
        if best is None or best[0] > max_dist:
            return None
        free.remove(best[1])
        out.append(((1 - t) * ra + t * best[2]).tolist())
    result = {'adv': (1 - t) * a['adv'] + t * b['adv'], 's': out}
    if a.get('pos') is not None:
        result['pos'] = a['pos']
    return result


def _plain(v):
    """Copy geometry and keep observed word position; discard neighbour links."""
    w = {'adv': v['adv'], 's': copy.deepcopy(v['s'])}
    if v.get('pos') is not None:
        w['pos'] = v['pos']
    if v.get('f'):
        w['f'] = True
    return w


def curate(v1, sent, morphs=12, spread=0.25, seed=0, threshold=MIN_RECOGNISED, recogniser=None, use_sentence_shapes=False, proportions=None,
           habits=False, slant=False, use_punctuation_shapes=False):
    """Combine sheet-v1 glyphs `v1` and sentence glyphs `sent` into one library, see the module docstring.

    By default the shapes come from sheet v1 only (use_sentence_shapes=False): inspected by eye, even the sentence letters
    that pass every check below were partly unclean (extra loops, doubled dots), while the separately written letters are right
    by construction. The sentences still set the scale. With use_sentence_shapes=True, a sentence variant is used only if it passes the structural checks, is not tied to its neighbours by a join, and is
    recognised as its character from the writer's own separately written letters. The library holds, per character:
    the sheet-v1 letters (scaled to the writer's proportions in sentences), the admitted sentence letters, and `morphs`
    blends between pairs of those (new but never foreign shapes). Punctuation sentence shapes are opt-in and retain
    their initial/medial/final/single position tags after passing the same quality checks.

    spread: how far from the middle a blend may lie (0.25: between 0.25 and 0.75 of the way from one letter to the other;
    above 0.5 slightly beyond the two letters).

    proportions: {'capital_height_em', 'ascender_height_em', 'x_height_em'} as measured on the sentences by build_glyphs_v2
    (report['proportions']). The writer's capitals and ascenders in running text are 1.6 x-heights high, on the alphabet
    sheet they are written smaller; the sheet-v1 letters are scaled to the sentence proportions.

    habits: also give every letter the width and the depth below the baseline that the writer shows in sentences, per character
    (habit_factors). Without it the letters keep the narrow shape of letters written one by one.
    slant: also lean every letter as much further to the right (or less) as the writer's letters in sentences lean against the
    same letters on the sheet (needs habits)."""
    rng = np.random.default_rng(seed)
    R = recogniser or Recogniser(v1)
    report = {'rejected': {}, 'admitted': {}, 'scale': {}, 'morphs': {}, 'v1_stubs': []}
    passing, trusted, admitted = {}, {}, {}
    for ch, vs in sent.items():
        punctuation = ch not in LETTER_RE
        if (punctuation and not use_punctuation_shapes) or ch not in v1:
            continue
        ok, why = check_sentence_variants(ch, vs, v1[ch])
        passing[ch] = [vs[i] for i in ok]
        for i in ok:
            v = vs[i]
            if v.get('ji') is not None or v.get('jo') is not None:
                why[i] = 'joined to a neighbour'
            elif not 0.6 <= measures(v)['ink'] / _med([measures(x)['ink'] for x in v1[ch]]) <= 1.6:
                why[i] = 'ink length against sheet v1'
            elif R.score(ch, v) < threshold:
                why[i] = 'not recognised as the character'
        if why:
            report['rejected'][ch] = {str(i): r for i, r in sorted(why.items())}
        trusted[ch] = [vs[i] for i in range(len(vs)) if i not in why]
        include_shapes = use_punctuation_shapes if punctuation else use_sentence_shapes
        admitted[ch] = [_plain(vs[i]) for i in range(len(vs)) if i not in why] if include_shapes else []
    # Learn ordered, position-specific top-height differences from adjacent
    # sentence cuts that were both accepted. IDs link only actual sample pairs.
    by_id = {v['id']: (ch, v) for ch, vs in trusted.items() for v in vs if v.get('id') is not None}
    pair_values, top_values = {}, {}
    for ch, vs in trusted.items():
        for a in vs:
            if a.get('pos'):
                top_values.setdefault(f'{ch}@{a["pos"]}', []).append(measures(a)['top'])
            target = by_id.get(a.get('nx'))
            if target is None:
                continue
            nxt, b = target
            key = f'{ch}>{nxt}@{a.get("pos", "?")}>{b.get("pos", "?")}'
            pair_values.setdefault(key, []).append(measures(b)['top'] - measures(a)['top'])
    top_model = {key: model for key, values in top_values.items()
                 if (model := robust_range(values, 0.015, min_n=5)) is not None}
    pair_model = {key: model for key, values in pair_values.items()
                  if (model := robust_range(values, 0.03, min_n=5)) is not None}
    report['render_model'] = {'version': 1, 'glyph_top': top_model, 'pair_top_delta': pair_model}
    # proportions in sentences: height above the baseline per character against sheet v1, shrunk towards the class mean
    ratio = {}
    for ch, vs in trusted.items():
        if ch in LETTER_RE and len(vs) >= 4:
            a = _med([measures(v)['top'] for v in vs])
            b = _med([measures(v)['top'] for v in v1[ch]])
            if a > 0.05 and b > 0.05:
                ratio[ch] = (a / b, len(vs))
    by_class = {}
    for ch, (r, n) in ratio.items():
        by_class.setdefault(class_of(ch), []).append(r)
    # Height is character-specific evidence. A broad lower-case class would
    # incorrectly enlarge rare characters (for example ß) from unrelated cuts.
    class_f = {}
    if proportions:
        # the proportions measured over all sentence letters beat the ratios of single characters
        def v1_top(chars):
            t = [measures(v)['top'] for c in chars if c in v1 for v in v1[c]]
            return _med(t) if t else None
        for cls, chars, target in (('capital', [c for c in v1 if c.isupper() and c in LETTER_RE], proportions.get('capital_height_em')),
                                   ('ascender', 'bdfhkl', proportions.get('ascender_height_em')),
                                   ('x', 'acemnorsuvwxz', proportions.get('x_height_em'))):
            have = v1_top(chars)
            if target and have:
                class_f[cls] = target / have
    H = habit_factors(trusted, v1) if habits else None
    snap, digits, brackets = {}, None, {}
    if habits:
        # digits: too few cuts per digit for a ratio of their own (2 to 4), but together about 20: the writer's digits in running
        # text against the digits of the alphabet sheet, pooled over all digits (height above the baseline and width)
        rt, rw = [], []
        for ch in '0123456789':
            if ch in v1 and trusted.get(ch):
                bt, bw = _med([measures(v)['top'] for v in v1[ch]]), _med([measures(v)['w'] for v in v1[ch]])
                for v in trusted[ch]:
                    m = measures(v)
                    if bt > 0.05 and bw > 0.05:
                        rt.append(m['top'] / bt)
                        rw.append(m['w'] / bw)
        if len(rt) >= 8:
            digits = {'f': float(np.clip(_med(rt), 0.8, 1.6)), 'fx': float(np.clip(_med(rw), 0.8, 1.8)), 'n': len(rt)}
        # brackets: on the sheet they float above the baseline; the writer lets them reach below it and up to the ascender height.
        # Target extents (em): top = ascender height, bottom = depth of the writer's own bracket if one was cut (assumption otherwise)
        asc = (proportions or {}).get('ascender_height_em')
        depth = 0.09
        for v in trusted.get('(', []) + trusted.get(')', []):
            depth = max(measures(v)['bottom'], 0.05)
        for ch in '()[]':
            if ch in v1 and asc:
                brackets[ch] = (asc, depth)
        # capitals and ascenders are about equally high in the writer's running text; the single letters of the alphabet sheet
        # differ much more among each other (J 1.3, Y 2.0 x-heights): each goes to the writer's height of its class, drawn towards
        # its own measured height with the weight of 3 cuts (the writer's measured height needs a few cuts of that letter)
        for ch in v1:
            cl = class_of(ch)
            if ch not in LETTER_RE or ch == 't' or cl not in ('capital', 'ascender'):
                continue
            tgt = (proportions or {}).get('capital_height_em' if cl == 'capital' else 'ascender_height_em')
            vs = [v for v in trusted.get(ch, []) if v.get('ji') is None and v.get('jo') is None]
            own = _med([measures(v)['top'] for v in v1[ch]])
            if not tgt or own < 0.05:
                continue
            t = (len(vs) * _med([measures(v)['top'] for v in vs]) + HABIT_PRIOR * tgt) / (len(vs) + HABIT_PRIOR) if vs else tgt
            snap[ch] = float(np.clip(t / own, 0.6, 1.6))
    # dots of separately written marks are drawn as slow rings; in sentences they are small
    dots = dot_limit(sent.get('.', [])) if habits else None
    if habits:
        report['habits'] = {}
        report['dot_limit'] = None if dots is None else round(dots, 3)
    lib = {}
    for ch, vs in v1.items():
        f = 1.0
        if ch in LETTER_RE:
            fc = class_f.get(class_of(ch), 1.0)
            if ch in ratio:
                r, n = ratio[ch]
                f = (n * r + 3 * fc) / (n + 3)
            else:
                f = fc
            f = float(np.clip(f, 0.8, 1.3))
            report['scale'][ch] = round(f, 3)
        if ch in snap:
            f = snap[ch]
            report['scale'][ch] = round(f, 3)
        if digits and ch in '0123456789':
            f = digits['f']
            report['scale'][ch] = round(f, 3)
        fx = fd = None
        if habits and ch in LETTER_RE:
            fx = H['fx'].get(ch, 1.0)
            fd = H['fd'].get(ch, 1.0) if ch in 'bdfghjklpqyßt' else None
            if digits and ch in '0123456789':
                fx = digits['fx']
            report['habits'][ch] = {'width': round(fx, 3), 'depth': None if fd is None else round(fd, 3)}
        sh = 0.0
        if slant and habits and ch in H['sh']:
            # lean the letters to the writer's slant of this character, counted after the width and height above
            cur = [x for x in (slant_deg(scale_variant(v, f, fx, fd)) for v in vs) if x is not None]
            if cur:
                sh = float(np.clip(H['sh'][ch] - _med(cur), -25, 25))
                report['habits'][ch]['target_slant'] = round(H['sh'][ch], 1)
                report['habits'][ch]['shear'] = round(sh, 1)
        base = [_plain(fit_vertical(scale_variant(v, f, fx, fd, sh), *brackets[ch])) if ch in brackets else _plain(scale_variant(v, f, fx, fd, sh)) for v in vs]
        if dots and ch in DOT_MARKS:
            base = [shrink_dots(v, dots) for v in base]
        for i, v in enumerate(base):
            if ch not in DOTTED and measures(v)['stubs']:
                report['v1_stubs'].append(f'{ch}{i}')
        lib[ch] = base + admitted.get(ch, [])
        if admitted.get(ch):
            report['admitted'][ch] = len(admitted[ch])
    for ch in list(lib):
        pool = lib[ch]
        if ch in LETTER_RE and len(pool) >= 2 and morphs:
            made, tries = [], 0
            while len(made) < morphs and tries < morphs * 8:
                tries += 1
                # Blend only variants with the same observed word position.
                # Untagged sheet variants may blend with each other.
                groups = {}
                for i, v in enumerate(pool):
                    groups.setdefault(v.get('pos'), []).append(i)
                eligible = [g for g in groups.values() if len(g) >= 2]
                if not eligible:
                    break
                group = eligible[int(rng.integers(len(eligible)))]
                i, j = rng.choice(group, 2, replace=False)
                m = morph(pool[i], pool[j], float(rng.uniform(0.5 - spread, 0.5 + spread)))
                if m is not None:
                    made.append(m)
            lib[ch] = pool + made
            report['morphs'][ch] = len(made)
    return lib, report
