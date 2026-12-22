"""A written sheet read as if it were notes: are its lines found in the text, and are planted mismatches noticed? (issue #93)

Usage: python research/notes_on_sheet.py PROFILE [--half 0|1] [--trials 10] [--doubt 0.1 0.2 0.3]

Every other line of the sheet gives the letters that are compared (with the alphabet sheet); only the remaining lines are read as
notes. In every trial about half of them get another text: one word replaced by one of the same length or by any word, added or left
out. A second round plants typing errors: one letter of a word. The words that compete with the text do not hold the words of the
sheet. The cuts of the sheet itself are the reference for the labels. Needs a profile with an alphabet sheet and a sentence sheet.
Reads local handwriting, prints counts only, writes nothing.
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
from sentences_de import MORE, POOL                      # noqa: E402

WORDS = ('same length', 'any word', 'added', 'left out')


def quiet(f, *args, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*args, **kw)


def remember():
    """The ink is the same in every trial, so its tables are computed once."""
    store = {}

    def keep(f, key):
        def g(*args):
            k = (f.__qualname__, *key(*args))
            if k not in store:
                store[k] = f(*args)
            return store[k]
        return g
    ink = lambda ln: (ln.m, ln.atoms[0].tobytes())
    notes.Line.shapes = keep(notes.Line.shapes, lambda ln, costs, n, sc, *most: (*ink(ln), n, sc, *most))
    notes.Directions.shapes = keep(notes.Directions.shapes, lambda d, ln, sc: (*ink(ln), tuple(d.kinds), sc))
    notes.rivals = keep(notes.rivals, lambda ln, shape, words, kinds, gap: (*ink(ln), tuple(kinds), gap))


def change(w, kind, every, r):
    """The words of one line with one difference."""
    w, j = list(w), r.randrange(len(w))
    if kind == 'same length':
        w[j] = r.choice([x for x in every if len(x) == len(w[j]) and x != w[j]] or ['nun'])
    elif kind == 'any word':
        w[j] = r.choice([x for x in every if x != w[j]])
    elif kind == 'added':
        w.insert(j, r.choice(every))
    elif kind == 'left out':
        del w[j]
    else:
        j = r.choice([i for i, x in enumerate(w) if len(x) > 3])
        c = r.randrange(1, len(w[j]))
        w[j] = w[j][:c] + r.choice([x for x in 'enirstaudhlgo' if x != w[j][c]]) + w[j][c + 1:]
    return w


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--half', type=int, choices=[0, 1], default=0, help='which lines give the letters')
    ap.add_argument('--trials', type=int, default=10)
    ap.add_argument('--doubt', type=float, nargs='+', default=[notes.DOUBT_LIMIT], help='DOUBT_LIMIT values to try')
    a = ap.parse_args()
    P = profiles.load(a.profile)
    s = next(x for x in P['sources'] if profiles.is_v2(x))
    with open(os.path.join(profiles.source_dir(P, s['id']), 'sheet.json'), encoding='utf-8') as f:
        man = json.load(f)
    with open(profiles.glyphs_path(P), encoding='utf-8') as f:
        alphabet = json.load(f)
    pages = pages_from_pdf(profiles.written_file(P, s['id']), max(ln['page'] for ln in man['lines']), man)
    texts = [ln['text'].split() for ln in man['lines']]
    test = [i for i in range(len(texts)) if i % 2 != a.half]
    own = own_templates(quiet(cut_letters, pages, man, alphabet, lines=set(range(len(texts))) - set(test))[0])
    library = notes.library(alphabet, own)
    truth = {tuple(p): (o['line'], o['word'][1], o['ci'], o['char'])
             for o in quiet(cut_letters, pages, man, alphabet)[0] for st in o['strokes'] for p in st}
    ink = {}                                               # the strokes of the test lines only
    for page in sorted(pages):
        for idx in notes.find_lines(pages[page]):
            seen = Counter(truth[tuple(p)][0] for i in idx for p in pages[page][i] if tuple(p) in truth)
            if seen and seen.most_common(1)[0][0] in test:
                ink.setdefault(page, []).extend(pages[page][i] for i in idx)
    every = [w for t in texts for w in t]
    vocabulary = {w for t in POOL + MORE for w in t.split()} - set(every)
    remember()
    limits = {x: (Counter(), Counter()) for x in a.doubt}
    notes.DOUBT_LIMIT = max(a.doubt)
    for t in range(2 * a.trials):
        r, bad, words = random.Random(1000 + t), {}, []
        for i in test:
            w = texts[i]
            if r.random() < 0.5:
                bad[i] = r.choice(WORDS) if t < a.trials else 'typing error'
                w = change(w, bad[i], every, r)
            words += w
        rows = notes.align(ink, words, library, vocabulary)[0]
        for limit, (lines, cuts) in limits.items():
            used = []
            for row in rows:
                seen = Counter(truth[tuple(p)][0] for i in row['strokes'] for p in ink[row['page']][i] if tuple(p) in truth)
                i = seen.most_common(1)[0][0] if seen else None
                on = row['text'] is not None and row['doubt'] <= limit
                kind = 'same text' if row['text'] == ' '.join(texts[i]) or not on and i not in bad else bad.get(i, 'wrong words')
                lines[kind, 'used' if on else 'skipped'] += 1
                if on:
                    used.append({'page': row['page'], 'text': row['text'], 'strokes': row['strokes'], 'baseline': 0, 'kind': kind})
            for o in quiet(cut_letters, ink, {'sheet': 'notes', 'row_height_pt': 0, 'lines': used}, library)[0] if used else []:
                label = Counter(truth.get(tuple(p), (None,))[-1] for st in o['strokes'] for p in st).most_common(1)[0][0]
                cuts[used[o['line']]['kind'], 'no reference' if label is None else 'right' if label == o['char'] else 'wrong'] += 1
    for limit, (lines, cuts) in limits.items():
        print(f'doubt limit {limit}, half {a.half}, {a.trials} trials')
        for kind in dict.fromkeys(('same text', *WORDS, 'typing error', 'wrong words')):
            print(f'  {kind:13s} lines used {lines[kind, "used"]:4d}, skipped {lines[kind, "skipped"]:4d}; letters right '
                  f'{cuts[kind, "right"]:5d}, wrong {cuts[kind, "wrong"]:3d}, no reference {cuts[kind, "no reference"]:4d}')


if __name__ == '__main__':
    main()
