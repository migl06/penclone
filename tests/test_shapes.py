"""points_along must give exactly the points of a loop over np.linspace: letter cuts and builds depend on every digit."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from build_glyphs_v2 import BANDS, ink_profile  # noqa: E402
from shapes import raster  # noqa: E402


def loop_raster(strokes, n=14):
    img, P = np.zeros((n, n)), np.concatenate(strokes)
    x0 = P[:, 0].min()
    w = max(P[:, 0].max() - x0, 0.1)
    for s in strokes:
        for a, b in zip(s[:-1], s[1:]) if len(s) > 1 else [(s[0], s[0])]:
            for t in np.linspace(0, 1, max(2, int(np.hypot(*(b - a)) * 80))):
                x, y = a + (b - a) * t
                i, j = int((y + 0.9) / 1.2 * n), int((x - x0) / w * (n - 1))
                if 0 <= i < n and 0 <= j < n:
                    img[i, j] = 1
    return img.ravel()


def loop_profile(strokes):
    y0, y1, bh = BANDS
    n = int(round((y1 - y0) / bh))
    L, R = np.full(n, np.inf), np.full(n, -np.inf)
    for st in strokes:
        pts = [st[0]]
        for a, b in zip(st[:-1], st[1:]):
            k = max(1, int(np.ceil(np.hypot(*(b - a)) / 0.015)))
            pts += [a + (b - a) * t for t in np.linspace(0, 1, k + 1)[1:]]
        for x, y in pts:
            i = int((y - y0) // bh)
            if 0 <= i < n:
                L[i], R[i] = min(L[i], x), max(R[i], x)
    return L, R


def test_shapes_equal_the_point_by_point_loop():
    rng = np.random.default_rng(0)
    for case in range(300):
        strokes = [np.cumsum(rng.normal(0, rng.choice([0.01, 0.05, 0.2]), (int(rng.integers(1, 25)), 2)), 0) - [0, 0.3]
                   for _ in range(rng.integers(1, 4))]
        if case % 10 == 0:
            strokes.append(np.repeat(strokes[0][:1], 3, 0))        # a pen that did not move
        assert np.array_equal(raster(strokes), loop_raster(strokes))
        for new, old in zip(ink_profile(strokes), loop_profile(strokes)):
            assert np.array_equal(new, old)
