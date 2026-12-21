"""Automatic defect counters for letter cuts (#108, the cut-level part of #62 step 2). No person looks at a cut.

A cut is one occurrence from segment_v2 (strokes in pt, a word and the position in it). Classes:
  stub     the ink is much shorter than that of the same character's median cut (a fragment, or a letter cut in two)
  overlap  the cut reaches into the neighbouring cut of its word (a piece of the next letter, or two letters in one cut)
  size     the height is far from the median of the same character (a neighbour's stroke or an i-dot is part of the cut)
  slant    the slant of the ink differs a lot from the median of the same character (a wrong stroke inside the cut)
Size, stub and slant need at least MIN_N cuts of the character to have a median; fewer are not tested for them.
Every threshold is an assumption (nothing here is measured on several writers yet) and can be revised with a reason.
Only aggregate counts leave this module; the cuts themselves stay local.
"""
import numpy as np

MIN_N = 5                  # cuts of one character needed for a median
STUB_RATIO = 0.4           # ink length below this share of the median
SIZE_RANGE = (0.6, 1.6)    # height relative to the median (the range build_glyphs_v2 uses for its own outlier drop)
SLANT_DEG = 20.0           # slant away from the median of the character, in degrees ...
SLANT_SD = 3.0             # ... and at least this many robust SD of the character: for wide letters (n, m, a, e, u) the slant of
                           # the ink varies by 14 to 18 degrees between clean cuts of one writer, for i or t by about 6
OVERLAP_SHARE = 0.35       # shared x-range with the neighbour, relative to the narrower of the two
CLASSES = ('stub', 'overlap', 'size', 'slant')


def _ink(o):
    return [np.asarray(s, float) for s in o['strokes']]


def _features(o):
    S = _ink(o)
    a = np.concatenate(S)
    length = sum(float(np.hypot(*np.diff(s, axis=0).T).sum()) for s in S if len(s) > 1)
    h = float(a[:, 1].max() - a[:, 1].min())
    slant = None
    if h > 0 and len(a) >= 3 and a[:, 1].var() > 0:
        slant = float(np.degrees(np.arctan(np.cov(a[:, 0], a[:, 1])[0, 1] / a[:, 1].var())))
    return {'len': length, 'h': h, 'slant': slant, 'x0': float(a[:, 0].min()), 'x1': float(a[:, 0].max())}


def _medians(ref):
    by = {}
    for o in ref:
        by.setdefault(o['char'], []).append(_features(o))
    med = {}
    for ch, fs in by.items():
        if len(fs) >= MIN_N:
            sl = [f['slant'] for f in fs if f['slant'] is not None]
            med[ch] = {'len': float(np.median([f['len'] for f in fs])), 'h': float(np.median([f['h'] for f in fs])),
                       'slant': float(np.median(sl)) if sl else None,
                       'slant_limit': max(SLANT_DEG, SLANT_SD * 1.4826 * float(np.median(np.abs(sl - np.median(sl))))) if sl else None}
    return med


def classify(occ, ref=None):
    """Defect classes of every cut in occ, as a list of sets in the same order. The medians come from ref (default occ),
    so a subset of cuts can be judged against the whole pool. Neighbours for the overlap test come from ref as well."""
    ref = occ if ref is None else ref
    med = _medians(ref)
    words = {}
    for o in ref:
        if o.get('word') is not None and o.get('ci') is not None:
            words[(o['word'], o['ci'])] = o
    out = []
    for o in occ:
        f, m, bad = _features(o), med.get(o['char']), set()
        if m:
            if m['len'] > 0 and f['len'] < STUB_RATIO * m['len']:
                bad.add('stub')
            if m['h'] > 0 and not SIZE_RANGE[0] <= f['h'] / m['h'] <= SIZE_RANGE[1]:
                bad.add('size')
            if m['slant'] is not None and f['slant'] is not None and abs(f['slant'] - m['slant']) > m['slant_limit']:
                bad.add('slant')
        if o.get('word') is not None and o.get('ci') is not None:
            for d in (-1, 1):
                nb = words.get((o['word'], o['ci'] + d))
                if nb is None or nb is o:
                    continue
                g = _features(nb)
                shared = min(f['x1'], g['x1']) - max(f['x0'], g['x0'])
                narrow = min(f['x1'] - f['x0'], g['x1'] - g['x0'])
                if shared > 0 and narrow > 0 and shared / narrow > OVERLAP_SHARE:
                    bad.add('overlap')
        out.append(bad)
    return out


def count(occ, ref=None):
    """Aggregate counts: {'cuts', 'defective', 'share', 'classes': {class: n}}; share is None without cuts."""
    kinds = classify(occ, ref)
    classes = {c: sum(c in k for k in kinds) for c in CLASSES}
    defective = sum(bool(k) for k in kinds)
    return {'cuts': len(kinds), 'defective': defective,
            'share': round(defective / len(kinds), 4) if kinds else None, 'classes': classes}
