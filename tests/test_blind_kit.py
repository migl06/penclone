"""The blind-test kit (#62, #129): counterbalanced forms, balanced sides, and scoring per rater. No handwriting is needed.

Run: python tests/test_blind_kit.py
"""
import base64
import collections
import contextlib
import io
import json
import os
import random
import re
import sys
import tempfile

from PIL import Image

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
assert t['new'] == {'n': 2, 'correct': 1, 'same': 1, 'both': 1, 'picked_a': 2, 'real_a': 1, 'correct_a': 1}
assert t['real'] == {'n': 1, 'correct': 0, 'same': 0, 'both': 0, 'picked_a': 0, 'real_a': 1, 'correct_a': 0}

# the real line stands on each side equally often per version and form (#129), and the order is random
for n, versions in ((17, ['beta2', 'new']), (8, ['beta2', 'new']), (5, ['x', 'y', 'real'])):
    orders, first_sides, extra = set(), collections.Counter(), collections.Counter()
    for seed in range(200):
        rng = random.Random(seed)
        for items in B.assign(range(n * len(versions)), versions, n, 2, rng):
            sides = B.real_sides(items, rng)
            assert set(sides) == {'a', 'b'}
            per = {v: sum(s == 'a' for (_, w), s in zip(items, sides) if w == v) for v in versions}
            assert all(abs(2 * k - n) <= 1 for k in per.values()), per
            assert abs(2 * sides.count('a') - len(sides)) <= 1
            orders.add(tuple(sides)); first_sides[sides[0]] += 1
            extra.update(v for v in versions if 2 * per[v] > n)
    assert len(orders) > 350                                                          # 400 forms, hardly an order twice
    assert 140 < first_sides['a'] < 260                                               # no fixed start
    assert n % 2 == 0 or all(140 < extra[v] < 260 for v in versions)                  # the odd pair favours no version or side

# neither the page nor its source says which line is real: it holds the pictures as shown and nothing else that varies
real = {i: Image.new('L', (4, 3), i) for i in range(10)}
gen = {v: {i: Image.new('L', (4, 3), base + i) for i in range(10)} for v, base in (('beta2', 100), ('new', 200))}
rng, texts = random.Random(3), [f'secret sentence {i}' for i in range(10)]
items = B.assign(range(10), ['beta2', 'new'], 5, 1, rng)[0]
page, key = B.make_form('0123abcd-1', items, real, gen, texts, rng)
shown = json.loads(re.search(r'ITEMS=(\[.*?\]);', page).group(1))
assert [set(it) for it in shown] == [{'id', 'a', 'b'}] * 10 and [it['id'] for it in shown] == list(key)
assert page.replace(json.dumps(shown), '__ITEMS__').replace('"0123abcd-1"', '__TEST__') == B.PAGE
assert not any(w in B.PAGE for w in ('beta2', 'secret', 'version', 'key'))
for it, (li, version) in zip(shown, items):
    k = key[it['id']]
    level = {s: Image.open(io.BytesIO(base64.b64decode(it[s]))).getpixel((0, 0)) for s in 'ab'}
    assert k['version'] == version and k['text'] == texts[li]
    assert level[k['real']] == li and level['b' if k['real'] == 'a' else 'a'] == gen[version][li].getpixel((0, 0))


# scoring: results per side, old answer files, and several forms of one rater
def run_score(*sheets):
    with tempfile.TemporaryDirectory() as tmp:
        B.OUT = tmp
        os.mkdir(os.path.join(tmp, '0123abcd'))
        for form in (1, 2):
            with open(os.path.join(tmp, '0123abcd', f'key{form}.json'), 'w', encoding='utf-8') as f:
                json.dump({q: {'real': side, 'version': version, 'text': f'sentence {q}'} for q, side, version in (
                    ('q01', 'a', 'new'), ('q02', 'a', 'new'), ('q03', 'b', 'new'), ('q04', 'a', 'beta2'), ('q05', 'b', 'real'))}, f)
        files = []
        for i, sheet in enumerate(sheets):
            files.append(os.path.join(tmp, f'r{i}.json'))
            with open(files[-1], 'w', encoding='utf-8') as f:
                json.dump(sheet, f)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            B.score(files)
        return out.getvalue()


picks = {'q01': 'a', 'q02': 'b', 'q03': 'b', 'q04': 'a', 'q05': 'a'}
new = {q: {'pick': p, 'same': False, 'both': False} for q, p in picks.items()}
old = run_score({'test': '0123abcd-1', 'answers': picks})                             # no rater, plain picks
assert 'file 1, new: 2 of 3 correct' in old
assert 'real line on A: 1 of 2 correct (50%), on B: 1 of 1 correct (100%); picked A in 1 of 3 (33%)' in old
assert 'real line on A: 1 of 1 correct (100%), on B: no pairs' in old
assert 'two real lines: picked A in 1 of 1' in old and 'independen' not in old.lower()
one = run_score({'test': '0123abcd-1', 'rater': 'KL', 'answers': new}, {'test': '0123abcd-2', 'rater': ' kl ', 'answers': new})
assert 'NOT INDEPENDENT: files 1, 2 are from one rater ("kl")' in one
two = run_score({'test': '0123abcd-1', 'rater': 'KL', 'answers': new}, {'test': '0123abcd-2', 'rater': 'MN', 'answers': new})
assert 'independen' not in two.lower() and 'file 2 (rater "MN"), new' in two
mixed = run_score({'test': '0123abcd-1', 'answers': picks}, {'test': '0123abcd-2', 'rater': 'MN', 'answers': new})
assert 'independence unknown: no rater code in file 1;' in mixed and 'NOT INDEPENDENT' not in mixed


# all raters together: the difference, and its chance level when the same people judge the same sentences
def simulate(seed, p_old, p_new, raters=4, n=34):
    rng = random.Random(seed)
    keys, sheets = [], []
    for items in B.assign(range(n), ['beta2', 'new'], 17, raters, rng):
        keys.append({f'q{q:02d}': {'real': side, 'version': v, 'text': str(li)}
                     for q, ((li, v), side) in enumerate(zip(items, B.real_sides(items, rng)), 1)})
    hard = [rng.uniform(-0.4, 0.4) for _ in range(n)]                                 # some sentences are easy for everybody
    for f, key in enumerate(keys, 1):
        answers = {q: {'pick': k['real'] if rng.random() < (p_new if k['version'] == 'new' else p_old) + hard[int(k['text'])]
                       else 'ab'[k['real'] == 'a']} for q, k in key.items()}
        sheets.append(('t', f, answers, key))
    return sheets


res = B.compare(simulate(1, 0.95, 0.35), 1000)
assert res['p'] < 0.01 and res['diff'] < -0.2 and res['interval'][0] < res['diff'] < res['interval'][1] < 0
assert {v: n for v, (_, n) in res['versions'].items()} == {'beta2': 68, 'new': 68} and list(res['versions']) == ['beta2', 'new']
assert res['diff'] == res['versions']['new'][0] / 68 - res['versions']['beta2'][0] / 68
false_alarms = sum(B.compare(simulate(s, 0.6, 0.6), 200)['p'] < 0.05 for s in range(200))
assert false_alarms <= 20, false_alarms                                              # 5 % expected, 10 expected in 200
assert 'all raters together (1, first form of each): beta2 1 of 1 (100%), new 2 of 3 (67%)' in one    # the second form is left out
assert 'all raters together (2, first form of each): beta2 2 of 2 (100%), new 4 of 6 (67%)' in two
assert 'minus' not in two and 'note: 2 of the 4 raters' in two                        # control pairs on the form: totals only

# cached training results are not reused after the handwriting or the code changed
import harness as H  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    fn = os.path.join(tmp, 'sheet.json')
    ids = []
    for content in ('one', 'two', 'one'):
        with open(fn, 'w', encoding='utf-8') as f:
            f.write(content)
        ids.append(H.fingerprint([fn]))
    assert ids[0] == ids[2] != ids[1]
print('blind-test kit: forms and sides balanced, no sentence twice, page gives nothing away, scoring per rater and side, versions compared over all raters - OK')
