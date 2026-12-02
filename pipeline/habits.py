"""Discover reviewable handwriting habits from known-text occurrence evidence.

This module does not use visual proximity or geometric gaps to infer a connection.
Each adjacent-letter occurrence is classified from explicit tablet trajectory/lift evidence,
or as uncertain for a scan or an occurrence with no usable evidence.
"""
import argparse
import json
from collections import Counter, defaultdict


def classify_occurrence(occ):
    evidence = occ.get('evidence')
    if evidence in ('visible_transition', 'clearly_separate', 'uncertain'):
        return evidence
    if occ.get('source') == 'tablet':
        if occ.get('join_out') is not None and occ.get('join_in') is not None:
            return 'visible_transition'
        if occ.get('lifted') is True:
            return 'clearly_separate'
    return 'uncertain'


def _pair_classification(left, right):
    if right.get('evidence') in ('visible_transition', 'clearly_separate', 'uncertain'):
        return right['evidence']
    if left.get('source') == 'tablet' and right.get('source') == 'tablet':
        if left.get('join_out') is not None and right.get('join_in') is not None:
            return 'visible_transition'
        if right.get('lifted') is True:
            return 'clearly_separate'
    return classify_occurrence(right)


def map_expected_occurrences(lines, occurrences):
    """Map adjacent occurrences to known-text words and return (left, right) pairs."""
    known = {}
    for line_index, text in enumerate(lines):
        for word_index, word in enumerate(str(text).split()):
            known[(line_index, word_index)] = word
    by_word = defaultdict(list)
    for occ in occurrences:
        word = occ.get('word')
        key = tuple(word) if isinstance(word, list) else word
        if isinstance(key, tuple) and len(key) == 2:
            by_word[key].append(occ)
    pairs = []
    for key, word_occurrences in by_word.items():
        word = known.get(key)
        if not word:
            continue
        ordered = sorted(word_occurrences, key=lambda o: int(o.get('ci', -1)))
        for left, right in zip(ordered, ordered[1:]):
            ci = int(left.get('ci', -1))
            if ci >= 0 and ci + 1 == int(right.get('ci', -1)) and len(word) > ci + 1:
                pairs.append({
                    'word': word,
                    'context': f'{key[0]}:{key[1]}',
                    'ci': ci,
                    'left': left.get('char', word[ci]),
                    'right': right.get('char', word[ci + 1]),
                    'source': right.get('source', left.get('source', 'unknown')),
                    'classification': _pair_classification(left, right),
                })
    return pairs


def _counts_and_frequencies(items):
    counts = Counter(item['classification'] for item in items)
    total = len(items)
    count_map = {
        'visible_transition': counts['visible_transition'],
        'clearly_separate': counts['clearly_separate'],
        'uncertain': counts['uncertain'],
    }
    freq_map = {
        k: round(v / total, 3) if total else 0.0
        for k, v in count_map.items()
    }
    return count_map, freq_map


def _occurrence_record(item):
    return {
        'id': f"{item['context']}:{item.get('ci', 0)}",
        'word': item['word'],
        'context': item['context'],
        'ci': item.get('ci', 0),
        'left': item['left'],
        'right': item['right'],
        'source': item.get('source', 'unknown'),
        'classification': item['classification'],
    }


def discover(pairs):
    """Discover recurring adjacent-letter habits without a target pair supplied."""
    by_pair = defaultdict(list)
    for pair in pairs:
        by_pair[pair['left'] + pair['right']].append(pair)
    findings = []
    for pair, items in sorted(by_pair.items()):
        contexts = len({item['context'] for item in items})
        if len(items) < 3 or contexts < 2:
            continue
        count_map, freq_map = _counts_and_frequencies(items)
        for classification in ('visible_transition', 'clearly_separate'):
            n = count_map[classification]
            if n >= 2:
                findings.append({
                    'kind': 'pair',
                    'pair': pair,
                    'classification': classification,
                    'n': len(items),
                    'contexts': contexts,
                    'counts': count_map,
                    'frequencies': freq_map,
                    'occurrences': [_occurrence_record(item) for item in items],
                    'status': 'candidate',
                })

    # A contextual form claim needs comparison with the same character after other letters.
    by_char_after = defaultdict(list)
    for pair in pairs:
        by_char_after[pair['right']].append(pair)
    for char, items in sorted(by_char_after.items()):
        contexts = len({item['context'] for item in items})
        if len(items) < 3 or contexts < 2:
            continue
        counts = Counter((item['left'], item['classification']) for item in items)
        for (left, classification), n in sorted(counts.items()):
            if classification not in ('visible_transition', 'clearly_separate'):
                continue
            if n < 2:
                continue
            alternatives = [x for x in items if x['left'] != left]
            if not alternatives:
                continue
            alternative_contexts = len({x['context'] for x in alternatives})
            if alternative_contexts >= 2:
                target_items = [x for x in items if x['left'] == left]
                count_map, freq_map = _counts_and_frequencies(target_items)
                findings.append({
                    'kind': 'contextual_form',
                    'char': char,
                    'after': left,
                    'classification': classification,
                    'n': n,
                    'contexts': len({x['context'] for x in target_items}),
                    'counts': count_map,
                    'frequencies': freq_map,
                    'occurrences': [_occurrence_record(x) for x in target_items],
                    'comparison_n': len(alternatives),
                    'comparison_contexts': alternative_contexts,
                    'status': 'candidate',
                })
    return findings


def main():
    parser = argparse.ArgumentParser(description='Discover handwriting habit candidates from a known-text sample.')
    parser.add_argument('--text', required=True, help='JSON list or text file: known sample text')
    parser.add_argument('--occurrences', required=True, help='JSON list of known character occurrences')
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    with open(args.text, encoding='utf-8') as f:
        raw = json.load(f) if args.text.endswith('.json') else f.read().splitlines()
    with open(args.occurrences, encoding='utf-8') as f:
        occurrences = json.load(f)
    pairs = map_expected_occurrences(raw if isinstance(raw, list) else [raw], occurrences)
    report = {'pairs': len(pairs), 'findings': discover(pairs)}
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
