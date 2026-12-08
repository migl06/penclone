import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { loadLibrary, render, inspectDocument, outline } from '../engine/index.js';
import { IPAD } from '../engine/pens.js';

function clamp(lo, hi, value) {
  return Math.max(lo, Math.min(hi, value));
}

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

function strokeLengthMm(pts) {
  let total = 0;
  for (let i = 1; i < pts.length; i++) {
    total += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  }
  return total;
}

function outlineWidths(pts, w, thinning) {
  const saved = IPAD.thinning;
  try {
    IPAD.thinning = thinning;
    const poly = outline(pts, w);
    if (!poly.length) return [];
    const half = Math.floor(poly.length / 2);
    const widths = [];
    for (let i = 0; i < half; i++) {
      const a = poly[i];
      const b = poly[poly.length - 1 - i];
      widths.push(Math.hypot(a[0] - b[0], a[1] - b[1]));
    }
    return widths;
  } finally {
    IPAD.thinning = saved;
  }
}

function summarizeDocument(doc, { widthScale = 1, thinning = IPAD.thinning } = {}) {
  const findings = inspectDocument(doc);
  const widths = [];
  const outlineHalfWidths = [];
  let strokeCount = 0;
  let totalLengthMm = 0;

  for (const page of doc.pages) {
    for (const line of page.lines) {
      for (const stroke of line.strokes) {
        const w = stroke.w * widthScale;
        strokeCount += 1;
        totalLengthMm += strokeLengthMm(stroke.pts);
        widths.push(w);
        const ow = outlineWidths(stroke.pts, w, thinning);
        for (const val of ow) outlineHalfWidths.push(val);
      }
    }
  }

  const xhMm = doc.sizeMm ? doc.sizeMm * 0.42 : 2.52;
  const minW = widths.length ? Math.min(...widths) : 0;
  const maxW = widths.length ? Math.max(...widths) : 0;
  const medW = median(widths) ?? 0;

  return {
    pages: doc.pages.length,
    strokes: strokeCount,
    total_ink_length_mm: +totalLengthMm.toFixed(3),
    stroke_width_min_mm: +minW.toFixed(4),
    stroke_width_median_mm: +medW.toFixed(4),
    stroke_width_max_mm: +maxW.toFixed(4),
    min_width_to_xheight_ratio: +(minW / xhMm).toFixed(4),
    max_width_to_xheight_ratio: +(maxW / xhMm).toFixed(4),
    outline_width_min_mm: outlineHalfWidths.length ? +Math.min(...outlineHalfWidths).toFixed(4) : 0,
    outline_width_max_mm: outlineHalfWidths.length ? +Math.max(...outlineHalfWidths).toFixed(4) : 0,
    finding_count: findings.length,
    finding_types: findings.reduce((acc, f) => {
      acc[f.type] = (acc[f.type] || 0) + 1;
      return acc;
    }, {}),
  };
}

export function evaluateMotionCandidates({ glyphs, text, layout = null, sizeMm = 6, seed = 1, candidates = {} }) {
  const lib = loadLibrary(glyphs);
  const doc = render(lib, text, { sizeMm, seed, measured: layout || undefined });
  const baseline = summarizeDocument(doc, { widthScale: 1, thinning: IPAD.thinning });

  const results = { baseline };

  if (candidates.pressure_width) {
    const scale = clamp(0.75, 1.35, Number(candidates.pressure_width.width_scale ?? 1));
    const cand = summarizeDocument(doc, { widthScale: scale, thinning: IPAD.thinning });
    results.pressure_width = {
      ...cand,
      width_scale: +scale.toFixed(4),
      delta_finding_count: cand.finding_count - baseline.finding_count,
      delta_median_width_mm: +(cand.stroke_width_median_mm - baseline.stroke_width_median_mm).toFixed(4),
    };
  }

  if (candidates.speed_thinning) {
    const thinning = clamp(0.25, 0.65, Number(candidates.speed_thinning.thinning ?? IPAD.thinning));
    const cand = summarizeDocument(doc, { widthScale: 1, thinning });
    results.speed_thinning = {
      ...cand,
      thinning: +thinning.toFixed(4),
      delta_finding_count: cand.finding_count - baseline.finding_count,
      delta_outline_min_mm: +(cand.outline_width_min_mm - baseline.outline_width_min_mm).toFixed(4),
      delta_outline_max_mm: +(cand.outline_width_max_mm - baseline.outline_width_max_mm).toFixed(4),
    };
  }

  return results;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const payload = JSON.parse(readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(evaluateMotionCandidates(payload)));
}
