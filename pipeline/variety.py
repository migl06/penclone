"""How different the variants of a character are, and how often a text will repeat a drawing (issue #72, realism.md 7.12).

A count of cuts treats eight near-identical drawings like eight different ones. Here two drawings are "the same" when they are
closer than the writer's own closest 1 % of pairs of that character, after the small variation the renderer adds to every use.

  effective variants   1 / P(two random draws are the same), the order-2 diversity with similarity of Leinster and Cobbold 2012;
                       N different drawings give N, N copies of one drawing give 1
  predicted repeats    P(same) for two letters of a line, from the variants the renderer may use at these word positions

Used by tools/glyph_report.py (penclone report) and by research/coverage.py, which checks the prediction on held-out sentences.
Deterministic: the simulated variation has a fixed seed.
"""
import numpy as np
from scipy.ndimage import gaussian_filter

TWIN_PCT = 1               # two letters are a repeat when closer than this percentile of the writer's own pairs
MIN_CUTS = 6               # cuts of a character that the percentile needs
# spread of the per-use variation, engine/shape.js SHAPE: a word's slow walk of size and rotation, and the letter's own part
SIZE_SD, SIZE_KEEP, SIZE_MAX, ROT_SD, ROT_KEEP, ROT_MAX = 0.022, 0.7, 0.1, 0.012, 0.6, 0.06
SX_SD, SY_SD, ROT_OWN, SHEAR_SD = 0.03, 0.035, 0.012, 0.03
USES = 6                   # simulated uses of every variant
WORD = 6                   # they stand at the 1st to 6th letter of a word: the walk starts anew with every word


def shape_vec(strokes, n=24):
    """Blurred ink raster of one letter in em (x from its own left edge, y from -0.9 to 0.4), unit length."""
    img = np.zeros((n, n))
    x0 = min(s[:, 0].min() for s in strokes)
    for s in strokes:
        a, b = (s[:-1], s[1:]) if len(s) > 1 else (s[:1], s[:1])
        d = b - a
        k = np.maximum(2, (np.hypot(d[:, 0], d[:, 1]) * 120).astype(int))      # points per segment, both ends included
        seg = np.repeat(np.arange(len(k)), k)
        t = (np.arange(len(seg)) - np.repeat(np.cumsum(k) - k, k)) * (1 / (k - 1))[seg]
        t[np.cumsum(k) - 1] = 1
        x, y = (a[seg] + d[seg] * t[:, None]).T
        i, j = ((y + 0.9) / 1.3 * n).astype(int), ((x - x0) / 1.0 * n).astype(int)
        ok = (i >= 0) & (i < n) & (j >= 0) & (j < n)
        img[i[ok], j[ok]] = 1
    v = gaussian_filter(img, 0.8).ravel()
    return v / (np.linalg.norm(v) or 1)


def distances(V):
    """Distances between all rows, from their products: the differences themselves would take gigabytes for a few hundred letters."""
    sq = (V ** 2).sum(1)
    return np.sqrt(np.maximum(sq[:, None] + sq[None] - 2 * V @ V.T, 0))


def twin_distance(vectors):
    """Below this distance two drawings of a character count as the same; None with too few cuts."""
    if len(vectors) < MIN_CUTS:
        return None
    return float(np.percentile(distances(np.array(vectors))[np.triu_indices(len(vectors), 1)], TWIN_PCT))


def vary(strokes, rng, jitter):
    """One use of a variant: the size, slant and rotation changes that engine/shape.js applies (wobble left out: 0 by default)."""
    g = lambda sd: float(rng.normal(0, sd)) * jitter
    size = rot = 0.0
    for _ in range(int(rng.integers(1, WORD + 1))):
        size = np.clip(size * SIZE_KEEP + g(SIZE_SD), -SIZE_MAX, SIZE_MAX)
        rot = np.clip(rot * ROT_KEEP + g(ROT_SD), -ROT_MAX, ROT_MAX)
    sx, sy, sh, rot = (1 + size) * (1 + g(SX_SD)), (1 + size) * (1 + g(SY_SD)), g(SHEAR_SD), rot + g(ROT_OWN)
    A = np.array([[np.cos(rot), np.sin(rot)], [-np.sin(rot), np.cos(rot)]])
    c = np.concatenate(strokes)[:, 0].mean()
    out = [np.stack([(s[:, 0] - c) * sx + s[:, 1] * sh, s[:, 1] * sy + 0.2], 1) @ A - [0, 0.2] for s in strokes]
    x0 = min(s[:, 0].min() for s in out)
    return [s - [x0, 0] for s in out]


def same_matrix(variants, threshold, jitter=1.0, seed=0, uses=USES):
    """P(a use of variant i and another use of variant j are the same drawing), as an N x N matrix."""
    rng, n = np.random.default_rng(seed), len(variants)
    V = np.array([shape_vec(vary([np.asarray(s, float) for s in v['s']], rng, jitter)) for v in variants for _ in range(uses)])
    near = (distances(V) <= threshold).astype(float)
    np.fill_diagonal(near, 0)                                            # a use is not compared with itself
    M = near.reshape(n, uses, n, uses).sum((1, 3)) / (uses * uses)
    M[np.diag_indices(n)] *= uses / (uses - 1)
    return M


def effective(M):
    """Effective number of variants when each is drawn equally often (infinite when no two draws are ever the same)."""
    p = float(M.mean())
    return 1 / p if p > 0 else float('inf')


def pool(variants, pos):
    """The variants the renderer may use at a position: those written there, else all of them (engine/shape.js pickVariant)."""
    same = [i for i, v in enumerate(variants) if v.get('pos') == pos]
    return same or list(range(len(variants)))


def pair_probability(M, a, b, deck=False):
    """P(same) for one letter from pool a and another from pool b. deck: no variant is used twice as long as others are left."""
    m = M[np.ix_(a, b)]
    if deck and len(set(a) | set(b)) > 1:
        k = np.array([[i != j for j in b] for i in a])
        return float(m[k].mean()) if k.any() else float(m.mean())
    return float(m.mean())


def letters_of(line):
    """[(character, position in its word)] of the letters and digits of a line."""
    out = []
    for w in line.split():
        idx = [i for i, c in enumerate(w) if c.isalnum()]
        for i in idx:
            out.append((w[i], 'single' if len(idx) == 1 else 'initial' if i == idx[0] else 'final' if i == idx[-1] else 'medial'))
    return out


def predict(library, thresholds, lines, jitter=1.0, deck=False):
    """{character: {'variants', 'effective', 'pairs', 'repeats'}} for the same-character pairs inside the lines of a text."""
    out, text = {}, [letters_of(ln) for ln in lines]
    for ch, thr in thresholds.items():
        vs = library.get(ch)
        if not vs:
            continue
        M, pools, cache, pairs, rep = same_matrix(vs, thr, jitter), {}, {}, 0, 0.0
        for ln in text:
            ps = [p for c, p in ln if c == ch]
            for i in range(len(ps)):
                for j in range(i):
                    k = tuple(sorted((ps[i], ps[j])))
                    if k not in cache:
                        for p in k:
                            pools.setdefault(p, pool(vs, p))
                        cache[k] = pair_probability(M, pools[k[0]], pools[k[1]], deck)
                    pairs += 1; rep += cache[k]
        out[ch] = {'variants': len(vs), 'effective': effective(M), 'pairs': pairs, 'repeats': rep}
    return out


# A repeat now and then is human: in the writers' own lines this share of same-character pairs counts as the same drawing
OWN_RATE = 0.03
PAGE_LINES = 25
ENOUGH, THIN = 1.0, 3.0    # repeats of a character on a page beyond that share: up to 1 enough, up to 3 thin (assumption)


def grade(p, n_lines):
    """enough / thin / too few for one character of predict(), from the repeats on a page beyond the writer's own."""
    r = (p['repeats'] - OWN_RATE * p['pairs']) / max(n_lines, 1) * PAGE_LINES
    return 'enough' if r <= ENOUGH else 'thin' if r <= THIN else 'too few'


def own_thresholds(cuts):
    """{character: twin distance} from the letters of the writer's sentences (glyphs-v2.json); only characters with MIN_CUTS."""
    out = {}
    for ch, vs in cuts.items():
        S = [[np.asarray(s, float) for s in v['s']] for v in vs if v and v.get('s')]
        d = twin_distance([shape_vec(s) for s in S])
        if d is not None:
            out[ch] = d
    return out


def judge(library, cuts, lines):
    """Grade the letters and digits of a library for a text. cuts: the writer's own sentence letters, for the thresholds.

    Returns {'grades': {grade: [character]}, 'chars': {character: predict() + 'grade'}, 'unknown': [character]}; unknown are those
    that occur twice in a line of the text but have too few sentence letters for a threshold.
    """
    library = {c: vs for c, all_vs in library.items() if (vs := [v for v in all_vs if v and v.get('s')])}
    chars = predict(library, {c: t for c, t in own_thresholds(cuts).items() if c.isalnum()}, lines)
    grades = {'enough': [], 'thin': [], 'too few': []}
    for c, p in sorted(chars.items(), key=lambda x: -x[1]['repeats']):
        p['grade'] = grade(p, len(lines))
        grades[p['grade']].append(c)
    twice = {c for ln in lines for c in ln if c.isalnum() and ln.count(c) > 1}
    return {'grades': grades, 'chars': chars, 'unknown': sorted(twice & set(library) - set(chars))}
