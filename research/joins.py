"""Which joins of a segmented line are real? (#66)

The template alignment may cut a pen stroke anywhere. Whenever it gives a piece of one letter to the neighbour, the two letters
seem to be written in one stroke although the pen was lifted between them. Such false joins were most of the join rate that
the experiments measured. `confirm` therefore reads every join a second time with the border at a pen lift: the shared stroke
belongs as a whole to the letter before or to the letter after. When one of these readings fits the templates about as well,
there is no evidence for a join. Real and generated lines go through the same test.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pipeline'))
from align_v2 import to_em  # noqa: E402
from build_glyphs_v2 import line_baselines  # noqa: E402
from cut_checks import strip_specks  # noqa: E402
from segment_v2 import fitted_groups, segment  # noqa: E402

LIFT_MARGIN = 0.1      # a reading with a pen lift may cost this much more per letter (LIFT_BONUS of pipeline/cut_checks.py)


def neighbours(occ):
    """[(cut, next cut of the same word)] of letters."""
    at = {(o['word'], o['ci']): o for o in occ}
    return [(a, b) for a in occ if (b := at.get((a['word'], a['ci'] + 1))) is not None and a['char'].isalpha() and b['char'].isalpha()]


def is_joined(a, b):
    return a['join_out'] is not None and b['join_in'] is not None


def joined_cuts(occ):
    """{(word, index)} of the cuts that are joined to a neighbour. The defect counters compare a cut with letters that stand
    alone; the two halves of one pen stroke overlap and lean differently, which is no defect of theirs."""
    return {(o['word'], o['ci']) for a, b in neighbours(occ) if is_joined(a, b) for o in (a, b)}


def excess(a, b, T, sc, base_y):
    """Cost per letter that the best reading with a pen lift adds to the joined reading of two cuts."""
    i, j = a['join_out'], b['join_in']
    A, B = a['strokes'], b['strokes']
    whole = np.vstack([A[i], B[j][1:]])
    rest_a, rest_b = A[:i] + A[i + 1:], B[:j] + B[j + 1:]
    cost = lambda o, S: T.cost(o['char'], to_em(S, base_y, sc)) if S else np.inf
    joined = cost(a, A) + cost(b, B)
    return (min(cost(a, rest_a + [whole]) + cost(b, rest_b), cost(a, rest_a) + cost(b, rest_b + [whole])) - joined) / 2


def confirm(occ, T, sc, margin=LIFT_MARGIN):
    """The cuts with every join removed that a pen lift explains about as well. The strokes stay as they are."""
    fits, out = line_baselines(occ), [dict(o) for o in occ]
    for a, b in neighbours(out):
        if not is_joined(a, b):
            continue
        m, c = fits[a['line']]
        if excess(a, b, T, sc, lambda x: m * x + c) <= margin:
            a['join_out'] = b['join_in'] = None
    return out


def join_counts(pages, man, T, sc, xh_pt, limit):
    """{line: (joined letter pairs, letter pairs)} of written or generated lines, cut as a build does it, joins confirmed."""
    occ, _ = segment(pages, man, T, sc, limit, groups=fitted_groups(pages, man, T, sc))
    n = {}
    for a, b in neighbours(confirm(strip_specks(occ, xh_pt)[0], T, sc)):
        j, m = n.get(a['line'], (0, 0))
        n[a['line']] = (j + is_joined(a, b), m + 1)
    return n
