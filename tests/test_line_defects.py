"""Line-defect counters (#62) on synthetic lines: every class is planted once, clean lines count (almost) nothing.

Run: python tests/test_line_defects.py
"""
import copy
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import joins as J  # noqa: E402
import line_defects as D  # noqa: E402
from align_v2 import Templates  # noqa: E402
from build_glyphs_v2 import clean_cuts, floating  # noqa: E402

Y = 100.0                  # baseline of the join test
SC = 0.042                 # em per pt: an x-height of 10 pt
WORDS = ['nun', 'uni', 'nnu', 'unn', 'inu', 'n,u']


def letter(ch, x, y, rng, lean=0.2):
    """Strokes in pt, y down, baseline y. Small random differences, as in a hand."""
    j = lambda s=0.35: rng.normal(0, s)
    up = lambda px, h: np.array([[x + px + lean * t * h + j(0.1), y - t * h] for t in np.linspace(0, 1, 6)])
    if ch == 'i':
        return [up(0, 10 + j()), np.array([[x + 3, y - 14], [x + 3.4, y - 13.6]])], 1.0
    if ch == ',':
        return [np.array([[x + 1, y - 1.5 + j(0.1)], [x + 0.6, y + 1], [x, y + 3 + j(0.1)]])], 1.0
    h, w = 10 + j(), 6 + j()
    a, b = up(0, h), up(w, h)
    return ([np.vstack([a, b[::-1]])] if ch == 'n' else [np.vstack([a[::-1], b])]), w


def page(seed, n_lines=12):
    rng = np.random.default_rng(seed)
    occ, gaps = [], {}
    for li in range(n_lines):
        x, y = 50.0, 100.0 + 50 * li
        gaps[li] = []
        for wi, w in enumerate(WORDS):
            for ci, ch in enumerate(w):
                s, width = letter(ch, x, y, rng)
                occ.append({'char': ch, 'line': li, 'page': 1, 'baseline': y, 'word': (li, wi), 'ci': ci, 'strokes': s,
                            'join_in': None, 'join_out': None})
                x += width + 4.5 + rng.uniform(-0.6, 0.6)
            g = 10 + rng.uniform(-2, 2)
            x += g
            gaps[li].append(g / 10)
    return occ, gaps


def rates(occ, gaps, ref, **kw):
    n = D.count_defects(D.letters(occ, SC), gaps, ref, **kw)
    return {c: (d, m) for c, (d, m) in n.items()}


def shift(o, dx=0.0, dy=0.0):
    o['strokes'] = [s + [dx, dy] for s in o['strokes']]


def template(ch, rng):
    return {'s': [((s - [0, Y]) * SC).tolist() for s in letter(ch, 0.0, Y, rng)[0]]}


def cut(ch, ci, line, strokes, j_in=None, j_out=None):
    return {'char': ch, 'line': line, 'page': 1, 'baseline': Y, 'word': (line, 0), 'ci': ci, 'strokes': strokes,
            'join_in': j_in, 'join_out': j_out}


def check_joins():
    """Real joins against misplaced cuts (#66)."""
    rng = np.random.default_rng(1)
    T = Templates({ch: [template(ch, rng) for _ in range(4)] for ch in 'nu'})
    for line in range(20):
        n, w = letter('n', 50, Y, rng)
        u, _ = letter('u', 50 + w + 4, Y, rng)
        # one pen stroke for both letters: no border at a pen lift is possible
        joined = [cut('n', 0, line, n, j_out=0), cut('u', 1, line, [np.vstack([n[0][-1:], u[0]])], j_in=0)]
        assert J.joined_cuts(J.confirm(joined, T, SC)) == {((line, 0), 0), ((line, 0), 1)}
        # the pen was lifted, but the cut fell inside the u: its first part hangs on the n
        k = len(u[0]) // 3
        misplaced = [cut('n', 0, line, n + [u[0][:k + 1]], j_out=1), cut('u', 1, line, [u[0][k:]], j_in=0)]
        assert J.joined_cuts(misplaced) and not J.joined_cuts(J.confirm(misplaced, T, SC))
        assert misplaced[0]['join_out'] == 1, 'the input stays as it is'
        # the combined library (#65) keeps a letter pair that is really joined, whatever the defect counters say about its halves
        assert len(clean_cuts(joined, T, SC)[0]) == 2
    print('joins: one pen stroke is confirmed, a misplaced cut is not')

    # the cuts carry a part of the baseline variation; the renderer gets the rest, never less than nothing
    drift = {'model': 'exponential', 'sill': 0.03, 'nugget': 0.01, 'drift_sd': 0.1732}
    cuts = lambda sd: {'n': [{'s': [[[0, -0.4], [0, y * D.XH_EM]]]} for y in rng.normal(0, sd, 4000)]}
    assert abs(D.H.rest_drift(drift, cuts(0.15))['drift_sd'] ** 2 - (0.04 - 0.15 ** 2)) < 0.002
    assert D.H.rest_drift(drift, cuts(0.5))['drift_sd'] == 0
    assert D.H.rest_drift(drift, {}) == drift and drift['drift_sd'] == 0.1732

    # the renderer's own record: letter pairs only, no digits or signs
    man = {'lines': [{'text': 'er 3er er,', 'joins': [[1], [1, 2], [2]]}]}
    assert D.drawn_joins(man) == (2, 3)
    print('joins drawn by the renderer are counted per letter pair')


def check_floating():
    """A letter far above the line does not enter the combined library (#145)."""
    box = lambda dy, h=8.0: [np.array([[0.0, Y - h - dy], [4.0, Y - dy]])]
    up = lambda xh: xh * D.XH_EM / SC                                  # x-heights -> pt
    rng = np.random.default_rng(3)
    row = [('a', up(d)) for d in rng.uniform(-0.15, 0.15, 12)] + [('g', -up(0.6))] * 6 + [('ä', 0.0), ('ä', up(0.5)), ('ß', up(0.5)), (',', up(0.5))]
    occ = [cut(ch, i, 0, [s + [10.0 * i, 0] for s in box(dy)]) for i, (ch, dy) in enumerate(row)]
    off = floating(occ, SC)
    assert [i for i, f in enumerate(off) if f] == [19], off            # the raised ä only: ß has no reference, a comma is no letter
    print('letters: one far above the line is found, normal variation, descenders and marks stay')


def main():
    check_joins()
    check_floating()
    train, tg = page(0, 20)
    ref = D.Reference(D.letters(train, SC), tg)
    test, g = page(1)
    clean = rates(test, g, ref, words=72, words_ok=72)
    for c in ('stub', 'size', 'slant', 'height_pos', 'touch', 'unread'):
        assert clean[c][0] == 0 and clean[c][1] > 0, (c, clean[c])
    for c in ('gap', 'word_gap', 'repeat', 'line_slant'):          # ranges of the writer: a few per cent are expected
        assert clean[c][1] > 0 and clean[c][0] / clean[c][1] <= 0.2, (c, clean[c])

    def planted(cls, change, at_least=1):
        occ, gg = copy.deepcopy(test), copy.deepcopy(g)
        change(occ, gg)
        got = rates(occ, gg, ref)[cls]
        assert got[0] >= clean[cls][0] + at_least, (cls, clean[cls], got)

    first = lambda occ, ch: next(o for o in occ if o['char'] == ch and o['ci'] == 1)
    planted('stub', lambda occ, _: first(occ, 'u').update(strokes=[first(occ, 'u')['strokes'][0][:2]]))

    def bigger(occ, _):
        o = first(occ, 'u'); base = o['baseline']
        o['strokes'] = [(s - [s[0, 0], base]) * 1.9 + [s[0, 0], base] for s in o['strokes']]
    planted('size', bigger)

    def lean(occ, lines, k):
        for o in occ:
            if o['line'] in lines:
                o['strokes'] = [np.stack([s[:, 0] + k * (o['baseline'] - s[:, 1]), s[:, 1]], 1) for s in o['strokes']]
    planted('slant', lambda occ, _: lean(occ, {0}, 0.6), 5)
    planted('line_slant', lambda occ, _: lean(occ, {0, 1, 2}, 0.15), 3)
    planted('height_pos', lambda occ, _: shift(first(occ, ','), dy=-6))         # a floating comma
    planted('touch', lambda occ, _: shift(first(occ, 'n'), dx=-5.2))
    planted('gap', lambda occ, _: shift(occ[2], dx=9))
    planted('gap_mark', lambda occ, _: shift(first(occ, ','), dx=-4))
    planted('word_gap', lambda _, gg: gg.__setitem__(0, [3.0] * 5), 4)

    def same(occ, _):                                              # one drawing used for every n of the text
        src = next(o for o in occ if o['char'] == 'n')
        for o in occ:
            if o['char'] == 'n':
                dx, dy = o['strokes'][0][0, 0] - src['strokes'][0][0, 0], o['baseline'] - src['baseline']
                o['strokes'] = [s + [dx, dy] for s in src['strokes']]
    planted('repeat', same, 50)
    assert rates(test, g, ref, words=10, words_ok=7)['unread'] == (3, 10)

    # a joined pair is a join, not a touch
    occ = copy.deepcopy(test)
    a, b = occ[0], occ[1]
    a['join_out'], b['join_in'] = 0, 0
    assert rates(occ, g, ref)['touch'][1] == clean['touch'][1] - 1
    print('line-defect counters: every planted class found; clean lines', {c: f'{d}/{m}' for c, (d, m) in clean.items()})

    # the resampled stroke does not depend on how densely the pen was sampled
    line = np.array([[0, 0], [3, 0], [3, 2]], float)
    dense = np.vstack([np.linspace(line[i], line[i + 1], 50) for i in (0, 1)])
    dense = dense[np.r_[True, np.hypot(*np.diff(dense, axis=0).T) > 0]]
    assert np.allclose(D.resample(line), D.resample(dense), atol=1e-6)

    try:
        import sklearn  # noqa: F401
    except ImportError:
        print('scikit-learn is not installed: the classifier is not tested')
        return
    rng = np.random.default_rng(3)
    real = {i: list(rng.normal(0, 1, 6)) for i in range(30)}
    same_hand = {i: [list(rng.normal(0, 1, 6)) for _ in range(2)] for i in range(30)}
    other = {i: [list(rng.normal([3, 0, 0, 0, 0, np.nan], 1)) for _ in range(2)] for i in range(30)}
    assert 0.25 <= D.pair_accuracy(real, same_hand)['accuracy'] <= 0.75
    assert D.pair_accuracy(real, other)['accuracy'] >= 0.95
    print('classifier: chance for the same hand, sure for another - OK')


if __name__ == '__main__':
    main()
