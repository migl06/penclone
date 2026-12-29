"""Checks that keep wrong ink out of the letter cuts (#124). No person looks at a cut.

  fit_words     which ink belongs to which word of the line: the whole line is aligned to its text, so that a sign or digit with
                wide gaps around it cannot shift the words after it (segment_v2.split_words looks at the gaps alone)
  strip_specks  very short pieces: the end of a neighbour's stroke that the alignment cut in the wrong place goes back to the
                neighbour, a separate short stroke is removed unless most cuts of the letter have it (the bar of a G, #167)
  settle_borders  a letter whose two cuts (with and without templates) hold different ink: a piece of the next letter is in one
                of them (#128). The border at the pen lift is taken where the letters fit about as well, else the cuts are rejected

Rejecting a cut because its ink fits another character better was tried and left out: once the words are right, all 8 cuts it
rejected on that sheet were correct.
Every limit is an assumption, checked on the sheet of one writer only.
"""
import unicodedata

import numpy as np

from align_v2 import MAX_GROUP, NO_TEMPLATE_COST, WIDTH_W, cut_stroke, to_em

GAP_W = 1.0                # weight of the gap term against the shape cost of one letter
SPECK_XH = 0.35            # a speck is shorter than this many x-heights ...
SPECK_SHARE = 0.15         # ... and than this share of the ink of its cut
OWN_SHARE = 0.75           # a short stroke that at least this share of a character's cuts has at the same place belongs to it. Synthetic
                           # writers have the bar of G in 80 to 100 % of the cuts; one real sheet had a stray end in 2 of 4 cuts of 7
OWN_MIN = 3                # cuts of a character needed to say so
OWN_NEAR_XH = 0.4          # the same place: centres at most this many x-heights apart, seen from the rest of the letter
OWN_LONG = 2.0             # a stroke at that place is the same part of the letter if it is at most this many times as long as the short one (assumption)
SAME_INK = 0.95            # two cuts of a letter are the same if they share this much of their points (intersection over union)
LIFT_BONUS = 0.1           # a border at a pen lift may cost this much more per letter than one inside a pen stroke


def _samples(s):
    """The points that shapes.raster visits for one stroke, all at once."""
    out = []
    for a, b in zip(s[:-1], s[1:]) if len(s) > 1 else [(s[0], s[0])]:
        t = np.linspace(0, 1, max(2, int(np.hypot(*(b - a)) * 80)))[:, None]
        out.append(a + (b - a) * t)
    return np.concatenate(out)


def _cost_table(T, kinds, n=14):
    """Templates.cost_of for all characters in one step: a function of the sampled points of a group (em, y from the baseline)."""
    items = [(c, r, max(w, 0.03)) for c, ch in enumerate(kinds) for r, w in T.t.get(ch, ())]
    if not items:
        return lambda P: np.full(len(kinds), NO_TEMPLATE_COST)
    of, R, W = np.array([c for c, _, _ in items]), np.array([r for _, r, _ in items]), np.array([w for _, _, w in items])
    size, missing = R.sum(1), [c for c, ch in enumerate(kinds) if not T.t.get(ch)]

    def costs(P):
        x0, x1 = P[:, 0].min(), P[:, 0].max()
        i, j = ((P[:, 1] + 0.9) / 1.2 * n).astype(int), ((P[:, 0] - x0) / max(x1 - x0, 0.1) * (n - 1)).astype(int)
        ok = (i >= 0) & (i < n) & (j >= 0) & (j < n)
        img = np.zeros((n, n)); img[i[ok], j[ok]] = 1
        r, w = img.ravel(), max((x1 - x0) * 0.9, 0.03)
        c = ((R - r) ** 2).sum(1) / np.maximum(size + r.sum(), 1) + WIDTH_W * np.abs(np.log(w / W))
        out = np.full(len(kinds), 9.0)
        np.minimum.at(out, of, c)
        out[missing] = NO_TEMPLATE_COST
        return out
    return costs


def fit_words(strokes, idx, words, T, base_y, sc):
    """Stroke indices per word, from the cheapest alignment of the whole line to its characters; None if there is none.
    A space costs more the narrower its gap is, a gap inside a word the wider it is, both relative to the width of the
    narrowest of the widest gaps that split_words would take."""
    tol = 0.12 / sc
    atoms = [(a, i) for i in idx for a in cut_stroke(strokes[i], base_y, tol)]
    atoms.sort(key=lambda t: (t[0][:, 0].min() + t[0][:, 0].max()) / 2)
    chars = [c for w in words for c in w]
    first = set(np.cumsum([len(w) for w in words])[:-1].tolist())      # characters that follow a space
    m, n = len(atoms), len(chars)
    if m < n or m > MAX_GROUP * n:
        return None
    right = np.maximum.accumulate([a[:, 0].max() for a, _ in atoms])
    left = np.minimum.accumulate([a[:, 0].min() for a, _ in atoms][::-1])[::-1]
    gap = np.concatenate([[0.0], left[1:] - right[:-1]])               # white in front of atom i
    ref = max(float(np.sort(gap)[-len(first)]) if first else 0.0, 1e-6)
    wide = np.clip(gap / ref, 0.0, 2.0)
    space, inside = GAP_W * np.maximum(1 - wide, 0), GAP_W * np.maximum(wide - 1, 0)
    kinds = sorted(set(chars))
    col = [kinds.index(c) for c in chars]
    costs = _cost_table(T, kinds)
    ink = [_samples(a * sc) for a, _ in atoms]                         # rasterised once per atom, not once per group
    mid = [a[:, 0] for a, _ in atoms]
    shape = np.full((m, MAX_GROUP + 1, len(kinds)), np.inf)            # cost of atoms i..i+k-1 as each character of the line
    for i in range(m):
        for k in range(1, min(MAX_GROUP, m - i) + 1):
            by = base_y(float(np.concatenate(mid[i:i + k]).mean())) * sc
            shape[i, k] = costs(np.concatenate(ink[i:i + k]) - [0.0, by])
    best = np.full((m + 1, n + 1), np.inf); best[0, 0] = 0.0
    back = np.zeros((m + 1, n + 1), int)
    for j in range(1, n + 1):
        edge = np.zeros(m) if j == 1 else space if j - 1 in first else inside
        start = best[:m, j - 1] + edge
        for k in range(1, MAX_GROUP + 1):
            c = start[:m - k + 1] + shape[:m - k + 1, k, col[j - 1]]
            better = c < best[k:, j]
            best[k:, j][better] = c[better]; back[k:, j][better] = k
    if not np.isfinite(best[m, n]):
        return None
    owner, i = [0] * m, m                                              # word of every atom
    word_of = [w for w, t in enumerate(words) for _ in t]
    for j in range(n, 0, -1):
        k = back[i, j]
        owner[i - k:i] = [word_of[j - 1]] * k; i -= k
    votes = {}
    for (a, s), w in zip(atoms, owner):                                # a stroke stays whole: the word with most of its points
        votes.setdefault(s, {}); votes[s][w] = votes[s].get(w, 0) + len(a)
    groups = [[] for _ in words]
    for s in idx:
        if s in votes:
            groups[max(votes[s], key=lambda w: (votes[s][w], -w))].append(s)
    return groups if all(groups) else None


def has_dots(ch):
    """Characters whose own strokes may be this short: i, j, letters with accents, and every sign."""
    return not ch.isalnum() or ch in 'ij' or len(unicodedata.normalize('NFD', ch)) > 1


def _length(s):
    return float(np.hypot(*np.diff(s, axis=0).T).sum()) if len(s) > 1 else 0.0


def _specks(o, xh_pt):
    """{index: place} of the separate strokes of a cut that are as short as a speck. The place is the centre of the stroke, seen
    from the centre of the other strokes, in x-heights."""
    ink = [_length(s) for s in o['strokes']]
    found = [i for i, n in enumerate(ink) if len(ink) > 1 and i not in (o.get('join_in'), o.get('join_out'))
             and n < SPECK_XH * xh_pt and n < SPECK_SHARE * sum(ink)]
    rest = [s for i, s in enumerate(o['strokes']) if i not in found]
    if not found or not rest:
        return {}
    centre = lambda a: (a.min(0) + a.max(0)) / 2
    mid = centre(np.concatenate(rest))
    return {i: (centre(o['strokes'][i]) - mid) / xh_pt for i in found}


def _longer(o, found, xh_pt):
    """[(place, length)] of the separate strokes of a cut that are no specks (found: its specks), the place as in _specks."""
    centre = lambda a: (a.min(0) + a.max(0)) / 2
    own = [i for i in range(len(o['strokes'])) if i not in found]
    return [((centre(o['strokes'][i]) - centre(np.concatenate([o['strokes'][k] for k in own if k != i]))) / xh_pt, _length(o['strokes'][i]))
            for i in own if len(own) > 1 and i not in (o.get('join_in'), o.get('join_out'))]


def strip_specks(occ, xh_pt):
    """The cuts without their specks, and the number of pieces moved or removed. A speck that joins a neighbour is the end of
    the neighbour's pen stroke, cut a little too early or too late: it goes back there, and the letters are not joined. Without
    this it would stand as a dot next to the letter in every other word. A separate short stroke that most cuts of the character
    have at the same place is a part of the letter and stays. The bar of a z can be just short enough for a speck in one cut and just too
    long in the next, so a stroke up to OWN_LONG times as long counts as well (#173)."""
    out = [{**o, 'strokes': [np.asarray(s, float) for s in o['strokes']]} for o in occ]
    at = {(o['word'], o['ci']): o for o in out if o.get('word') is not None and o.get('ci') is not None}
    changed = 0

    def drop(o, i):
        del o['strokes'][i]
        for j in ('join_in', 'join_out'):
            if o.get(j) is not None:
                o[j] = None if o[j] == i else o[j] - (o[j] > i)

    for o in out:
        for side, other, step in (('join_in', 'join_out', -1), ('join_out', 'join_in', 1)):
            i, nb = o.get(side), at.get((o.get('word'), (o.get('ci') or 0) + step))
            if (i is None or i == o.get(other) or nb is None or nb.get(other) is None or len(o['strokes']) < 2
                    or _length(o['strokes'][i]) >= SPECK_XH * xh_pt):
                continue
            k, piece = nb[other], o['strokes'][i]
            nb['strokes'][k] = np.vstack([nb['strokes'][k], piece[1:]] if step < 0 else [piece[:-1], nb['strokes'][k]])
            nb[other] = None
            drop(o, i); changed += 1
    by = {}                                          # the specks of every cut, by character
    for o in out:
        if not has_dots(o['char']):
            by.setdefault(o['char'], []).append((o, _specks(o, xh_pt)))
    for cuts in by.values():
        places = [(list(found.values()), _longer(o, found, xh_pt)) for o, found in cuts]
        for o, found in cuts:
            for i in sorted(found, reverse=True):
                most = OWN_LONG * _length(o['strokes'][i])
                same = sum(any(np.hypot(*(p - found[i])) <= OWN_NEAR_XH for p in short + [p for p, n in longer if n <= most])
                           for short, longer in places)
                if len(cuts) < OWN_MIN or same < OWN_SHARE * len(cuts):
                    drop(o, i); changed += 1
    return out, changed


def _same_ink(a, b):
    """The dot of an i or of an umlaut is less than 1 - SAME_INK of the points of its letter, so the pen strokes are compared as
    well (#173): each has to be in the other cut with at least half of its points."""
    A, B = ([{tuple(p) for p in np.asarray(s, float)} for s in o['strokes']] for o in (a, b))
    a, b = set().union(*A), set().union(*B)
    if any(2 * len(s & ink) < len(s) for own, ink in ((A, b), (B, a)) for s in own):
        return False
    return len(a & b) >= SAME_INK * len(a | b)


def settle_borders(aligned, strict, T, fits, sc):
    """Compare the ink of the two cuts of every letter. The template alignment may cut anywhere inside a pen stroke, so it can
    give the start of the next letter to this one; the cluster counting (strict) only cuts at pen lifts, but can take a stroke
    of a neighbour. Neighbouring letters that differ are settled together, because they share their borders: if the strict cuts
    fit the templates at most LIFT_BONUS worse per letter, they replace the aligned ones, else all of them are rejected.
    No median is needed, so it works for a character that was written once. Letters without a strict cut pass unchanged.
    fits: {line: (slope, offset)} of the baselines (pt); sc: em per pt. Returns (cuts, rejected); every aligned cut is in one
    of them, itself or replaced."""
    ref = {(o['word'], o['ci']): o for o in strict}
    out = {(o['word'], o['ci']): o for o in aligned}
    rejected = []

    def cost(o):
        m, b = fits[o['line']]
        return T.cost(o['char'], to_em(o['strokes'], lambda x: m * x + b, sc))

    differ = [k for k in sorted(out) if k in ref and not _same_ink(out[k], ref[k])]
    runs = []
    for w, ci in differ:
        if runs and runs[-1][-1] == (w, ci - 1):
            runs[-1].append((w, ci))
        else:
            runs.append([(w, ci)])
    for run in runs:
        new = {k: cost(ref[k]) for k in run}
        if sum(new.values()) > sum(cost(out[k]) for k in run) + LIFT_BONUS * len(run):
            rejected += [out.pop(k) for k in run]
            continue
        for k in run:
            out[k] = {**ref[k], 'cost': new[k]}
        w = run[0][0]                                # the pen was lifted at both ends of the run
        for k, side in (((w, run[0][1] - 1), 'join_out'), ((w, run[-1][1] + 1), 'join_in')):
            if k in out:
                out[k] = {**out[k], side: None}
    return [out[k] for k in ((o['word'], o['ci']) for o in aligned) if k in out], rejected
