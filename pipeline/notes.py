"""Find the lines of a page of the writer's own notes and say which words of a known text each of them holds (issue #93).

Input : strokes per page (tablet PDF or capture) and the text of the notes. The line breaks of the text do not matter.
Output: a manifest like the one of a sample sheet, with the strokes of every line, so that the rest of the pipeline (word fit, two
        segmentations, agreement gate) cuts the letters as on a sheet. No person looks at a line or a cut.

Method (print handwriting, lines about level):
  1. strokes -> lines: peaks of the ink along y; ruled lines and grids of the paper are dropped, dots go to the nearest letter
  2. lines -> words of the text, for all lines at once: dynamic programming over the text, with the shape costs of cut_checks.
     A line may hold any run of words after the previous one; a line of ink may be left out and words of the text may be left out
  3. a line is used only if no other word fits its ink clearly better: replacing, adding or leaving out one word of the text must
     not make the line cheaper (`doubt`). The costs of this step compare the directions of the strokes, not only the ink. Everything
     else (a word more or less, crossed-out words, formulas, drawings) is skipped as a whole line and reported
  4. a letter is kept only if its ink looks like it and not clearly more like another letter (`clear_letters`): typing errors
SKIP_COST, DOUBT_LIMIT and LETTER_LIMIT were set on half a sheet of one writer (docs/paper/realism.md 7.21), the other limits are assumptions.
"""
import unicodedata

import numpy as np
from scipy.ndimage import gaussian_filter

import sentences_de
from align_v2 import MAX_GROUP, NO_TEMPLATE_COST, Templates, cut_stroke
from cut_checks import GAP_W, _cost_table, _samples
from segment_v2 import local_baseline
from svg_strokes import xclusters

NOTES = 'notes'
RULE_SHARE = 0.5           # a straight level or upright stroke this long, as a share of the writing on the page, is paper
SKIP_COST = 0.75           # mean cost per piece of ink from which leaving a line out is cheaper than matching it
WORD_SKIP = 0.6            # cost of a word of the text that no line holds
DOUBT_LIMIT = 0.2          # largest cost that another word may save on a line that is used
SCALES = (0.75, 0.85, 0.95, 1.05, 1.2, 1.35)    # sizes that are tried, times the first guess of the x-height
SCALE_LINES = 8            # lines used to choose the size
KNOWN_SHARE = 0.8          # share of the characters of a line that the library must hold; the others are not checked
MAX_ATOMS = 400            # more pieces in one line are a drawing
LETTER_LIMIT = 0.06        # largest cost that another small letter may save on the ink of one letter that is kept
TEMPLATES = 8              # letters per character that are compared
GRID, WIDTH_W, SPACE_W = 12, 0.15, 0.5      # stroke directions: size of the map, weight of the width, weight of the gaps between letters
MAX_WORD_INK = 48          # pieces of ink that one word of the competition may cover


def read_words(fn):
    """The words of a text file, in the composed form that the glyph libraries use."""
    try:
        with open(fn, encoding='utf-8-sig') as f:
            return unicodedata.normalize('NFC', f.read()).split()
    except UnicodeDecodeError:
        raise SystemExit(f'{fn} is not a UTF-8 text file') from None


def few(glyphs, n=TEMPLATES):
    """At most n letters per character, evenly spread over the library."""
    return {c: [v[i] for i in sorted({int(x) for x in np.linspace(0, len(v) - 1, n)})] for c, v in glyphs.items() if v}


def library(alphabet, sentences):
    """The letters that notes are compared with: a few of the alphabet sheet and more from written sentences, which look like notes."""
    return {c: few(alphabet, 4).get(c, []) + few(sentences, 8).get(c, []) for c in {*alphabet, *sentences}}


def _size(s):
    return s.max(0) - s.min(0)


def without_paper(strokes):
    """Indices of the strokes that are not printed lines of the paper. A short straight stroke stays: it may cross out a word."""
    if not strokes:
        return []
    P = np.concatenate(strokes)
    span = P.max(0) - P.min(0)
    keep = []
    for i, s in enumerate(strokes):
        w, h = _size(s)
        level, upright = h < 0.02 * max(w, 1) and w > RULE_SHARE * span[0], w < 0.02 * max(h, 1) and h > RULE_SHARE * span[1]
        if not (len(s) <= 3 and max(w, h) > 60 and (level or upright)):
            keep.append(i)
    return keep


def find_lines(strokes):
    """[[stroke indices]] of the written lines of one page, from top to bottom."""
    idx = without_paper(strokes)
    heights = np.array([_size(strokes[i])[1] for i in idx])
    if not (heights > 2).any():
        return []
    size = float(np.median(heights[heights > 2]))
    big = [i for i, h in zip(idx, heights) if h >= 0.5 * size]
    # the ink along y, every stroke evenly sampled, smoothed over about half a letter
    y = np.concatenate([_samples(strokes[i] / 40)[:, 1] * 40 for i in big])
    step = size / 10
    n = int((y.max() - y.min()) / step) + 41
    hist = np.bincount(((y - y.min()) / step).astype(int) + 20, minlength=n).astype(float)
    t = np.arange(-20, 21)
    ink = np.convolve(hist, np.exp(-0.5 * (t / 5.0) ** 2), 'same')
    peaks = []
    for k in sorted(np.flatnonzero((ink[1:-1] >= ink[:-2]) & (ink[1:-1] > ink[2:])) + 1, key=lambda k: (-ink[k], k)):
        # a second peak needs a clear valley: ascenders and descenders make small peaks of their own
        if all(abs(k - q) > 12 and ink[min(k, q):max(k, q)].min() < 0.5 * ink[k] for q in peaks):
            peaks.append(int(k))
    peaks.sort()
    cuts = [a + int(np.argmin(ink[a:b])) for a, b in zip(peaks, peaks[1:])]
    border = [(c - 20) * step + y.min() for c in cuts]
    centre = lambda i: (strokes[i][:, 1].min() + strokes[i][:, 1].max()) / 2
    line = {i: int(np.searchsorted(border, centre(i))) for i in big}
    boxes = np.array([[*strokes[i].min(0), *strokes[i].max(0)] for i in big])
    for i in idx:
        if i not in line:                                  # dots, commas, dashes: the line of the nearest letter
            c = strokes[i].mean(0)
            d = np.maximum(np.maximum(boxes[:, :2] - c, c - boxes[:, 2:]), 0)
            line[i] = line[big[int(np.argmin((d ** 2).sum(1)))]]
    out = [[] for _ in peaks]
    for i in idx:
        out[line[i]].append(i)
    return [g for g in out if g]


def struck(strokes, idx, xh):
    """Is a word on this line crossed out or underlined? A flat stroke lies along at least two letters."""
    for i in idx:
        w, h = _size(strokes[i])
        if w > 1.2 * xh and h < 0.3 * w:
            x0, x1 = strokes[i][:, 0].min(), strokes[i][:, 0].max()
            others = xclusters(strokes, [j for j in idx if j != i], pad=0.0)
            if sum(x0 < np.mean([strokes[j][:, 0].mean() for j in c]) < x1 for c in others) >= 2:
                return True
    return False


class Line:
    """One line of ink, cut into pieces (atoms) that can be grouped to letters."""
    def __init__(self, strokes, idx, xh):
        self.strokes, self.idx, self.base = strokes, idx, local_baseline(strokes, idx)
        atoms = [a for i in idx for a in cut_stroke(strokes[i], self.base, 0.12 * xh / 0.42)]
        self.atoms = sorted(atoms, key=lambda a: (a[:, 0].min() + a[:, 0].max()) / 2)
        self.m = len(self.atoms)
        if self.m:
            right = np.maximum.accumulate([a[:, 0].max() for a in self.atoms])
            left = np.minimum.accumulate([a[:, 0].min() for a in self.atoms][::-1])[::-1]
            self.gap = np.concatenate([[0.0], np.maximum(left[1:] - right[:-1], 0)])

    def shapes(self, costs, n_kinds, sc, most=MAX_GROUP):
        """Cost of the pieces i..i+k-1 (k up to `most`) as every character: (pieces, k, characters)."""
        ink = [_samples(a * sc) for a in self.atoms]
        base = [self.base(float(a[:, 0].mean())) * sc for a in self.atoms]
        out = np.full((self.m, MAX_GROUP + 1, n_kinds), np.inf)
        for i in range(self.m):
            for k in range(1, min(most, self.m - i) + 1):
                out[i, k] = costs(np.concatenate(ink[i:i + k]) - [0.0, base[i + (k - 1) // 2]])
        return out


def word_gap(lines):
    """The width that separates gaps between letters from gaps between words, over all lines (Otsu's threshold)."""
    g = np.sort(np.concatenate([ln.gap[1:][ln.gap[1:] > 0] for ln in lines] or [np.zeros(0)]))
    if len(g) < 2:
        return 1.0
    g = np.minimum(g, np.percentile(g, 98))
    n, total = np.arange(1, len(g)), np.cumsum(g)
    a, b = total[:-1] / n, (total[-1] - total[:-1]) / (len(g) - n)
    k = int(np.argmax(n * (len(g) - n) * (a - b) ** 2))
    return max(float(g[k] + g[k + 1]) / 2, 1e-6)


def match(lines, shapes, words, kinds, gap):
    """Which words every line holds: [(first word, end word, [(first piece, end piece) per character]) or None]."""
    chars = [c for w in words for c in w]
    col = np.array([kinds.index(c) for c in chars])
    starts = np.concatenate([[0], np.cumsum([len(w) for w in words])])         # first character of every word, and the end
    first = np.zeros(len(chars), bool); first[starts[:-1]] = True
    n, W = len(chars), len(words)
    skip_words = lambda f: np.minimum.accumulate(f - WORD_SKIP * np.arange(W + 1)) + WORD_SKIP * np.arange(W + 1)
    reach = skip_words(np.where(np.arange(W + 1) == 0, 0.0, np.inf))           # cheapest way to have used the text up to word w
    history = []
    for ln, shape in zip(lines, shapes):
        m = ln.m
        wide = np.clip(ln.gap / gap, 0, 2)
        space, inside = GAP_W * np.maximum(1 - wide, 0), GAP_W * np.maximum(wide - 1, 0)
        best = np.full((m + 1, n + 1), np.inf)
        best[0, starts] = reach
        back = np.zeros((m + 1, n + 1), np.int8)
        for i in range(1, m + 1):
            for k in range(1, min(MAX_GROUP, i) + 1):
                a = i - k
                # weighted by the pieces of ink, so that a text with fewer letters is not cheaper by itself
                c = best[a, :-1] + k * shape[a, k][col] + (np.where(first, space[a], inside[a]) if a else 0.0)
                better = c < best[i, 1:]
                best[i, 1:][better] = c[better]; back[i, 1:][better] = k
        used = best[m, starts]
        left_out = reach + SKIP_COST * m
        history.append((reach, used, left_out, back))
        reach = skip_words(np.minimum(used, left_out))
    out, w = [], None
    for ln, (before, used, left_out, back) in zip(lines[::-1], history[::-1]):
        now = np.minimum(used, left_out)
        if w is None:
            w = int(np.argmin(now))
        else:                                              # words that no line holds
            w = int(np.argmin(now[:w + 1] + WORD_SKIP * (w - np.arange(w + 1))))
        if not used[w] < left_out[w]:
            out.append(None)
            continue
        i, j, parts = ln.m, int(starts[w]), []
        while i > 0:
            k = int(back[i, j])
            parts.append((i - k, i)); i -= k; j -= 1
        s = int(np.searchsorted(starts, j))
        out.append((s, w, parts[::-1]))
        w = s
    return out[::-1]


def _directions(s):
    """[(x, y, direction, length)] of short pieces of a stroke (em)."""
    s = np.asarray(s, float)
    if len(s) < 2:
        return np.zeros((0, 4))
    out = []
    for a, b in zip(s[:-1], s[1:]):
        length = np.hypot(*(b - a))
        n = max(1, int(np.ceil(length / 0.02)))
        out.append(np.c_[a + (b - a) * ((np.arange(n) + 0.5)[:, None] / n), np.full(n, np.arctan2(*(b - a)[::-1])), np.full(n, length / n)])
    return np.concatenate(out)


def _direction_map(P):
    """(unit vector, log of the width): the ink in four directions on a small blurred grid; the height on the line counts."""
    x0, x1 = P[:, 0].min(), P[:, 0].max()
    x = (P[:, 0] - (x0 + x1) / 2) / max(x1 - x0, 0.25) + 0.5
    col = np.rint(np.clip(x * (GRID - 3) + 1, 0, GRID - 1)).astype(int)
    row = np.rint(np.clip((P[:, 1] + 0.9) / 1.2 * (GRID - 1), 0, GRID - 1)).astype(int)
    turn = P[:, 2] % np.pi / np.pi * 4
    d, part = turn.astype(int) % 4, turn % 1
    maps = np.zeros((4, GRID, GRID))
    np.add.at(maps, (d, row, col), P[:, 3] * (1 - part))
    np.add.at(maps, ((d + 1) % 4, row, col), P[:, 3] * part)
    v = np.sqrt(gaussian_filter(maps, (0, 1, 1))).ravel()
    return v / max(np.linalg.norm(v), 1e-9), np.log(max(x1 - x0, 0.04))


class Directions:
    """How well ink fits every character, by the directions of its strokes. Tells words apart that _cost_table does not."""
    def __init__(self, glyphs, kinds):
        self.kinds = kinds
        items = [(kinds.index(c), _direction_map(np.concatenate([_directions(s) for s in g['s']])))
                 for c, v in glyphs.items() if c in kinds for g in v if any(len(s) > 1 for s in g['s'])]
        self.of = np.array([c for c, _ in items], int)
        self.maps, self.widths = np.array([m for _, (m, _) in items]), np.array([w for _, (_, w) in items])
        self.missing = sorted(set(range(len(kinds))) - set(self.of.tolist()))

    def costs(self, P):
        if not len(P) or not len(self.of):
            return np.full(len(self.kinds), NO_TEMPLATE_COST)
        v, w = _direction_map(P)
        out = np.full(len(self.kinds), 9.0)
        np.minimum.at(out, self.of, 1 - self.maps @ v + WIDTH_W * np.abs(self.widths - w))
        out[self.missing] = out.min()                      # a character without templates cannot be doubted
        return out

    def shapes(self, ln, sc):
        """The table of Line.shapes."""
        ink = [_directions(a * sc) for a in ln.atoms]
        base = [ln.base(float(a[:, 0].mean())) * sc for a in ln.atoms]
        out = np.full((ln.m, MAX_GROUP + 1, len(self.kinds)), np.inf)
        for i in range(ln.m):
            for k in range(1, min(MAX_GROUP, ln.m - i) + 1):
                out[i, k] = self.costs(np.concatenate(ink[i:i + k]) - [0, base[i + (k - 1) // 2], 0, 0])
        return out


def _gap_costs(ln, gap):
    """Cost in front of every piece of ink if a new word starts there, and if the word goes on."""
    wide = np.clip(ln.gap / gap, 0, 2)
    space, inside = SPACE_W * np.maximum(1 - wide, 0), SPACE_W * np.maximum(wide - 1, 0)
    space[0] = 0.0
    return space, inside


def rivals(ln, shape, words, kinds, gap):
    """(m + 1, m + 1): the cost of the ink a..b-1 as the cheapest of these words."""
    m, (space, inside) = ln.m, _gap_costs(ln, gap)
    out = np.full((m + 1, m + 1), np.inf)
    by_length = {}
    for w in words:
        by_length.setdefault(len(w), []).append([kinds.index(c) for c in w])
    shape = np.concatenate([shape, np.full((1, *shape.shape[1:]), np.inf)])
    for n, group in by_length.items():
        chars, most = np.array(group), min(MAX_WORD_INK, MAX_GROUP * n, m)
        end = np.arange(m)[:, None] + np.arange(most + 1)                  # start, pieces used so far -> piece that comes next
        at = np.where(end < m, end, m)
        cur = np.full((len(chars), m, most + 1), np.inf)                   # word, start, pieces used
        cur[:, :, 0] = 0
        for j in range(n):
            new = np.full_like(cur, np.inf)
            before = cur + (np.append(inside, np.inf)[at] if j else 0)
            for k in range(1, min(MAX_GROUP, most) + 1):
                step = k * shape[:, k][:, chars[:, j]].T                   # word, first piece
                np.minimum(new[:, :, k:], before[:, :, :-k] + step[:, at[:, :-k]], out=new[:, :, k:])
            cur = new
        best = cur.min(0)
        for a in range(m):
            b = np.arange(min(most, m - a) + 1)
            out[a, a + b] = np.minimum(out[a, a + b], best[a, b])
    out[:m] += space[:, None]
    return out


def doubt(ln, shape, rival, words, kinds, gap):
    """How much cheaper the ink gets when one word of the text is replaced, added or left out; below 0 if the text is the best."""
    m, edges = ln.m, _gap_costs(ln, gap)

    def ways(words, back):
        """cost of the ink before (back: from) every piece, for the first (last) 0, 1, ... words"""
        out = [np.full(m + 1, np.inf)]
        out[0][m if back else 0] = 0.0
        for w in words[::-1] if back else words:
            cur = out[-1]
            for j in range(len(w))[::-1 if back else 1]:
                new, edge, c = np.full(m + 1, np.inf), edges[j > 0], kinds.index(w[j])
                for k in range(1, min(MAX_GROUP, m) + 1):
                    cost = k * shape[:m - k + 1, k, c] + edge[:m - k + 1]
                    if back:
                        new[:m - k + 1] = np.minimum(new[:m - k + 1], cur[k:] + cost)
                    else:
                        new[k:] = np.minimum(new[k:], cur[:m - k + 1] + cost)
                cur = new
            out.append(cur)
        return out[::-1] if back else out

    before, after, n = ways(words, False), ways(words, True), len(words)
    own = before[n][m]
    if not np.isfinite(own):
        return np.inf
    replaced = min((before[k][:, None] + rival + after[k + 1]).min() for k in range(n))
    added = min((before[k][:, None] + rival + after[k]).min() for k in range(n + 1))
    left_out = min((before[k] + after[k + 1]).min() for k in range(n))
    return float(own - min(replaced, added, left_out))


def clear_letters(occ, pages, man, glyphs, sc):
    """(cuts whose ink is clearly not another small letter, the others); sc: em per pt. Signs and digits pass unchecked."""
    kinds = sorted(c for c, v in glyphs.items() if v)
    directions, base, kept, unclear = Directions(few(glyphs, 12), kinds), {}, [], []
    for o in occ:
        if o['line'] not in base:
            ln = man['lines'][o['line']]
            base[o['line']] = local_baseline(pages[ln['page']], ln['strokes'])
        P = np.concatenate([_directions(np.asarray(s, float) * sc) for s in o['strokes']])
        rest = [i for i, c in enumerate(kinds) if c.isalpha() and c.islower() and c != o['char'].lower()]
        if o['char'].isalpha() and o['char'] in kinds and rest and len(P):
            cost = directions.costs(P - [0, base[o['line']](float(P[:, 0].mean()) / sc) * sc, 0, 0])
            if cost[kinds.index(o['char'])] > cost[rest].min() + LETTER_LIMIT:
                unclear.append(o)
                continue
        kept.append(o)
    return kept, unclear


def align(pages, words, glyphs, vocabulary=None):
    """pages: {page: strokes}; words: the text; glyphs: a glyph library of the writer; vocabulary: the words that compete with
    those of the text (default: the sentences of the sample sheets).
    Returns (lines, xheight in pt). Every line of ink is in it: {page, strokes (indices), text, why, doubt}; why is None for a
    line that is used, else the reason why it is skipped (text is then None)."""
    rows = [(p, idx) for p in sorted(pages) for idx in find_lines(pages[p])]
    report = [{'page': p, 'strokes': idx, 'text': None, 'why': None, 'doubt': None} for p, idx in rows]
    known = {c for c, v in glyphs.items() if v}
    if not rows or not words:
        return report, None
    # most letters are as high as an x, so the middle height is a first guess of the size; the shape costs choose the final one
    tops = []
    for p, idx in rows:
        base = local_baseline(pages[p], idx)
        for c in xclusters(pages[p], idx, pad=0.0):
            a = np.concatenate([pages[p][i] for i in c])
            tops.append(base(a[:, 0].mean()) - a[:, 1].min())
    guess = float(np.median(tops))
    if not guess > 0:
        return report, None
    if vocabulary is None:
        vocabulary = {w for t in sentences_de.POOL + sentences_de.MORE for w in t.split()}
    vocabulary = sorted(w for w in vocabulary if known.issuperset(w))
    kinds = sorted({c for w in words for c in w} | known)
    costs = _cost_table(Templates(few(glyphs)), kinds)
    todo = []
    for r, (p, idx) in zip(report, rows):
        ln = Line(pages[p], idx, guess)
        if ln.m > MAX_ATOMS or ln.m < 2:
            r['why'] = 'not a line of writing'
        else:
            todo.append((r, ln))
    if not todo:
        return report, None
    pick = [todo[int(i)][1] for i in sorted({int(x) for x in np.linspace(0, len(todo) - 1, SCALE_LINES)})]
    xh = min((guess * f for f in SCALES),
             key=lambda x: sum(ln.shapes(costs, len(kinds), 0.42 / x, 2)[:, 1:3].min((1, 2)).sum() for ln in pick))
    lines = [ln for _, ln in todo]
    shapes = [ln.shapes(costs, len(kinds), 0.42 / xh) for ln in lines]
    gap = word_gap(lines)
    found = match(lines, shapes, words, kinds, gap)
    directions = Directions(few(glyphs, 12), kinds)
    for (r, ln), f in zip(todo, found):
        if struck(ln.strokes, ln.idx, xh):
            r['why'] = 'crossed out or underlined'
        elif f is None:
            r['why'] = 'no part of the text fits'
        elif np.mean([c in known for w in words[f[0]:f[1]] for c in w]) < KNOWN_SHARE:
            r['why'] = 'too many characters that the profile does not have'
        else:
            shape, text = directions.shapes(ln, 0.42 / xh), words[f[0]:f[1]]
            r['doubt'] = doubt(ln, shape, rivals(ln, shape, vocabulary, kinds, gap), text, kinds, gap)
            if r['doubt'] > DOUBT_LIMIT:
                r['why'] = 'other words fit better than the text'
            else:
                r['text'] = ' '.join(text)
    return report, xh


def manifest(pages, lines):
    """(capture, manifest) of the lines that are used, for the build: only their strokes are kept, numbered anew per page."""
    out, kept = {}, []
    for r in lines:
        if r['text'] is None:
            continue
        here = out.setdefault(r['page'], [])
        S = [pages[r['page']][i] for i in r['strokes']]
        P = np.concatenate(S)
        kept.append({'text': r['text'], 'page': r['page'], 'strokes': list(range(len(here), len(here) + len(S))),
                     'baseline': round(float(np.median([s[:, 1].max() for s in S])), 2),
                     'x0': round(float(P[:, 0].min()), 2), 'x1': round(float(P[:, 0].max()), 2)})
        here.extend(S)
    capture = {'format': 'penclone-capture', 'pages': {str(p): [np.round(s, 3).tolist() for s in S] for p, S in out.items()}}
    return capture, {'sheet': NOTES, 'row_height_pt': 0, 'lines': kept}


def summary(lines):
    """Lines used and skipped, with the reasons; no text of the notes."""
    why = {}
    for r in lines:
        if r['why']:
            why[r['why']] = why.get(r['why'], 0) + 1
    return {'lines_used': sum(r['text'] is not None for r in lines), 'lines_skipped': sum(why.values()), 'skipped_because': why}
