"""Build the glyph library from a written sample sheet v2 (sentences with known text).

Usage:
    python3 build_glyphs_v2.py --pdf written.pdf --manifest sheet.json --out glyphs.json [--report report.json]
    several sheets: repeat --pdf and --manifest in the same order; the variants of all sheets are pooled

Steps: strokes -> characters (segment_v2.py) -> per-line baseline (fit through the bottoms of letters without descender)
-> size normalisation (x-height = 0.42 em, like sample sheet v1) -> drop outliers -> up to 8 varied variants per character
(farthest-point choice on a small ink raster; the command line keeps every occurrence) -> glyph JSON in the same format as v1, plus a "pos" tag
(initial / medial / final / single) per variant. The report lists coverage per character and the measured proportions
(capital / x-height, ascender / x-height), which sample sheet v1 could not measure (known issues A3, A5).

Not yet applied: rules R3 and R5 of docs/rules.md (they were calibrated on sheet v1) -- see docs/known-issues.md.
"""
import argparse
import json
import os
import unicodedata
from collections import Counter

import numpy as np

import pdf_strokes
from segment_v2 import segment, agreement_gate, fitted_groups
from cut_checks import settle_borders, strip_specks
from shapes import points_along, raster
from scan_strokes import pages_from_scan
import experimental
import cut_defects

XH_EM = 0.42                       # x-height in em (same as sheet v1)
XH_CHARS = 'acemnorsuvwxz'
NO_DESC = set('abcdehiklmnorstuvwxzABCDEFGHIKLMNOPRSTUVWXYZ0126 8äöü')
MAX_VARIANTS = 8
OUTLIER = (0.6, 1.6)               # height relative to the median of the same character (assumption)
BEAR, MINADV, RDP_EPS, NARROW = 0.025, 0.2, 0.0035, 0.9


def rdp(P, eps):
    if len(P) < 3:
        return P
    a, b = P[0], P[-1]
    ab = b - a
    n = np.hypot(*ab)
    d = np.abs(ab[0] * (P[:, 1] - a[1]) - ab[1] * (P[:, 0] - a[0])) / n if n > 1e-9 else np.hypot(*(P - a).T)
    i = d.argmax()
    if d[i] > eps:
        return np.vstack([rdp(P[:i + 1], eps)[:-1], rdp(P[i:], eps)])
    return np.vstack([a, b])


def line_baselines(occ):
    """Fit a baseline y = m*x + b per line from the bottoms of letters without descender; fall back to the ruled line."""
    fits = {}
    for li in {o['line'] for o in occ}:
        pts = [(np.concatenate(o['strokes'])[:, 0].mean(), np.concatenate(o['strokes'])[:, 1].max())
               for o in occ if o['line'] == li and o['char'] in NO_DESC and o['char'].isalnum()]
        if len(pts) >= 6:
            x, y = np.array(pts).T
            m, b = np.polyfit(x, y, 1)
            res = y - (m * x + b)
            k = np.abs(res) <= max(np.abs(res).std() * 1.5, 0.5)
            if k.sum() >= 4:
                m, b = np.polyfit(x[k], y[k], 1)
            if abs(m) < 0.15:                  # a page-wide slope beyond ~8 degrees is not handwriting drift
                fits[li] = (m, b)
                continue
        base = next(o['baseline'] for o in occ if o['line'] == li)
        fits[li] = (0.0, base)
    return fits


def normalise(occ):
    """Return occurrences with strokes in em units: x from the glyph's left edge, y = 0 at the baseline, up is negative."""
    fits = line_baselines(occ)
    # x-height is measured from the *line baseline at the glyph*, so tilt of the whole line is removed
    hs = []
    for o in occ:
        if o['char'] in XH_CHARS:
            a = np.concatenate(o['strokes'])
            m, b = fits[o['line']]
            hs.append(m * a[:, 0].mean() + b - a[:, 1].min())
    xh_pt = float(np.median(hs))
    sc = XH_EM / xh_pt
    out = []
    for o in occ:
        m, b = fits[o['line']]
        a = np.concatenate(o['strokes'])
        x0 = a[:, 0].min()
        ys = m * a[:, 0].mean() + b
        S = [np.stack([(s[:, 0] - x0) * sc, (s[:, 1] - ys) * sc], 1) for s in o['strokes']]
        out.append({**o, 'strokes': S})
    return out, sc, xh_pt


def pick_varied(items, k):
    """Choose up to k items that differ most (farthest-point sampling, start at the one closest to the mean)."""
    if len(items) <= k:
        return items
    R = np.array([raster(it['strokes']) for it in items])
    chosen = [int(np.argmin(((R - R.mean(0)) ** 2).sum(1)))]
    d = ((R - R[chosen[0]]) ** 2).sum(1)
    while len(chosen) < k:
        n = int(np.argmax(d)); chosen.append(n)
        d = np.minimum(d, ((R - R[n]) ** 2).sum(1))
    return [items[i] for i in chosen]


def drop_shape_outliers(items, k=2.5, min_items=5):
    """Remove occurrences whose shape is far from the typical shape of the same character (likely mis-assigned strokes).
    Distance = L2 between small ink rasters; limit = median + k * MAD of the distances to the medoid (assumption)."""
    if len(items) < min_items:
        return items
    R = np.array([raster(it['strokes']) for it in items])
    D = ((R[:, None] - R[None]) ** 2).sum(2)
    med = int(np.argmin(D.sum(1)))
    d = D[med]
    mad = np.median(np.abs(d - np.median(d))) or 1e-9
    return [it for it, x in zip(items, d) if x <= np.median(d) + k * 1.4826 * mad]


def pack(strokes, join_in=None, join_out=None, narrow=NARROW):
    """Glyph JSON of one occurrence. join_in / join_out: index of the stroke whose first / last point runs on into the
    previous / next letter (stored as 'ji' / 'jo', so the renderer can join letters the way the writer did)."""
    strokes = [s * np.array([narrow, 1.0]) for s in strokes]
    a = np.concatenate(strokes)
    x0, x1 = a[:, 0].min(), a[:, 0].max()
    w = x1 - x0
    adv = max(w + 2 * BEAR, MINADV)
    off = (adv - w) / 2 - x0
    ss = []
    for s in strokes:
        q = s.copy(); q[:, 0] += off
        q = rdp(q, RDP_EPS) if len(q) > 3 else q
        ss.append([[round(float(x), 3), round(float(y), 3)] for x, y in q])
    g = {'adv': round(float(adv), 3), 's': ss}
    if join_in is not None:
        g['ji'] = int(join_in)
    if join_out is not None:
        g['jo'] = int(join_out)
    return g


BANDS = (-1.1, 0.4, 0.05)          # em: ink profile bands from above the capitals to below the descenders (as engine/shape.js)
MIN_AREA_BANDS = 3                 # ignore isolated stroke intersections; area needs a small, reliable contour sample


def ink_profile(strokes):
    """Leftmost and rightmost centre-line x per horizontal band (em), strokes densified to 0.015 em steps."""
    y0, y1, bh = BANDS
    n = int(round((y1 - y0) / bh))
    L, R = np.full(n, np.inf), np.full(n, -np.inf)
    for st in strokes:
        st = np.asarray(st, float)
        pts = st[:1]
        if len(st) > 1:
            a, b = st[:-1], st[1:]
            num = np.maximum(1, np.ceil(np.hypot(b[:, 0] - a[:, 0], b[:, 1] - a[:, 1]) / 0.015).astype(int)) + 1
            along, first = points_along(a, b, num)
            pts = np.concatenate([pts, np.delete(along, first, axis=0)])
        i = ((pts[:, 1] - y0) // bh).astype(int)
        k = (0 <= i) & (i < n)
        np.minimum.at(L, i[k], pts[k, 0])
        np.maximum.at(R, i[k], pts[k, 0])
    return L, R


def pair_clearances(occ, sc):
    """{(word, ci): clearance in em} for every non-joined pair of neighbouring letters (ci and ci + 1) of a word; the
    quantity of letter_spacing, per pair."""
    fits = line_baselines(occ)
    by_word = {}
    for o in occ:
        if o.get('word') is not None:
            by_word.setdefault(o['word'], []).append(o)
    out = {}
    for w, items in by_word.items():
        items = sorted(items, key=lambda o: o.get('ci', 0))
        prof = []
        for o in items:
            m, b = fits[o['line']]
            a = np.concatenate(o['strokes'])
            ys = m * a[:, 0].mean() + b
            prof.append(ink_profile([np.stack([s[:, 0] * sc, (s[:, 1] - ys) * sc], 1) for s in o['strokes']]))
        for k in range(len(items) - 1):
            a, b = items[k], items[k + 1]
            if b.get('ci', k + 1) != a.get('ci', k) + 1 or (a.get('join_out') is not None and b.get('join_in') is not None):
                continue
            (_, Ra), (Lb, _) = prof[k], prof[k + 1]
            best = np.inf
            for i in range(len(Ra)):
                if np.isfinite(Ra[i]):
                    for j in (i - 1, i, i + 1):
                        if 0 <= j < len(Lb) and np.isfinite(Lb[j]):
                            best = min(best, Lb[j] - Ra[i])
            if np.isfinite(best):
                out[(w, a.get('ci', k))] = float(best)
    return out


def letter_spacing(occ, sc, xh_em=XH_EM, samples=False):
    """How the writer spaces neighbouring characters inside a word, from aligned occurrences (strokes in pt).

    clearance: the smallest horizontal distance between the centre lines of two neighbouring letters, over bands of equal
    height (and the bands next to them), used by the renderer as a collision guard; in x-heights. `area` measures positive
    whitespace between the profiles, weighted more strongly in the x-height band. Pair and side statistics require at
    least three observations from two word contexts. join_rate: share of neighbouring pairs written in one stroke.
    samples=True returns (summary, clearance values)."""
    fits = line_baselines(occ)
    by_word = {}
    for o in occ:
        if o.get('word') is not None:
            by_word.setdefault(o['word'], []).append(o)
    clear, joined, pairs, pclear = [], 0, 0, []
    punct_pairs = {}
    punct_enclosures = {}
    area_gaps, area_pairs, area_after, area_before = [], {}, {}, {}
    word_chars, word_lines, edge_gaps, word_dimensions = {}, {}, {}, {}
    for w, items in by_word.items():
        items = sorted(items, key=lambda o: o.get('ci', 0))
        context = ''.join(o['char'] for o in items)
        word_chars[w] = [o['char'] for o in items]
        word_lines[w] = (items[0].get('page'), items[0].get('line'))
        edge_gaps[w] = {}
        word_dimensions[w] = {}
        prof = []
        for o in items:
            m, b = fits[o['line']]
            a = np.concatenate(o['strokes'])
            ys = m * a[:, 0].mean() + b
            S = [np.stack([s[:, 0] * sc, (s[:, 1] - ys) * sc], 1) for s in o['strokes']]
            prof.append(ink_profile(S))
            points = np.concatenate(S)
            word_dimensions[w][o.get('ci', len(prof) - 1)] = {
                'top': float(-points[:, 1].min() / xh_em),
                'bottom': float(points[:, 1].max() / xh_em),
                'width': float((points[:, 0].max() - points[:, 0].min()) / xh_em),
            }
        for k in range(len(items) - 1):
            a, b = items[k], items[k + 1]
            if b.get('ci', k + 1) != a.get('ci', k) + 1:
                continue
            punct = not (a['char'].isalnum() and b['char'].isalnum())
            if punct and (a['char'].isspace() or b['char'].isspace()):
                continue
            if not punct:
                pairs += 1
            if a.get('join_out') is not None and b.get('join_in') is not None:
                if not punct:
                    joined += 1
                continue
            (_, Ra), (Lb, _) = prof[k], prof[k + 1]
            best, area_sum, area_weight, area_bands = np.inf, 0.0, 0.0, 0
            for i in range(len(Ra)):
                if not np.isfinite(Ra[i]):
                    continue
                for j in (i - 1, i, i + 1):
                    if 0 <= j < len(Lb) and np.isfinite(Lb[j]):
                        best = min(best, Lb[j] - Ra[i])
                if np.isfinite(Lb[i]):
                    area_bands += 1
                    y = BANDS[0] + (i + 0.5) * BANDS[2]
                    weight = 1.0 if -xh_em <= y <= 0 else 0.25
                    area_sum += max(0.0, Lb[i] - Ra[i]) * weight
                    area_weight += weight
            if np.isfinite(best):
                gap = best / xh_em
                edge_gaps[w][a.get('ci', k)] = gap
                if punct:
                    pclear.append(gap)
                    punct_pairs.setdefault((a['char'], b['char']), []).append((context, gap))
                else:
                    clear.append(gap)
                    if area_bands >= MIN_AREA_BANDS and area_weight:
                        area_gap = area_sum / area_weight / xh_em
                        area_gaps.append((context, area_gap))
                        area_pairs.setdefault((a['char'], b['char']), []).append((context, area_gap))
                        area_after.setdefault(a['char'], []).append((context, area_gap))
                        area_before.setdefault(b['char'], []).append((context, area_gap))

    open_to_close = {'(': ')', '[': ']', '{': '}', '„': '“', '‚': '‘', '“': '”', '‘': '’', '"': '"', "'": "'"}
    close_to_open = {close: opening for opening, close in open_to_close.items()}
    words_by_line = {}
    for word, line in word_lines.items():
        words_by_line.setdefault(line, []).append(word)
    for words in words_by_line.values():
        words.sort(key=lambda word: word[1] if isinstance(word, tuple) and len(word) > 1 else str(word))
        sequence = []
        for word in words:
            chars = word_chars[word]
            letters = [i for i, char in enumerate(chars) if char.isalnum()]
            if not letters:
                continue
            first, last = letters[0], letters[-1]
            sequence.extend((char, word, i, i < first, i > last) for i, char in enumerate(chars))
            sequence.append((' ', None, None, False, False))
        stack = []
        for i, (char, word, ci, before, after) in enumerate(sequence):
            if before and char in open_to_close:
                stack.append((char, word, ci, i))
            if after and char in close_to_open and stack and stack[-1][0] == close_to_open[char]:
                opening, open_word, open_ci, open_index = stack.pop()
                open_gap = edge_gaps.get(open_word, {}).get(open_ci)
                close_gap = edge_gaps.get(word, {}).get(ci - 1)
                context = ''.join(item[0] for item in sequence[open_index + 1:i]).strip()
                open_dimensions = word_dimensions.get(open_word, {}).get(open_ci)
                close_dimensions = word_dimensions.get(word, {}).get(ci)
                if open_gap is not None and close_gap is not None and context and open_dimensions and close_dimensions:
                    punct_enclosures.setdefault((opening, char), []).append(
                        (context, open_gap, close_gap, open_dimensions, close_dimensions))

    v = np.array(clear)
    q = lambda p: round(float(np.percentile(v, p)), 4) if len(v) else None
    def context_group(values, quantiles=False):
        samples = np.array([gap for _, gap in values])
        contexts = len({context for context, _ in values})
        if len(samples) < 3 or contexts < 2:
            return None
        out = {'n': len(samples), 'contexts': contexts, 'median': round(float(np.median(samples)), 4)}
        if quantiles:
            out['quantiles'] = [round(float(x), 4) for x in np.percentile(samples, np.linspace(0, 100, 11))]
        return out

    area_values = [gap for _, gap in area_gaps]
    area = {
        'n': len(area_values),
        'contexts': len({context for context, _ in area_gaps}),
        'median': round(float(np.median(area_values)), 4) if area_values else None,
        'quantiles': [round(float(x), 4) for x in np.percentile(area_values, np.linspace(0, 100, 21))]
                     if len(area_values) >= 20 else None,
        'by_pair': {f'{a}>{b}': stats for (a, b), values in sorted(area_pairs.items())
                    if (stats := context_group(values, quantiles=True)) is not None},
        'after': {ch: stats for ch, values in sorted(area_after.items())
                  if (stats := context_group(values)) is not None},
        'before': {ch: stats for ch, values in sorted(area_before.items())
                   if (stats := context_group(values)) is not None},
    }
    res = {'unit': 'x-height', 'n': int(len(v)), 'pairs': pairs, 'join_rate': round(joined / pairs, 4) if pairs else None,
            'clearance': {'median': q(50), 'q1': q(25), 'q3': q(75), 'p05': q(5), 'p95': q(95),
                          'mean': round(float(v.mean()), 4) if len(v) else None,
                          'sd': round(float(v.std()), 4) if len(v) else None,
                          'quantiles': [round(float(x), 4) for x in np.percentile(v, np.linspace(0, 100, 21))] if len(v) >= 20 else None}}
    res['area'] = area
    punct_by_pair = {
        f'{a}>{b}': stats for (a, b), values in sorted(punct_pairs.items())
        if (stats := context_group(values, quantiles=True)) is not None
    }
    def enclosure_group(values):
        contexts = len({context for context, *_ in values})
        if len(values) < 3 or contexts < 2:
            return None
        ordered = sorted(values, key=lambda value: value[1])
        indices = np.rint(np.linspace(0, len(ordered) - 1, 11)).astype(int)
        metrics = ('openTop', 'closeTop', 'openBottom', 'closeBottom', 'openWidth', 'closeWidth')
        def metric(value, key):
            _, _, _, opening, closing = value
            return {
                'openTop': opening['top'], 'closeTop': closing['top'],
                'openBottom': opening['bottom'], 'closeBottom': closing['bottom'],
                'openWidth': opening['width'], 'closeWidth': closing['width'],
            }[key]

        samples = {
            key: [metric(ordered[i], key) for i in indices]
            for key in metrics
        }
        deltas = {
            'topDelta': [c - o for o, c in zip(samples['openTop'], samples['closeTop'])],
            'bottomDelta': [c - o for o, c in zip(samples['openBottom'], samples['closeBottom'])],
            'heightDelta': [
                (ct + cb) - (ot + ob)
                for ot, ct, ob, cb in zip(
                    samples['openTop'], samples['closeTop'], samples['openBottom'], samples['closeBottom'])
            ],
            'widthDelta': [c - o for o, c in zip(samples['openWidth'], samples['closeWidth'])],
        }
        ranges = {}
        for key in (*metrics, *deltas):
            values_for_metric = [metric(value, key) for value in values] if key in metrics else [
                ({'topDelta': v[4]['top'] - v[3]['top'],
                  'bottomDelta': v[4]['bottom'] - v[3]['bottom'],
                  'heightDelta': (v[4]['top'] + v[4]['bottom']) - (v[3]['top'] + v[3]['bottom']),
                  'widthDelta': v[4]['width'] - v[3]['width']}[key])
                for v in values
            ]
            ranges[key] = [round(float(x), 4) for x in np.percentile(values_for_metric, [5, 95])]
        return {
            'n': len(values),
            'contexts': contexts,
            'open': [round(ordered[i][1], 4) for i in indices],
            'close': [round(ordered[i][2], 4) for i in indices],
            'form': {
                **{key: [round(float(x), 4) for x in values] for key, values in samples.items()},
                **{key: [round(float(x), 4) for x in values] for key, values in deltas.items()},
                'ranges': ranges,
            },
        }

    punct_by_enclosure = {
        f'{opening}>{closing}': stats for (opening, closing), values in sorted(punct_enclosures.items())
        if (stats := enclosure_group(values)) is not None
    }
    if len(pclear) >= 8 or punct_by_pair or punct_by_enclosure:
        # Punctuation keeps a pooled clearance fallback plus ordered pairs when distinct word contexts support them.
        res['punct'] = {
            'n': len(pclear),
            'median': round(float(np.median(pclear)), 4) if pclear else None,
            'quantiles': [round(float(x), 4) for x in np.percentile(pclear, np.linspace(0, 100, 11))]
                         if len(pclear) >= 8 else None,
            'by_pair': punct_by_pair,
            'by_enclosure': punct_by_enclosure,
        }
    return (res, v) if samples else res


def build(occ, max_variants=MAX_VARIANTS, max_cost=None, narrow=NARROW, links=False, rejected=()):
    """max_variants: variants kept per character (farthest-point choice); None keeps every occurrence that passed the
    outlier checks, so letter shapes appear as often as the writer used them.
    max_cost: occurrences whose alignment cost (align_v2) is higher are not used as variants (they still count for the
    measurements); a word is accepted up to the alignment limit, but its least certain letters may be cut wrongly.
    narrow: horizontal scale of the glyphs (0.9 was set by eye early on; 1.0 keeps the writer's proportions).
    links: give every variant an id and, where the next letter of the same source word is a variant too, its id ('nx')
    and the clearance between the two in em ('ng'), so the renderer can continue a source word (unit selection).
    rejected: cuts that the agreement gate (segment_v2.agreement_gate) removed before the build. They only appear in the
    report: 'gate_rejected' per character, and 'found' counts them too (found = passed the gate + rejected)."""
    norm, sc, xh_pt = normalise(occ)
    by = {}
    for o in norm:
        by.setdefault(o['char'], []).append(o)
    report = {'scale_em_per_pt': sc, 'xheight_pt': xh_pt, 'chars': {}, 'proportions': {}}
    out, ids = {}, {}
    gate_rej = {}
    for o in rejected:
        gate_rej[o['char']] = gate_rej.get(o['char'], 0) + 1
    for ch, items in by.items():
        if max_cost is not None:
            items = [o for o in items if o.get('cost') is None or o['cost'] <= max_cost]
            if not items:
                continue
        h = np.array([np.concatenate(o['strokes'])[:, 1].max() - np.concatenate(o['strokes'])[:, 1].min() for o in items])
        med = float(np.median(h))
        keep = [o for o, hh in zip(items, h) if med > 0 and OUTLIER[0] <= hh / med <= OUTLIER[1]] if len(items) > 2 else items
        keep = drop_shape_outliers(keep)
        chosen = keep if max_variants is None else pick_varied(keep, max_variants)
        out[ch] = []
        for o in chosen:
            g = pack(o['strokes'], o.get('join_in'), o.get('join_out'), narrow); g['pos'] = o['pos']
            out[ch].append(g)
            if links and o.get('word') is not None:
                ids[(o['word'], o.get('ci'))] = g
        report['chars'][ch] = {'found': len(items) + gate_rej.get(ch, 0), 'kept': len(keep), 'variants': len(chosen),
                               'gate_rejected': gate_rej.get(ch, 0)}
    for ch, n in gate_rej.items():                   # every cut of this character was rejected
        report['chars'].setdefault(ch, {'found': n, 'kept': 0, 'variants': 0, 'gate_rejected': n})

    def med_top(chars):
        v = [-np.concatenate(o['strokes'])[:, 1].min() for c in chars for o in by.get(c, [])]
        return float(np.median(v)) if v else None
    cap, asc = med_top('BDEFHKLMNPRTUVWXZ'), med_top('bdfhklt')
    report['proportions'] = {'capital_height_em': cap, 'ascender_height_em': asc, 'x_height_em': XH_EM,
                             'capital_over_xheight': cap / XH_EM if cap else None,
                             'ascender_over_xheight': asc / XH_EM if asc else None}
    report['letter_spacing'] = letter_spacing(occ, sc)
    report['cut_defects'] = cut_defects.count(occ)       # of the cuts that reached the build, i.e. after the agreement gate
    if links:
        for n, g in enumerate(ids.values()):
            g['id'] = n
        gaps = pair_clearances(occ, sc)
        for (w, ci), g in ids.items():
            nxt = ids.get((w, ci + 1)) if ci is not None else None
            if nxt is not None:
                g['nx'] = nxt['id']
                if (w, ci) in gaps:
                    g['ng'] = round(gaps[(w, ci)] * narrow, 4)
    return out, report


def rest_drift_sd(drift, glyphs):
    """The sd of the drift (measure_layout) that is left for the renderer. A cut stands on the straight line fitted to its
    written line, so the height of its bottom already varies with the drift and the jitter of its place. Adding the whole
    measured drift again moves the letters more than the writer does. The variance of the cuts is therefore taken off:
    rest = sill + nugget - cuts. None without a drift or with fewer than 30 cuts."""
    low = [max(y for s in v['s'] for _, y in s) / XH_EM for ch, vs in glyphs.items() if ch in NO_DESC and ch.isalnum() for v in vs]
    if not drift or len(low) < 30:
        return None
    return round(float(np.sqrt(max(drift['sill'] + drift['nugget'] - np.var(low), 0.0))), 4)


def pages_from_capture(fn):
    """Strokes per page from the iPad capture page (penclone capture): points [x, y, t, pressure, tiltX, tiltY] in pt,
    y down from the page top - the same coordinates as a PDF export, so the rest of the pipeline is unchanged."""
    data = json.load(open(fn, encoding='utf-8'))
    if data.get('format') != 'penclone-capture':
        raise ValueError(f'{fn} is not a penclone capture file')
    return {int(p): [np.array([[q[0], q[1]] for q in s], float) for s in strokes if len(s) >= 1]
            for p, strokes in data['pages'].items()}


def pages_from_pdf(pdf, n_pages, manifest=None):
    """Strokes per page from vector PDFs, raster sample sheets, or penclone captures."""
    if pdf.lower().endswith('.json'):
        return pages_from_capture(pdf)
    if not pdf.lower().endswith('.pdf'):
        experimental.require('scan-import')
        return pages_from_scan(pdf, manifest, n_pages)
    res, raster_pages = {}, None
    try:
        read = pdf_strokes.read_pages(pdf, range(1, n_pages + 1))
    except pdf_strokes.PdfReadError as e:
        raise SystemExit(f'cannot read page {e.page} of {os.path.basename(pdf)} as a PDF ({e}); '
                         'export the written pages again as a PDF without a password')
    used = {line['page'] for line in manifest['lines']} if manifest else None
    for p, (strokes, has_image) in read.items():
        if used is not None and p not in used:      # a page taken out of the source (profiles.remove_page): not read
            res[p] = []
            continue
        vector_words = segment({p: strokes}, manifest)[1]['words_ok'] if has_image and manifest else 0
        if manifest is not None and (not strokes or (has_image and not vector_words)):
            if raster_pages is None:
                experimental.require('scan-import', '' if has_image else f'page {p} of the PDF has no pen strokes that penclone can read. '
                                     'Export the pages you wrote on (not the empty sheet), with the pen strokes as vector lines. '
                                     'If it is a scan: ')
                raster_pages = pages_from_scan(pdf, manifest, n_pages)
            res[p] = raster_pages.get(p, [])
        else:
            res[p] = strokes
    return res


def xheight_pt(occ):
    """Median x-height in pt of one sheet's occurrences (as normalise measures it), or None without x-height letters."""
    if not any(o['char'] in XH_CHARS for o in occ):
        return None
    return normalise(occ)[2]


OWN_TEMPLATES = 8                  # letters per character used as templates when there is no alphabet sheet (assumption)


def sheet_occurrences(pdf, man, templates=None, limit=0.9, gate=True, combined=False):
    """Segment one written sheet into letters; with templates a strict first pass gives the size for the aligned second pass.
    With templates and gate=True the aligned cuts must agree with the strict cuts: first letters whose ink differs are settled
    (cut_checks.settle_borders), then the places are compared (segment_v2.agreement_gate); the result
    then carries the rejected cuts in stats['gate_rejected']. Without templates there is only one segmentation and no gate."""
    pages = pages_from_pdf(pdf, max(l['page'] for l in man['lines']), man)
    return cut_letters(pages, man, json.load(open(templates, encoding='utf-8')) if templates else None, limit, gate,
                       combined=combined)


FLOAT_XH = 0.35            # x-heights between the bottom of a letter and its usual height (assumption, as in research/line_defects.py)


def floating(occ, sc):
    """For every cut: does this letter or digit stand clearly higher or lower than usual (#145)? The usual height is the median of the
    character or, with fewer than MIN_N cuts, of its base letter (ä: a); without either the cut is not tested."""
    fits = line_baselines(occ)
    bottoms = []
    for o in occ:
        a = np.concatenate(o['strokes'])
        m, b = fits[o['line']]
        bottoms.append((a[:, 1].max() - m * a[:, 0].mean() - b) * sc)
    by = {}
    for o, y in zip(occ, bottoms):
        by.setdefault(o['char'], []).append(y)
    usual = {c: float(np.median(v)) for c, v in by.items() if len(v) >= cut_defects.MIN_N}
    ref = [usual.get(o['char'], usual.get(unicodedata.normalize('NFD', o['char'])[0])) for o in occ]
    return [o['char'].isalnum() and r is not None and abs(y - r) > FLOAT_XH * XH_EM for o, y, r in zip(occ, bottoms, ref)]


MIN_ODD = 8                # cuts of a character needed for the two limits below (assumption)
NARROW = 0.35              # width below this share of the character's median: a piece of the letter (assumption)
RARE_PARTS = 0.1           # more strokes than usual, in at most this share of the character's cuts: foreign ink (assumption)


def odd_cuts(occ):
    """For every cut: is this letter or digit only a piece (far too narrow), or does it hold a stroke that the writer's other cuts of
    the character do not have (#159)? Needs MIN_ODD cuts of the character. A shape distance to the other cuts was tried instead: it
    mostly picks sound but unusual letters."""
    by = {}
    for o in occ:
        a = np.concatenate(o['strokes'])
        by.setdefault(o['char'], []).append((float(np.ptp(a[:, 0])), len(o['strokes'])))
    out = []
    for o in occ:
        all_cuts = by[o['char']]
        if not o['char'].isalnum() or len(all_cuts) < MIN_ODD:
            out.append(False)
            continue
        width, parts = float(np.ptp(np.concatenate(o['strokes'])[:, 0])), len(o['strokes'])
        counts = [n for _, n in all_cuts]
        rare = sum(n >= parts for n in counts) <= RARE_PARTS * len(counts) and parts > np.median(counts)
        out.append(bool(rare or width < NARROW * np.median([w for w, _ in all_cuts])))
    return out


def clean_cuts(occ, T, sc):
    """The letters of the combined library (#65) among settled cuts: (kept, rejected). A cut is kept when the counters find no
    defect in it (cut_defects), it stands at its usual height (floating) and is neither a piece nor holds foreign ink (odd_cuts), or when it is joined to its neighbour and no pen lift explains the ink as well (joins). The
    agreement gate would drop every word with joined letters and with it a part of the writer's own variation."""
    from joins import confirm, joined_cuts
    occ = confirm(occ, T, sc)
    pairs = joined_cuts(occ)
    ok = [not (bad or off or odd) or (o['word'], o['ci']) in pairs
          for o, bad, off, odd in zip(occ, cut_defects.classify(occ), floating(occ, sc), odd_cuts(occ))]
    return [o for o, k in zip(occ, ok) if k], [o for o, k in zip(occ, ok) if not k]


def cut_letters(pages, man, templates=None, limit=0.9, gate=True, lines=None, combined=False):
    """sheet_occurrences for strokes that are already read. templates: a glyph library; lines: only these line indices.
    combined: also find the letters of the combined library, stats['combined'] = clean_cuts(...). Without templates, the letters
    that cluster counting cut without a defect are the templates of that second pass, so a profile without an alphabet
    sheet gets its library in the same way."""
    occ, stats = segment(pages, man, lines=lines)
    clean = lambda cuts, xh: strip_specks(cuts, xh)[0] if xh else cuts
    xh = xheight_pt(occ)
    if xh is None and man.get('sheet') == 'notes':
        raise SystemExit('the notes have too few separate letters to measure their size')
    if templates:
        from align_v2 import Templates
        sc = normalise(occ)[1]                      # size from the strictly matched words
        print(f'strict pass: {stats["words_ok"]}/{stats["words"]} words, scale {sc:.4f} em/pt')
        T = Templates(templates)
        words = fitted_groups(pages, man, T, sc, lines)
        occ, stats = segment(pages, man, T, sc, limit, lines=lines, groups=words)
        print(f'aligned pass: {stats["words_ok"]}/{stats["words"]} words')
        if gate:
            strict = segment(pages, man, lines=lines, groups=words)[0]
            occ, strict = clean(occ, xh), clean(strict, xh)
            occ, unsettled = settle_borders(occ, strict, T, line_baselines(occ), sc)
            if man.get('sheet') == 'notes':          # the text may have a typing error: the ink has to look like the letter
                from notes import clear_letters
                occ, unclear = clear_letters(occ, pages, man, templates, sc)
                unsettled += unclear
            if combined:
                kept, dropped = clean_cuts(occ, T, sc)
            occ, rejected = agreement_gate(occ, strict)
            rejected += unsettled
            stats['gate_rejected'] = rejected
            print(f'agreement gate: {len(occ)} of {len(occ) + len(rejected)} cuts kept')
            if combined:
                stats['combined'] = kept, dropped + unsettled
            return occ, stats
    occ = clean(occ, xh)
    if combined and not templates and xh:
        own = own_templates(occ)
        if own:
            stats['combined'] = cut_letters(pages, man, own, limit, lines=lines, combined=True)[1]['combined']
    return occ, stats


def own_templates(occ):
    """A small library of the cuts without a defect: the templates of a writer without an alphabet sheet."""
    return build([o for o, bad in zip(occ, cut_defects.classify(occ)) if not bad], OWN_TEMPLATES, narrow=1.0)[0]


def merge_sheets(sheets):
    """sheets: [(occurrences, stats, manifest)] of several written sheets -> (occurrences, stats, x-heights in pt).
    A single sheet passes through unchanged. Further sheets are scaled to the x-height of the first (a writer's size
    differs between sessions), and their line and page numbers continue after the previous sheets, so every word and line
    stays distinct and the build treats all sheets as one long sheet."""
    if len(sheets) == 1:
        return sheets[0][0], sheets[0][1], [None]
    xhs = [xheight_pt(occ) for occ, _, _ in sheets]
    ref = next((x for x in xhs if x), None)
    merged, stats = [], {'lines': 0, 'words': 0, 'words_ok': 0, 'chars': 0, 'skipped': []}
    line_off = page_off = 0
    for (occ, st, man), xh in zip(sheets, xhs):
        k = ref / xh if xh and ref else 1.0
        for o in occ:
            q = dict(o, line=o['line'] + line_off, page=o['page'] + page_off,
                     strokes=[np.asarray(s) * k for s in o['strokes']], baseline=o['baseline'] * k)
            if o.get('word') is not None:
                q['word'] = (o['word'][0] + line_off, o['word'][1])
            merged.append(q)
        for key in ('lines', 'words', 'words_ok', 'chars'):
            stats[key] += st[key]
        stats['skipped'] += [(li + line_off, why) for li, why in st['skipped']]
        if 'gate_rejected' in st:
            stats.setdefault('gate_rejected', []).extend(st['gate_rejected'])
        line_off += len(man['lines'])
        page_off += max(l['page'] for l in man['lines'])
    return merged, stats, xhs


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--pdf', required=True, action='append',
                    help='sample sheet: vector PDF, scanned PDF/image, or penclone capture JSON (repeat for several sheets)')
    ap.add_argument('--manifest', required=True, action='append', help='sheet.json written by make_sheet.py (one per --pdf)')
    ap.add_argument('--templates', help='glyph JSON used as templates to align joined letters (e.g. a sheet-v1 glyphs.json)')
    ap.add_argument('--limit', type=float, default=0.9, help='largest accepted shape cost of one character with --templates (stricter = cleaner, fewer words)')
    ap.add_argument('--no-gate', action='store_true',
                    help='with --templates, keep every aligned cut (default: keep a cut only if cluster counting cut the same letter at the same place, #63)')
    ap.add_argument('--out', default='glyphs.json')
    ap.add_argument('--report', help='write the coverage report as JSON')
    ap.add_argument('--max-variants', type=int, default=None,
                    help='keep at most this many variants per character (default: every occurrence; docs/paper/realism.md)')
    ap.add_argument('--narrow', type=float, default=1.0, help='horizontal scale of the glyphs (default 1.0: the writer\'s proportions)')
    ap.add_argument('--combined-out', help='also write the sentence letters of the combined library (#65); its spacing goes into --report')
    a = ap.parse_args()
    if len(a.pdf) != len(a.manifest):
        ap.error('give one --manifest for every --pdf')
    sheets = []
    for pdf, manifest in zip(a.pdf, a.manifest):
        man = json.load(open(manifest, encoding='utf-8'))
        if man.get('sheet') == 'notes':
            # notes always pass the agreement gate, with the letters that found their lines (profiles.notes_library)
            if not sheets:
                ap.error('notes need a written sheet before them')
            from notes import library
            alphabet = json.load(open(a.templates, encoding='utf-8')) if a.templates else {}
            occ, st = cut_letters(pages_from_pdf(pdf, 0, man), man, library(alphabet, own_templates(sheets[0][0])), a.limit, combined=bool(a.combined_out))
        else:
            occ, st = sheet_occurrences(pdf, man, a.templates, a.limit, gate=not a.no_gate, combined=bool(a.combined_out))
        sheets.append((occ, st, man))
    occ, stats, xhs = merge_sheets(sheets)
    for li, why in stats['skipped'][:10]:
        print('  skipped line', li, why)
    # every occurrence, unsqueezed, with links to the next letter of the source word (docs/paper/realism.md, I2, B2, B3)
    glyphs, rep = build(occ, a.max_variants, narrow=a.narrow, links=True, rejected=stats.get('gate_rejected', ()))
    rep['segmentation'] = {k: v for k, v in stats.items() if k not in ('skipped', 'gate_rejected', 'combined')} | {'skipped': len(stats['skipped'])}
    if 'gate_rejected' in stats:
        rep['segmentation']['gate_rejected'] = len(stats['gate_rejected'])
    if len(sheets) > 1:
        # per sheet: the size before the sizes were matched (measure_layout.py) and the cuts that passed the gate
        rep['sheets'] = [{'xheight_pt': x, 'letters': dict(sorted(Counter(o['char'] for o in occ).items()))}
                         for x, (occ, _, _) in zip(xhs, sheets)]
    json.dump(glyphs, open(a.out, 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
    if a.combined_out:
        parts = [(st['combined'][0], {**st, 'gate_rejected': st['combined'][1]}, man) if 'combined' in st else (occ, st, man) for occ, st, man in sheets]
        cuts, st, _ = merge_sheets(parts)
        lib, crep = build(cuts, a.max_variants, narrow=a.narrow, links=True, rejected=st.get('gate_rejected', ()))
        for ch, vs in glyphs.items():                # a character that only the first library has is not lost
            lib.setdefault(ch, [{k: x for k, x in v.items() if k not in ('id', 'nx', 'ng')} for v in vs])
        with open(a.combined_out, 'w', encoding='utf-8') as f:
            json.dump(lib, f, separators=(',', ':'), ensure_ascii=False)
        rep['combined'] = {'letters': sum(len(v) for v in lib.values()), 'characters': len(lib), 'xheight_pt': crep['xheight_pt'],
                           'cut_defects': crep['cut_defects'], 'letter_spacing': crep['letter_spacing']}
        print(f'combined library: {rep["combined"]["letters"]} letters of {len(lib)} characters from the sentences')
    if a.report:
        json.dump(rep, open(a.report, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    p = rep['proportions']
    fmt = lambda v: f'{v:.2f}' if v is not None else 'not measured (no such letters on the sheet)'
    print(f'{len(glyphs)} characters; capital/x-height {fmt(p["capital_over_xheight"])}, ascender/x-height {fmt(p["ascender_over_xheight"])}')


if __name__ == '__main__':
    main()
