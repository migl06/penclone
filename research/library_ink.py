"""Does every letter of a finished library hold the ink that was written for it (#173)?

    python3 research/library_ink.py [--writers UJI_W10,...] [--lang de,en] [--data ujipenchars2.zip] [--detail] [--out FILE]

Writers of the public UJI Pen Characters data set (tools/uji_writer.py) fill the German and the English sample sheet. The sheets go through
`penclone import`, and every variant of the library that renders by default is traced back to the pen strokes on the sheet, whose owners are known:

  missing   a pen stroke of the character is not in the variant, or more than MAX_SHARE of the character's ink is not
  foreign   the variant holds a pen stroke of another character, or more than MAX_SHARE of its ink belongs to others
  empty     a character of the sheet that has no variant at all

A stroke is in a variant if at least half of its points are. A pen touch, shorter than TOUCH_XH x-heights in a letter without dots, is
not counted when it is missing: some samples of the data set hold one, and the build removes it on purpose. The writers were fixed before the first run: every tenth of the 60, so that nobody
picks them by their result. About two minutes with 3 processes. Needs tests/quality/requirements.txt and Node.js. Without --data the data set
is downloaded to ~/.cache/penclone-demo. PENCLONE_HOME points to a temporary folder; profiles of the person who runs this are not touched.
"""
import argparse
import contextlib
import glob
import io
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from unittest import mock

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path[:0] = [os.path.join(ROOT, d) for d in ('tools', 'tests/quality', 'pipeline')]
import numpy as np                                                 # noqa: E402
import uji_writer                                                  # noqa: E402
import build_glyphs_v2                                             # noqa: E402
from build_glyphs_v2 import normalise, pack                        # noqa: E402
from cut_checks import has_dots                                    # noqa: E402
from writers import XH_PT                                          # noqa: E402

WRITERS = ['UJI_W10', 'UPV_W20', 'UPV_W30', 'UPV_W40', 'UPV_W50', 'UPV_W60']
MAX_SHARE = 0.1                # assumption, as MIN_SHARE in tests/quality/score_cuts.py; the bar of a G is less than this, hence the strokes
TOUCH_XH = 0.15                # assumption
JOBS = 3


def penclone(home, *args):
    env = {**os.environ, 'PENCLONE_HOME': home, 'PYTHON': sys.executable}
    r = subprocess.run(['node', os.path.join(ROOT, 'bin', 'penclone.js'), *args], env=env, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f'penclone {" ".join(args)}\n{r.stdout}{r.stderr}')


def compare(points, key, strokes_of, owner, touches=()):
    """(missing, foreign) of one variant. points: its ink as a set of points; key: the character it claims to be; strokes_of: {character: its
    pen strokes as sets of points}; owner: {point: character}. missing: indices of its own strokes that are not there; foreign: characters whose
    strokes are. A share of ink without a whole stroke is given as index or character None. touches: indices of own strokes that may be missing."""
    own = strokes_of[key]
    ink = set().union(*own)
    missing = [i for i, s in enumerate(own) if 2 * len(s & points) < len(s) and i not in touches]
    if not missing and len(ink - points) > MAX_SHARE * len(ink):
        missing = [None]
    others = {owner[p] for p in points if owner.get(p) not in (key, None)}
    foreign = sorted(k for k in others if any(2 * len(s & points) >= len(s) for s in strokes_of[k]))
    if not foreign and len(points - ink) > MAX_SHARE * len(points):
        foreign = [None]
    return missing, foreign


def trace(library, cuts):
    """{character: [cut of every variant]}; cuts: [(cuts, characters that come from them)]. A variant is a cut in em, thinned out
    and rounded, so the cuts are packed in the same way and compared."""
    at = {}
    for occ, chars in cuts:
        for o, n in zip(occ, normalise(occ)[0]):
            if o['char'] in chars:
                at.setdefault((o['char'], json.dumps(pack(n['strokes'], narrow=1.0)['s'])), o)
    return {ch: [at[ch, json.dumps(v['s'])] for v in vs] for ch, vs in library.items()}


def build(home):
    """The step of `penclone profile build` that cuts the letters (profiles.build_v2), in this process: (library, letters without templates, stats
    with the letters of the combined library). Cutting twice, once for the library and once to learn where its letters come from, takes twice as long."""
    source, = glob.glob(os.path.join(home, 'profiles', 'w', 'samples', '*'))
    written, = glob.glob(os.path.join(source, 'written.*'))
    out, seen, cut = os.path.join(home, 'combined.json'), [], build_glyphs_v2.sheet_occurrences

    def keep(*args, **options):
        seen.append(cut(*args, **options))
        return seen[-1]
    argv = ['build_glyphs_v2.py', '--pdf', written, '--manifest', os.path.join(source, 'sheet.json'), '--out', os.path.join(home, 'v2.json'), '--combined-out', out]
    quick = {'sheet_occurrences': keep, 'letter_spacing': lambda *a, **k: None, 'pair_clearances': lambda *a: {}}      # spacing changes no letter
    with mock.patch.multiple(build_glyphs_v2, **quick), mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
        build_glyphs_v2.main()
    with open(out, encoding='utf-8') as f:
        return json.load(f), *seen[0]


def run(job):
    """Counts and faults of one writer on one sheet."""
    writer, lang, data = job
    if data:
        uji_writer.CACHE = data
    with tempfile.TemporaryDirectory() as tmp:
        sheet, written = os.path.join(tmp, 'sheet'), os.path.join(tmp, 'written.json')
        penclone(tmp, 'profile', 'create', 'w', '--lang', lang)
        penclone(tmp, 'sample-sheet', '--lang', lang, '--out', sheet + '.pdf')
        with open(sheet + '.json', encoding='utf-8') as f:
            manifest = json.load(f)
        pages, owner = uji_writer.UjiWriter(writer).write(manifest)
        with open(written, 'w', encoding='utf-8') as f:  # the tablet capture format keeps every coordinate exactly
            json.dump({'format': 'penclone-capture', 'pages': {p: [s.tolist() for s in st] for p, st in pages.items()}}, f)
        penclone(tmp, 'import', 'w', written, '--manifest', sheet + '.json', '--no-build')
        library, occ, stats = build(tmp)
    strokes_of, length = {}, {}
    for st in pages.values():
        for s in st:
            line = [tuple(p) for p in s.tolist()]
            s = set(line)
            strokes_of.setdefault(owner[next(iter(s))], []).append(s)
            length.setdefault(owner[next(iter(s))], []).append(sum(map(math.dist, line[1:], line[:-1])))
    words = [ln['text'].split() for ln in manifest['lines']]
    char = lambda k: words[k[0]][k[1]][k[2]]
    count = Counter(c for ln in words for w in ln for c in w)
    faults, variants = [], {}
    own = {o['char'] for o in stats['combined'][0]}
    for ch, cuts in trace(library, [(stats['combined'][0], own), (occ, set(library) - own)]).items():      # what the combined library lacks comes from the first one
        variants[ch] = len(cuts)
        for o in cuts:
            key = (*o['word'], o['ci'])
            touches = () if has_dots(ch) else [i for i, n in enumerate(length[key]) if n < TOUCH_XH * XH_PT]
            missing, foreign = compare({tuple(p) for s in o['strokes'] for p in np.asarray(s).tolist()}, key, strokes_of, owner, touches)
            if missing or foreign:
                faults.append({'writer': writer, 'lang': lang, 'char': ch, 'word': words[key[0]][key[1]], 'at': key[2],
                               'missing': [f'{"part" if i is None else i + 1}/{len(strokes_of[key])}' for i in missing],
                               'foreign': ['part' if k is None else char(k) for k in foreign]})
    return {'writer': writer, 'lang': lang, 'written': dict(count), 'variants': variants, 'faults': faults}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--writers', default=','.join(WRITERS))
    ap.add_argument('--lang', default='de,en')
    ap.add_argument('--data', help='ujipenchars2.zip, if it is not in ~/.cache/penclone-demo')
    ap.add_argument('--detail', action='store_true', help='print every faulty variant')
    ap.add_argument('--out', help='write the results as JSON')
    a = ap.parse_args()
    data = a.data and os.path.abspath(a.data)
    names = a.writers.split(',')
    if data:
        uji_writer.CACHE = data
    uji_writer.load(names[0])                            # download once, before the processes start
    with ProcessPoolExecutor(JOBS) as pool:
        results = list(pool.map(run, [(w, lang, data) for w in names for lang in a.lang.split(',')]))
    if a.out:
        with open(a.out, 'w', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=1)
    print('writer   sheet  variants  missing  foreign  faulty  empty characters')
    for r in results:
        F, n = r['faults'], sum(r['variants'].values())
        print(f'{r["writer"]:8s} {r["lang"]:5s} {n:9d} {sum(bool(f["missing"]) for f in F):8d} {sum(bool(f["foreign"]) for f in F):8d} {len(F) / n:7.1%}  '
              + ' '.join(sorted(set(r['written']) - set(r['variants']))))
    total, by = Counter(), {}
    for r in results:
        total.update(r['variants'])
        for f in r['faults']:
            by.setdefault(f['char'], []).append(f)
    print('\nchar  faulty / variants  missing  foreign  writers')
    for ch, F in sorted(by.items(), key=lambda t: -len(t[1])):
        print(f'{ch:4s} {len(F):7d} / {total[ch]:<8d} {sum(bool(f["missing"]) for f in F):8d} {sum(bool(f["foreign"]) for f in F):8d}  '
              + ', '.join(f'{w} {n}' for w, n in Counter(f['writer'] for f in F).items()))
    print(f'{len(set(total) - set(by))} other characters: 0 / {sum(n for ch, n in total.items() if ch not in by)}')
    if a.detail:
        for ch, F in sorted(by.items(), key=lambda t: -len(t[1])):
            for f in F:
                print(f'{ch}  {f["writer"]} {f["lang"]}  {f["word"]} [{f["at"]}]  missing {" ".join(f["missing"]) or "-"}  foreign {" ".join(f["foreign"]) or "-"}')


if __name__ == '__main__':
    main()
