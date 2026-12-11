// Poppler is no longer used anywhere in what penclone ships (issue #78): PDFs are read with PDFium (pypdfium2) and PNG is
// made in Node (resvg). This fails when a call to one of its programs comes back, or when the dependency is not declared.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';

const ROOT = join(import.meta.dirname, '..');
const SHIPPED = ['bin', 'engine', 'lib', 'pipeline', 'tools'];

function* files(dir) {
  for (const name of readdirSync(dir)) {
    if (name === '__pycache__' || name === 'node_modules') continue;
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* files(p);
    else if (/\.(js|mjs|py)$/.test(name) || !name.includes('.')) yield p;
  }
}

test('no code that ships starts pdftocairo or pdftoppm', () => {
  const calls = [];
  for (const dir of SHIPPED) {
    for (const file of files(join(ROOT, dir))) {
      const text = readFileSync(file, 'utf8');
      if (/['"`](pdftocairo|pdftoppm)['"`]/.test(text)) calls.push(file.slice(ROOT.length + 1));
    }
  }
  assert.deepEqual(calls, []);
});

test('the PNG renderer and the PDF reader are declared as dependencies', () => {
  const pkg = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8'));
  assert.match(pkg.dependencies['@resvg/resvg-wasm'], /^\d+\.\d+\.\d+$/, 'pinned to one version');
  assert.match(readFileSync(join(ROOT, 'pipeline', 'requirements.txt'), 'utf8'), /^pypdfium2\b/m);
});
