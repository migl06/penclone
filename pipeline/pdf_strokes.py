"""Read pen strokes, page images and grey page renderings from PDFs with PDFium (pypdfium2).

This replaces poppler (pdftocairo, pdftoppm; issue #78): pypdfium2 installs from pip on Linux, macOS and Windows, with no
system package. Its licence terms are BSD-3-Clause and Apache-2.0 (PDFium); see docs/decisions.md.

What a stroke is (the same rule as svg_strokes.load, which reads the SVG files that pdftocairo wrote for older profiles):
every path object that is stroked becomes one stroke, an (N, 2) array of points in pt with y pointing down from the top of the
page. Paths that are only filled (outline pens, text, backgrounds) are not strokes. Cubic Bezier segments are flattened into
6 line segments each. The close flag of a path is ignored, and a path with several sub-paths gives one stroke. Short
two-point paths that continue one another are one stroke (join_segments).
Form XObjects are entered, with their matrices; page rotation is applied.
Annotations count too: many note apps export the pen as ink annotations, which are not page objects. They are flattened into
the page in memory (the file is never written), so PDFium places each appearance as a viewer would.
"""
import ctypes
import math

import numpy as np

BEZIER_STEPS = 6                 # same as svg_strokes.load
T_BEZIER = np.linspace(0, 1, BEZIER_STEPS + 1)[1:]
SEGMENT_MAX = 40.0               # pt: a two-point path up to this length can be a piece of a pen stroke (assumption)
JOIN_TOL = 0.01                  # pt: the pieces of one pen stroke share their end points


class PdfReadError(Exception):
    """The file is not a readable PDF (damaged, password-protected, or the page does not exist); `page` is the page asked for."""

    def __init__(self, why, page=1):
        super().__init__(why)
        self.page = page


def _pdfium():
    """pypdfium2, imported only when a PDF is read, so that captures and PNG scans work without it."""
    try:
        import pypdfium2
        import pypdfium2.raw
    except ImportError as e:        # pragma: no cover - the message is the point
        raise SystemExit('reading PDFs needs the Python package pypdfium2 (pip install pypdfium2, or run: penclone setup)') from e
    return pypdfium2


def open_pdf(path, page=1):
    """Open a PDF; PdfReadError names the reason."""
    pdfium = _pdfium()
    try:
        return pdfium.PdfDocument(path)
    except pdfium.PdfiumError as e:
        raise PdfReadError(str(e), page) from e


def _page(doc, p):
    """Page p (1-based) of an open document, or PdfReadError."""
    if not 1 <= p <= len(doc):
        raise PdfReadError(f'the PDF has {len(doc)} page{"s" if len(doc) != 1 else ""}', p)
    return doc[p - 1]


def page_count(pdf):
    with open_pdf(pdf) as doc:
        return len(doc)


def _matrix(raw, obj):
    m = raw.FS_MATRIX()
    if not raw.FPDFPageObj_GetMatrix(obj, m):
        return np.eye(3)
    return np.array([[m.a, m.b, 0.0], [m.c, m.d, 0.0], [m.e, m.f, 1.0]])    # row vectors: [x y 1] @ M


def _path_points(raw, obj, to_page):
    """Flattened points (N, 2) of one path object in page coordinates (y up), or None for an empty path."""
    n = raw.FPDFPath_CountSegments(obj)
    x, y = ctypes.c_float(), ctypes.c_float()
    ctrl, pts = [], []                  # the pending control points of one cubic Bezier; the points so far
    for i in range(n):
        seg = raw.FPDFPath_GetPathSegment(obj, i)
        if not raw.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y)):
            continue
        kind, p = raw.FPDFPathSegment_GetType(seg), np.array([x.value, y.value, 1.0]) @ to_page
        if kind == raw.FPDF_SEGMENT_BEZIERTO:
            ctrl.append(p[:2])
            if len(ctrl) == 3 and pts:
                q0, q1, q2, q3 = pts[-1], ctrl[0], ctrl[1], ctrl[2]
                t = T_BEZIER[:, None]
                pts.extend((1 - t) ** 3 * q0 + 3 * (1 - t) ** 2 * t * q1 + 3 * (1 - t) * t ** 2 * q2 + t ** 3 * q3)
                ctrl = []
        else:
            ctrl = []
            pts.append(p[:2])
    return np.array(pts) if pts else None


def _walk(raw, parent, count, get, to_page, out):
    """Collect strokes and image count of the objects below `parent` (a page or a form object)."""
    for i in range(count(parent)):
        obj = get(parent, i)
        kind = raw.FPDFPageObj_GetType(obj)
        if kind == raw.FPDF_PAGEOBJ_PATH:
            fill, stroke = ctypes.c_int(), ctypes.c_int()
            if raw.FPDFPath_GetDrawMode(obj, ctypes.byref(fill), ctypes.byref(stroke)) and stroke.value:
                pts = _path_points(raw, obj, _matrix(raw, obj) @ to_page)
                if pts is not None:
                    out['strokes'].append(pts)
        elif kind == raw.FPDF_PAGEOBJ_IMAGE:
            out['images'] += 1
        elif kind == raw.FPDF_PAGEOBJ_FORM:
            _walk(raw, obj, raw.FPDFFormObj_CountObjects, raw.FPDFFormObj_GetObject, _matrix(raw, obj) @ to_page, out)


def join_segments(strokes):
    """Put a pen stroke back together that was written as one path per segment (Xournal++ does this for strokes with
    pressure, #113): consecutive short two-point paths, each starting where the one before ends."""
    out, pieces = [], []        # pieces: the points of the chain that is being collected

    def end_chain():
        if pieces:
            out.append(np.array(pieces))
            pieces.clear()

    for s in strokes:
        if len(s) == 2 and np.hypot(*(s[1] - s[0])) <= SEGMENT_MAX:
            if pieces and np.hypot(*(s[0] - pieces[-1])) <= JOIN_TOL:
                pieces.append(s[1])
            else:
                end_chain()
                pieces.extend(s)
        else:
            end_chain()
            out.append(s)
    end_chain()
    return out


def page_strokes(page):
    """(strokes, number of raster images) of one pypdfium2 page."""
    import pypdfium2.raw as raw
    left, bottom, right, top = page.get_bbox()
    w, h = right - left, top - bottom
    rot = page.get_rotation() % 360
    # PDF space (y up, origin at the box corner) -> y down from the top -> turned clockwise by the page rotation
    flip = np.array([[1, 0, 0], [0, -1, 0], [-left, top, 1.0]])
    turn = {0: np.eye(3),
            90: np.array([[0, 1, 0], [-1, 0, 0], [h, 0, 1.0]]),
            180: np.array([[-1, 0, 0], [0, -1, 0], [w, h, 1.0]]),
            270: np.array([[0, -1, 0], [1, 0, 0], [0, w, 1.0]])}.get(rot, np.eye(3))
    out = {'strokes': [], 'images': 0}
    _walk(raw, page, raw.FPDFPage_CountObjects, raw.FPDFPage_GetObject, flip @ turn, out)
    strokes = join_segments([s[:, :2].astype(float) for s in out['strokes']])
    return strokes, out['images']


def _with_annotations(raw, doc, p):
    """Page p with its visible annotations flattened into the page content, in memory only."""
    page = _page(doc, p)
    if not raw.FPDFPage_GetAnnotCount(page):
        return page
    done = raw.FPDFPage_Flatten(page, raw.FLAT_NORMALDISPLAY)
    page.close()                        # PDFium shows the flattened content only after the page is loaded again
    if done == raw.FLATTEN_FAIL:
        raise PdfReadError('its annotations could not be read', p)
    return _page(doc, p)


def read_pages(pdf, pages):
    """{page number (1-based): (strokes, has_image)} for the given pages. Raises PdfReadError."""
    result = {}
    pages = list(pages)
    with open_pdf(pdf, pages[0] if pages else 1) as doc:
        for p in pages:
            page = _with_annotations(_pdfium().raw, doc, p)
            try:
                strokes, images = page_strokes(page)
            finally:
                page.close()
            result[p] = (strokes, images > 0)
    return result


def render_gray(pdf, page, dpi):
    """One page as a grey Pillow image at the given resolution (the PDF page box, white paper)."""
    pdfium = _pdfium()
    raw = pdfium.raw
    with open_pdf(pdf, page) as doc:
        pg = _page(doc, page)
        try:
            # size in whole pixels, rounded up like pdftoppm did, but not for a page that is a whole number of pixels
            # (595.2 pt at 150 dpi is 1240 px; pypdfium2's own render() makes it 1241 because PDFium keeps sizes as 32-bit floats)
            w, h = math.ceil(pg.get_width() * dpi / 72.0 - 1e-3), math.ceil(pg.get_height() * dpi / 72.0 - 1e-3)
            bitmap = pdfium.PdfBitmap.new_native(max(w, 1), max(h, 1), raw.FPDFBitmap_Gray)
            bitmap.fill_rect((255, 255, 255, 255), 0, 0, bitmap.width, bitmap.height)
            raw.FPDF_RenderPageBitmap(bitmap, pg, 0, 0, bitmap.width, bitmap.height, 0, raw.FPDF_GRAYSCALE | raw.FPDF_ANNOT)
            return bitmap.to_pil().convert('L')
        finally:
            pg.close()


def write_svg(strokes, fn, width, height):
    """Write strokes (pt, y down) as an SVG page that svg_strokes.load reads back (a profile's samples/ folder keeps these)."""
    paths = []
    for s in strokes:
        d = 'M' + ' L'.join(f'{x:.3f} {y:.3f}' for x, y in s)
        paths.append(f'<path fill="none" stroke="#000000" stroke-width="1" transform="matrix(1,0,0,1,0,0)" d="{d}"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.2f}pt" height="{height:.2f}pt" '
           f'viewBox="0 0 {width:.2f} {height:.2f}">\n' + '\n'.join(paths) + '\n</svg>\n')
    with open(fn, 'w', encoding='utf-8') as f:
        f.write(svg)


def page_size(pdf, page):
    """(width, height) in pt of a page as displayed."""
    with open_pdf(pdf, page) as doc:
        pg = _page(doc, page)
        try:
            return pg.get_size()
        finally:
            pg.close()
