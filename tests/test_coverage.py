"""Coverage model (#72) on synthetic glyphs: effective variant count, predicted repeats, grades and `penclone report`.

Run: python tests/test_coverage.py
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import tracemalloc

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import coverage as R  # noqa: E402
import variety as C  # noqa: E402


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

# grades: only what goes beyond the writer's own share of repeats counts
g = lambda repeats, pairs=0: C.grade({'repeats': repeats, 'pairs': pairs}, C.PAGE_LINES)
assert g(1.0) == 'enough' and g(2.0) == 'thin' and g(9.0) == 'too few'
assert g(9.0, 300) == 'enough' and g(12.5, 300) == 'too few'

# the simulated variation is the one of the engine: same constants, and the walk starts at zero with every word
with open(os.path.join(HERE, '..', 'engine', 'shape.js'), encoding='utf-8') as f:
    shape = dict(re.findall(r'(\w+): (-?[\d.]+)', re.search(r'export const SHAPE = \{(.*?)\n\};', f.read(), re.S)[1]))
for js, py in dict(sizeKeep='SIZE_KEEP', sizeSd='SIZE_SD', rotKeep='ROT_KEEP', rotSd='ROT_SD', rotMax='ROT_MAX', sxSd='SX_SD', sySd='SY_SD',
                   rotJitter='ROT_OWN', shearSd='SHEAR_SD').items():
    assert float(shape[js]) == getattr(C, py), js
assert abs(float(shape['sizeMax']) - 1 - C.SIZE_MAX) < 1e-9 and abs(1 - float(shape['sizeMin']) - C.SIZE_MAX) < 1e-9

# the prediction holds for letters that the engine really draws, for copies and for different drawings
shapes = lambda vs: [C.shape_vec([np.asarray(s, float) for s in v['s']]) for v in vs]
own = [zigzag(i) for i in range(100, 130)]
text = ['anna nana an na', 'nun an anna na', 'nana nun anna'] * 5
for vs in ([zigzag(i) for i in range(3)], [zigzag(0), zigzag(0), zigzag(1), zigzag(2)]):
    lib, thr = {'a': vs, 'n': vs, 'u': vs}, C.own_thresholds({'a': own, 'n': own})
    assert set(thr) == {'a', 'n'} and abs(thr['a'] - C.twin_distance(shapes(own))) < 1e-12
    drawn, said = R.drawn_repeats(lib, None, {}, text, thr, range(1, 9)), C.predict(lib, thr, text)
    for ch in thr:
        assert abs(drawn[ch][0] / drawn[ch][1] - said[ch]['repeats'] / said[ch]['pairs']) < 0.08, (ch, drawn[ch], said[ch])
assert C.own_thresholds({'a': own[:C.MIN_CUTS - 1]}) == {}

# a profile of several sheets has hundreds of cuts of a letter: the comparison must stay small (it once took gigabytes)
X = np.random.default_rng(0).random((40, 576))
assert np.allclose(C.distances(X), np.sqrt(((X[:, None] - X[None]) ** 2).sum(2)), atol=1e-6)
tracemalloc.start()
C.distances(np.random.default_rng(0).random((1200, 576)))
assert tracemalloc.get_traced_memory()[1] < 100e6
tracemalloc.stop()

j = C.judge({'a': [zigzag(0)] * 3, 'n': own, 'u': [zigzag(1)], '.': own}, {'a': own, 'n': own, '.': own}, ['anna nun una.'] * 10)
assert j['grades'] == {'enough': ['n'], 'thin': [], 'too few': ['a']} and j['unknown'] == ['u'], j

# penclone report: the alphabet sheet with three equal drawings has too few, the sentence letters have enough
with tempfile.TemporaryDirectory() as home:
    d = os.path.join(home, 'profiles', 'demo')
    os.makedirs(d)

    def write(name, content):
        with open(os.path.join(d, name), 'w', encoding='utf-8') as f:
            json.dump(content, f)
    report = lambda: subprocess.run([sys.executable, os.path.join(HERE, '..', 'tools', 'glyph_report.py'), '--profile', 'demo'], check=True,
                                    capture_output=True, encoding='utf-8', env={**os.environ, 'PENCLONE_HOME': home, 'PYTHONUTF8': '1'}).stdout
    write('profile.json', {'name': 'demo', 'version': 1, 'languages': ['de'], 'sources': []})
    write('glyphs.json', {'e': [zigzag(0)] * 3, 'x': [zigzag(1)]})
    assert 'Variety' not in report()                                    # nothing says how much the writer's letters vary
    write('glyphs-v2.json', {'e': own[:3]})
    assert 'Variety: not judged' in report()
    write('glyphs-v2.json', {'e': [zigzag(i) for i in range(200, 280)]})
    out = report()
    v1, v2 = out[out.index('=== Variety of v1 (auto'):].split('=== Variety of v2 (--glyph-set v2) ===')
    assert re.search(r'too few e  3 variants, worth 2: \d+ look-alike pairs, by hand about \d+', v1), out
    assert re.search(r'enough  e\n', v2.split('===')[0]), out
print('coverage model: copies count once, position pools and deck change the prediction, engine and report agree - OK')
