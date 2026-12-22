"""Check the coverage model of pipeline/variety.py: effective variants per character and the repeats a text will show (#72).

    python3 research/coverage.py PROFILE [--conditions beta2,J2,K4,v2,M1,M2] [--seeds 5] [--out FILE]
    python3 research/coverage.py --iam 65 [--out FILE]       how often writers of IAM-OnDB repeat a letter themselves

  check         the prediction against the letters the renderer draws for the held-out sentences, next to what a plain count of N
                variants predicts (one pair in N)
  own rate      how often two letters of one held-out line written by the writer count as the same drawing; the threshold comes
                from the train lines. It is the yardstick of the grades: nobody needs a library that repeats less than a hand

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
import variety as V  # noqa: E402

BOOT = 2000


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
            by.setdefault((ch, seed, li), []).append(V.shape_vec([s - [x0, 0] for s in S]))
    for (ch, _, _), vs in by.items():
        if len(vs) > 1:
            near = V.distances(np.array(vs))[np.triu_indices(len(vs), 1)] <= thresholds[ch]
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
    p = V.predict(lib, thr, lines, style.get('jitter', 1), bool(style.get('deck')))
    return cid, f, len(lines), p, drawn_repeats(lib, t['layout'], style, lines, thr, seeds)


_THR = {}


def own_repeats(f):
    """{character: {line: [repeats, pairs]}} of the held-out lines that the writer wrote."""
    t = W.train(f)
    thr = _THR.get((f, 'thr')) or D.train_ref(f)[1].twin
    by, out = {}, {}
    for ch, vs in D.shapes_by_char(D.judge(W.pages, W.man, t, None, W.fold(f)[1])[0]).items():
        for li, v in vs:
            if ch in thr:
                by.setdefault((ch, li), []).append(v)
    for (ch, li), vs in by.items():
        if len(vs) > 1:
            near = V.distances(np.array(vs))[np.triu_indices(len(vs), 1)] <= thr[ch]
            out.setdefault(ch, {})[li] = [int(near.sum()), len(near)]
    return out


def own_rate(folds, seed=0):
    """Share of the writer's own same-line pairs that are repeats, with a 95 % interval over the lines."""
    lines = {}
    for f, by in enumerate(folds):
        for d in by.values():
            for li, (r, n) in d.items():
                q = lines.setdefault((f, li), [0, 0]); q[0] += r; q[1] += n
    a = np.array(list(lines.values()))
    b = a[np.random.default_rng(seed).integers(0, len(a), (BOOT, len(a)))].sum(1)
    return {'repeats': int(a[:, 0].sum()), 'pairs': int(a[:, 1].sum()), 'rate': round(float(a[:, 0].sum() / a[:, 1].sum()), 4),
            'ci': [round(float(x), 4) for x in np.percentile(b[:, 0] / b[:, 1], [2.5, 97.5])]}


IDX = None


def iam_job(wid):
    """The own rate of one IAM writer (None without enough separate letters or pairs)."""
    global W
    import iam
    W = D.W = iam.IAMWriter(wid, IDX[wid])
    _THR.clear()
    folds = []
    for f in (0, 1):
        W.T = W.templates(f)[1]
        if W.T is None:
            return None
        folds.append(own_repeats(f))
    if sum(n for by in folds for d in by.values() for _, n in d.values()) < 100:
        return None
    return own_rate(folds)


def iam_rates(n, jobs):
    global IDX
    import iam
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:      # written by run_iam.py
        chosen = [w for w, share, _ in json.load(f) if share >= 0.5][:n]
    IDX = iam.writers_index()
    with mp.get_context('fork').Pool(jobs) as pl:
        rows = [r for r in pl.imap(iam_job, chosen) if r]
    v = np.array([r['rate'] for r in rows])
    b = np.median(np.random.default_rng(0).choice(v, (BOOT, len(v))), 1)
    return {'writers': len(rows), 'pairs': sum(r['pairs'] for r in rows), 'median': round(float(np.median(v)), 4),
            'median_ci': [round(float(x), 4) for x in np.percentile(b, [2.5, 97.5])],
            'middle_half': [round(float(x), 4) for x in np.percentile(v, [25, 75])],
            'middle_80': [round(float(x), 4) for x in np.percentile(v, [10, 90])],
            'pooled': round(sum(r['repeats'] for r in rows) / sum(r['pairs'] for r in rows), 4)}


def compare(rows, seed=0):
    """Model and plain count against the drawn repeats. rows: (variants, effective, predicted, drawn, pairs) per character and fold."""
    from scipy.stats import spearmanr
    r = np.array(rows)
    w, count = r[:, 4], 1 / r[:, 0]
    mean = lambda v: round(float((v * w).sum() / w.sum()), 4)
    rho = lambda v, i=slice(None): float(spearmanr(v[i], r[i, 3])[0]) if len(set(v[i])) > 1 and len(set(r[i, 3])) > 1 else 0.0
    rng = np.random.default_rng(seed)
    b = [rho(r[:, 2], i) - rho(count, i) for i in rng.integers(0, len(r), (BOOT, len(r)))]
    return {'characters': len(r), 'median_variants': float(np.median(r[:, 0])),
            'median_effective': round(float(np.median(np.minimum(r[:, 1], 1e4))), 1),
            'drawn': mean(r[:, 3]), 'predicted': mean(r[:, 2]), 'predicted_by_count': mean(count),
            'mean_abs_error': mean(np.abs(r[:, 2] - r[:, 3])), 'mean_abs_error_count': mean(np.abs(count - r[:, 3])),
            'rank_correlation': round(rho(r[:, 2]), 3), 'rank_correlation_count': round(rho(count), 3),
            'rank_correlation_gain_ci': [round(float(x), 2) for x in np.percentile(b, [2.5, 97.5])]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile', nargs='?')
    ap.add_argument('--iam', type=int, metavar='N', help='instead: the own rate of up to N print-like writers of IAM-OnDB')
    ap.add_argument('--conditions', default='beta2,J2,K4,v2,M1,M2', help='conditions of run_experiments.py')
    ap.add_argument('--seeds', type=int, default=5)
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--out')
    a = ap.parse_args()
    if not a.profile and not a.iam:
        ap.error('give a profile or --iam N')
    t0 = time.time()
    if a.iam:
        out = {'threshold': f'closest {V.TWIN_PCT} % of the writer\'s own pairs', 'own_rate_iam': iam_rates(a.iam, a.jobs)}
        print(out['own_rate_iam'])
    else:
        out = check(a)
    print(f'{time.time() - t0:.0f} s')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


def check(a):
    global W
    import run_experiments as E
    conds = a.conditions.split(',')
    W = E.W = D.W = H.Writer(a.profile)
    ctx = mp.get_context('fork')
    with ctx.Pool(a.jobs) as pl:
        pl.starmap(W.train, sorted({(f, *H.train_args(E.CONDITIONS[c])) for c in conds for f in (0, 1)} | {(0,), (1,)}, key=str), chunksize=1)
        _THR.update({(f, 'thr'): r.twin for f, r in pl.map(D.train_ref, (0, 1))})
    with ctx.Pool(a.jobs) as pl:                       # forked again, so that the workers know the thresholds
        own = pl.map(own_repeats, (0, 1))
        done = pl.map(job, [(c, f, range(1, a.seeds + 1)) for c in conds for f in (0, 1)], chunksize=1)
    out = {'threshold': f'closest {V.TWIN_PCT} % of the writer\'s own pairs', 'seeds': a.seeds, 'writer': own_rate(own), 'conditions': {}}
    print('writer', out['writer'])
    for c in conds:
        rows, grades = [], {}
        for cid, f, n_lines, p, m in done:
            if cid != c:
                continue
            for ch, q in p.items():
                if q['pairs'] and ch in m:
                    rows.append((q['variants'], q['effective'], q['repeats'] / q['pairs'], m[ch][0] / m[ch][1], q['pairs']))
                g = V.grade(q, n_lines); grades[g] = grades.get(g, 0) + 1
        out['conditions'][c] = {**compare(rows), 'grades': grades}
        print(c, out['conditions'][c], flush=True)
    return out


if __name__ == '__main__':
    main()
