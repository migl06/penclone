"""Defects of whole written lines, real against generated, and how well a classifier tells the two apart (#62, steps 1 to 3).

    python3 research/line_defects.py PROFILE [--conditions beta2,J2] [--seeds 3] [--out research/results/NAME.json]

The word images of the other measures hide the local defects that a reader sees. Here every held-out line is judged at its
real geometry (strokes, not pixels). Real and generated lines go through the same segmentation and the same counters, so the
writer's own rate, which is never zero, is the yardstick and not zero.

Every range comes from the writer's TRAIN lines, never from the lines that are judged:
  stub, size, slant   a letter against the median cut of its character (thresholds of pipeline/cut_defects.py)
  height_pos          the bottom of a letter or mark sits at another height than usual (floating comma, bracket)
  touch               the ink of two neighbouring letters touches although they are not joined
  gap, gap_mark       white between two neighbours outside the writer's middle 95 % (letters; next to digits and marks)
  word_gap            the same for the white between words
  repeat              two letters of the same kind in one line are nearly the same drawing
  line_slant          the letters of a line lean differently from the writer's lines as a whole
  unread              a word whose letters the alignment does not recognise
All thresholds are assumptions. Uniform stroke width is not counted: the strokes read from a sheet carry no width, so there
is no real value to compare with. Only aggregate numbers leave this script.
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
import joins as J  # noqa: E402
from build_glyphs_v2 import ink_profile, line_baselines, XH_EM  # noqa: E402
from cut_defects import MIN_N, SIZE_RANGE, SLANT_DEG, STUB_RATIO  # noqa: E402
from measure_layout import measure  # noqa: E402
from segment_v2 import assign_lines, segment, split_words  # noqa: E402

RANGE = (2.5, 97.5)        # the writer's middle 95 %
HEIGHT_POS_XH = 0.35       # bottom of a letter away from its usual height, in x-heights
TWIN_PCT = 1               # two letters are a repeat when closer than this percentile of the writer's own pairs
LINE_SLANT_SD = 2.0
MIN_MARK_N = 3             # digits and marks are rare: a median of three
CLASSES = ('stub', 'size', 'slant', 'height_pos', 'touch', 'gap', 'gap_mark', 'word_gap', 'repeat', 'line_slant', 'unread')


# ------------------------------------------------------------------------------------------------ measuring

def letters(occ, sc):
    """The letters of segmented lines with the features the counters need, in em on their own baseline."""
    fits, out = line_baselines(occ), []
    for o in occ:
        m, b = fits[o['line']]
        a = np.concatenate(o['strokes'])
        ys = m * a[:, 0].mean() + b
        S = [np.stack([s[:, 0] * sc, (s[:, 1] - ys) * sc], 1) for s in o['strokes']]
        p = np.concatenate(S)
        slant = None
        if len(p) >= 3 and p[:, 1].var() > 0 and np.ptp(p[:, 1]) > 0.5 * XH_EM:      # a dot or a dash has no slant
            slant = float(np.degrees(np.arctan(-np.cov(p[:, 0], p[:, 1])[0, 1] / p[:, 1].var())))
        out.append({'char': o['char'], 'line': o['line'], 'word': o['word'], 'ci': o['ci'], 'strokes': S,
                    'len': sum(float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in S if len(s) > 1),
                    'h': float(np.ptp(p[:, 1])), 'w': float(np.ptp(p[:, 0])), 'bottom': float(p[:, 1].max()), 'slant': slant,
                    'profile': ink_profile(S), 'join_in': o.get('join_in'), 'join_out': o.get('join_out')})
    return out


def neighbour_gaps(L):
    """[(line, is_mark, joined, gap in x-heights)] of neighbouring letters inside a word."""
    at, out = {(x['word'], x['ci']): x for x in L}, []
    for a in L:
        b = at.get((a['word'], a['ci'] + 1))
        if b is None:
            continue
        mark = not (a['char'].isalpha() and b['char'].isalpha())
        if a['join_out'] is not None and b['join_in'] is not None:
            out.append((a['line'], mark, True, None))
            continue
        Ra, Lb, best = a['profile'][1], b['profile'][0], np.inf
        for d in (-1, 0, 1):
            r, l = Ra[max(0, -d):len(Ra) - max(0, d)], Lb[max(0, d):len(Lb) - max(0, -d)]
            k = np.isfinite(r) & np.isfinite(l)
            if k.any():
                best = min(best, float((l[k] - r[k]).min()))
        if np.isfinite(best):
            out.append((a['line'], mark, False, best / XH_EM))
    return out


def word_gaps(pages, man, xh_pt):
    """{line: [gap in x-heights]} between the words of every line."""
    out, by_page = {}, {}
    for li, ln in enumerate(man['lines']):
        by_page.setdefault(ln['page'], []).append((li, ln))
    for page, items in by_page.items():
        st = pages.get(page, [])
        for (li, ln), idx in zip(items, assign_lines(st, [ln for _, ln in items], man['row_height_pt']).values()):
            groups = split_words(st, idx, len(ln['text'].split())) if idx else None
            if groups:
                box = sorted((min(st[i][:, 0].min() for i in g), max(st[i][:, 0].max() for i in g)) for g in groups)
                out[li] = [(b[0] - a[1]) / xh_pt for a, b in zip(box, box[1:])]
    return out


def shapes_by_char(L):
    by = {}
    for x in L:
        x0 = min(s[:, 0].min() for s in x['strokes'])
        by.setdefault(x['char'], []).append((x['line'], H.shape_vec([s - [x0, 0] for s in x['strokes']])))
    return by


def distances(V):
    return np.sqrt(np.maximum(((V[:, None] - V[None]) ** 2).sum(2), 0))


class Reference:
    """The writer's habits, from the train lines only."""

    def __init__(self, L, wgaps):
        by = {}
        for x in L:
            by.setdefault(x['char'], []).append(x)
        self.med = {}
        for ch, xs in by.items():
            if len(xs) >= (MIN_N if ch.isalpha() else MIN_MARK_N):
                sl = [x['slant'] for x in xs if x['slant'] is not None]
                self.med[ch] = {**{k: float(np.median([x[k] for x in xs])) for k in ('len', 'h', 'bottom')},
                                'slant': float(np.median(sl)) if len(sl) >= MIN_N else None}
        g = neighbour_gaps(L)
        span = lambda v: tuple(np.percentile(v, RANGE)) if len(v) >= 20 else None
        self.gap = span([x for _, mark, joined, x in g if not joined and not mark])
        self.gap_mark = span([x for _, mark, joined, x in g if not joined and mark])
        self.word_gap = span([x for v in wgaps.values() for x in v])
        self.twin = {}
        for ch, vs in shapes_by_char(L).items():
            if len(vs) >= 6:
                D = distances(np.array([v for _, v in vs]))
                self.twin[ch] = float(np.percentile(D[np.triu_indices(len(vs), 1)], TWIN_PCT))
        lean = list(self.lean(L).values())
        self.line_slant = (float(np.mean(lean)), float(np.std(lean, ddof=1))) if len(lean) >= 5 else None

    def lean(self, L):
        """{line: mean slant of its letters relative to the usual slant of each character}."""
        by = {}
        for x in L:
            m = self.med.get(x['char'])
            if m and m['slant'] is not None and x['slant'] is not None:
                by.setdefault(x['line'], []).append(x['slant'] - m['slant'])
        return {li: float(np.mean(v)) for li, v in by.items() if len(v) >= 5}


# ------------------------------------------------------------------------------------------------ counting

def count_defects(L, wgaps, ref, words=0, words_ok=0):
    """{class: [defects, tested]}. Only what has a reference is tested."""
    n = {c: [0, 0] for c in CLASSES}

    def add(c, bad):
        n[c][0] += bool(bad); n[c][1] += 1
    for x in L:
        m = ref.med.get(x['char'])
        if not m:
            continue
        if m['len'] > 0:
            add('stub', x['len'] < STUB_RATIO * m['len'])
        if m['h'] > 0.3 * XH_EM:                      # the height of a dot or a dash says nothing
            add('size', not SIZE_RANGE[0] <= x['h'] / m['h'] <= SIZE_RANGE[1])
        if m['slant'] is not None and x['slant'] is not None:
            add('slant', abs(x['slant'] - m['slant']) > SLANT_DEG)
        add('height_pos', abs(x['bottom'] - m['bottom']) > HEIGHT_POS_XH * XH_EM)
    for _, mark, joined, g in neighbour_gaps(L):
        if joined:
            continue
        add('touch', g < H.PEN_XH)
        r, c = (ref.gap_mark, 'gap_mark') if mark else (ref.gap, 'gap')
        if r:
            add(c, not r[0] <= g <= r[1])
    if ref.word_gap:
        for v in wgaps.values():
            for g in v:
                add('word_gap', not ref.word_gap[0] <= g <= ref.word_gap[1])
    for ch, vs in shapes_by_char(L).items():
        if ch in ref.twin and len(vs) > 1:
            D, lines = distances(np.array([v for _, v in vs])), [li for li, _ in vs]
            for i in range(len(vs)):
                for j in range(i):
                    if lines[i] == lines[j]:
                        add('repeat', D[i, j] <= ref.twin[ch])
    if ref.line_slant:
        for v in ref.lean(L).values():
            add('line_slant', abs(v - ref.line_slant[0]) > LINE_SLANT_SD * ref.line_slant[1])
    n['unread'] = [words - words_ok, words]
    return n


def line_features(pages, man, xh_pt, L, wgaps, ref):
    """One feature vector per line for the classifier: habits and regularity, no images. NaN where a line has no value."""
    lean, gaps, by_line, out, by_page = ref.lean(L), {}, {}, {}, {}
    for li, _, joined, g in neighbour_gaps(L):
        if not joined:
            gaps.setdefault(li, []).append(g)
    for x in L:
        by_line.setdefault(x['line'], []).append(x)
    ms = lambda v: [float(np.mean(v)), float(np.std(v))] if len(v) >= 3 else [np.nan, np.nan]
    for li, ln in enumerate(man['lines']):
        by_page.setdefault(ln['page'], []).append((li, ln))
    for page, items in by_page.items():
        st = pages.get(page, [])
        for (li, ln), idx in zip(items, assign_lines(st, [ln for _, ln in items], man['row_height_pt']).values()):
            if not idx:
                continue
            S, nl = [st[i] / xh_pt for i in idx], len(ln['text'].replace(' ', ''))
            turn, seg = [], []
            for s in S:
                s = resample(s)
                if len(s) >= 3:
                    d = np.diff(s, axis=0); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
                    turn += list(np.abs(np.diff(a))); seg += list(np.degrees(np.arctan2(-d[:, 1], d[:, 0])) % 180)
            P = np.concatenate(S)
            down = [x for x in seg if 45 <= x <= 135]
            xs = by_line.get(li, [])
            rel = [x['h'] / ref.med[x['char']]['h'] for x in xs if x['char'] in ref.med and ref.med[x['char']]['h'] > 0.3 * XH_EM]
            wid = [x['w'] for x in xs if x['char'].isalpha()]
            low = [x['bottom'] - ref.med[x['char']]['bottom'] for x in xs if x['char'] in ref.med]
            out[li] = ([len(S) / nl, float(np.ptp(P[:, 0])) / nl, sum(len(resample(s)) for s in S) / nl, float(np.ptp(P[:, 1]))]
                       + ms(turn) + ms(down) + ms([np.ptp(s[:, 1]) for s in S]) + ms([np.ptp(s[:, 0]) for s in S])
                       + ms(wgaps.get(li, [])) + ms(gaps.get(li, [])) + ms(rel) + ms(wid) + ms(low) + [lean.get(li, np.nan)])
    return out


HABITS = ('join_rate', 'size_cv', 'width_cv', 'baseline_sd')


def habit_rows(pages, man, xh_pt, L, joins):
    """Per line what the habits are computed from: {line: (letters [(char, height, width)], joined pairs, pairs, baseline SD)}.
    joins: joins.join_counts; the joins of the plain alignment (neighbour_gaps) are mostly misplaced cuts (#66)."""
    rows = {li: [[], 0, 0, None] for li in range(len(man['lines']))}
    for x in L:
        rows[x['line']][0].append((x['char'], x['h'], x['w']))
    for li, (joined, pairs) in joins.items():
        rows[li][1:3] = joined, pairs
    for li, ln in enumerate(man['lines']):
        sd = measure(pages, {**man, 'lines': [ln]}, xh_pt)['baseline_residual_sd']
        rows[li][3] = sd['median'] if sd else None
    return rows


def drawn_joins(man):
    """(joins, letter pairs) that the renderer really drew, from its own record; nothing is measured in the ink."""
    joined = pairs = 0
    for ln in man['lines']:
        for w, j in zip(ln['text'].split(), ln['joins']):
            at = [i for i in range(1, len(w)) if w[i - 1].isalpha() and w[i].isalpha()]
            pairs += len(at); joined += len(set(at) & set(j))
    return joined, pairs


def habits(rows):
    """The habits of a set of lines, as in harness.evaluate: CVs are medians over the characters with 5 letters or more."""
    by, sd = {}, [r[3] for r in rows if r[3] is not None]
    for r in rows:
        for ch, h, w in r[0]:
            by.setdefault(ch, []).append((h, w))
    cv = lambda k, ok: [float(np.std(v) / np.mean(v)) for v in ([x[k] for x in xs] for ch, xs in by.items() if ok(ch) and len(xs) >= 5)]
    size, width, pairs = cv(0, lambda c: c in H.XH_CHARS), cv(1, str.isalpha), sum(r[2] for r in rows)
    return {'join_rate': sum(r[1] for r in rows) / pairs if pairs else None, 'size_cv': float(np.median(size)) if size else None,
            'width_cv': float(np.median(width)) if width else None, 'baseline_sd': float(np.median(sd)) if sd else None}


def habit_range(folds, n=1000, seed=0):
    """95 % range of the writer's habits (mean of the folds) when the lines are drawn again with replacement."""
    rng, out = np.random.default_rng(seed), {k: [] for k in HABITS}
    for _ in range(n):
        hs = [habits([rows[i] for i in rng.integers(0, len(rows), len(rows))]) for rows in folds]
        for k in HABITS:
            v = [h[k] for h in hs if h[k] is not None]
            if v:
                out[k].append(np.mean(v))
    return {k: [round(float(x), 4) for x in np.percentile(v, RANGE)] if v else None for k, v in out.items()}


def resample(s, step=0.1):
    """A stroke as points of equal distance (x-heights), so that pen sampling does not show in the features."""
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(s, axis=0).T))]
    if d[-1] < step:
        return s[:1]
    u = np.arange(0, d[-1], step)
    return np.stack([np.interp(u, d, s[:, 0]), np.interp(u, d, s[:, 1])], 1)


def pair_accuracy(real, gen, seed=0):
    """A forced choice like the blind test: how often a classifier, trained on OTHER sentences, gives the real line of a
    sentence the higher score. real: {sentence: features}, gen: {sentence: [features, ...]}. 0.5 = cannot tell."""
    from sklearn.ensemble import ExtraTreesClassifier
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import make_pipeline
    ids = [s for s in real if gen.get(s)]
    order, wins = np.random.default_rng(seed).permutation(len(ids)), {}
    for k in range(5):
        test = {ids[i] for i in order[k::5]}
        X, y, w = [], [], []
        for s in ids:
            if s not in test:
                X.append(real[s]); y.append(1); w.append(1.0)
                for g in gen[s]:
                    X.append(g); y.append(0); w.append(1.0 / len(gen[s]))
        clf = make_pipeline(SimpleImputer(strategy='median', keep_empty_features=True),
                            ExtraTreesClassifier(300, min_samples_leaf=2, random_state=seed))
        clf.fit(np.array(X), y, extratreesclassifier__sample_weight=w)
        for s in test:
            p = clf.predict_proba(np.array([real[s]] + gen[s]))[:, 1]
            wins[s] = float(np.mean((p[0] > p[1:]) + 0.5 * (p[0] == p[1:])))
    v = np.array([wins[s] for s in ids])
    boot = np.random.default_rng(seed).choice(v, (2000, len(v))).mean(1)
    return {'pairs': len(v), 'accuracy': round(float(v.mean()), 3), 'ci': [round(float(x), 3) for x in np.percentile(boot, [2.5, 97.5])]}


# ------------------------------------------------------------------------------------------------ running

W = None


def judge(pages, man, t, ref, lines=None):
    occ, st = segment(pages, man, W.T, t['sc'], H.LIMIT, lines=lines)
    L = letters(occ, t['sc'])
    wg = word_gaps(pages, man, t['xh_pt'])
    if lines is not None:
        wg = {li: v for li, v in wg.items() if li in lines}
    return L, wg, st


def train_ref(f):
    t = W.train(f)
    L, wg, _ = judge(W.pages, W.man, t, None, W.fold(f)[0])
    return f, Reference(L, wg)


def job(args):
    cid, f, seed, ref = args
    import run_experiments as E
    E.W = W
    te = sorted(W.fold(f)[1])
    drawn = None
    if cid == 'writer':
        t, man, pages = W.train(f), H.sub_manifest(W.man, set(te)), W.pages
    else:
        c = E.CONDITIONS[cid]
        t = W.train(f, *H.train_args(c))
        pages, man, _ = H.render([W.man['lines'][i]['text'] for i in te], E.glyphs_for(W, c, t, f), t['layout'], str(seed),
                                 c['style'], c['ms'], t['xh_pt'], W.man, legacy=not c.get('app'))
        drawn = drawn_joins(man)
    L, wg, st = judge(pages, man, t, ref)
    feats = line_features(pages, man, t['xh_pt'], L, wg, ref)
    return (cid, f, seed, count_defects(L, wg, ref, st['words'], st['words_ok']), {te[li]: v for li, v in feats.items()},
            list(habit_rows(pages, man, t['xh_pt'], L, J.join_counts(pages, man, W.T, t['sc'], t['xh_pt'], H.LIMIT)).values()), drawn)


def summary(counts):
    tot = {c: [sum(n[c][k] for n in counts) for k in (0, 1)] for c in CLASSES}
    return {c: {'n': d, 'of': m, 'rate': round(d / m, 4) if m else None} for c, (d, m) in tot.items()}


def main():
    global W
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--conditions', default='beta2,J2', help='conditions of run_experiments.py')
    ap.add_argument('--seeds', type=int, default=3)
    ap.add_argument('--first-seed', type=int, default=1, help='another value repeats a result with fresh random draws')
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--out')
    a = ap.parse_args()
    import run_experiments as E
    t0, conds, W = time.time(), a.conditions.split(','), H.Writer(a.profile)
    with mp.get_context('fork').Pool(a.jobs) as pool:
        keys = {(f, *H.train_args(E.CONDITIONS[c])) for c in conds for f in (0, 1)} | {(0, True, None), (1, True, None)}
        E.W = W
        pool.starmap(W.train, sorted(keys, key=str), chunksize=1)
        ref = dict(pool.map(train_ref, (0, 1)))
        jobs = [('writer', f, 0, ref[f]) for f in (0, 1)] + [(c, f, s, ref[f]) for c in conds for f in (0, 1) for s in range(a.first_seed, a.first_seed + a.seeds)]
        done = pool.map(job, jobs, chunksize=1)
    real = {li: v for cid, _, _, _, F, *_ in done if cid == 'writer' for li, v in F.items()}
    out = {'protocol': 'held-out lines, 2 folds; ranges from the train lines', 'seeds': a.seeds, 'first_seed': a.first_seed, 'conditions': {}}
    for c in ['writer'] + conds:
        out['conditions'][c] = {'defects': summary([n for cid, _, _, n, *_ in done if cid == c])}
        hs = [habits(rows) for cid, _, _, _, _, rows, _ in done if cid == c]
        out['conditions'][c]['habits'] = {k: round(float(np.mean([h[k] for h in hs if h[k] is not None])), 4) for k in HABITS
                                          if any(h[k] is not None for h in hs)}
        if c == 'writer':
            out['conditions'][c]['habit_range'] = habit_range([rows for cid, *_, rows, _ in done if cid == c])
        else:
            gen = {}
            for cid, _, _, _, F, *_ in done:
                if cid == c:
                    for li, v in F.items():
                        gen.setdefault(li, []).append(v)
            j, m = np.sum([d[-1] for d in done if d[0] == c], 0)
            out['conditions'][c]['joins_drawn'] = {'n': int(j), 'of': int(m), 'rate': round(float(j / m), 4)}
            out['conditions'][c]['classifier'] = pair_accuracy(real, gen)
            if a.seeds > 1:        # two renders of the same version: the classifier must not be able to tell them apart
                out['conditions'][c]['control'] = pair_accuracy({li: v[0] for li, v in gen.items()}, {li: v[1:2] for li, v in gen.items()})
    print(f'{"class":11s}' + ''.join(f'{c:>18s}' for c in out['conditions']))
    for k in CLASSES:
        print(f'{k:11s}' + ''.join(f'{100 * d["rate"]:9.1f} % of{d["of"]:5d}' if (d := v['defects'][k])['of'] else f'{"-":>18s}'
                                   for v in out['conditions'].values()))
    rng95 = out['conditions']['writer']['habit_range']
    for k in HABITS:
        print(f'{k:11s}' + ''.join(f'{v["habits"].get(k, float("nan")):18.3f}' for v in out['conditions'].values()) + f'   writer 95 %: {rng95[k]}')
    print(f'{"drawn joins":11s}{"-":>18s}' + ''.join(f'{v["joins_drawn"]["rate"]:18.3f}' for v in out['conditions'].values() if 'joins_drawn' in v))
    print('classifier, real line found: ' + ', '.join(f'{c} {v["classifier"]["accuracy"]:.0%} {v["classifier"]["ci"]}'
                                                       for c, v in out['conditions'].items() if 'classifier' in v))
    print('control, two renders of one version: ' + ', '.join(f'{c} {v["control"]["accuracy"]:.0%}' for c, v in out['conditions'].items() if 'control' in v))
    print(f'{time.time() - t0:.0f} s')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
