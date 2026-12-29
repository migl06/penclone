"""Round trip without any personal data: make_sheet manifest -> synthetic handwriting -> segment -> build.

Run: python tests/test_sheet_v2.py
The synthetic writer draws every character as a box-like shape of known height (x-height letters, ascenders, descenders,
capitals) with a small random wobble, so the expected proportions are known and can be checked.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
from collections import Counter

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
from make_sheet import build as sheet_build, pdf_bytes, char_lines
from sentences_de import select
import guided_sheet
import sentences_en
from segment_v2 import segment
from build_glyphs_v2 import build as build_glyphs, cut_letters, letter_spacing, merge_sheets, sheet_occurrences
from measure_layout import capture_motion, gap_types, token_kind, vertical_types

XH = 9.0            # pt, x-height of the synthetic writer
ASC, CAP, DESC = 1.7 * XH, 1.55 * XH, 0.6 * XH
rng = np.random.default_rng(1)


def glyph(ch, x, base):
    """Strokes (pt, y down) of one synthetic character starting at x."""
    w = 0.5 * XH
    jit = lambda: rng.normal(0, 0.12)
    if ch in 'bdfhklt':
        top = ASC
    elif ch.isupper() or ch.isdigit() or ch in 'ÄÖÜ':
        top = CAP
    else:
        top = XH
    bot = -DESC if ch in 'gjpqyß' else 0
    S = [np.array([[x + jit(), base - top + jit()], [x + w * 0.5, base - top * 0.5], [x + w + jit(), base - bot + jit()]])]
    if ch in 'äöüÄÖÜ':
        S.append(np.array([[x + w * 0.2, base - top - 5], [x + w * 0.22, base - top - 4.5]]))
        S.append(np.array([[x + w * 0.7, base - top - 5], [x + w * 0.72, base - top - 4.5]]))
    if ch in 'ij':
        S.append(np.array([[x + w * 0.45, base - top - 5], [x + w * 0.47, base - top - 4.5]]))
    return S, w


def write(manifest):
    pages = {}
    for ln in manifest['lines']:
        x, base = ln['x0'] + 4, ln['baseline'] - 2.0 + rng.normal(0, 0.3)
        for word in ln['text'].split():
            for ch in word:
                S, w = glyph(ch, x, base)
                pages.setdefault(ln['page'], []).extend(S)
                x += w + 1.8
            x += 8
        assert x < ln['x1'] + 60, ('line too long for the synthetic writer', ln['text'])
    return pages


def main():
    sentences, have, need = select()
    pages, man = sheet_build(sentences)
    assert pdf_bytes(pages).startswith(b'%PDF-1.4') and len(man['lines']) == len(sentences)
    occ, stats = segment(write(man), man)
    ratio = stats['words_ok'] / stats['words']
    print('words matched', stats['words_ok'], '/', stats['words'], f'({ratio:.0%}); characters', stats['chars'])
    assert ratio > 0.9, stats['skipped'][:5]
    glyphs, rep = build_glyphs(occ)
    p = rep['proportions']
    print('capital/x-height %.2f (true %.2f), ascender/x-height %.2f (true %.2f)'
          % (p['capital_over_xheight'], CAP / XH, p['ascender_over_xheight'], ASC / XH))
    assert abs(p['capital_over_xheight'] - CAP / XH) < 0.15 and abs(p['ascender_over_xheight'] - ASC / XH) < 0.15
    assert 'e' in glyphs and 1 <= len(glyphs['e']) <= 8
    pos = {g['pos'] for g in glyphs['e']}
    assert pos <= {'initial', 'medial', 'final', 'single'}
    print('variants of e:', len(glyphs['e']), 'positions', sorted(pos), '- OK')
    combined_letters(man)
    guided_sheets()
    guided_sheets('en', '&')
    assert not set('äöüßÄÖÜ„“§€') & set(''.join(sentences_en.POOL + sentences_en.MORE) + guided_sheet.COMMON['en'])
    english_round_trip()
    chars_round_trip()
    pair_spacing_measurement()
    contextual_token_measurements()


def combined_letters(man):
    """The letters of the combined library (#65) come out alike with and without an alphabet sheet, and no character is lost."""
    pages = write(man)
    alphabet = {c: [{'s': [(s * 0.42 / XH).tolist() for s in glyph(c, 0, 0)[0]]} for _ in range(3)] for c in {c for ln in man['lines'] for c in ln['text']} - {' '}}
    with contextlib.redirect_stdout(io.StringIO()):
        gated, old = cut_letters(pages, man, alphabet, combined=True)
        strict, new = cut_letters(pages, man, combined=True)
        assert 'combined' not in cut_letters(pages, man, alphabet)[1] and 'combined' not in cut_letters(pages, man)[1]
    total = sum(len(ln['text'].replace(' ', '')) for ln in man['lines'])
    for kept, rejected in (old['combined'], new['combined']):
        assert len(kept) > 0.9 * total and len(kept) + len(rejected) <= total, (len(kept), len(rejected), total)
    assert len(old['combined'][0]) >= len(gated)
    same = {(o['word'], o['ci'], o['char']) for o in old['combined'][0]} & {(o['word'], o['ci'], o['char']) for o in new['combined'][0]}
    assert len(same) > 0.9 * len(old['combined'][0])
    print('combined library: %d letters with an alphabet sheet, %d without, %d in both, of %d - OK'
          % (len(old['combined'][0]), len(new['combined'][0]), len(same), total))


def guided_sheets(lang='de', rare='§'):
    """Guided sheets (#64): the first sheet plus guided ones give every common character enough variants after the gate."""
    G, mod = guided_sheet, guided_sheet.SETS[lang]
    common, frequent = G.COMMON[lang], G.FREQUENT[lang]
    assert all(len(t) <= 66 for t in mod.MORE) and not set(mod.MORE) & set(mod.POOL)
    first, sheets, written = mod.select()[0], [], []
    text, glyphs = first, {}
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        library, sheet = os.path.join(tmp, 'templates.json'), os.path.join(tmp, 'sheet.json')
        with open(library, 'w', encoding='utf-8') as f:            # a separate small library of the same writer, in em
            json.dump({c: [{'s': [(s * 0.42 / XH).tolist() for s in glyph(c, 0, 0)[0]]} for _ in range(3)] for c in common}, f)
        while text and len(sheets) < 6:
            man = sheet_build(text, lang=lang)[1]
            assert not sheets or man['minutes'] <= G.MINUTES, man['minutes']
            with open(sheet, 'w', encoding='utf-8') as f:
                json.dump({'format': 'penclone-capture', 'pages': {p: [s.tolist() for s in st] for p, st in write(man).items()}}, f)
            occ, stats = sheet_occurrences(sheet, man, library)
            sheets.append((occ, stats, man)); written += text
            occ, stats, _ = merge_sheets(sheets)
            glyphs = {c: len(v) for c, v in build_glyphs(occ, None, rejected=stats['gate_rejected'])[0].items()}
            if len(sheets) == 1:
                before = G.thin(Counter(glyphs), lang)
            text = G.choose(glyphs, (), written, lang) if G.thin(Counter(glyphs), lang) else []
            assert text == (G.choose(glyphs, (), written, lang) if text else []), 'the choice is deterministic'
    have = Counter(glyphs)
    assert before and not G.thin(have, lang), (before, {c: have[c] for c in G.thin(have, lang)})
    assert len(sheets) <= 3, 'two guided sheets are enough'
    for c in common:
        assert have[c] >= (6 if c in frequent else 3), (c, have[c])
    # more is asked of a character whose cuts are often rejected, and none of one that is nearly always rejected
    full = Counter({c: 50 for c in common})
    assert G.choose(full, (), first, lang) == []
    asked = lambda cuts, times: sum(t.count(rare) for t in G.choose({**full, rare: cuts}, (), [rare] * times, lang))
    assert asked(2, 2) < asked(2, 10) and asked(0, 12) == 0 and G.stuck(Counter({**full, rare: 0}), [rare] * 12, lang) == rare
    assert G.choose({}, (), (), lang), 'a profile without any cut gets a sheet'
    print('guided sheets (%s): %d after the first (%s min), thin characters %d -> 0 - OK'
          % (lang, len(sheets) - 1, ' + '.join(str(m['minutes']) for *_, m in sheets[1:]), len(before)))


def english_round_trip():
    """English sample sheet: the greedy selection meets every target, the manifest says 'en', and the synthetic round trip works."""
    sentences, have, need = sentences_en.select()
    assert not sentences_en.report(sentences, have, need), sentences_en.report(sentences, have, need)
    assert len(sentences) <= 48 and all(len(t) <= 66 for t in sentences)
    pages, man = sheet_build(sentences, lang='en')
    assert man['lang'] == 'en' and [l['text'] for l in man['lines']] == sentences
    occ, stats = segment(write(man), man)
    ratio = stats['words_ok'] / stats['words']
    assert ratio > 0.9, stats['skipped'][:5]
    glyphs, rep = build_glyphs(occ)
    for c in sentences_en.FREQ:
        assert len(glyphs[c]) >= 6, (c, len(glyphs[c]))          # up to 8 variants of the frequent letters
    for c in "'\".,:;!?-()/%$+=" + 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789':
        assert c in glyphs, c
    p = rep['proportions']
    assert abs(p['capital_over_xheight'] - CAP / XH) < 0.15 and abs(p['ascender_over_xheight'] - ASC / XH) < 0.15
    print('English sheet: %d sentences, words matched %d / %d (%.0f%%), every target met - OK' % (len(sentences), stats['words_ok'], stats['words'], 100 * ratio))


def chars_round_trip():
    """Character sheet: 'n§n n§n n§n' per line; the n give the x-height, the target character gets 3 variants."""
    lines = char_lines('§@∧')
    assert lines[2][1].startswith('n?n') and 'Logical And' in lines[2][1]
    pages, man = sheet_build(lines, 'missing', 'chars')
    assert man['sheet'] == 'chars' and [l['text'] for l in man['lines']] == ['n§n n§n n§n', 'n@n n@n n@n', 'n∧n n∧n n∧n']
    occ, stats = segment(write(man), man)
    assert stats['words_ok'] == 9, stats
    glyphs, rep = build_glyphs(occ)
    for c in '§@∧':
        assert len(glyphs[c]) == 3, (c, len(glyphs.get(c, [])))
        top = -min(p[1] for g in glyphs[c] for st in g['s'] for p in st)
        assert abs(top - 0.42) < 0.05, (c, top)       # synthetic symbols are x-height tall
    print('character sheet: 3 variants each for § @ ∧ at the right size - OK')


def pair_spacing_measurement():
    """Area measurements keep ordered pairs and sides only with multiple word contexts."""
    occ = []
    word_id = 0
    for left, right, gap, count in [('k', 'l', 0.03, 8), ('a', 'b', 0.2, 4)]:
        for _ in range(count):
            word = str(word_id)
            x = word_id * 2.0 * XH
            if left == 'k':
                prefix = chr(ord('c') + _)
                left_x = x + 0.03 * XH
                right_x = left_x + 0.2 * XH + gap * XH
                chars = [
                    (0, prefix, [np.array([[x, -XH], [x, 0.0]], float)]),
                    (1, left, [np.array([[left_x, -XH], [left_x + 0.2 * XH, 0.0]], float)]),
                    (2, right, [np.array([[right_x, -XH], [right_x, 0.0]], float)]),
                ]
            else:
                right_x = x + gap * XH
                chars = [
                    (0, left, [np.array([[x, -XH], [x, 0.0]], float)]),
                    (1, right, [np.array([[right_x, -XH], [right_x, 0.0]], float)]),
                ]
            for ci, ch, strokes in chars:
                occ.append({
                    'char': ch, 'line': 0, 'baseline': 0.0, 'word': word, 'ci': ci, 'strokes': strokes,
                })
            word_id += 1
    for i, prefix in enumerate('cdef'):
        word = f'sparse-{i}'
        x = word_id * 2.0 * XH
        occ.extend([
            {'char': prefix, 'line': 0, 'baseline': 0.0, 'word': word, 'ci': 0,
             'strokes': [np.array([[x, -XH], [x, 0.0]], float)]},
            {'char': 'm', 'line': 0, 'baseline': 0.0, 'word': word, 'ci': 1,
             'strokes': [np.array([[x + 0.1 * XH, -0.1 * XH], [x + 0.2 * XH, -0.1 * XH]], float)]},
            {'char': 'n', 'line': 0, 'baseline': 0.0, 'word': word, 'ci': 2,
             'strokes': [np.array([[x + 0.4 * XH, -0.1 * XH], [x + 0.5 * XH, -0.1 * XH]], float)]},
        ])
        word_id += 1
    spacing = letter_spacing(occ, sc=0.42 / XH, xh_em=0.42)
    assert spacing['area']['by_pair']['k>l']['n'] == 8
    assert spacing['area']['by_pair']['k>l']['contexts'] == 8
    assert len(spacing['area']['by_pair']['k>l']['quantiles']) == 11
    assert 'a>b' not in spacing['area']['by_pair'], 'copies of one word are only one independent context'
    assert 'm>n' not in spacing['area']['by_pair'], 'one shared contour band is insufficient for area spacing'
    assert spacing['area']['after']['k']['contexts'] == 8
    assert spacing['area']['before']['l']['contexts'] == 8
    assert spacing['area']['by_pair']['k>l']['median'] > spacing['clearance']['median'] + 0.05
    for i in range(4):
        word = f'{chr(ord("a") + i)}?„'
        x = (word_id + i) * 2.0 * XH
        occ.extend([
            {'char': chr(ord('a') + i), 'line': i + 1, 'baseline': 0.0, 'word': word, 'ci': 0,
             'strokes': [np.array([[x, -XH], [x + 0.2 * XH, 0.0]], float)]},
            {'char': '?', 'line': i + 1, 'baseline': 0.0, 'word': word, 'ci': 1,
             'strokes': [np.array([[x + 0.35 * XH, -0.5 * XH], [x + 0.35 * XH, 0.0]], float)]},
            {'char': '„', 'line': i + 1, 'baseline': 0.0, 'word': word, 'ci': 2,
             'strokes': [np.array([[x + 0.7 * XH, -0.3 * XH], [x + 0.7 * XH, 0.0]], float)]},
        ])
    punctuation = letter_spacing(occ, sc=0.42 / XH, xh_em=0.42)['punct']['by_pair']['?>„']
    assert punctuation['n'] == 4 and punctuation['contexts'] == 4
    assert len(punctuation['quantiles']) == 11
    for i, (open_gap, close_gap) in enumerate([(0.1, 0.4), (0.2, 0.3), (0.3, 0.2), (0.4, 0.1)]):
        x = i * 50 * XH
        line = 20 + i
        chars = [
            ((line, 0), 0, '„', x),
            ((line, 0), 1, 'a', x + open_gap * XH),
            ((line, 1), 0, chr(ord('e') + i), x + 20 * XH),
            ((line, 1), 1, '“', x + 20 * XH + close_gap * XH),
        ]
        for word, ci, char, xpos in chars:
            if char == '„':
                top, bottom, width = (0.55 + 0.1 * i) * XH, (0.01 * i) * XH, (0.02 + 0.01 * i) * XH
            elif char == '“':
                top, bottom, width = (0.95 - 0.08 * i) * XH, (0.02 + 0.015 * i) * XH, (0.06 - 0.008 * i) * XH
            else:
                top, bottom, width = XH, 0.0, 0.0
            occ.append({
                'char': char, 'page': 0, 'line': line, 'baseline': 0.0, 'word': word, 'ci': ci,
                'strokes': [np.array([[xpos, -top], [xpos + width, 0.0], [xpos + width, bottom]], float)],
            })
    enclosure = letter_spacing(occ, sc=0.42 / XH, xh_em=0.42)['punct']['by_enclosure']['„>“']
    assert enclosure['n'] == 4 and enclosure['contexts'] == 4
    assert enclosure['open'][0] < enclosure['open'][-1]
    assert enclosure['close'][0] > enclosure['close'][-1], 'opener and closer retain their measured relationship'
    form = enclosure['form']
    assert form['openTop'][0] < form['openTop'][-1]
    assert form['closeTop'][0] > form['closeTop'][-1], 'paired form samples keep their observed relationship'
    assert form['ranges']['heightDelta'][0] < form['ranges']['heightDelta'][1]
    assert set(form) == {
        'openTop', 'closeTop', 'openBottom', 'closeBottom', 'openWidth', 'closeWidth',
        'topDelta', 'bottomDelta', 'heightDelta', 'widthDelta', 'ranges',
    }
    assert set(enclosure) == {'n', 'contexts', 'open', 'close', 'form'}, 'only aggregate measurements are serialized'
    print('optical pair spacing and glyph-form stats measured - OK')


def contextual_token_measurements():
    assert token_kind('-') == 'op:dash'
    assert token_kind('/') == 'op:divide'
    assert token_kind('8') == 'num'
    gaps = {
        ('word', 'word'): [(0, 1.0), (1, 1.1), (2, 0.9)],
        ('num', 'op:divide'): [(0, 0.4), (1, 0.5), (2, 0.45)],
        ('op:divide', 'num'): [(0, 0.4), (1, 0.5), (2, 0.45)],
        ('num', 'op:dash'): [(0, 0.4), (0, 0.5), (0, 0.45)],
    }
    measured = gap_types(gaps, [1.0, 1.1, 0.9])
    assert measured['num>op:divide']['contexts'] == 3
    assert measured['op:divide>num']['n'] == 3
    assert 'num>op:dash' not in measured, 'repeated gaps on one line are not independent contexts'
    # signs next to a number are pooled over all kinds of signs: three single examples on three lines are enough together
    pool = gap_types({('word', 'word'): [(0, 1.0), (1, 1.0)], ('num', 'op:add'): [(0, 0.4)], ('num', 'sym'): [(1, 0.5)],
                      ('num', 'op:relation'): [(2, 0.6)], ('sym', 'num'): [(3, 0.5), (3, 0.5), (3, 0.5)],
                      ('word', 'op:dash'): [(4, 0.9), (5, 0.9), (6, 0.9)]}, [])
    assert pool['num>mark'] == {'n': 3, 'contexts': 3, 'median': 0.5, 'ratio': 0.5}
    assert 'mark>num' not in pool, 'one line is no evidence for the pool either'
    assert 'word>mark' not in pool, 'a dash between words is no calculation'
    vertical = vertical_types({
        'op:dash': [(0, 0.2), (1, 0.18), (2, 0.22)],
        'op:divide': [(0, 0.2), (0, 0.18), (0, 0.22)],
    })
    assert vertical['op:dash']['contexts'] == 3
    assert 'op:divide' not in vertical
    print('contextual operator spacing and vertical evidence thresholds - OK')


def capture_motion_round_trip():
    """Capture metadata is measured in writer-relative units and malformed points are ignored."""
    data = {
        'format': 'penclone-capture',
        'pages': {'1': [[
            [0, 0, 0, 0.2, 1, -1],
            [0.84, 0, 100, 0.4, 3, -3],
            ['bad'],
            [2.52, 0, 300, 0.8, 5, -5],
        ]]},
    }
    stats = capture_motion(data, xh_pt=0.84)
    assert stats['format'] == 1
    assert stats['valid_points'] == 3 and stats['ignored_points'] == 1
    assert stats['valid_segments'] == 1
    assert stats['speed_xheights_per_second']['median'] == 10
    assert stats['pressure']['median'] == 0.4
    assert stats['tilt_x_deg']['median'] == 3


if __name__ == '__main__':
    main()
    capture_motion_round_trip()
