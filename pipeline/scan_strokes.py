"""Recover approximate centre-line strokes from a scanned penclone sample sheet."""
import numpy as np
from scipy.ndimage import binary_opening

from scan_paper import DARK, analyse, ink, load


def thin(mask):
    """Zhang-Suen thinning: reduce binary ink to a one-pixel centre line."""
    work = np.pad(np.asarray(mask, dtype=bool), 1)
    while True:
        changed = False
        for phase in (0, 1):
            p = [
                work[:-2, 1:-1], work[:-2, 2:], work[1:-1, 2:], work[2:, 2:],
                work[2:, 1:-1], work[2:, :-2], work[1:-1, :-2], work[:-2, :-2],
            ]
            count = np.stack(p).sum(axis=0)
            transitions = np.stack([(~p[i]) & p[(i + 1) % 8] for i in range(8)]).sum(axis=0)
            if phase == 0:
                corners = (~(p[0] & p[2] & p[4])) & (~(p[2] & p[4] & p[6]))
            else:
                corners = (~(p[0] & p[2] & p[6])) & (~(p[0] & p[4] & p[6]))
            remove = work[1:-1, 1:-1] & (count >= 2) & (count <= 6) & (transitions == 1) & corners
            if remove.any():
                work[1:-1, 1:-1][remove] = False
                changed = True
        if not changed:
            return work[1:-1, 1:-1]


def paths(skeleton):
    """Trace the skeleton graph into polylines, splitting at endpoints and junctions."""
    points = set(zip(*np.nonzero(skeleton)))
    adjacency = {}
    for y, x in points:
        near = []
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if not (dy or dx):
                    continue
                q = (y + dy, x + dx)
                if q not in points:
                    continue
                if dy and dx and ((y + dy, x) in points or (y, x + dx) in points):
                    continue
                near.append(q)
        adjacency[(y, x)] = sorted(near)

    def edge(a, b):
        return (a, b) if a < b else (b, a)

    nodes = {p for p in points if len(adjacency[p]) != 2}
    visited, out = set(), []

    def trace(start, first):
        line, previous, current = [start], start, first
        visited.add(edge(previous, current))
        while True:
            line.append(current)
            if current in nodes:
                break
            next_points = [p for p in adjacency[current] if p != previous]
            if not next_points:
                break
            following = next_points[0]
            if edge(current, following) in visited:
                break
            visited.add(edge(current, following))
            previous, current = current, following
        if len(line) > 1:
            out.append(line)

    for start in sorted(nodes):
        for first in adjacency[start]:
            if edge(start, first) not in visited:
                trace(start, first)

    for start in sorted(points):
        for first in adjacency[start]:
            if edge(start, first) not in visited:
                trace(start, first)
    return out


def _page_strokes(path, page, lines, manifest):
    width_pt = (manifest.get('page_pt') or [595.28, 841.89])[0]
    width_mm = width_pt * 25.4 / 72
    image, ppmm = load(path, page=page, width_mm=width_mm)
    _, image = analyse(image, ppmm)
    px_per_pt = ppmm * 25.4 / 72
    mask = ink(image) > DARK

    row_h = manifest['row_height_pt']
    for line in lines:
        x0 = max(0, round(line['x0'] * px_per_pt))
        x1 = min(mask.shape[1], round(line['x1'] * px_per_pt))
        centre = round(line['baseline'] * px_per_pt)
        radius = max(1, round(0.25 * row_h * px_per_pt))
        y0, y1 = max(0, centre - radius), min(mask.shape[0], centre + radius + 1)
        if x1 > x0 and y1 > y0:
            row_density = mask[y0:y1, x0:x1].mean(axis=1)
            if row_density.max(initial=0) >= 0.15:
                rule_y = int(np.argmax(row_density)) + y0
                mask[max(0, rule_y - 3):min(mask.shape[0], rule_y + 4), x0:x1] = False

    rule_width = max(3, round(60 * px_per_pt))
    rules = binary_opening(mask, structure=np.ones((1, rule_width), dtype=bool))
    mask &= ~rules

    result = []
    for line in lines:
        x0 = max(0, round(line['x0'] * px_per_pt))
        x1 = min(mask.shape[1], round(line['x1'] * px_per_pt))
        y0 = max(0, round(line['top'] * px_per_pt))
        y1 = min(mask.shape[0], round((line['baseline'] + 0.4 * row_h) * px_per_pt))
        if x1 <= x0 or y1 <= y0:
            continue
        skeleton = thin(mask[y0:y1, x0:x1])
        for path_points in paths(skeleton):
            if len(path_points) < 2:
                continue
            result.append(np.array([[(x + x0) / px_per_pt, (y + y0) / px_per_pt]
                                    for y, x in path_points], dtype=float))
    return result


def pages_from_scan(path, manifest, n_pages=None):
    """Read raster images or PDFs as strokes, using known sample-sheet text and line positions."""
    if not manifest or not manifest.get('lines'):
        raise ValueError('a sample-sheet manifest is required to read scanned handwriting')
    n_pages = n_pages or max(line['page'] for line in manifest['lines'])
    if not path.lower().endswith('.pdf') and n_pages > 1:
        raise ValueError('a raster image can contain only one page; use a PDF for multi-page samples')
    pages = {}
    for page in range(1, n_pages + 1):
        lines = [line for line in manifest['lines'] if line['page'] == page]
        pages[page] = _page_strokes(path, page, lines, manifest) if lines else []
    if not any(pages.values()):
        raise ValueError('no handwriting found in the sample rows; check the scan and its manifest')
    return pages
