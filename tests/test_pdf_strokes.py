"""PDF reading with PDFium (pipeline/pdf_strokes.py) replaces poppler (issue #78). Synthetic data only; no poppler needed.

Run: python tests/test_pdf_strokes.py

The strokes must be the ones that were written into the PDF, within the rounding of the PDF numbers (2 decimals, so 0.01 pt).
That is the tolerance that replaces "same as the poppler path": the old route (pdftocairo -svg) was checked once against
these files (docs/decisions.md §15) and, where poppler is installed, test_same_as_poppler repeats the check.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zlib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline'))
import pdf_strokes                                   # noqa: E402
import svg_strokes                                   # noqa: E402
from make_sheet import H, W, build as sheet_build, pdf_bytes   # noqa: E402
from sentences_de import select                      # noqa: E402
from test_sheet_v2 import write as write_synthetic   # noqa: E402

TOLERANCE = 0.01     # pt: the PDF numbers have two decimals


def tiny_pdf(pages):
    """A PDF from page dicts: content, box, crop, rotate, res (resources) and objs ((number, bytes) from 10 up)."""
    objs, kids, n = [], [], 3
    for pg in pages:
        body = pg['content'].encode('latin-1')
        objs.append((n, b'<</Length %d>>\nstream\n' % len(body) + body + b'\nendstream'))
        crop = f"/CropBox[{pg['crop']}]" if pg.get('crop') else ''
        rotate = f"/Rotate {pg['rotate']}" if pg.get('rotate') else ''
        objs.append((n + 1, f"<</Type/Page/Parent 2 0 R/MediaBox[{pg.get('box', '0 0 300 400')}]{crop}{rotate}"
                            f"/Contents {n} 0 R/Resources<<{pg.get('res', '')}>>{pg.get('extra', '')}>>".encode()))
        kids.append(n + 1)
        objs.extend(pg.get('objs', []))
        n += 2
    objs.append((1, b'<</Type/Catalog/Pages 2 0 R>>'))
    objs.append((2, f"<</Type/Pages/Count {len(kids)}/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>".encode()))
    objs.sort()
    out, offsets = bytearray(b'%PDF-1.4\n'), {}
    for num, body in objs:
        offsets[num] = len(out)
        out += f'{num} 0 obj\n'.encode() + body + b'\nendobj\n'
    xref, size = len(out), max(offsets) + 1
    out += f'xref\n0 {size}\n0000000000 65535 f \n'.encode()
    for i in range(1, size):
        out += (f'{offsets[i]:010d} 00000 n \n' if i in offsets else '0000000000 65535 f \n').encode()
    out += f'trailer\n<</Size {size}/Root 1 0 R>>\nstartxref\n{xref}\n%%EOF\n'.encode()
    return bytes(out)


def form(content, matrix='1 0 0 1 0 0', resources=''):
    body = content.encode()
    return (f'<</Type/XObject/Subtype/Form/BBox[0 0 300 400]/Matrix[{matrix}]/Resources<<{resources}>>/Length {len(body)}>>\n'
            'stream\n').encode() + body + b'\nendstream'


class PdfStrokesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def save(self, name, data):
        fn = os.path.join(self.tmp, name)
        with open(fn, 'wb') as f:
            f.write(data)
        return fn

    def strokes(self, name, pages, page=1):
        fn = self.save(name + '.pdf', tiny_pdf(pages))
        return pdf_strokes.read_pages(fn, [page])[page]

    def sheet(self):
        """The sample sheet as the synthetic writer fills it: the strokes (pt, y down) and the PDF they were written into."""
        sentences, _, _ = select()
        _, manifest = sheet_build(sentences)
        by_page = write_synthetic(manifest)
        pages = []
        for p in range(1, max(by_page) + 1):
            ops = ['0.1 G 0.9 w 1 J 1 j']
            for s in by_page.get(p, []):
                pts = [f'{x:.2f} {H - y:.2f}' for x, y in s]
                ops.append(pts[0] + ' m ' + ' '.join(q + ' l' for q in pts[1:]) + ' S')
            pages.append(ops)
        return by_page, self.save('sheet.pdf', pdf_bytes(pages))

    def test_strokes_are_the_ones_written(self):
        by_page, pdf = self.sheet()
        read = pdf_strokes.read_pages(pdf, sorted(by_page))
        worst = 0.0
        for p, written in by_page.items():
            got, has_image = read[p]
            self.assertFalse(has_image)
            self.assertEqual(len(got), len(written), f'page {p}: stroke count')
            for a, b in zip(got, written):
                self.assertEqual(a.shape, np.asarray(b).shape)
                worst = max(worst, float(np.abs(a - np.asarray(b)).max()))
        self.assertLess(worst, TOLERANCE)
        print(f'sheet: {sum(len(v) for v in by_page.values())} strokes on {len(by_page)} pages, largest deviation {worst:.4f} pt')

    @unittest.skipUnless(shutil.which('pdftocairo'), 'poppler is not installed (it is no longer needed)')
    def test_same_as_poppler(self):
        """Where poppler is installed: the same strokes as the old route. pdftocairo -svg draws the A4 page 0.12 % smaller (it
        rounds the page up to whole points) and drops points that lie exactly on a straight line; PDFium keeps the file's numbers.
        So the ends of every stroke must agree after one linear map per axis, and the old stroke may have fewer points."""
        by_page, pdf = self.sheet()
        read = pdf_strokes.read_pages(pdf, sorted(by_page))
        for p in sorted(by_page):
            svg = os.path.join(self.tmp, f'poppler-{p}.svg')
            subprocess.run(['pdftocairo', '-svg', '-f', str(p), '-l', str(p), pdf, svg], check=True, capture_output=True)
            old, new = svg_strokes.load(svg), read[p][0]
            self.assertEqual(len(old), len(new), f'page {p}: stroke count')
            for a, b in zip(old, new):
                self.assertLessEqual(len(a), len(b))
            ends_old = np.array([e for a in old for e in (a[0], a[-1])])
            ends_new = np.array([e for b in new for e in (b[0], b[-1])])
            for axis in (0, 1):
                slope, offset = np.polyfit(ends_new[:, axis], ends_old[:, axis], 1)
                self.assertAlmostEqual(slope, 1.0, delta=0.003)
                self.assertLess(float(np.abs(ends_old[:, axis] - (slope * ends_new[:, axis] + offset)).max()), TOLERANCE)

    def test_integer_page_matches_poppler_values(self):
        """Hand-made strokes on a 300 x 400 pt page: the y flip, a cubic curve (6 segments), a rectangle, a closed path."""
        got, _ = self.strokes('basic', [dict(content='1 w 20 20 m 60 100 120 100 160 20 c S '
                                                     '50 50 100 80 re S 200 200 m 250 200 l 250 260 l h S')])
        self.assertEqual(len(got), 3)
        t = np.linspace(0, 1, 7)[:, None]
        q = np.array([[20, 380], [60, 300], [120, 300], [160, 380]], float)
        curve = (1 - t) ** 3 * q[0] + 3 * (1 - t) ** 2 * t * q[1] + 3 * (1 - t) * t ** 2 * q[2] + t ** 3 * q[3]
        self.assertTrue(np.allclose(got[0], curve, atol=1e-3))
        self.assertTrue(np.allclose(got[1], [[50, 350], [150, 350], [150, 270], [50, 270], [50, 350]]))
        self.assertTrue(np.allclose(got[2], [[200, 200], [250, 200], [250, 140], [200, 200]]))

    def test_sub_paths_stay_one_stroke(self):
        got, _ = self.strokes('subpaths', [dict(content='1 w 20 20 m 100 20 l 20 60 m 100 60 l S')])
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].shape, (4, 2))

    def test_one_path_per_segment_is_one_stroke(self):
        """Xournal++ writes a stroke with pressure as one path per segment, each with its own width (#113)."""
        content = ('1.0 w 10 20 m 12 24 l S 1.3 w 12 24 m 15 26 l S 1.1 w 15 26 m 18 25 l S '
                   '30 20 m 33 22 l S 10 50 m 200 50 l S 200 50 m 200 90 l S')
        got, _ = self.strokes('segments.pdf', [dict(content=content, box='0 0 300 100')])
        self.assertEqual([len(s) for s in got], [4, 2, 2, 2], 'one pen stroke, a new one, and two long lines left apart')
        self.assertTrue(np.allclose(got[0], [[10, 80], [12, 76], [15, 74], [18, 75]], atol=0.001))

    def test_ink_annotations_are_strokes(self):
        """Many note apps export the pen as ink annotations. The appearance is placed by its box, matrix and the annotation's
        rectangle (PDF 32000-1, 12.5.5); a hidden annotation is not read, and the page's own strokes stay."""
        def ap(content, bbox, matrix='1 0 0 1 0 0'):
            return (f'<</Type/XObject/Subtype/Form/BBox[{bbox}]/Matrix[{matrix}]/Length {len(content)}>>\nstream\n{content}\nendstream').encode()

        def ink(rect, flags, appearance=None):
            return (f'<</Type/Annot/Subtype/Ink/Rect[{rect}]/F {flags}/C[0 0 0]/InkList[[60 60 100 90]]'
                    + (f'/AP<</N {appearance} 0 R>>' if appearance else '') + '>>').encode()
        objs = [(20, ink('50 50 150 100', 4, 30)), (30, ap('1 w 60 60 m 100 90 l S', '50 50 150 100')),
                (21, ink('200 300 240 340', 4, 31)), (31, ap('1 w 5 5 m 15 10 l S', '0 0 20 20')),       # drawn twice as large
                (22, ink('50 50 150 100', 6, 32)), (32, ap('1 w 70 70 m 90 90 l S', '50 50 150 100'))]    # hidden
        fn = self.save('ink.pdf', tiny_pdf([dict(content='1 w 20 20 m 100 20 l S', objs=objs, extra='/Annots[20 0 R 21 0 R 22 0 R]')]))
        with open(fn, 'rb') as f:
            before = f.read()
        got, has_image = pdf_strokes.read_pages(fn, [1])[1]
        self.assertFalse(has_image)
        self.assertEqual(len(got), 3)
        for a, b in zip(got, ([[20, 380], [100, 380]], [[60, 340], [100, 310]], [[210, 90], [230, 80]])):
            self.assertTrue(np.allclose(a, b, atol=1e-3), (a, b))
        with open(fn, 'rb') as f:
            self.assertEqual(f.read(), before)

    def test_filled_outlines_are_not_strokes(self):
        """Outline pens (and text, backgrounds) are filled paths: only stroked paths count, as before."""
        content = ('0 g 20 20 m 100 20 l 100 80 l h f '            # a filled outline
                   '1 w 120 20 m 200 90 l S '                       # a stroke
                   '20 120 80 40 re B '                             # filled and stroked: a stroke
                   '300 400 m 301 401 l 302 400 l h f')
        got, _ = self.strokes('filled', [dict(content=content)])
        self.assertEqual(len(got), 2)
        self.assertTrue(np.allclose(got[0], [[120, 380], [200, 310]]))
        outline_only, _ = self.strokes('outline-only', [dict(content='0 g 20 20 m 100 20 l 100 80 l h f')])
        self.assertEqual(outline_only, [])

    def test_matrix_forms_and_rotation(self):
        got, _ = self.strokes('cm', [dict(content='q 2 0 0 2 10 10 cm 10 10 m 50 10 l 50 40 l S Q')])
        self.assertTrue(np.allclose(got[0], [[30, 370], [110, 370], [110, 310]]))
        fm = form('1 w 0 0 m 50 10 l 80 90 l S', matrix='1 0 0 1 30 40')
        got, _ = self.strokes('form', [dict(content='q 1 0 0 1 5 7 cm /Fm0 Do Q', res='/XObject<</Fm0 10 0 R>>', objs=[(10, fm)])])
        self.assertTrue(np.allclose(got[0], [[35, 353], [85, 343], [115, 263]]))
        inner = form('2 w 0 0 m 50 10 l 80 90 l S', matrix='1 0 0 1 3 4')
        outer = form('q 1 0 0 1 10 10 cm /Fm1 Do Q 5 5 m 50 50 l S', matrix='0.5 0 0 0.5 0 0', resources='/XObject<</Fm1 12 0 R>>')
        got, _ = self.strokes('nested', [dict(content='q 2 0 0 2 20 20 cm /Fm0 Do Q', res='/XObject<</Fm0 11 0 R>>',
                                              objs=[(11, outer), (12, inner)])])
        self.assertTrue(np.allclose(got[0], [[33, 366], [83, 356], [113, 276]]))
        self.assertTrue(np.allclose(got[1], [[25, 375], [70, 330]]))
        for angle, expected in ((90, [[20, 20], [30, 100], [200, 120]]), (180, [[280, 20], [200, 30], [180, 200]]),
                                (270, [[380, 280], [370, 200], [200, 180]])):
            got, _ = self.strokes(f'rotate{angle}', [dict(content='1 w 20 20 m 100 30 l 120 200 l S', rotate=angle)])
            self.assertTrue(np.allclose(got[0], expected), (angle, got[0].tolist()))

    def test_page_boxes(self):
        """Points count from the corner of the page box that is shown (media box, cut by the crop box)."""
        for name, page in (('offset', dict(content='1 w 120 220 m 180 260 l S', box='100 200 400 500')),
                           ('crop', dict(content='1 w 120 220 m 180 260 l S', box='0 0 500 600', crop='100 200 400 500'))):
            got, _ = self.strokes(name, [page])
            self.assertTrue(np.allclose(got[0], [[20, 280], [80, 240]]), (name, got[0].tolist()))

    def test_raster_images_are_reported(self):
        pixels = zlib.compress(bytes([0, 128, 255, 64]))
        image = (b'<</Type/XObject/Subtype/Image/Width 2/Height 2/ColorSpace/DeviceGray/BitsPerComponent 8/Filter/FlateDecode'
                 b'/Length %d>>\nstream\n' % len(pixels)) + pixels + b'\nendstream'
        page = dict(content='q 100 0 0 100 10 10 cm /Im0 Do Q 1 w 20 20 m 90 90 l S', res='/XObject<</Im0 13 0 R>>', objs=[(13, image)])
        got, has_image = self.strokes('image', [page])
        self.assertTrue(has_image)
        self.assertEqual(len(got), 1)
        self.assertEqual(self.strokes('empty', [dict(content='')]), ([], False))

    def test_unreadable_files_and_pages(self):
        broken = self.save('broken.pdf', b'%PDF-1.4\nthis is not a pdf')
        with self.assertRaises(pdf_strokes.PdfReadError) as ctx:
            pdf_strokes.read_pages(broken, [1])
        self.assertEqual(ctx.exception.page, 1)
        two = self.save('two.pdf', tiny_pdf([dict(content=''), dict(content='')]))
        with self.assertRaises(pdf_strokes.PdfReadError) as ctx:
            pdf_strokes.read_pages(two, [1, 2, 3])
        self.assertEqual(ctx.exception.page, 3)
        self.assertEqual(pdf_strokes.page_count(two), 2)

    def test_render_gray(self):
        pdf = self.save('box.pdf', tiny_pdf([dict(content='0 g 150 200 100 100 re f')]))
        im = pdf_strokes.render_gray(pdf, 1, 72)
        self.assertEqual((im.mode, im.size), ('L', (300, 400)))
        pixels = np.array(im)
        self.assertEqual(int(pixels[100, 200]), 0)           # inside the square (x 150-250, y 100-200 from the top)
        self.assertEqual(int(pixels[300, 50]), 255)          # white paper
        self.assertEqual(pdf_strokes.render_gray(pdf, 1, 150).size, (625, 834))

    def test_svg_round_trip_for_sample_sheet_v1(self):
        """profiles.create keeps each page as pgN.svg; svg_strokes.load must read back what write_svg wrote."""
        strokes = [np.array([[10.5, 20.25], [30.125, 40.0], [50.0, 10.0]]), np.array([[1.0, 2.0], [1.0, 2.0]])]
        fn = os.path.join(self.tmp, 'pg1.svg')
        pdf_strokes.write_svg(strokes, fn, 595.28, 841.89)
        back = svg_strokes.load(fn)
        self.assertEqual(len(back), 2)
        for a, b in zip(strokes, back):
            self.assertTrue(np.allclose(a, b, atol=0.001))


    def test_profile_create_keeps_the_pages_of_sample_sheet_v1(self):
        """`profiles.py create NAME --pdf` stores pg1..pg3.svg; rows.page_rows (sample sheet v1) must read the strokes back."""
        import profiles
        pages = [dict(content=f'1 w {10 + 20 * k} 20 m {30 + 20 * k} 90 l {50 + 20 * k} 30 l S', box='0 0 595.28 841.89') for k in range(3)]
        pdf = self.save('v1.pdf', tiny_pdf(pages))
        home = os.path.join(self.tmp, 'home')
        old = os.environ.get('PENCLONE_HOME')
        os.environ['PENCLONE_HOME'] = home
        try:
            profile = profiles.create('v1', pdf)
        finally:
            if old is None:
                del os.environ['PENCLONE_HOME']
            else:
                os.environ['PENCLONE_HOME'] = old
        folder = profiles.source_dir(profile, 'alphabet-v1')
        for n in (1, 2, 3):
            [stroke] = svg_strokes.load(os.path.join(folder, f'pg{n}.svg'))
            self.assertTrue(np.allclose(stroke, [[10 + 20 * (n - 1), 841.89 - 20], [30 + 20 * (n - 1), 841.89 - 90],
                                                 [50 + 20 * (n - 1), 841.89 - 30]], atol=0.002), n)
        self.assertTrue(os.path.isfile(os.path.join(folder, 'v1.pdf')))


if __name__ == '__main__':
    unittest.main()
