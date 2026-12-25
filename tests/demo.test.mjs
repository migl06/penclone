// The demo files of the README and the project page (#25): only the known files, with the source of the letters, vector only, and linked.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { gunzipSync } from 'node:zlib';

const root = new URL('../', import.meta.url);
const read = (p) => readFileSync(new URL(p, root), 'utf8');
const SVG = ['card.svg', 'edit.svg', 'hero.svg', 'study-note.svg'];

test('site/demo holds only the generated files', () => {
  assert.deepEqual(readdirSync(new URL('site/demo/', root)).sort(), ['README.md', ...SVG, 'study-note.xopp'].sort());
});

test('demo pictures name the source of their letters, hold strokes only and load nothing', () => {
  for (const f of SVG) {
    const s = read(`site/demo/${f}`);
    assert.ok(s.includes('UJI Pen Characters') && s.includes('CC BY 4.0'), f);
    assert.ok(/<title>[^<]+<\/title>/.test(s), `${f}: no title`);
    assert.ok(!/<(image|script|foreignObject|use)\b|\bhref=|url\(|data:/i.test(s), `${f}: embeds something`);
    assert.ok((s.match(/<path/g) || []).length > 5, `${f}: no strokes`);
    assert.ok(s.length < 150_000, `${f}: too large for a README`);
  }
  assert.match(read('site/demo/edit.svg'), /prefers-reduced-motion/);
});

test('the Xournal++ demo is editable ink', () => {
  const x = gunzipSync(readFileSync(new URL('site/demo/study-note.xopp', root))).toString();
  assert.ok((x.match(/<stroke /g) || []).length > 200);
});

test('README and project page show the demo and credit the data set', () => {
  const readme = read('README.md'), page = read('site/index.html');
  for (const f of [...SVG, 'study-note.xopp']) {
    assert.ok(readme.includes(`https://migl06.github.io/penclone/demo/${f}`), `README: ${f}`);
    assert.ok(page.includes(`"demo/${f}"`), `site: ${f}`);
  }
  for (const t of [readme, page]) assert.match(t, /UJI Pen Characters[\s\S]{0,200}CC BY 4\.0/);
});
