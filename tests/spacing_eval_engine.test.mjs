import test from 'node:test';
import assert from 'node:assert/strict';
import { evaluateSpacingPairs } from '../tools/spacing_eval_engine.mjs';

test('spacing evaluation delegates clearance and area placement to the renderer', () => {
  const leftL = Array(30).fill(null), leftR = Array(30).fill(null);
  const rightL = Array(30).fill(null), rightR = Array(30).fill(null);
  for (const index of [1, 2, 3]) {
    leftL[index] = rightL[index] = 0.2;
    leftR[index] = rightR[index] = 0.8;
  }
  const left = { ch: 'k', W: 1, L: leftL, R: leftR, pts: [], polys: [], w: 0 };
  const right = { ch: 'l', W: 1, L: rightL, R: rightR, pts: [], polys: [], w: 0 };
  const [result] = evaluateSpacingPairs([{
    left, right, clearance: 0.1, areaTargets: { B: 0.4, C: 0.5, D: 0.6 },
  }]);

  assert.ok(result.B > result.A);
  assert.ok(result.C > result.B);
  assert.ok(result.D > result.C);
});

test('area evaluation uses the measured-clearance fallback when profiles do not overlap enough bands', () => {
  const blank = Array(30).fill(null);
  const leftR = Array(30).fill(null), rightL = Array(30).fill(null);
  leftR[1] = leftR[2] = 0.8;
  rightL[1] = rightL[2] = 0.2;
  const left = { ch: 'a', W: 1, L: blank, R: leftR, pts: [], polys: [], w: 0 };
  const right = { ch: 'b', W: 1, L: rightL, R: blank, pts: [], polys: [], w: 0 };
  const [result] = evaluateSpacingPairs([{
    left, right, clearance: 0.2, areaTargets: { B: 0.8, C: 0.9, D: 1.0 },
  }]);

  assert.equal(result.B, result.A);
  assert.equal(result.C, result.A);
  assert.equal(result.D, result.A);
});
