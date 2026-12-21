"""The blind-test kit (#62): counterbalanced forms, and scoring per rater. No handwriting is needed.

Run: python tests/test_blind_kit.py
"""
import collections
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import blind_test as B  # noqa: E402

forms = B.assign(range(34), ['beta2', 'new'], 20, 2, random.Random(1))
for items in forms:
    assert len(items) == 34 and len({s for s, _ in items}) == 34                      # no sentence twice on a form
    assert collections.Counter(v for _, v in items) == {'beta2': 17, 'new': 17}
a, b = (dict(f) for f in forms)
assert a.keys() == b.keys() and all(a[s] != b[s] for s in a)                          # the second form swaps the versions
assert len(B.assign(range(100), ['x', 'y', 'real'], 20, 3, random.Random(1))[0]) == 60

lo, hi = B.wilson(17, 20)
assert abs(lo - 0.640) < 0.002 and abs(hi - 0.948) < 0.002                            # Wilson interval, by hand
key = {'q01': {'real': 'a', 'version': 'new'}, 'q02': {'real': 'b', 'version': 'new'}, 'q03': {'real': 'a', 'version': 'real'}}
t = B.tally({'q01': {'pick': 'a', 'same': True, 'both': False}, 'q02': {'pick': 'a', 'same': False, 'both': True}, 'q03': 'b'}, key)
assert t['new'] == {'n': 2, 'correct': 1, 'same': 1, 'both': 1, 'picked_a': 2}
assert t['real'] == {'n': 1, 'correct': 0, 'same': 0, 'both': 0, 'picked_a': 0}
print('blind-test kit: forms balanced, no sentence twice, scoring per rater - OK')
