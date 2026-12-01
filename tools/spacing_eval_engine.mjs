import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { place } from '../engine/shape.js';

function placePair(left, right, clearance, areaTarget) {
  const options = {
    clear: [undefined, areaTarget ?? clearance],
    joined: [false, false],
    area: [false, areaTarget !== null && areaTarget !== undefined],
    fallbackClear: [undefined, clearance],
  };
  return place([left, right], options)[1].x;
}

export function evaluateSpacingPairs(samples) {
  return samples.map(({ left, right, clearance, areaTargets }) => ({
    A: placePair(left, right, clearance, null),
    B: placePair(left, right, clearance, areaTargets.B),
    C: placePair(left, right, clearance, areaTargets.C),
    D: placePair(left, right, clearance, areaTargets.D),
  }));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const samples = JSON.parse(readFileSync(0, 'utf8'));
  process.stdout.write(JSON.stringify(evaluateSpacingPairs(samples)));
}
