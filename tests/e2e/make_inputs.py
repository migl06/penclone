"""Synthetic inputs for the installed-package test (tests/e2e/installed.mjs). No real handwriting is used or needed.

Usage: python3 make_inputs.py DIR
       python3 make_inputs.py capture MANIFEST.json OUT.json     a capture upload (what the tablet page sends) for that sheet

Reads DIR/sheet.json and DIR/chars.json (written by `penclone sample-sheet`) and writes next to them:
  written-en.pdf                   with sheet-en.json present: the English sheet written
  written2.pdf                     with sheet2.json present: a second written sheet, bigger and with another wobble
  written.pdf, chars-written.pdf   the sheets "written" by the synthetic writer of tests/test_sheet_v2.py, as vector PDFs
  paper-scan.png                   an empty lined page
  worksheet.pdf, worksheet.png     a form with two answer boxes (fields.json lists them in mm)
"""
import json
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'pipeline'))
from test_sheet_v2 import write           # noqa: E402  the synthetic writer
from make_sheet import H, W, pdf_bytes    # noqa: E402

SCAN_DPI = 150


def stroke_ops(strokes):
    """PDF operators for pen strokes given in pt with y pointing down."""
    ops = ['0.1 G 0.9 w 1 J 1 j']
    for s in strokes:
        pts = [f'{x:.2f} {H - y:.2f}' for x, y in s]
        ops.append(pts[0] + ' m ' + ' '.join(p + ' l' for p in pts[1:]) + ' S')
    return ops


def write_pdf(path, manifest):
    by_page = write(manifest)
    pages = [stroke_ops(by_page.get(p, [])) for p in range(1, max(l['page'] for l in manifest['lines']) + 1)]
    with open(path, 'wb') as f:
        f.write(pdf_bytes(pages))
    return by_page


def lined_page(rules_mm=(), boxes_mm=()):
    k = SCAN_DPI / 25.4
    im = Image.new('L', (round(210 * k), round(297 * k)), 255)
    d = ImageDraw.Draw(im)
    for y in rules_mm:
        d.line([(15 * k, y * k), (195 * k, y * k)], fill=90, width=2)
    for x, y, w, h in boxes_mm:
        d.rectangle([x * k, y * k, (x + w) * k, (y + h) * k], outline=0, width=3)
        for ry in range(int(y) + 10, int(y + h) - 2, 10):
            d.line([(x * k, ry * k), ((x + w) * k, ry * k)], fill=90, width=2)
    return im


def other_writer(xh, seed):
    """Switch the synthetic writer to another size and wobble, like the same person on another day."""
    import numpy as np
    import test_sheet_v2 as w
    w.XH, w.ASC, w.CAP, w.DESC = xh, 1.7 * xh, 1.55 * xh, 0.6 * xh
    w.rng = np.random.default_rng(seed)


def main(folder):
    for name, out in (('sheet', 'written.pdf'), ('chars', 'chars-written.pdf')):
        with open(os.path.join(folder, name + '.json'), encoding='utf-8') as f:
            manifest = json.load(f)
        write_pdf(os.path.join(folder, out), manifest)
    if os.path.isfile(os.path.join(folder, 'sheet-en.json')):             # the English sample sheet
        with open(os.path.join(folder, 'sheet-en.json'), encoding='utf-8') as f:
            write_pdf(os.path.join(folder, 'written-en.pdf'), json.load(f))
    # a second, smaller sheet (sheet2.json from `penclone sample-sheet --lines 10`) written bigger and differently
    if os.path.isfile(os.path.join(folder, 'sheet2.json')):
        with open(os.path.join(folder, 'sheet2.json'), encoding='utf-8') as f:
            manifest = json.load(f)
        other_writer(11.0, 7)
        write_pdf(os.path.join(folder, 'written2.pdf'), manifest)
    lined_page(rules_mm=range(30, 280, 8)).save(os.path.join(folder, 'paper-scan.png'), dpi=(SCAN_DPI, SCAN_DPI))
    boxes = [(20, 40, 170, 40), (20, 100, 170, 30)]
    form = lined_page(boxes_mm=boxes)
    form.save(os.path.join(folder, 'worksheet.png'), dpi=(SCAN_DPI, SCAN_DPI))
    form.save(os.path.join(folder, 'worksheet.pdf'), 'PDF', resolution=SCAN_DPI)
    with open(os.path.join(folder, 'fields.json'), 'w', encoding='utf-8') as f:
        json.dump({'fields': [{'box': list(boxes[0]), 'text': 'Anna Beispiel'},
                              {'box': list(boxes[1]), 'text': 'Ein kurzer Satz fuer das zweite Feld.'}]}, f)


def write_capture(manifest_path, out):
    """The JSON that the capture page uploads: strokes of [x, y, ms, pressure, tiltX, tiltY] in pt from the page top."""
    with open(manifest_path, encoding='utf-8') as f:
        manifest = json.load(f)
    pages = {}
    t = 0
    for page, strokes in write(manifest).items():
        for s in strokes:
            pages.setdefault(str(page), []).append([[round(float(x), 2), round(float(y), 2), t + 8 * i, 0.5, 0, 0] for i, (x, y) in enumerate(s)])
            t += 8 * len(s) + 40
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'format': 'penclone-capture', 'version': 1, 'sheet': manifest['sheet'], 'device': 'synthetic', 'pages': pages}, f)


if __name__ == '__main__':
    if sys.argv[1] == 'capture':
        write_capture(sys.argv[2], sys.argv[3])
    else:
        main(sys.argv[1])
