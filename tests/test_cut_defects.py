"""Cut-defect counters (#108) on synthetic cuts, one case per class.

Run: python tests/test_cut_defects.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from cut_defects import classify, count
from build_glyphs_v2 import build


def cut(i, pts, ch='a', ci=0, word=None):
    return {'char': ch, 'word': word if word is not None else (i, 0), 'ci': ci, 'pos': 'medial', 'baseline': 0.0,
            'line': i, 'page': 1, 'strokes': [np.array(pts, float)]}


def clean(i, x=0.0, **kw):
    j = 0.05 * (i % 3)
    return cut(i, [[x + j, -9.0], [x + 2.5, -4.5], [x + 5.0 - j, 0.0]], **kw)


def pool():
    return [clean(i) for i in range(8)]


def main():
    base = pool()
    assert count(base) == {'cuts': 8, 'defective': 0, 'share': 0.0, 'classes': {'stub': 0, 'overlap': 0, 'size': 0, 'slant': 0}}

    cases = {
        'stub': cut(20, [[0, -1.0], [0.5, 0.0]]),
        'size': cut(21, [[0, -20.0], [2.5, -10.0], [5.0, 0.0]]),
        'slant': cut(22, [[5.0, -9.0], [2.5, -4.5], [0.0, 0.0]]),
    }
    for kind, bad in cases.items():
        k = classify(base + [bad])
        assert kind in k[-1], (kind, k[-1])
        assert all(not x for x in k[:-1]), (kind, k[:-1])

    # overlap: the next letter of the same word starts inside this cut; the cuts of a word that follow each other do not
    w = (30, 0)
    two = [clean(30, 0.0, word=w, ci=0), clean(31, 2.0, word=w, ci=1)]
    assert classify(base + two)[-2:] == [{'overlap'}, {'overlap'}]
    apart = [clean(30, 0.0, word=w, ci=0), clean(31, 6.0, word=w, ci=1)]
    assert classify(base + apart)[-2:] == [set(), set()]

    # a subset is judged against the whole pool, and a character with fewer than 5 cuts is not tested for size, stub, slant
    assert classify([cases['size']], ref=base + [cases['size']])[0] == {'size'}
    assert classify([cut(40, [[0, -1.0], [0.5, 0.0]], ch='q')])[0] == set()
    assert count([])['share'] is None

    # a character whose clean cuts vary a lot in slant gets a wider limit; the same lean is still a defect for a steady one
    lean = lambda i, deg, ch: cut(i, [[0, 0], [4.5 * np.tan(np.radians(deg)), -4.5], [9 * np.tan(np.radians(deg)), -9.0]], ch=ch)
    wide = [lean(50 + i, d, 'n') for i, d in enumerate((-16, -12, -6, 0, 0, 6, 12, 16))]
    steady = [lean(60 + i, d, 't') for i, d in enumerate((-2, -1, -1, 0, 0, 1, 1, 2))]
    assert classify(wide + [lean(70, 25, 'n')])[-1] == set() and classify(steady + [lean(71, 25, 't')])[-1] == {'slant'}

    # the build report carries the counts
    _, rep = build(base + [cases['slant']])
    assert rep['cut_defects']['cuts'] == 9 and rep['cut_defects']['classes']['slant'] == 1
    print('cut-defect counters: stub, overlap, size, slant found; clean cuts count zero; report carries the counts - OK')


if __name__ == '__main__':
    main()
