"""Check that a file penclone wrote parses as what its extension says. Exit 1 with a message when it does not.

Usage: python3 check_file.py FILE...
PDF pages are rasterised with pdftoppm (poppler), the same way penclone's PNG output is made.
"""
import gzip
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image


def check(path):
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise ValueError('missing or empty')
    ext = path.rsplit('.', 1)[-1].lower()
    if ext == 'pdf':
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(['pdftoppm', '-r', '30', '-png', path, os.path.join(d, 'p')], check=True, capture_output=True)
            if not os.listdir(d):
                raise ValueError('pdftoppm produced no page')
    elif ext == 'svg':
        if not ET.parse(path).getroot().tag.endswith('svg'):
            raise ValueError('not an SVG document')
    elif ext == 'inkml':
        if not ET.parse(path).getroot().tag.endswith('ink'):
            raise ValueError('not an InkML document')
    elif ext == 'xopp':
        with gzip.open(path, 'rb') as f:
            ET.fromstring(f.read())
    elif ext == 'excalidraw':
        with open(path, encoding='utf-8') as f:
            if json.load(f).get('type') != 'excalidraw':
                raise ValueError('not an excalidraw scene')
    elif ext == 'png':
        with Image.open(path) as im:
            im.load()
    elif ext == 'zip':
        import zipfile
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                raise ValueError('corrupt zip')
    else:
        raise ValueError(f'no check for .{ext}')


if __name__ == '__main__':
    failed = 0
    for p in sys.argv[1:]:
        try:
            check(p)
        except Exception as e:  # noqa: BLE001 - any parse error is a failed check
            print(f'{p}: {e}', file=sys.stderr)
            failed = 1
    sys.exit(failed)
