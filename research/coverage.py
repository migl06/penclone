"""Is a glyph library varied enough? Effective variants per character and the repeats a text will show (#72).

    python3 research/coverage.py PROFILE [--conditions beta2,B6,J2,K3] [--seeds 5] [--out FILE]

A count of cuts treats eight near-identical drawings like eight different ones. Here two drawings are "the same" when they are
closer than the writer's own closest 1 % of pairs (the counter `repeat` of line_defects.py), after the small variation the
renderer adds to every use.

  effective variants   1 / P(two random draws are the same), the order-2 diversity with similarity of Leinster and Cobbold 2012;
                       N different drawings give N, N copies of one drawing give 1
  predicted repeats    P(same) for two letters of a line, from the variants the renderer may use at these word positions
  check                the prediction against the letters the renderer draws for the held-out sentences

Only aggregate numbers are printed.
"""
import argparse
import json
import multiprocessing as mp
import os
import subprocess
import sys
import tempfile
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
import line_defects as D  # noqa: E402

# spread of the per-use variation, engine/shape.js SHAPE (a word's slow walk of size and rotation plus the letter's own part)
SIZE_SD, ROT_SD, SX_SD, SY_SD, ROT_OWN, SHEAR_SD = 0.022, 0.012, 0.03, 0.035, 0.012, 0.03
USES = 6                   # simulated uses of every variant
ENOUGH, THIN = 1.0, 3.0    # expected same-line repeats of a character on a page: up to 1 enough, up to 3 thin (assumption)
PAGE_LINES = 25


def vary(strokes, rng, jitter):
    """One use of a variant: the size, slant and rotation changes that engine/shape.js applies (wobble left out: 0 by default)."""
    g = lambda sd: float(rng.normal(0, sd)) * jitter
    size = 1 + np.clip(g(SIZE_SD * 1.4), -0.1, 0.1)                      # 1.4: stationary spread of a walk that keeps 0.7
    sx, sy, sh, rot = size * (1 + g(SX_SD)), size * (1 + g(SY_SD)), g(SHEAR_SD), np.clip(g(ROT_SD * 1.25), -0.06, 0.06) + g(ROT_OWN)
    A = np.array([[np.cos(rot), np.sin(rot)], [-np.sin(rot), np.cos(rot)]])
    c = np.concatenate(strokes)[:, 0].mean()
    out = [np.stack([(s[:, 0] - c) * sx + s[:, 1] * sh, s[:, 1] * sy + 0.2], 1) @ A - [0, 0.2] for s in strokes]
    x0 = min(s[:, 0].min() for s in out)
    return [s - [x0, 0] for s in out]


def same_matrix(variants, threshold, jitter=1.0, seed=0, uses=USES):
    """P(a use of variant i and another use of variant j are the same drawing), as an N x N matrix."""
    rng, n = np.random.default_rng(seed), len(variants)
    V = np.array([H.shape_vec(vary([np.asarray(s, float) for s in v['s']], rng, jitter)) for v in variants for _ in range(uses)])
    near = (D.distances(V) <= threshold).astype(float)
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
    out = {}
    for ch, thr in thresholds.items():
        vs = library.get(ch)
        if not vs:
            continue
        M, pools, cache, pairs, rep = same_matrix(vs, thr, jitter), {}, {}, 0, 0.0
        for ln in lines:
            ps = [p for c, p in letters_of(ln) if c == ch]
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


def grade(p, n_lines):
    """enough / thin / too few for one character, from the repeats expected on a page of PAGE_LINES lines."""
    r = p['repeats'] / max(n_lines, 1) * PAGE_LINES
    return 'enough' if r <= ENOUGH else 'thin' if r <= THIN else 'too few'


DRAW = """
import { readFileSync } from 'node:fs';
import { loadLibrary } from '%(root)s/engine/glyphs.js';
import { measured } from '%(root)s/engine/layout.js';
import { shapeWord } from '%(root)s/engine/shape.js';
const spec = JSON.parse(readFileSync(process.argv[2], 'utf8'));
const lib = loadLibrary(spec.glyphs), lay = measured(spec.layout), out = [];
const style = { ...spec.style, ...(lay.letterClearance ? { clearance: lay.letterClearance.map((v) => v * lib.xHeight) } : {}) };
for (const seed of spec.seeds) {
  const seen = new Map(), uses = style.deck ? new Map() : undefined;
  spec.lines.forEach((line, li) => {
    for (const w of line.split(/\\s+/).filter(Boolean)) {
      const n = (seen.get(w) ?? 0) + 1; seen.set(w, n);
      for (const p of shapeWord(lib, w, { seed: String(seed), key: [w, n], style, uses }).placed) {
        if (/[\\p{L}\\p{N}]/u.test(p.glyph.ch)) out.push([seed, li, p.glyph.ch, p.glyph.polys]);
      }
    }
  });
}
process.stdout.write(JSON.stringify(out));
"""


def drawn_repeats(library, layout, style, lines, thresholds, seeds):
    """{character: [repeats, pairs]} counted on the letters the engine draws for the lines."""
    with tempfile.TemporaryDirectory() as d:
        js, spec = os.path.join(d, 'draw.mjs'), os.path.join(d, 'spec.json')
        with open(js, 'w', encoding='utf-8') as f:
            f.write(DRAW % {'root': 'file://' + H.ROOT})
        with open(spec, 'w', encoding='utf-8') as f:
            json.dump({'glyphs': library, 'layout': layout, 'style': style, 'lines': lines, 'seeds': list(seeds)}, f)
        drawn = json.loads(subprocess.run(['node', js, spec], check=True, capture_output=True, text=True).stdout)
    by, out = {}, {}
    for seed, li, ch, polys in drawn:
        if ch in thresholds:
            S = [np.asarray(s, float) for s in polys]
            x0 = min(s[:, 0].min() for s in S)
            by.setdefault((ch, seed, li), []).append(H.shape_vec([s - [x0, 0] for s in S]))
    for (ch, _, _), V in by.items():
        if len(V) > 1:
            near = D.distances(np.array(V))[np.triu_indices(len(V), 1)] <= thresholds[ch]
            n = out.setdefault(ch, [0, 0]); n[0] += int(near.sum()); n[1] += len(near)
    return out


W = None


def job(args):
    cid, f, seeds = args
    import run_experiments as E
    E.W = D.W = W
    c = E.CONDITIONS[cid]
    t = W.train(f, *H.train_args(c))
    thr = D.train_ref(f)[1].twin if (f, 'thr') not in _THR else _THR[(f, 'thr')]
    lib, lines = E.glyphs_for(W, c, t, f), [W.man['lines'][i]['text'] for i in sorted(W.fold(f)[1])]
    style = {**({} if c.get('app') else H.LEGACY_STYLE), **c['style']}
    p = predict(lib, thr, lines, style.get('jitter', 1), bool(style.get('deck')))
    return cid, f, len(lines), p, drawn_repeats(lib, t['layout'], style, lines, thr, seeds)


_THR = {}


def main():
    global W
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--conditions', default='beta2,B6,J2,K3', help='conditions of run_experiments.py')
    ap.add_argument('--seeds', type=int, default=5)
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--out')
    a = ap.parse_args()
    import run_experiments as E
    t0, conds = time.time(), a.conditions.split(',')
    W = E.W = D.W = H.Writer(a.profile)
    ctx = mp.get_context('fork')
    with ctx.Pool(a.jobs) as pl:
        pl.starmap(W.train, sorted({(f, *H.train_args(E.CONDITIONS[c])) for c in conds for f in (0, 1)} | {(0,), (1,)}, key=str), chunksize=1)
        _THR.update({(f, 'thr'): r.twin for f, r in pl.map(D.train_ref, (0, 1))})
    with ctx.Pool(a.jobs) as pl:                       # forked again, so that the workers know the thresholds
        done = pl.map(job, [(c, f, range(1, a.seeds + 1)) for c in conds for f in (0, 1)], chunksize=1)
    out = {'threshold': f'closest {D.TWIN_PCT} % of the writer\'s own pairs', 'seeds': a.seeds, 'conditions': {}}
    for c in conds:
        rows, grades = [], {}
        for cid, f, n_lines, p, m in done:
            if cid != c:
                continue
            for ch, q in p.items():
                if q['pairs']:
                    rows.append((q['variants'], q['effective'], q['repeats'] / q['pairs'], m[ch][0] / m[ch][1], q['pairs']))
                g = grade(q, n_lines); grades[g] = grades.get(g, 0) + 1
        r = np.array(rows); w = r[:, 4]
        from scipy.stats import spearmanr
        out['conditions'][c] = {
            'median_variants': float(np.median(r[:, 0])), 'median_effective': round(float(np.median(np.minimum(r[:, 1], 1e4))), 1),
            'predicted': round(float((r[:, 2] * w).sum() / w.sum()), 4), 'drawn': round(float((r[:, 3] * w).sum() / w.sum()), 4),
            'mean_abs_error': round(float((np.abs(r[:, 2] - r[:, 3]) * w).sum() / w.sum()), 4),
            'rank_correlation': round(float(spearmanr(r[:, 2], r[:, 3])[0]), 3),
            'rank_correlation_count_only': round(float(spearmanr(-r[:, 0], r[:, 3])[0]), 3),
            'characters': len(r), 'grades': grades}
        print(c, out['conditions'][c], flush=True)
    print(f'{time.time() - t0:.0f} s')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
