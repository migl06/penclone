"""How well do lines of notes find their words in a known text? Synthetic writers with planted mismatches (issue #93).

Usage: pip install -r tests/quality/requirements.txt
       python research/notes_alignment.py [--seeds 21 22] [--out FILE.json]

The writers of tests/quality/writers.py (Hershey letters, the owner of every point of ink is known) write sentences of the sheets
as notes; on two lines each something is planted: words more or less, other words, crossed-out words, a line without text, text
without a line, a formula. Counted: lines used and skipped per kind, and letters with a wrong label after the agreement gate.
No handwriting of a person is used. Synthetic writers say nothing about how many lines of real notes can be used.
"""
import argparse
import contextlib
import io
import json
import os
import random
import sys
from collections import Counter

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, '..', 'pipeline'), os.path.join(HERE, '..', 'tests', 'quality')]
import notes                                             # noqa: E402
import writers                                           # noqa: E402
from build_glyphs_v2 import cut_letters                  # noqa: E402
from sentences_de import MORE, POOL                      # noqa: E402

KINDS = ('long word only in the ink', 'short word only in the ink', 'word only in the text', 'crossed out, not in the text',
         'crossed out, in the text', 'scribbled out', 'another word in the text', 'line without text', 'text without a line',
         'formula', 'word split in the text')
HARMLESS = (None, 'word split in the text')              # the ink says what the text says
LINES, PITCH, PER_PAGE = 36, 26, 28


def plant(r):
    """[(ink, kind, struck word or None)], words of the text"""
    ink, text = [], []
    rows = r.sample(range(LINES), 2 * len(KINDS))
    planted = {row: KINDS[i % len(KINDS)] for i, row in enumerate(rows)}
    for row, sentence in enumerate((POOL + MORE)[:LINES]):
        kind, w, t = planted.get(row), sentence.split(), sentence.split()
        i, struck = r.randrange(1, len(w) - 1), None
        if kind == 'long word only in the ink':
            w.insert(i, r.choice(['heute', 'Wasser', 'gerne']))
        elif kind == 'short word only in the ink':
            w.insert(i, r.choice(['an', 'so', 'du']))
        elif kind == 'word only in the text':
            t.insert(i, r.choice(['heute', 'an', 'gerne']))
        elif kind in ('crossed out, not in the text', 'scribbled out'):
            w.insert(i, 'Garten')
            struck = i
        elif kind == 'crossed out, in the text':
            struck = i
        elif kind == 'another word in the text':
            t[i] = r.choice(['Garten', 'Haus', 'mitten'])
        elif kind == 'line without text':
            t = []
        elif kind == 'text without a line':
            w = []
        elif kind == 'formula':
            w, t = ['x=3·(a+b)', '=', '7€'], []
        elif kind == 'word split in the text' and len(t[i]) > 3:
            t[i:i + 1] = [t[i][:2], t[i][2:]]
        text += t
        if w:
            ink.append((' '.join(w), kind, struck))
    return ink, text


def trial(style, seed):
    ink, text = plant(random.Random(seed))
    man = {'lines': [{'page': 1 + i // PER_PAGE, 'baseline': 60 + PITCH * (i % PER_PAGE), 'x0': 40, 'text': t} for i, (t, _, _) in enumerate(ink)]}
    pages, owner = writers.Writer(style, seed).write(man)
    for li, (_, kind, struck) in enumerate(ink):
        if struck is None:
            continue
        P = np.array([p for p, o in owner.items() if o != writers.STRAY and o[:2] == (li, struck)])
        (x0, y0), (x1, y1) = P.min(0), P.max(0)
        y = (y0 + y1) / 2
        x = np.linspace(x0, x1, 40)
        s = np.stack([x, y + 4 * np.where(np.arange(40) % 2, 1, -1)], 1) if kind == 'scribbled out' else np.array([[x0 - 1, y], [x1 + 1, y + 0.5]])
        pages[man['lines'][li]['page']].append(s)
        owner.update({tuple(p): (li, struck, None) for p in s})
    pages = {p: [np.round(s, 3) for s in S] for p, S in pages.items()}
    owner = {tuple(np.round(p, 3)): o for p, o in owner.items()}
    library = writers.Writer(style, seed + 50).templates(set(''.join(t for t, _, _ in ink) + ''.join(text)) - {' '})
    # real notes hold words that the vocabulary does not know, so the words of this ink do not compete either
    vocabulary = {w for t in POOL + MORE for w in t.split()} - {w for t, _, _ in ink for w in t.split()}
    report, _ = notes.align(pages, text, library, vocabulary)
    known = lambda S: Counter(o for s in S for p in s if (o := owner.get(tuple(p))) and o != writers.STRAY)
    lines, cuts = Counter(), Counter()
    for r in report:
        li = Counter(o[0] for o in known(pages[r['page']][i] for i in r['strokes']).elements()).most_common(1)[0][0]
        right = r['text'] is not None and r['text'].replace(' ', '') == ink[li][0].replace(' ', '')     # a split word keeps its letters
        kind = ink[li][1]
        lines[(kind, 'skipped' if r['text'] is None else 'used' if right and kind in HARMLESS else 'used wrongly')] += 1
    capture, used = notes.manifest(pages, report)
    with contextlib.redirect_stdout(io.StringIO()):
        occ, _ = cut_letters({int(p): [np.array(s) for s in S] for p, S in capture['pages'].items()}, used, library)
    for o in occ:
        (li, wi, ci), n = known(o['strokes']).most_common(1)[0]
        right = ci is not None and ink[li][0].split()[wi][ci] == o['char'] and n > 0.9 * sum(map(len, o['strokes']))
        cuts['right' if right else 'wrong'] += 1
    cuts['characters on used lines'] = sum(len(ln['text'].replace(' ', '')) for ln in used['lines'])
    return lines, cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--seeds', type=int, nargs='+', default=[21, 22])
    ap.add_argument('--out', help='write the counts as JSON')
    a = ap.parse_args()
    lines, cuts = Counter(), {}
    for style in writers.STYLES:
        cuts[style] = Counter()
        for seed in a.seeds:
            found, got = trial(style, seed)
            lines += found
            cuts[style] += got
    rows = {str(kind or 'nothing planted'): {k: lines[(kind, k)] for k in ('used', 'skipped', 'used wrongly')} for kind in (None, *KINDS)
            if kind != 'text without a line'}
    for kind, row in rows.items():
        print(f'{kind:32s} {row}')
    for style, got in cuts.items():
        print(f'{style:32s} {dict(got)}')
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump({'seeds': a.seeds, 'lines': rows, 'letters': {s: dict(sorted(c.items())) for s, c in cuts.items()}}, f, indent=1)


if __name__ == '__main__':
    main()
