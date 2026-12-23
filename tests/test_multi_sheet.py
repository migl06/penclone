"""Several written sample sheets in one profile (issue #61), with synthetic handwriting only.

Run: python tests/test_multi_sheet.py
A second sheet is written bigger and with another wobble, like the same person on another day. The build pools both,
a failed import leaves the profile as it was, the same file is refused, and removing a sheet equals never having had it.
"""
import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'e2e'))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
import make_inputs                                    # noqa: E402  the synthetic writer and its PDF output
import profiles                                       # noqa: E402
from make_sheet import build as sheet_build, char_lines  # noqa: E402
from sentences_de import select                       # noqa: E402
import test_sheet_v2 as writer                        # noqa: E402

PROFILES = os.path.join(HERE, '..', 'pipeline', 'profiles.py')


def run(*args, expect=0):
    r = subprocess.run([sys.executable, PROFILES, *args], capture_output=True, text=True,
                       env={**os.environ, 'PENCLONE_HOME': os.environ['PENCLONE_HOME']})
    assert r.returncode == expect, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout + r.stderr


def read_json(fn):
    with open(fn, encoding='utf-8') as f:
        return json.load(f)


def tree_hash(folder):
    h = hashlib.sha256()
    for root, _, files in sorted(os.walk(folder)):
        for name in sorted(files):
            fn = os.path.join(root, name)
            h.update(os.path.relpath(fn, folder).encode())
            with open(fn, 'rb') as f:
                h.update(f.read())
    return h.hexdigest()


class MultiSheetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        os.environ['PENCLONE_HOME'] = os.path.join(cls.dir, 'home')
        cls.sheet1 = cls.make('one', select(lines=34)[0], xh=9.0, seed=1)
        cls.sheet2 = cls.make('two', select(lines=10)[0], xh=11.0, seed=7)
        cls.chars = cls.make('chars', char_lines('§@'), xh=9.0, seed=3, kind='missing', sheet='chars', chars='§@')

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def make(cls, name, sentences, xh, seed, kind='sample-v2', sheet='sample-v2', chars=None):
        pages, manifest = sheet_build(sentences, kind, sheet)
        if chars:
            manifest['chars'] = chars
        make_inputs.other_writer(xh, seed)
        pdf, man = os.path.join(cls.dir, name + '.pdf'), os.path.join(cls.dir, name + '.json')
        make_inputs.write_pdf(pdf, manifest)
        with open(man, 'w', encoding='utf-8') as f:
            json.dump(manifest, f)
        return pdf, man

    def profile_dir(self, name):
        return os.path.join(os.environ['PENCLONE_HOME'], 'profiles', name)

    def glyphs(self, name, fn='glyphs-v2.json'):
        return read_json(os.path.join(self.profile_dir(name), fn))

    def sources(self, name):
        return [s['id'] for s in read_json(os.path.join(self.profile_dir(name), 'profile.json'))['sources']]

    def assert_plain(self, out):
        """A build tells the user what it found, not how the pipeline works (#163)."""
        self.assertRegex(out, r'\d+ letters of \d+ characters from your sentences; \d+ of \d+ words could be read\.')
        self.assertNotRegex(out, r'pass:|gate|em/pt|x-height|skipped line|templates|np\.')

    def test_builder_output_is_shown_only_when_it_fails(self):
        script = os.path.join(self.dir, 'builder.py')
        for code, expected in ((0, ''), (3, 'np.float64(4.76) §\n')):
            with open(script, 'w', encoding='utf-8') as f:
                f.write(f'import sys\nprint("np.float64(4.76) §")\nsys.exit({code})\n')
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(profiles.run_builder([sys.executable, script]), code)
            self.assertEqual(out.getvalue(), expected)

    def test_summary_mentions_left_out_words_only_if_there_are_any(self):
        lib = {'a': [{}, {}], 'b': [{}]}
        self.assertEqual(profiles.build_summary({'words': 5, 'words_ok': 5}, lib),
                         '3 letters of 2 characters from your sentences; 5 of 5 words could be read.')
        self.assertIn('nothing has to be written again', profiles.build_summary({'words': 5, 'words_ok': 4}, lib))

    def test_sheets_add_up_and_can_be_removed(self):
        run('create', 'solo')
        run('add-sample', 'solo', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        one = self.glyphs('solo')
        run('create', 'duo')
        first = run('add-sample', 'duo', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        self.assert_plain(first)
        out = run('add-sample', 'duo', '--pdf', self.sheet2[0], '--manifest', self.sheet2[1], '--build')
        self.assertIn('using 2 written sheets: sample-v2, sample-v2-2', out)
        self.assertEqual(self.sources('duo'), ['sample-v2', 'sample-v2-2'])
        two = self.glyphs('duo')
        self.assertGreater(len(two['e']), len(one['e']), 'the variants of both sheets are pooled')
        # the bigger sheet was scaled to the size of the first: no letter e is much taller than the x-height of 0.42 em
        tops = [-min(p[1] for s in g['s'] for p in s) for g in two['e']]
        self.assertLess(max(tops), 0.46, max(tops))
        report = read_json(os.path.join(self.profile_dir('duo'), 'report-v2.json'))
        xhs = [s['xheight_pt'] for s in report['sheets']]
        self.assertAlmostEqual(xhs[0], 9.0, delta=0.3)
        self.assertAlmostEqual(xhs[1], 11.0, delta=0.4)
        layout = read_json(os.path.join(self.profile_dir('duo'), 'layout.json'))
        solo_layout = read_json(os.path.join(self.profile_dir('solo'), 'layout.json'))
        self.assertEqual(layout['sheets'], 2)
        # the combined library (#65), which `auto` renders with, loses no character and has its own spacing and drift
        combined = self.glyphs('duo', 'glyphs-combined.json')
        self.assertEqual(set(combined), set(two))
        self.assertGreater(sum(map(len, combined.values())), sum(map(len, two.values())) * 0.9)
        self.assertTrue(any('nx' in v for vs in combined.values() for v in vs), 'neighbours stay linked')
        self.assertGreater(layout['combined']['letter_spacing']['n'], 30)
        self.assertEqual(layout['combined']['drift_sd'] is None, layout['drift'] is None, 'this synthetic writer may have no drift')
        # the same file twice is refused, whichever sheet it was imported as
        self.assertIn('already in profile duo as sample-v2-2', run('add-sample', 'duo', '--pdf', self.sheet2[0], '--manifest', self.sheet2[1], '--build', expect=1))
        self.assertEqual(self.sources('duo'), ['sample-v2', 'sample-v2-2'])
        # removing needs the confirmation, then the profile equals one that never had the sheet
        self.assertIn('Run again with --confirm', run('remove-source', 'duo', 'sample-v2-2', expect=1))
        self.assertEqual(self.sources('duo'), ['sample-v2', 'sample-v2-2'])
        run('remove-source', 'duo', 'sample-v2-2', '--confirm', '--why', 'test')
        self.assertEqual(self.sources('duo'), ['sample-v2'])
        self.assertEqual(self.glyphs('duo'), one)
        self.assertEqual(self.glyphs('duo', 'glyphs-combined.json'), self.glyphs('solo', 'glyphs-combined.json'), 'not older than the sheets')
        self.assertFalse(os.path.exists(os.path.join(self.profile_dir('duo'), 'samples', 'sample-v2-2')))
        self.assertIn('has no source', run('remove-source', 'duo', 'sample-v2-2', '--confirm', expect=1))

    def test_first_sheet_can_go_while_a_later_one_stays_and_ids_stay_unique(self):
        run('create', 'swap')
        run('add-sample', 'swap', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        run('add-sample', 'swap', '--pdf', self.sheet2[0], '--manifest', self.sheet2[1], '--build')
        run('remove-source', 'swap', 'sample-v2', '--confirm')
        self.assertEqual(self.sources('swap'), ['sample-v2-2'])
        run('add-sample', 'swap', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        self.assertEqual(sorted(self.sources('swap')), ['sample-v2', 'sample-v2-2'])
        self.assertIn('x_height_pt', read_json(os.path.join(self.profile_dir('swap'), 'layout.json')))

    def test_character_sheets_are_sources_too_and_removing_the_last_deletes_their_library(self):
        run('create', 'ch')
        run('add-sample', 'ch', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        run('add-sample', 'ch', '--pdf', self.chars[0], '--manifest', self.chars[1], '--build')
        self.assertEqual(self.sources('ch'), ['sample-v2', 'chars-1'])
        self.assertEqual(len(self.glyphs('ch', 'glyphs-chars.json')['§']), 3)
        run('remove-source', 'ch', 'chars-1', '--confirm')
        self.assertFalse(os.path.exists(os.path.join(self.profile_dir('ch'), 'glyphs-chars.json')))
        self.assertTrue(os.path.exists(os.path.join(self.profile_dir('ch'), 'glyphs-v2.json')))

    def test_failed_import_leaves_the_profile_exactly_as_it_was(self):
        run('create', 'keep')
        run('add-sample', 'keep', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        before = tree_hash(self.profile_dir('keep'))
        junk = os.path.join(self.dir, 'junk.pdf')
        with open(junk, 'w') as f:
            f.write('this is not a pdf')
        out = run('add-sample', 'keep', '--pdf', junk, '--manifest', self.sheet2[1], '--build', expect=1)
        self.assertIn('the profile is exactly as it was before', out)
        self.assertNotIn('Traceback', out)
        self.assertEqual(tree_hash(self.profile_dir('keep')), before)
        # and a retry works at once: nothing is stuck
        run('add-sample', 'keep', '--pdf', self.sheet2[0], '--manifest', self.sheet2[1], '--build')
        self.assertEqual(self.sources('keep'), ['sample-v2', 'sample-v2-2'])
        # an unsupported format or a duplicate leaves no half-made folder either
        before = tree_hash(self.profile_dir('keep'))
        run('add-sample', 'keep', '--pdf', os.path.join(self.dir, 'one.json'), '--manifest', self.sheet2[1], '--build', expect=1)
        run('add-sample', 'keep', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build', expect=1)
        self.assertEqual(tree_hash(self.profile_dir('keep')), before)

    def test_a_profile_made_before_hashes_existed_still_refuses_a_duplicate(self):
        run('create', 'old')
        run('add-sample', 'old', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        fn = os.path.join(self.profile_dir('old'), 'profile.json')
        P = read_json(fn)
        for s in P['sources']:
            s.pop('sha256')
        with open(fn, 'w', encoding='utf-8') as f:
            json.dump(P, f)
        self.assertIn('already in profile old as sample-v2', run('add-sample', 'old', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], expect=1))

    def test_export_and_import_carry_every_source(self):
        run('create', 'ex')
        run('add-sample', 'ex', '--pdf', self.sheet1[0], '--manifest', self.sheet1[1], '--build')
        run('add-sample', 'ex', '--pdf', self.sheet2[0], '--manifest', self.sheet2[1], '--build')
        run('add-sample', 'ex', '--pdf', self.chars[0], '--manifest', self.chars[1], '--build')
        zip_file = os.path.join(self.dir, 'ex.zip')
        run('export', 'ex', zip_file)
        run('import', zip_file, '--name', 'ex2')
        self.assertEqual(self.sources('ex2'), ['sample-v2', 'sample-v2-2', 'chars-1'])
        self.assertEqual(self.glyphs('ex2'), self.glyphs('ex'))
        run('build', 'ex2')
        self.assertEqual(self.glyphs('ex2'), self.glyphs('ex'), 'a rebuild from the stored sheets gives the same glyphs')


if __name__ == '__main__':
    unittest.main()
