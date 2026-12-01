"""Compare penclone's clearance and optical-area spacing against held-out CharLoc words.

Usage:
    python3 tools/spacing_eval.py /path/to/CharLoc_v3-0.zip --out spacing-results.json

The dataset is non-commercial research use only (CharLoc v3, CC BY 4.0 record; see the archive README).
It is read directly from the ZIP and is never copied into this repository. Outputs contain only aggregate
measurements, not word images, contours, or transcriptions.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
import math
import os
import random
import statistics
import subprocess
import zipfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, 'tools', 'spacing_eval_engine.mjs')
XH_EM = 0.42
BAND_Y0, BAND_STEP, BAND_COUNT = -1.1, 0.05, 30
MIN_AREA_BANDS = 3
XHEIGHT_CHARS = set('acemnorsuvwxz')
DESCENDERS = set('gjpqyJQ')


def parse_contours(text, filename='<annotation>'):
    chars = []
    for line_no, line in enumerate(text.splitlines(), 1):
        fields = line.split()
        if not fields:
            continue
        if len(fields) < 7 or (len(fields) - 1) % 2:
            raise ValueError(f'{filename}:{line_no}: expected a label and at least three x/y pairs')
        try:
            values = [float(value) for value in fields[1:]]
        except ValueError as exc:
            raise ValueError(f'{filename}:{line_no}: invalid contour coordinate') from exc
        if not all(math.isfinite(value) and 0 <= value <= 1 for value in values):
            raise ValueError(f'{filename}:{line_no}: contour coordinates must be finite and normalized')
        chars.append((fields[0], list(zip(values[::2], values[1::2]))))
    return chars


def band_profile(points):
    left = [None] * BAND_COUNT
    right = [None] * BAND_COUNT
    for index in range(BAND_COUNT):
        y = BAND_Y0 + (index + 0.5) * BAND_STEP
        xs = []
        for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]):
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        if xs:
            left[index], right[index] = min(xs), max(xs)
    return left, right


def make_word(chars, image_width, image_height):
    baseline_points = [
        max(y for _, y in poly) * image_height
        for char, poly in chars if char.isalpha() and char not in DESCENDERS
    ]
    if not baseline_points:
        return None
    baseline = statistics.median(baseline_points)
    heights = [
        (baseline - min(y for _, y in poly) * image_height)
        for char, poly in chars if char in XHEIGHT_CHARS
    ]
    heights = [height for height in heights if height > 0]
    if not heights:
        return None
    xh = statistics.median(heights)
    glyphs = []
    for char, poly in chars:
        xs = [x * image_width for x, _ in poly]
        x0, x1 = min(xs), max(xs)
        points = [
            ((x * image_width - x0) / xh * XH_EM, (y * image_height - baseline) / xh * XH_EM)
            for x, y in poly
        ]
        left, right = band_profile(points)
        glyphs.append({
            'ch': char,
            'x0': x0 / xh * XH_EM,
            'W': (x1 - x0) / xh * XH_EM,
            'L': left,
            'R': right,
            'pts': [],
            'polys': [],
            'w': 0,
            'filled': False,
        })
    return {'text': ''.join(char for char, _ in chars), 'glyphs': glyphs}


def read_dataset(path, selected_writers):
    words = defaultdict(list)
    skipped = defaultdict(int)
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        for info in archive.infolist():
            name = info.filename
            if '/labels_contour/' not in name or not name.endswith('.txt'):
                continue
            parts = name.split('/')
            if len(parts) < 5 or not parts[2].startswith('Writer_'):
                continue
            writer = parts[2][len('Writer_'):]
            if selected_writers is not None and writer not in selected_writers:
                continue
            image_name = name.replace('/labels_contour/', '/Images/').rsplit('.', 1)[0] + '.png'
            if image_name not in names:
                raise ValueError(f'{name}: matching image is missing from the CharLoc archive')
            chars = parse_contours(archive.read(name).decode('utf-8'), name)
            with Image.open(BytesIO(archive.read(image_name))) as image:
                word = make_word(chars, *image.size)
            if word is None:
                skipped[writer] += 1
                continue
            word['writer'] = writer
            words[writer].append(word)
    return words, skipped


def held_out(word, ratio):
    digest = int.from_bytes(sha256(word.casefold().encode('utf-8')).digest()[:8], 'big')
    return digest / 2**64 < ratio


def pair_measure(left, right, true_offset):
    min_gap = math.inf
    area_sum = weight_sum = 0.0
    area_bands = 0
    for index in range(BAND_COUNT):
        if left['R'][index] is None:
            continue
        for neighbour in (index - 1, index, index + 1):
            if 0 <= neighbour < BAND_COUNT and right['L'][neighbour] is not None:
                gap = true_offset - left['R'][index] + right['L'][neighbour]
                min_gap = min(min_gap, gap)
        if right['L'][index] is not None:
            y = BAND_Y0 + (index + 0.5) * BAND_STEP
            weight = 1.0 if -XH_EM <= y <= 0 else 0.25
            gap = true_offset - left['R'][index] + right['L'][index]
            area_sum += max(0.0, gap) * weight
            weight_sum += weight
            area_bands += 1
    if not math.isfinite(min_gap):
        return None, None, area_bands
    clearance = min_gap / XH_EM
    area = area_sum / weight_sum / XH_EM if area_bands >= MIN_AREA_BANDS and weight_sum else None
    return clearance, area, area_bands


def collect_pairs(words):
    pairs = []
    for word in words:
        chars = word['glyphs']
        for index, (left, right) in enumerate(zip(chars, chars[1:])):
            if not (left['ch'].isalpha() and right['ch'].isalpha()):
                continue
            offset = right['x0'] - left['x0']
            clearance, area, bands = pair_measure(left, right, offset)
            if clearance is not None:
                pairs.append({
                    'context': word['text'].casefold(),
                    'left': left,
                    'right': right,
                    'pair': left['ch'] + '>' + right['ch'],
                    'clearance': clearance,
                    'area': area,
                    'area_bands': bands,
                    'reference': offset,
                })
    return pairs


def supported_stats(items):
    values = [item['area'] for item in items if item['area'] is not None]
    contexts = len({item['context'] for item in items if item['area'] is not None})
    if len(values) < 3 or contexts < 2:
        return None
    return {'n': len(values), 'contexts': contexts, 'median': statistics.median(values)}


def learn_targets(pairs):
    clearances = [item['clearance'] for item in pairs]
    area_values = [item for item in pairs if item['area'] is not None]
    if not clearances or not area_values:
        return None
    global_area = statistics.median(item['area'] for item in area_values)
    by_pair, after, before = defaultdict(list), defaultdict(list), defaultdict(list)
    for item in area_values:
        by_pair[item['pair']].append(item)
        after[item['left']['ch']].append(item)
        before[item['right']['ch']].append(item)
    pair_stats = {key: stats for key, values in by_pair.items()
                  if (stats := supported_stats(values)) is not None}
    after_stats = {key: stats for key, values in after.items()
                   if (stats := supported_stats(values)) is not None}
    before_stats = {key: stats for key, values in before.items()
                    if (stats := supported_stats(values)) is not None}
    return {
        'clearance': statistics.median(clearances),
        'area': global_area,
        'pairs': pair_stats,
        'after': after_stats,
        'before': before_stats,
    }


def area_targets(profile, left, right):
    if profile is None:
        return {'B': None, 'C': None, 'D': None}
    base = profile['area']
    shifts = []
    for stats in (profile['after'].get(left), profile['before'].get(right)):
        if stats:
            shifts.append((stats['median'] - base) * stats['n'] / (stats['n'] + 8))
    side_target = base + (statistics.mean(shifts) if shifts else 0.0)
    pair = profile['pairs'].get(left + '>' + right)
    pair_target = side_target
    if pair:
        weight = pair['n'] / (pair['n'] + 8)
        pair_target += (pair['median'] - side_target) * weight
    return {'B': base, 'C': side_target, 'D': pair_target}


def predict_with_engine(samples):
    if not samples:
        return []
    process = subprocess.run(
        ['node', ENGINE],
        input=json.dumps(samples, separators=(',', ':')),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(process.stdout)


def percentile(values, p):
    values = sorted(values)
    if not values:
        return None
    index = p * (len(values) - 1)
    lo = int(index)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (index - lo)


def evaluate_writer(words, ratio, min_calibration_words):
    calibration = [word for word in words if not held_out(word['text'], ratio)]
    testing = [word for word in words if held_out(word['text'], ratio)]
    cal_contexts = {word['text'].casefold() for word in calibration}
    test_contexts = {word['text'].casefold() for word in testing}
    if len(cal_contexts) < min_calibration_words or cal_contexts & test_contexts:
        return None
    profile = learn_targets(collect_pairs(calibration))
    if profile is None:
        return None
    test_pairs = collect_pairs(testing)
    samples = []
    for item in test_pairs:
        samples.append({
            'left': item['left'],
            'right': item['right'],
            'clearance': profile['clearance'] * XH_EM,
            'areaTargets': {
                key: value * XH_EM if value is not None else None
                for key, value in area_targets(profile, item['left']['ch'], item['right']['ch']).items()
            },
        })
    predictions = predict_with_engine(samples)
    method_errors = defaultdict(list)
    side_supported = pair_supported = area_fallbacks = 0
    for item, prediction in zip(test_pairs, predictions):
        if profile['after'].get(item['left']['ch']) or profile['before'].get(item['right']['ch']):
            side_supported += 1
        if item['pair'] in profile['pairs']:
            pair_supported += 1
        if item['area_bands'] < MIN_AREA_BANDS:
            area_fallbacks += 1
        for method, predicted_x in prediction.items():
            method_errors[method].append((predicted_x - item['reference']) / XH_EM)
    if not method_errors['A']:
        return None
    methods = {
        method: {
            'mae_xheight': statistics.mean(abs(error) for error in errors),
            'bias_xheight': statistics.mean(errors),
            'p95_abs_error_xheight': percentile([abs(error) for error in errors], 0.95),
            'pairs': len(errors),
        }
        for method, errors in method_errors.items()
    }
    return {
        'calibration_words': len(cal_contexts),
        'test_words': len(test_contexts),
        'pairs': len(test_pairs),
        'side_supported_pairs': side_supported,
        'pair_supported_pairs': pair_supported,
        'area_band_fallbacks': area_fallbacks,
        'methods': methods,
    }


def bootstrap_differences(writer_results, repetitions=5000):
    rng = random.Random(23)
    rows = list(writer_results.values())
    comparisons = {'A-B': ('A', 'B'), 'A-D': ('A', 'D'), 'B-C': ('B', 'C'), 'C-D': ('C', 'D')}
    result = {}
    for name, (first, second) in comparisons.items():
        differences = [
            rows[index]['methods'][first]['mae_xheight'] - rows[index]['methods'][second]['mae_xheight']
            for index in range(len(rows))
        ]
        samples = [
            statistics.mean(rng.choice(differences) for _ in differences)
            for _ in range(repetitions)
        ]
        result[name] = {
            'mean_mae_difference_xheight': statistics.mean(differences),
            'writer_bootstrap_95pct': [percentile(samples, 0.025), percentile(samples, 0.975)],
            'interpretation': f'{first} minus {second}; positive means {second} has lower error',
        }
    return result


def summarize(words_by_writer, skipped, args):
    results = {}
    for writer, words in sorted(words_by_writer.items(), key=lambda item: int(item[0])):
        result = evaluate_writer(words, args.test_ratio, args.min_calibration_words)
        if result is not None:
            result['skipped_words_without_xheight_or_baseline'] = skipped[writer]
            results[writer] = result
    if len(results) < 2:
        raise ValueError('fewer than two writers have usable calibration and test words')
    methods = ('A', 'B', 'C', 'D')
    overall = {}
    for method in methods:
        values = [row['methods'][method]['mae_xheight'] for row in results.values()]
        overall[method] = {
            'macro_mae_xheight': statistics.mean(values),
            'macro_bias_xheight': statistics.mean(row['methods'][method]['bias_xheight'] for row in results.values()),
            'writers': len(values),
            'test_pairs': sum(row['methods'][method]['pairs'] for row in results.values()),
        }
    return {
        'dataset': {
            'name': 'CharLoc v3',
            'record': 'https://doi.org/10.5281/zenodo.21894406',
            'license': 'CC BY 4.0 record; archive README restricts use to non-commercial research',
            'annotation': 'character contour polygons from word images',
        },
        'method': {
            'A': 'writer-specific median contour clearance',
            'B': 'writer-specific global weighted white-area target',
            'C': 'B plus shrunk left/right character-side shifts',
            'D': 'C plus shrunk ordered-pair residual',
            'split': 'deterministic word-string holdout; case-insensitive duplicates stay together',
            'test_ratio': args.test_ratio,
            'min_calibration_word_contexts': args.min_calibration_words,
            'xheight_unit': 1,
        },
        'scope': {
            'writers_evaluated': sorted(words_by_writer, key=int),
            'writer_selection': 'all available writers' if args.writers is None else sorted(args.writers, key=int),
            'writer_styles': 'unfiltered; CharLoc includes block and cursive writers',
            'limitations': [
                'English word images only; this does not validate German-specific spacing.',
                'This measures reproduction of original horizontal glyph offsets, not human preference or legibility.',
                'CharLoc contour annotations are derived from localization labels, not pen trajectories.',
                'Writers are the statistical units; the writer bootstrap is exploratory with this small dataset.',
                'Word-boundary spacing is not measured.',
            ],
        },
        'overall': overall,
        'writer_results': results,
        'paired_writer_bootstrap': bootstrap_differences(results),
    }


def parse_writers(value):
    if value is None:
        return None
    writers = {part.strip() for part in value.split(',') if part.strip()}
    if not writers or any(not writer.isdigit() for writer in writers):
        raise argparse.ArgumentTypeError('writers must be comma-separated numeric IDs')
    return writers


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('dataset', help='path to the CharLoc v3 ZIP; no extraction required')
    parser.add_argument('--writers', type=parse_writers, help='optional comma-separated writer IDs')
    parser.add_argument('--test-ratio', type=float, default=0.2, help='held-out word-string fraction (default: 0.2)')
    parser.add_argument('--min-calibration-words', type=int, default=30)
    parser.add_argument('--out', help='write aggregate JSON results to this path')
    args = parser.parse_args()
    if not 0 < args.test_ratio < 1:
        parser.error('--test-ratio must be between 0 and 1')
    if args.min_calibration_words < 2:
        parser.error('--min-calibration-words must be at least 2')
    words, skipped = read_dataset(args.dataset, args.writers)
    result = summarize(words, skipped, args)
    print('method  macro MAE (x-height)  macro bias (x-height)  test pairs')
    for method, values in result['overall'].items():
        print(f'{method:>6}  {values["macro_mae_xheight"]:>20.4f}  '
              f'{values["macro_bias_xheight"]:>21.4f}  {values["test_pairs"]:>10}')
    for comparison, values in result['paired_writer_bootstrap'].items():
        low, high = values['writer_bootstrap_95pct']
        print(f'{comparison}: mean paired MAE difference {values["mean_mae_difference_xheight"]:.4f} '
              f'(writer-bootstrap 95% interval {low:.4f}..{high:.4f})')
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as output:
            json.dump(result, output, indent=2)
            output.write('\n')
        print(f'aggregate report written to {args.out}')


if __name__ == '__main__':
    main()
