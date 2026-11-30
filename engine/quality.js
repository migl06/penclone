// @ts-check

/**
 * @typedef {{type: string, severity: 'warning', page: number, line: number, message: string, nextAction: string,
 *   character?: string, word?: string, edges?: string[]}} Finding
 */

/**
 * Report detectable glyph-coverage and geometry issues without judging handwriting legibility.
 * @param {import('./layout.js').Document} doc
 * @returns {Finding[]}
 */
export function inspectDocument(doc) {
  /** @type {Finding[]} */
  const findings = [];
  const missing = { ...doc.missing };
  const substituted = { ...doc.substituted };

  doc.pages.forEach((page, pi) => page.lines.forEach((line, li) => {
    for (const character of line.text) {
      if (missing[character] > 0) {
        missing[character]--;
        findings.push({
          type: 'missing-character', severity: 'warning', page: pi + 1, line: li + 1, character,
          message: `Character ${JSON.stringify(character)} was left out.`,
          nextAction: 'Add it to the profile with a sample sheet or replace it in the source text.',
        });
      } else if (substituted[character] > 0) {
        substituted[character]--;
        findings.push({
          type: 'substituted-character', severity: 'warning', page: pi + 1, line: li + 1, character,
          message: `Character ${JSON.stringify(character)} was drawn with a look-alike.`,
          nextAction: 'Review the rendered character; add the original glyph or revise the source text.',
        });
      }
    }

    for (const word of line.overflow ?? []) {
      findings.push({
        type: 'line-overflow', severity: 'warning', page: pi + 1, line: li + 1, word,
        message: `Word ${JSON.stringify(word)} exceeds the available line width.`,
        nextAction: 'Shorten the word or use a wider page or smaller text size.',
      });
    }

    const edges = new Set();
    for (const stroke of line.strokes) {
      const radius = stroke.w / 2;
      for (const [x, y] of stroke.pts) {
        if (x - radius < 0) edges.add('left');
        if (x + radius > page.width) edges.add('right');
        if (y - radius < 0) edges.add('top');
        if (y + radius > page.height) edges.add('bottom');
      }
    }
    if (edges.size) {
      findings.push({
        type: 'clipped-ink', severity: 'warning', page: pi + 1, line: li + 1, edges: [...edges],
        message: `Ink reaches beyond the page ${[...edges].join(' and ')} edge${edges.size > 1 ? 's' : ''}.`,
        nextAction: 'Increase the margins, reduce the text size, or shorten the affected line.',
      });
    }
  }));
  return findings;
}
