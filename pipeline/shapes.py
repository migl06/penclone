"""Small shape helpers shared by the sample sheet v2 modules."""
import numpy as np


def points_along(a, b, num):
    """num[k] >= 2 points from a[k] to b[k] for every segment k, one after the other; the same numbers as a + (b - a) * np.linspace(0, 1,
    num[k]) per segment, without the loop that made it the slowest step of a build. Returns (points, first index of every segment)."""
    first = np.concatenate([[0], np.cumsum(num)[:-1]])
    seg = np.repeat(np.arange(len(num)), num)
    t = (np.arange(len(seg)) - first[seg]) * (1.0 / (num - 1))[seg]
    t[first + num - 1] = 1.0
    return a[seg] + (b - a)[seg] * t[:, None], first


def raster(strokes, n=14):
    """Small ink raster of a glyph (x over its own width, y from -0.9 to 0.3 em); used to compare shapes."""
    img = np.zeros((n, n))
    P = np.concatenate(strokes)
    x0 = P[:, 0].min()
    w = max(P[:, 0].max() - x0, 0.1)
    a = np.concatenate([s[:-1] if len(s) > 1 else s for s in strokes])
    b = np.concatenate([s[1:] if len(s) > 1 else s for s in strokes])
    pts, _ = points_along(a, b, np.maximum(2, (np.hypot(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]) * 80).astype(int)))
    i = ((pts[:, 1] + 0.9) / 1.2 * n).astype(int)
    j = ((pts[:, 0] - x0) / w * (n - 1)).astype(int)
    k = (0 <= i) & (i < n) & (0 <= j) & (j < n)
    img[i[k], j[k]] = 1
    return img.ravel()


def width(strokes):
    P = np.concatenate(strokes)
    return float(P[:, 0].max() - P[:, 0].min())
