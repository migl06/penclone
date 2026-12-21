"""Slow changes along a line and down a page (#70): planted trends are recovered, and nothing is found where nothing is planted.

Run: python tests/test_page_drift.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import page_drift as P  # noqa: E402

WORDS = ['nun', 'mund', 'im', 'nudel', 'den', 'und', 'linde', 'mild', 'neu', 'ei']


def forms(seed, page_size=0.0, page_slant=0.0, line_width=0.0, n_forms=6, n_lines=8):
    """Zig-zag words. page_size: relative growth down the page; page_slant: degrees; line_width: relative change along a line."""
    rng, out = np.random.default_rng(seed), []
    for _ in range(n_forms):
        form = []
        for li in range(n_lines):
            t, x, strokes, text = li / (n_lines - 1), 0.0, [], list(rng.choice(WORDS, 8))
            for wi, w in enumerate(text):
                k = 1 + page_size * t + rng.normal(0, 0.04)
                lean = np.tan(np.radians(10 + page_slant * t + rng.normal(0, 1.5)))
                wide = 1 + line_width * wi / 7 + rng.normal(0, 0.04)
                for _c in w:
                    h, d = 10 * k, 6 * wide
                    strokes.append(np.array([[x, 0], [x + h * lean, -h], [x + d * 0.6 + h * lean, -h], [x + d * 0.6, 0]]) + [0, 50.0 * li])
                    x += d + 1.5
                x += 12 + rng.normal(0, 1)
            form.append((strokes, ' '.join(text)))
        out.append(form)
    return out


def run(**kw):
    rows = [P.rows_of(forms(s, **kw)) for s in range(12)]
    assert all(len(r) > 300 for r in rows), [len(r) for r in rows]
    w = P.expectations(rows)
    return P.summarise([P.writer_changes(r, w) for r in rows])


def main():
    still = run()
    for where in ('line', 'page'):
        for m, r in still[where].items():
            assert not r['go'] and abs(r['in_sd']) < 0.35, (where, m, r)
    # the measured size is the middle half of the ink, about two thirds of the letter height: 0.2 x 2/3
    grow = run(page_size=0.2)['page']['size']
    assert grow['go'] and 0.08 < grow['change'] < 0.2, grow
    lean = run(page_slant=8)['page']['slant']
    assert lean['go'] and abs(lean['change'] - 8) < 1.5, lean
    squeeze = run(line_width=-0.25)['line']['width']
    assert squeeze['go'] and -0.35 < squeeze['change'] < -0.15, squeeze
    small = run(page_slant=0.6)['page']['slant']                                # real, but far below the spread of the words
    assert not small['go'], small
    print('page drift: planted size, slant and squeeze recovered; no false alarms - OK', grow['change'], lean['change'], squeeze['change'])


if __name__ == '__main__':
    main()
