"""Coverage model (#72) on synthetic glyphs: effective variant count and predicted repeats.

Run: python tests/test_coverage.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import coverage as C  # noqa: E402


def zigzag(seed, pos=None):
    rng = np.random.default_rng(seed)
    pts = [[float(x), float(-0.42 * (i % 2) * rng.uniform(0.5, 1.4))] for i, x in enumerate(np.linspace(0, 0.45, 6) + rng.uniform(-0.03, 0.03, 6))]
    return {'adv': 0.5, 's': [pts], **({'pos': pos} if pos else {})}


THR = 0.3
different = [zigzag(i) for i in range(6)]
copies = [zigzag(0) for _ in range(6)]
eff = lambda vs, jitter=0.0: C.effective(C.same_matrix(vs, THR, jitter))
assert abs(eff(different) - 6) < 1e-6                                   # six drawings
assert abs(eff(copies) - 1) < 1e-6                                      # six cuts, one drawing
assert abs(eff(copies[:3] + different[1:4]) - 1 / ((9 + 3) / 36)) < 1e-6    # three copies and three others: 3 of 6 + 3 x 1 of 6
assert eff(copies, jitter=6.0) > 1.5                                    # variation per use makes copies differ

line = ['anna nana']                                                    # a at: final, medial, final ... n likewise
vs = {'a': different, 'n': copies}
p = C.predict(vs, {'a': THR, 'n': THR, 'x': THR}, line, jitter=0.0)
assert set(p) == {'a', 'n'} and p['a']['pairs'] == p['n']['pairs'] == 6
assert abs(p['a']['repeats'] - 1.0) < 1e-6 and abs(p['n']['repeats'] - 6) < 1e-6    # 6 pairs x 1/6, and every pair
assert C.predict({'a': different}, {'a': THR}, line, jitter=0.0, deck=True)['a']['repeats'] == 0

# only the variants written at a position are used there: two finals from a pool of one are always the same drawing
tagged = [zigzag(0, 'final')] + [zigzag(i, 'medial') for i in range(1, 6)]
assert abs(C.predict({'a': tagged}, {'a': THR}, ['na na'], jitter=0.0)['a']['repeats'] - 1) < 1e-6
assert C.letters_of('(Ab) c.') == [('A', 'initial'), ('b', 'final'), ('c', 'single')]

assert C.grade({'repeats': 1.0}, 25) == 'enough' and C.grade({'repeats': 2.0}, 25) == 'thin' and C.grade({'repeats': 9.0}, 25) == 'too few'
print('coverage model: copies count once, position pools and deck change the prediction - OK')
