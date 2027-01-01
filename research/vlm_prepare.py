"""Copy local blind-test pairs into a private image manifest for #75."""
import argparse
import base64
import json
import os
import re

DEFAULT_ROOT = os.path.join(os.environ.get('PENCLONE_RESEARCH_CACHE', os.path.expanduser('~/.cache/penclone-research')), 'blind')
WRITER_ACCURACY = {'F1': 18 / 20, 'H3': 19 / 20, 'J2': 17 / 20}


def read_test(folder, condition, out_root):
    with open(os.path.join(folder, 'test.html'), encoding='utf-8') as f:
        html = f.read()
    match = re.search(r'ITEMS=(\[.*?\]);', html, re.DOTALL)
    if not match:
        raise ValueError(f'could not read blind-test images in {folder}')
    items = json.loads(match.group(1))
    with open(os.path.join(folder, 'key.json'), encoding='utf-8') as f:
        keys = json.load(f)
    if {item.get('id') for item in items} != set(keys):
        raise ValueError(f'images and private answer key do not match in {folder}')
    cases = []
    for item in items:
        qid = item['id']
        key = keys[qid]
        paths = {}
        for side in ('a', 'b'):
            data = item.get(side, '')
            if not isinstance(data, str):
                raise ValueError(f'{folder}/{qid}: expected an embedded PNG')
            encoded = data.split(',', 1)[1] if data.startswith('data:image/png;base64,') else data
            raw = base64.b64decode(encoded, validate=True)
            if not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError(f'{folder}/{qid}: embedded image is not a PNG')
            rel = os.path.join('images', condition, qid + '_' + side + '.png')
            path = os.path.join(out_root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'wb') as f:
                f.write(raw)
            paths[side] = rel
        case = {'id': condition + '-' + qid, 'role': 'rater', 'condition': condition,
                'a': paths['a'], 'b': paths['b']}
        if condition in WRITER_ACCURACY:
            case['writer_accuracy'] = WRITER_ACCURACY[condition]
        if key.get('version') == 'real':
            case['kind'] = 'real-real'
        else:
            if key.get('real') not in ('a', 'b'):
                raise ValueError(f'{folder}/{qid}: answer key has no real side')
            case['real'] = key['real']
        cases.append(case)
    return cases


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--blind-root', default=DEFAULT_ROOT)
    ap.add_argument('--conditions', default='F1,H3,J2')
    ap.add_argument('--out', default=os.path.join('local', 'vlm-eval', 'cases.json'))
    a = ap.parse_args(argv)
    out = os.path.abspath(a.out)
    root = os.path.abspath(a.blind_root)
    cases = []
    for condition in a.conditions.split(','):
        if not condition or not re.fullmatch(r'[A-Za-z0-9._-]+', condition):
            ap.error(f'invalid condition name: {condition!r}')
        cases.extend(read_test(os.path.join(root, condition), condition, os.path.dirname(out)))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump({'source': 'local blind-test cache', 'cases': cases}, f, indent=2)
    print(f'wrote {len(cases)} local rater cases for {a.conditions} to {out}')


if __name__ == '__main__':
    main()
