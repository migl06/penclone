"""Run and score the three VLM roles in issue #75.

Input is a private JSON manifest. Images and raw model responses stay in the
local output directory; the public result contains aggregates only.

    python3 research/vlm_eval.py local/vlm-eval/cases.json --model MODEL

The endpoint defaults to an OpenAI-compatible server on localhost. A remote
endpoint is refused unless --allow-remote is given explicitly.
"""
import argparse
import base64
import ipaddress
import json
import math
import mimetypes
import os
import random
import urllib.parse
import urllib.request
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT_FILE = os.path.join(HERE, 'prompts', 'vlm-v1.json')
DEFAULT_ENDPOINT = 'http://127.0.0.1:1234/v1/chat/completions'
ROLES = {'rater', 'defect', 'reroll'}
DEFECT_CLASSES = {'wrong-letter', 'fragment', 'overlap', 'gap', 'punctuation', 'other'}


def load_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def image_url(path, root):
    full = path if os.path.isabs(path) else os.path.join(root, path)
    with open(full, 'rb') as f:
        raw = f.read()
    mime = mimetypes.guess_type(full)[0] or 'image/png'
    if mime not in ('image/png', 'image/jpeg', 'image/webp'):
        raise ValueError(f'unsupported image type: {mime}')
    return 'data:' + mime + ';base64,' + base64.b64encode(raw).decode('ascii')


def validate_case(case, index):
    label = f'cases[{index}]'
    if not isinstance(case, dict) or case.get('role') not in ROLES or not isinstance(case.get('id'), str):
        raise ValueError(f'{label}: expected an id and role in {sorted(ROLES)}')
    role = case['role']
    if role == 'rater':
        if not isinstance(case.get('a'), str) or not isinstance(case.get('b'), str):
            raise ValueError(f'{label}: rater needs image paths a and b')
        if case.get('kind', 'real-generated') not in ('real-generated', 'real-real'):
            raise ValueError(f'{label}: kind must be real-generated or real-real')
        if case.get('kind', 'real-generated') == 'real-generated' and case.get('real') not in ('a', 'b'):
            raise ValueError(f'{label}: real-generated needs real: a or b')
        if ('writer_accuracy' in case and
                (not isinstance(case['writer_accuracy'], (int, float)) or not 0 <= case['writer_accuracy'] <= 1)):
            raise ValueError(f'{label}: writer_accuracy must be between 0 and 1')
    elif role == 'defect':
        if (not isinstance(case.get('image'), str) or not isinstance(case.get('truth'), list)
                or not isinstance(case.get('counter_truth'), list)):
            raise ValueError(f'{label}: defect needs image, truth list, and counter_truth list')
        if not isinstance(case.get('is_real'), bool):
            raise ValueError(f'{label}: defect needs is_real boolean for false-alarm control')
        for field in ('truth', 'counter_truth'):
            for item in case[field]:
                if not isinstance(item, dict) or not isinstance(item.get('word'), str) or item.get('class') not in DEFECT_CLASSES:
                    raise ValueError(f'{label}: each {field} item needs word and a known class')
    else:
        if not isinstance(case.get('candidates'), list) or len(case['candidates']) < 2:
            raise ValueError(f'{label}: reroll needs at least two candidates')
        candidate_ids = []
        for item in case['candidates']:
            if not isinstance(item, dict) or not isinstance(item.get('id'), str) or not isinstance(item.get('image'), str):
                raise ValueError(f'{label}: each candidate needs id and image')
            if not isinstance(item.get('counter_score'), (int, float)) or not math.isfinite(item['counter_score']):
                raise ValueError(f'{label}: each candidate needs numeric counter_score from #62')
            candidate_ids.append(item['id'])
        if len(set(candidate_ids)) != len(candidate_ids):
            raise ValueError(f'{label}: candidate ids must be unique')


def parse_response(raw):
    s = raw.strip()
    if s.startswith('```'):
        s = s.split('\n', 1)[-1].rsplit('```', 1)[0].strip()
    return json.loads(s)


def endpoint_is_local(url):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ('http', 'https') or not p.hostname:
        return False
    try:
        return ipaddress.ip_address(p.hostname).is_loopback
    except ValueError:
        return p.hostname.casefold() == 'localhost'


def make_tasks(cases, repeats, rng):
    """Expand position swaps and repeated calls, preserving source identity."""
    tasks = []
    for c in cases:
        validate_case(c, len(tasks))
        for repeat in range(repeats):
            if c['role'] == 'rater':
                for order in ('forward', 'reverse'):
                    tasks.append({'case': c, 'repeat': repeat, 'order': order})
            elif c['role'] == 'reroll':
                indices = list(range(len(c['candidates'])))
                rng.shuffle(indices)
                tasks.append({'case': c, 'repeat': repeat, 'order': indices})
            else:
                tasks.append({'case': c, 'repeat': repeat, 'order': 'single'})
    return tasks


def message_for(task, root, prompts):
    case = task['case']
    role = case['role']
    content = [{'type': 'text', 'text': prompts[role]}]
    if role == 'rater':
        a, b = (case['a'], case['b']) if task['order'] == 'forward' else (case['b'], case['a'])
        content.extend([{'type': 'text', 'text': 'Image A:'}, {'type': 'image_url', 'image_url': {'url': image_url(a, root)}},
                        {'type': 'text', 'text': 'Image B:'}, {'type': 'image_url', 'image_url': {'url': image_url(b, root)}}])
    elif role == 'defect':
        content.extend([{'type': 'text', 'text': 'Image:'}, {'type': 'image_url', 'image_url': {'url': image_url(case['image'], root)}}])
    else:
        candidates = [case['candidates'][i] for i in task['order']]
        for candidate in candidates:
            content.extend([{'type': 'text', 'text': f'Candidate id {candidate["id"]}:'},
                             {'type': 'image_url', 'image_url': {'url': image_url(candidate['image'], root)}}])
    return {'role': 'user', 'content': content}


def call_model(endpoint, model, message, api_key=None, timeout=120):
    body = json.dumps({'model': model, 'temperature': 0, 'messages': [message]}).encode()
    headers = {'Content-Type': 'application/json'}
    if api_key:
        headers['Authorization'] = 'Bearer ' + api_key
    req = urllib.request.Request(endpoint, data=body, headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read())
    return data['choices'][0]['message']['content']


def stable_label(item):
    return (item.get('word', '').strip().casefold(), item.get('class', '').strip().casefold())


def score(cases, records):
    by_id = defaultdict(list)
    for row in records:
        by_id[row['id']].append(row)
    summaries = {}
    for role in sorted(ROLES):
        selected = [c for c in cases if c['role'] == role]
        if not selected:
            continue
        if role == 'rater':
            tested = correct = stable = pairs = 0
            controls_a = controls = 0
            by_condition = defaultdict(lambda: [0, 0])
            for c in selected:
                rows = by_id[c['id']]
                orientations = defaultdict(dict)
                for r in rows:
                    response = r['parsed']
                    choice = response.get('choice') if isinstance(response, dict) else None
                    if choice not in ('A', 'B'):
                        continue
                    if r['order'] == 'reverse':
                        choice = 'b' if choice == 'A' else 'a'
                    else:
                        choice = choice.lower()
                    orientations[r['repeat']][r['order']] = choice
                    if c.get('kind', 'real-generated') == 'real-generated':
                        tested += 1
                        correct += choice == c['real']
                        name = c.get('condition', 'unspecified')
                        by_condition[name][0] += 1
                        by_condition[name][1] += choice == c['real']
                    else:
                        controls += 1
                        controls_a += choice == 'a'
                for out in orientations.values():
                    if 'forward' in out and 'reverse' in out:
                        pairs += 1
                        stable += out['forward'] == out['reverse']
            condition_results = {}
            for name, counts in sorted(by_condition.items()):
                writer_values = {c['writer_accuracy'] for c in selected
                                 if c.get('condition', 'unspecified') == name and 'writer_accuracy' in c}
                model_accuracy = counts[1] / counts[0]
                writer_accuracy = next(iter(writer_values)) if len(writer_values) == 1 else None
                condition_results[name] = {'n': counts[0], 'accuracy': model_accuracy,
                                           'writer_accuracy': writer_accuracy,
                                           'accuracy_minus_writer': model_accuracy - writer_accuracy if writer_accuracy is not None else None}
            correlations = [(v['accuracy'], v['writer_accuracy']) for v in condition_results.values()
                            if v['writer_accuracy'] is not None]
            correlation = pearson([x for x, _ in correlations], [y for _, y in correlations])
            summaries[role] = {'n': tested, 'accuracy': correct / tested if tested else None,
                               'by_condition': condition_results,
                               'writer_model_accuracy_pearson_r': correlation,
                               'position_consistency_n': pairs, 'position_consistency': stable / pairs if pairs else None,
                               'real_real_n': controls, 'real_real_pick_a': controls_a / controls if controls else None}
        elif role == 'defect':
            wtp = wfp = wfn = ctp = cfp = cfn = real_fp = real_n = cases_n = 0
            for c in selected:
                rows = by_id[c['id']]
                cases_n += 1
                for r in rows:
                    parsed = r['parsed']
                    pred_items = parsed.get('defects', []) if isinstance(parsed, dict) else []
                    pred = {stable_label(x) for x in pred_items if isinstance(x, dict)}
                    truth = {stable_label(x) for x in c['truth']}
                    counter_truth = {stable_label(x) for x in c['counter_truth']}
                    wtp += len(pred & truth)
                    wfp += len(pred - truth)
                    wfn += len(truth - pred)
                    ctp += len(pred & counter_truth)
                    cfp += len(pred - counter_truth)
                    cfn += len(counter_truth - pred)
                    if c['is_real']:
                        real_n += 1
                        real_fp += bool(pred)
            summaries[role] = {'cases': cases_n,
                               'writer_labels': {'precision': wtp / (wtp + wfp) if wtp + wfp else None,
                                                 'recall': wtp / (wtp + wfn) if wtp + wfn else None},
                               'counters': {'precision': ctp / (ctp + cfp) if ctp + cfp else None,
                                            'recall': ctp / (ctp + cfn) if ctp + cfn else None},
                               'real_false_alarm_rate': real_fp / real_n if real_n else None,
                               'writer_truth_defects': wtp + wfn,
                               'counter_truth_defects': ctp + cfn,
                               'predicted_defects': wtp + wfp}
        else:
            diff = 0.0
            n = picked = 0
            position_n = position_stable = 0
            for c in selected:
                candidate_scores = {x['id']: float(x['counter_score']) for x in c['candidates']}
                rows = by_id[c['id']]
                picks = []
                for r in rows:
                    parsed = r['parsed']
                    choice = parsed.get('choice') if isinstance(parsed, dict) else None
                    if choice in candidate_scores:
                        picks.append((r['order'], choice))
                        diff += sum(candidate_scores.values()) / len(candidate_scores) - candidate_scores[choice]
                        n += 1
                        picked += 1
                if len(picks) >= 2:
                    position_n += 1
                    position_stable += picks[0][1] == picks[1][1]
            summaries[role] = {'n': n, 'mean_counter_gain_vs_random': diff / n if n else None,
                               'position_consistency_n': position_n,
                               'position_consistency': position_stable / position_n if position_n else None}
    return summaries


def pearson(xs, ys):
    if len(xs) < 2:
        return None
    xbar, ybar = sum(xs) / len(xs), sum(ys) / len(ys)
    xx = sum((x - xbar) ** 2 for x in xs)
    yy = sum((y - ybar) ** 2 for y in ys)
    if not xx or not yy:
        return None
    return sum((x - xbar) * (y - ybar) for x, y in zip(xs, ys)) / math.sqrt(xx * yy)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('input', help='private JSON manifest with local image paths and labels')
    ap.add_argument('--endpoint', default=DEFAULT_ENDPOINT)
    ap.add_argument('--model', action='append', required=True, help='model id; repeat for each model')
    ap.add_argument('--runs', type=int, default=2, help='repeat every case to measure stability')
    ap.add_argument('--seed', type=int, default=75)
    ap.add_argument('--allow-remote', action='store_true', help='explicitly permit sending images to a non-local endpoint')
    ap.add_argument('--api-key-env', default='VLMEVAL_API_KEY', help='environment variable for optional bearer token')
    ap.add_argument('--out-dir', default=os.path.join('local', 'vlm-eval'))
    a = ap.parse_args(argv)
    if a.runs < 1:
        ap.error('--runs must be at least one')
    local_endpoint = endpoint_is_local(a.endpoint)
    if not local_endpoint and not a.allow_remote:
        ap.error('remote endpoint refused; inspect its privacy terms and pass --allow-remote only with explicit approval')
    if not local_endpoint and urllib.parse.urlparse(a.endpoint).scheme != 'https':
        ap.error('remote endpoints must use HTTPS')
    manifest_path = os.path.abspath(a.input)
    manifest = load_json(manifest_path)
    cases = manifest.get('cases') if isinstance(manifest, dict) else None
    if not isinstance(cases, list) or not cases:
        ap.error('input must be a JSON object with a non-empty cases list')
    for i, case in enumerate(cases):
        validate_case(case, i)
    if len({case['id'] for case in cases}) != len(cases):
        ap.error('case ids must be unique')
    prompts = load_json(PROMPT_FILE)
    root = os.path.dirname(manifest_path)
    os.makedirs(a.out_dir, exist_ok=True)
    api_key = os.environ.get(a.api_key_env)
    rng = random.Random(a.seed)
    tasks = make_tasks(cases, a.runs, rng)
    private = {}
    public = {'prompt_version': prompts['version'], 'endpoint_local': local_endpoint, 'runs': a.runs,
              'seed': a.seed, 'models': {}}
    for model in a.model:
        records = []
        for i, task in enumerate(tasks, 1):
            raw = call_model(a.endpoint, model, message_for(task, root, prompts), api_key)
            try:
                parsed = parse_response(raw)
            except (ValueError, json.JSONDecodeError):
                parsed = None
            row = {'id': task['case']['id'], 'role': task['case']['role'], 'repeat': task['repeat'],
                   'order': task['order'], 'parsed': parsed}
            records.append(row)
            private.setdefault(model, []).append({**row, 'raw': raw})
            print(f'{model}: {i}/{len(tasks)}', flush=True)
        public['models'][model] = {'calls': len(records), 'parse_errors': sum(row['parsed'] is None for row in records),
                                   'roles': score(cases, records)}
    raw_path = os.path.join(a.out_dir, 'raw-private.json')
    metrics_path = os.path.join(a.out_dir, 'metrics.json')
    with open(raw_path, 'w', encoding='utf-8') as f:
        json.dump(private, f, indent=2, ensure_ascii=False)
    with open(metrics_path, 'w', encoding='utf-8') as f:
        json.dump(public, f, indent=2)
    print(json.dumps(public, indent=2))
    print(f'private raw responses: {raw_path}\naggregate metrics: {metrics_path}')


if __name__ == '__main__':
    main()
