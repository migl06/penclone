"""Agreement gate (#63) without any personal data: synthetic cuts that agree, disagree and come from joined letters.

Run: python tests/test_gate.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from segment_v2 import agreement_gate
from build_glyphs_v2 import build


def cut(ch, word, ci, x0, x1, y0=-9.0, y1=0.0):
    return {'char': ch, 'word': word, 'ci': ci, 'pos': 'medial', 'baseline': 0.0, 'line': word[0], 'page': 1,
            'strokes': [np.array([[x0, y0], [(x0 + x1) / 2, y1], [x1, y0]], float)]}


def main():
    strict = [cut('a', (0, 0), 0, 0, 5), cut('b', (0, 0), 1, 7, 12)]
    aligned = [
        cut('a', (0, 0), 0, 0.3, 5.2),          # agrees (small shift)
        cut('b', (0, 0), 1, 9, 14),             # disagrees: shifted onto the neighbour
        cut('c', (0, 1), 0, 20, 25),            # joined word: cluster counting found no cut at all
        cut('x', (0, 0), 1, 7, 12),             # same place as 'b' but another character
    ]
    kept, rejected = agreement_gate(aligned, strict)
    assert [o['char'] for o in kept] == ['a'] and [o['char'] for o in rejected] == ['b', 'c', 'x'], (kept, rejected)
    again = agreement_gate(aligned, strict)
    assert [o['char'] for o in again[0]] == ['a'] and [o['char'] for o in again[1]] == ['b', 'c', 'x']   # deterministic
    # a cut that is a box twice as wide as the other one (two letters merged into one) fails
    kept, rejected = agreement_gate([cut('a', (1, 0), 0, 0, 10)], [cut('a', (1, 0), 0, 0, 5)])
    assert not kept and len(rejected) == 1
    # the report lists found, kept and rejected per character
    occ = [cut('a', (i, 0), 0, 0, 5) for i in range(4)]
    glyphs, rep = build(occ, rejected=[cut('a', (9, 0), 0, 0, 5), cut('z', (9, 1), 0, 0, 5)])
    assert rep['chars']['a'] == {'found': 5, 'kept': 4, 'variants': len(glyphs['a']), 'gate_rejected': 1}, rep['chars']['a']
    assert rep['chars']['z'] == {'found': 1, 'kept': 0, 'variants': 0, 'gate_rejected': 1} and 'z' not in glyphs
    _, rep0 = build(occ)
    assert rep0['chars']['a']['gate_rejected'] == 0 and rep0['chars']['a']['found'] == 4
    print('agreement gate: agreeing, shifted, joined and wrong-character cuts handled; report counts match - OK')


if __name__ == '__main__':
    main()
