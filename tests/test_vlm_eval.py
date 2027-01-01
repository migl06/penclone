"""Scoring and privacy boundary for the local VLM research runner (#75)."""
import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from PIL import Image
from io import BytesIO

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'research'))
import vlm_eval as V  # noqa: E402
import vlm_prepare as P  # noqa: E402


assert V.endpoint_is_local('http://127.0.0.1:1234/v1/chat/completions')
assert V.endpoint_is_local('http://[::1]:1234/v1/chat/completions')
assert V.endpoint_is_local('http://localhost:1234/v1/chat/completions')
assert not V.endpoint_is_local('https://example.com/v1/chat/completions')
assert not V.endpoint_is_local('file:///tmp/api')
assert abs(V.pearson([1, 2, 3], [2, 4, 6]) - 1) < 1e-12
assert V.pearson([1], [1]) is None


def png(value):
    out = BytesIO()
    Image.new('L', (2, 2), value).save(out, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()


with tempfile.TemporaryDirectory() as tmp:
    folder = os.path.join(tmp, 'F1')
    output = os.path.join(tmp, 'out')
    os.makedirs(folder)
    with open(os.path.join(folder, 'test.html'), 'w', encoding='utf-8') as f:
        f.write('const TEST="x",ITEMS=' + json.dumps([{'id': 'q01', 'a': png(0), 'b': png(255)}]) + ';let ans={};')
    with open(os.path.join(folder, 'key.json'), 'w', encoding='utf-8') as f:
        json.dump({'q01': {'real': 'b', 'text': 'private prompt'}}, f)
    cases = P.read_test(folder, 'F1', output)
    assert cases == [{'id': 'F1-q01', 'role': 'rater', 'condition': 'F1', 'writer_accuracy': 0.9,
                      'a': 'images/F1/q01_a.png', 'b': 'images/F1/q01_b.png', 'real': 'b'}]
    assert os.path.isfile(os.path.join(output, cases[0]['a']))

received = []


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        received.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        data = json.dumps({'choices': [{'message': {'content': '{"choice":"A"}'}}]}).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


with tempfile.TemporaryDirectory() as tmp:
    for name in ('a.png', 'b.png'):
        with open(os.path.join(tmp, name), 'wb') as f:
            f.write(name.encode())
    task = {'case': {'role': 'rater', 'a': 'a.png', 'b': 'b.png'}, 'order': 'forward'}
    message = V.message_for(task, tmp, {'rater': 'compare'})
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            endpoint = f'http://127.0.0.1:{server.server_port}/v1/chat/completions'
            assert V.call_model(endpoint, 'synthetic-model', message) == '{"choice":"A"}'
        finally:
            server.shutdown()
            worker.join()
    request = received[0]
    assert request['model'] == 'synthetic-model' and request['temperature'] == 0
    images = [item['image_url']['url'] for item in request['messages'][0]['content'] if item['type'] == 'image_url']
    assert [base64.b64decode(url.split(',', 1)[1]) for url in images] == [b'a.png', b'b.png']

cases = [
    {'id': 'pair', 'role': 'rater', 'condition': 'F1', 'writer_accuracy': 0.9,
     'a': 'a.png', 'b': 'b.png', 'real': 'a'},
    {'id': 'same', 'role': 'rater', 'kind': 'real-real', 'a': 'a.png', 'b': 'b.png'},
    {'id': 'line', 'role': 'defect', 'image': 'line.png', 'is_real': False,
     'truth': [{'word': 'Hallo', 'class': 'overlap'}],
     'counter_truth': [{'word': 'Hallo', 'class': 'overlap'}]},
    {'id': 'clean-real', 'role': 'defect', 'image': 'real.png', 'is_real': True, 'truth': [], 'counter_truth': []},
    {'id': 'word', 'role': 'reroll', 'candidates': [
        {'id': 'x', 'image': 'x.png', 'counter_score': 0},
        {'id': 'y', 'image': 'y.png', 'counter_score': 1},
    ]},
]
rows = [
    {'id': 'pair', 'role': 'rater', 'repeat': 0, 'order': 'forward', 'parsed': {'choice': 'A'}},
    {'id': 'pair', 'role': 'rater', 'repeat': 0, 'order': 'reverse', 'parsed': {'choice': 'B'}},
    {'id': 'same', 'role': 'rater', 'repeat': 0, 'order': 'forward', 'parsed': {'choice': 'A'}},
    {'id': 'same', 'role': 'rater', 'repeat': 0, 'order': 'reverse', 'parsed': {'choice': 'A'}},
    {'id': 'line', 'role': 'defect', 'repeat': 0, 'order': 'single',
     'parsed': {'defects': [{'word': 'Hallo', 'class': 'overlap'}]}},
    {'id': 'clean-real', 'role': 'defect', 'repeat': 0, 'order': 'single',
     'parsed': {'defects': [{'word': 'Welt', 'class': 'gap'}]}},
    {'id': 'word', 'role': 'reroll', 'repeat': 0, 'order': [0, 1], 'parsed': {'choice': 'x'}},
]
result = V.score(cases, rows)
assert result['rater']['n'] == 2 and result['rater']['accuracy'] == 1
condition = result['rater']['by_condition']['F1']
assert condition['n'] == 2 and condition['accuracy'] == 1 and condition['writer_accuracy'] == 0.9
assert abs(condition['accuracy_minus_writer'] - 0.1) < 1e-12
assert result['rater']['writer_model_accuracy_pearson_r'] is None
assert result['rater']['position_consistency'] == 0.5 and result['rater']['real_real_pick_a'] == 0.5
assert result['defect']['writer_labels']['precision'] == 0.5 and result['defect']['writer_labels']['recall'] == 1
assert result['defect']['counters']['precision'] == 0.5 and result['defect']['counters']['recall'] == 1
assert result['defect']['real_false_alarm_rate'] == 1
assert result['reroll']['mean_counter_gain_vs_random'] == 0.5

print('VLM eval: local endpoint boundary and role scoring - OK')
