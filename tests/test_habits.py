import tempfile
from pathlib import Path

import sys
import json

sys.path.insert(0, 'pipeline')
import habits


def synthetic_pairs():
    lines = ['er er', 'other er', 'three er', 'other th', 'three th', 'more th']
    occurrences = []
    for li, text in enumerate(lines):
        for wi, word in enumerate(text.split()):
            for ci, char in enumerate(word):
                evidence = 'uncertain'
                if char in {'r', 'h'}:
                    evidence = 'visible_transition' if 'th' in word or ci == len(word) - 1 else 'uncertain'
                elif word[:2] == 'er':
                    evidence = 'visible_transition'
                occurrences.append({
                    'word': [li, wi], 'ci': ci, 'char': char,
                    'evidence': evidence, 'source': 'tablet',
                })
    return lines, occurrences


def test_untargeted_discovery_finds_two_planted_habits():
    lines, occurrences = synthetic_pairs()
    pairs = habits.map_expected_occurrences(lines, occurrences)
    findings = habits.discover(pairs)
    pair_names = {f['pair'] for f in findings if f['kind'] == 'pair'}
    assert 'er' in pair_names
    assert 'th' in pair_names
    assert all(f['status'] == 'candidate' for f in findings)


def test_scan_contact_is_uncertain_and_lifts_use_tablet_trajectory():
    scan = {'source': 'scan', 'join_out': 2, 'join_in': 1}
    tablet_separate = {'source': 'tablet', 'lifted': True, 'join_out': None, 'join_in': None}
    tablet_transition = {'source': 'tablet', 'join_out': 2, 'join_in': 1}
    assert habits.classify_occurrence(scan) == 'uncertain'
    assert habits.classify_occurrence(tablet_separate) == 'clearly_separate'
    assert habits.classify_occurrence(tablet_transition) == 'visible_transition'


def test_contextual_form_requires_comparison_examples():
    pairs = []
    for i in range(4):
        pairs.append({'left': 'e', 'right': 'r', 'classification': 'visible_transition',
                      'word': f'er{i}', 'context': f'e{i}'})
    for i in range(4):
        pairs.append({'left': 'a', 'right': 'r', 'classification': 'clearly_separate',
                      'word': f'ar{i}', 'context': f'a{i}'})
    findings = habits.discover(pairs)
    contextual = [f for f in findings if f['kind'] == 'contextual_form']
    assert contextual
    assert all(f['comparison_n'] >= 2 and f['comparison_contexts'] >= 2 for f in contextual)


def test_profile_capture_maps_known_text_to_occurrences():
    import profile_habits as ph

    with tempfile.TemporaryDirectory() as td:
        source = Path(td) / 'samples' / 'sample-v2'
        source.mkdir(parents=True)
        lines = []
        pages = {1: []}
        for li in range(6):
            baseline = 100 + li * 30
            lines.append({
                'page': 1, 'text': 'er', 'x0': 10, 'x1': 200,
                'top': baseline - 20, 'baseline': baseline,
            })
            for ci in range(2):
                x = 30 + ci * 30
                pages[1].append([[float(x), float(baseline - 10)], [float(x), float(baseline)]])
        manifest = {'page_pt': [595.28, 841.89], 'row_height_pt': 20, 'lines': lines}
        (source / 'sheet.json').write_text(json.dumps(manifest), encoding='utf-8')
        (source / 'written.json').write_text(json.dumps({
            'format': 'penclone-capture', 'pages': {str(p): s for p, s in pages.items()},
        }), encoding='utf-8')

        report = ph.profile_report(td)
        assert report['pairs'] >= 6
        er_findings = [f for f in report['findings'] if f.get('pair') == 'er']
        assert er_findings
        assert er_findings[0]['classification'] == 'clearly_separate'
        assert er_findings[0]['frequencies']['clearly_separate'] == 1.0
        assert len(er_findings[0]['occurrences']) == 6


def test_findings_include_frequencies_and_occurrence_examples():
    lines, occurrences = synthetic_pairs()
    pairs = habits.map_expected_occurrences(lines, occurrences)
    findings = habits.discover(pairs)
    er = next(f for f in findings if f['kind'] == 'pair' and f['pair'] == 'er')
    assert len(er['occurrences']) == er['n']
    assert abs(sum(er['frequencies'].values()) - 1.0) < 0.01
    assert all({'id', 'word', 'context', 'ci', 'classification'}.issubset(occ.keys()) for occ in er['occurrences'])
