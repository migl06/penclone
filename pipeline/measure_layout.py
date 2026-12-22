"""Measure line-level habits from a written sample sheet v2: word gaps, letter gaps, baseline drift, line slope.

Usage:
    python3 measure_layout.py --pdf written.pdf --manifest sheet.json [--out layout.json]
    python3 profiles.py build NAME                  # runs this for the sample-v2 source and writes layout.json

The renderer (engine/layout.js) uses these numbers as its defaults, so spacing and drift come from the writer's own samples
(evidence type 2 in docs/decisions.md) instead of assumptions. All lengths are in x-heights.

Method (sample sheet v2: one known sentence per ruled line):
  * words   : segment_v2.fitted_groups (the line is aligned to its sentence); a line that cannot be aligned is split at its
              k-1 widest gaps into k words. Word gap = white space between the ink of neighbouring words. A line split at
              its gaps is used only if every word of 3 or more letters has a plausible width per letter (within 0.5-2x the line median), so a mis-split line (a gap
              inside a word taken for a word gap) does not distort the result. Letter gap = gap between neighbouring
              ink clusters inside a word (letters whose ink overlaps horizontally count as one cluster).
  * baseline: bottom of every character cluster of at least half an x-height (no dots, commas, dashes); descenders are
              dropped (bottom more than 0.3 x-heights below the median of the 9 nearest clusters). Offsets are
              measured against the ruled line of the sheet; slope = straight-line fit per line.
  * drift   : what is left after removing the line fit is split into a jitter per letter and a slow drift with an
              exponential variogram, gamma(h) = nugget + sill * (1 - exp(-h / range)), fitted by least squares to the
              pooled empirical variogram of all lines (Matheron's estimator; the exponential model is the covariance of
              an Ornstein-Uhlenbeck process, i.e. a random walk pulled back to the line). The glyphs already carry the
              jitter of the letters they were cut from, so the renderer adds only the slow drift (sd = sqrt(sill)).
"""
import argparse
import json
import math
import re

import numpy as np

from segment_v2 import assign_lines, fitted_groups, split_words, local_baseline
from svg_strokes import xclusters


def summary(v, nd=3):
    v = np.asarray(v, float)
    if not len(v):
        return None
    q1, med, q3 = np.percentile(v, [25, 50, 75])
    return {'n': int(len(v)), 'median': round(float(med), nd), 'q1': round(float(q1), nd), 'q3': round(float(q3), nd),
            'mean': round(float(v.mean()), nd), 'sd': round(float(v.std()), nd)}


def robust_summary(v, nd=3):
    """Trim gross line-slope outliers with median/MAD before measuring line variation."""
    a = np.asarray(v, float)
    if len(a) >= 5:
        med = float(np.median(a))
        mad = float(np.median(np.abs(a - med))) * 1.4826
        keep = np.abs(a - med) <= 3.5 * mad if mad > 1e-8 else np.isclose(a, med)
        if keep.sum() >= 3:
            a = a[keep]
    return summary(a, nd)


def fit_variogram(h, g, max_lag=20.0, bin_w=0.5):
    """Fit gamma(h) = nugget + sill * (1 - exp(-h / range)) to binned semivariances (weighted by pair counts)."""
    k = h <= max_lag
    h, g = h[k], g[k]
    edges = np.arange(0, max_lag + bin_w, bin_w)
    idx = np.digitize(h, edges) - 1
    hb, gb, nb = [], [], []
    for b in range(len(edges) - 1):
        m = idx == b
        if m.sum() >= 20:
            hb.append(h[m].mean()); gb.append(g[m].mean()); nb.append(m.sum())
    hb, gb, w = np.array(hb), np.array(gb), np.sqrt(np.array(nb, float))
    best = None
    for r in np.geomspace(0.3, 60, 200):
        A = np.stack([np.ones_like(hb), 1 - np.exp(-hb / r)], 1)
        coef, *_ = np.linalg.lstsq(A * w[:, None], gb * w, rcond=None)
        if (coef < 0).any():
            continue
        err = float(((((A @ coef) - gb) * w) ** 2).sum())
        if best is None or err < best[0]:
            best = (err, r, coef)
    if best is None:
        return None
    _, r, (nug, sill) = best
    return {'model': 'exponential', 'nugget': round(float(nug), 5), 'sill': round(float(sill), 5),
            'range': round(float(r), 3), 'jitter_sd': round(math.sqrt(nug), 4), 'drift_sd': round(math.sqrt(sill), 4),
            'bins': [[round(float(a), 2), round(float(b), 5), int(c)] for a, b, c in zip(hb, gb, nb)]}


def token_kind(t):
    """Classify tokens without retaining their text in profile measurements."""
    operators = {
        '-': 'op:dash', '−': 'op:dash', '–': 'op:dash', '—': 'op:dash',
        '/': 'op:divide', '÷': 'op:divide',
        '*': 'op:multiply', '×': 'op:multiply',
        '+': 'op:add', '=': 'op:relation', '<': 'op:relation', '>': 'op:relation',
        '≤': 'op:relation', '≥': 'op:relation', '≠': 'op:relation',
    }
    if t in operators:
        return operators[t]
    if not re.search(r'\w', t):
        return 'sym'
    return 'num' if re.search(r'\d', t) and not re.search(r'[^\W\d_]', t) else 'word'


def pooled_kind(kind):
    """'mark' for every token without a letter or digit: operators, units such as € and %."""
    return 'mark' if kind == 'sym' or kind.startswith('op:') else kind


def gap_types(typed, word_gaps):
    """Summarise supported directional word-gap classes using line ids as independent contexts. num>mark and mark>num pool every
    sign next to a number; the renderer uses them where the exact pair has too little evidence."""
    typed = dict(typed)
    for (a, b), v in list(typed.items()):
        pair = pooled_kind(a), pooled_kind(b)
        if sorted(pair) == ['mark', 'num']:
            typed[pair] = typed.get(pair, []) + v
    word_word = [gap for _, gap in typed.get(('word', 'word'), [])]
    base = np.median(word_word or word_gaps) if word_word or word_gaps else None
    out = {}
    for (a, b), v in typed.items():
        gaps = [gap for _, gap in v]
        contexts = len({line for line, _ in v})
        if (a, b) != ('word', 'word') and len(gaps) >= 3 and contexts >= 2 and base:
            out[f'{a}>{b}'] = {
                'n': len(gaps), 'contexts': contexts,
                'median': round(float(np.median(gaps)), 3),
                'ratio': round(float(np.median(gaps) / base), 3),
            }
    return out


def vertical_types(typed):
    """Summarise operator baseline offsets relative to adjacent words or numbers."""
    out = {}
    for kind, values in typed.items():
        offsets = [offset for _, offset in values]
        contexts = len({line for line, _ in values})
        if len(offsets) >= 3 and contexts >= 2:
            out[kind] = {
                'n': len(offsets), 'contexts': contexts,
                'median': round(float(np.median(offsets)), 3),
            }
    return out


def capture_motion(data, xh_pt):
    """Summarise time, pressure and tilt from a local penclone capture (or, as a list of (data, x-height) pairs, from several).

    Speeds are in writer x-heights per second. These descriptors are stored for later
    validation; they are not yet used to alter rendered strokes.
    """
    captures = data if isinstance(data, list) else [(data, xh_pt)]
    pressures, tilt_x, tilt_y, speeds = [], [], [], []
    counts = [0, 0, 0]
    for one, xh in captures:
        _motion_samples(one, xh, pressures, tilt_x, tilt_y, speeds, counts)
    valid_points, ignored_points, valid_segments = counts
    return {
        'format': 1,
        'source': 'penclone-capture',
        'valid_points': valid_points,
        'ignored_points': ignored_points,
        'valid_segments': valid_segments,
        'speed_xheights_per_second': summary(speeds),
        'pressure': summary(pressures),
        'tilt_x_deg': summary(tilt_x),
        'tilt_y_deg': summary(tilt_y),
    }


def _motion_samples(data, xh_pt, pressures, tilt_x, tilt_y, speeds, counts):
    if data.get('format') != 'penclone-capture' or not isinstance(data.get('pages'), dict):
        raise ValueError('not a penclone capture file')
    if not math.isfinite(xh_pt) or xh_pt <= 0:
        raise ValueError('x-height must be a positive finite number')
    valid_points = ignored_points = valid_segments = 0
    for strokes in data['pages'].values():
        if not isinstance(strokes, list):
            continue
        for stroke in strokes:
            if not isinstance(stroke, list):
                continue
            points = []
            for point in stroke:
                try:
                    q = [float(point[i]) for i in range(6)]
                except (TypeError, ValueError, IndexError):
                    ignored_points += 1
                    points.append(None)
                    continue
                x, y, t, pressure, tx, ty = q
                if not all(map(math.isfinite, q)) or not 0 <= pressure <= 1:
                    ignored_points += 1
                    points.append(None)
                    continue
                points.append((x, y, t))
                pressures.append(pressure)
                tilt_x.append(tx)
                tilt_y.append(ty)
                valid_points += 1
            for a, b in zip(points, points[1:]):
                if a is None or b is None:
                    continue
                dt = (b[2] - a[2]) / 1000
                distance = math.hypot(b[0] - a[0], b[1] - a[1])
                if dt > 0 and distance > 0:
                    speeds.append(distance / xh_pt / dt)
                    valid_segments += 1
    counts[0] += valid_points
    counts[1] += ignored_points
    counts[2] += valid_segments


def measure(pages_strokes, manifest, xh_pt, templates=None):
    """Line habits of one written sheet; see measure_sheets for several."""
    return measure_sheets([(pages_strokes, manifest, xh_pt)], templates)


def measure_sheets(sheets, templates=None):
    """Line habits over one or more written sheets: [(pages_strokes, manifest, x-height pt of that sheet)].
    Every measure is in x-heights of its own sheet, so the samples of all sheets can simply be pooled; line ids stay
    distinct across sheets, so the number of independent contexts adds up.
    templates: a glyph library; the words of a line are then found by aligning it to its text (#124) and not by its widest
    gaps, which fails where the gaps around signs are narrow."""
    word_gaps, letter_gaps, offsets, slopes, resid_sd, pairs_h, pairs_g = [], [], [], [], [], [], []
    typed = {}                                             # word gaps by token-kind pair; each row retains only a line id and a gap
    typed_vertical = {}                                    # operator bottom offsets relative to adjacent words/numbers
    lines_used = {'words': 0, 'baseline': 0, 'total': 0}
    if templates:
        from align_v2 import Templates
        from build_glyphs_v2 import XH_EM
        templates = Templates(templates)
    for pages_strokes, manifest, xh_pt in sheets:
        words = fitted_groups(pages_strokes, manifest, templates, XH_EM / xh_pt) if templates else {}
        _collect(pages_strokes, manifest, xh_pt, lines_used, word_gaps, letter_gaps, offsets, slopes, resid_sd, pairs_h, pairs_g,
                 typed, typed_vertical, words)
    xh_pt = float(np.median([x for _, _, x in sheets]))
    return _summarise(xh_pt, lines_used, word_gaps, letter_gaps, offsets, slopes, resid_sd, pairs_h, pairs_g, typed, typed_vertical,
                      len(sheets))


def _collect(pages_strokes, manifest, xh_pt, lines_used, word_gaps, letter_gaps, offsets, slopes, resid_sd, pairs_h, pairs_g,
             typed, typed_vertical, fitted):
    row_h = manifest['row_height_pt']
    by_page = {}
    for li, ln in enumerate(manifest['lines']):
        by_page.setdefault(ln['page'], []).append((li, ln))
    for page, items in by_page.items():
        lines = [ln for _, ln in items]
        st = pages_strokes.get(page)
        if st is None:
            continue
        per = assign_lines(st, lines, row_h)
        for (li, ln), idx in zip(items, per.values()):
            lines_used['total'] += 1
            line_context = lines_used['total']
            if len(idx) < 6:
                continue
            n_words = len(ln['text'].split())
            box = lambda ids: (min(st[i][:, 0].min() for i in ids), max(st[i][:, 0].max() for i in ids))
            groups = fitted.get(li) or split_words(st, idx, n_words)
            if groups is not None and n_words > 1:
                ordered_groups = sorted(groups, key=lambda g: box(g)[0])
                wb = [box(g) for g in ordered_groups]
                wg = [wb[k + 1][0] - wb[k][1] for k in range(len(wb) - 1)]
                inner = []
                for g in ordered_groups:
                    cb = sorted(box(c) for c in xclusters(st, g, pad=0.0))
                    inner += [cb[k + 1][0] - cb[k][1] for k in range(len(cb) - 1)]
                words = ln['text'].split()
                per_letter = [(b[1] - b[0]) / len(w) for b, w in zip(sorted(box(g) for g in groups), words) if len(w) >= 3]
                med_pl = np.median(per_letter) if per_letter else 0
                if li in fitted or per_letter and all(0.5 <= p / med_pl <= 2 for p in per_letter):
                    kinds = [pooled_kind(token_kind(w)) for w in words]    # gaps next to a sign have classes of their own
                    word_gaps += [g / xh_pt for k, g in enumerate(wg) if 'mark' not in kinds[k:k + 2]]
                    for k, g in enumerate(wg):
                        typed.setdefault((token_kind(words[k]), token_kind(words[k + 1])), []).append((line_context, g / xh_pt))
                    bottoms = [
                        (ln['baseline'] - max(st[i][:, 1].max() for i in group)) / xh_pt
                        for group in ordered_groups
                    ]
                    for k, word in enumerate(words):
                        kind = token_kind(word)
                        if not kind.startswith('op:'):
                            continue
                        for neighbour in (k - 1, k + 1):
                            if 0 <= neighbour < len(words) and token_kind(words[neighbour]) in ('word', 'num'):
                                typed_vertical.setdefault(kind, []).append((line_context, bottoms[k] - bottoms[neighbour]))
                    letter_gaps += [g / xh_pt for g in inner]
                    lines_used['words'] += 1
            cl = [c for c in xclusters(st, idx, pad=0.0)
                  if max(st[i][:, 1].max() for i in c) - min(st[i][:, 1].min() for i in c) >= 0.5 * xh_pt]
            if len(cl) < 8:
                continue
            xs = np.array([np.mean([st[i][:, 0].mean() for i in c]) for c in cl])
            bs = np.array([max(st[i][:, 1].max() for i in c) for c in cl])
            o = np.argsort(xs); xs, bs = xs[o], bs[o]
            keep = np.array([bs[k] - np.median(bs[np.argsort(np.abs(xs - xs[k]))[:9]]) <= 0.3 * xh_pt
                             for k in range(len(xs))])
            xs, bs = xs[keep], bs[keep]
            off = (ln['baseline'] - bs) / xh_pt                # > 0: writing sits above the ruled line
            xr = (xs - xs[0]) / xh_pt
            m, c0 = np.polyfit(xr, off, 1)
            res = off - (m * xr + c0)
            offsets.append(float(np.median(off)))
            slopes.append(math.degrees(math.atan(m)))
            resid_sd.append(float(res.std()))
            h = np.abs(xr[:, None] - xr[None]); g = 0.5 * (res[:, None] - res[None]) ** 2
            iu = np.triu_indices(len(xr), 1)
            pairs_h.append(h[iu]); pairs_g.append(g[iu])
            lines_used['baseline'] += 1


def _summarise(xh_pt, lines_used, word_gaps, letter_gaps, offsets, slopes, resid_sd, pairs_h, pairs_g, typed, typed_vertical,
               n_sheets):
    vario = fit_variogram(np.concatenate(pairs_h), np.concatenate(pairs_g)) if pairs_h else None
    return {
        'unit': 'x-height',
        'source': 'sample-v2',
        'x_height_pt': round(float(xh_pt), 3),
        **({'sheets': n_sheets} if n_sheets > 1 else {}),
        'lines': lines_used,
        'word_gap': summary(word_gaps),
        'word_gap_types': gap_types(typed, word_gaps),
        'word_vertical_types': vertical_types(typed_vertical),
        'letter_gap': summary(letter_gaps),
        'baseline_offset': summary(offsets),
        'line_slope_deg': robust_summary(slopes),
        'baseline_residual_sd': summary(resid_sd),
        'drift': vario,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--pdf', required=True, action='append',
                    help='sample sheet: vector PDF, scanned PDF/image, or penclone capture JSON (repeat for several sheets)')
    ap.add_argument('--manifest', required=True, action='append', help='sheet.json written by make_sheet.py (one per --pdf)')
    ap.add_argument('--xheight-pt', type=float, action='append', help='x-height in pt of each sheet (default: measured like build_glyphs_v2.py)')
    ap.add_argument('--templates', help='glyph library to find the words of a line with (default: clean letters of the sheets themselves)')
    ap.add_argument('--out', help='write the result as JSON (default: print)')
    a = ap.parse_args()
    if len(a.pdf) != len(a.manifest) or (a.xheight_pt and len(a.xheight_pt) != len(a.pdf)):
        ap.error('give one --manifest (and at most one --xheight-pt) for every --pdf')
    from build_glyphs_v2 import own_templates, pages_from_pdf, normalise
    from segment_v2 import segment
    sheets, captures = [], []
    templates = json.load(open(a.templates, encoding='utf-8')) if a.templates else None
    for k, (pdf, manifest) in enumerate(zip(a.pdf, a.manifest)):
        man = json.load(open(manifest, encoding='utf-8'))
        pages = pages_from_pdf(pdf, max(l['page'] for l in man['lines']), man)
        xh = a.xheight_pt[k] if a.xheight_pt else None
        if xh is None or not templates:
            occ, _ = segment(pages, man)
            xh = xh or normalise(occ)[2]
            templates = templates or own_templates(occ)
        sheets.append((pages, man, xh))
        if pdf.lower().endswith('.json'):
            captures.append((json.load(open(pdf, encoding='utf-8')), xh))
    res = measure_sheets(sheets, templates)
    if captures:
        res['capture_motion'] = capture_motion(captures, None)
    txt = json.dumps(res, indent=1)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
