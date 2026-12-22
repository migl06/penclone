"""A written sheet read as if it were notes: are its lines found in the text, and are planted mismatches noticed? (issue #93)

Usage: python research/notes_on_sheet.py PROFILE [--half 0|1] [--skip 0.75] [--regret 9 0.3 0.2 0.13]

Every other line of the sheet gives the letters that are compared (with the alphabet sheet), the remaining lines are the test. In
half of the test lines one word of the text is replaced, added or left out. The cuts of the sheet itself are the reference for the
labels. Needs a profile with an alphabet sheet and a sentence sheet. Reads local handwriting, prints counts only, writes nothing.
"""
import argparse
import contextlib
import io
import json
import os
import random
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
import notes                                             # noqa: E402
import profiles                                          # noqa: E402
from build_glyphs_v2 import cut_letters, own_templates, pages_from_pdf   # noqa: E402


def quiet(f, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*args, **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--half', type=int, choices=[0, 1], default=0, help='which lines give the letters')
    ap.add_argument('--skip', type=float, default=0.75, help='SKIP_COST')
    ap.add_argument('--regret', type=float, nargs='+', default=[9, 0.3, 0.2, 0.13], help='WORD_REGRET values to try')
    a = ap.parse_args()
    P = profiles.load(a.profile)
    s = next(x for x in P['sources'] if profiles.is_v2(x))
    with open(os.path.join(profiles.source_dir(P, s['id']), 'sheet.json'), encoding='utf-8') as f:
        man = json.load(f)
    with open(profiles.glyphs_path(P), encoding='utf-8') as f:
        alphabet = json.load(f)
    pages = pages_from_pdf(profiles.written_file(P, s['id']), max(ln['page'] for ln in man['lines']), man)
    n = len(man['lines'])
    own = own_templates(quiet(cut_letters, pages, man, alphabet, lines={i for i in range(n) if i % 2 == a.half})[0])
    library = {c: notes.few(alphabet, 4).get(c, []) + own.get(c, []) for c in {*alphabet, *own}}

    r, test, bad, words = random.Random(1), [i for i in range(n) if i % 2 != a.half], set(), []
    every = [w for ln in man['lines'] for w in ln['text'].split()]
    for i, ln in enumerate(man['lines']):
        w = ln['text'].split()
        if i in test and test.index(i) % 2 == 0:
            bad.add(i)
            j, kind = r.randrange(1, len(w) - 1), test.index(i) // 2 % 3
            if kind == 0:
                w[j] = r.choice([x for x in every if len(x) == len(w[j]) and x != w[j]] or ['nun'])
            elif kind == 1:
                w.insert(j, r.choice(every))
            else:
                del w[j]
        words += w

    truth = {tuple(p): (o['line'], o['char']) for o in quiet(cut_letters, pages, man, alphabet)[0] for st in o['strokes'] for p in st}
    notes.SKIP_COST, notes.WORD_LIMIT = a.skip, 9
    for limit in a.regret:
        notes.WORD_REGRET = limit
        lines, cuts, used = Counter(), Counter(), []
        for row in notes.align(pages, words, library)[0]:
            seen = Counter(truth[tuple(p)][0] for i in row['strokes'] for p in pages[row['page']][i] if tuple(p) in truth)
            i = seen.most_common(1)[0][0] if seen else None
            if i in test:
                lines[('mismatch' if i in bad else 'same text') + (' used' if row['text'] else ' skipped')] += 1
                if row['text']:
                    used.append({'page': row['page'], 'text': row['text'], 'strokes': row['strokes'], 'baseline': 0, 'line': i})
        for o in quiet(cut_letters, pages, {'sheet': 'notes', 'row_height_pt': 0, 'lines': used}, library)[0] if used else []:
            label = Counter(truth.get(tuple(p), (0, None))[1] for st in o['strokes'] for p in st).most_common(1)[0][0]
            cuts[('mismatch: ' if used[o['line']]['line'] in bad else 'same text: ')
                 + ('no reference' if label is None else 'right' if label == o['char'] else 'wrong')] += 1
        print(f'regret limit {limit}: lines {dict(sorted(lines.items()))}; cuts {dict(sorted(cuts.items()))}', flush=True)


if __name__ == '__main__':
    main()
