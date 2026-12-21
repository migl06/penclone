"""Does a hand change slowly along a line or down a page? (#70)

    python3 research/page_drift.py [--writers 65] [--profile NAME] [--out research/results/page-drift.json]

Writers: the print-like writers of IAM-OnDB (at least half of their words have separate letters), and optionally a local
profile. Measured per word, in x-heights of the writer:
  size    height of the middle half of the ink against the height expected from the letters of the word (0 = as expected)
  slant   mean direction of the steep pen movements, in degrees (more = leaning further right)
  width   width of the word against the width expected from its letters (1 = as expected; the expectation is one least-squares
          fit over all writers, so that a line ending in "mm" does not count as wide)
  gap     white before the word
The baseline is not measured here: its drift along a line is already in the profile (pipeline/measure_layout.py).

Two questions, each answered per writer with a straight-line fit:
  along a line   the words against their position in the line (0 to 1), every line with its own mean
  down a page    the lines (mean of their words) against their place on the form (0 to 1), every form with its own mean
The result is the change from 0 to 1. Writers are the unit of the statistics: median over writers, 95 % bootstrap interval,
share of writers with the same sign, and the change divided by the spread of the words inside a line.

RULE, fixed before the first run: "go" (worth modelling) only if the interval excludes 0, at least 75 % of the writers go the same
way, and the median change is at least one within-line standard deviation. Everything else is reported as it is, and is a no-go.

Limits: IAM-OnDB was written standing at a whiteboard, without ruled lines, about 8 lines per form; no long text, no paper
margin. Only aggregate numbers are written.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
import iam  # noqa: E402
from segment_v2 import assign_lines, split_words  # noqa: E402

MEASURES = ('size', 'slant', 'width', 'gap')
MIN_WORDS, MIN_LINES = 4, 4        # words in a line, lines on a form
SAME_SIGN, MIN_EFFECT = 0.75, 1.0


def slant_of(strokes):
    """Mean direction of the steep pen movements in degrees from the vertical (right = positive), weighted by length."""
    d = np.concatenate([np.diff(s, axis=0) for s in strokes if len(s) > 1] or [np.zeros((0, 2))])
    n = np.hypot(*d.T) if len(d) else np.zeros(0)
    d, n = d[n > 0], n[n > 0]
    if not len(d):
        return np.nan
    d = d * np.where(d[:, 1] > 0, -1, 1)[:, None]                 # every movement as if drawn upwards (y points down)
    a = np.degrees(np.arctan2(d[:, 0], -d[:, 1]))
    k = np.abs(a) <= 45
    return float((a[k] * n[k]).sum() / n[k].sum()) if k.any() else np.nan


def words_of(strokes, text):
    """[(word, x0, x1, size, slant)] of one line in raw units, or None when it does not split into its words."""
    texts = text.split()
    if len(texts) < MIN_WORDS:
        return None
    groups = split_words(strokes, list(range(len(strokes))), len(texts))
    if groups is None:
        return None
    out = []
    for w, g in zip(texts, groups):
        S = [strokes[i] for i in g]
        P = np.concatenate([np.stack([np.interp(np.linspace(0, 1, 20), np.linspace(0, 1, len(s)), s[:, k]) for k in (0, 1)], 1) for s in S])
        out.append((w, P[:, 0].min(), P[:, 0].max(), np.subtract(*np.percentile(P[:, 1], [75, 25])), slant_of(S)))
    per = np.array([(o[2] - o[1]) / len(o[0]) for o in out if len(o[0]) >= 3])
    if len(per) < 2 or not np.all((per > 0.4 * np.median(per)) & (per < 2.5 * np.median(per))):       # split at the wrong gaps
        return None
    return out


def rows_of(forms):
    """Word rows of one writer: [form, line, position on the page 0..1, position in the line 0..1, word, width, gap, size, slant]
    in x-heights. forms: [[(strokes, text), ...] in writing order, ...]."""
    raw = [(f, li, len(lines), words_of(st, text)) for f, lines in enumerate(forms) if len(lines) >= MIN_LINES
           for li, (st, text) in enumerate(lines) if st]
    raw = [r for r in raw if r[3]]
    if not raw:
        return []
    unit = 1.5 * float(np.median([w[3] for r in raw for w in r[3]]))      # the middle half of the ink is about 2/3 x-height
    rows = []
    for f, li, n, ws in raw:
        x = np.array([(w[1] + w[2]) / 2 for w in ws])
        span = max(ws[-1][2] - ws[0][1], 1e-9)
        for i, w in enumerate(ws):
            rows.append([f, li, li / (n - 1), (x[i] - ws[0][1]) / span, w[0], (w[2] - w[1]) / unit,
                         (w[1] - ws[i - 1][2]) / unit if i else np.nan, w[3] / unit, w[4]])
    return rows


def letter_fit(all_rows, column, share=False):
    """What every character adds to a measure of a word, from one ridge fit on its letter counts over all writers.
    share: letters count by their share of the word (for a height, which does not add up)."""
    chars = sorted({c for rows in all_rows for r in rows for c in r[4]})
    at = {c: i for i, c in enumerate(chars)}
    A, b = np.zeros((len(chars) + 1,) * 2), np.zeros(len(chars) + 1)
    for rows in all_rows:
        for r in rows:
            v = np.zeros(len(chars) + 1); v[-1] = 1
            for c in r[4]:
                v[at[c]] += 1 / len(r[4]) if share else 1
            A += np.outer(v, v); b += v * r[column]
    w = np.linalg.solve(A + np.eye(len(b)) * 5, b + 5 * np.r_[np.full(len(chars), 1.0), 0])
    return {c: w[i] for c, i in at.items()}, w[-1]


def expectations(all_rows):
    return {'width': letter_fit(all_rows, 5), 'size': letter_fit(all_rows, 7, share=True)}


def slope(x, y, group):
    """Change of y from x = 0 to 1 with a mean of its own for every group, and the spread of y inside the groups."""
    k = np.isfinite(y)
    x, y, group = x[k], y[k], group[k]
    if len(y) < 8:
        return np.nan, np.nan
    _, g = np.unique(group, return_inverse=True)
    n = np.bincount(g)
    x, y = x - (np.bincount(g, x) / n)[g], y - (np.bincount(g, y) / n)[g]
    dof = len(y) - len(n)
    if (x ** 2).sum() < 1e-9 or dof < 5:
        return np.nan, np.nan
    return float((x * y).sum() / (x ** 2).sum()), float(np.sqrt((y ** 2).sum() / dof))


def writer_changes(rows, expected):
    """{'line': {measure: change}, 'page': {measure: change}, 'sd': {measure: spread inside a line}} of one writer."""
    (w, c0), (h, h0) = expected['width'], expected['size']
    f, li, page, pos = (np.array([r[i] for r in rows], float) for i in range(4))
    val = {'size': np.array([r[7] - sum(h[c] for c in r[4]) / len(r[4]) - h0 for r in rows]), 'slant': np.array([r[8] for r in rows], float),
           'width': np.array([r[5] / max(sum(w[c] for c in r[4]) + c0, 0.3) for r in rows]),
           'gap': np.array([r[6] for r in rows], float)}
    line = f * 1000 + li
    out = {'line': {}, 'page': {}, 'sd': {}}
    for m in MEASURES:
        out['line'][m], out['sd'][m] = slope(pos, val[m], line)
        ids = np.unique(line)
        mean = np.array([np.nanmean(val[m][line == i]) if np.isfinite(val[m][line == i]).any() else np.nan for i in ids])
        out['page'][m] = slope(np.array([page[line == i][0] for i in ids]), mean, ids // 1000)[0]
    return out


def summarise(changes, seed=0):
    """Median change over writers with interval, sign share, effect against the spread inside a line, and the verdict."""
    rng, out = np.random.default_rng(seed), {}
    for where in ('line', 'page'):
        out[where] = {}
        for m in changes[0][where]:
            v = np.array([c[where][m] for c in changes]); sd = np.array([c['sd'][m] for c in changes])
            k = np.isfinite(v) & np.isfinite(sd) & (sd > 0)
            v, sd = v[k], sd[k]
            boot = np.median(rng.choice(v, (4000, len(v))), 1)
            lo, hi = np.percentile(boot, [2.5, 97.5])
            med, eff = float(np.median(v)), float(np.median(v / sd))
            same = float(np.mean(np.sign(v) == np.sign(med)))
            out[where][m] = {'writers': int(len(v)), 'change': round(med, 4), 'ci': [round(float(lo), 4), round(float(hi), 4)],
                             'same_sign': round(same, 3), 'in_sd': round(eff, 3),
                             'go': bool((lo > 0 or hi < 0) and same >= SAME_SIGN and abs(eff) >= MIN_EFFECT)}
    return out


def iam_forms(wid):
    forms = {}
    for text, fn in IDX[wid]:
        forms.setdefault(os.path.basename(fn).rsplit('-', 1)[0], []).append((fn, text))
    return [[(iam.strokes_of(fn), text) for fn, text in sorted(v)] for v in forms.values()]


def iam_job(wid):
    return wid, rows_of(iam_forms(wid))


def profile_forms(name):
    W = H.Writer(name)
    forms = []
    for p in sorted(W.pages):
        lines = [ln for ln in W.man['lines'] if ln['page'] == p]
        forms.append([([W.pages[p][i] for i in idx], ln['text'])
                      for ln, idx in zip(lines, assign_lines(W.pages[p], lines, W.man['row_height_pt']).values())])
    return forms


IDX = None


def show(title, s):
    print(title)
    for where, name in (('line', 'along a line'), ('page', 'down a page')):
        for m, r in s[where].items():
            print(f'  {name:12s} {m:6s} {r["change"]:+8.3f} [{r["ci"][0]:+.3f}, {r["ci"][1]:+.3f}]  same sign {r["same_sign"]:4.0%}'
                  f'  = {r["in_sd"]:+.2f} SD inside a line  {"GO" if r["go"] else "no-go"}')


def main():
    global IDX
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--writers', type=int, default=200, help='at most this many print-like writers')
    ap.add_argument('--profile', help='also report one local profile (a single writer: no interval over writers)')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--out')
    a = ap.parse_args()
    t0 = time.time()
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:      # written by run_iam.py
        chosen = [w for w, share, _ in json.load(f) if share >= 0.5][:a.writers]
    IDX = iam.writers_index()
    with mp.get_context('fork').Pool(a.jobs) as pool:
        data = [(w, r) for w, r in pool.imap(iam_job, chosen) if len(r) >= 60]
    own = rows_of(profile_forms(a.profile)) if a.profile else None
    expected = expectations([r for _, r in data] + ([own] if own else []))
    out = {'rule': f'go: 95 % interval excludes 0, same sign >= {SAME_SIGN}, |change| >= {MIN_EFFECT} SD inside a line',
           'iam': {'writers': len(data), 'words': sum(len(r) for _, r in data), 'lines': sum(len({(x[0], x[1]) for x in r}) for _, r in data),
                   **summarise([writer_changes(r, expected) for _, r in data])}}
    show(f'IAM-OnDB, {len(data)} writers, {out["iam"]["lines"]} lines, {out["iam"]["words"]} words', out['iam'])
    if own:
        c = writer_changes(own, expected)
        out['profile'] = {'words': len(own), 'lines': len({(x[0], x[1]) for x in own}),
                          **{w: {m: {'change': round(v, 4), 'in_sd': round(v / c['sd'][m], 3)} for m, v in c[w].items()} for w in ('line', 'page')}}
        print('profile', json.dumps(out['profile']))
    print(f'{time.time() - t0:.0f} s')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
