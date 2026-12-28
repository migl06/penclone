"""Assign the strokes of a written sample sheet v2 to characters (the sentence of every line is known).

Input : strokes per page (pdf_strokes.read_pages) + the manifest written by make_sheet.py.
Output: occurrences, one per character that could be matched safely:
        {char, pos (position in the word: initial|medial|final|single), strokes (pt), baseline (pt), line, page}

Method (print-like writing with separate letters; joined cursive is not supported yet):
  1. strokes -> line by vertical position inside the writing row of the manifest
  2. line  -> words: the k-1 widest horizontal gaps split the line into the k words of the sentence; with templates the whole
     line is aligned to its text instead (fitted_groups)
  3. word  -> characters: strokes with overlapping x-ranges form one character (i-dots, umlaut dots, crossbars);
     small parts left over go to a neighbour, but a dash of the text keeps its own flat stroke, and a double quote, an i, a j
     and an umlaut keep their marks (merge_to)
  4. a word is accepted only if it yields exactly as many characters as expected; otherwise it is skipped and counted.
     Better to lose a word than to learn a wrong letter.
Ruling lines of the template (long straight strokes) are ignored.
"""
import unicodedata

import numpy as np

from svg_strokes import xclusters

SKIP_STRAIGHT_PT = 60          # a stroke of <= 3 points that is at least this long is a ruling line, not handwriting


def is_ruling(s):
    return len(s) <= 3 and np.hypot(*(s[-1] - s[0])) >= SKIP_STRAIGHT_PT


def assign_lines(strokes, lines, row_h):
    """Return {line index: [stroke index]} for the manifest lines of ONE page (list of dicts with baseline/x0/x1).
    Lines of the writer's own notes (notes.py) already name their strokes."""
    if lines and all('strokes' in ln for ln in lines):
        return {i: list(ln['strokes']) for i, ln in enumerate(lines)}
    out = {i: [] for i in range(len(lines))}
    for k, s in enumerate(strokes):
        if is_ruling(s):
            continue
        cy = (s[:, 1].min() + s[:, 1].max()) / 2
        best = min(range(len(lines)), key=lambda i: abs(cy - (lines[i]['baseline'] - 0.4 * row_h)))
        b = lines[best]['baseline']
        if b - 1.1 * row_h <= cy <= b + 0.45 * row_h:
            out[best].append(k)
    return out


DASHES = '-–—'
QUOTES = '"„“”«»'
LOW_SIGNS = '.,:;'
TWIN = 0.4                     # the lower mark of a double quote has at least this share of the height of the other (assumption)
FLAT = 0.5                     # a dash is at most this high, as a share of its width (assumption)
HIGH = 0.25                    # the centre of a dot is above its letter or in this top share of its height, as beside the tip of an Ä (assumption)
DOT = 0.25                     # ink lower than this share of the tallest ink of its word is a dot or a dash, no letter (assumption)
TOUCH = 0.03                   # white between the strokes of one letter, such as the stem and the rest of an M, at most this share of
                               # the tallest ink of the word (assumption; letters stand further apart)
CLEAR_SPLIT = 0.5              # white inside a letter is below this share of the least white between two characters of the word (assumption, #64)


def marks_above(ch):
    """Separate marks that a letter has above its body in print: 1 for i, j and most accents, 2 for ä, ö, ü."""
    if ch in 'ij':
        return 1
    return sum(2 if m in '\u0308\u030b' else 1 for m in unicodedata.normalize('NFD', ch)[1:] if unicodedata.combining(m) == 230)


def merge_to(strokes, clusters, n, small_pt=7.0, chars=None):
    """Merge SMALL clusters (i-dots, accents, umlaut dots) into their neighbour until n clusters remain.
    Only parts smaller than small_pt are merged; merging by gap alone gave wrong letters on real handwriting
    (a with the stem of its neighbour). Returns None if n cannot be reached that way.
    chars: the n characters of the word. The smallest part can be a hyphen instead of an i-dot, and then every letter up to the
    dot gets the ink of the next one (#170). So if the word has flat ink, but a dash of the text does not hold it or a letter is
    nothing but a dot, the parts are merged so that every character gets fitting ink, or the result is None. Only there, large strokes of a capital that touch
    are merged too: a W of three strokes would otherwise shift the letters in the same way.
    A mark is often nearer to the letter beside it than to its own: the second mark of a double quote, the dot of an i or j, the right
    dot of an umlaut (#173). So the parts are merged so that as few marks as possible are missing where the text has these characters.
    A writer who leaves a mark out or draws two in one stroke changes nothing: only a way with fewer missing marks replaces the nearest neighbour.
    If white splits a capital (the stem and the bowl of an R), a sign at the end can make up for the extra part by going to the letter before
    it: the number is right, but the letters after the capital have the ink of their neighbour (#173). So a low sign that holds a letter is
    treated like a dash without its ink: another way, in which touching strokes of any letter may be merged, or None.
    Without such a sign too many parts are left, often because of a w or m (#64). The same search then finds the strokes that touch, but only
    if the white inside the letters is clearly less than the white between all characters of the word (CLEAR_SPLIT); else None."""
    cl = [list(c) for c in clusters]
    height = lambda c: max(strokes[i][:, 1].max() for i in c) - min(strokes[i][:, 1].min() for i in c)
    gap = lambda a, b: max(min(strokes[i][:, 0].min() for i in b) - max(strokes[i][:, 0].max() for i in a), 0)
    while len(cl) > n:
        small = [k for k, c in enumerate(cl) if height(c) < small_pt and len(cl) > 1]
        if not small:
            break
        k = min(small, key=lambda k: height(cl[k]))
        nb = [j for j in (k - 1, k + 1) if 0 <= j < len(cl)]
        j = min(nb, key=lambda j: gap(cl[min(j, k)], cl[max(j, k)]))
        lo, hi = min(j, k), max(j, k)
        cl[lo] = sorted(cl[lo] + cl[hi]); del cl[hi]
    if len(cl) < n or len(cl) > n and not chars:
        return None
    width = lambda c: max(strokes[i][:, 0].max() for i in c) - min(strokes[i][:, 0].min() for i in c)
    flat = lambda c: 0 < width(c) and height(c) <= FLAT * width(c)
    dashed = any(ch in DASHES for ch in chars or ()) and any(flat(c) for c in clusters)
    shifted = any(ch in LOW_SIGNS and _holds_letter(strokes, c, small_pt) for ch, c in zip(chars or (), cl))
    if len(cl) > n:
        return _fitting(strokes, clusters, None, chars, small_pt, height, gap, flat, dashed)
    if dashed or shifted or any(ch in QUOTES or marks_above(ch) for ch in chars or ()):
        return _fitting(strokes, clusters, cl, chars, small_pt, height, gap, flat, dashed)
    return cl


def _holds_letter(strokes, c, small_pt):
    """Whether the ink of a low sign (. , : ;) has a letter in it: a stroke that is not small and reaches higher than another one. The
    long tail of a ; does not, its dot is above it."""
    top, bottom = (np.array([f(strokes[i][:, 1]) for i in c]) for f in (np.min, np.max))
    return bool(np.any((bottom - top >= small_pt) & (top < top.max())))


def _fitting(strokes, clusters, cl, chars, small_pt, height, gap, flat, dashed):
    """The clusters merged so that every character has fitting ink, with the fewest missing marks and then the least white inside the
    characters; cl if it fits and no way has fewer missing marks.
    Without such a way cl, or None if a dash (dashed, merge_to) or a low sign does not fit. cl is None if too many parts were left (merge_to)."""
    tall = max(height(c) for c in clusters)

    def twin(c):
        if len(c) != 2:
            return False
        (t0, b0), (t1, b1) = ((strokes[i][:, 1].min(), strokes[i][:, 1].max()) for i in c)
        return min(b0, b1) > max(t0, t1) and min(b0 - t0, b1 - t1) >= TWIN * max(b0 - t0, b1 - t1)

    def missing(ch, c):
        if ch in QUOTES:
            return int(not twin(c))
        want = marks_above(ch)
        if not want:
            return 0
        body = max(c, key=lambda i: height([i]))
        line = strokes[body][:, 1].min() + HIGH * height([body])
        marks = sum(height([i]) < small_pt and strokes[i][:, 1].min() + height([i]) / 2 < line for i in c if i != body)
        return max(want - marks, 0)

    def fits(ch, c):
        if ch in DASHES:
            return flat(c) or not dashed
        if ch in LOW_SIGNS:
            return not _holds_letter(strokes, c, small_pt)
        return not ch.isalnum() or height(c) >= min(DOT * tall, small_pt)              # a tall ? makes no dot of an n (#173)

    split = cl is None
    wrong = [ch for ch, c in zip(chars, cl or ()) if not fits(ch, c)]
    shifted = split or any(ch in LOW_SIGNS for ch in wrong)
    now = np.inf if split or wrong and (dashed or shifted) else sum(map(missing, chars, cl))
    if not now:
        return cl
    # best[j]: the first j clusters as the characters so far, ((missing marks, white inside the characters), their clusters)
    best = {0: ((0, 0.0), [])}
    for ch in chars:
        step = {}
        for i, ((lost, white), done) in best.items():
            inside = 0.0
            for j in range(i + 1, len(clusters) + 1):
                part = clusters[i:j]
                between = gap(part[-2], part[-1]) if len(part) > 1 else 0.0
                if sum(height(c) >= small_pt for c in part) > 1 and not ((shifted or ch.isupper()) and between <= TOUCH * tall):
                    break
                inside += between
                whole = sorted(k for c in part for k in c)
                if fits(ch, whole):
                    cost = lost + missing(ch, whole), white + inside
                    if j not in step or cost < step[j][0]:
                        step[j] = cost, done + [whole]
        best = step
    (lost, _), way = best.get(len(clusters), ((np.inf, 0.0), None))
    if split and way:
        home = {i: k for k, c in enumerate(way) for i in c}
        large = [c for c in clusters if height(c) >= small_pt]
        inside = [gap(a, b) for a, b in zip(large, large[1:]) if home[a[0]] == home[b[0]]]
        between = [gap(a, b) for a, b in zip(clusters, clusters[1:]) if home[a[0]] != home[b[0]]]
        if inside and between and max(inside) >= CLEAR_SPLIT * min(between):
            return None
    return way if lost < now else cl if now < np.inf else None


def split_words(strokes, idx, n_words):
    """Split the strokes of one line into n_words groups using the widest gaps between character clusters."""
    cl = xclusters(strokes, idx, pad=0.0)
    if n_words == 1:
        return [[i for c in cl for i in c]]
    if len(cl) < n_words:
        return None
    box = lambda c: (min(strokes[i][:, 0].min() for i in c), max(strokes[i][:, 0].max() for i in c))
    gaps = [(box(cl[k + 1])[0] - box(cl[k])[1], k) for k in range(len(cl) - 1)]
    cuts = sorted(k for _, k in sorted(gaps, reverse=True)[:n_words - 1])
    words, start = [], 0
    for k in cuts + [len(cl) - 1]:
        words.append([i for c in cl[start:k + 1] for i in c]); start = k + 1
    return words


def local_baseline(strokes, idx):
    """Baseline function y(x) for one line: median bottom of the 9 nearest characters (most letters have no descender)."""
    cl = xclusters(strokes, idx, pad=0.0)
    xs = np.array([np.mean([strokes[i][:, 0].mean() for i in c]) for c in cl])
    bs = np.array([max(strokes[i][:, 1].max() for i in c) for c in cl])
    def f(x):
        k = np.argsort(np.abs(xs - x))[:9]
        return float(np.median(bs[k]))
    return f


def fitted_groups(pages_strokes, manifest, templates, scale, lines=None):
    """{line index: stroke indices per word}, found by aligning whole lines to their text (cut_checks.fit_words, #124). Lines
    that cannot be aligned are left out. Give the result to segment() for the aligned and the strict pass alike."""
    from cut_checks import fit_words
    out = {}
    for page, st in pages_strokes.items():
        items = [(li, ln) for li, ln in enumerate(manifest['lines']) if ln['page'] == page and (lines is None or li in lines)]
        if not items:
            continue
        for (li, ln), idx in zip(items, assign_lines(st, [ln for _, ln in items], manifest['row_height_pt']).values()):
            g = fit_words(st, idx, ln['text'].split(), templates, local_baseline(st, idx), scale) if idx else None
            if g:
                out[li] = g
    return out


def segment(pages_strokes, manifest, templates=None, scale=None, limit=0.9, mean_limit=1.0, lines=None, merge=True, groups=None):
    """pages_strokes: {page number: list of strokes}. Returns (occurrences, stats).
    With templates (align_v2.Templates) and scale (em per pt) words are aligned by dynamic programming (joined letters
    allowed); without them only words whose stroke groups match the letter count exactly are used.
    Every occurrence also names its word ('word': line, word index) and its joins to the neighbouring letters ('join_in',
    'join_out': index of the stroke whose start / end runs on into the previous / next letter, else None).
    lines: only use these manifest line indices (e.g. a training split); default all.
    merge: put the cut pieces of a letter back together into its pen strokes (align_v2.merge_pieces); False keeps the
    pieces (the behaviour before joins were recorded, kept for comparison).
    groups: {line index: stroke indices per word} from fitted_groups; lines without an entry are split at their widest gaps."""
    if templates is not None:
        from align_v2 import align_word
    occ, stats = [], {'lines': 0, 'words': 0, 'words_ok': 0, 'chars': 0, 'skipped': []}
    row_h = manifest['row_height_pt']
    by_page = {}
    for li, ln in enumerate(manifest['lines']):
        if lines is None or li in lines:
            by_page.setdefault(ln['page'], []).append((li, ln))
    for page, items in by_page.items():
        st = pages_strokes.get(page)
        if st is None:
            continue
        per = assign_lines(st, [ln for _, ln in items], row_h)
        for (li, ln), (j, idx) in zip(items, per.items()):
            words = ln['text'].split()
            stats['lines'] += 1; stats['words'] += len(words)
            if not idx:
                continue
            base_y = local_baseline(st, idx) if templates is not None else None
            word_ink = (groups or {}).get(li) or split_words(st, idx, len(words))
            if word_ink is None:
                stats['skipped'].append((li, 'too few strokes for the words'))
                continue
            for k, (w, g) in enumerate(zip(words, word_ink)):
                chars = [c for c in w]
                if templates is not None:
                    if merge:
                        parts, costs, jn = align_word([st[i] for i in g], chars, templates, base_y, scale, limit,
                                                      mean_limit=mean_limit, joins=True)
                    else:
                        parts, costs = align_word([st[i] for i in g], chars, templates, base_y, scale, limit,
                                                  mean_limit=mean_limit)
                        jn = [{'in': None, 'out': None}] * len(chars) if parts is not None else None
                    if parts is None:
                        stats['skipped'].append((li, f'{w!r}: no good alignment'))
                        continue
                    stats['words_ok'] += 1
                    for ci, (ch, pc) in enumerate(zip(chars, parts)):
                        pos = 'single' if len(chars) == 1 else 'initial' if ci == 0 else 'final' if ci == len(chars) - 1 else 'medial'
                        occ.append({'char': ch, 'pos': pos, 'strokes': pc, 'baseline': ln['baseline'], 'line': li,
                                    'page': page, 'cost': costs[ci], 'word': (li, k), 'ci': ci,
                                    'join_in': jn[ci]['in'], 'join_out': jn[ci]['out']})
                        stats['chars'] += 1
                    continue
                cl = merge_to(st, xclusters(st, g, pad=0.0), len(chars), chars=chars)
                if cl is None:
                    stats['skipped'].append((li, f'{w!r}: fewer clusters than the {len(chars)} characters (joined letters)'))
                    continue
                stats['words_ok'] += 1
                for ci, (ch, c) in enumerate(zip(chars, cl)):
                    # first and last letters of a word are written differently (Srihari et al. 2002, cited by Haines et al.)
                    pos = 'single' if len(chars) == 1 else 'initial' if ci == 0 else 'final' if ci == len(chars) - 1 else 'medial'
                    occ.append({'char': ch, 'pos': pos, 'strokes': [st[i] for i in c], 'baseline': ln['baseline'],
                                'line': li, 'page': page, 'word': (li, k), 'ci': ci, 'join_in': None, 'join_out': None})
                    stats['chars'] += 1
    return occ, stats


GATE_MIN_IOU = 0.6             # boxes of the two cuts of one letter must overlap at least this much (assumption, #63)


def _box(o):
    a = np.concatenate([np.asarray(s, float) for s in o['strokes']])
    return a[:, 0].min(), a[:, 1].min(), a[:, 0].max(), a[:, 1].max()


def _iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(w, 0.0) * max(h, 0.0)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    if union <= 0:                                   # a cut that is a point or a straight line has no area
        return 1.0 if max(abs(x - y) for x, y in zip(a, b)) < 1e-6 else 0.0
    return inter / union


def agreement_gate(aligned, strict, min_iou=GATE_MIN_IOU):
    """Keep a letter cut of the template alignment only if the cluster counting (no templates) cut the same letter of the
    same word at the same place: same character, and the boxes of the two cuts overlap with IoU >= min_iou.
    Both run on the same strokes, so no person has to look at a cut. Words that only the alignment could cut (joined
    letters, where cluster counting finds the wrong number of groups) are rejected as well: the gate trades coverage for
    clean letters (#63); coverage has to come from more written text, not from a looser gate.
    Returns (kept, rejected); the input order is kept, so the result is deterministic."""
    ref = {(o['word'], o['ci']): o for o in strict if o.get('word') is not None}
    kept, rejected = [], []
    for o in aligned:
        r = ref.get((o.get('word'), o.get('ci')))
        ok = r is not None and r['char'] == o['char'] and _iou(_box(o), _box(r)) >= min_iou
        (kept if ok else rejected).append(o)
    return kept, rejected
