"""The writer's own notes with a known text (#93), with synthetic handwriting only.

Run: python tests/test_notes.py   (CI runs it from tests/test_duplicates.py)
The writer has an invented alphabet: every character is its own random figure of the right height, so that a wrong word looks
wrong. Planted mismatches must be skipped as whole lines and reported, and every other line must get exactly its words.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'e2e'))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
import make_inputs                                       # noqa: E402
import notes                                             # noqa: E402
from make_sheet import build as sheet_build, pdf_bytes   # noqa: E402
from sentences_de import MORE, select                    # noqa: E402

PROFILES = os.path.join(HERE, '..', 'pipeline', 'profiles.py')
XH = 9.0


def figure(ch):
    """Strokes of one character: left edge x = 0, baseline y = 0, y down. The same for every call."""
    r = np.random.default_rng(ord(ch))
    if ch in '.,':
        return [np.array([[0, -1.0], [0.8, 0.5 if ch == '.' else 2.5]])]
    if ch in '-–':
        return [np.array([[0, -4.0], [4.0 if ch == '-' else 8.0, -4.2]])]
    base = {'ä': 'a', 'ö': 'o', 'ü': 'u', 'Ä': 'A', 'Ö': 'O', 'Ü': 'U'}.get(ch)
    if base:
        S = figure(base)
        top = min(s[:, 1].min() for s in S)
        return S + [np.array([[x, top - 4.0], [x + 0.6, top - 3.4]]) for x in (1.2, 4.0)]
    top = XH if ch in 'acemnorsuvwxzgpqyij' else 1.65 * XH
    low = 0.6 * XH if ch in 'gjpqyß' else 0.0
    w = r.uniform(4.0, 8.0)
    y = np.concatenate([[-top], r.uniform(-top * 0.9, low - 1.5, 4), [low]])
    x = np.concatenate([[0.0], r.uniform(0, w, 3), [w], [r.uniform(0, w)]])
    P = np.stack([x, y], 1)
    S = [np.concatenate([np.linspace(a, b, 5)[:-1] for a, b in zip(P[:-1], P[1:])] + [P[-1:]])]
    if ch in 'ij':
        S.append(np.array([[w / 2, -top - 4.0], [w / 2 + 0.6, -top - 3.4]]))
    return S


class Writer:
    def __init__(self, seed, size=1.0):
        self.r, self.size = np.random.default_rng(seed), size

    def letter(self, ch):
        r = self.r
        return [(s + r.normal(0, 0.12, s.shape)) * [r.normal(1, 0.04), r.normal(1, 0.03)] * self.size for s in figure(ch)]

    def line(self, text, x, base):
        """(strokes, x-range of every word)"""
        out, words = [], []
        for word in text.split():
            start = x
            for ch in word:
                S = self.letter(ch)
                x -= min(s[:, 0].min() for s in S)
                out += [s + [x, base] for s in S]
                x = max(s[:, 0].max() for s in out[-len(S):]) + self.r.uniform(1.4, 2.4) * self.size
            words.append((start, x))
            x += self.r.uniform(7, 10) * self.size
        return out, words

    def sheet(self, manifest):
        pages = {}
        for ln in manifest['lines']:
            pages.setdefault(ln['page'], []).extend(self.line(ln['text'], ln['x0'], ln['baseline'] - 1.5)[0])
        return pages

    def library(self, chars, n=3):
        return {c: [{'s': [(s * 0.42 / XH / self.size).tolist() for s in self.letter(c)]} for _ in range(n)] for c in sorted(chars)}


def write_pdf(fn, pages):
    with open(fn, 'wb') as f:
        f.write(pdf_bytes([make_inputs.stroke_ops(pages.get(p, [])) for p in range(1, max(pages) + 1)]))


def noted(seed=4, size=1.15, pitch=30):
    """Notes with every planted mismatch: ({1: strokes}, text, [(what, words of the line or None when it must be skipped)])."""
    S = [s for s in MORE if 5 <= len(s.split()) and len(s) < 52][:14]
    ws = [s.split() for s in S]
    ink, text, want, strike = [], [], [], {}
    for i, w in enumerate(ws):
        plan = {2: 'extra ink', 4: 'extra text', 6: 'crossed out', 8: 'not written', 10: 'not in the text', 12: 'other word'}.get(i, 'same')
        a, b = list(w), list(w)
        if plan == 'extra ink':
            a.insert(2, 'heute')
        elif plan == 'extra text':
            b.insert(2, 'heute')
        elif plan == 'crossed out':
            a.insert(2, 'Garten'); strike[len(ink)] = 2
        elif plan == 'not written':
            a = []
        elif plan == 'not in the text':
            b = []
        elif plan == 'other word':
            b[1] = 'Wasserhahn' if len(b[1]) < 7 else 'nun'
        text += b
        if a:
            ink.append(' '.join(a)); want.append((plan, ' '.join(a) if plan == 'same' else None))
    w, pages = Writer(seed, size), {1: []}
    for i, t in enumerate(ink):
        got, words = w.line(t, 50, 70 + pitch * i)
        pages[1] += got
        if i in strike:
            x0, x1 = words[strike[i]]
            pages[1].append(np.array([[x0 - 1, 66.0 + pitch * i], [x1, 65.0 + pitch * i]]))
    # printed lines of the paper, and a drawing below the text
    pages[1] += [np.array([[30.0, 72.0 + pitch * i], [570.0, 72.0 + pitch * i]]) for i in range(len(ink))]
    t = np.linspace(0, 6.28, 40)
    below = 70 + pitch * len(ink) + 40
    pages[1].append(np.stack([120 + 60 * np.cos(t), below + 35 * np.sin(t)], 1))
    want.append(('drawing', None))
    words = text                                          # the line breaks of the text are not those of the page
    return pages, '\n'.join(' '.join(words[i:i + 7]) for i in range(0, len(words), 7)), want


class AlignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages, cls.text, cls.want = noted()
        cls.words = cls.text.split()
        cls.library = Writer(9).library(set(''.join(select()[0] + MORE)) - {' '})
        cls.lines, cls.xh = notes.align(cls.pages, cls.words, cls.library)

    def test_lines_get_their_words_and_mismatches_are_skipped(self):
        self.assertEqual([r['text'] for r in self.lines], [t for _, t in self.want], [r['why'] for r in self.lines])
        self.assertTrue(all((r['text'] is None) == bool(r['why']) for r in self.lines))
        why = {plan: r['why'] for (plan, _), r in zip(self.want, self.lines)}
        self.assertEqual(why['crossed out'], 'crossed out or underlined')
        found = notes.summary(self.lines)
        self.assertEqual((found['lines_used'], found['lines_skipped']), (sum(t is not None for _, t in self.want), sum(t is None for _, t in self.want)))

    def test_the_size_is_found(self):
        self.assertAlmostEqual(self.xh, XH * 1.15, delta=1.6)

    def test_the_result_is_the_same_every_time(self):
        again, xh = notes.align(self.pages, self.words, self.library)
        self.assertEqual((again, xh), (self.lines, self.xh))

    def test_only_the_strokes_of_used_lines_are_kept(self):
        capture, man = notes.manifest(self.pages, self.lines)
        self.assertEqual(sum(len(l['strokes']) for l in man['lines']), len(capture['pages']['1']))
        self.assertEqual(len(capture['pages']['1']), sum(len(r['strokes']) for r in self.lines if r['text'] is not None))

    def test_a_text_about_something_else_fits_nowhere(self):
        lines, _ = notes.align(self.pages, 'Quarks und Zyklen bringen jedes Pferd zum Lachen'.split(), self.library)
        self.assertFalse(any(r['text'] for r in lines), [r['text'] for r in lines])

    def test_another_word_of_the_same_length_is_noticed(self):
        # the ink says one word, the text another one with as many letters; the vocabulary does not know the word of the ink
        ink = ['Wir laden heute gerne unsere Nachbarn ein', 'Der Hund liegt lange unter dem Tisch']
        text = 'Wir laden heute gerne unsere Nachbarn ein Der Hund liegt lange unter dem Stuhl'.split()
        w, pages = Writer(12), {1: []}
        for i, t in enumerate(ink):
            pages[1] += w.line(t, 50, 70 + 30 * i)[0]
        lines, _ = notes.align(pages, text, self.library, ['Kanne', 'Regen', 'heute', 'nun', 'Garten', 'am'])
        self.assertEqual([r['text'] for r in lines], [ink[0], None])
        self.assertEqual(lines[1]['why'], 'other words fit better than the text')
        self.assertLessEqual(lines[0]['doubt'], notes.DOUBT_LIMIT)
        self.assertGreater(lines[1]['doubt'], notes.DOUBT_LIMIT)

    def test_a_letter_that_looks_like_another_one_is_dropped(self):
        # a typing error in the text: the ink of the third letter is an n, the text says e
        w, text = Writer(13), 'Winter und Sommer'
        chars, strokes, occ, x = text.replace(' ', ''), [], [], 50.0
        for ch in chars:
            S = [s + [x, 70.0] for s in w.letter(ch)]
            x = max(s[:, 0].max() for s in S) + 2
            strokes += S
            occ.append({'line': 0, 'char': ch, 'strokes': S})
        occ[2] = {**occ[2], 'char': 'e'}
        man = {'lines': [{'page': 1, 'text': text, 'strokes': list(range(len(strokes)))}]}
        kept, unclear = notes.clear_letters(occ, {1: strokes}, man, self.library, 0.42 / XH)
        self.assertEqual([o['char'] for o in unclear], ['e'])
        self.assertEqual(len(kept), len(chars) - 1)

    def test_empty_input(self):
        self.assertEqual(notes.align({1: []}, self.words, self.library), ([], None))
        self.assertTrue(all(r['text'] is None for r in notes.align(self.pages, [], self.library)[0]))


def run(home, *args, expect=0, on=False):
    # the switch also builds the combined library (#65), which takes longer: on only where the notes need it
    env = {k: v for k, v in os.environ.items() if k != 'PENCLONE_EXPERIMENTAL'} | {'PENCLONE_HOME': home}
    if on:
        env['PENCLONE_EXPERIMENTAL'] = '1'
    r = subprocess.run([sys.executable, PROFILES, *args], capture_output=True, text=True, encoding='utf-8', env=env | {'PYTHONUTF8': '1'})
    assert r.returncode == expect, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout + r.stderr


def read_json(fn):
    with open(fn, encoding='utf-8') as f:
        return json.load(f)


def state(folder):
    """Hash of every file of a profile."""
    out = {}
    for root, _, files in os.walk(folder):
        for name in files:
            fn = os.path.join(root, name)
            with open(fn, 'rb') as f:
                out[os.path.relpath(fn, folder)] = hashlib.sha256(f.read()).hexdigest()
    return out


class ProfileTests(unittest.TestCase):
    """import, report, removal and undo of notes as a source of a profile"""

    def test_notes_are_a_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            fn = lambda name: os.path.join(tmp, name)
            home, me = fn('home'), os.path.join(tmp, 'home', 'profiles', 'me')
            load = lambda *name: read_json(os.path.join(me, *name))
            man = sheet_build(select(lines=20)[0])[1]
            write_pdf(fn('sheet.pdf'), Writer(1).sheet(man))
            with open(fn('sheet.json'), 'w', encoding='utf-8') as f:
                json.dump(man, f)
            pages, text, want = noted()
            write_pdf(fn('notes.pdf'), pages)
            for name, words in (('notes.txt', text), ('other.txt', 'Quarks und Zyklen bringen jedes Pferd zum Lachen')):
                with open(fn(name), 'w', encoding='utf-8') as f:
                    f.write(words)
            args = ('add-notes', 'me', '--file', fn('notes.pdf'), '--text')
            add = lambda text, expect=0: run(home, *args, fn(text), expect=expect, on=True)

            run(home, 'create', 'me')
            self.assertIn('no written sample sheet', add('notes.txt', 1))
            run(home, 'add-sample', 'me', '--pdf', fn('sheet.pdf'), '--manifest', fn('sheet.json'), '--build')
            before, glyphs, layout = state(me), load('glyphs-v2.json'), load('layout.json')

            # nothing changes when the switch is off or when nothing fits
            self.assertIn('is experimental and off by default', run(home, *args, fn('notes.txt'), expect=1))
            self.assertIn('nothing was imported', add('other.txt', 1))
            self.assertEqual(state(me), before)

            out = add('notes.txt')
            used = [t for _, t in want if t]
            self.assertIn(f'{len(used)} of {len(want)} lines fit the text', out)
            self.assertIn('crossed out or underlined', out)
            self.assertIn('letters gained from notes: ', out)
            source = load('profile.json')['sources'][1]
            self.assertEqual((source['id'], source['sheet'], source['sentences'], source['lines_skipped']),
                             ('notes', 'notes', len(used), len(want) - len(used)))
            stored = load('samples', 'notes', 'sheet.json')
            self.assertEqual([l['text'] for l in stored['lines']], used)
            # letters come only from the lines that are used, and no more of a character than they hold
            got = load('report-v2.json')['sheets'][1]['letters']
            letters = ''.join(used).replace(' ', '')
            self.assertTrue(all(n <= letters.count(c) for c, n in got.items()), got)
            self.assertGreater(sum(got.values()), 0.6 * len(letters))
            more = load('glyphs-v2.json')
            self.assertGreater(sum(map(len, more.values())), sum(map(len, glyphs.values())) + 0.5 * len(letters))
            self.assertEqual({k: v for k, v in load('layout.json').items() if k in ('drift', 'slope', 'word_gap')},
                             {k: v for k, v in layout.items() if k in ('drift', 'slope', 'word_gap')}, 'notes have no ruled lines to measure')

            # built again it is the same; the same file and the last sheet under the notes are refused
            run(home, 'build', 'me')
            self.assertEqual(load('glyphs-v2.json'), more)
            self.assertIn('already in profile me as notes', add('notes.txt', 1))
            moved = {p: [s + 0.5 for s in S] for p, S in pages.items()}
            write_pdf(fn('again.pdf'), moved)
            self.assertIn('the page is already in the profile', run(home, 'add-notes', 'me', '--file', fn('again.pdf'), '--text', fn('notes.txt'), expect=1, on=True))
            self.assertIn('remove the notes first', run(home, 'remove-source', 'me', 'sample-v2', '--confirm', expect=1))

            # a build that fails takes the import back completely
            run(home, 'remove-source', 'me', 'notes', '--confirm')
            self.assertEqual(load('glyphs-v2.json'), glyphs)
            self.assertFalse(os.path.exists(os.path.join(me, 'samples', 'notes')))
            os.remove(os.path.join(me, 'report-v2.json'))
            os.mkdir(os.path.join(me, 'report-v2.json'))              # the build cannot write its report
            clean = state(me)
            self.assertIn('the profile is exactly as it was before', add('notes.txt', 1))
            self.assertEqual(state(me), clean)
            # without the letters of the sheet nothing is compared
            os.remove(os.path.join(me, 'samples', 'sample-v2', 'written.pdf'))
            clean = state(me)
            self.assertIn('nothing was imported', add('notes.txt', 1))
            self.assertEqual(state(me), clean)


if __name__ == '__main__':
    unittest.main()
