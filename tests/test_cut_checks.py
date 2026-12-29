"""Checks against wrong ink in letter cuts (#124), on synthetic strokes.

Run: python tests/test_cut_checks.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from align_v2 import Templates
from build_glyphs_v2 import build, cut_letters, odd_cuts
from cut_checks import fit_words, settle_borders, strip_specks
from segment_v2 import fitted_groups, merge_to, segment, split_words

# em, y = 0 at the baseline, up is negative
SHAPES = {
    '6': [[[0.30, -0.70], [0.05, -0.35], [0.05, 0.0], [0.30, 0.0], [0.30, -0.30], [0.05, -0.30]]],
    '8': [[[0.0, -0.70], [0.35, -0.70], [0.0, 0.0], [0.35, 0.0], [0.0, -0.70]]],
    '4': [[[0.05, -0.70], [0.0, -0.25], [0.40, -0.25]], [[0.30, -0.45], [0.28, 0.0]]],
    '=': [[[0.0, -0.40], [0.35, -0.40]], [[0.0, -0.20], [0.35, -0.20]]],
    'u': [[[0.0, -0.45], [0.02, -0.02], [0.28, -0.02], [0.30, -0.45]]],
    'n': [[[0.0, 0.0], [0.0, -0.45], [0.28, -0.45], [0.30, 0.0]]],
    # a writer who puts the i-dot to the right of the stem, so that the dot is a part of its own (#170)
    'E': [[[0.30, -0.70], [0.0, -0.70], [0.0, 0.0], [0.30, 0.0]], [[0.0, -0.35], [0.25, -0.35]]],
    'M': [[[0.0, 0.0], [0.05, -0.70], [0.25, -0.20], [0.45, -0.70], [0.50, 0.0]]],
    'a': [[[0.28, -0.40], [0.10, -0.45], [0.0, -0.20], [0.10, 0.0], [0.28, -0.10], [0.28, -0.42], [0.32, 0.0]]],
    'i': [[[0.0, -0.42], [0.02, 0.0]], [[0.06, -0.62], [0.09, -0.58]]],
    'l': [[[0.0, -0.75], [0.02, 0.0]]],
    '-': [[[0.0, -0.25], [0.25, -0.24]]],
    '"': [[[0.0, -0.75], [0.01, -0.55]], [[0.14, -0.75], [0.15, -0.56]]],
    '!': [[[0.0, -0.75], [0.02, -0.20]], [[0.0, -0.04], [0.03, 0.0]]],
    '?': [[[0.0, -0.65], [0.15, -0.75], [0.25, -0.60], [0.10, -0.20]], [[0.10, -0.04], [0.13, 0.0]]],
    ':': [[[0.0, -0.40], [0.03, -0.36]], [[0.0, -0.04], [0.03, 0.0]]],
    ',': [[[0.03, -0.04], [0.0, 0.10]]],
    '.': [[[0.0, -0.04], [0.03, 0.0]]],
    ';': [[[0.02, -0.40], [0.05, -0.36]], [[0.04, -0.04], [0.0, 0.10]]],
    # a writer whose dots hang over to the right, nearer to the next letter than to their own (#173)
    'j': [[[0.10, -0.45], [0.10, 0.10], [0.0, 0.20]], [[0.24, -0.62], [0.27, -0.58]]],
    'ü': [[[0.0, -0.45], [0.02, -0.02], [0.28, -0.02], [0.30, -0.45]], [[0.20, -0.62], [0.23, -0.58]], [[0.42, -0.62], [0.45, -0.58]]],
    'w': [[[0.0, -0.45], [0.08, 0.0], [0.16, -0.45]], [[0.17, -0.45], [0.25, 0.0], [0.33, -0.45]]],           # two halves that nearly touch (#64)
    'R': [[[0.0, -0.70], [0.01, 0.0]], [[0.07, -0.70], [0.32, -0.55], [0.08, -0.35], [0.35, 0.0]]],
    'Ö': [[[0.25, -0.70], [0.0, -0.35], [0.25, 0.0], [0.50, -0.35], [0.25, -0.70]], [[0.30, -0.88], [0.33, -0.84]], [[0.62, -0.88], [0.65, -0.84]]],
}
SC = 0.05                       # em per pt


def write(text, gaps):
    """Strokes (pt) of the characters of text; gaps[i] is the white (em) after character i. Returns (strokes, owner word)."""
    x, strokes, owner, i = 0.0, [], [], 0
    for w, word in enumerate(text.split()):
        for ch in word:
            S = [np.array(s, float) for s in SHAPES[ch]]
            strokes += [(s + [x, 0.0]) / SC + [50, 100] for s in S]
            owner += [w] * len(S)
            x += max(s[:, 0].max() for s in S) + (gaps[i] if i < len(gaps) else 0)
            i += 1
    return strokes, owner


def words_follow_the_text():
    text = '6 = 48 = 4 un'
    #        6    =    4     8    =    4    u     (the gap inside 48 is wider than three of the spaces)
    gaps = [0.50, 0.30, 0.45, 0.30, 0.30, 0.50, 0.10]
    strokes, owner = write(text, gaps)
    idx, words = list(range(len(strokes))), text.split()
    want = [[i for i, w in enumerate(owner) if w == k] for k in range(len(words))]
    T = Templates({c: [{'s': s}] for c, s in SHAPES.items()})
    assert [sorted(g) for g in split_words(strokes, idx, len(words))] != want          # gaps alone shift the words
    got = fit_words(strokes, idx, words, T, lambda x: 100.0, SC)
    assert [sorted(g) for g in got] == want, got
    assert fit_words(strokes[:3], [0, 1, 2], words, T, lambda x: 100.0, SC) is None    # less ink than characters

    # both passes of the build use the same words, and every character gets its own ink
    man = {'row_height_pt': 40, 'lines': [{'page': 1, 'text': text, 'baseline': 100.0, 'x0': 50, 'x1': 400}]}
    groups = fitted_groups({1: strokes}, man, T, SC)
    assert list(groups) == [0] and fitted_groups({1: strokes}, man, T, SC, lines=set()) == {}
    for templates in ((T, SC), ()):
        occ, st = segment({1: strokes}, man, *templates, groups=groups)
        assert st['words_ok'] == len(words), st
        for o in occ:
            assert len(o['strokes']) == len(SHAPES[o['char']]), o['char']


def specks():
    line = lambda n, y=0.0: np.array([[0.0, y], [n, y]])
    cut = lambda ch, strokes, **kw: {'char': ch, 'strokes': strokes, 'join_in': None, 'join_out': None, **kw}
    speck = line(1.0, 8.0)                                                             # x-height 10 pt: shorter than 3.5 pt
    out, n = strip_specks([cut('n', [line(30.0), speck])], 10.0)
    assert n == 1 and len(out[0]['strokes']) == 1
    for ch in 'ijäÖé.:;!?%=·„':                                                        # their short strokes belong to them
        out, n = strip_specks([cut(ch, [line(30.0), speck])], 10.0)
        assert n == 0 and len(out[0]['strokes']) == 2, ch
    assert strip_specks([cut('t', [line(20.0), line(4.0)])], 10.0)[1] == 0             # a short crossbar is no speck
    assert strip_specks([cut('n', [line(1.0)])], 10.0)[1] == 0                         # a cut never becomes empty
    out, n = strip_specks([cut('n', [speck, line(30.0)], join_out=1)], 10.0)           # the join keeps its stroke
    assert n == 1 and out[0]['join_out'] == 0

    # the end of the first letter's stroke was cut off and hangs on the second as a dot: it goes back, in both directions
    pen = np.array([[0.0, 0.0], [20.0, 0.0], [22.0, 0.0]])
    for step in (1, -1):
        whole = pen if step == 1 else pen[::-1]
        long, dot = (whole[:2], whole[1:]) if step == 1 else (whole[1:], whole[:2])
        side, other = ('join_out', 'join_in') if step == 1 else ('join_in', 'join_out')
        pair = [cut('h', [long], word=(0, 0), ci=5, **{side: 0}), cut('w', [dot, line(30.0)], word=(0, 0), ci=5 + step, **{other: 0})]
        out, n = strip_specks(pair, 10.0)
        assert n == 1 and np.array_equal(out[0]['strokes'][0], whole) and len(out[1]['strokes']) == 1, step
        assert all(o[j] is None for o in out for j in ('join_in', 'join_out'))
        assert len(pair[0]['strokes'][0]) == 2 and len(pair[1]['strokes']) == 2         # the input is not changed
    # a real join, longer than a speck, stays
    pair = [cut('a', [line(20.0)], word=(0, 0), ci=0, join_out=0), cut('n', [line(5.0), line(30.0)], word=(0, 0), ci=1, join_in=0)]
    out, n = strip_specks(pair, 10.0)
    assert n == 0 and out[0]['join_out'] == 0 and out[1]['join_in'] == 0

    # the bar of a G, written as a separate short stroke, belongs to the letter (#167); a stray dot elsewhere does not
    arc = np.array([[15.0, -12.0], [8.0, -14.0], [0.0, -7.0], [8.0, 0.0], [15.0, -3.0]])
    bar = lambda dx=0.0: np.array([[12.0 + dx, -6.0], [15.0 + dx, -6.0]])
    stray = np.array([[-4.0, 1.0], [-3.0, 1.0]])
    cuts = [cut('G', [arc, bar()]), cut('G', [arc, bar(1.0)]), cut('G', [arc, bar(-1.0), stray]), cut('G', [arc])]
    out, n = strip_specks(cuts, 10.0)
    assert n == 1 and [len(o['strokes']) for o in out] == [2, 2, 2, 1]
    assert np.array_equal(out[2]['strokes'][1], bar(-1.0))
    far = [cut('n', [line(30.0), line(1.0, y)]) for y in (8.0, -20.0, 30.0)]            # dots at three different places
    assert strip_specks(far, 10.0)[1] == 3
    assert strip_specks([cut('7', [arc, bar()]), cut('7', [arc])] * 2, 10.0)[1] == 2    # half of the cuts: chance
    assert strip_specks([cut('G', [arc, bar()])] * 2, 10.0)[1] == 2                     # two cuts are too few to tell
    assert strip_specks([cut('G', [arc, bar()])] + [cut('G', [arc])] * 3, 10.0)[1] == 1  # only one of four has it
    # the bar is a speck in half of the cuts and a little too long for one in the others: it is the same bar (#173)
    wide = np.array([[11.5, -6.0], [15.5, -6.0]])
    out, n = strip_specks([cut('G', [arc, bar()]), cut('G', [arc, wide])] * 2, 10.0)
    assert n == 0 and all(len(o['strokes']) == 2 for o in out)
    # a stray dot on the crossbar that every t has is not the crossbar
    cross = [line(20.0), np.array([[5.0, -6.0], [15.0, -6.0]])]
    assert strip_specks([cut('t', cross + [line(1.0, -6.0) + [9.5, 0.0]])] + [cut('t', cross)] * 5, 10.0)[1] == 1


def borders():
    T = Templates({c: [{'s': s}] for c, s in SHAPES.items()})
    fits = {0: (0.0, 100.0)}
    text = 'u44n'                                                                      # each written once or twice: no median
    strokes, _ = write(text, [0.1, 0.1, 0.1])
    own = [[0], [1, 2], [3, 4], [5]]                                                   # strokes per character
    cut = lambda ci, ink, **kw: {'char': text[ci], 'word': (0, 0), 'ci': ci, 'line': 0, 'strokes': ink,
                                 'join_in': None, 'join_out': None, **kw}
    ink = lambda ci: [strokes[i] for i in own[ci]]
    right = [cut(ci, ink(ci)) for ci in range(4)]
    show = lambda cuts: [(o['ci'], len(o['strokes']), sum(map(len, o['strokes']))) for o in cuts]

    # the alignment cut the first stroke of n and gave its start to the 4: the border goes back to the pen lift
    n = strokes[5]
    wrong = right[:2] + [cut(2, ink(2) + [n[:2]], join_out=2), cut(3, [n[1:]], join_in=0)]
    out, rejected = settle_borders(wrong, right, T, fits, SC)
    assert show(out) == show(right) and not rejected, show(out)
    assert all(o[j] is None for o in out for j in ('join_in', 'join_out'))
    assert len(wrong[2]['strokes']) == 3                                               # the input is not changed
    # neither cut fits: the cluster counting gave a whole stroke to the wrong letter; both letters are rejected, the rest stays
    moved = right[:1] + [cut(1, ink(1) + ink(2)[:1]), cut(2, ink(2)[1:])] + right[3:]
    out, rejected = settle_borders(right, moved, T, fits, SC)
    assert [o['ci'] for o in out] == [0, 3] and [o['ci'] for o in rejected] == [1, 2]
    # a wide letter that both cut the same way stays, however far it is from its template, and so does a real join
    wide = [cut(0, [(ink(0)[0] - [50, 0]) * [2.5, 1] + [50, 0]], join_out=0)] + right[1:]
    out, rejected = settle_borders(wide, [dict(wide[0], join_out=None)] + right[1:], T, fits, SC)
    assert out == wide and not rejected
    # a word that only the alignment could cut is left to the agreement gate
    assert settle_borders(wrong, [], T, fits, SC) == (wrong, [])


def pieces_and_foreign_strokes():
    n = lambda w=30.0: [np.array([[0, 0], [0, -45], [w * 0.9, -45], [w, 0.0]])]
    bar, stem = [np.array([[0, 0], [1, -45.0]])], np.array([[-12, 0], [-10, -60.0]])
    cut = lambda ch, strokes: {'char': ch, 'strokes': strokes}
    clean = [cut('n', n(w)) for w in np.linspace(20, 45, 20)]
    assert not any(odd_cuts(clean))                                                      # a hand that varies
    assert odd_cuts(clean + [cut('n', bar)]) == [False] * 20 + [True]                    # a piece
    assert odd_cuts(clean + [cut('n', n() + [stem])]) == [False] * 20 + [True]           # a stem of the letter before
    assert not any(odd_cuts(clean + [cut('n', n() + [stem])] * 6))                       # the writer often uses two strokes
    assert not any(odd_cuts(clean[:6] + [cut('n', bar)]))                                # too few cuts to tell
    assert not any(odd_cuts([cut('.', n())] * 10 + [cut('.', bar)]))                     # signs are not tested


def dashes_stay_flat():
    # too many parts because of the i-dots, and the dash is the lowest of them: it must not be merged instead of a dot (#170)
    texts = ['E-Mail nun', 'Mini-Mail an', 'Ei-Mann', 'nina-Mia', 'Mann an Mini-Ei', 'Eli-Mia']
    strokes, lines = [], []
    for li, text in enumerate(texts):
        rng, words = np.random.default_rng(li), text.split()
        gaps = [g for w in words for g in [*rng.uniform(0.09, 0.12, len(w) - 1), 0.6]]
        strokes += [s + [0.0, 40.0 * li] for s in write(text, gaps)[0]]
        lines.append({'page': 1, 'text': text, 'baseline': 100.0 + 40 * li, 'x0': 50, 'x1': 400})
    occ, stats = cut_letters({1: strokes}, {'row_height_pt': 40, 'lines': lines}, combined=True)
    height = lambda S: float(np.ptp(np.concatenate([np.asarray(s) for s in S])[:, 1]))
    for name, cuts in (('sentence letters', occ), ('combined library', stats['combined'][0])):
        glyphs = build(cuts, None, narrow=1.0)[0]
        assert glyphs.get('-') and all(height(g['s']) < 0.05 for g in glyphs['-']), (name, glyphs.get('-'))
        assert all(height(g['s']) > 0.5 for g in glyphs['M']), name
    assert len(occ) == sum(len(w) for t in texts for w in t.split()) and all(len(o['strokes']) == len(SHAPES[o['char']]) for o in occ)

    box = lambda x0, x1, h: np.array([[x0, 0.0], [x1, -float(h)]])
    # an M of two strokes that touch: one letter; two letters that only stand close are not merged, the word is left out
    parts = [box(0, 8, 14), box(10, 18, 0.5), box(20, 24, 14), box(24.1, 30, 14), box(32, 40, 9)]
    single = [[i] for i in range(len(parts))]
    assert merge_to(parts, single, 4, chars='E-Ma') == [[0], [1], [2, 3], [4]]
    assert merge_to(parts, single, 4, chars='E-la') is None
    assert merge_to(parts[1:4], [[0], [1], [2]], 3, chars='l-a') is None                  # as many parts as characters, but shifted
    assert merge_to(parts[2:], [[0], [1], [2]], 3, chars='l-a') == [[0], [1], [2]]        # no flat ink in the word: nothing was shifted


def quotes_keep_both_marks():
    # the marks of a double quote stand further apart than the quote and the letter beside it (#173)
    texts = ['"un a!" n', '"na! nu" a', '"an ul!" u', 'nu "a!" la']
    strokes, lines = [], []
    for li, text in enumerate(texts):
        words = text.split()
        strokes += [s + [0.0, 40.0 * li] for s in write(text, [g for w in words for g in [*[0.05] * (len(w) - 1), 0.6]])[0]]
        lines.append({'page': 1, 'text': text, 'baseline': 100.0 + 40 * li, 'x0': 50, 'x1': 400})
    occ, stats = cut_letters({1: strokes}, {'row_height_pt': 40, 'lines': lines}, combined=True)
    assert len(occ) == sum(len(w) for t in texts for w in t.split())
    for name, cuts in (('sentence letters', occ), ('combined library', stats['combined'][0])):
        assert sum(o['char'] == '"' for o in cuts) == 2 * len(texts), name
        wrong = [(o['char'], len(o['strokes'])) for o in cuts if len(o['strokes']) != len(SHAPES[o['char']])]
        assert not wrong, (name, wrong)

    box = lambda x0, x1, top, bottom: np.array([[x0, float(top)], [x1, float(bottom)]])
    n, low = box(5, 13, -9, 0), box(14, 15, -2, 2)
    marks = [box(0, 1, -14, -10), box(4, 5, -14, -11)]
    one = lambda parts: [[i] for i in range(len(parts))]
    word = [*marks, n + [1, 0], n + [10, 0]]
    assert merge_to(word, one(word), 3, chars='"nu') == merge_to(word, one(word), 3, chars='„nu') == [[0, 1], [2], [3]]
    assert merge_to(word, one(word), 3) == [[0], [1, 2], [3]]                               # without the text: the nearest part
    # a quote in one stroke: the word is cut as before, and a comma is not taken for the second mark
    single = [n, box(13.5, 16, -14, -10), low + [4, 0]]
    assert merge_to(single, one(single), 3, chars='n",') == [[0], [1], [2]]


def signs_hold_no_letter():
    # white splits the R, and the sign at the end makes up for it: every letter would get the ink of the one before (#173)
    texts = ['Run, na', 'nun Rau: un', 'Ran; al', 'la Run. nu', 'an, nun: la; ul.']
    strokes, lines = [], []
    for li, text in enumerate(texts):
        gaps = [g for w in text.split() for g in [*[0.06] * (len(w) - 1), 0.6]]
        strokes += [s + [0.0, 40.0 * li] for s in write(text, gaps)[0]]
        lines.append({'page': 1, 'text': text, 'baseline': 100.0 + 40 * li, 'x0': 50, 'x1': 400})
    man = {'row_height_pt': 40, 'lines': lines}
    occ, stats = cut_letters({1: strokes}, man, combined=True)
    for name, cuts in (('sentence letters', occ), ('combined library', stats['combined'][0])):
        wrong = [(o['char'], len(o['strokes'])) for o in cuts if len(o['strokes']) != len(SHAPES[o['char']])]
        assert not wrong and {o['char'] for o in cuts} >= set('.,:;'), (name, wrong)
    assert sum(o['char'] == 'R' for o in stats['combined'][0]) == 4                     # the alignment to the templates finds them

    box = lambda x0, x1, top, bottom: np.array([[x0, float(top)], [x1, float(bottom)]])
    one = lambda parts: [[i] for i in range(len(parts))]
    n, dot = box(0, 6, -9, 0), box(9, 9.5, -8, -7.5)
    for sign in '.,:;':
        assert merge_to([n, n + [8, 0], box(16, 16.5, -1, 0)], one('123'), 2, chars='n' + sign) is None, sign
    assert merge_to([n, dot, box(7, 8.5, -3, 8)], [[0], [2], [1]], 2, chars='n;') == [[0], [1, 2]]      # a ; with a long tail
    assert merge_to([n, box(7, 9, -2, 8)], one('12'), 2, chars='n,') == [[0], [1]]                      # and a large comma
    # a tall ? does not make small letters look like dots: the quote beside a large comma keeps both marks
    word = [box(0, 6, -8, 0), box(8, 14, -34, 2), box(15, 15.5, -14, -11), box(18, 18.5, -14, -11), box(19, 26, -2, 12)]
    assert merge_to(word, one(word), 4, chars='n?“,') == [[0], [1], [2, 3], [4]]


def split_letters_keep_their_word():
    # white between the halves of a w: the word has a part too many, so cluster counting lost it and the gate every letter in it (#64)
    texts = ['wan lawan', 'nun wja wa', 'Ewa wun ula', 'jawa nun', 'uwa, law']
    strokes, lines = [], []
    for li, text in enumerate(texts):
        gaps = [g for w in text.split() for g in [*[0.06] * (len(w) - 1), 0.6]]
        strokes += [s + [0.0, 40.0 * li] for s in write(text, gaps)[0]]
        lines.append({'page': 1, 'text': text, 'baseline': 100.0 + 40 * li, 'x0': 50, 'x1': 400})
    library = {c: [{'s': s}] for c, s in SHAPES.items()}
    kept, stats = cut_letters({1: strokes}, {'row_height_pt': 40, 'lines': lines}, library)
    assert len(kept) == sum(len(w) for t in texts for w in t.split()) and not stats['gate_rejected'], stats['gate_rejected']
    assert all(len(o['strokes']) == len(SHAPES[o['char']]) for o in kept)

    box = lambda x0, x1, top=-9, bottom=0: np.array([[x0, float(top)], [x1, float(bottom)]])
    one = lambda parts: [[i] for i in range(len(parts))]
    word = lambda white, gap: [box(0, 6), box(6 + gap, 9 + gap), box(9 + gap + white, 12 + gap + white), box(12 + 2 * gap + white, 18 + 2 * gap + white)]
    cut = lambda parts, chars: merge_to(parts, one(parts), len(chars), chars=chars)
    assert cut(word(0.05, 0.2), 'nwn') == [[0], [1, 2], [3]]
    assert cut(word(0.15, 0.2), 'nwn') is None                      # nearly as much white as between two letters: not clear which belong together
    assert cut(word(0.1, 0.1), 'nwn') is None and cut(word(0.05, 0.0), 'nwn') is None
    assert cut(word(1.0, 3.0), 'nwn') is None                       # far apart: the ink of a further letter, not a half
    assert cut(word(0.05, 0.2)[1:3], 'w') == [[0, 1]] and cut(word(1.0, 0.2)[1:3], 'w') is None      # a word of one letter
    assert merge_to(word(0.05, 0.2), one('1234'), 3) is None        # without the text as before
    # with the dot of an i and a comma, which must not make up for the half
    parts = [box(0, 1), box(1.3, 1.6, -12, -11.5), *[s + [2, 0] for s in word(0.05, 0.2)[1:3]], box(16, 16.5, -1, 1)]
    assert cut(parts, 'iw,') == [[0, 1], [2, 3], [4]]


def dots_stay_with_their_letter():
    texts = ['jun: ün! ja; Öl', 'nun jul? üa: Öa!', 'an jü; Ön? lü', 'ju! nüa? jaj ul:', 'Öu; jan: ül! ni']
    strokes, lines = [], []
    for li, text in enumerate(texts):
        gaps = [g for w in text.split() for g in [*[0.06] * (len(w) - 1), 0.6]]
        strokes += [s + [0.0, 40.0 * li] for s in write(text, gaps)[0]]
        lines.append({'page': 1, 'text': text, 'baseline': 100.0 + 40 * li, 'x0': 50, 'x1': 400})
    occ, stats = cut_letters({1: strokes}, {'row_height_pt': 40, 'lines': lines}, combined=True)
    assert len(occ) == sum(len(w) for t in texts for w in t.split())
    for name, cuts in (('sentence letters', occ), ('combined library', stats['combined'][0])):
        wrong = [(o['char'], len(o['strokes'])) for o in cuts if len(o['strokes']) != len(SHAPES[o['char']])]
        assert not wrong and {o['char'] for o in cuts} >= set('jüÖ!?:;'), (name, wrong)

    box = lambda x0, x1, top, bottom: np.array([[x0, float(top)], [x1, float(bottom)]])
    one = lambda parts: [[i] for i in range(len(parts))]
    stem, dot, n = box(0, 1, -9, 0), lambda x: box(x, x + 0.5, -12, -11.5), box(6, 12, -9, 0)
    assert merge_to([stem, dot(5), n], one('123'), 2, chars='jn') == [[0, 1], [2]]
    assert merge_to([stem, dot(5), n], one('123'), 2, chars='ln') == merge_to([stem, dot(5), n], one('123'), 2) == [[0], [1, 2]]
    assert merge_to([stem, dot(5)[:1], n], one('123'), 2, chars='in') == [[0, 1], [2]]                 # a dot of a single point
    # what lies beside a letter without its dot is no dot: a low part, or a letter; the word is cut as before
    assert merge_to([stem, box(5, 5.5, -1, 0), n], one('123'), 2, chars='jn') == [[0], [1, 2]]
    assert merge_to([stem, n], one('12'), 2, chars='jn') == [[0], [1]]
    # both dots of an umlaut in one stroke, and an umlaut before an i: every letter gets what it can have
    assert merge_to([stem, dot(3), n], one('123'), 2, chars='ün') == [[0, 1], [2]]
    word = [stem, dot(2), dot(5), box(6, 7, -9, 0), dot(9)]
    assert merge_to(word, one(word), 2, chars='üi') == [[0, 1, 2], [3, 4]]
    # an x of two flat strokes is no reason to cut a word anew whose i has its dot
    word = [box(0, 5, -40, 0), box(7, 8, -9, 0), dot(8.5), box(10, 13, -8, 0), box(14, 17, -8, 0), box(19, 19.5, -1, 0)]
    assert merge_to(word, [[0], [1, 2], [3], [4], [5]], 4, chars='fix!') == [[0], [1, 2], [3], [4, 5]]
    assert merge_to(word, [[0], [1, 2], [3], [4], [5]], 4, chars='fix.') == [[0], [1, 2], [3, 4], [5]]      # but a full stop holds no half of an x

    # the alignment gave a dot to the next letter: it is a whole stroke, however few points it has (#173)
    T = Templates({c: [{'s': s}] for c, s in SHAPES.items()})
    ink = write('ün', [0.1])[0]
    ink = [np.stack([np.interp(np.linspace(0, len(s) - 1, 200), range(len(s)), s[:, k]) for k in (0, 1)], 1) if len(s) > 2 else s for s in ink]
    cut = lambda ci, S: {'char': 'ün'[ci], 'word': (0, 0), 'ci': ci, 'line': 0, 'strokes': S, 'join_in': None, 'join_out': None}
    out, rejected = settle_borders([cut(0, ink[:2]), cut(1, ink[2:])], [cut(0, ink[:3]), cut(1, ink[3:])], T, {0: (0.0, 100.0)}, SC)
    assert [len(o['strokes']) for o in out] == [3, 1] and not rejected


if __name__ == '__main__':
    signs_hold_no_letter()
    split_letters_keep_their_word()
    dots_stay_with_their_letter()
    quotes_keep_both_marks()
    dashes_stay_flat()
    pieces_and_foreign_strokes()
    words_follow_the_text()
    specks()
    borders()
    print('cut checks: words follow the text, cut-off stroke ends go back, specks removed, usual short strokes kept, borders settled, real dots and joins kept, dashes stay flat, double quotes whole, dots with their letter, no letter in a full stop, words with split letters kept - OK')
