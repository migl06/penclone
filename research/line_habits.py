"""Line habits of pages that have no transcript: size, line spacing, slant, slope, drift and gaps (#94)

    python3 research/line_habits.py notes.pdf page.jpg ...            measure own files, per page and per file
    python3 research/line_habits.py notes.pdf --profile NAME          the same, and compare with the written sheet of a profile
    python3 research/line_habits.py --profile NAME                    the sheet read without its text, against its known text
    python3 research/line_habits.py --iam dev|eval [--out FILE]       the same on one half of the print-like writers of IAM-OnDB

Input: tablet PDF, penclone capture, scan or photo. Nothing is written except by --out, which holds numbers only (of own files: one
number per page and measure). Profiles are only read.

Method. The lines are found from the ink (notes.find_lines). The gaps between neighbouring letter clusters of a page are divided into
gaps inside words and gaps between words from their distribution alone (`split_at`). With that, a line gets a stand-in text (one x per
cluster), and pipeline/measure_layout.py measures it with the same code as a line of the guided sheet; so its own test of the width per
letter also drops lines here. Everything is in x-heights of the page, except the x-height itself (pt).
  x_height      height of the letter clusters above the baseline of their neighbours (see `x_height`), pt
  pitch         distance to the next line; also in line spacings of the paper where rules are found
  slant         mean direction of the steep pen movements, degrees
  slope         straight-line fit through the baseline, degrees
  drift         standard deviation of the baseline around that fit; the variogram of measure_layout per file
  word_gap, letter_gap
A page is skipped, with its reason, if it is too dark or has too little contrast, holds mostly drawing, or fewer than MIN_LINES
usable lines. Single lines are skipped for the same kind of reason. Missing rules skip nothing: only the values relative to the rules
are then missing.

RULE per measure, fixed before the eval half and the sheet were looked at:
  1. readable without text: the value read blindly is within MAX_OFF standard deviations (of the lines of that source) of the value with
     the known text, for at least MIN_SHARE of the writers. Otherwise: drop.
  2. notes against sheet (`compare`): *agree* if the 90 % interval of the difference is inside +-MAX_OFF SD (an equivalence test at 5 %), *differ* if it
     lies outside, else *open*. Agree: use from notes. Differ: keep per source. No notes: open.
MAX_OFF is the limit of #95. All limits below are assumptions. SIZES and SPLITS were chosen on the dev half. After the first look at the eval half and
the sheet one thing was changed: dots no longer count as height (`clusters_of`). Results of both runs: docs/paper/realism.md 7.24.
"""
import argparse
import json
import multiprocessing as mp
import os
import sys

import numpy as np
from scipy.ndimage import binary_dilation, binary_opening, binary_propagation
from scipy.stats import trim_mean

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..', 'pipeline')]
from build_glyphs_v2 import XH_CHARS, normalise, pages_from_capture, rdp  # noqa: E402
from measure_layout import _collect, measure_sheets  # noqa: E402
from notes import find_lines, word_gap, without_paper  # noqa: E402
from page_drift import slant_of  # noqa: E402
from segment_v2 import assign_lines, local_baseline, segment  # noqa: E402
from svg_strokes import xclusters  # noqa: E402
import pdf_strokes  # noqa: E402
import scan_paper  # noqa: E402
from scan_strokes import paths, thin  # noqa: E402

MEASURES = ('x_height', 'pitch', 'slant', 'slope', 'drift', 'word_gap', 'letter_gap')
MAX_OFF, MIN_SHARE = 0.5, 0.9
MIN_LINES = 3                  # usable lines on a page
MIN_CLUSTERS = 8               # letters on a line, as in measure_layout
TALL = 5.0                     # a stroke this many x-heights high is part of a drawing
DRAWN = 0.3                    # share of the ink in such strokes from which the whole page is a drawing
MAX_SLOPE = 5.0                # degrees; steeper is not a line of level writing
MIN_LIGHT, MIN_CONTRAST = 100, 60      # grey level of the paper, and paper minus darkest ink, of 255
MAX_INK = 0.25                 # share of dark pixels from which a photo is shadow, not writing


# ---- reading files

def without_rules(mask, length):
    """(the mask without level lines of at least this length (px), the lines). The ink of letters that stand on a line or cross it stays."""
    rule = binary_opening(mask, structure=np.ones((1, length), bool))
    rest, up = mask & ~rule, np.ones((3, 1), bool)
    letters = binary_opening(rest, structure=up)
    rest &= letters | ~binary_dilation(rule, structure=up, iterations=2)       # the ragged edge of the rule itself
    return rest | binary_propagation(letters, structure=up, mask=letters | rule), rule


def raster_page(path, page=1):
    """(strokes, rules in pt, reason to skip) of a scanned or photographed page."""
    image, ppmm = scan_paper.load(path, page)
    light, dark = np.percentile(image, [90, 0.5])
    if light < MIN_LIGHT:
        return [], [], 'too dark'
    if light - dark < MIN_CONTRAST:
        return [], [], 'too little contrast'
    image, _ = scan_paper.deskew(image)
    mask = scan_paper.ink(image) > 0.4 * (light - dark)
    if mask.mean() > MAX_INK:
        return [], [], 'too dark'
    pt = 72 / 25.4 / ppmm
    mask, rule = without_rules(mask, round(60 / pt))
    mask = without_rules(mask.T, round(60 / pt))[0].T
    strokes = [rdp(np.array([[x, y] for y, x in p], float) * pt, 0.4) for p in paths(thin(mask)) if len(p) > 1]
    return strokes, [y * pt for y in scan_paper.runs(rule.mean(1) >= scan_paper.ROW_FRAC)], None


def read(path):
    """{page: (strokes, rules or None, reason to skip)}"""
    if path.lower().endswith('.json'):
        return {p: (s, None, None) for p, s in pages_from_capture(path).items()}
    if not path.lower().endswith('.pdf'):
        return {1: raster_page(path)}
    pages = pdf_strokes.read_pages(path, range(1, pdf_strokes.page_count(path) + 1))
    return {p: (s, None, None) if s or not image else raster_page(path, p) for p, (s, image) in pages.items()}


def printed_rules(strokes):
    """Heights of the level printed lines among the strokes."""
    paper = set(range(len(strokes))) - set(without_paper(strokes))
    return sorted(float(strokes[i][:, 1].mean()) for i in paper if np.ptp(strokes[i][:, 0]) > np.ptp(strokes[i][:, 1]))


# ---- one page

def clusters_of(strokes, idx):
    """(left, right, height above the local baseline, bottom) of the letter clusters of a line, from left to right.
    The height is that of the tallest stroke: the dots of i, ä, ö and ü do not count (added after the first look at the sheet)."""
    base, out = local_baseline(strokes, idx), []
    for c in xclusters(strokes, idx, pad=0.0):
        a, body = np.concatenate([strokes[i] for i in c]), strokes[max(c, key=lambda i: np.ptp(strokes[i][:, 1]))]
        out.append((a[:, 0].min(), a[:, 0].max(), base(np.mean([strokes[i][:, 0].mean() for i in c])) - body[:, 1].min(), a[:, 1].max()))
    return np.array(out).reshape(-1, 4)


def size_median(h):
    return float(np.median(h))


def size_mode(h, width=0.08):
    """The most frequent height, on a logarithmic scale: small letters outnumber the tall ones."""
    grid = np.linspace(np.log(np.median(h)) - 1, np.log(np.median(h)) + 1, 401)
    return float(np.exp(grid[np.argmax(np.exp(-0.5 * ((grid[:, None] - np.log(h)) / width) ** 2).sum(1))]))


def size_low(h):
    """The median of the letters that are not tall: below 1.35 times the most frequent height."""
    m = size_mode(h, 0.12)
    return float(np.median(h[(h > 0.65 * m) & (h < 1.35 * m)]))


def split_otsu(g):
    return word_gap([type('L', (), {'gap': np.r_[0.0, g]})])


def split_low(share):
    """Otsu's threshold lies midway between the two means; word gaps vary more, so a lower one may lose fewer of them."""
    return lambda g: share * split_otsu(g)


SIZES = {'median': size_median, 'mode': size_mode, 'low': size_low}
SPLITS = {'otsu': split_otsu, 'otsu90': split_low(0.9), 'otsu80': split_low(0.8)}
SIZE, SPLIT = 'low', 'otsu'


def page_lines(strokes, rules=None, size=None, split=None):
    """What one page holds: {'why': reason to skip or None, 'x_height', 'rule_pt', 'lines': manifest lines, 'skipped': {reason: n}}"""
    out = {'why': None, 'lines': [], 'skipped': {}}
    skip = lambda why: out['skipped'].__setitem__(why, out['skipped'].get(why, 0) + 1)
    rows = find_lines(strokes) if strokes else []
    if not rows:
        return {**out, 'why': 'no writing'}
    cl = [clusters_of(strokes, idx) for idx in rows]
    h = np.concatenate([c[:, 2] for c in cl])
    if not (h > 0).any():
        return {**out, 'why': 'no writing'}
    h = h[h > 0.4 * np.median(h[h > 0])]                                  # dots and dashes have no size
    xh = SIZES[size or SIZE](h)
    length = lambda i: float(np.hypot(*np.diff(strokes[i], axis=0).T).sum())
    tall = {i for idx in rows for i in idx if np.ptp(strokes[i][:, 1]) > TALL * xh}
    if sum(map(length, tall)) > DRAWN * sum(length(i) for idx in rows for i in idx):
        return {**out, 'why': 'mostly drawing'}
    good = []
    for idx, c in zip(rows, cl):
        letters = c[c[:, 2] >= 0.5 * xh]
        if tall & set(idx):
            skip('drawing')
        elif len(letters) < MIN_CLUSTERS:
            skip('too short')
        elif abs(np.degrees(np.arctan(np.polyfit(letters[:, 0], letters[:, 3], 1)[0]))) > MAX_SLOPE:
            skip('not level')
        else:
            good.append((idx, c, float(np.median(letters[:, 3]))))
    if len(good) < MIN_LINES:
        return {**out, 'why': 'too few lines of writing'}
    gaps = np.concatenate([c[1:, 0] - c[:-1, 1] for _, c, _ in good]) / xh
    limit = SPLITS[split or SPLIT](gaps[gaps > 0])
    rules = printed_rules(strokes) if rules is None else rules
    spacing = scan_paper.regular(rules)
    for idx, c, bottom in good:
        g = (c[1:, 0] - c[:-1, 1]) / xh
        words = np.diff(np.r_[0, np.flatnonzero(g > limit) + 1, len(c)])
        near = min(rules, key=lambda y: abs(y - bottom)) if spacing else None
        out['lines'].append({'page': 1, 'strokes': idx, 'text': ' '.join('x' * n for n in words), 'baseline': bottom if near is None else near})
    out.update(x_height=xh, rule_pt=spacing, bottoms=[b for *_, b in good],
               line_heights=[SIZES[size or SIZE](c[c[:, 2] > 0.5 * xh, 2]) for _, c, _ in good])
    return out


# ---- values per line, page and source

def line_values(strokes, lines, bottoms, xh, heights):
    """[{measure: value or None}] per line; the same function for lines read blindly and lines with a known text."""
    pitch = np.diff(bottoms) if len(bottoms) > 1 else np.zeros(0)
    usual = np.median(pitch) if len(pitch) else 0
    out = []
    for k, ln in enumerate(lines):
        words, letters, slope, drift = [], [], [], []                       # what measure_layout collects, without its fit over many lines
        _collect({1: strokes}, {'row_height_pt': 0, 'lines': [{**ln, 'page': 1}]}, xh, {'words': 0, 'baseline': 0, 'total': 0},
                 words, letters, [], slope, drift, [], [], {}, {}, {})
        mid = lambda v: float(np.median(v)) if v else None
        # an empty line in between is not a wide line spacing
        step = pitch[k] / xh if k < len(pitch) and 0.6 * usual < pitch[k] < 1.5 * usual else None
        out.append({'x_height': heights[k], 'pitch': step, 'slant': slant_of([strokes[i] for i in ln['strokes']]), 'slope': mid(slope),
                    'drift': mid(drift), 'word_gap': mid(words), 'letter_gap': mid(letters)})
    return out


def spread(v):
    """Standard deviation from the median absolute deviation: one bad line does not count much."""
    return 1.4826 * float(np.median(np.abs(v - np.median(v))))


def middle(values):
    """{measure: (median over the lines, SD between the lines, lines)}"""
    out = {}
    for m in MEASURES:
        v = np.array([x[m] for x in values if x[m] is not None and np.isfinite(x[m])], float)
        out[m] = (float(np.median(v)), spread(v), len(v)) if len(v) else None
    return out


def source(pages, **kw):
    """pages: {page: (strokes, rules, reason to skip)}. {'pages': report per page, 'values': per line, 'layout': measure_layout of all pages}"""
    report, values, sheets = [], [], []
    found = {p: {'why': why, 'skipped': {}} if why else page_lines(strokes, rules, **kw) for p, (strokes, rules, why) in sorted(pages.items())}
    for p, r in found.items():
        strokes = pages[p][0]
        row = {'page': p, 'skipped_because': r['why'], 'lines': 0 if r['why'] else len(r['lines']), 'lines_skipped': r['skipped']}
        if not r['why']:
            here = line_values(strokes, r['lines'], r['bottoms'], r['x_height'], r['line_heights'])
            values += here
            sheets.append(({1: strokes}, {'row_height_pt': 0, 'lines': r['lines']}, r['x_height']))
            row.update({m: v and round(v[0], 3) for m, v in middle(here).items()}, x_height=round(r['x_height'], 3))
            row['pitch_in_rules'] = round(row['pitch'] * r['x_height'] / r['rule_pt'], 3) if r['rule_pt'] and row['pitch'] else None
            row['above_rule'] = round(float(np.median([(ln['baseline'] - b) / r['x_height'] for ln, b in zip(r['lines'], r['bottoms'])])), 3) if r['rule_pt'] else None
        report.append(row)
    return {'pages': report, 'found': found, 'values': values, 'layout': measure_sheets(sheets) if sheets else None}


def compare(a, b, seed=0):
    """Two sources of one writer (values per line): {measure: difference b - a, in SD of the lines inside the sources, interval, verdict}"""
    rng, out = np.random.default_rng(seed), {}
    for m in MEASURES:
        x, y = (np.array([v[m] for v in s if v[m] is not None and np.isfinite(v[m])], float) for s in (a, b))
        if min(len(x), len(y)) < 8:
            out[m] = {'verdict': 'open', 'lines': [len(x), len(y)]}
            continue
        sd = np.hypot(spread(x), spread(y)) / np.sqrt(2) or 1e-9
        mean = lambda v: trim_mean(v, 0.1, axis=-1)
        boot = (mean(rng.choice(y, (2000, len(y)))) - mean(rng.choice(x, (2000, len(x))))) / sd
        d, (lo, hi) = float(mean(y) - mean(x)), np.percentile(boot, [5, 95])
        verdict = 'agree' if -MAX_OFF < lo and hi < MAX_OFF else 'differ' if lo > MAX_OFF or hi < -MAX_OFF else 'open'
        out[m] = {'verdict': verdict, 'difference': round(d, 3), 'in_sd': round(d / sd, 2), 'ci': [round(float(lo), 2), round(float(hi), 2)], 'lines': [len(x), len(y)]}
    return out


# ---- the same pages with their known text

def known(pages, man):
    """[(page, values per line, words per line, stroke sets)] with the known lines and the known number of words"""
    occ, _ = segment(pages, man)
    if sum(o['char'] in XH_CHARS for o in occ) < 20:
        return None, None
    xh, by_line = normalise(occ)[2], {}
    for o in occ:
        by_line.setdefault(o['line'], []).append(o)
    out = []
    for p in sorted(pages):
        items = [(li, ln) for li, ln in enumerate(man['lines']) if ln['page'] == p]
        per = assign_lines(pages[p], [ln for _, ln in items], man['row_height_pt']) if items else {}
        lines, heights = [], []
        for (li, ln), idx in zip(items, per.values()):
            if len(idx) < 6:
                continue
            lines.append({'strokes': idx, 'text': ln['text'], 'baseline': ln['baseline']})
            of = [o for o in by_line.get(li, []) if o['char'] in XH_CHARS]
            heights.append(normalise(by_line[li])[2] if len(of) >= 4 else None)
        bottoms = [float(np.median([b for *_, h, b in clusters_of(pages[p], ln['strokes']) if h >= 0.5 * xh] or [ln['baseline']])) for ln in lines]
        if lines:
            out.append((p, line_values(pages[p], lines, bottoms, xh, heights), [ln['text'] for ln in lines], [set(ln['strokes']) for ln in lines]))
    return out, xh


def against_text(pages, man, **kw):
    """Blind reading against the known text of the same pages: per measure both values, the difference in SD, and how often the split failed."""
    ref, xh = known(pages, man)
    if not ref:
        return None
    values = [v for _, vs, _, _ in ref for v in vs]
    want = middle(values)
    blind = source({p: (s, None, None) for p, s in pages.items()}, **kw)
    got = middle(blind['values'])
    # the same lines and gaps with the right x-height: what is left is not the fault of the size
    sized = middle([v for p, r in blind['found'].items() if not r['why'] for v in line_values(pages[p], r['lines'], r['bottoms'], xh, r['line_heights'])])
    sizes = [r['x_height'] for r in blind['pages'] if not r['skipped_because']]
    out = {'measures': {}, 'pages': len(pages), 'pages_used': len(sizes), 'lines': len(values), 'split': {'lines': 0, 'right': 0, 'too_many': 0, 'too_few': 0}, 'lines_found': 0}
    for m in MEASURES:
        if want[m] and got[m]:
            a, b, sd = want[m][0], got[m][0], max(want[m][1], 1e-6)
            if m == 'x_height':
                a, b = xh, float(np.median(sizes))
            out['measures'][m] = {'text': a, 'blind': b, 'sd': sd, 'in_sd': (b - a) / sd, 'sized_in_sd': (sized[m][0] - a) / sd if m != 'x_height' else 0.0}
    for p, _, texts, sets in ref:
        r = blind['found'][p]
        for ln in r['lines'] if not r['why'] else []:
            i = max(range(len(sets)), key=lambda i: len(sets[i] & set(ln['strokes'])))
            if len(sets[i] & set(ln['strokes'])) >= 0.95 * len(sets[i] | set(ln['strokes'])):
                out['lines_found'] += 1
                n, k = len(ln['text'].split()), len(texts[i].split())
                out['split']['lines'] += 1
                out['split']['right' if n == k else 'too_many' if n > k else 'too_few'] += 1
    return out


def iam_pages(wid):
    """The forms of one IAM writer as pages in pt (about the size of the sheets), with a manifest."""
    import iam
    from page_drift import iam_forms
    import page_drift
    page_drift.IDX = IDX
    forms = iam_forms(wid)
    unit = np.median([np.subtract(*np.percentile(np.concatenate(st)[:, 1], [75, 25])) for f in forms for st, _ in f if st])
    pages, lines = {}, []
    for p, f in enumerate(forms, 1):
        pages[p] = []
        for st, text in f:
            S = [s * iam.XH_PT / (1.5 * unit) for s in st]
            if S:
                lines.append({'page': p, 'text': text, 'baseline': float(np.median([s[:, 1].max() for s in S])),
                              'strokes': list(range(len(pages[p]), len(pages[p]) + len(S)))})
                pages[p] += S
    return pages, {'row_height_pt': 0, 'lines': lines}


IDX, OPTIONS = None, {}


def iam_job(wid):
    pages, man = iam_pages(wid)
    halves = [source({p: (s, None, None) for p, s in pages.items() if p % 2 == k}, **OPTIONS)['values'] for k in (0, 1)]
    return against_text(pages, man, **OPTIONS), halves


def summarise(rows):
    """Aggregates over writers, with step 1 of the rule."""
    out = {'writers': len(rows), 'pages': sum(r['pages'] for r in rows), 'pages_used': sum(r['pages_used'] for r in rows), 'lines': sum(r['lines'] for r in rows)}
    out['lines_found'] = round(sum(r['lines_found'] for r in rows) / out['lines'], 3)
    s = {k: sum(r['split'][k] for r in rows) for k in rows[0]['split']}
    out['split'] = {'lines': s['lines'], **{k: round(s[k] / max(s['lines'], 1), 3) for k in ('right', 'too_many', 'too_few')}}
    share = np.array([r['split']['right'] / max(r['split']['lines'], 1) for r in rows])
    out['split']['writers_with_80_percent_right'] = round(float((share >= 0.8).mean()), 3)
    out['measures'] = {}
    for m in MEASURES:
        v = [r['measures'].get(m) for r in rows]
        off = np.array([abs(x['in_sd']) if x else np.inf for x in v]); v = [x for x in v if x]
        ok = float((off <= MAX_OFF).mean())
        sized = float(np.mean([bool(x) and abs(x['sized_in_sd']) <= MAX_OFF for x in (r['measures'].get(m) for r in rows)]))
        row = {'text': np.median([x['text'] for x in v]), 'off': np.median([x['blind'] - x['text'] for x in v]),
               'off_abs_90': np.percentile([abs(x['blind'] - x['text']) for x in v], 90), 'sd_of_lines': np.median([x['sd'] for x in v]),
               'share_within': ok, **({} if m == 'x_height' else {'share_within_if_the_size_were_known': sized})}
        out['measures'][m] = {**{k: round(float(x), 3) for k, x in row.items()}, 'readable': ok >= MIN_SHARE}
    return out


def run_iam(half, jobs):
    global IDX
    import harness as H
    import iam
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:      # written by run_iam.py
        chosen = [w for w, share, _ in json.load(f) if share >= 0.5]
    IDX = iam.writers_index()
    with mp.get_context('fork').Pool(jobs) as pool:
        rows = pool.map(iam_job, chosen[0 if half == 'dev' else 1::2], chunksize=1)
    out = summarise([r for r, _ in rows if r])
    halves = [h for _, h in rows if min(map(len, h)) >= 8]
    count = lambda pairs: {m: {v: sum(c[m]['verdict'] == v for c in pairs) for v in ('agree', 'differ', 'open')} for m in MEASURES}
    out['same_writer'] = {'pairs': len(halves), 'verdicts': count([compare(a, b) for a, b in halves])}
    out['other_writer'] = {'pairs': len(halves), 'verdicts': count([compare(halves[i][0], halves[i - 1][1]) for i in range(len(halves))])}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('files', nargs='*', help='pages without a transcript: PDF, capture JSON, PNG or JPEG')
    ap.add_argument('--profile', help='compare with the written sentence sheet of this profile')
    ap.add_argument('--iam', choices=['dev', 'eval'])
    ap.add_argument('--size', choices=SIZES, default=SIZE)
    ap.add_argument('--split', choices=SPLITS, default=SPLIT)
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--out', help='write the numbers as JSON')
    a = ap.parse_args()
    if not (a.files or a.profile or a.iam):
        ap.error('give files, --profile or --iam')
    OPTIONS.update(size=a.size, split=a.split)
    out, sheet = {}, None
    if a.iam:
        out['iam-' + a.iam] = run_iam(a.iam, a.jobs)
    if a.profile:
        import harness as H
        W = H.Writer(a.profile)
        out['sheet'] = summarise([against_text(W.pages, W.man, **OPTIONS)])
        sheet = source({p: (s, None, None) for p, s in W.pages.items()}, **OPTIONS)
        out['sheet']['per_page'] = sheet['pages']
    for k, fn in enumerate(a.files, 1):
        got = source(read(fn), **OPTIONS)
        out[f'source {k}'] = {'pages': got['pages'], 'layout': got['layout']}
        if sheet:                      # both read blindly, so that a fault of the reading does not look like a habit
            out[f'source {k}']['against_sheet'] = compare(sheet['values'], got['values'])
    text = json.dumps(out, indent=1)
    print(text)
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            f.write(text + '\n')


if __name__ == '__main__':
    main()
