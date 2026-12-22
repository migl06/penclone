"""Line habits without a transcript (#94): planted values are recovered, pages that cannot be used are skipped with a reason.

Run: python tests/test_line_habits.py       (CI runs it with tests/test_measure_layout.py)
Synthetic letters only. Tolerances: 5 % for lengths, 1 degree for the slant, 0.15 degrees for the slope, 0.03 x-heights for the drift.
"""
import json
import os
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'research'), os.path.join(HERE, '..', 'pipeline')]
import line_habits as L  # noqa: E402

PLANTED = {'xh': 8.0, 'pitch': 26.0, 'slant': 12.0, 'slope': 0.8, 'drift': 0.1, 'word': 1.5, 'letter': 0.3}


def written(seed, n_lines=14, rules=False, xh=8.0, pitch=26.0, slant=12.0, slope=0.8, drift=0.1, word=1.5, letter=0.3):
    """One page of print-like words: small letters, some with an ascender, a few descenders and dots. Lengths in x-heights but xh, pitch (pt)."""
    rng, strokes = np.random.default_rng(seed), []
    lean, up = np.tan(np.radians(slant)), np.tan(np.radians(slope))
    for k in range(n_lines):
        x, y0 = 60.0, 80.0 + pitch * k
        if rules:
            strokes.append(np.array([[40.0, y0], [560.0, y0]]))
        while x < 480:
            for _ in range(rng.integers(2, 9)):
                top, low = (1.8, 0) if rng.random() < 0.2 else (1.0, 0.6 if rng.random() < 0.08 else 0)
                y = y0 - up * (x - 60) + rng.normal(0, drift) * xh
                w = rng.normal(0.65, 0.04) * xh
                # down, up and down again, as in an n; the lean moves the top to the right, the feet stay
                z = np.array([[0, -top], [0, 0], [0, -1], [w, -1], [w, low]]) * [1, xh]
                z[:, 0] -= z[:, 1] * lean
                z -= [z[:, 0].min(), 0]
                strokes.append(z + [x, y])
                if low == 0 and top == 1 and rng.random() < 0.15:
                    strokes.append(np.array([[0, 0], [0.5, 0.5]]) + [x + w / 2 + 0.3 * xh, y - 1.6 * xh])
                x += np.ptp(z[:, 0]) + max(rng.normal(letter, 0.05), 0.05) * xh
            x += (max(rng.normal(word, 0.15), 0.8) - letter) * xh
    return strokes


def picture(strokes, light=235, dark=40, noise=2.0):
    k = 150 / 72
    im = Image.new('L', (1240, 1754), light)
    d = ImageDraw.Draw(im)
    for s in strokes:
        d.line([tuple(p * k) for p in s], fill=dark, width=3)
    return Image.fromarray(np.clip(np.asarray(im, float) + np.random.default_rng(0).normal(0, noise, (1754, 1240)), 0, 255).astype(np.uint8))


def drawing():
    t = np.linspace(0, 40, 600)
    return [np.stack([300 + 5 * t * np.cos(t + k), 400 + 6 * t * np.sin(t + k)], 1) for k in range(4)] + [np.array([[100, 700], [250, 500], [400, 700], [100, 700.0]])]


def close(name, got, want, tolerance):
    assert got is not None and abs(got - want) <= tolerance, f'{name}: {got}, planted {want} +- {tolerance}'


def check(values, xh, want=PLANTED, loose=1.0):
    v = {m: x[0] for m, x in L.middle(values).items()}
    close('x-height', xh, want['xh'], 0.05 * want['xh'] * loose)
    close('pitch', v['pitch'], want['pitch'] / want['xh'], 0.05 * want['pitch'] / want['xh'] * loose)
    close('slant', v['slant'], want['slant'], 1.0 * loose)
    close('slope', v['slope'], want['slope'], 0.15 * loose)
    close('drift', v['drift'], want['drift'], 0.03 * loose)
    close('word gap', v['word_gap'], want['word'], 0.05 * want['word'] * loose)
    return v


def test_planted_values():
    for want in (PLANTED, {'xh': 5.5, 'pitch': 24.0, 'slant': -6.0, 'slope': -0.5, 'drift': 0.05, 'word': 2.2, 'letter': 0.45}):
        got = L.source({p: (written(p, **want), None, None) for p in (1, 2)})
        assert [r['skipped_because'] for r in got['pages']] == [None, None] and sum(r['lines'] for r in got['pages']) >= 26, got['pages']
        v = check(got['values'], got['pages'][0]['x_height'], want)
        close('letter gap', v['letter_gap'], want['letter'], 0.05 * want['letter'] + 0.02)
        assert got['pages'][0]['pitch_in_rules'] is None                       # no ruling: only the values relative to it are missing


def test_ruled_paper():
    row = L.source({1: (written(3, rules=True, slope=0), None, None)})['pages'][0]
    close('pitch in rules', row['pitch_in_rules'], 1, 0.02)
    close('height above the rule', row['above_rule'], 0, 0.05)


def test_unusable_pages_are_reported():
    ruled = written(4, rules=True, slope=0)
    with tempfile.TemporaryDirectory() as d:
        names = {n: os.path.join(d, n + '.png') for n in ('photo', 'dark', 'pale')}
        picture(ruled).save(names['photo'], dpi=(150, 150))
        picture(ruled, light=70, dark=15).save(names['dark'], dpi=(150, 150))
        picture(ruled, light=235, dark=215).save(names['pale'], dpi=(150, 150))
        capture = os.path.join(d, 'notes.json')
        with open(capture, 'w', encoding='utf-8') as f:
            json.dump({'format': 'penclone-capture', 'pages': {
                '1': [s.tolist() for s in written(5)], '2': [s.tolist() for s in drawing()], '3': [],
                '4': [s.tolist() for s in written(6, n_lines=5) + drawing()]}}, f)
        photo, dark, pale, notes = (L.source(L.read(fn)) for fn in (*names.values(), capture))
    assert dark['pages'][0]['skipped_because'] == 'too dark' and dark['layout'] is None, dark['pages']
    assert pale['pages'][0]['skipped_because'] == 'too little contrast', pale['pages']
    assert [r['skipped_because'] for r in notes['pages']] == [None, 'too few lines of writing', 'no writing', 'mostly drawing'], notes['pages']
    assert photo['pages'][0]['skipped_because'] is None, photo['pages']
    check(photo['values'], photo['pages'][0]['x_height'], {**PLANTED, 'slope': 0}, loose=2)      # pixels and thinning: twice the tolerance
    close('pitch in rules of a photo', photo['pages'][0]['pitch_in_rules'], 1, 0.02)


def test_comparison():
    pages = lambda first, **kw: L.source({p: (written(p, **{**PLANTED, **kw}), None, None) for p in range(first, first + 8)})['values']
    a, same, other = pages(10), pages(20), pages(30, slant=18.0, word=2.1)
    got = L.compare(a, same)
    assert not any(r['verdict'] == 'differ' for r in got.values()) and got['drift']['verdict'] == 'agree', got
    got = L.compare(a, other)
    assert got['slant']['verdict'] == got['word_gap']['verdict'] == 'differ', got
    assert L.compare(a[:5], same)['slant']['verdict'] == 'open'                # too few lines for an answer


if __name__ == '__main__':
    for name, test in list(globals().items()):
        if name.startswith('test_'):
            test()
            print(name, 'OK')
