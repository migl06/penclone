"""Two styles of one writer (#95): planted differences are found, and one hand on two sheets is not called two styles.

Run: python tests/test_style_difference.py
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path[:0] = [HERE, os.path.join(ROOT, 'research'), os.path.join(ROOT, 'pipeline')]
import style_difference as S  # noqa: E402
import test_sheet_v2 as writer  # noqa: E402
from make_sheet import build as sheet_build  # noqa: E402
from sentences_de import select  # noqa: E402

LETTERS = 'enirsatdhulcgm'


def source(seed, lines=16, lean=0.0, wide=1.0, joins=0.1, only='', session=0.0):
    """Letters of one source: every letter with its own size, varying by 8 %, and lines that vary as well.
    only: the change of width holds for these letters; session: a small slant of the whole source, below the ordinary spread."""
    rng, out = np.random.default_rng(seed), []
    for li in range(lines):
        tilt = rng.normal(0, 1)
        for c in rng.choice(list(LETTERS), 30):
            i = LETTERS.index(c)
            k = wide if not only or c in only else 1.0
            out.append((li, str(c), [(1 + 0.05 * i) * rng.normal(1, 0.08), (0.6 + 0.03 * i) * k * rng.normal(1, 0.08),
                                     8 + tilt + lean + session + rng.normal(0, 4), float(rng.random() < joins)]))
    return out


def rule():
    calm = [S.compare(source(2 * s), source(2 * s + 1)) for s in range(20)]
    assert all(r['verdict'] == 'pool' for r in calm), [r['verdict'] for r in calm]
    assert S.compare(source(1), source(2, session=1.2))['verdict'] == 'pool', 'a shift far below the ordinary spread is no style'
    for change, measure in (({'lean': 8}, 'slant'), ({'wide': 1.2}, 'width'), ({'joins': 0.6}, 'join'), ({'wide': 1.3, 'only': 'enir'}, 'width')):
        r = S.compare(source(1), source(2, **change))
        found = [m for m, x in r['measures'].items() if x['separate']]
        assert r['verdict'] == 'separate' and found == [measure], (change, found)
    lean = S.compare(source(1), source(2, lean=8))
    assert lean == S.compare(source(1), source(2, lean=8)), 'deterministic'
    assert abs(lean['measures']['slant']['shift'] - 2) < 0.4 and lean['measures']['slant']['spread'] > 1.2, lean['measures']['slant']
    a, b = source(3), source(4)
    drifting = [[(li, c, [h, w, s + li, j]) for li, c, (h, w, s, j) in x] for x in (a, S.plant(b, 2, lambda v: v + 3))]
    r = S.compare(*drifting)['measures']['slant']
    assert max(r['inside']) > r['apart'] and not r['separate'], 'a source that varies as much in itself is no other style'
    assert S.compare(source(1, lines=5), source(2, lean=20))['verdict'] == 'too little'
    assert 'by_char' not in json.dumps(S.aggregate(lean))
    print('style rule: 20 pairs of one hand pooled, planted slant, width and joins separated - OK')


def written(manifest, seed, lean, size):
    """The synthetic writer on one sheet, leaning by `lean` degrees; every letter varies a little."""
    rng, pages = np.random.default_rng(seed), {}
    writer.rng = np.random.default_rng(seed)
    for ln in manifest['lines']:
        x, base = ln['x0'] + 4, ln['baseline'] - 2
        for word in ln['text'].split():
            for ch in word:
                strokes, w = writer.glyph(ch, x, base)
                k, t = size * (1 + rng.normal(0, 0.05)), np.tan(np.radians(lean + rng.normal(0, 2)))
                for s in strokes:
                    up = (base - s[:, 1]) * size
                    pages.setdefault(ln['page'], []).append(np.column_stack([x + (s[:, 0] - x) * k + up * t, base - up]))
                x += w * k + 3
            x += 9
    return pages


def from_profile():
    """The whole way: a profile with two written sources -> letter cuts -> verdict; only aggregates are written."""
    with tempfile.TemporaryDirectory() as tmp:
        texts = select(lines=34)[0]
        def profile(name, *sheets):
            d = os.path.join(tmp, name)
            entries = []
            for i, (lines, seed, lean, size) in enumerate(sheets):
                man = sheet_build(lines)[1]
                sid = f'sample-v2-{i + 1}'
                os.makedirs(os.path.join(d, 'samples', sid))
                with open(os.path.join(d, 'samples', sid, 'sheet.json'), 'w', encoding='utf-8') as f:
                    json.dump(man, f)
                with open(os.path.join(d, 'samples', sid, 'written.json'), 'w', encoding='utf-8') as f:
                    json.dump({'format': 'penclone-capture', 'pages': {p: [s.tolist() for s in st] for p, st in written(man, seed, lean, size).items()}}, f)
                entries.append({'id': sid, 'sheet': 'sample-v2', 'file': 'written.json'})
            with open(os.path.join(d, 'profile.json'), 'w', encoding='utf-8') as f:
                json.dump({'name': name, 'sources': entries}, f)
            return d

        def run(*args, expect=0):
            r = subprocess.run([sys.executable, os.path.join(ROOT, 'research', 'style_difference.py'), *args], capture_output=True,
                               text=True, encoding='utf-8', env={**os.environ, 'PYTHONUTF8': '1'})
            assert r.returncode == expect, (r.returncode, r.stdout, r.stderr)
            return r.stdout + r.stderr
        out = os.path.join(tmp, 'out.json')
        same = profile('same', (texts[:17], 1, 0, 1.0), (texts[17:], 2, 0, 1.15))          # only bigger: a build evens that out
        assert ': POOL' in run(same)
        two = profile('two', (texts[:17], 1, 0, 1.0), (texts[17:], 2, 10, 1.0))
        assert ': SEPARATE' in run(two, '--out', out)
        with open(out, encoding='utf-8') as f:
            pair, = json.load(f)['pairs'].values()
        assert pair['measures']['slant']['separate'] and not pair['measures']['height']['separate'] and 'by_char' not in pair['measures']['slant']
        assert 'nothing to compare' in run(profile('one', (texts[:17], 1, 0, 1.0)), expect=1)
    print('style comparison of a profile: bigger writing pooled, leaning writing separate - OK')


if __name__ == '__main__':
    rule()
    from_profile()
