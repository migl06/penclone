import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from build_glyphs_v2 import pages_from_pdf
from profiles import add_sample_v2, build_v2, create, written_file
from segment_v2 import segment
from scan_strokes import paths, thin
import experimental


def setUpModule():
    """Scan import is opt-in (issue #67): these tests run with the switch on, ExperimentalSwitchTests with it off."""
    global _patch
    _patch = mock.patch.dict(os.environ, {'PENCLONE_EXPERIMENTAL': '1'})
    _patch.start()


def tearDownModule():
    _patch.stop()


class ScanStrokesTests(unittest.TestCase):
    @staticmethod
    def camera_like(image):
        """Deterministic mild shading, sensor noise, blur, and JPEG compression."""
        source = np.asarray(image, dtype=np.float32)
        h, w = source.shape
        x = np.linspace(0, 1, w, dtype=np.float32)[None, :]
        y = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        illumination = 0.94 + 0.035 * x + 0.02 * np.sin(y * np.pi)
        rng = np.random.default_rng(42)
        noisy = np.clip(source * illumination + 5 + rng.normal(0, 1.5, source.shape), 0, 255).astype(np.uint8)
        return Image.fromarray(noisy).filter(ImageFilter.GaussianBlur(0.35))

    def test_thinning_and_tracing_recover_centerline(self):
        mask = np.zeros((31, 31), dtype=bool)
        mask[14:17, 4:27] = True
        mask[4:27, 14:17] = True

        skeleton = thin(mask)
        self.assertLessEqual(int(skeleton.sum()), 50)
        self.assertGreaterEqual(len(paths(skeleton)), 4)

    def test_scanned_sample_image_segments_using_manifest(self):
        scale = 150 / 72
        width_pt, height_pt = 595.28, 841.89
        image = Image.new('L', (round(width_pt * scale), round(height_pt * scale)), 255)
        draw = ImageDraw.Draw(image)
        line = {'page': 1, 'text': 'nnnnnnnn', 'x0': 50, 'x1': 250, 'top': 120, 'baseline': 154}
        for i in range(8):
            x = 60 + i * 20
            points = [(x, 150), (x, 135), (x + 5, 132), (x + 10, 135), (x + 10, 150)]
            draw.line([(round(px * scale), round(py * scale)) for px, py in points], fill=20, width=3)
        draw.line((round(60 * scale), round(112 * scale), round(180 * scale), round(112 * scale)),
                  fill=20, width=3)
        draw.line((round(line['x0'] * scale), round(line['baseline'] * scale),
                   round(line['x1'] * scale), round(line['baseline'] * scale)), fill=30, width=2)
        manifest = {'page_pt': [width_pt, height_pt], 'row_height_pt': 34, 'lines': [line]}
        image = image.rotate(1.2, resample=Image.Resampling.BICUBIC, fillcolor=255)
        camera_image = self.camera_like(image)

        with tempfile.TemporaryDirectory() as folder:
            for name, source, suffix in (
                ('clean', image, 'png'),
                ('camera', camera_image, 'jpg'),
                ('pdf', image, 'pdf'),
            ):
                path = os.path.join(folder, f'written-{name}.{suffix}')
                if suffix == 'pdf':
                    source.save(path, 'PDF', resolution=150)
                elif suffix == 'jpg':
                    source.save(path, quality=78, dpi=(150, 150))
                else:
                    source.save(path, dpi=(150, 150))
                strokes = pages_from_pdf(path, 1, manifest)
                occurrences, stats = segment(strokes, manifest)
                self.assertEqual(stats['words_ok'], 1, (name, stats['skipped']))
                self.assertEqual([item['char'] for item in occurrences], ['n'] * 8)
                points = np.concatenate(strokes[1])
                self.assertAlmostEqual(float(points[:, 1].min()), 132, delta=3, msg=name)
                self.assertAlmostEqual(float(points[:, 1].max()), 150, delta=3, msg=name)

            multipage_pdf = os.path.join(folder, 'multipage.pdf')
            image.save(multipage_pdf, 'PDF', resolution=150, save_all=True, append_images=[image])
            second_line = {**line, 'page': 2}
            multipage_manifest = {**manifest, 'lines': [line, second_line]}
            pages = pages_from_pdf(multipage_pdf, 2, multipage_manifest)
            self.assertEqual(set(pages), {1, 2})
            _, stats = segment(pages, multipage_manifest)
            self.assertEqual(stats['words_ok'], 2)

            manifest_path = os.path.join(folder, 'sheet.json')
            with open(manifest_path, 'w', encoding='utf-8') as f:
                json.dump(manifest, f)
            home = os.environ.get('PENCLONE_HOME')
            os.environ['PENCLONE_HOME'] = folder
            try:
                profile = create('scan-test')
                profile, source_id = add_sample_v2('scan-test', os.path.join(folder, 'written-camera.jpg'), manifest_path)
                self.assertTrue(written_file(profile, source_id).endswith('written.jpg'))
                self.assertEqual(build_v2(profile), 0)
                self.assertTrue(os.path.isfile(os.path.join(profile['_dir'], 'glyphs-v2.json')))
            finally:
                if home is None:
                    os.environ.pop('PENCLONE_HOME', None)
                else:
                    os.environ['PENCLONE_HOME'] = home


class ExperimentalSwitchTests(unittest.TestCase):
    """Scanned sample import is off unless PENCLONE_EXPERIMENTAL is set; a refused import changes nothing."""

    def sheet(self, folder):
        image = Image.new('L', (200, 120), 255)
        png, pdf = os.path.join(folder, 'w.png'), os.path.join(folder, 'w.pdf')
        image.save(png, dpi=(150, 150))
        image.save(pdf, 'PDF', resolution=150)
        manifest = {'sheet': 'sample-v2', 'page_pt': [96, 58], 'row_height_pt': 34,
                    'lines': [{'page': 1, 'text': 'nn', 'x0': 5, 'x1': 80, 'top': 5, 'baseline': 40}]}
        path = os.path.join(folder, 'sheet.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(manifest, f)
        return png, pdf, path, manifest

    def test_switch_values(self):
        for value, expected in (('1', True), ('true', True), (' YES ', True), ('on', True), ('0', False), ('', False), ('no', False)):
            with mock.patch.dict(os.environ, {'PENCLONE_EXPERIMENTAL': value}):
                self.assertEqual(experimental.enabled(), expected, value)
        with mock.patch.dict(os.environ):
            os.environ.pop('PENCLONE_EXPERIMENTAL', None)
            self.assertFalse(experimental.enabled())

    def test_scans_are_refused_by_default_and_nothing_is_changed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {'PENCLONE_HOME': folder}):
            os.environ.pop('PENCLONE_EXPERIMENTAL', None)
            png, pdf, manifest_path, manifest = self.sheet(folder)
            for call in (lambda: pages_from_pdf(png, 1, manifest), lambda: pages_from_pdf(pdf, 1, manifest)):
                with self.assertRaises(SystemExit) as caught:
                    call()
                self.assertRegex(str(caught.exception), r'^scanned sample import is experimental and off by default \(print handwriting only')
                self.assertIn('PENCLONE_EXPERIMENTAL=1', str(caught.exception))
            create('off')
            before = sorted(os.listdir(os.path.join(folder, 'profiles', 'off')))
            with self.assertRaises(SystemExit):
                add_sample_v2('off', png, manifest_path)
            self.assertEqual(sorted(os.listdir(os.path.join(folder, 'profiles', 'off'))), before, 'no sample folder was made')
            os.environ['PENCLONE_EXPERIMENTAL'] = '1'
            with self.assertRaisesRegex(ValueError, 'no handwriting found'):      # the blank test page: now the scan reader runs
                pages_from_pdf(png, 1, manifest)


if __name__ == '__main__':
    unittest.main()
