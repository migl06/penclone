// @ts-check
/* PNG pages and previews: the engine's own SVG, rasterised by resvg compiled to WebAssembly (@resvg/resvg-wasm).
 * No poppler, no Python and no native library, so PNG output works wherever Node does (issue #78). Node only.
 * The SVG carries the same geometry, paper, pen and colour as the PDF; PNG output used to be made from the PDF by poppler. */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { toSVG } from './output.js';

let loading;

/** The resvg module, with its WebAssembly code loaded once. */
function resvg() {
  loading ??= (async () => {
    let lib;
    try {
      lib = await import('@resvg/resvg-wasm');
    } catch {
      throw new Error('PNG output needs the npm package @resvg/resvg-wasm (a dependency of penclone: run npm install); or choose pdf/svg');
    }
    await lib.initWasm(readFileSync(createRequire(import.meta.url).resolve('@resvg/resvg-wasm/index_bg.wasm')));
    return lib;
  })();
  loading.catch(() => { loading = undefined; });
  return loading;
}

/**
 * PNG bytes of pages of a document.
 * @param {import('./layout.js').Document} doc
 * @param {import('./output.js').Style} style same options as the SVG and PDF writers
 * @param {number} dpi
 * @param {number[]} [which] 0-based page numbers; default all
 * @returns {Promise<Uint8Array[]>}
 */
export async function pagesToPng(doc, style, dpi, which = doc.pages.map((_, i) => i)) {
  const { Resvg } = await resvg();
  return which.map((i) => {
    const page = doc.pages[i];
    const [svg] = toSVG({ ...doc, pages: [page] }, style);
    const width = Math.max(1, Math.ceil((page.width / 25.4) * dpi - 1e-3));
    return new Resvg(svg, { fitTo: { mode: 'width', value: width } }).render().asPng();
  });
}

/** PNG bytes of one page (for previews in MCP answers). */
export async function previewPng(doc, style, page = 1, dpi = 80) {
  return (await pagesToPng(doc, style, dpi, [page - 1]))[0];
}
