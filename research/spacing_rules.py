"""Which rule for the white between the letters of a word comes closest to the writer (#23)?

    python3 research/spacing_rules.py [--writers 16] [--jobs 3] [--out research/results/spacing-rules-iam-23.json]

Held-out forms of print-like writers of IAM-OnDB, 2 folds. penclone writes the held-out texts with three rules: `clearance` (smallest
white), `area` (white area, one distribution per writer) and `pairs` (area with corrections per letter side and pair, today's rule).
The same seeds draw the same letters for all rules. Real and generated lines go through the same cuts. Side runs: `-each` without the
part that the gaps of a word share, `-single` without whole letter sequences from the sheet. Protocol and decision rule, fixed before
the first measurement: docs/paper/realism.md 7.28. Needs iam-survey.json from run_iam.py. Only numbers per writer id leave this script.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time
import types

os.environ.setdefault('OMP_NUM_THREADS', '1')            # the processes share the cores
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
import iam  # noqa: E402
import line_defects as D  # noqa: E402
import run_experiments as E  # noqa: E402
import sample_choice as S  # noqa: E402
from align_v2 import Templates  # noqa: E402
from build_glyphs_v2 import BANDS, MIN_AREA_BANDS, XH_EM, own_templates  # noqa: E402
from measure_layout import measure  # noqa: E402
from segment_v2 import segment  # noqa: E402

RULES = ('clearance', 'area', 'pairs')
ARMS = {**{r: (r, {}, (1, 2, 3)) for r in RULES},                                   # name: rule, style, seeds
        **{f'{r}-each': (r, {'wordSpacing': 0}, (1,)) for r in RULES[1:]},
        **{f'{r}-single': (r, {'units': False}, (1,)) for r in RULES}}
COMPARED = (('area', 'clearance'), ('pairs', 'clearance'), ('pairs', 'area'))
MIN_SHARE, MIN_GAIN, BOOT = 0.75, 0.01, 10000
GUARDS = ('area_out', 'touch')
MEASURES = ('min_out', 'area_out', 'touch', 'word_min', 'word_area')
_Y = BANDS[0] + (np.arange(int(round((BANDS[1] - BANDS[0]) / BANDS[2]))) + 0.5) * BANDS[2]
WEIGHT = np.where((_Y >= -XH_EM) & (_Y <= 0), 1.0, 0.25)                            # as engine/shape.js areaGapBetween


# ------------------------------------------------------------------------------------------------ the white

def spacing_for(rule, spacing):
    """The measured letter spacing of a profile with only what `rule` may use."""
    out = {k: v for k, v in spacing.items() if k != 'area'}
    if rule == 'clearance':
        return out
    area = spacing['area']
    return {**out, 'area': area if rule == 'pairs' else {k: v for k, v in area.items() if k not in ('by_pair', 'after', 'before')}}


def whites(L):
    """{word: [(smallest white, white area)]} in x-heights between neighbouring letters that are not joined; NaN where too few
    bands are shared for an area."""
    at, out = {(x['word'], x['ci']): x for x in L}, {}
    for a in L:
        b = at.get((a['word'], a['ci'] + 1))
        if b is None:
            continue
        for _, mark, joined, g in D.neighbour_gaps([a, b]):
            if mark or joined:
                continue
            gap = b['profile'][0] - a['profile'][1]
            k = np.isfinite(gap)
            area = float(np.average(np.clip(gap[k], 0, None), weights=WEIGHT[k])) / XH_EM if k.sum() >= MIN_AREA_BANDS else np.nan
            out.setdefault(a['word'], []).append((g, area))
    return out


def middle(values):
    """The middle 95 % of the train gaps, None with fewer than 20."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    return [float(x) for x in np.percentile(v, D.RANGE)] if len(v) >= 20 else None


def word_share(words):
    """Share of the variance of the gaps that belongs to the word, words with at least 3 gaps (7.26); None without enough of them."""
    z = [w for w in (np.asarray(v, float) for v in words) for w in [w[np.isfinite(w)]] if len(w) >= 3]
    n = sum(map(len, z))
    if len(z) < 5 or np.concatenate(z).var() == 0:
        return None
    return float(1 - sum(((w - w.mean()) ** 2).sum() for w in z) / (n - len(z)) / np.concatenate(z).var(ddof=1))


def count(gaps, ranges):
    """Counts of one set of lines: [below, above, tested] for both measures, [touching, tested], and the word shares."""
    A = np.array([g for v in gaps.values() for g in v], float).reshape(-1, 2)
    out = {}
    for i, name in enumerate(('min', 'area')):
        v = A[np.isfinite(A[:, i]), i]
        lo, hi = ranges[name]
        out[name] = [int((v < lo).sum()), int((v > hi).sum()), len(v)]
        out['word_' + name] = word_share([[g[i] for g in v] for v in gaps.values()])
    out['touch'] = [int((A[:, 0] < H.PEN_XH).sum()), len(A)]
    return out


def pool(counts):
    """Rates over folds and seeds. The word share is taken inside a fold and seed, because the folds have their own spacing."""
    out = {}
    for name in ('min', 'area'):
        lo, hi, n = np.sum([c[name] for c in counts], 0)
        out.update({f'{name}_low': lo / n, f'{name}_high': hi / n, f'{name}_out': (lo + hi) / n, f'{name}_n': int(n)})
        ws = [c['word_' + name] for c in counts if c['word_' + name] is not None]
        out['word_' + name] = float(np.mean(ws)) if ws else np.nan
    t, n = np.sum([c['touch'] for c in counts], 0)
    out['touch'] = t / n
    if all('words' in c for c in counts):
        ok, n = np.sum([c['words'] for c in counts], 0)
        out['unread'] = 1 - ok / n
    return {k: v if isinstance(v, int) else float(v) for k, v in out.items()}


# ------------------------------------------------------------------------------------------------ writers

def compare(rows, new, old, seed=0, boot=BOOT):
    """Gain of rule `new` over `old`: how much closer it is to the writer's own rate, mean over writers, and the decision."""
    rng, n = np.random.default_rng(seed), len(rows)
    pick, tail = rng.integers(0, n, (boot, n)), 2.5 / len(COMPARED)
    out = {}
    for m in MEASURES:
        far = lambda c: np.array([abs(r[c][m] - r['writer'][m]) for r in rows])
        gain = far(old) - far(new)
        out[m] = {'gain': float(gain.mean()), 'interval': [float(x) for x in np.percentile(gain[pick].mean(1), [tail, 100 - tail])],
                  'closer_for': int((gain > 0).sum())}
    out['decision'] = decide(out)
    return out


def decide(q):
    gain, (lo, hi) = q['min_out']['gain'], q['min_out']['interval']
    if lo > 0 and gain >= MIN_GAIN:
        return 'better' if all(q[g]['interval'][1] >= 0 for g in GUARDS) else 'open'
    if hi < 0 and gain <= -MIN_GAIN:
        return 'worse' if all(q[g]['interval'][0] <= 0 for g in GUARDS) else 'open'
    return 'same' if -MIN_GAIN < lo and hi < MIN_GAIN else 'open'


def run_fold(w, test, train):
    """{arm: [counts per seed]} of one fold; 'writer' and 'halves' hold the writer's own held-out lines."""
    p = S.profile(w, train)
    own = own_templates(p['occ'])
    lay = measure(p['pages'], p['man'], p['xh_pt'], own)
    lay['drift'] = H.rest_drift(lay['drift'], p['glyphs'])
    T, have = Templates(own), set(p['glyphs'])

    def read(pages, man):
        occ, st = segment(pages, man, T, p['sc'], H.LIMIT)
        return whites(D.letters(occ, p['sc'])), [st['words_ok'], st['words']]
    ref = [g for v in read(p['pages'], p['man'])[0].values() for g in v]
    ranges = {'min': middle([g[0] for g in ref]), 'area': middle([g[1] for g in ref])}
    if None in ranges.values() or p['spacing']['n'] < 30 or p['spacing']['area']['n'] < 30:
        raise ValueError('too few gaps in the train lines')
    pages, man = S.sheet(w, test, train)
    real, ok = read(pages, man)
    real = {k: v for k, v in real.items() if set(man['lines'][k[0]]['text'].split()[k[1]]) <= have}
    out = {'writer': [{**count(real, ranges), 'words': ok}],
           'halves': [count({k: v for k, v in real.items() if k[0] % 2 == h}, ranges) for h in (0, 1)]}
    texts = [t for t in (' '.join(x for x in w['texts'][i].split() if set(x) <= have) for i in test) if t]
    c = E.CONDITIONS['M2']
    for arm, (rule, style, seeds) in ARMS.items():
        layout = {**lay, 'letter_spacing': spacing_for(rule, p['spacing'])}
        for seed in seeds:
            pages, man, _ = H.render(texts, p['glyphs'], layout, str(seed), {**c['style'], **style}, c['ms'], p['xh_pt'], p['man'])
            gaps, ok = read(pages, man)
            out.setdefault(arm, []).append({**count(gaps, ranges), 'words': ok})
    return out


def job(args):
    wid, lines, f, fn = args
    if not os.path.exists(fn):
        w = S.iam_writer(wid, lines)
        forms = {s: k % 2 for k, s in enumerate(sorted(set(w['session'])))}
        side = [[i for i, s in enumerate(w['session']) if forms[s] == k] for k in (0, 1)]
        try:
            res = run_fold(w, side[f], side[1 - f])
        except ValueError as e:                            # reported, not replaced
            res = {'failed': str(e)}
        with open(fn + '.part', 'w', encoding='utf-8') as out:
            json.dump(res, out)
        os.replace(fn + '.part', fn)
    with open(fn, encoding='utf-8') as g:
        return wid, f, json.load(g)


def lines_index():
    """The line files of every writer; reading all forms takes 20 s, so the list is kept in the cache folder."""
    fn = os.path.join(H.CACHE, 'iam-lines.json')
    if not os.path.exists(fn):
        with open(fn, 'w', encoding='utf-8') as f:
            json.dump(iam.writers_index(), f)
    with open(fn, encoding='utf-8') as f:
        return json.load(f)


def summary(rows):
    names = ['writer', *ARMS]
    keys = [k for k in rows[0]['writer'] if not k.endswith('_n')]
    means = {c: {k: float(np.nanmean([r[c][k] for r in rows])) for k in keys} for c in names}
    far = {c: {m: float(np.nanmean([abs(r[c][m] - r['writer'][m]) for r in rows])) for m in MEASURES} for c in names[1:]}
    halves = {m: float(np.nanmean([abs(r['half0'][m] - r['half1'][m]) for r in rows])) for m in MEASURES}
    pairs = {f'{a} against {b}': compare(rows, a, b) for a, b in COMPARED}
    side = {f'{a}{s} against {b}{s}': compare(rows, a + s, b + s) for a, b in COMPARED for s in ('-single',)}
    side['pairs-each against area-each'] = compare(rows, 'pairs-each', 'area-each')
    return {'means': means, 'distance': far, 'halves': halves, 'comparisons': pairs, 'side_runs': side}


def rounded(x):
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    return [rounded(v) for v in x] if isinstance(x, list) else round(x, 4) if isinstance(x, float) else x


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--writers', type=int, default=16)
    ap.add_argument('--only', help='comma-separated writer ids instead, e.g. to try the script on writers outside the comparison')
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--out')
    a = ap.parse_args()
    t0 = time.time()
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:
        chosen = a.only.split(',') if a.only else [w for w, share, _ in json.load(f) if share >= MIN_SHARE][:a.writers]
    index = lines_index()
    folder = os.path.join(H.CACHE, 'spacing-rules', S.code_key({'arms': ARMS, 'code': H.fingerprint([os.path.abspath(__file__)])}))
    os.makedirs(folder, exist_ok=True)
    jobs, got = [(w, index[w], f, os.path.join(folder, f'{w}-{f}.json')) for w in chosen for f in (0, 1)], {}
    with mp.get_context('fork').Pool(a.jobs) as workers:
        for wid, f, res in workers.imap_unordered(job, jobs, chunksize=1):
            got[wid, f] = res
            print(f'  {len(got)} of {len(jobs)} folds, {time.time() - t0:.0f} s', file=sys.stderr, flush=True)
    rows, failed = [], {}
    for w in chosen:
        folds = [got[w, 0], got[w, 1]]
        bad = [x['failed'] for x in folds if 'failed' in x]
        if bad:
            failed[w] = bad
            continue
        rows.append({'writer_id': w, **{c: pool([n for x in folds for n in x[c]]) for c in ('writer', *ARMS)},
                     **{f'half{h}': pool([x['halves'][h] for x in folds]) for h in (0, 1)}})
    out = rounded({'source': 'IAM-OnDB', 'protocol': 'docs/paper/realism.md 7.28', 'failed': failed, **summary(rows), 'writers': rows})
    cols = ('min_low', 'min_high', 'min_out', 'area_low', 'area_high', 'area_out', 'touch', 'word_min', 'word_area', 'unread')
    print(f'{len(rows)} writers, failed: {failed or "none"}\n{"rates, %":18s}' + ''.join(f'{k:>10s}' for k in cols))
    for c, v in out['means'].items():
        print(f'{c:18s}' + ''.join(f'{100 * v[k]:10.1f}' for k in cols))
    print(f'{"distance, points":18s}' + ''.join(f'{k:>10s}' for k in MEASURES))
    for c, v in {**out['distance'], 'writer, halves': out['halves']}.items():
        print(f'{c:18s}' + ''.join(f'{100 * v[k]:10.1f}' for k in MEASURES))
    for name, q in {**out['comparisons'], **out['side_runs']}.items():
        print(f'{name}: {q["decision"]}')
        for m in MEASURES:
            lo, hi = q[m]['interval']
            print(f'   {m:10s} gain {100 * q[m]["gain"]:+5.1f} [{100 * lo:+5.1f}, {100 * hi:+5.1f}]  closer for {q[m]["closer_for"]} of {len(rows)}')
    print(f'{time.time() - t0:.0f} s')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
