"""One real print writer for the demo, from UJI Pen Characters (Version 2).

Llorens et al. (2008), https://doi.org/10.24432/C5FG8S, CC BY 4.0: isolated characters, pen strokes, 60 writers, two samples
of each character. The boxes have no baseline, so each character is put on the line by its kind (x-height, descender, mark).
ä and ö are a and o with the writer's dots of ü; characters the data set lacks come from the synthetic writer.
"""
import hashlib
import io
import os
import urllib.request
import zipfile

import numpy as np
from writers import XH_PT, Writer, resample

URL = 'https://archive.ics.uci.edu/static/public/177/uji+pen+characters+version+2.zip'
CACHE = os.path.join(os.path.expanduser('~'), '.cache', 'penclone-demo', 'ujipenchars2.zip')
SMALL = 'acemnorsuvwxz'
# top of a mark above the baseline, in x-heights
MARKS = {"'": 1.55, '"': 1.55, '-': 0.55, '(': 1.5, ')': 1.5, ':': 0.8, ';': 0.8, ',': 0.18}


def load(writer):
    """{character: [sample, ...]} of one writer, such as 'UJI_W01'; a sample is a list of strokes."""
    if not os.path.isfile(CACHE):
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as r:
            data = r.read()
        with open(CACHE, 'wb') as f:
            f.write(data)
    with zipfile.ZipFile(CACHE) as z:
        lines = io.TextIOWrapper(z.open('ujipenchars2.txt'), encoding='utf-8')
        found, strokes = {}, None
        for line in lines:
            part = line.split()
            if part[:1] == ['WORD']:
                strokes = None
                if part[2].split('_', 1)[1].rsplit('-', 1)[0] == writer:
                    strokes = []
                    found.setdefault(part[1], []).append(strokes)
            elif part[:1] == ['POINTS'] and strokes is not None:
                P = np.array(part[3:], float).reshape(-1, 2)
                P = P[np.r_[True, np.any(np.diff(P, axis=0) != 0, axis=1)]]
                strokes.append(P if len(P) > 1 else np.vstack([P, P + 8]))
    if not found:
        raise SystemExit(f'no writer {writer} in {CACHE}')
    return found


def box(strokes):
    A = np.concatenate(strokes)
    return A.min(0), A.max(0)


class UjiWriter(Writer):
    def __init__(self, writer, seed=5):
        self.k = {'gap': 0.12, 'gap_sd': 0.025, 'slant': 0.0, 'wobble': 0.08, 'width': 1.0, 'join': 0.0, 'stray': 0.0}
        self.rng = np.random.default_rng(seed)
        self.samples = load(writer)
        height = lambda c: [np.ptp(np.concatenate(s)[:, 1]) for s in self.samples.get(c, [])]
        self.unit = float(np.median([h for c in SMALL for h in height(c)]))   # this writer's x-height in data units

    def sample(self, ch):
        """One sample as written, in x-heights: left edge at 0, baseline at 0, y down."""
        umlaut = {'ä': 'a', 'ö': 'o', 'Ä': 'A', 'Ö': 'O'}.get(ch)
        if umlaut:
            base, ue = self.sample(umlaut), self.sample('Ü' if ch.isupper() else 'ü')
            top = box(ue)[0][1]
            dots = [s for s in ue if np.ptp(s[:, 1]) < 0.45 and s[:, 1].mean() < top + 0.45]
            if not dots:
                return base
            (bl, bh), (dl, dh) = box(base), box(dots)
            shift = [(bl[0] + bh[0] - dl[0] - dh[0]) / 2, bl[1] - 0.22 - dh[1]]
            return base + [d + shift for d in dots]
        S = self.samples[ch][self.rng.integers(len(self.samples[ch]))]
        lo, hi = box(S)
        S = [(s - [lo[0], 0]) / self.unit for s in S]
        top, bottom = lo[1] / self.unit, hi[1] / self.unit
        if ch in SMALL:                              # keep the writer's own size, within limits
            f = np.clip(bottom - top, 0.9, 1.12) / max(bottom - top, 1e-6)
            S = [s * [1, f] for s in S]
            top, bottom = top * f, bottom * f
        if ch in 'gpqy':
            move = -1.0 - top
        elif ch == 'j':
            move = -1.5 - top
        elif ch in MARKS:
            move = -MARKS[ch] - top
        else:
            move = -bottom
        return [s + [0, move] for s in S]

    def letter(self, ch):
        if ch not in 'äöÄÖ' and ch not in self.samples:
            return super().letter(ch)
        r = self.rng
        sx, sy = r.normal(1, 0.025), r.normal(1, 0.025)
        fx, a = r.uniform(0.2, 0.5), r.uniform(0, 6.3)
        out = []
        for s in self.sample(ch):
            P = resample(s * XH_PT * [sx, sy], 0.6)
            out.append(P + np.stack([0 * P[:, 0], self.k['wobble'] * np.sin(fx * P[:, 0] + a)], 1))
        x0 = min(s[:, 0].min() for s in out)
        return [s - [x0, 0] for s in out]
