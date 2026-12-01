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
