// @ts-check
import { layout } from './layout.js';

/**
 * Replace one word in a single-line penclone document without moving any other word.
 * Pass the same glyph library and layout options used to create `doc`.
 *
 * @param {import('./layout.js').Document} doc
 * @param {import('./glyphs.js').Library} lib
 * @param {number} wordIndex
 * @param {string} replacement
 * @param {Parameters<typeof layout>[2]} [options]
 * @returns {{document: import('./layout.js').Document, previousDocument: import('./layout.js').Document}}
 */
export function replaceWord(doc, lib, wordIndex, replacement, options = {}) {
  const page = doc.pages.length === 1 ? doc.pages[0] : null;
  const line = page?.lines.length === 1 ? page.lines[0] : null;
  if (!line || !line.words?.length || line.overflow?.length || doc.overflow.length || doc.unplaced.length) {
    throw new Error('word editing currently requires one complete, unbroken generated line');
  }
  if (!Number.isInteger(wordIndex) || wordIndex < 0 || wordIndex >= line.words.length) {
    throw new Error('word index is outside the generated line');
  }
  if (!replacement || replacement.trim() !== replacement || /\s/u.test(replacement)) {
    throw new Error('replacement must be exactly one non-empty word');
  }

  const text = line.words.map((word, i) => i === wordIndex ? replacement : word.text).join(' ');
  const candidate = layout(lib, text, options);
  const candidatePage = candidate.pages.length === 1 ? candidate.pages[0] : null;
  const candidateLine = candidatePage?.lines.length === 1 ? candidatePage.lines[0] : null;
  if (!candidateLine || candidateLine.words.length !== line.words.length
      || candidateLine.words[wordIndex]?.text !== replacement) {
    throw new Error('replacement does not fit on the existing line');
  }
  if (candidate.overflow.length || candidate.unplaced.length) {
    throw new Error('replacement does not fit on the existing line');
  }
  const newWord = candidateLine.words[wordIndex];
  if (newWord.missing.length || newWord.substituted.length) {
    throw new Error('replacement contains unsupported characters; the document was not changed');
  }

  const rightEdge = wordIndex + 1 < line.words.length
    ? line.words[wordIndex + 1].x
    : line.startX + line.availableWidth;
  if (newWord.x + newWord.advance > rightEdge + 1e-9) {
    throw new Error('replacement does not fit in the available space before the next word');
  }

  const words = line.words.slice();
  words[wordIndex] = newWord;
  const editedLine = {
    ...line,
    text: words.map((word) => word.text).join(' '),
    words,
    strokes: words.flatMap((word) => word.strokes),
  };
  const editedPage = { ...page, lines: [editedLine] };
  const editedDocument = {
    ...doc,
    pages: [editedPage],
    missing: candidate.missing,
    substituted: candidate.substituted,
    overflow: candidate.overflow,
    unplaced: candidate.unplaced,
  };

  return { document: editedDocument, previousDocument: doc };
}

/** Return the exact pre-edit document from a `replaceWord` result. */
export function undoWordEdit(edit) {
  if (!edit?.previousDocument) throw new Error('word edit has no undo state');
  return edit.previousDocument;
}
