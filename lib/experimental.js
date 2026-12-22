// @ts-check
/* Experimental features are off by default (issue #67). PENCLONE_EXPERIMENTAL=1 (or --experimental on the command line)
 * turns them on. Code and tests of an opt-in feature stay; only the default path, `help`, the MCP tool list and the
 * docs show nothing but graduated features. One table here, so CLI, MCP and the tests say the same thing. */

/** @typedef {{name: string, limits: string, issue: number}} Feature */

/** @type {Record<string, Feature>} */
export const FEATURES = {
  habits: {
    name: 'handwriting habit review',
    limits: 'advisory only: it proposes candidate habits from your own samples, has not been validated with other writers and never changes the rendering',
    issue: 43,
  },
  'scan-import': {
    name: 'scanned sample import',
    limits: 'print handwriting only, centre lines are approximate, and a scan has no timing, pressure or tilt',
    issue: 4,
  },
  'notes-import': {
    name: 'import of your own notes',
    limits: 'print handwriting from a tablet with a text of what you wrote; lines that do not fit the text are skipped, and it has only been tested with synthetic handwriting',
    issue: 93,
  },
  'glyph-set-combined': {
    name: 'combined glyph set',
    limits: 'sentence letters, filled up from the character sheets; planned as the one default library, but not yet compared by raters',
    issue: 65,
  },
  'glyph-set-v3': {
    name: 'glyph set v3',
    limits: 'curated letters of the old alphabet sheet; the human comparisons are small and still tell it from your own writing',
    issue: 65,
  },
};

const ON = /^(1|true|yes|on)$/i;

/** Is the opt-in switch on? Read each time, so tests and `--experimental` can change it. */
export function experimentalEnabled(env = process.env) {
  return ON.test(String(env.PENCLONE_EXPERIMENTAL ?? '').trim());
}

/** `--experimental` on the command line is the same as PENCLONE_EXPERIMENTAL=1 for this run (child processes inherit it). */
export function takeExperimentalFlag(/** @type {string[]} */ argv) {
  const rest = argv.filter((a) => a !== '--experimental');
  if (rest.length !== argv.length) process.env.PENCLONE_EXPERIMENTAL = '1';
  return rest;
}

/** One line for a feature that is off: what it is, its limits, how to turn it on. */
export function experimentalMessage(/** @type {keyof typeof FEATURES} */ key) {
  const f = FEATURES[key];
  return `${f.name} is experimental and off by default (${f.limits}). To use it anyway, set PENCLONE_EXPERIMENTAL=1 (or add --experimental to the command).`;
}

/** Throw unless the opt-in switch is on. The error has `code` PENCLONE_EXPERIMENTAL, so callers can tell it from a failure. */
export function requireExperimental(/** @type {keyof typeof FEATURES} */ key) {
  if (experimentalEnabled()) return;
  throw Object.assign(new Error(experimentalMessage(key)), { code: 'PENCLONE_EXPERIMENTAL' });
}
