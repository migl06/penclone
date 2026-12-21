"""Score letter cuts on synthetic writers and compare them with the stored baseline (issue #126).

    python tests/quality/score_cuts.py                 fail when a score is lower than baseline.json by more than TOLERANCE
    python tests/quality/score_cuts.py --write         store the scores as the new baseline (only in a pull request of its own)
    python tests/quality/score_cuts.py --self-test     prove that broken cuts are noticed

For every writer and method: `found` = characters that were cut / characters written, `correct` = correct cuts / cuts.
A cut is correct if it shares at least MIN_SHARE of its ink with the ink of the character it claims to be and holds no stray
stroke. Methods: `strict` (no templates), `aligned` (with templates, before the gate), `gate` (cuts the agreement gate keeps).
All of them come from build_glyphs_v2.sheet_occurrences, the function a real build uses, so every step of it is scored.
Synthetic writing is not real handwriting: the scores catch a loss of quality, they say nothing about how human a page looks.
"""
import argparse
import contextlib
import io
import json
import os
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', '..', 'pipeline'))
import segment_v2                              # noqa: E402
from build_glyphs_v2 import sheet_occurrences  # noqa: E402
from make_sheet import build as sheet_build    # noqa: E402
from writers import STRAY, STYLES, Writer      # noqa: E402

BASELINE = os.path.join(HERE, 'baseline.json')
MIN_SHARE = 0.9                # intersection over union of the ink points (assumption)
TOLERANCE = 0.005              # allowed drop, for rounding differences between numpy versions (assumption)
CASES = [(style, 'de') for style in STYLES] + [('tight', 'en')]


def score(occ, owner, written):
    """written: {(line, word, index): (character, number of points)}"""
    correct = 0
    for o in occ:
        key = (*o['word'], o['ci'])
        points = {tuple(p) for s in o['strokes'] for p in np.asarray(s)}
        owners = [owner[p] for p in points]
        mine = owners.count(key)
        good = mine / (len(points) + written[key][1] - mine) >= MIN_SHARE
        correct += good and STRAY not in owners and o['char'] == written[key][0]
    return {'found': round(len(occ) / len(written), 4), 'correct': round(correct / len(occ), 4) if occ else 0.0}


def run(case, strict_only=False):
    style, lang = case
    with open(os.path.join(HERE, 'lines.json'), encoding='utf-8') as f:
        lines = json.load(f)[lang]
    _, manifest = sheet_build(lines, lang=lang)
    pages, owner = Writer(style).write(manifest)
    count = {}
    for key in owner.values():
        count[key] = count.get(key, 0) + 1
    written = {(li, wi, ci): (ch, count[li, wi, ci]) for li, ln in enumerate(manifest['lines'])
               for wi, word in enumerate(ln['text'].split()) for ci, ch in enumerate(word)}
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        sheet, library = os.path.join(tmp, 'sheet.json'), os.path.join(tmp, 'templates.json')
        with open(sheet, 'w', encoding='utf-8') as f:          # the tablet capture format keeps every coordinate exactly
            json.dump({'format': 'penclone-capture', 'pages': {p: [s.tolist() for s in st] for p, st in pages.items()}}, f)
        found = {'strict': sheet_occurrences(sheet, manifest)[0]}
        if not strict_only:
            with open(library, 'w', encoding='utf-8') as f:
                json.dump(Writer(style, seed_offset=1).templates({c for t in lines for c in t if c != ' '}), f)
            kept, stats = sheet_occurrences(sheet, manifest, library)
            found.update(aligned=kept + stats['gate_rejected'], gate=kept)
    return f'{style}-{lang}', {k: score(v, owner, written) for k, v in found.items()}


def losses(now, before):
    """Scores that are missing or lower than the baseline."""
    out = []
    for case, methods in before.items():
        for method, values in methods.items():
            for name, old in values.items():
                new = now.get(case, {}).get(method, {}).get(name)
                if new is None or new < old - TOLERANCE:
                    out.append(f'{case} {method} {name}: {old} -> {new}')
    return out


def self_test():
    """Cuts that take one stroke from the next letter must lower the scores below the baseline."""
    original = segment_v2.merge_to

    def broken(strokes, clusters, n, *a, **k):
        cl = original(strokes, clusters, n, *a, **k)
        if cl and len(cl) > 2 and len(cl[1]) > 1:
            cl[0], cl[1] = cl[0] + cl[1][:1], cl[1][1:]
        return cl
    segment_v2.merge_to = broken
    try:
        name, result = run(('clear', 'de'), strict_only=True)
    finally:
        segment_v2.merge_to = original
    with open(BASELINE, encoding='utf-8') as f:
        found = losses({name: result}, {name: {'strict': json.load(f)[name]['strict']}})
    assert any('strict correct' in x for x in found), ('broken cuts were not noticed', result)
    print('self-test: broken cuts are noticed:', '; '.join(found))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--self-test', action='store_true')
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    with ProcessPoolExecutor(max_workers=min(4, os.cpu_count() or 1)) as pool:
        now = dict(pool.map(run, CASES))
    for case, methods in now.items():
        print(f'{case:11s}', '  '.join(f'{m}: found {v["found"]:.1%} correct {v["correct"]:.1%}' for m, v in methods.items()))
    if a.write:
        with open(BASELINE, 'w', encoding='utf-8') as f:
            json.dump(now, f, indent=1)
            f.write('\n')
        return
    with open(BASELINE, encoding='utf-8') as f:
        before = json.load(f)
    bad = losses(now, before)
    if bad:
        sys.exit('letter cuts got worse on the synthetic test set:\n  ' + '\n  '.join(bad))
    if losses(before, now):
        print('some scores are better than the baseline: raise baseline.json in a pull request of its own')


if __name__ == '__main__':
    main()
