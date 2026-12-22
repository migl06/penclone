"""Near-duplicate pages (#95), with synthetic handwriting only.

Run: python tests/test_duplicates.py
The same page as a second export or a rescan with other noise is recognised; the same text written again is not. A repeated
page is left out of an import, and removing one page rebuilds the profile from the others.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'e2e'))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
import duplicates                                        # noqa: E402
import make_inputs                                       # noqa: E402
from test_notes import AlignTests, ProfileTests           # noqa: E402,F401  own notes (#93), run here so that CI covers them
import test_sample_choice as choice                      # noqa: E402
import test_sheet_v2 as writer                           # noqa: E402
import test_style_difference as styles                   # noqa: E402
from make_sheet import H, W, build as sheet_build, pdf_bytes   # noqa: E402
from scan_strokes import pages_from_scan                 # noqa: E402
from sentences_de import select                          # noqa: E402

PROFILES = os.path.join(HERE, '..', 'pipeline', 'profiles.py')


def write(manifest, seed):
    """The synthetic writer with the variation of a hand: every letter has its own width and every gap its own size
    (test_sheet_v2.write puts the letters of a repeated sentence at the same places)."""
    rng = np.random.default_rng(seed)
    writer.rng = np.random.default_rng(seed)
    pages = {}
    for line in manifest['lines']:
        x, base = line['x0'] + 4, line['baseline'] - 2.0 + rng.normal(0, 0.3)
        for word in line['text'].split():
            for ch in word:
                strokes, width = writer.glyph(ch, x, base)
                k = 1 + rng.normal(0, 0.1)
                pages.setdefault(line['page'], []).extend(np.column_stack([x + (s[:, 0] - x) * k, s[:, 1]]) for s in strokes)
                x += width * k + 1.8 + rng.normal(0, 0.6)
            x += 8 + rng.normal(0, 1.8)
    return pages


def scan(manifest, strokes, fn, seed, angle=0.0, shift=0, scale=1.0, noise=4):
    """A 150 dpi scan of one written page with its printed lines: turned, shifted, zoomed and noisy."""
    k = 150 / 72
    image = Image.new('L', (round(W * k), round(H * k)), 255)
    draw = ImageDraw.Draw(image)
    for line in manifest['lines']:
        if line['page'] == 1:
            draw.rectangle([line['x0'] * k, line['baseline'] * k, line['x1'] * k, (line['baseline'] + 0.6) * k], fill=153)
    for s in strokes:
        draw.line([tuple(p * k) for p in s], fill=20, width=3, joint='curve')
    size = image.size
    image = image.rotate(angle, fillcolor=255, resample=Image.BICUBIC)
    image = image.resize((round(size[0] * scale), round(size[1] * scale)))
    image = image.transform(size, Image.AFFINE, (1, 0, -shift, 0, 1, -shift), fillcolor=255).filter(ImageFilter.GaussianBlur(0.6))
    a = np.asarray(image, float) + np.random.default_rng(seed).normal(0, noise, (size[1], size[0]))
    Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(fn, dpi=(150, 150))
    return pages_from_scan(fn, {**manifest, 'lines': [l for l in manifest['lines'] if l['page'] == 1]})[1]


def run(*args, expect=0):
    r = subprocess.run([sys.executable, PROFILES, *args], capture_output=True, text=True, encoding='utf-8',
                       env={**os.environ, 'PYTHONUTF8': '1'})
    assert r.returncode == expect, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout + r.stderr


class SimilarityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.manifest = sheet_build(select()[0])[1]
        cls.first, cls.again = write(cls.manifest, 1), write(cls.manifest, 2)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def fn(self, name):
        return os.path.join(self.tmp.name, name)

    def test_a_shifted_and_scaled_copy_is_the_same_page(self):
        copy = [s * 1.02 + (6.0, -4.0) for s in self.first[1]]
        self.assertGreater(duplicates.similarity(self.first[1], copy), 0.99)

    def test_a_rescan_is_the_same_page(self):
        one = scan(self.manifest, self.first[1], self.fn('a.png'), seed=1)
        two = scan(self.manifest, self.first[1], self.fn('b.png'), seed=2, angle=0.4, shift=4, scale=0.99)
        self.assertGreater(duplicates.similarity(one, two), duplicates.SAME)
        self.assertGreater(duplicates.similarity(self.first[1], two), duplicates.SAME, 'and a scan of an exported page')

    def test_writing_the_same_text_again_is_another_page(self):
        for page in self.first:
            self.assertLess(duplicates.similarity(self.first[page], self.again[page]), 0.7)
        one = scan(self.manifest, self.first[1], self.fn('c.png'), seed=1)
        two = scan(self.manifest, self.again[1], self.fn('d.png'), seed=2)
        self.assertLess(duplicates.similarity(one, two), 0.7)

    def test_printed_lines_alone_do_not_make_pages_alike(self):
        rules = [np.array([[57.0, y], [538.0, y]]) for y in range(100, 700, 30)]
        self.assertEqual(duplicates.similarity(rules, rules), 0.0)


class ProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        os.environ['PENCLONE_HOME'] = os.path.join(cls.dir, 'home')
        sheet = sheet_build(select(lines=34)[0])[1]
        cls.manifest = cls.fn('sheet.json')
        with open(cls.manifest, 'w', encoding='utf-8') as f:
            json.dump(sheet, f)
        first, again = write(sheet, 1), write(sheet, 2)
        cls.pages = sorted(first)
        cls.pdf = cls.save('first.pdf', first)
        # the same pages exported again (another file), and an export where only the last page was written anew
        cls.export = cls.save('export.pdf', first, dx=0.5)
        cls.partly = cls.save('partly.pdf', {**first, cls.pages[-1]: again[cls.pages[-1]]})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def fn(cls, name):
        return os.path.join(cls.dir, name)

    @classmethod
    def save(cls, name, pages, dx=0.0):
        with open(cls.fn(name), 'wb') as f:
            f.write(pdf_bytes([make_inputs.stroke_ops([s + (dx, 0) for s in pages[p]]) for p in sorted(pages)]))
        return cls.fn(name)

    def profile(self, name):
        with open(os.path.join(os.environ['PENCLONE_HOME'], 'profiles', name, 'profile.json'), encoding='utf-8') as f:
            return json.load(f)

    def glyphs(self, name):
        with open(os.path.join(os.environ['PENCLONE_HOME'], 'profiles', name, 'glyphs-v2.json'), encoding='utf-8') as f:
            return json.load(f)

    def add(self, name, pdf, expect=0):
        return run('add-sample', name, '--pdf', pdf, '--manifest', self.manifest, '--build', expect=expect)

    def test_a_second_export_is_refused_and_new_pages_of_one_are_imported(self):
        run('create', 'dup')
        self.add('dup', self.pdf)
        before = self.profile('dup')
        out = self.add('dup', self.export, expect=1)
        self.assertIn('page 1 is the same page as sample-v2 page 1', out)
        self.assertIn('nothing was imported', out)
        self.assertEqual(self.profile('dup'), before)
        out = self.add('dup', self.partly)
        self.assertIn('importing the other page(s) only', out)
        new = self.profile('dup')['sources'][-1]
        self.assertEqual(new['removed_pages'], self.pages[:-1])
        self.assertGreater(new['sentences'], 0)

    def test_removing_one_page_rebuilds_from_the_rest(self):
        run('create', 'cut')
        self.add('cut', self.pdf)
        whole = self.glyphs('cut')
        page = str(self.pages[0])
        args = ('remove-source', 'cut', 'sample-v2', '--page', page)
        self.assertIn('Run again with --confirm', run(*args, expect=1))
        self.assertEqual(self.glyphs('cut'), whole)
        run(*args, '--confirm')
        source = self.profile('cut')['sources'][0]
        self.assertEqual(source['removed_pages'], [self.pages[0]])
        self.assertLess(sum(map(len, self.glyphs('cut').values())), sum(map(len, whole.values())))
        self.assertIn('has no page', run(*args, '--confirm', expect=1))
        for p in self.pages[1:-1]:
            run('remove-source', 'cut', 'sample-v2', '--page', str(p), '--confirm')
        self.assertIn('only page', run('remove-source', 'cut', 'sample-v2', '--page', str(self.pages[-1]), '--confirm', expect=1))


class StyleTests(unittest.TestCase):
    """The other half of #95: two styles of one writer (tests/test_style_difference.py), run here so that CI covers it."""

    def test_rule(self):
        styles.rule()

    def test_profile(self):
        styles.from_profile()


class SampleChoiceTests(unittest.TestCase):
    """Random, chosen by coverage or by uncertainty (#91, tests/test_sample_choice.py), run here so that CI covers it."""

    def test_selection(self):
        for check in choice.SELECTION:
            with self.subTest(check.__name__):
                check()

    def test_planted_cases(self):
        for check in choice.PLANTED:
            with self.subTest(check.__name__):
                check()


if __name__ == '__main__':
    unittest.main()
