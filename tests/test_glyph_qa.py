"""glyph_qa: stubs and extra parts are rejected; sentence punctuation is off by default and opt-in after quality checks.
Synthetic glyphs only (no real handwriting in the repository)."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'pipeline'))
import glyph_qa as Q  # noqa: E402


def stroke(pts):
    return [list(map(float, p)) for p in pts]


def letter(x0=0.0, top=-0.42, w=0.3, tilt=0.0):
    """A synthetic 'n'-like glyph: two stems and an arch."""
    return {'adv': w + 0.1, 's': [stroke([(x0, top), (x0 + tilt, 0)]),
                                 stroke([(x0, top), (x0 + w / 2, top - 0.03), (x0 + w, top), (x0 + w, 0)])]}


V1 = {'n': [letter(tilt=0.0), letter(w=0.32, tilt=0.02), letter(w=0.28)], ',': [{'adv': 0.1, 's': [stroke([(0, -0.05), (0, 0.1)])]}]}


def test_stub_and_extra_part_are_rejected():
    good = letter(w=0.31)
    stub = {'adv': 0.4, 's': good['s'] + [stroke([(0.5, -0.1), (0.505, -0.1)])]}          # a dot where none belongs
    extra = {'adv': 0.6, 's': good['s'] + [stroke([(0.4, -0.3), (0.5, -0.1), (0.6, 0.0)]),
                                         stroke([(0.4, -0.2), (0.6, -0.2)])]}               # a piece of the next letter
    ok, why = Q.check_sentence_variants('n', [good, stub, extra], V1['n'])
    assert ok == [0] and 'stub' in why[1].lower() and 'extra' in why[2].lower()


def test_morph_blends_same_structure_only():
    m = Q.morph(V1['n'][0], V1['n'][1], 0.5)
    assert m is not None and len(m['s']) == 2
    one = {'adv': 0.3, 's': [stroke([(0, -0.4), (0.3, 0)])]}
    assert Q.morph(V1['n'][0], one, 0.5) is None
    initial, medial = dict(V1['n'][0], pos='initial'), dict(V1['n'][1], pos='medial')
    assert Q.morph(initial, medial, 0.5) is None
    blend = Q.morph(initial, dict(V1['n'][1], pos='initial'), 0.5)
    assert blend['pos'] == 'initial'


def test_curate_keeps_observed_positions_and_adds_no_sentence_punctuation():
    sent = {'n': [dict(letter(w=0.3), pos='medial')] * 6,
            ',': [{'adv': 0.1, 's': [stroke([(0, 0.0), (0.001, 0.0)])]}]}      # sentence comma: a dot
    lib, rep = Q.curate(V1, sent, morphs=5, use_sentence_shapes=True,
                        recogniser=type('R', (), {'score': lambda self, c, v: 1.0})())
    assert len(lib['n']) == 3 + 6 + 5                   # sheet letters, admitted sentence cuts and five blends
    assert lib[','] == [Q._plain(v) for v in V1[',']]    # punctuation: sheet v1 only, untouched
    assert all('ji' not in v for v in lib['n'])
    assert all(v.get('pos') == 'medial' for v in lib['n'][3:9])
    assert all(v.get('pos') is None for v in lib['n'][:3])
    assert all(v.get('pos') in (None, 'medial') for v in lib['n'][9:])


def test_rejected_sentence_cuts_do_not_set_character_scale_or_habit():
    sent = {'n': [letter(w=0.5)] * 8}
    reject = type('R', (), {'score': lambda self, c, v: 0.0})()
    lib, rep = Q.curate({'n': [letter(w=0.3)] * 3}, sent, morphs=0, habits=True, recogniser=reject)
    assert rep['scale']['n'] == 1.0
    assert rep['admitted'].get('n') is None
    assert abs(Q.measures(lib['n'][0])['w'] - Q.measures(V1['n'][0])['w']) < 1e-9


def test_sparse_f_and_eszett_keep_their_sheet_form_whatever_other_letters_do():
    v1 = {ch: [letter(top=-0.7, w=0.3)] * 3 for ch in 'fß'} | {ch: [letter(w=0.3), letter(w=0.32), letter(w=0.28)] for ch in 'nahk'}
    cut = lambda ch: wide(letter(top=-0.8 if ch in 'fß' else -0.6, w=0.3, tilt=0.15), 1.4)
    sent = {ch: [cut(ch)] * (8 if ch in 'nahk' else 3) for ch in 'fßnahk'}          # three cuts of f and ß: too few
    lib, rep = Q.curate(v1, sent, morphs=0, habits=True, slant=True, recogniser=type('R', (), {'score': lambda self, c, v: 1.0})(),
                        proportions={'capital_height_em': 0.9, 'ascender_height_em': 0.9, 'x_height_em': 0.5})
    assert Q.measures(lib['n'][0])['w'] > 0.35 and rep['scale']['h'] > 1.2           # the other letters do change
    for ch in 'fß':
        assert rep['scale'][ch] == 1.0 and rep['habits'][ch]['width'] == 1.0 and 'shear' not in rep['habits'][ch]
        assert np.allclose(np.concatenate(lib[ch][0]['s']), np.concatenate(v1[ch][0]['s']))


def test_pair_height_model_uses_linked_writer_examples_and_trims_extreme_outlier():
    def shifted(v, amount):
        return dict(v, s=[[[x, y - amount] for x, y in s] for s in v['s']])

    v1 = {'a': [letter()] * 3, 'b': [letter()] * 3}
    sent = {'a': [], 'b': []}
    for i, delta in enumerate([0.10, 0.11, 0.12, 0.10, 0.70]):
        sent['a'].append(dict(letter(), pos='initial', id=i * 2, nx=i * 2 + 1))
        sent['b'].append(dict(shifted(letter(), delta), pos='final', id=i * 2 + 1))
    _, report = Q.curate(v1, sent, morphs=0, use_sentence_shapes=True,
                         recogniser=type('R', (), {'score': lambda self, c, v: 1.0})())
    model = report['render_model']['pair_top_delta']['a>b@initial>final']
    assert model['n'] == 4
    assert 0.10 <= model['range'][0] <= 0.11
    assert 0.11 <= model['range'][1] <= 0.12
    assert model['range'][1] < 0.2


def test_curate_admits_only_quality_checked_position_tagged_punctuation_when_enabled():
    sentence_comma = {'adv': 0.1, 's': [stroke([(0, -0.02), (0, 0.12)])], 'pos': 'final'}
    sent = {',': [sentence_comma]}
    recogniser = type('R', (), {'score': lambda self, c, v: 1.0})()
    lib, rep = Q.curate(V1, sent, morphs=0, recogniser=recogniser, use_punctuation_shapes=True)
    assert lib[','][0] == Q._plain(V1[','][0])
    assert lib[','][1]['pos'] == 'final'
    assert rep['admitted'][','] == 1


def wide(v, f):
    """The same glyph written f times as wide (what running writing does to letters written one by one)."""
    return {'adv': v['adv'] * f, 's': [[[x * f, y] for x, y in s] for s in v['s']]}


def descender(w=0.3, depth=0.1):
    return {'adv': w + 0.1, 's': [stroke([(0, -0.42), (w, -0.42), (w, depth)])]}


def test_scale_variant_scales_width_and_depth_separately():
    g = descender(depth=0.1)
    s = Q.scale_variant(g, 1.0, fx=1.5, fd=2.0)
    xs = [p[0] for st in s['s'] for p in st]
    ys = [p[1] for st in s['s'] for p in st]
    assert abs(max(xs) - 0.45) < 1e-9 and abs(min(ys) + 0.42) < 1e-9 and abs(max(ys) - 0.2) < 1e-9 and abs(s['adv'] - 0.6) < 1e-9
    u = Q.scale_variant(g, 1.2)                         # old call: uniform
    assert abs(max(p[0] for st in u['s'] for p in st) - 0.36) < 1e-9


def test_habit_factors_follow_the_sentences_and_ignore_a_few_wrong_cuts():
    v1 = {'n': [letter(w=0.3)] * 3, 'e': [letter(w=0.3)] * 3, 'a': [letter(w=0.3)] * 3, 'r': [letter(w=0.3)] * 3,
          'g': [descender(depth=0.1)] * 3, 'x': [letter(w=0.3)] * 3}
    sent = {'n': [wide(letter(w=0.3), 1.4)] * 8 + [wide(letter(w=0.3), 3.0)] * 2,       # two cuts of several letters in one
            'e': [wide(letter(w=0.3), 1.4)] * 6, 'a': [wide(letter(w=0.3), 1.4)] * 6, 'r': [wide(letter(w=0.3), 1.0)] * 6,
            'g': [descender(w=0.3, depth=0.25)] * 6}
    H = Q.habit_factors(sent, v1)
    assert abs(H['fx']['n'] - 1.4) < 0.1                # the wrong cuts hardly move the median
    assert abs(H['fx']['r'] - 1.0) < 0.15               # a letter that stays as narrow keeps its width (a little pulled to its class with 6 cuts)
    assert H['fx'].get('x', 1.0) == 1.0                 # no cuts: do not infer x's width from other letters
    assert 1.8 < H['fd']['g'] < 2.5                     # deeper descender (2.5 measured, 6 cuts: drawn a little towards 1)
    lib, rep = Q.curate(v1, sent, morphs=0, recogniser=type('R', (), {'score': lambda self, c, v: 1.0})(), habits=True)
    assert Q.measures(lib['e'][0])['w'] > 1.3 * Q.measures(v1['e'][0])['w'] * 0.95
    assert Q.measures(lib['g'][0])['bottom'] > 1.8 * Q.measures(v1['g'][0])['bottom']
    plain, _ = Q.curate(v1, sent, morphs=0, recogniser=type('R', (), {'score': lambda self, c, v: 1.0})())
    assert abs(Q.measures(plain['e'][0])['w'] - Q.measures(v1['e'][0])['w']) < 0.05      # without habits: as before


def test_class_height_uses_measured_class_proportion_but_f_keeps_its_own_height():
    cap = lambda top: {'adv': 0.4, 's': [stroke([(0.0, -top), (0.3, -top), (0.3, 0.0)])]}
    v1 = {'J': [cap(0.55)] * 3, 'Y': [cap(0.86)] * 3, 'n': [letter(w=0.3)] * 3,
          'f': [cap(0.86)] * 3}       # J small, Y tall on the alphabet sheet
    prop = {'capital_height_em': 0.68, 'ascender_height_em': 0.72, 'x_height_em': 0.42}
    lib, rep = Q.curate(v1, {}, morphs=0, recogniser=type('R', (), {'score': lambda self, c, v: 1.0})(), proportions=prop, habits=True)
    j, y = Q.measures(lib['J'][0])['top'], Q.measures(lib['Y'][0])['top']
    assert abs(j - 0.68) < 0.03 and abs(y - 0.68) < 0.03, (j, y)          # both at the writer's capital height
    assert abs(Q.measures(lib['f'][0])['top'] - 0.86) < 0.03               # f has no personal sentence cuts: preserve sheet form
    plain, _ = Q.curate(v1, {}, morphs=0, recogniser=type('R', (), {'score': lambda self, c, v: 1.0})(), proportions=prop)
    assert Q.measures(plain['Y'][0])['top'] - Q.measures(plain['J'][0])['top'] > 0.2       # without habits they keep their difference


def stem(slant_deg, top=0.42):
    """A straight stem leaning `slant_deg` degrees to the right (foot at the baseline)."""
    dx = top * float(np.tan(np.radians(slant_deg)))
    return {'adv': 0.3, 's': [stroke([(0.1, 0.0), (0.1 + dx, -top)])]}


def ring(size, x=0.1, y=-0.05):
    r = size / 2 ** 0.5 / 2
    return stroke([(x + r * np.cos(a), y + r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 9)])


def test_large_dots_of_sheet_marks_shrink_to_the_dots_in_sentences():
    tail, stem = stroke([(0.1, -0.1), (0.05, 0.15)]), stroke([(0.1, -0.7), (0.1, -0.3)])
    v1 = {'.': [{'adv': 0.2, 's': [ring(0.25)]}], ':': [{'adv': 0.2, 's': [ring(0.25), ring(0.08, y=-0.4)]}],
          ';': [{'adv': 0.2, 's': [tail, ring(0.25, y=-0.4)]}], '!': [{'adv': 0.2, 's': [stem, ring(0.25)]}], 'n': [letter()]}
    periods = [{'adv': 0.2, 's': [ring(0.12)]}] * 8
    lib, rep = Q.curate(v1, {'.': periods}, morphs=0, habits=True)
    size = lambda s: float(np.hypot(*np.ptp(np.array(s), axis=0)))
    centre = lambda s: (np.min(s, axis=0) + np.max(s, axis=0)) / 2
    big, small = lib[':'][0]['s']
    assert abs(size(big) - 0.12) < 1e-6 and np.allclose(centre(big), centre(v1[':'][0]['s'][0]))
    assert np.allclose(small, v1[':'][0]['s'][1])                                    # small dots stay as written
    assert np.allclose(lib[';'][0]['s'][0], tail) and np.allclose(lib['!'][0]['s'][0], stem)
    assert abs(size(lib[';'][0]['s'][1]) - 0.12) < 1e-6 and rep['dot_limit'] == 0.12
    few, rep = Q.curate(v1, {'.': periods[:7]}, morphs=0, habits=True)               # too few periods: nothing changes
    assert np.allclose(few[':'][0]['s'][0], v1[':'][0]['s'][0]) and rep['dot_limit'] is None


def test_slant_is_measured_and_shear_leans_a_glyph():
    assert abs(Q.slant_deg(stem(15)) - 15) < 0.5 and abs(Q.slant_deg(stem(0))) < 0.5 and abs(Q.slant_deg(stem(-8)) + 8) < 0.5
    leaned = Q.scale_variant(stem(0), 1.0, shear=10)
    assert abs(Q.slant_deg(leaned) - 10) < 0.5
    assert Q.slant_deg({'adv': 0.3, 's': [stroke([(0, -0.1), (0.3, -0.1)])]}) is None          # a horizontal stroke has no slant


def test_slant_habit_follows_the_sentences_per_character():
    v1 = {'e': [stem(8)] * 3, 'n': [stem(16)] * 3, 'a': [stem(8)] * 3, 'u': [stem(14)] * 3, 'x': [stem(5)] * 3}
    sent = {'e': [stem(18)] * 8, 'a': [stem(20)] * 8, 'u': [stem(26)] * 8, 'n': [stem(10)] * 8}          # most letters lean more, n less
    H = Q.habit_factors(sent, v1)
    assert H['sh']['e'] > 15 and H['sh']['n'] < H['sh']['e'] and 'x' not in H['sh']
    R = type('R', (), {'score': lambda self, c, v: 1.0})()
    lib, rep = Q.curate(v1, sent, morphs=0, recogniser=R, habits=True, slant=True)
    plain, _ = Q.curate(v1, sent, morphs=0, recogniser=R, habits=True)
    # the widening of habits=True changes the lean of a stem too; slant=True aims at the writer's lean after it
    assert abs(Q.slant_deg(lib['e'][0]) - rep['habits']['e']['target_slant']) < 1.0
    assert abs(Q.slant_deg(lib['e'][0]) - 18) < abs(Q.slant_deg(plain['e'][0]) - 18)
    assert abs(Q.slant_deg(lib['n'][0]) - rep['habits']['n']['target_slant']) < 1.0
