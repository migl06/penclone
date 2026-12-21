"""Blind test for people: which of two lines is the writer's real hand?

    python3 research/blind_test.py PROFILE [--conditions beta2,J2] [--pairs 17] [--forms 2] [--repeat SOURCE]
    python3 research/blind_test.py --score ANSWERS.json [ANSWERS.json ...]

Each item shows one held-out sentence twice, as the writer wrote it and as penclone writes it, in random order. Both go
through the same drawing code with the same pen width and scale. Several versions can share one session, so that they are
compared under the same conditions: then no sentence appears twice on a page (a rater would recognise the real line the second
time), and the forms swap which version writes which sentence. Give the forms to the raters in turn.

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
Sekunden und rate, wenn du es nicht weißt. Es gibt keine Rückmeldung während des Tests.</p><div id="app"></div></main>
<script>const TEST=__TEST__,ITEMS=__ITEMS__;let ans={},i=0;const app=document.getElementById('app');
function show(){if(i>=ITEMS.length){const out=JSON.stringify({test:TEST,answers:ans});app.innerHTML='<div class="card"><b>Fertig.</b> Kopiere diesen Text und gib ihn weiter:<br><textarea readonly>'+out+'</textarea></div>';return}
const it=ITEMS[i];app.innerHTML='<div class="card"><small>'+(i+1)+' / '+ITEMS.length+'</small><div><b>A</b><img alt="Zeile A" src="data:image/png;base64,'+it.a+'"></div><div><b>B</b><img alt="Zeile B" src="data:image/png;base64,'+it.b+'"></div><label><input type="checkbox" id="same"> Ich sehe keinen Unterschied</label><label><input type="checkbox" id="both"> Beide wirken nachgemacht</label><p>Welche ist echt? (Bitte immer eine wählen.)</p><button onclick="pick(\\'a\\')">A ist echt</button><button onclick="pick(\\'b\\')">B ist echt</button></div>'}
function pick(s){ans[ITEMS[i].id]={pick:s,same:document.getElementById('same').checked,both:document.getElementById('both').checked};i++;show()}show();</script></html>"""


def assign(sentences, versions, per_version, forms, rng):
    """Which version writes which sentence on which form: [[(sentence, version)]] per form. No sentence twice on a form, equal
    numbers per version, and the versions rotate over the sentences from form to form."""
    k = min(per_version, len(sentences) // len(versions))
    chosen = rng.sample(sorted(sentences), k * len(versions))
    out = []
    for f in range(forms):
        items = [(s, versions[(i + f) % len(versions)]) for i, s in enumerate(chosen)]
        rng.shuffle(items)
        out.append(items)
    return out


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


def build(profile, conditions, n_pairs, forms, repeat=None):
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
    for f, items in enumerate(assign(usable, versions, n_pairs, forms, rng), 1):
        shown, key = [], {}
        for q, (li, version) in enumerate(items, 1):
            left = rng.random() < 0.5
            a, b = (real[li], gen[version][li]) if left else (gen[version][li], real[li])
            shown.append({'id': f'q{q:02d}', 'a': png64(a), 'b': png64(b)})
            key[f'q{q:02d}'] = {'real': 'a' if left else 'b', 'version': version, 'text': W.man['lines'][li]['text']}
        name = f'{test}-{f}'
        with open(os.path.join(out, f'form{f}.html'), 'w', encoding='utf-8') as fh:
            fh.write(PAGE.replace('__TEST__', json.dumps(name)).replace('__ITEMS__', json.dumps(shown)))
        with open(os.path.join(out, f'key{f}.json'), 'w', encoding='utf-8') as fh:
            json.dump(key, fh, ensure_ascii=False)
        print(f'form {f}: {len(shown)} pairs, {len(shown) // len(versions)} per version -> {os.path.join(out, f"form{f}.html")}')
    if len(usable) // len(versions) < n_pairs:
        print(f'note: only {len(usable)} usable sentences for {len(versions)} versions; {n_pairs} pairs per version were asked for')
    print(f'keys (do not open before the test) -> {out}')


def wilson(ok, n, z=1.96):
    """95 % interval of a share."""
    p, d = ok / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(m - h), float(m + h)


def tally(answers, key):
    """{version: {'n', 'correct', 'same', 'both', 'picked_a'}} for one rater. The forced choice alone decides 'correct'."""
    out = {}
    for q, given in answers.items():
        k, given = key[q], given if isinstance(given, dict) else {'pick': given}
        t = out.setdefault(k.get('version', '?'), {'n': 0, 'correct': 0, 'same': 0, 'both': 0, 'picked_a': 0})
        t['n'] += 1; t['correct'] += given['pick'] == k['real']; t['picked_a'] += given['pick'] == 'a'
        t['same'] += bool(given.get('same')); t['both'] += bool(given.get('both'))
    return out


def score(files):
    from scipy.stats import binomtest
    for r, fn in enumerate(files, 1):
        with open(fn, encoding='utf-8') as f:
            sheet = json.load(f)
        test, form = sheet['test'].rsplit('-', 1)
        with open(os.path.join(OUT, os.path.basename(test), f'key{int(form)}.json'), encoding='utf-8') as f:
            key = json.load(f)
        for version, t in sorted(tally(sheet['answers'], key).items()):
            n, lo_hi = t['n'], wilson(t['correct'], t['n'])
            extra = f'no difference seen {t["same"]}, both look generated {t["both"]}'
            if version == 'real':
                print(f'rater {r}, two real lines: picked A in {t["picked_a"]} of {n}; {extra}')
            else:
                print(f'rater {r}, {version}: {t["correct"]} of {n} correct ({t["correct"] / n:.0%}, 95 % interval {lo_hi[0]:.0%} to '
                      f'{lo_hi[1]:.0%}, chance 50 %, p = {binomtest(t["correct"], n, 0.5).pvalue:.3f}); {extra}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile', nargs='?')
    ap.add_argument('--conditions', default='beta2,J2', help='versions to compare: conditions of research/run_experiments.py')
    ap.add_argument('--pairs', type=int, default=20, help='pairs per version')
    ap.add_argument('--forms', type=int, default=2, help='counterbalanced versions of the page')
    ap.add_argument('--repeat', help='second written sheet of the same sentences (folder in samples/) for real-against-real pairs')
    ap.add_argument('--score', nargs='+', metavar='ANSWERS')
    a = ap.parse_args()
    if a.score:
        score(a.score)
    elif a.profile:
        build(a.profile, a.conditions.split(','), a.pairs, a.forms, a.repeat)
    else:
        ap.error('give a profile, or --score with answer files')
