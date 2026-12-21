"""Synthetic writers with real letter shapes and a known owner for every point of ink (issue #126).

The letters are the public Hershey stroke letters (package Hershey-Fonts, installed for the test only). A writer bends them:
size, slant, letter distance, wobble, letters that run into the next one, and tiny stray strokes. Points are about evenly
spaced, so a share of points is a share of ink. Every style value is an assumption: the styles are meant to be different,
not to match real people.
"""
import numpy as np
from HersheyFonts import HersheyFonts

XH_PT = 9.0
UNIT = XH_PT / 14.0            # Hershey x-height is 14 units, baseline at y = 9
STEP = 0.9                     # pt between two points of a stroke
STRAY = 'stray'

STYLES = {
    'clear':   {'seed': 11, 'gap': 0.32, 'gap_sd': 0.04, 'slant': 0.00, 'wobble': 0.25, 'width': 1.00, 'join': 0.0, 'stray': 0.0},
    'slanted': {'seed': 12, 'gap': 0.28, 'gap_sd': 0.05, 'slant': 0.25, 'wobble': 0.35, 'width': 0.85, 'join': 0.0, 'stray': 0.0},
    'tight':   {'seed': 13, 'gap': 0.12, 'gap_sd': 0.08, 'slant': 0.08, 'wobble': 0.40, 'width': 0.90, 'join': 0.0, 'stray': 0.03},
    'joined':  {'seed': 14, 'gap': 0.25, 'gap_sd': 0.06, 'slant': 0.12, 'wobble': 0.40, 'width': 0.95, 'join': 0.2, 'stray': 0.03},
}

_font = HersheyFonts()
_font.load_default_font('futural')
_dot = lambda x, y: [(x, y), (x + 1, y + 1)]
EXTRA = {
    '·': [_dot(4, 1)],
    '–': [[(2, 0), (18, 0)]],
    '„': [[(4, 8), (3, 12)], [(8, 8), (7, 12)]],
    '“': [[(3, -12), (4, -8)], [(7, -12), (8, -8)]],
    'ß': [[(4, 9), (4, -8), (6, -12), (10, -12), (12, -9), (11, -5), (8, -3), (12, 0), (14, 4), (12, 8), (8, 9)]],
    '€': [[(16, -9), (13, -12), (9, -12), (6, -8), (5, -2), (6, 5), (9, 9), (13, 9), (16, 6)], [(2, -4), (12, -4)], [(2, 1), (11, 1)]],
}


def skeleton(ch):
    """Strokes of one character in Hershey units, left edge at x = 0, baseline at y = 0, y down."""
    if ch in 'äöüÄÖÜ':
        base = skeleton({'ä': 'a', 'ö': 'o', 'ü': 'u', 'Ä': 'A', 'Ö': 'O', 'Ü': 'U'}[ch])
        w = max(p[0] for s in base for p in s)
        y = -20 if ch.islower() else -26
        return base + [_dot(w * 0.25, y), _dot(w * 0.65, y)]
    S = EXTRA.get(ch) or [list(s) for s in _font.strokes_for_text(ch)]
    x0 = min(x for s in S for x, _ in s)
    return [[(x - x0, y - 9) for x, y in s] for s in S]


def resample(P, step=STEP):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(P, axis=0).T))]
    t = np.linspace(0, d[-1], max(2, int(round(d[-1] / step)) + 1))
    return np.stack([np.interp(t, d, P[:, 0]), np.interp(t, d, P[:, 1])], 1)


class Writer:
    def __init__(self, style, seed_offset=0):
        self.k = STYLES[style]
        self.rng = np.random.default_rng(self.k['seed'] + 1000 * seed_offset)

    def letter(self, ch):
        """One written character: strokes in pt, left edge near x = 0, baseline y = 0."""
        r, k = self.rng, self.k
        sx, sy = k['width'] * r.normal(1, 0.05), r.normal(1, 0.04)
        slant = k['slant'] + r.normal(0, 0.03)
        fx, fy, a, b = r.uniform(0.2, 0.5), r.uniform(0.2, 0.5), *r.uniform(0, 6.3, 2)
        out = []
        for s in skeleton(ch):
            P = resample(np.array(s, float) * UNIT * [sx, sy])
            x, y = P.T
            P = np.stack([x - slant * y + k['wobble'] * np.sin(fy * y + a), y + k['wobble'] * np.sin(fx * x + b)], 1)
            out.append(P + r.normal(0, 0.03, P.shape))
        x0 = min(s[:, 0].min() for s in out)
        return [s - [x0, 0] for s in out]

    def templates(self, chars, n=3):
        """A separate small glyph library of the same writer (em units, like sample sheet v1)."""
        return {c: [{'s': [(s * 0.42 / XH_PT).tolist() for s in self.letter(c)]} for _ in range(n)] for c in sorted(chars)}

    def write(self, manifest):
        """Returns (strokes per page, owner of every point {(x, y): (line, word, index in the word) or STRAY})."""
        r, k = self.rng, self.k
        pages, owner = {}, {}
        for li, ln in enumerate(manifest['lines']):
            x, base = ln['x0'], ln['baseline'] - 1.5 + r.normal(0, 0.4)
            tilt = r.normal(0, 0.003)
            for wi, word in enumerate(ln['text'].split()):
                prev, right = None, x
                for ci, ch in enumerate(word):
                    at = np.array([right + (max(0.02, r.normal(k['gap'], k['gap_sd'])) * XH_PT if ci else 0), 0.0])
                    S = [s + at + np.stack([0 * s[:, 0], base + tilt * (s[:, 0] + at[0])], 1) for s in self.letter(ch)]
                    right = max(s[:, 0].max() for s in S)
                    for s in S:
                        owner.update({tuple(p): (li, wi, ci) for p in s})
                    here = pages.setdefault(ln['page'], [])
                    if prev is not None and ch.islower() and word[ci - 1].islower() and r.random() < k['join']:
                        # the pen stays down: the last stroke of the previous letter runs on into the first of this one
                        here[prev] = np.vstack([here[prev], S[0]])
                        here.extend(S[1:])
                        prev = len(here) - 1 if len(S) > 1 else prev
                    else:
                        here.extend(S)
                        prev = len(here) - 1
                    if r.random() < k['stray']:
                        p = np.array([right + r.uniform(-1, 1), base - r.uniform(0, 0.5) * XH_PT])
                        s = np.stack([p, p + r.uniform(0.2, 0.8, 2)])
                        owner.update({tuple(q): STRAY for q in s})
                        here.insert(max(0, prev), s)
                        prev += 1
                x = right + r.normal(1.15, 0.12) * XH_PT
        return pages, owner
