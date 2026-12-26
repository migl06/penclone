"""What can the blind test show? Simulated raters, no handwriting and no profile needed (about a minute with 6 processes).

    python3 research/blind_power.py [--form both|full|short] [--raters 4,8,14] [--pairs 6] [--runs 400] [--jobs 6]

Every run draws the forms with blind_test.assign and scores them with blind_test.compare, one form per rater, for the full form (17
pairs per version, the same 34 sentences for everybody) and the short one (--pairs per version, sentences shared out). A rater
finds the real line with the chance of the version, shifted per sentence by up to 15 points either way, the same for all raters.
That spread is an assumption, and so is that raters do not differ from each other. "shown" is p < 0.05 with the new version found
less often. In the case without a difference it should stay near 2.5 %, and "any p < 0.05" near 5 %.
"""
import argparse
import os
import random
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import blind_test as B  # noqa: E402

CASES = {'74 % -> 62 %': (0.74, 0.62), '85 % -> 60 %': (0.85, 0.60), 'no difference (68 %)': (0.68, 0.68)}
SENTENCES, SPREAD = 34, 0.15


def simulate(seed, p_old, p_new, raters, pairs, short, spread=SPREAD, n=SENTENCES):
    """One test with made-up answers, as compare() takes it: [(test, form, answers, key)]."""
    rng = random.Random(seed)
    ease = [rng.uniform(-spread, spread) for _ in range(n)]                           # some sentences are easy for everybody
    sheets = []
    for f, items in enumerate(B.assign(range(n), ['beta2', 'new'], pairs, raters, rng, short), 1):
        key = {f'q{q:02d}': {'real': side, 'version': v, 'text': str(s)}
               for q, ((s, v), side) in enumerate(zip(items, B.real_sides(items, rng)), 1)}
        answers = {}
        for q, k in key.items():
            found = rng.random() < (p_new if k['version'] == 'new' else p_old) + ease[int(k['text'])]
            answers[q] = {'pick': k['real'] if found else 'ab'[k['real'] == 'a']}
        sheets.append(('t', f, answers, key))
    return sheets


def one_run(job):
    seed, case, raters, pairs, short, rounds = job
    res = B.compare(simulate(seed, *CASES[case], raters, pairs, short), rounds)
    return res['diff'], res['p']


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--form', choices=('both', 'full', 'short'), default='both')
    ap.add_argument('--raters', default='4,8,14')
    ap.add_argument('--pairs', type=int, default=B.SHORT_PAIRS, help='pairs per version on the short form')
    ap.add_argument('--runs', type=int, default=400, help='simulated tests per case')
    ap.add_argument('--rounds', type=int, default=400, help='draws per p value')
    ap.add_argument('--jobs', type=int, default=6)
    a = ap.parse_args()
    with Pool(a.jobs) as pool:
        for name, pairs, short in (('full', SENTENCES // 2, False), ('short', a.pairs, True)):
            if a.form not in ('both', name):
                continue
            for raters in map(int, a.raters.split(',')):
                seen = len({k['text'] for *_, key in simulate(0, 0.5, 0.5, raters, pairs, short) for k in key.values()})
                print(f'{name} form, {2 * pairs} pairs, {raters} raters, {seen} different sentences')
                for case in CASES:
                    res = pool.map(one_run, [(s, case, raters, pairs, short, a.rounds) for s in range(a.runs)], 8)
                    shown, any_p, lower = (sum(x) / a.runs for x in zip(*((d < 0 and p < 0.05, p < 0.05, d < 0) for d, p in res)))
                    print(f'    {case:22s} shown {shown:4.0%}, any p < 0.05 {any_p:4.0%}, new version lower {lower:4.0%}', flush=True)


if __name__ == '__main__':
    main()
