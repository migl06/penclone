"""Do two sources of one writer (a sheet and notes, say) differ so much that pooling them is wrong? (#95)

    python3 research/style_difference.py PROFILE [PROFILE ...] [--out FILE]      every pair of written sources of the profiles
    python3 research/style_difference.py --iam 65 [--out research/results/style-difference-iam.json]      calibration

Several profiles are for a writer who already keeps one profile per style. Character sheets and the alphabet sheet are left out:
their letters are not written in sentences. Measured per letter cut, with the cuts of the combined library (#65), because the
agreement gate drops words with joined letters:
  height, width   of the ink, in x-heights of the letter's own source (a build scales every sheet to one x-height as well)
  slant           mean direction of the steep pen movements, in degrees
  join            1 if the letter runs on into the next one without a pen lift, else 0 (only where a letter follows)
For every character that both sources have, the difference of the two means is divided by the standard deviation of that character
INSIDE the sources. `apart` is the root mean square of these over the characters, after taking off what chance alone gives:
the lines of both sources are dealt out again at random 1000 times. 0 = one hand, 1 = the means of a letter are one ordinary
standard deviation apart. `inside` is the same number for the first half of a source against its second half. `spread` is how much
wider a letter varies in the pool than in one source (1.10 = 10 % more).

RULE, fixed before the first run on real handwriting: separate if for at least one measure p <= 0.01, apart >= 0.5 and apart is larger
than inside either source. Fewer than 8 shared characters or 8 lines in a source: no verdict. 0.5 widens the spread of a letter by
about 3 % (equal shares), so the limit is low on purpose; it is an assumption, and --iam shows how often it cries wolf.

--iam N: print-like writers of IAM-OnDB. The first half of a writer's forms against the second (one hand, expected: pool), against the
second half of another writer (two hands, expected: separate), and against the own second half with a planted change of slant or width.
Two hands and planted changes are not two styles of one writer; only the writer's own notes can answer that (#93).

Only aggregate numbers are written with --out; the differences per character are printed and stay on the computer.
"""
import argparse
import contextlib
import io
import itertools
import json
import multiprocessing as mp
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
import iam  # noqa: E402
from build_glyphs_v2 import OUTLIER, XH_CHARS, XH_EM, cut_letters, normalise, sheet_occurrences  # noqa: E402
from page_drift import slant_of  # noqa: E402

MEASURES = ('height', 'width', 'slant', 'join')
MIN_CUTS, MIN_CHARS, MIN_LINES = 3, 8, 8        # cuts of a character in each source, shared characters, lines of a source
P_MAX, APART_MIN, DEALS = 0.01, 0.5, 1000
FLOOR = {'height': 0.02, 'width': 0.02, 'slant': 1.0, 'join': 0.1}      # smallest standard deviation that counts (assumption)


def records(occ):
    """[(line, character, [height, width, slant, join])] of the letter cuts of one source."""
    if not any(o['char'] in XH_CHARS for o in occ):
        return []
    last = {}
    for o in occ:
        last[o['word']] = max(last.get(o['word'], 0), o['ci'])
    out = []
    for o in normalise(occ)[0]:
        if not o['char'].isalnum():
            continue
        P = np.concatenate(o['strokes']) / XH_EM
        join = float(o.get('join_out') is not None) if o['ci'] < last[o['word']] else np.nan
        out.append((o['line'], o['char'], [np.ptp(P[:, 1]), np.ptp(P[:, 0]), slant_of(o['strokes']), join]))
    heights = {}
    for _, c, v in out:
        heights.setdefault(c, []).append(v[0])
    mid = {c: np.median(v) for c, v in heights.items()}
    return [r for r in out if OUTLIER[0] * mid[r[1]] <= r[2][0] <= OUTLIER[1] * mid[r[1]]]      # as the build drops them


def gaps(y, char, side, n_chars, floor, shared):
    """Per character: number of cuts on both sides, and the difference of the means (second - first) in standard deviations."""
    cell = char * 2 + side
    n = np.bincount(cell, minlength=2 * n_chars).reshape(-1, 2).astype(float)
    s = np.bincount(cell, y, 2 * n_chars).reshape(-1, 2)
    q = np.bincount(cell, y * y, 2 * n_chars).reshape(-1, 2)
    m = s / np.maximum(n, 1)
    var = np.maximum((q - n * m * m).sum(1), 0) / np.maximum(n.sum(1) - 2, 1)
    if shared:                                  # joins: most characters never join, so one spread for all of them
        var = np.full(n_chars, (var * n.sum(1)).sum() / max(n.sum(), 1))
    return n, (m[:, 1] - m[:, 0]) / np.maximum(np.sqrt(var), floor)


def squared(n, d):
    w = n[:, 0] * n[:, 1] / np.maximum(n.sum(1), 1)
    return float((w * d * d).sum() / max(w.sum(), 1e-9))


def apart(a, b, seed=0):
    """{measure: {apart, p, characters, shift, spread, by_char}} of two lists of records; None where there is too little to compare."""
    rng, out = np.random.default_rng(seed), {}
    lines = [sorted({r[0] for r in s}) for s in (a, b)]
    unit = {(k, li): i for i, (k, li) in enumerate((k, li) for k in (0, 1) for li in lines[k])}
    rows = [(k, unit[k, li], c, v) for k, s in enumerate((a, b)) for li, c, v in s]
    for j, name in enumerate(MEASURES):
        use = [r for r in rows if np.isfinite(r[3][j])]
        count = {}
        for k, _, c, _ in use:
            count.setdefault(c, [0, 0])[k] += 1
        chars = sorted(c for c, n in count.items() if min(n) >= MIN_CUTS)
        out[name] = None
        if len(chars) < MIN_CHARS or min(map(len, lines)) < MIN_LINES:
            continue
        at = {c: i for i, c in enumerate(chars)}
        use = [r for r in use if r[2] in at]
        y, char, row = np.array([r[3][j] for r in use]), np.array([at[r[2]] for r in use]), np.array([r[1] for r in use])
        side_of = np.array([k for k in (0, 1) for _ in lines[k]])
        args = (len(chars), FLOOR[name], name == 'join')
        n, d = gaps(y, char, side_of[row], *args)
        real = squared(n, d)
        dealt = np.array([squared(*gaps(y, char, rng.permutation(side_of)[row], *args)) for _ in range(DEALS)])
        w = n.prod(1) / n.sum(1)
        extra = max(real - dealt.mean(), 0.0)
        share = n[:, 1].sum() / n.sum()
        out[name] = {'apart': round(float(np.sqrt(extra)), 3), 'p': round(float((1 + (dealt >= real - 1e-12).sum()) / (1 + DEALS)), 4),
                     'characters': len(chars), 'shift': round(float((w * d).sum() / w.sum()), 3),
                     'spread': round(float(np.sqrt(1 + extra * share * (1 - share))), 3),
                     'by_char': {c: round(float(x), 2) for c, x in zip(chars, d)}}
    return out


def halves(rec):
    """The first and the second half of the lines of one source."""
    lines = sorted({r[0] for r in rec})
    cut = set(lines[:len(lines) // 2])
    return [r for r in rec if r[0] in cut], [r for r in rec if r[0] not in cut]


def compare(a, b):
    """The comparison of two sources with the verdict: 'separate', 'pool' or 'too little'."""
    res, inside = apart(a, b), [apart(*halves(s)) for s in (a, b)]
    for m, r in res.items():
        if r:
            r['inside'] = [i[m] and i[m]['apart'] for i in inside]
            r['separate'] = bool(r['p'] <= P_MAX and r['apart'] >= APART_MIN and r['apart'] > max([x for x in r['inside'] if x is not None], default=0))
    found = [r for r in res.values() if r]
    return {'verdict': 'too little' if not found else 'separate' if any(r['separate'] for r in found) else 'pool',
            'measures': {m: r for m, r in res.items() if r}}


def best_cuts(result):
    occ, stats = result
    return stats['combined'][0] if 'combined' in stats else occ


def sources(name):
    """{'profile/source': records} of the written sentence sources of a profile."""
    d = H.profile_dir(name)
    with open(os.path.join(d, 'profile.json'), encoding='utf-8') as f:
        P = json.load(f)
    alphabet = os.path.join(d, 'glyphs.json')
    out = {}
    for s in P['sources']:
        folder = os.path.join(d, 'samples', s['id'])
        if s['id'] == 'alphabet-v1' or s.get('sheet') == 'chars' or not os.path.isfile(os.path.join(folder, 'sheet.json')):
            continue
        with open(os.path.join(folder, 'sheet.json'), encoding='utf-8') as f:
            man = json.load(f)
        with contextlib.redirect_stdout(io.StringIO()):
            cuts = best_cuts(sheet_occurrences(os.path.join(folder, s.get('file', 'written.pdf')), man,
                                               alphabet if os.path.isfile(alphabet) else None, combined=True))
        out[f'{P["name"]}/{s["id"]}'] = records(cuts)
    return out


def show(title, r):
    print(f'{title}: {r["verdict"].upper()}')
    for m, x in r['measures'].items():
        inside = ' and '.join('-' if v is None else f'{v:.2f}' for v in x['inside'])
        print(f'  {m:6s} apart {x["apart"]:.2f} (inside {inside})  p {x["p"]:.3f}  shift {x["shift"]:+.2f}  spread x{x["spread"]:.2f}'
              f'  {x["characters"]} characters{"  <- separate" if x["separate"] else ""}')
        most = sorted(x['by_char'].items(), key=lambda q: -abs(q[1]))[:8]
        print('         most different: ' + ' '.join(f'{c} {v:+.1f}' for c, v in most))


def aggregate(r):
    return {**r, 'measures': {m: {k: v for k, v in x.items() if k != 'by_char'} for m, x in r['measures'].items()}}


# ---- calibration on IAM-OnDB

PLANTED = {'slant +5 deg': (2, lambda v: v + 5), 'slant +10 deg': (2, lambda v: v + 10),
           'width +10 %': (1, lambda v: v * 1.1), 'width +25 %': (1, lambda v: v * 1.25)}


def plant(rec, column, change):
    return [(li, c, [change(x) if i == column else x for i, x in enumerate(v)]) for li, c, v in rec]


def iam_job(job):
    """The records of the first and of the second half of the forms of one writer."""
    wid, lines = job
    lines = [(text, fn) for text, fn in sorted(lines, key=lambda t: t[1]) if iam.strokes_of(fn)]
    forms = [os.path.basename(fn).rsplit('-', 1)[0] for _, fn in lines]
    order = sorted(set(forms))
    first = set(order[:len(order) // 2])
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            W = iam.IAMWriter(wid, lines)
            occ = best_cuts(cut_letters(W.pages, W.man, combined=True))
    except Exception as e:          # noqa: BLE001 - one broken writer does not stop the run; it is counted
        return wid, None, f'{type(e).__name__}: {e}'
    return wid, [records([o for o in occ if (forms[o['line']] in first) == k]) for k in (True, False)], None


def compare_job(job):
    return job[0], compare(*job[1:])


def iam_run(n, jobs):
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:
        chosen = [w for w, share, _ in json.load(f) if share >= 0.5][:n]          # written by run_iam.py
    index = iam.writers_index()
    with mp.get_context('fork').Pool(jobs) as pool:
        data = list(pool.imap(iam_job, [(w, index[w]) for w in chosen], 1))
        for wid, rec, why in data:
            if rec is None:
                print(f'  writer {wid} left out: {why}')
        parts = [rec for _, rec, _ in data if rec]
        todo = [('one hand', a, b) for a, b in parts]
        todo += [('two hands', parts[i][0], parts[(i + 1) % len(parts)][1]) for i in range(len(parts))]
        todo += [(name, a, plant(b, *how)) for name, how in PLANTED.items() for a, b in parts]
        results = pool.map(compare_job, todo, 1)
    out = {'writers': len(chosen), 'left_out': len(chosen) - len(parts)}
    for kind in dict.fromkeys(k for k, _ in results):
        rs = [r for k, r in results if k == kind and r['verdict'] != 'too little']
        per = {}
        for m in MEASURES:
            xs = [r['measures'][m] for r in rs if m in r['measures']]
            if xs:
                v = [x['apart'] for x in xs]
                per[m] = {'pairs': len(xs), 'separate': sum(x['separate'] for x in xs), 'p_below_limit': sum(x['p'] <= P_MAX for x in xs),
                          'apart_median': round(float(np.median(v)), 3), 'apart_p95': round(float(np.percentile(v, 95)), 3)}
        out[kind] = {'pairs': len(rs), 'too_little': sum(k == kind for k, _ in results) - len(rs),
                     'separate': sum(r['verdict'] == 'separate' for r in rs), 'measures': per}
        print(f'{kind}: separate in {out[kind]["separate"]} of {len(rs)} pairs ({out[kind]["too_little"]} with too little material)')
        for m, x in per.items():
            print(f'  {m:6s} separate {x["separate"]:3d} of {x["pairs"]}  p <= {P_MAX}: {x["p_below_limit"]:3d}'
                  f'  apart median {x["apart_median"]:.2f}, 95 % below {x["apart_p95"]:.2f}')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profiles', nargs='*')
    ap.add_argument('--iam', type=int, metavar='N', help='calibrate the rule on at most N print-like writers of IAM-OnDB')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--out', help='write the aggregates as JSON')
    a = ap.parse_args()
    if bool(a.profiles) == bool(a.iam):
        ap.error('give one or more profiles, or --iam N')
    out = {'rule': f'separate: p <= {P_MAX}, apart >= {APART_MIN} and larger than inside either source, for at least one measure'}
    if a.iam:
        out['iam'] = iam_run(a.iam, a.jobs)
    else:
        recs = {k: v for name in a.profiles for k, v in sources(name).items()}
        if len(recs) < 2:
            sys.exit(f'nothing to compare: {len(recs)} written source(s) with sentences; import a second one, for example your notes')
        out['pairs'] = {}
        for x, y in itertools.combinations(recs, 2):
            r = compare(recs[x], recs[y])
            show(f'{x} against {y}', r)
            out['pairs'][f'{x} | {y}'] = aggregate(r)
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
