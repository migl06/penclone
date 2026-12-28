"""Choosing extra sentences (#91): the same writing time for all, no look at unwritten ink, planted cases with a known winner.

Run: python tests/test_sample_choice.py
"""
import json
import os
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
PATHS = [HERE, os.path.join(ROOT, 'research'), os.path.join(ROOT, 'pipeline')]
sys.path[:0] = PATHS
import guided_sheet as G  # noqa: E402
import sample_choice as S  # noqa: E402
import test_sheet_v2 as hand  # noqa: E402
from sentences_de import MORE, POOL, select  # noqa: E402

PLAIN = ['das nasse land ist sein', 'eine rasse ist da', 'dein teil ist an der seite', 'es sind rote trauben da', 'er las das alte blatt',
         'der stein ist nass', 'die ernte ist bald da', 'an der see ist es laut', 'ein esel trat ins tal', 'diese birne ist reif']
RARE = ['zwei wachsame yaks', 'ganz kurz fix gewogen', 'quarz und wachs', 'vom zug gequetscht']


def writer(texts, seed=0):
    """The synthetic hand of test_sheet_v2, one line per text, baseline at 0."""
    hand.rng = np.random.default_rng(seed)
    ink = []
    for t in texts:
        x, strokes = 0.0, []
        for word in t.split():
            for ch in word:
                s, w = hand.glyph(ch, x, 0.0)
                strokes += s; x += w + 1.8
            x += 8
        ink.append(strokes)
    return {'id': 'synthetic', 'lang': 'de', 'texts': list(texts), 'ink': ink, 'session': list(range(len(texts))), 'seconds': None}


def known(texts, **more):
    """A profile that has plenty of every character and has seen the pairs of its texts often."""
    chars = {c for t in texts for c in t if c != ' '}
    k = {'texts': texts, 'cuts': {c: 40 for c in chars}, 'lines': {(c, p): 30 for c in chars for p in ('initial', 'medial', 'final', 'single')},
         'effective': {c: 40 for c in chars}, 'worth': {}, 'joins': {p: [0, 40] for t in texts for p in S.letter_pairs(t)}, 'join_rate': 0.0}
    return {**k, **more}


def equal_time():
    texts, budget = select(lines=34)[0], S.BUDGET * G.CHARS_PER_MINUTE
    picked = S.choices(known(PLAIN), texts, 'de')
    assert set(picked) == {f'random {d}' for d in range(S.DRAWS)} | {'coverage', *S.COMPARED}
    for name, chosen in picked.items():
        n = sum(len(texts[i]) for i in chosen)
        assert budget - S.TOLERANCE <= n <= budget and len(set(chosen)) == len(chosen), (name, n)
    assert S.fill([2, 0, 1], ['aaaa', 'bbbbb', 'c' * 7], 12, 0) == [2, 1], 'a text that spoils the budget is passed over'
    assert S.fill([0, 1, 2], ['aaaa', 'bbbbb', 'c' * 7], 11, 0) == [0, 2]
    assert S.fill([0, 1], ['aaaa', 'bbbbb'], 5, 1) == [0]
    for bad in (3, 7, 30):
        try:
            S.fill([0, 1], ['aaaa', 'bbbbb'], bad, 0)
        except ValueError:
            continue
        raise AssertionError('an impossible budget must fail')
    print('equal writing time for every strategy and draw - OK')


def deterministic():
    code = ('import sys, json; sys.path[:0] = sys.argv[1:]; import test_sample_choice as T, sample_choice as S; '
            'print(json.dumps(S.choices(S.knowledge(S.profile(T.writer(T.PLAIN), range(10))), T.select(lines=34)[0], "de")))')
    runs = [subprocess.run([sys.executable, '-c', code, *PATHS], check=True, capture_output=True, text=True, encoding='utf-8',
                           env={**os.environ, 'PYTHONHASHSEED': h, 'PYTHONUTF8': '1'}).stdout for h in ('1', '2')]
    assert runs[0] == runs[1] and len(json.loads(runs[0])) == S.DRAWS + 1 + len(S.COMPARED)
    assert S.random_order(PLAIN, 0) != S.random_order(PLAIN, 1)
    print('selection is deterministic - OK')


def rule_of_the_guided_sheet():
    pool = list(dict.fromkeys(POOL + MORE))
    k = known(PLAIN, cuts={c: 2 for t in PLAIN for c in t if c != ' '})
    want = G.choose(k['cuts'], (), PLAIN)
    before = G.SETS, G.FREQUENT, G.COMMON
    got = [pool[i] for i in S.coverage_order(k, pool, 'de')[:len(want)]]
    assert len(want) > 5 and got[:-1] == want[:-1], 'the last one depends on what still fits into the 15 minutes'
    assert (G.SETS, G.FREQUENT, G.COMMON) == before
    print('coverage takes the sentences that the guided sheet takes - OK')


class Stop(Exception):
    pass


def no_leak():
    """The strategies get the same input when all ink but that of the base lines and all held-out texts are gone."""
    seen = []

    def spy(*args):
        seen.append(repr(args))
        raise Stop
    texts = (PLAIN + RARE) * 2
    full, other = writer(texts), writer(texts, seed=5)
    test, base, pool = S.split(full, 0)
    assert sorted(test + base + pool) == list(range(len(texts)))
    bare = {**full, 'texts': [None if i in test else t for i, t in enumerate(texts)], 'ink': [s if i in base else None for i, s in enumerate(full['ink'])]}
    changed = {**full, 'ink': [other['ink'][i] if i in base else s for i, s in enumerate(full['ink'])]}
    real, S.choices = S.choices, spy
    try:
        for w in (full, bare, changed):
            try:
                S.run_split(w, None, 0)
            except Stop:
                pass
    finally:
        S.choices = real
    assert len(seen) == 3 and seen[0] == seen[1], 'unwritten ink or a held-out text reaches the selection'
    pages, man = S.sheet(full, base)
    assert len(pages) == len(man['lines']) == len(base) and [ln['text'] for ln in man['lines']] == [texts[i] for i in base]
    k = S.knowledge(S.profile(full, base))
    assert 'array' not in repr(k) and all(isinstance(v, int) for v in k['cuts'].values()), 'knowledge holds counts, no strokes'
    print('no candidate ink, held-out ink or held-out text reaches a strategy - OK')


def missing_letters():
    """Only four of twenty candidate lines hold the letters that the base lacks: coverage must beat every random draw."""
    order = {0: RARE + PLAIN[:4], 1: PLAIN[:8], 2: PLAIN + [RARE[0], RARE[1]], 3: PLAIN[::-1] + [RARE[2], RARE[3]]}
    texts, session = zip(*[(t, g) for g, ts in order.items() for t in ts])
    w = {**writer(texts), 'session': list(session)}
    old, S.BUDGET = S.BUDGET, 2
    try:
        res = S.run_split(w, S.profile(w, range(len(texts))), 0, draws=4)
    finally:
        S.BUDGET = old
    rand = [res[f'random {d}'] for d in range(4)]
    for m in ('error', 'missing'):
        assert res['coverage'][m] < min(x[m] for x in rand), ('coverage looks for exactly this', m, res)
        assert res['uncertainty'][m] < np.mean([x[m] for x in rand]), ('one of three aims of uncertainty', m, res)
        assert res['all'][m] <= res['coverage'][m] < res['base'][m]
    assert all(np.isfinite(res[c]['defects']) for c in res if c not in ('random 2', 'random 3')), res
    print('missing letters: error of coverage %.2f, uncertainty %.2f, random draws %.2f to %.2f - OK'
          % (res['coverage']['error'], res['uncertainty']['error'], *(f(x['error'] for x in rand) for f in (min, max))))


def unseen_pairs():
    """Every character is there in plenty, but some letter pairs were never seen: only the uncertainty rule can know."""
    base = ['abcdefgh ' * 3]
    old, new = ['abcdefgh abcdefgh'] * 12, ['ahbgcfde ' + x for x in ('hgfedcba', 'gahcebfd', 'dbhfacge')]
    texts, hidden = old[:6] + new + old[6:], {6, 7, 8}
    k, budget = known(base), 3 * 17
    got = {name: hidden & set(S.fill(order, texts, budget)) for name, order in
           {'coverage': S.coverage_order(k, texts, 'de'), 'uncertainty': S.uncertainty_order(k, texts),
            **{d: S.random_order(texts, d) for d in range(20)}}.items()}
    assert got['uncertainty'] == hidden, got
    assert not got['coverage'] and np.mean([len(got[d]) for d in range(20)]) < 1.5
    assert abs(S.interval_width(5, 10) - 0.5268) < 1e-3 and S.interval_width(0, 0) == 1 and S.interval_width(0, 50) < S.interval_width(0, 5)
    print('unseen letter pairs: uncertainty takes all of them, coverage none - OK')


def rows(gain, noise, seed=0, n=32, joins=0.0):
    rng, out = np.random.default_rng(seed), []
    for _ in range(n):
        base = 0.7 + rng.normal(0, 0.03)
        cell = lambda e, j=0.0: {'error': e, **{m: 0.1 + rng.normal(0, 0.002) + (j if m == 'joins' else 0) for m in S.SECONDARY}}
        out.append({'base': cell(base), 'random': cell(base - 0.05), 'coverage': cell(base - 0.05 * (1 + gain) + rng.normal(0, noise), joins),
                    **{c: cell(base - 0.05 + rng.normal(0, 0.003)) for c in S.COMPARED}})
    return out


def rule():
    says = lambda *a, **k: S.compare(rows(*a, **k))['coverage - random']
    assert says(0.3, 0.005)['decision'] == 'adopt' and abs(says(0.3, 0.005)['relative_gain'] - 0.3) < 0.06
    assert says(0.0, 0.003)['decision'] == 'drop', 'no gain, measured well'
    assert says(0.05, 0.001)['decision'] == 'drop', 'a certain gain that is too small'
    assert says(0.1, 0.06)['decision'] == 'open', 'too much noise to say'
    assert says(-0.3, 0.005)['decision'] == 'drop'
    assert says(0.3, 0.005, joins=0.02)['decision'] != 'adopt', 'a secondary measure got worse'
    assert S.compare(rows(0.3, 0.005)) == S.compare(rows(0.3, 0.005))
    assert np.allclose(S.holm(np.array([0.01, 0.04, 0.03])), [0.03, 0.06, 0.06])
    same = [{c: r['random'] if c != 'base' else r['base'] for c in r} for r in rows(0, 0)]
    assert {q['decision'] for q in S.compare(same).values()} == {'drop'}, 'equal selections cannot win'
    print('decision rule: planted gain, no gain, small gain, noise and harm - OK')


SELECTION = (equal_time, deterministic, rule_of_the_guided_sheet, no_leak)
PLANTED = (missing_letters, unseen_pairs, rule)

if __name__ == '__main__':
    for check in SELECTION + PLANTED:
        check()
