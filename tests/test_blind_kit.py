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
import blind_power as P  # noqa: E402
import blind_test as B  # noqa: E402

forms = B.assign(range(34), ['beta2', 'new'], 20, 2, random.Random(1))
for items in forms:
    assert len(items) == 34 and len({s for s, _ in items}) == 34                      # no sentence twice on a form
    assert collections.Counter(v for _, v in items) == {'beta2': 17, 'new': 17}
a, b = (dict(f) for f in forms)
assert a.keys() == b.keys() and all(a[s] != b[s] for s in a)                          # the second form swaps the versions
assert len(B.assign(range(100), ['x', 'y', 'real'], 20, 3, random.Random(1))[0]) == 60

# short forms share out the sentences: all come up before one repeats, and a repeated sentence changes the version
for n, versions, k, count in ((34, ['beta2', 'new'], 6, 14), (35, ['beta2', 'new'], 6, 9), (34, ['x', 'y', 'real'], 6, 7), (8, ['x', 'y'], 6, 4)):
    for seed in range(50):
        short, size = B.assign(range(n), versions, k, count, random.Random(seed), spread=True), min(k, n // len(versions)) * len(versions)
        usable, seen = n // len(versions) * len(versions), {}
        for f, items in enumerate(short, 1):
            assert len(items) == size == len({s for s, _ in items})                   # no sentence twice on a form
            assert set(collections.Counter(v for _, v in items).values()) == {size // len(versions)}
            for s, v in items:
                seen.setdefault(s, []).append(v)
            assert len(seen) == min(usable, f * size)                                 # as many different sentences as possible
        assert max(map(len, seen.values())) - min(map(len, seen.values())) <= 1
        assert all(len(set(vs[i:i + len(versions)])) == len(vs[i:i + len(versions)]) for vs in seen.values() for i in range(len(vs)))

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
def simulate(seed, p_old, p_new, raters=4, pairs=17, short=False):
    return P.simulate(seed, p_old, p_new, raters, pairs, short, spread=0.4)


res = B.compare(simulate(1, 0.95, 0.35), 1000)
assert res['p'] < 0.01 and res['diff'] < -0.2 and res['interval'][0] < res['diff'] < res['interval'][1] < 0
assert {v: n for v, (_, n) in res['versions'].items()} == {'beta2': 68, 'new': 68} and list(res['versions']) == ['beta2', 'new']
assert res['diff'] == res['versions']['new'][0] / 68 - res['versions']['beta2'][0] / 68
false_alarms = sum(B.compare(simulate(s, 0.6, 0.6), 200)['p'] < 0.05 for s in range(200))
assert false_alarms <= 20, false_alarms                                              # 5 % expected, 10 expected in 200

# the same for short forms, where the raters judge different sentences
res = B.compare(simulate(1, 0.95, 0.35, 8, 6, True), 1000)
assert res['p'] < 0.01 and res['diff'] < -0.2 and res['interval'][0] < res['diff'] < res['interval'][1] < 0
assert {v: n for v, (_, n) in res['versions'].items()} == {'beta2': 48, 'new': 48}
false_alarms = sum(B.compare(simulate(s, 0.6, 0.6, 8, 6, True), 200)['p'] < 0.05 for s in range(200))
assert false_alarms <= 20, false_alarms
# by hand: two raters without a common sentence. Only the two sentences of one form can swap their versions, so the four possible
# draws give -100, 0, 0 and +100 points, and p is 1/2
hand = [('t', f, {'q01': 'a', 'q02': 'b'}, {'q01': {'real': 'a', 'version': 'beta2', 'text': f'{f} one'},
                                           'q02': {'real': 'a', 'version': 'new', 'text': f'{f} two'}}) for f in (1, 2)]
res = B.compare(hand, 4000)
assert res['diff'] == -1 and abs(res['p'] - 0.5) < 0.04, res

assert 'all raters together (1, first form of each): beta2 1 of 1 (100%), new 2 of 3 (67%)' in one    # the second form is left out
assert 'all raters together (2, first form of each): beta2 2 of 2 (100%), new 4 of 6 (67%)' in two
assert 'minus' not in two and 'note: 2 of the 4 raters' in two                        # control pairs on the form: totals only


# from the command to the score, with a made-up writer: 12 pairs, all sentences used, and the files can be scored
class FakeWriter:
    def __init__(self, profile):
        self.pages, self.man = None, {'lines': [{'text': f'sentence {i}'} for i in range(34)]}

    def train(self, f):
        return {'xh_pt': 1}

    def fold(self, f):
        return None, range(f, 34, 2)


saved = B.H.Writer, B.lines_of, B.draw_line, B.generated_lines, B.OUT
with tempfile.TemporaryDirectory() as tmp:
    B.H.Writer, B.OUT = FakeWriter, tmp
    B.lines_of = lambda pages, man: dict.fromkeys(range(34))
    B.draw_line = lambda strokes, xh: Image.new('L', (4, 3), 0)
    B.generated_lines = lambda W, cid, seed: {i: Image.new('L', (4, 3), 255) for i in range(34)}
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        B.build('nobody', ['beta2', 'new'], B.SHORT_PAIRS, 4, spread=True)
    assert out.getvalue().count('12 pairs, 6 per version') == 4 and '34 different sentences on 4 form(s)' in out.getvalue()
    test, files = os.listdir(tmp)[0], []
    for f in (1, 2, 3, 4):
        with open(os.path.join(tmp, test, f'key{f}.json'), encoding='utf-8') as fh:
            key = json.load(fh)
        files.append(os.path.join(tmp, f'answers{f}.json'))
        with open(files[-1], 'w', encoding='utf-8') as fh:                            # finds the real line against beta2 only
            json.dump({'test': f'{test}-{f}', 'rater': f'R{f}', 'answers': {
                q: {'pick': k['real'] if k['version'] == 'beta2' else 'ab'[k['real'] == 'a']} for q, k in key.items()}}, fh)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        B.score(files)
    assert 'beta2 24 of 24 (100%), new 0 of 24 (0%)' in out.getvalue() and 'new minus beta2: -100 points' in out.getvalue()
B.H.Writer, B.lines_of, B.draw_line, B.generated_lines, B.OUT = saved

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
