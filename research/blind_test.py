"""Blind test for people: which of two lines is the writer's real hand?

    python3 research/blind_test.py PROFILE [--conditions beta2,J2] [--short] [--pairs 17] [--forms 4] [--repeat SOURCE]
    python3 research/blind_test.py --score ANSWERS.json [ANSWERS.json ...]

Each item shows one held-out sentence twice, as the writer wrote it and as penclone writes it, in random order. Both go
through the same drawing code with the same pen width and scale. Several versions can share one session, so that they are
compared under the same conditions: then no sentence appears twice on a page (a rater would recognise the real line the second
time), and the forms swap which version writes which sentence. The real line stands on each side equally often per version and
form, in random order. Forms share real lines, so give each rater one form only: form 1 to the first rater, form 2
to the second and so on. The page asks for a rater code, and --score marks several forms of one rater as not independent. After the
results per rater, --score compares the versions over all raters, with the first form of each rater only.

--short makes forms for one sitting of about 5 minutes: 6 pairs per version, so 12 for two versions, with about 25 seconds per pair
(an assumption). The forms then walk through all sentences instead of showing the same ones, and a sentence that comes up again is
written by the other version. A short form needs more raters for the same evidence: see research/blind_power.py.

--repeat SOURCE adds control pairs of two real lines: a second written sheet of the profile with the same sentences. Nobody
can be right there; a preference shows what raters react to besides generation (position, length, ink).

The page does not say which line is which, and neither does its source: the key is a separate file in the cache folder.
Nothing is written to the repository, and the pages must stay local, since they show real handwriting.
"""
import argparse
import base64
import io
import json
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
from run_experiments import CONDITIONS, glyphs_for  # noqa: E402
from segment_v2 import assign_lines  # noqa: E402

SHORT_PAIRS = 6                         # pairs per version on a short form
OUT = os.path.join(H.CACHE, 'blind')   # one sub-folder per test
PX_PER_XH, S, PAD_XH = 16, 3, 0.8


def draw_line(strokes, xh_pt):
    k = PX_PER_XH / xh_pt * S
    a = np.concatenate(strokes)
    x0, y0 = a[:, 0].min() - PAD_XH * xh_pt, a[:, 1].min() - PAD_XH * xh_pt
    w = int((a[:, 0].max() - a[:, 0].min() + 2 * PAD_XH * xh_pt) * k)
    h = int((a[:, 1].max() - a[:, 1].min() + 2 * PAD_XH * xh_pt) * k)
    img = Image.new('L', (w, h), 255)
    dr = ImageDraw.Draw(img)
    r = H.PEN_XH * PX_PER_XH * S / 2
    for s in strokes:
        px = [((x - x0) * k, (y - y0) * k) for x, y in s]
        if len(px) > 1:
            dr.line(px, fill=0, width=int(round(2 * r)), joint='curve')
        for x, y in px[:: max(1, len(px) - 1)]:
            dr.ellipse([x - r, y - r, x + r, y + r], fill=0)
    return img.resize((w // S, h // S), Image.LANCZOS)


def lines_of(pages, man):
    """{line index in man: [strokes]} through the same line assignment as the experiments."""
    out = {}
    by_page = {}
    for li, ln in enumerate(man['lines']):
        by_page.setdefault(ln['page'], []).append((li, ln))
    for page, items in by_page.items():
        st = pages[page]
        per = assign_lines(st, [ln for _, ln in items], man['row_height_pt'])
        for (li, _), (_, idx) in zip(items, per.items()):
            if idx:
                out[li] = [st[i] for i in idx]
    return out


def png64(img):
    b = io.BytesIO()
    img.save(b, 'PNG', optimize=True)
    return base64.b64encode(b.getvalue()).decode()


PAGE = """<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Welche Zeile ist echt?</title><style>
body{font:16px system-ui;margin:0;background:#f6f6f4;color:#222}main{max-width:960px;margin:0 auto;padding:16px}
.card{background:#fff;border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0}
.card img{display:block;max-width:100%;margin:6px 0;border:1px solid #eee}button{font:inherit;padding:8px 14px;margin:4px 6px 4px 0;cursor:pointer}
label{display:block;margin:6px 0}textarea{width:100%;height:120px}small{color:#666}</style>
<main><h1>Welche Zeile ist echt?</h1>
<p>Zu jedem Satz gibt es zwei Zeilen. Wähle die, die du für die echte Handschrift hältst. Nimm dir pro Paar ruhig ein paar
Sekunden und rate, wenn du es nicht weißt. Es gibt keine Rückmeldung während des Tests. Bitte fülle nur ein Formular aus:
Verschiedene Formulare können dieselben Sätze zeigen.</p><div id="app"></div></main>
<script>const TEST=__TEST__,ITEMS=__ITEMS__;let ans={},i=0,rater='';const app=document.getElementById('app');
function start(){app.innerHTML='<div class="card"><label>Dein Kürzel (nicht dein voller Name; bei jedem Formular dasselbe): <input id="rater" maxlength="20"></label><button onclick="begin()">Start</button></div>'}
function begin(){rater=document.getElementById('rater').value.trim();if(rater)show()}
function show(){if(i>=ITEMS.length){app.innerHTML='<div class="card"><b>Fertig.</b> Kopiere diesen Text und gib ihn weiter, oder speichere ihn als Datei:<br><textarea readonly></textarea><a id="save">Als Datei speichern</a></div>';const out=JSON.stringify({test:TEST,rater:rater,answers:ans}),a=document.getElementById('save');app.querySelector('textarea').value=out;a.href='data:application/json;charset=utf-8,'+encodeURIComponent(out);a.download='answers-'+TEST+'.json';return}
const it=ITEMS[i];app.innerHTML='<div class="card"><small>'+(i+1)+' / '+ITEMS.length+'</small><div><b>A</b><img alt="Zeile A" src="data:image/png;base64,'+it.a+'"></div><div><b>B</b><img alt="Zeile B" src="data:image/png;base64,'+it.b+'"></div><label><input type="checkbox" id="same"> Ich sehe keinen Unterschied</label><label><input type="checkbox" id="both"> Beide wirken nachgemacht</label><p>Welche ist echt? (Bitte immer eine wählen.)</p><button onclick="pick(\\'a\\')">A ist echt</button><button onclick="pick(\\'b\\')">B ist echt</button></div>'}
function pick(s){ans[ITEMS[i].id]={pick:s,same:document.getElementById('same').checked,both:document.getElementById('both').checked};i++;show()}start();</script></html>"""


def assign(sentences, versions, per_version, forms, rng, spread=False):
    """Which version writes which sentence on which form: [[(sentence, version)]] per form. No sentence twice on a form, equal
    numbers per version, and the versions rotate over the sentences from form to form.

    All forms show the same sentences, or with spread each form goes on in the shuffled list where the last one stopped. Every
    sentence then comes up once before any comes up again, and the versions rotate from one pass through the list to the next."""
    k = min(per_version, len(sentences) // len(versions))
    if spread:
        n, size = len(sentences) // len(versions) * len(versions), k * len(versions)
        order, out = rng.sample(sorted(sentences), n), []
        for f in range(forms):
            slots = [divmod(p, n) for p in range(f * size, (f + 1) * size)]           # (pass, place in the list)
            out.append([(order[i], versions[(i + again) % len(versions)]) for again, i in slots])
            rng.shuffle(out[-1])
        return out
    chosen = rng.sample(sorted(sentences), k * len(versions))
    out = []
    for f in range(forms):
        items = [(s, versions[(i + f) % len(versions)]) for i, s in enumerate(chosen)]
        rng.shuffle(items)
        out.append(items)
    return out


def real_sides(items, rng):
    """The side ('a' or 'b') of the real line for every (sentence, version) of a form, in random order. Per version and over the
    whole form the two sides differ by at most one."""
    sides, first = [None] * len(items), rng.randrange(2)
    by_version = {}
    for q, (_, version) in enumerate(items):
        by_version.setdefault(version, []).append(q)
    groups = list(by_version.values())
    rng.shuffle(groups)
    dealt = 0
    for group in groups:
        rng.shuffle(group)
        for q in group:                                      # dealt in turn over all versions, so odd numbers even out
            sides[q] = 'ab'[(first + dealt) % 2]
            dealt += 1
    return sides


def make_form(name, items, real, gen, texts, rng):
    """(HTML page, key) of one form. The page holds only the pictures in the order shown; which one is real is in the key."""
    shown, key = [], {}
    for q, ((li, version), side) in enumerate(zip(items, real_sides(items, rng)), 1):
        a, b = (real[li], gen[version][li]) if side == 'a' else (gen[version][li], real[li])
        shown.append({'id': f'q{q:02d}', 'a': png64(a), 'b': png64(b)})
        key[f'q{q:02d}'] = {'real': side, 'version': version, 'text': texts[li]}
    return PAGE.replace('__TEST__', json.dumps(name)).replace('__ITEMS__', json.dumps(shown)), key


def generated_lines(W, cid, seed):
    """{line index: (image of the generated line, x-height of the fold)}"""
    cond, out = CONDITIONS[cid], {}
    for f in (0, 1):
        order = sorted(W.fold(f)[1])
        t = W.train(f, *H.train_args(cond))
        texts = [W.man['lines'][i]['text'] for i in order]
        gp, gm, _ = H.render(texts, glyphs_for(W, cond, t, f), t['layout'], str(seed), cond['style'], cond['ms'], t['xh_pt'], W.man,
                             legacy=not cond.get('app'))
        for j, strokes in lines_of(gp, gm).items():
            out[order[j]] = draw_line(strokes, t['xh_pt'])
    return out


def build(profile, conditions, n_pairs, forms, repeat=None, spread=False):
    W, rng = H.Writer(profile), random.SystemRandom()
    xh = {i: W.train(f)['xh_pt'] for f in (0, 1) for i in W.fold(f)[1]}
    real = {i: draw_line(s, xh[i]) for i, s in lines_of(W.pages, W.man).items()}
    gen = {c: generated_lines(W, c, rng.randrange(10 ** 6)) for c in conditions}
    usable = [i for i in real if all(i in g for g in gen.values())]
    versions = list(conditions)
    if repeat:
        again = H.Writer(profile, repeat)
        text = {ln['text']: i for i, ln in enumerate(W.man['lines'])}
        axh = again.scale(set(range(again.n)))[1]
        gen['real'] = {text[again.man['lines'][i]['text']]: draw_line(s, axh)
                       for i, s in lines_of(again.pages, again.man).items() if again.man['lines'][i]['text'] in text}
        usable = [i for i in usable if i in gen['real']]
        versions.append('real')
    test = f'{rng.randrange(16 ** 8):08x}'
    out = os.path.join(OUT, test)
    os.makedirs(out, exist_ok=True)
    plan = assign(usable, versions, n_pairs, forms, rng, spread)
    for f, items in enumerate(plan, 1):
        page, key = make_form(f'{test}-{f}', items, real, gen, [ln['text'] for ln in W.man['lines']], rng)
        with open(os.path.join(out, f'form{f}.html'), 'w', encoding='utf-8') as fh:
            fh.write(page)
        with open(os.path.join(out, f'key{f}.json'), 'w', encoding='utf-8') as fh:
            json.dump(key, fh, ensure_ascii=False)
        print(f'form {f}: {len(items)} pairs, {len(items) // len(versions)} per version -> {os.path.join(out, f"form{f}.html")}')
    if len(usable) // len(versions) < n_pairs:
        print(f'note: only {len(usable)} usable sentences for {len(versions)} versions; {n_pairs} pairs per version were asked for')
    print(f'{len({s for items in plan for s, _ in items})} different sentences on {forms} form(s) together')
    print('give each rater ONE form only: forms can show the same real lines, so a second form is not an independent result')
    print(f'keys (do not open before the test) -> {out}')


def wilson(ok, n, z=1.96):
    """95 % interval of a share."""
    p, d = ok / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(m - h), float(m + h)


def tally(answers, key):
    """{version: {'n', 'correct', 'same', 'both', 'picked_a', 'real_a', 'correct_a'}} for one rater. The forced choice alone
    decides 'correct'; 'real_a' counts the pairs with the real line on side A, 'correct_a' the correct answers among them."""
    out = {}
    for q, given in answers.items():
        k, given = key[q], given if isinstance(given, dict) else {'pick': given}
        t = out.setdefault(k.get('version', '?'), dict.fromkeys(('n', 'correct', 'same', 'both', 'picked_a', 'real_a', 'correct_a'), 0))
        ok, real_a = given['pick'] == k['real'], k['real'] == 'a'
        t['n'] += 1; t['correct'] += ok; t['picked_a'] += given['pick'] == 'a'
        t['same'] += bool(given.get('same')); t['both'] += bool(given.get('both'))
        t['real_a'] += real_a; t['correct_a'] += ok and real_a
    return out


def side_result(t):
    """The answers split by the side of the real line, as text."""
    def part(ok, n):
        return f'{ok} of {n} correct ({ok / n:.0%})' if n else 'no pairs'
    return (f'real line on A: {part(t["correct_a"], t["real_a"])}, on B: '
            f'{part(t["correct"] - t["correct_a"], t["n"] - t["real_a"])}; picked A in {t["picked_a"]} of {t["n"]} ({t["picked_a"] / t["n"]:.0%})')


def independence_notes(raters):
    """Warnings about the answer files, given the rater code of each file (None in files from before the code existed)."""
    files = {}
    for i, code in enumerate(raters, 1):
        files.setdefault(' '.join(str(code or '').split()).casefold(), []).append(str(i))
    unknown = files.pop('', [])
    notes = [f'NOT INDEPENDENT: files {", ".join(f)} are from one rater ("{code}"), who saw real lines more than once; '
             'do not add them up or count them as several raters' for code, f in files.items() if len(f) > 1]
    if unknown and len(raters) > 1:
        notes.append(f'independence unknown: no rater code in file {", ".join(unknown)}; if one person filled in several of the files, '
                     'they are not independent (add the same "rater" to these files to mark them)')
    return notes


def compare(sheets, rounds=10000):
    """How often the raters find the real line, per version, over all sheets [(test, form, answers, key)], one sheet per rater.
    Returns {'versions': {version: (correct, n)}} and, for exactly two versions, 'diff' (second minus first), 'interval' and 'p'.

    The answers are not independent: every rater judges many pairs, and every sentence is judged by all raters. The p value
    therefore repeats the draw of the test itself: which sentence got which versions on the forms was random (assign), so these
    assignments are exchanged between the sentences, for all raters at once. Short forms show different sentences; there only
    sentences that appear on the same forms are exchanged, so every rater keeps the sentences that were really judged. The
    interval draws whole sentences again. Both speak about these raters, not about other people."""
    rows, plan = [], {}                                       # (sentence, form, correct); {sentence: {form: version}}
    for r, (test, form, answers, key) in enumerate(sheets):
        for q, k in key.items():
            plan.setdefault((test, k['text']), {})[form] = k['version']
            if q in answers:
                given = answers[q]
                pick = given['pick'] if isinstance(given, dict) else given
                rows.append(((test, k['text']), form, pick == k['real']))
    versions = sorted({v for p in plan.values() for v in p.values()}, key=lambda v: (v != 'beta2', v))
    sentences = sorted(plan)
    at = {s: i for i, s in enumerate(sentences)}
    sent = np.array([at[s] for s, _, _ in rows])
    ok = np.array([o for *_, o in rows], float)
    second = np.array([plan[s][f] == versions[-1] for s, f, _ in rows])
    out = {'versions': {v: (int(sum(o for s, f, o in rows if plan[s][f] == v)), sum(plan[s][f] == v for s, f, _ in rows))
                        for v in versions if v != 'real'}}    # with control pairs ('real') there are three versions: totals only
    if len(versions) != 2 or not 0 < second.sum() < len(rows):
        return out

    def diff(is_second, weight):
        a, b = weight * ~is_second, weight * is_second
        return (ok * b).sum() / b.sum() - (ok * a).sum() / a.sum() if a.sum() and b.sum() else np.nan
    rng, one = np.random.default_rng(1), np.ones(len(rows))
    out['diff'] = float(diff(second, one))
    forms = sorted({(s[0], f) for s, f, _ in rows})
    col = np.array([forms.index((s[0], f)) for s, f, _ in rows])
    table = np.array([[plan[s].get(f) == versions[1] for t, f in forms] for s in sentences])
    groups = {}                                               # sentences that can swap their places in the draw
    for i, s in enumerate(sentences):
        groups.setdefault((s[0], tuple(sorted(plan[s]))), []).append(i)
    groups = [np.array(g) for _, g in sorted(groups.items())]
    null, boot = [], []
    for _ in range(rounds):
        order = np.arange(len(sentences))
        for g in groups:
            order[g] = rng.permutation(g)
        null.append(diff(table[order][sent, col], one))
        boot.append(diff(second, np.bincount(rng.integers(0, len(sentences), len(sentences)), minlength=len(sentences))[sent].astype(float)))
    out['p'] = float((1 + np.sum(np.abs(null) >= abs(out['diff']) - 1e-12)) / (1 + rounds))
    out['interval'] = tuple(float(x) for x in np.nanpercentile(boot, [2.5, 97.5]))
    return out


def print_comparison(sheets):
    res = compare(sheets)
    print(f'\nall raters together ({len(sheets)}, first form of each): '
          + ', '.join(f'{v} {ok} of {n} ({ok / n:.0%})' for v, (ok, n) in res['versions'].items() if n))
    if 'diff' in res:
        a, b = res['versions']
        lo, hi = res['interval']
        print(f'{b} minus {a}: {100 * res["diff"]:+.0f} points (95 % interval {100 * lo:+.0f} to {100 * hi:+.0f}, p = {res["p"]:.3f}); '
              + (f'raters find the real line less often against {b}' if res['diff'] < 0 else f'raters do NOT find the real line less often against {b}')
              + ('' if res['p'] < 0.05 else '; the difference may be chance'))
    if len(sheets) < 4:
        print(f'note: {len(sheets)} of the 4 raters that #62 asks for (the writer and at least 3 others)')


def score(files):
    from scipy.stats import binomtest
    raters, sheets, seen = [], [], set()
    for r, fn in enumerate(files, 1):
        with open(fn, encoding='utf-8') as f:
            sheet = json.load(f)
        raters.append(sheet.get('rater'))
        test, form = sheet['test'].rsplit('-', 1)
        with open(os.path.join(OUT, os.path.basename(test), f'key{int(form)}.json'), encoding='utf-8') as f:
            key = json.load(f)
        code = ' '.join(str(raters[-1] or '').split()).casefold()
        if not code or code not in seen:
            seen.add(code)
            sheets.append((test, int(form), sheet['answers'], key))
        who = f'file {r}' + (f' (rater "{raters[-1]}")' if raters[-1] else '')
        for version, t in sorted(tally(sheet['answers'], key).items()):
            n, lo_hi = t['n'], wilson(t['correct'], t['n'])
            extra = f'no difference seen {t["same"]}, both look generated {t["both"]}'
            if version == 'real':
                print(f'{who}, two real lines: picked A in {t["picked_a"]} of {n} ({t["picked_a"] / n:.0%}); {extra}')
            else:
                print(f'{who}, {version}: {t["correct"]} of {n} correct ({t["correct"] / n:.0%}, 95 % interval {lo_hi[0]:.0%} to '
                      f'{lo_hi[1]:.0%}, chance 50 %, p = {binomtest(t["correct"], n, 0.5).pvalue:.3f}); {extra}')
                print(f'    {side_result(t)}')
    print_comparison(sheets)
    for note in independence_notes(raters):
        print(note)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile', nargs='?')
    ap.add_argument('--conditions', default='beta2,J2', help='versions to compare: conditions of research/run_experiments.py')
    ap.add_argument('--pairs', type=int, help=f'pairs per version (default 20, with --short {SHORT_PAIRS})')
    ap.add_argument('--short', action='store_true', help='forms of about 5 minutes that share out the sentences between the raters')
    ap.add_argument('--forms', type=int, default=4, help='counterbalanced versions of the page, one per rater')
    ap.add_argument('--repeat', help='second written sheet of the same sentences (folder in samples/) for real-against-real pairs')
    ap.add_argument('--score', nargs='+', metavar='ANSWERS')
    a = ap.parse_args()
    if a.score:
        score(a.score)
    elif a.profile:
        build(a.profile, a.conditions.split(','), a.pairs or (SHORT_PAIRS if a.short else 20), a.forms, a.repeat, a.short)
    else:
        ap.error('give a profile, or --score with answer files')
