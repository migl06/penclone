#!/usr/bin/env python3
"""Make the demo files of the README and the project page (#25) in site/demo/.

Usage: pip install -r pipeline/requirements.txt -r tests/quality/requirements.txt
       python3 tools/make_demo.py [--out site/demo] [--work DIR]

The letters are those of one real writer in the public UJI Pen Characters data set (tools/uji_writer.py, CC BY 4.0; the data is
downloaded to ~/.cache/penclone-demo, not stored in the repository). The script puts them into the normal sample sheets, and the
normal commands do the rest: sample-sheet, import, render. The pages are what penclone writes; only the frame, the labels and the
movement in edit.svg are added here. PENCLONE_HOME points to a temporary folder, so profiles of
the person who runs this are neither read nor changed.
"""
import argparse
import gzip
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from html import escape

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('tools', 'tests/quality', 'tests/e2e', 'tests', 'pipeline')]
from make_inputs import stroke_ops      # noqa: E402
from make_sheet import pdf_bytes        # noqa: E402
from uji_writer import UjiWriter       # noqa: E402

WRITER = 'UPV_W45'
MARK = ('<!-- Made by tools/make_demo.py. Letters: UJI Pen Characters (Version 2), Llorens et al., https://doi.org/10.24432/C5FG8S, '
        'CC BY 4.0; scaled and arranged into text. -->')
INK = '#1f2a5a'
FONT = 'font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif"'
TYPED = 'Lunch moved to 12:30. Please bring the blue folder!'
NOTE = '''Zellatmung: Zusammenfassung

Die Zellatmung findet in den Mitochondrien statt.
Aus Zucker und Sauerstoff entstehen Wasser, Kohlenstoffdioxid und Energie.

1. Zucker wird im Zellplasma zerlegt.
2. Im Citratzyklus wird CO2 frei.
3. Die Atmungskette liefert die meiste Energie.

Merke: Ohne Sauerstoff läuft nur Schritt 1 ab!
Übung bis Donnerstag: Seite 48, Nr. 3 und 5
'''
CARD = '''Dear Anna,

thank you so much for the book and the lovely evening. We laughed a lot, and the soup was perfect!

See you in March,
Ben
'''
EDIT = 'Every stroke stays editable.'


def penclone(home, *args):
    env = {**os.environ, 'PENCLONE_HOME': home, 'PYTHON': sys.executable}
    r = subprocess.run(['node', os.path.join(ROOT, 'bin', 'penclone.js'), *args], env=env, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f'penclone {" ".join(args)}\n{r.stdout}{r.stderr}')


def write_sheet(tmp, lang):
    """A profile from one sample sheet written with the letters of WRITER. Returns (manifest, strokes per page)."""
    f = lambda name: os.path.join(tmp, f'{name}-{lang}')
    ready = os.path.isfile(f('done'))
    if not ready:
        penclone(tmp, 'profile', 'create', lang, '--lang', lang)
        penclone(tmp, 'sample-sheet', '--lang', lang, '--out', f('sheet') + '.pdf')
    with open(f('sheet') + '.json', encoding='utf-8') as h:
        manifest = json.load(h)
    pages, _ = UjiWriter(WRITER).write(manifest)
    if not ready:
        with open(f('written') + '.pdf', 'wb') as h:
            h.write(pdf_bytes([stroke_ops(pages[p]) for p in sorted(pages)]))
        penclone(tmp, 'import', lang, f('written') + '.pdf', '--manifest', f('sheet') + '.json')
        open(f('done'), 'w').close()
    return manifest, pages


def render(tmp, lang, text, name, *options):
    src, out = os.path.join(tmp, name + '.txt'), os.path.join(tmp, name)
    with open(src, 'w', encoding='utf-8') as f:
        f.write(text)
    penclone(tmp, 'render', src, '--profile', lang, '--seed', '1', '-o', out, *options)
    return out


def xopp_strokes(path):
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        found = re.findall(r'<stroke [^>]*width="([\d.]+)[^"]*"[^>]*>([^<]+)</stroke>', f.read())
    return [(float(w), np.array(p.split(), float).reshape(-1, 2)) for w, p in found]


def path(P):
    return 'M' + 'L'.join(f'{x:.1f} {y:.1f}' for x, y in P)


def ink(strokes, x, y, width):
    """Strokes as SVG, scaled so that all of them are `width` wide, top left at (x, y). Returns (svg, height, transform)."""
    A = np.concatenate([p for _, p in strokes])
    lo, k = A.min(0), width / np.ptp(A[:, 0])
    to = lambda p: (p - lo) * k + [x, y]
    svg = ''.join(f'<path d="{path(to(p))}" stroke-width="{w * k:.2f}"/>' for w, p in strokes)
    return f'<g fill="none" stroke="{INK}" stroke-linecap="round" stroke-linejoin="round">{svg}</g>', np.ptp(A[:, 1]) * k, to, k


def svg(w, h, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h:.0f}" role="img">\n{MARK}\n<title>{escape(title)}</title>\n'
            f'<rect width="{w}" height="{h:.0f}" rx="12" fill="#fff"/>\n{body}\n</svg>\n')


def label(x, y, text):
    return f'<text x="{x}" y="{y:.0f}" {FONT} font-size="17" font-weight="600" fill="#525d69">{escape(text)}</text>'


def hero(manifest, pages, typed):
    lines = [ln for ln in manifest['lines'] if ln['page'] == 1][1:3]
    rows = []
    for ln in lines:
        near = [s for s in pages[1] if abs(np.median(s[:, 1]) - ln['baseline'] + 6) < manifest['row_height_pt'] / 2]
        rows += [(1.5, s) for s in near]
    k = 0.72
    out, y = [label(40, 44, '1  You write sample sentences once')], 62
    a, ha, _, _ = ink(rows, 40, y, 820 * k)
    y += ha + 48
    out += [a, label(40, y, '2  You type any other text')]
    out.append(f'<rect x="40" y="{y + 16:.0f}" width="820" height="52" rx="8" fill="#f3f4f6"/><text x="58" y="{y + 49:.0f}" '
               f'font-family="ui-monospace, Menlo, Consolas, monospace" font-size="21" fill="#1e242b">{escape(TYPED)}</text>')
    y += 116
    out.append(label(40, y, '3  penclone writes it with your letters, as editable pen strokes'))
    b, hb, _, _ = ink(typed, 40, y + 22, 820)
    y += 22 + hb + 34
    out += [b, f'<text x="40" y="{y:.0f}" {FONT} font-size="13" fill="#6b7280">Letters of one writer from the public UJI Pen Characters data set (CC BY 4.0), arranged by a script.</text>']
    return svg(900, y + 20, f'Sample sentences in handwriting, then the typed text "{TYPED}", then that text in the same handwriting', '\n'.join(out))


def edit(strokes):
    """One stroke of an exported line is selected, moved away and put back."""
    body, h, to, k = ink(strokes, 40, 74, 820)
    i = max(range(len(strokes)), key=lambda n: np.hypot(*np.diff(strokes[n][1], axis=0).T).sum())
    w, p = strokes[i]
    P = to(p)
    lo, hi = P.min(0) - 7, P.max(0) + 7
    still = body.replace(f'<path d="{path(P)}" stroke-width="{w * k:.2f}"/>', '', 1)
    assert still != body
    css = ('<style>.m{animation:m 8s ease-in-out infinite}.b{animation:b 8s linear infinite}'
           '@keyframes m{0%,20%{transform:none}38%,62%{transform:translate(14px,52px)}80%,100%{transform:none}}'
           '@keyframes b{0%,10%{opacity:0}14%,86%{opacity:1}90%,100%{opacity:0}}'
           '@media (prefers-reduced-motion:reduce){.m,.b{animation:none}}</style>')
    moving = (f'<g class="m"><path d="{path(P)}" fill="none" stroke="{INK}" stroke-width="{w * k:.2f}" stroke-linecap="round" stroke-linejoin="round"/>'
              f'<rect class="b" x="{lo[0]:.1f}" y="{lo[1]:.1f}" width="{hi[0] - lo[0]:.1f}" height="{hi[1] - lo[1]:.1f}" fill="#1d4ed81a" stroke="#1d4ed8" stroke-dasharray="5 4"/></g>')
    out = [css, label(40, 44, 'Every letter is made of pen strokes that you can select, move or erase'), still, moving]
    y = 74 + h + 80
    out.append(f'<text x="40" y="{y:.0f}" {FONT} font-size="13" fill="#6b7280">Illustration with the strokes of an exported file, not a recording of an app.</text>')
    return svg(900, y + 20, 'One pen stroke of a handwritten line is selected, moved and put back', '\n'.join(out))


def page(path_in, title, height):
    """A rendered page as it is, cut to its upper part (mm)."""
    with open(path_in, encoding='utf-8') as f:
        s = f.read()
    w = float(re.search(r'viewBox="0 0 ([\d.]+)', s)[1])
    head, rest = s.split('>', 1)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:g} {height}" role="img">\n{MARK}\n<title>{escape(title)}</title>{rest}'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(ROOT, 'site', 'demo'))
    ap.add_argument('--work', help='keep the synthetic profiles in this folder and reuse them (only for work on the layout)')
    a = ap.parse_args()
    out = a.out
    os.makedirs(out, exist_ok=True)
    if a.work:
        os.makedirs(a.work, exist_ok=True)
    with (nullcontext(a.work) if a.work else tempfile.TemporaryDirectory()) as tmp, ThreadPoolExecutor(2) as pool:
        en, de = pool.map(lambda lang: write_sheet(tmp, lang), ('en', 'de'))
        wide = ('--page', '400x100', '--margin', '10')
        files = {
            'hero.svg': hero(*en, xopp_strokes(render(tmp, 'en', TYPED, 'typed.xopp', *wide))),
            'edit.svg': edit(xopp_strokes(render(tmp, 'en', EDIT, 'edit.xopp', *wide))),
            'study-note.svg': page(render(tmp, 'de', NOTE, 'note.svg', '--paper', 'lined'), 'German study note in handwriting on lined paper', 148),
            'card.svg': page(render(tmp, 'en', CARD, 'card.svg', '--page', '148x105', '--margin', '12', '--pages', '1', '--pen', 'fineliner'), 'English thank-you card in handwriting', 105),
        }
        with open(render(tmp, 'de', NOTE, 'note.xopp', '--paper', 'lined'), 'rb') as f:
            xopp = f.read()
    for name, text in files.items():
        with open(os.path.join(out, name), 'w', encoding='utf-8') as f:
            f.write(text)
    with open(os.path.join(out, 'study-note.xopp'), 'wb') as f:
        f.write(xopp)
    print('\n'.join(f'{n}: {os.path.getsize(os.path.join(out, n)) // 1024} KB' for n in sorted(os.listdir(out))))


if __name__ == '__main__':
    main()
