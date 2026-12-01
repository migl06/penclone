"""Map a profile's known sample-v2 text to segment occurrences and discover habits."""
import argparse
import json
import os

from habits import classify_occurrence, discover, map_expected_occurrences
from build_glyphs_v2 import pages_from_pdf
from segment_v2 import segment


def profile_report(profile_dir):
    source = os.path.join(profile_dir, 'samples', 'sample-v2')
    manifest_path = os.path.join(source, 'sheet.json')
    if not os.path.isfile(manifest_path):
        return {'pairs': 0, 'findings': [], 'error': 'profile has no sample-v2 manifest'}
    with open(manifest_path, encoding='utf-8') as f:
        manifest = json.load(f)
    written = os.path.join(source, 'written.json')
    if os.path.isfile(written):
        source_kind = 'tablet'
    else:
        return {'pairs': 0, 'findings': [], 'error': 'profile sample-v2 has no tablet capture or occurrence source'}

    pages = pages_from_pdf(written, max(line['page'] for line in manifest['lines']), manifest)
    occurrences, _ = segment(pages, manifest)
    lines = [line['text'] for line in manifest['lines']]
    enriched = []
    for occ in occurrences:
        line, word_index = occ['word']
        enriched.append({
            **occ,
            'source': source_kind,
            'word': [line, word_index],
            'evidence': 'visible_transition' if occ.get('join_out') is not None and occ.get('join_in') is not None else 'uncertain',
        })
    pairs = map_expected_occurrences(lines, enriched)
    return {'pairs': len(pairs), 'findings': discover(pairs)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    report = profile_report(args.profile)
    with open(args.out, 'w', encoding='utf-8') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
