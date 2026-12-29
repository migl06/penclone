"""Which sentences should a writer write next? Random, coverage and uncertainty with the same extra writing time (#91).

    python3 research/sample_choice.py --iam dev [--rules]          choose the settings of the uncertainty rule (33 writers)
    python3 research/sample_choice.py --iam eval [--out FILE]      the comparison on the other 32 print-like writers of IAM-OnDB
    python3 research/sample_choice.py PROFILE [--out FILE]         the same on the written sentence sheet of a profile (one writer)

Every writer's lines are split (twice on IAM-OnDB, four times on one sheet) into held-out lines (a quarter), base lines (a quarter) and candidate lines (half). On
IAM-OnDB whole forms are kept together, so the held-out lines come from other texts than the lines of the profile. A profile is
built from the base lines; then each strategy buys BUDGET minutes of candidate lines, and the profile is built again:
  random        a random order with a fixed seed, mean of DRAWS draws
  coverage      the greedy choice of pipeline/guided_sheet.py, as `penclone sample-sheet --next` makes it
  uncertainty   greedy as well, by how much a sentence is expected to reduce three uncertainties per character written: characters
                at word positions seen in few lines, characters with few effective variants (pipeline/variety.py), and letter pairs
                whose join frequency has a wide interval
  variants only the second of the three alone: the best of seven settings on the development writers (--rules), none of them clearly
All three get the same estimated writing time to within TOLERANCE characters. The strategies see plain data only: the candidate TEXTS
and what the base profile knows (`knowledge`). They never get the ink of a candidate or of a held-out line, nor a held-out text.

Primary measure: `error`, the mean distance of a held-out letter to the most similar letter of the same character in the library (blurred
ink, 0 to sqrt 2; a missing character costs sqrt 2). Secondary, lower is better for all of them:
  missing   share of the held-out characters that the library does not have
  known     `error` of the characters that the base profile had already
  repeats   predicted share of letter pairs in a line that are the same drawing (pipeline/variety.py)
  joins     Brier score of the join frequency per letter pair on the held-out pairs
  gap       Wasserstein distance of the white between neighbouring letters (x-heights)
  defects   penclone writes the held-out words; mean difference of the defect rates of line_defects.py from the writer's own

RULE, fixed before the evaluation half was read. The gain of a strategy is given relative to what random sentences gain over the base
profile. Bootstrap over the writers, intervals corrected for the four comparisons:
  adopt   the interval against random lies above 0, the estimate is at least MIN_GAIN, and no secondary measure is worse (Holm)
  drop    the interval ends below MIN_GAIN, or a secondary measure is worse and the primary not better
  open    anything else, until writers have tried it
MIN_GAIN, the budget, the split and the prior of the join frequencies are assumptions. Only aggregate numbers leave this script.
"""
import argparse
import contextlib
import io
import json
import multiprocessing as mp
import os
import sys
import time
import types
import xml.etree.ElementTree as ET
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
import iam  # noqa: E402
import line_defects as D  # noqa: E402
import guided_sheet as G  # noqa: E402
import sentences_de  # noqa: E402
import sentences_en  # noqa: E402
import variety as V  # noqa: E402
from align_v2 import Templates  # noqa: E402
from build_glyphs_v2 import XH_EM, build, cut_letters, normalise, own_templates  # noqa: E402
from joins import is_joined, neighbours  # noqa: E402
from measure_layout import measure  # noqa: E402
from segment_v2 import assign_lines, segment  # noqa: E402

BUDGET = 5                  # minutes of extra writing, at guided_sheet.CHARS_PER_MINUTE
TOLERANCE = 3               # characters (3 seconds) that a strategy may stay below the budget
DRAWS, SEED = 5, 91         # random selections per split
DRAWN = 2                   # of them, how many penclone also writes with (`defects` takes the longest)
GROUPS = 4                  # quarters of the lines; a split moves on by one quarter
IAM_SPLITS = 2              # enough on the development half: intervals of about +-7 % of the gain of random
MIN_GAIN = 0.10             # smallest gain over random that counts, as a share of what random gains
JOIN_PRIOR = 2              # pairs that the writer's overall join rate counts for in the frequency of one letter pair
WORST = float(np.sqrt(2))   # distance of two drawings without common ink
BOOT = 10000
PAIRS = (('coverage', 'random'), ('uncertainty', 'random'), ('variants only', 'random'), ('uncertainty', 'coverage'))
SECONDARY = ('missing', 'known', 'repeats', 'joins', 'gap', 'defects')
DEFECTS = ('stub', 'size', 'slant', 'height_pos', 'touch', 'gap', 'word_gap', 'repeat')
# the uncertainty rule: weight of the three kinds, and how much an item counts by its frequency in the known texts (0 not, 1 fully)
UNCERTAINTY = {'sources': 1.0, 'variants': 1.0, 'joins': 1.0, 'power': 1.0}
RULES = {'power 0': {'power': 0.0}, 'power 0.5': {'power': 0.5}, 'power 1': {'power': 1.0},
         'sources only': {'variants': 0.0, 'joins': 0.0}, 'variants only': {'sources': 0.0, 'joins': 0.0},
         'joins only': {'sources': 0.0, 'variants': 0.0}}
COMPARED = {'uncertainty': {}, 'variants only': RULES['variants only']}      # fixed after --iam dev --rules, before the evaluation half
EN_WORDS = ['the', 'of', 'and', 'to', 'a', 'in', 'is', 'that', 'for', 'it', 'was', 'on', 'with', 'as', 'be', 'at', 'by', 'he']


# ------------------------------------------------------------------------------------------------ selection: texts and plain data only

def places(text):
    """[(character, position in its word)], positions as segment_v2 names them."""
    return [(c, 'single' if len(w) == 1 else 'initial' if i == 0 else 'final' if i == len(w) - 1 else 'medial')
            for w in text.split() for i, c in enumerate(w)]


def letter_pairs(text):
    return [w[i:i + 2] for w in text.split() for i in range(len(w) - 1) if w[i:i + 2].isalpha()]


def fill(order, texts, budget, tol=TOLERANCE):
    """The first texts of an order that together have budget - tol to budget characters: one that would make it impossible to
    reach the budget with the texts after it is passed over. So every order buys the same writing time."""
    order = list(order)
    reach = [1]                                           # bit n of reach[-1 - i]: the texts from i on contain a subset of n characters
    for i in reversed(order):
        reach.append(reach[-1] | reach[-1] << len(texts[i]))
    window = lambda need, bits: need >= 0 and bits >> max(0, need - tol) & ((1 << min(tol, need) + 1) - 1) != 0
    if not window(budget, reach[-1]):
        raise ValueError(f'no selection of {budget - tol} to {budget} characters')
    chosen, need = [], budget
    for k, i in enumerate(order):
        if need <= tol:
            break
        if window(need - len(texts[i]), reach[-2 - k]):
            chosen.append(i); need -= len(texts[i])
    return chosen


def random_order(texts, draw):
    return [int(i) for i in np.random.default_rng([SEED, draw]).permutation(len(texts))]


@contextlib.contextmanager
def candidate_pool(texts, lang):
    """guided_sheet.choose with the candidate texts instead of the sentences of the package."""
    mod = sentences_de if lang == 'de' else sentences_en
    old = G.SETS, G.FREQUENT
    G.SETS = {'pool': types.SimpleNamespace(POOL=list(dict.fromkeys(texts)), MORE=[], PAIRS=mod.PAIRS, WORDS=getattr(mod, 'WORDS', EN_WORDS))}
    G.FREQUENT = mod.FREQ
    try:
        yield
    finally:
        G.SETS, G.FREQUENT = old


def coverage_order(known, texts, lang):
    """The order in which the guided sheet takes the sentences; those it no longer needs follow as they stand."""
    with candidate_pool(texts, lang):
        chosen = G.choose(known['cuts'], (), known['texts'], 'pool', limit=sum(map(len, texts)))
    rank = {t: k for k, t in enumerate(chosen)}
    return sorted(range(len(texts)), key=lambda i: (rank.get(texts[i], len(rank)), i))


def interval_width(k, n, z=1.96):
    """Width of the Wilson interval of a frequency k of n; 1 without any observation."""
    if n <= 0:
        return 1.0
    p = k / n
    return 2 * z * float(np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def uncertainty_order(known, texts, rule=UNCERTAINTY):
    """Greedy: the text with the largest expected reduction of uncertainty per character comes next. An item that is written is expected to
    become a usable cut as often as in the base profile; the evidence is updated after every text."""
    read = lambda t: {'sources': {p: 1 for p in places(t)}, 'variants': Counter(c for c in t if c.isalnum()), 'joins': Counter(letter_pairs(t))}
    items = [read(t) for t in texts]
    weight = {}
    for kind in ('sources', 'variants', 'joins'):
        n = Counter()
        for x in items + [read(t) for t in known['texts']]:
            n.update(x[kind])
        w = {i: c ** rule['power'] for i, c in n.items()}
        weight[kind] = {i: rule[kind] * v / sum(w.values()) for i, v in w.items()}
    written = Counter(c for t in known['texts'] for c in t if c != ' ')
    y = min(1.0, max(G.MIN_YIELD, sum(known['cuts'].values()) / max(1, sum(written.values()))))
    extra = {k: Counter() for k in weight}                # expected cuts from the texts chosen so far

    def unsure(kind, i, more):
        if kind == 'sources':
            return 1 / (1 + known['lines'].get(i, 0) + more)
        if kind == 'variants':
            return 1 / (1 + known['effective'].get(i, 0) + more * known['worth'].get(i, 1.0))
        j, n = known['joins'].get(i, (0, 0))
        p = (j + JOIN_PRIOR * known['join_rate']) / (n + JOIN_PRIOR)
        return interval_width(p * (n + more), n + more)

    def gain(x):
        return sum(weight[k][i] * (unsure(k, i, extra[k][i]) - unsure(k, i, extra[k][i] + y * n)) for k in weight for i, n in x[k].items())
    left, order = list(range(len(texts))), []
    while left:
        best = max(left, key=lambda i: (gain(items[i]) / len(texts[i]), -i))
        left.remove(best); order.append(best)
        for k in weight:
            for i, n in items[best][k].items():
                extra[k][i] += y * n
    return order


# ------------------------------------------------------------------------------------------------ profiles

def sheet(writer, keep, like=None):
    """The kept lines alone as pages and manifest, scaled by their own ink (or by that of the lines `like`); nothing of any other line is in it."""
    size = [np.subtract(*np.percentile(np.concatenate(writer['ink'][i])[:, 1], [75, 25])) for i in (keep if like is None else like)]
    k = iam.XH_PT / (1.5 * float(np.median(size)))
    pages, lines = {}, []
    for p, i in enumerate(keep, 1):
        x0 = min(s[:, 0].min() for s in writer['ink'][i])
        pages[p] = [np.stack([(s[:, 0] - x0) * k + iam.X0, s[:, 1] * k + iam.BASE], 1) for s in writer['ink'][i]]
        lines.append({'page': p, 'text': writer['texts'][i], 'x0': iam.X0, 'x1': max(s[:, 0].max() for s in pages[p]),
                      'baseline': iam.BASE, 'top': iam.BASE - iam.ROW})
    return pages, {'sheet': 'lines', 'lang': writer['lang'], 'page_pt': [2000, 400], 'row_height_pt': iam.ROW, 'lines': lines}


def profile(writer, keep):
    """What `penclone profile build` makes of these lines without an alphabet sheet (the combined library, #65)."""
    keep = sorted(keep)
    pages, man = sheet(writer, keep)
    with contextlib.redirect_stdout(io.StringIO()):
        occ, st = cut_letters(pages, man, combined=True)
        occ, rejected = st.get('combined', (occ, []))
        glyphs, rep = build(occ, None, narrow=1.0, links=True, rejected=rejected)
    return {'glyphs': glyphs, 'occ': occ, 'sc': rep['scale_em_per_pt'], 'xh_pt': rep['xheight_pt'], 'spacing': rep['letter_spacing'],
            'pages': pages, 'man': man, 'keep': keep}


def join_table(occ):
    n = {}
    for a, b in neighbours(occ):
        q = n.setdefault(a['char'] + b['char'], [0, 0])
        q[0] += is_joined(a, b); q[1] += 1
    return n


def knowledge(prof):
    """All that a strategy learns about the profile: texts and counts, no ink."""
    lines, joins = {}, join_table(prof['occ'])
    for o in prof['occ']:
        lines.setdefault((o['char'], o['pos']), set()).add(o['line'])
    cuts = {c: len(v) for c, v in prof['glyphs'].items()}
    limits = V.own_thresholds(prof['glyphs'])
    eff = {c: min(n, V.effective(V.same_matrix(prof['glyphs'][c], limits[c]))) if c in limits else n for c, n in cuts.items()}
    return {'texts': [ln['text'] for ln in prof['man']['lines']], 'cuts': cuts, 'lines': {k: len(v) for k, v in lines.items()},
            'effective': eff, 'worth': {c: eff[c] / n for c, n in cuts.items() if n},
            'joins': joins, 'join_rate': sum(j for j, _ in joins.values()) / max(1, sum(n for _, n in joins.values()))}


# ------------------------------------------------------------------------------------------------ measures

def yardstick(writer, whole, test):
    """The held-out letters, joins and gaps, read once with the templates of all lines of the writer; the same for every strategy."""
    at = {whole['keep'].index(i) for i in test}
    norm = [o for o in normalise(whole['occ'])[0] if o['line'] in at]
    cuts = [o for o in whole['occ'] if o['line'] in at]
    T = Templates(own_templates(whole['occ']))
    pages, man = whole['pages'], whole['man']
    rest = [i for i in range(len(whole['keep'])) if i not in at]
    W = types.SimpleNamespace(T=T)
    D.W = W
    ref = D.Reference(*D.judge(pages, man, whole, None, set(rest))[:2])
    L, wg, st = D.judge(pages, man, whole, ref, at)
    return {'letters': [(o['line'], o['char'], V.shape_vec(o['strokes'])) for o in norm], 'joins': [(a['char'] + b['char'], is_joined(a, b)) for a, b in neighbours(cuts)],
            'gaps': letter_gaps(cuts, whole['sc']), 'texts': [writer['texts'][i] for i in test], 'limits': V.own_thresholds(whole['glyphs']),
            'T': T, 'ref': ref, 'rates': rates(D.count_defects(L, wg, ref, st['words'], st['words_ok']))}


def letter_gaps(occ, sc):
    return [g for _, mark, joined, g in D.neighbour_gaps(D.letters(occ, sc)) if not joined and not mark]


def rates(n):
    return {c: n[c][0] / n[c][1] for c in DEFECTS if n[c][1] >= 10}


def nearest(glyphs, letters):
    """[distance to the most similar library letter] for the held-out letters."""
    lib = {c: np.array([V.shape_vec([np.asarray(s, float) for s in v['s']]) for v in vs]) for c, vs in glyphs.items() if vs}
    return np.array([float(np.sqrt(((lib[c] - v) ** 2).sum(1).min())) if c in lib else WORST for _, c, v in letters])


def score(prof, yard, base_chars):
    lib = prof['glyphs']
    d = nearest(lib, yard['letters'])
    known = np.array([c in base_chars for _, c, _ in yard['letters']])
    chars = [c for t in yard['texts'] for c in t if c != ' ']
    table = join_table(prof['occ'])
    rate = sum(j for j, _ in table.values()) / max(1, sum(n for _, n in table.values()))
    p = lambda k: (table.get(k, (0, 0))[0] + JOIN_PRIOR * rate) / (table.get(k, (0, 0))[1] + JOIN_PRIOR)
    rep = V.predict(lib, {c: t for c, t in yard['limits'].items() if c in base_chars}, yard['texts']).values()
    half = np.array([li % 2 == 0 for li, _, _ in yard['letters']])
    return {'error': float(d.mean()), 'missing': sum(c not in lib for c in chars) / len(chars), 'known': float(d[known].mean()),
            'repeats': sum(r['repeats'] for r in rep) / max(1, sum(r['pairs'] for r in rep)),
            'joins': float(np.mean([(p(k) - j) ** 2 for k, j in yard['joins']])) if yard['joins'] else np.nan,
            'gap': H.wasserstein(letter_gaps(prof['occ'], prof['sc']), yard['gaps']),
            'halves': float(abs(d[half].mean() - d[~half].mean()))}


def drawn_defects(prof, yard, texts):
    """Mean difference between the defect rates of the held-out words as penclone writes them and those of the writer's lines."""
    import run_experiments as E
    if len(texts) < 2:
        return np.nan
    own = own_templates(prof['occ'])
    lay = measure(prof['pages'], prof['man'], prof['xh_pt'], own)
    lay['drift'], lay['letter_spacing'] = H.rest_drift(lay['drift'], prof['glyphs']), prof['spacing']
    c, out = E.CONDITIONS['M2'], []
    D.W = types.SimpleNamespace(T=yard['T'])
    for seed in (1, 2):
        pages, man, _ = H.render(texts, prof['glyphs'], lay, str(seed), c['style'], c['ms'], prof['xh_pt'], prof['man'])
        L, wg, st = D.judge(pages, man, prof, yard['ref'])
        got = rates(D.count_defects(L, wg, yard['ref'], st['words'], st['words_ok']))
        out.append(np.mean([abs(got[k] - yard['rates'][k]) for k in got if k in yard['rates']]))
    return float(np.mean(out))


# ------------------------------------------------------------------------------------------------ one writer

def split(writer, r):
    """(held-out, base, candidate) line numbers of split r. Sessions (the forms of IAM-OnDB) stay whole."""
    names = sorted(set(writer['session']))
    group = {s: k % GROUPS for k, s in enumerate(names)}
    of = lambda g: [i for i, s in enumerate(writer['session']) if group[s] == g % GROUPS]
    return of(r), of(r + 1), sorted(of(r + 2) + of(r + 3))


def choices(known, texts, lang, rules=None, draws=DRAWS):
    """{name: chosen texts (indices)} of all strategies, every one with the same writing time."""
    budget = BUDGET * G.CHARS_PER_MINUTE
    out = {f'random {d}': random_order(texts, d) for d in range(draws)}
    out['coverage'] = coverage_order(known, texts, lang)
    for name, rule in (rules or COMPARED).items():
        out[name] = uncertainty_order(known, texts, {**UNCERTAINTY, **rule})
    return {name: fill(order, texts, budget) for name, order in out.items()}


def run_split(writer, whole, r, rules=None, draws=DRAWS, draw_lines=True):
    test, base, pool = split(writer, r)
    first = profile(writer, base)
    picked = choices(knowledge(first), [writer['texts'][i] for i in pool], writer['lang'], rules, draws)
    yard = yardstick(writer, whole, test)
    profs = {'base': first, **{k: profile(writer, base + [pool[i] for i in v]) for k, v in picked.items()}, 'all': profile(writer, base + pool)}
    have = set.intersection(*[set(p['glyphs']) for p in profs.values()])
    texts = [t for t in (' '.join(w for w in t.split() if set(w) <= have) for t in yard['texts']) if t]
    out = {}
    for name, p in profs.items():
        out[name] = score(p, yard, set(first['glyphs']))
        if draw_lines and name not in {f'random {d}' for d in range(DRAWN, draws)}:
            out[name]['defects'] = drawn_defects(p, yard, texts)
        if name in picked:
            lines = [pool[i] for i in picked[name]]
            out[name]['characters'], out[name]['lines'] = sum(len(writer['texts'][i]) for i in lines), len(lines)
            if writer['seconds']:
                out[name]['seconds'] = sum(writer['seconds'][i] for i in lines)
    return out


def run_writer(writer, splits=GROUPS, rules=None, draws=DRAWS, draw_lines=True):
    """Mean over the splits: {condition: {measure: value}}, the random draws pooled into 'random', with their spread."""
    whole = profile(writer, range(len(writer['texts'])))
    rows = []
    for r in range(splits):
        res = run_split(writer, whole, r, rules, draws, draw_lines)
        rand = [res.pop(f'random {d}') for d in range(draws)]
        res['random'] = {k: float(np.mean([x[k] for x in rand if k in x])) for k in rand[0]}
        res['random']['draws_sd'] = float(np.std([x['error'] for x in rand], ddof=1)) if draws > 1 else np.nan
        rows.append(res)
    return {c: {k: float(np.nanmean(v)) if np.isfinite(v := [x[c][k] for x in rows]).any() else None for k in rows[0][c]} for c in rows[0]}


# ------------------------------------------------------------------------------------------------ statistics

def holm(p):
    """Adjusted p values."""
    order, out, top = np.argsort(p), np.empty(len(p)), 0.0
    for k, i in enumerate(order):
        top = max(top, min(1.0, (len(p) - k) * p[i])); out[i] = top
    return out


def column(rows, c, m):
    return np.array([np.nan if r[c].get(m) is None else r[c][m] for r in rows], float)


def compare(rows, pairs=PAIRS, seed=0):
    """Paired differences over the writers. relative: gain on the primary measure as a share of what random gains over the base."""
    from scipy.stats import wilcoxon
    pick = np.random.default_rng(seed).integers(0, len(rows), (BOOT, len(rows)))
    level = [100 * 0.05 / len(pairs) / 2, 100 - 100 * 0.05 / len(pairs) / 2]
    gained = column(rows, 'base', 'error') - column(rows, 'random', 'error')
    out, tests = {}, []
    for a, b in pairs:
        d = column(rows, b, 'error') - column(rows, a, 'error')
        boot = d[pick].mean(1) / gained[pick].mean(1)
        q = {'relative_gain': float(d.mean() / gained.mean()), 'ci_corrected': [float(x) for x in np.percentile(boot, level)],
             'better_for': int((d > 0).sum()), 'writers': len(d), 'difference': float(-d.mean()), 'secondary': {}}
        for m in SECONDARY:
            x = column(rows, a, m) - column(rows, b, m) if m in rows[0][a] else np.array([])
            x = x[np.isfinite(x)]
            if len(x) < 6:
                continue
            means = x[np.random.default_rng(seed).integers(0, len(x), (BOOT, len(x)))].mean(1)
            q['secondary'][m] = s = {'difference': float(x.mean()), 'ci95': [float(v) for v in np.percentile(means, [2.5, 97.5])],
                                     'p': float(wilcoxon(x).pvalue) if np.any(x) else 1.0}
            tests.append(s)
        out[f'{a} - {b}'] = q
    for s, p in zip(tests, holm([s['p'] for s in tests])):
        s['p_holm'] = float(p)
        s['worse'] = bool(p <= 0.05 and s['difference'] > 0)
    for q in out.values():
        q['decision'] = decide(q)
    return out


def decide(q):
    low, high = q['ci_corrected']
    worse = any(s['worse'] for s in q['secondary'].values())
    if low > 0 and q['relative_gain'] >= MIN_GAIN and not worse:
        return 'adopt'
    return 'drop' if high < MIN_GAIN or (worse and low <= 0) else 'open'


def rounded(x):
    if isinstance(x, dict):
        return {k: rounded(v) for k, v in x.items()}
    if isinstance(x, list):
        return [rounded(v) for v in x]
    return round(x, 4) if isinstance(x, float) else x


def summary(rows):
    names = [c for c in rows[0]]
    return {c: {m: float(np.nanmean(v)) for m in rows[0][c] if np.isfinite(v := column(rows, c, m)).any()} for c in names}


# ------------------------------------------------------------------------------------------------ data

def iam_writer(wid, lines):
    """Lines of one IAM writer, straightened, baseline at 0; seconds from the first to the last pen movement of a line."""
    out = {'id': wid, 'lang': 'en', 'texts': [], 'ink': [], 'session': [], 'seconds': []}
    for text, fn in sorted(lines, key=lambda t: t[1]):
        st = iam.strokes_of(fn)
        if not st:
            continue
        st, base = iam.straighten(st)
        times = [float(p.get('time')) for p in ET.parse(fn).getroot().iter('Point')]
        out['texts'].append(text)
        out['ink'].append([s - [0, base] for s in st])
        out['session'].append(os.path.basename(fn).rsplit('-', 1)[0])
        out['seconds'].append(max(times) - min(times))
    return out


def sheet_writer(name):
    """The written sentence sheet of a profile (read only); every line is a session of its own."""
    W = H.Writer(name)
    out = {'id': 'sheet', 'lang': W.man.get('lang', 'de'), 'texts': [], 'ink': [], 'session': [], 'seconds': None}
    for page in sorted({ln['page'] for ln in W.man['lines']}):
        lines = [ln for ln in W.man['lines'] if ln['page'] == page]
        for ln, idx in zip(lines, assign_lines(W.pages[page], lines, W.man['row_height_pt']).values()):
            if idx:
                out['texts'].append(ln['text'])
                out['ink'].append([np.asarray(W.pages[page][i], float) - [0, ln['baseline']] for i in idx])
                out['session'].append(len(out['session']))
    return out


INDEX = None


def iam_job(args):
    wid, kw, key = args
    fn = os.path.join(H.CACHE, 'sample-choice', key, wid + '.json')
    if os.path.exists(fn):
        with open(fn, encoding='utf-8') as f:
            return wid, json.load(f)
    res = run_writer(iam_writer(wid, INDEX[wid]), **kw)
    os.makedirs(os.path.dirname(fn), exist_ok=True)
    with open(fn, 'w', encoding='utf-8') as f:
        json.dump(res, f)
    return wid, res


def code_key(kw):
    """Cached numbers of a writer belong to this code and these settings."""
    import glob
    import hashlib
    files = [os.path.join(H.ROOT, 'research', n) for n in ('sample_choice.py', 'line_defects.py', 'harness.py', 'iam.py', 'run_experiments.py', 'render_lines.mjs')]
    files += sorted(glob.glob(os.path.join(H.ROOT, 'pipeline', '*.py')) + glob.glob(os.path.join(H.ROOT, 'engine', '*.js')))
    return H.fingerprint(files) + '-' + hashlib.sha256(json.dumps(kw, sort_keys=True).encode()).hexdigest()[:8]


def iam_rows(half, jobs, kw):
    global INDEX
    with open(os.path.join(H.CACHE, 'iam-survey.json'), encoding='utf-8') as f:      # written by run_iam.py
        chosen = [w for w, share, _ in json.load(f) if share >= 0.5][0 if half == 'dev' else 1::2]
    INDEX = iam.writers_index()
    key, t0, rows = code_key(kw), time.time(), []
    with mp.get_context('fork').Pool(jobs) as pool:
        for wid, res in pool.imap(iam_job, [(w, kw, key) for w in chosen], chunksize=1):
            rows.append(res)
            print(f'  {len(rows)} of {len(chosen)} writers, {time.time() - t0:.0f} s', file=sys.stderr, flush=True)
    return rows


def show(out):
    cols = [m for m in ('error',) + SECONDARY + ('halves', 'draws_sd', 'characters', 'lines', 'seconds')]
    print(f'{"":14s}' + ''.join(f'{m:>11s}' for m in cols))
    for c, v in out['means'].items():
        print(f'{c:14s}' + ''.join(f'{v[m]:11.4f}' if m in v else f'{"-":>11s}' for m in cols))
    for name, q in out.get('comparisons', {}).items():
        low, high = q['ci_corrected']
        print(f'{name}: {q["relative_gain"]:+.1%} of the gain of random [{low:+.1%}, {high:+.1%}], better for {q["better_for"]} of {q["writers"]} -> {q["decision"]}')
        for m, s in q['secondary'].items():
            print(f'   {m:8s} {s["difference"]:+.4f} [{s["ci95"][0]:+.4f}, {s["ci95"][1]:+.4f}]  p {s["p"]:.3f}, Holm {s["p_holm"]:.3f}{"  <- worse" if s["worse"] else ""}')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile', nargs='?')
    ap.add_argument('--iam', choices=['dev', 'eval'])
    ap.add_argument('--rules', action='store_true', help='with --iam dev: the settings of the uncertainty rule in RULES')
    ap.add_argument('--jobs', type=int, default=3)
    ap.add_argument('--out', help='write the aggregates as JSON')
    a = ap.parse_args()
    if bool(a.profile) == bool(a.iam) or (a.rules and a.iam != 'dev'):
        ap.error('give a profile or --iam dev|eval; --rules only with --iam dev')
    out = {'budget_minutes': BUDGET, 'characters_per_minute': G.CHARS_PER_MINUTE, 'rules': {k: {**UNCERTAINTY, **v} for k, v in (RULES if a.rules else COMPARED).items()}, 'min_gain': MIN_GAIN}
    if a.iam:
        kw = {'splits': IAM_SPLITS, 'rules': RULES, 'draws': 3, 'draw_lines': False} if a.rules else {'splits': IAM_SPLITS}
        rows = iam_rows(a.iam, a.jobs, kw)
        out['data'], out['writers'], out['means'] = f'IAM-OnDB, {a.iam}', len(rows), summary(rows)
        out['comparisons'] = compare(rows, [(r, 'random') for r in ('coverage', *RULES)] if a.rules else PAIRS)
    else:
        out['data'], out['writers'] = 'one written sheet', 1
        out['means'] = summary([run_writer(sheet_writer(a.profile))])      # one writer: no interval over writers, no decision
    out = rounded(out)
    show(out)
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(out, f, indent=1)


if __name__ == '__main__':
    main()
