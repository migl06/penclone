"""Find the lines of a page of the writer's own notes and say which words of a known text each of them holds (issue #93).

Input : strokes per page (tablet PDF or capture) and the text of the notes. The line breaks of the text do not matter.
Output: a manifest like the one of a sample sheet, with the strokes of every line, so that the rest of the pipeline (word fit, two
        segmentations, agreement gate) cuts the letters as on a sheet. No person looks at a line or a cut.

Method (print handwriting, lines about level):
  1. strokes -> lines: peaks of the ink along y; ruled lines and grids of the paper are dropped, dots go to the nearest letter
  2. lines -> words of the text, for all lines at once: dynamic programming over the text, with the shape costs of cut_checks.
     A line may hold any run of words after the previous one; a line of ink may be left out and words of the text may be left out
  3. a line is used only if every word on it fits and the gaps between its letters agree with the spaces of the text. Everything
     else (a word more or less, crossed-out words, formulas, drawings) is skipped as a whole line and reported
Every limit is an assumption, set with synthetic writers (tests/test_notes.py); no real notes have been measured yet.
"""
import unicodedata

import numpy as np

from align_v2 import MAX_GROUP, Templates, cut_stroke
from cut_checks import GAP_W, _cost_table, _samples
from segment_v2 import local_baseline
from svg_strokes import xclusters

NOTES = 'notes'
RULE_SHARE = 0.5           # a straight level or upright stroke this long, as a share of the writing on the page, is paper
SKIP_COST = 0.55           # mean cost per piece of ink from which leaving a line out is cheaper than matching it
WORD_SKIP = 0.6            # cost of a word of the text that no line holds
WORD_LIMIT = 0.75          # largest mean cost of one word on a line that is used
WORD_REGRET = 0.13         # ... and largest mean cost above the best character for the same ink: another word of about the same width
SCALES = (0.75, 0.85, 0.95, 1.05, 1.2, 1.35)    # sizes that are tried, times the first guess of the x-height
SCALE_LINES = 8            # lines used to choose the size
KNOWN_SHARE = 0.8          # share of the characters of a line that the library must hold; the others are not checked
MAX_ATOMS = 400            # more pieces in one line are a drawing
TEMPLATES = 8              # letters per character that are compared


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


def word_costs(found, shape, words, kinds, known):
    """[(mean cost per piece of ink, how much of it the best character for every letter would save)] of the words on one line.
    Characters that the library does not hold cannot be compared and are left out."""
    s, e, parts = found
    out, at = [], 0
    for w in words[s:e]:
        P = parts[at:at + len(w)]; at += len(w)
        see = [(a, b, kinds.index(c)) for (a, b), c in zip(P, w) if c in known]
        n = max(sum(b - a for a, b, _ in see), 1)
        cost = sum((b - a) * shape[a, b - a, c] for a, b, c in see) / n
        out.append((cost, cost - sum((b - a) * shape[a, b - a].min() for a, b, _ in see) / n))
    return out


def gaps_agree(found, ln, words, gap):
    """Do the wide gaps of the ink lie where the text has its spaces? A word that is only in the ink leaves a gap inside a word."""
    s, e, parts = found
    first = set(np.cumsum([len(w) for w in words[s:e]])[:-1].tolist())
    spaces = {parts[j][0] for j in first}
    inside = [g for i, g in enumerate(ln.gap) if i and i not in spaces]
    return all(ln.gap[i] > 0.6 * gap for i in spaces) and max(inside, default=0.0) < 1.5 * gap


def align(pages, words, glyphs):
    """pages: {page: strokes}; words: the text; glyphs: a glyph library of the writer.
    Returns (lines, xheight in pt). Every line of ink is in it: {page, strokes (indices), text, why}; why is None for a line that
    is used, else the reason why it is skipped (text is then None)."""
    rows = [(p, idx) for p in sorted(pages) for idx in find_lines(pages[p])]
    report = [{'page': p, 'strokes': idx, 'text': None, 'why': None} for p, idx in rows]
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
    fits = [word_costs(f, s, words, kinds, known) if f else [] for f, s in zip(found, shapes)]
    for (r, ln), f, cost in zip(todo, found, fits):
        if struck(ln.strokes, ln.idx, xh):
            r['why'] = 'crossed out or underlined'
        elif f is None:
            r['why'] = 'no part of the text fits'
        elif np.mean([c in known for w in words[f[0]:f[1]] for c in w]) < KNOWN_SHARE:
            r['why'] = 'too many characters that the profile does not have'
        elif any(c > WORD_LIMIT or more > WORD_REGRET for c, more in cost):
            r['why'] = 'a word does not fit the text'
        elif not gaps_agree(f, ln, words, gap):
            r['why'] = 'the gaps do not fit the words'
        else:
            r['text'] = ' '.join(words[f[0]:f[1]])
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
