"""review: cuts marked as wrong are left out of the glyph variants, the review file round-trips, the tiles are valid SVG.
Synthetic handwriting only (no real handwriting in the repository).

Run: python tests/test_review.py   (or pytest tests/test_review.py)"""
import json
import os
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from test_sheet_v2 import write  # noqa: E402
from make_sheet import build as sheet_build  # noqa: E402
from sentences_de import select  # noqa: E402
from segment_v2 import segment  # noqa: E402
import build_glyphs_v2 as B  # noqa: E402
import review as R  # noqa: E402


def synthetic():
    sentences, _, _ = select(lines=12)
    _, man = sheet_build(sentences)
    occ, _ = segment(write(man), man)
    return occ


def test_keys_are_unique_and_named_by_line_word_position():
    occ = synthetic()
    keys = [B.occ_key(o) for o in occ]
    assert len(keys) == len(set(keys)) and all(k.count(':') == 2 for k in keys)


def test_rejected_cut_is_not_a_variant():
    occ = synthetic()
    es = [o for o in occ if o['char'] == 'e']
    assert len(es) > 3
    glyphs, rep = B.build(occ, max_variants=None)
    gl2, rep2 = B.build(occ, max_variants=None, rejected={B.occ_key(es[0]), B.occ_key(es[1])})
    # the count of cuts that entered the build is exact; the variants after the outlier filter may differ by one, because the
    # median of the outlier check moves when two cuts are gone
    assert rep2['chars']['e']['found'] == rep['chars']['e']['found'] - 2
    assert rep2['chars']['e']['rejected'] == 2 and 'rejected' not in rep['chars']['e']
    assert len(gl2['e']) <= len(glyphs['e'])
    # other characters are untouched
    assert len(gl2['n']) == len(glyphs['n'])


def test_all_cuts_of_a_character_rejected_removes_the_character():
    occ = synthetic()
    gone = {B.occ_key(o) for o in occ if o['char'] == 'z'}
    assert gone
    glyphs, _ = B.build(occ, max_variants=None, rejected=gone)
    assert 'z' not in glyphs          # the renderer then falls back to the sheet-v1 letters


def test_tiles_are_valid_svg_with_one_highlighted_letter():
    occ = synthetic()
    _, sc, xh_pt = B.normalise(occ)
    fits = B.line_baselines(occ)
    by_word = {}
    for o in occ:
        by_word.setdefault(o['word'], []).append(o)
    for o in occ[:60]:
        svg = R.tile_svg(o, by_word[o['word']], fits, xh_pt)
        root = ET.fromstring(svg)
        paths = [e for e in root.iter() if e.tag.endswith('path')]
        assert sum(e.get('class') == 'hit' for e in paths) == 1
        assert sum(e.get('class') == 'ctx' for e in paths) <= 2 * R.CONTEXT


def test_review_file_round_trip_and_validation():
    data = {'limit': 0.9, 'lines': 5}
    with tempfile.TemporaryDirectory() as d:
        fn = os.path.join(d, 'review.json')
        assert B.load_review(fn) is None
        R.save_state(fn, data, {'rejected': ['1:2:3', '0:0:0', '1:2:3', 7, 'x' * 40], 'checked': ['a', 'bb', 5]})
        r = B.load_review(fn)
        assert r['rejected'] == {'0:0:0', '1:2:3'} and r['limit'] == 0.9 and r['lines'] == 5
        assert json.load(open(fn))['checked'] == ['a']
        json.dump({'format': 'something else'}, open(fn, 'w'))
        try:
            B.load_review(fn)
            raise AssertionError('a foreign file must be refused')
        except ValueError:
            pass


if __name__ == '__main__':
    for name, f in sorted(globals().items()):
        if name.startswith('test_'):
            f()
            print('ok', name)
