// @ts-check
/* Everything penclone can do, as functions. The command line (bin/penclone.js) and the MCP server (lib/mcp.js) are thin
 * layers over these, so nothing is possible in one interface but not in the other (docs/decisions.md §2, full parity).
 * Functions return plain objects and never print; errors are thrown with a message meant for the user. */
import { spawnSync } from 'node:child_process';
import { randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { basename, dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { hyphenator, inspectDocument, layout, LAYOUT, PAGES, PAPERS, PENS, hash, resolvePaper } from '../engine/index.js';
import {
  AUTO_GLYPH_SET,
  FORMATS, ensureDir, listProfileNames, loadGlyphFile, loadProfile, paperFromTemplate, profileDir, profileTemplates,
  profilesHome, readJson, readProfile, writeDocument, writeProfile,
} from '../engine/node.js';
import { experimentalEnabled, requireExperimental } from './experimental.js';
import { describeEnvironment, inspectEnvironment, needsOf, pythonCommand, requireEnvironment, setup } from './environment.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');

/** Characters a German text needs most often. */
export const BASIC_CHARS = 'abcdefghijklmnopqrstuvwxyzäöüßABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÜ0123456789.,:;!?-()„“\'"/%&+=€§@';

/** German letters that need 6 variants from written sheets; the other BASIC_CHARS need 3. */
export const FREQUENT_CHARS = 'enisratdhulcgmobwfkzpv';
/**
 * The two sets per sheet language (same values as pipeline/guided_sheet.py). status() suggests a character sheet for a
 * common character that is missing, and a guided sheet for those with too few variants.
 */
export const LANGUAGE_CHARS = {
  de: { common: BASIC_CHARS, frequent: FREQUENT_CHARS },
  en: { common: 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.,:;!?-()\'"/%&+=@$', frequent: 'etaoinsrhldcumfpgwyb' },
};
export const MIN_VARIANTS = { frequent: 6, other: 3 };
/** Written this often, and only this share became variants: more sentences will not help, a character sheet may. */
export const STUCK = { written: 12, share: 0.15 };

/**
 * Common characters with too few variants from the written sheets of a profile (sentences and character sheets):
 * `thin` need more sentences, `stuck` were written often but their cuts are nearly always rejected.
 * @returns {{thin: string, stuck: string}}
 */
export function thinCharacters(dir, sources = [], lang = 'de') {
  const { common, frequent } = LANGUAGE_CHARS[lang];
  const read = (...p) => (existsSync(join(dir, ...p)) ? readJson(join(dir, ...p)) : {});
  const cuts = read('glyphs-v2.json'), extra = read('glyphs-chars.json');
  const written = {};
  for (const s of sources) for (const l of read('samples', s.id, 'sheet.json').lines ?? []) for (const c of l.text) written[c] = (written[c] ?? 0) + 1;
  let thin = '', stuck = '';
  for (const c of common) {
    const n = cuts[c]?.length ?? 0, all = n + (extra[c]?.length ?? 0), min = frequent.includes(c) ? MIN_VARIANTS.frequent : MIN_VARIANTS.other;
    if (n < min && (written[c] ?? 0) >= STUCK.written && n < STUCK.share * written[c]) {
      if (all < MIN_VARIANTS.other) stuck += c;             // one character sheet gives three
    } else if (all < min) thin += c;
  }
  return { thin, stuck };
}

// ---------------------------------------------------------------- Python pipeline

/**
 * Run a pipeline script; returns its output. Checks first that Python and the packages that this
 * step needs are there, so a missing piece stops the command with one line and the fix before anything is changed.
 * Throws with the output when the script fails.
 */
export function python(script, args, { inherit = false } = {}) {
  requireEnvironment(needsOf(script, args));
  const cmd = pythonCommand();
  const r = spawnSync(cmd.exe, [...cmd.args, join(ROOT, script), ...args], {
    encoding: 'utf8', stdio: inherit ? 'inherit' : 'pipe',
    env: { ...process.env, PYTHONUTF8: '1' },     // Windows Python otherwise writes the console code page ("§" becomes "?") and reads files as cp1252
  });
  if (r.error) throw new Error(`could not start Python (${r.error.message}); run: penclone status`);
  const out = ((r.stdout ?? '') + (r.stderr ?? '')).trim();
  if (r.status) throw inherit ? Object.assign(new Error(`${script} exited with ${r.status}`), { quiet: true }) : new Error(out || `${script} failed`);
  return out;
}

// ---------------------------------------------------------------- files the user names

/** Text the user wants written, from a file or stdin ('-'). Anything but UTF-8 text (a PDF, a Word file) is refused by name. */
function readText(input) {
  if (input !== '-') needFile(input);
  const what = input === '-' ? 'the text on stdin' : input;
  let text;
  try { text = new TextDecoder('utf-8', { fatal: true }).decode(readFileSync(input === '-' ? 0 : input)); } catch { text = '\0'; }
  if (text.includes('\0')) throw new Error(`${what} is not plain text; save it as a text file (.txt, UTF-8) and use that`);
  if (!text.trim()) throw new Error(`${what} is empty: there is nothing to write`);
  return text;
}

function needFile(file) {
  if (!existsSync(file)) throw new Error(`file not found: ${file}`);
  if (statSync(file).isDirectory()) throw new Error(`${file} is a folder, not a file`);
}

/** Stop before any work when the folder of an output file does not exist. */
function needFolderOf(out) {
  const dir = dirname(resolve(out));
  if (!existsSync(dir)) throw new Error(`the folder ${dir} does not exist; create it first or choose another place for ${basename(out)}`);
}

/** A JSON file the user names; `what` says what it should have been. */
function readUserJson(file, what) {
  needFile(file);
  try { return readJson(file); } catch { throw new Error(`${file} is not ${what}`); }
}

/** Profile names are folder names: nothing that leaves or nests in the profiles folder (same rule as pipeline/profiles.py). */
export function checkProfileName(name) {
  if (typeof name !== 'string' || !/^[^\s.\-/\\:*?"<>|\p{Cc}]([^/\\:*?"<>|\p{Cc}]*[^\s./\\:*?"<>|\p{Cc}])?$/u.test(name)) {
    throw new Error(`name: "${name ?? ''}" cannot be a profile name; use letters and digits, for example me or my-notes`);
  }
}

// ---------------------------------------------------------------- options

/** Length in mm from a number or "8", "8mm", "0.8cm", "0.3in", "20pt". */
export function mm(v, what = 'length') {
  if (typeof v === 'number') return v;
  const text = String(v).trim();
  let end = 0;
  if (text[end] === '-') end++;
  const integerStart = end;
  while (text.charCodeAt(end) >= 48 && text.charCodeAt(end) <= 57) end++;
  if (end === integerStart) throw new Error(`${what}: not a length: ${v}`);
  if (text[end] === '.' || text[end] === ',') {
    end++;
    const fractionStart = end;
    while (text.charCodeAt(end) >= 48 && text.charCodeAt(end) <= 57) end++;
    if (end === fractionStart) throw new Error(`${what}: not a length: ${v}`);
  }
  const unit = text.slice(end).trim().toLowerCase();
  const scale = unit === '' || unit === 'mm' ? 1
    : unit === 'cm' ? 10
      : unit === 'in' ? 25.4
        : unit === 'pt' ? 25.4 / 72
          : null;
  if (scale === null) throw new Error(`${what}: not a length: ${v}`);
  return Number(text.slice(0, end).replace(',', '.')) * scale;
}

/** A length greater than 0; with `zero`, 0 is allowed too. */
function size(v, what, { zero = false } = {}) {
  const x = mm(v, what);
  if (!Number.isFinite(x) || x < 0 || (x === 0 && !zero)) throw new Error(`${what}: must be ${zero ? '0 or more' : 'more than 0'}, got ${v}`);
  return x;
}

/** Whether an option was given; 0 counts, so that it is checked instead of silently ignored. */
const given = (v) => v !== undefined && v !== null && v !== '';

function pageOpt(v) {
  if (Array.isArray(v)) return v.map((x) => size(x, 'page'));
  const text = String(v);
  const normalized = text.toLowerCase();
  if (PAGES[normalized]) return normalized;
  const separator = normalized.indexOf('x');
  if (separator <= 0 || separator === text.length - 1) {
    throw new Error(`page: use a4, a5, letter or WxH in mm, got ${v}`);
  }
  return [size(text.slice(0, separator), 'page'), size(text.slice(separator + 1), 'page')];
}

function marginOpt(v) {
  const a = Array.isArray(v) ? v : String(v).split(',');
  const x = a.map((s) => size(s, 'margin', { zero: true }));
  if (![1, 4].includes(x.length)) throw new Error('margin: one value or top,right,bottom,left');
  return x.length === 1 ? [x[0], x[0], x[0], x[0]] : x;
}

/** The handwriting: a profile (with preferences) or a glyph file. */
function source(o) {
  if (o.glyphs) return loadGlyphFile(o.glyphs, o.layoutFile);
  const name = o.profile ?? defaultProfile();
  if (o.glyphSet === 'v3') requireExperimental('glyph-set-v3');
  if (o.glyphSet === 'combined') {
    const has = (/** @type {string} */ file) => existsSync(join(profileDir(name), file));
    if (has('glyphs-v2.json') && !has('glyphs-combined.json')) {
      throw new Error(`the combined glyph set of ${name} is not built yet (run: penclone profile build ${name})`);
    }
  }
  return { ...loadProfile(name, { glyphSet: o.glyphSet }), name };
}

function correctionsOf(P) {
  if (!P) return [];
  if (P.corrections === undefined) return [];
  if (!Array.isArray(P.corrections)) throw new Error('profile corrections must be a list');
  for (const c of P.corrections) {
    if (!c || typeof c.id !== 'string' || typeof c.word !== 'string' ||
        !Number.isSafeInteger(c.rerolls) || c.rerolls < 1 ||
        (c.occurrence !== undefined && (!Number.isSafeInteger(c.occurrence) || c.occurrence < 1))) {
      throw new Error('profile has an invalid correction record');
    }
  }
  return P.corrections;
}

function renderRerolls(P, reroll) {
  const out = {};
  for (const c of correctionsOf(P)) out[c.occurrence ? `${c.word}#${c.occurrence}` : c.word] = c.rerolls;
  for (const [key, count] of Object.entries(reroll ? parseRerolls(reroll) : {})) out[key] = (out[key] ?? 0) + count;
  return Object.keys(out).length ? out : undefined;
}

function correctionsInText(corrections, text) {
  const occurrences = new Map();
  for (const word of text.split(/\s+/u).filter(Boolean)) occurrences.set(word, (occurrences.get(word) ?? 0) + 1);
  return corrections.filter((c) => {
    const count = occurrences.get(c.word) ?? 0;
    return count > 0 && (c.occurrence === undefined || c.occurrence <= count);
  }).map(({ id, word, occurrence, rerolls, why }) => ({ id, word, occurrence, rerolls, why }));
}

function habitsOf(P) {
  if (!P || P.habits === undefined) return { enabled: true, findings: [], occurrenceCorrections: {} };
  if (!P.habits || typeof P.habits !== 'object' ||
      typeof P.habits.enabled !== 'boolean' || !Array.isArray(P.habits.findings)) {
    throw new Error('profile has invalid handwriting habits');
  }
  for (const finding of P.habits.findings) {
    if (!finding || typeof finding.id !== 'string' || !['candidate', 'adopted', 'ignored'].includes(finding.status)) {
      throw new Error('profile has an invalid handwriting habit finding');
    }
  }
  const occurrenceCorrections = P.habits.occurrenceCorrections && typeof P.habits.occurrenceCorrections === 'object'
    ? P.habits.occurrenceCorrections
    : {};
  return { enabled: P.habits.enabled, findings: P.habits.findings, occurrenceCorrections };
}

function summarizeHabitFinding({ id, kind, pair, char, after, classification, n, contexts, counts, frequencies,
  comparison_n, comparison_contexts, status, decided }) {
  return {
    id, kind, pair, char, after, classification, n, contexts, counts, frequencies,
    comparison_n, comparison_contexts, status, ...(decided ? { decided } : {}),
  };
}

function recalculateHabitFinding(finding) {
  if (!Array.isArray(finding.occurrences) || !finding.occurrences.length) return finding;
  const counts = { visible_transition: 0, clearly_separate: 0, uncertain: 0 };
  for (const occ of finding.occurrences) {
    if (occ.classification in counts) counts[occ.classification] += 1;
  }
  const total = finding.occurrences.length;
  const frequencies = {
    visible_transition: Number((counts.visible_transition / total).toFixed(3)),
    clearly_separate: Number((counts.clearly_separate / total).toFixed(3)),
    uncertain: Number((counts.uncertain / total).toFixed(3)),
  };
  finding.counts = counts;
  finding.frequencies = frequencies;
  finding.n = finding.kind === 'contextual_form' ? (counts[finding.classification] ?? 0) : total;
  return finding;
}

export function listHabits({ profile }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  const P = readProfile(profile).P;
  const habits = habitsOf(P);
  return { profile, enabled: habits.enabled, findings: habits.findings.map(summarizeHabitFinding) };
}

export function setHabitsEnabled({ profile, enabled }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof enabled !== 'boolean') throw new Error('enabled: use true or false');
  const { dir, P } = readProfile(profile);
  const habits = habitsOf(P);
  P.habits = { ...habits, enabled };
  writeProfile(dir, P, `set handwriting habit review ${enabled ? 'enabled' : 'disabled'}`);
  return { profile, enabled: P.habits.enabled, findings: P.habits.findings.map(summarizeHabitFinding) };
}

export function discoverHabits({ profile, text, occurrences }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  const { dir, P } = readProfile(profile);
  const out = join(mkdtempSync(join(tmpdir(), 'penclone-habits-')), 'report.json');
  mkdirSync(dirname(out), { recursive: true });
  if (text || occurrences) {
    if (!text || !occurrences || !existsSync(String(text)) || !existsSync(String(occurrences))) {
      throw new Error('text and occurrences: give both local known-text and occurrence JSON or text files');
    }
    python('pipeline/habits.py', ['--text', text, '--occurrences', occurrences, '--out', out]);
  } else {
    python('pipeline/profile_habits.py', ['--profile', dir, '--out', out]);
  }
  const report = readJson(out);
  rmSync(dirname(out), { recursive: true, force: true });
  const habits = habitsOf(P);
  const previous = new Map(habits.findings.map((f) => [JSON.stringify([f.kind, f.pair ?? f.char, f.after, f.classification]), f]));
  const corrections = habits.occurrenceCorrections;
  for (let i = 0; i < report.findings.length; i += 1) {
    const finding = report.findings[i];
    if (Array.isArray(finding.occurrences)) {
      for (const occ of finding.occurrences) {
        const corrKey = `${occ.context}:${occ.ci}:${occ.left}${occ.right}`;
        if (corrKey in corrections) {
          occ.classification = corrections[corrKey];
          occ.corrected = true;
        }
      }
      recalculateHabitFinding(finding);
    }
    const key = JSON.stringify([finding.kind, finding.pair ?? finding.char, finding.after, finding.classification]);
    const old = previous.get(key);
    report.findings[i] = old ? { ...finding, id: old.id, status: old.status, ...(old.decided ? { decided: old.decided } : {}) } :
      { ...finding, id: `h-${randomUUID()}`, status: 'candidate' };
  }
  P.habits = { enabled: habits.enabled, findings: report.findings, occurrenceCorrections: corrections };
  writeProfile(dir, P, 'discover local handwriting habit candidates');
  return { profile, enabled: P.habits.enabled, pair_occurrences: report.pairs,
    findings: P.habits.findings.map(summarizeHabitFinding) };
}

export function decideHabit({ profile, id, decision }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof id !== 'string' || !id.trim()) throw new Error('id: give a handwriting habit finding id');
  if (!['adopt', 'ignore'].includes(decision)) throw new Error('decision: use adopt or ignore');
  const { dir, P } = readProfile(profile);
  const habits = habitsOf(P);
  const finding = habits.findings.find((f) => f.id === id);
  if (!finding) throw new Error('handwriting habit finding not found');
  finding.status = decision === 'adopt' ? 'adopted' : 'ignored';
  finding.decided = new Date().toISOString();
  P.habits = habits;
  writeProfile(dir, P, `${decision} handwriting habit finding ${id}`);
  return { profile, finding: summarizeHabitFinding(finding) };
}

export function inspectHabit({ profile, id }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof id !== 'string' || !id.trim()) throw new Error('id: give a handwriting habit finding id');
  const P = readProfile(profile).P;
  const habits = habitsOf(P);
  const finding = habits.findings.find((f) => f.id === id);
  if (!finding) throw new Error('handwriting habit finding not found');
  return {
    profile,
    ...summarizeHabitFinding(finding),
    occurrences: finding.occurrences ?? [],
  };
}

export function correctHabitOccurrence({ profile, id, occurrenceId, classification }) {
  requireExperimental('habits');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof id !== 'string' || !id.trim()) throw new Error('id: give a handwriting habit finding id');
  if (typeof occurrenceId !== 'string' || !occurrenceId.trim()) throw new Error('occurrenceId: give an occurrence id');
  if (!['visible_transition', 'clearly_separate', 'uncertain'].includes(classification)) {
    throw new Error('classification: use visible_transition, clearly_separate, or uncertain');
  }
  const { dir, P } = readProfile(profile);
  const habits = habitsOf(P);
  const finding = habits.findings.find((f) => f.id === id);
  if (!finding) throw new Error('handwriting habit finding not found');
  if (!Array.isArray(finding.occurrences)) throw new Error('handwriting habit finding has no occurrence examples');
  const occ = finding.occurrences.find((o) => o.id === occurrenceId);
  if (!occ) throw new Error('handwriting habit occurrence not found');
  occ.classification = classification;
  occ.corrected = true;
  occ.correctedAt = new Date().toISOString();
  habits.occurrenceCorrections[`${occ.context}:${occ.ci}:${occ.left}${occ.right}`] = classification;
  recalculateHabitFinding(finding);
  P.habits = habits;
  writeProfile(dir, P, `correct handwriting habit occurrence ${occurrenceId}`);
  return { profile, finding: summarizeHabitFinding(finding), occurrence: occ };
}

/** penclone's own settings, next to the profiles folder: {"profile": the active handwriting}. */
const configFile = () => join(dirname(profilesHome()), 'config.json');

/** The handwriting used when none is named: PENCLONE_PROFILE, else the one chosen with useProfile, else the only one. */
export function activeProfile() {
  const names = listProfileNames();
  const env = process.env.PENCLONE_PROFILE;
  if (env && names.includes(env)) return env;
  try {
    const n = readJson(configFile()).profile;
    if (n && names.includes(n)) return n;
  } catch { /* no config yet */ }
  return names.length === 1 ? names[0] : null;
}

/**
 * Switch the active handwriting (it stays active until switched again), or show it without a name.
 * @param {{name?: string}} [o]
 */
export function useProfile(o = {}) {
  const names = listProfileNames();
  if (o.name) {
    if (!names.includes(o.name)) throw new Error(`profile not found: ${o.name} (profiles: ${names.join(', ') || 'none yet'})`);
    let cfg = {};
    try { cfg = readJson(configFile()); } catch { /* new */ }
    mkdirSync(dirname(configFile()), { recursive: true });
    writeFileSync(configFile(), JSON.stringify({ ...cfg, profile: o.name }, null, 2));
  }
  return { active: activeProfile(), profiles: names };
}

function defaultProfile() {
  const a = activeProfile();
  if (a) return a;
  const names = listProfileNames();
  if (!names.length) throw new Error('no handwriting profile yet - run: penclone status');
  throw new Error(`several profiles (${names.join(', ')}): choose the usual one with: penclone use NAME (or --profile NAME once)`);
}

/**
 * Resolve the paper: explicit option, else profile preference, else blank (docs/decisions.md §12).
 * Accepts a built-in name, an own template of the profile, or a scan/PDF file (measured on the fly).
 */
function paperOpt(name, S, tmp) {
  const n = name ?? S.preferences?.paper ?? 'blank';
  if (PAPERS[n]) return { paper: n, label: n };
  if (S.dir) {
    const own = profileTemplates(S.dir);
    if (own[n]) return { paper: paperFromTemplate(own[n]), label: `${n} (own template)` };
  }
  if (existsSync(n)) {
    const out = ensureDir(join(tmp(), 'paper'));
    python('pipeline/scan_paper.py', ['--input', n, '--out', out]);
    return { paper: paperFromTemplate(out), label: `${basename(n)} (scan)` };
  }
  throw new Error(`unknown paper "${n}": built in ${Object.keys(PAPERS).join(', ')}; or an own template, or a scan file`);
}

/**
 * How a library is written, the way research/ found closest to the writer (docs/paper/realism.md). combined (#65): even pen
 * width, letters of a word chosen together, real joins, no other letters touching, word gaps between the centre lines; the
 * same values as M1 of research/run_experiments.py. v3: no letter touching the next, every shape used once before
 * any is used twice. Other libraries keep the engine's plain defaults.
 */
function libraryStyle(S) {
  if (S.glyphSet === 'combined') return { ...COMBINED_STYLE };
  return S.glyphSet === 'v3' ? { widthSd: 0, pressSd: 0, deck: true, centreGaps: true, separate: 0.025,
    clearanceScale: 0.9, jitter: 0, inspect: true, glyphHeight: S.renderModel?.glyph_top,
    pairHeight: S.renderModel?.pair_top_delta } : null;
}
export const COMBINED_STYLE = Object.freeze({ widthSd: 0, pressSd: 0, joins: true, centreGaps: true, wobble: 0, punct: true, units: true, separate: 0.025, wordSpacing: 0.3 });

/** Options shared by render and fill. */
function styleOpts(o, S) {
  const pref = S.preferences ?? {};
  const output = o.output ?? pref.output ?? 'paper';
  const set = PENS[output];
  if (!set) throw new Error(`output must be paper or ipad, got ${output}`);
  // a saved pen applies only where it exists (a paper pen is ignored for iPad output); an explicit pen must exist
  const pen = o.pen ?? (pref.pen && set[pref.pen] ? pref.pen : undefined);
  const penName = pen ?? (output === 'paper' ? 'ballpoint' : 'pen');
  if (!set[penName]) throw new Error(`pen "${penName}" does not exist for ${output}; use ${Object.keys(set).join(', ')}`);
  const color = o.color ?? pref.color;
  if (color && !/^#[0-9a-f]{6}$/i.test(color)) throw new Error(`color must look like #1f2a5a, got ${color}`);
  return { output, pen: penName, color, penScale: given(o.width) ? size(o.width, 'width') : set[penName].width };
}

function shellQuote(s) {
  return `'${String(s).replace(/'/g, `'\\''`)}'`;
}

function missingAdvice(missing, profile) {
  const chars = Object.keys(missing);
  if (!chars.length) return null;
  const quoted = shellQuote(chars.join(''));
  return {
    chars: chars.join(''),
    ask_user: `These characters are not in the handwriting yet and will be left out: ${chars.join(' ')}. Ask the user what to do: `
      + `(1) write them once on a small sheet - create_sample_sheet with chars="${chars.join('')}", write it, then import_samples; `
      + '(2) leave them out; or (3) replace them in the text (e.g. "§" by "Paragraph").',
    cli: `penclone sample-sheet --chars ${quoted} --out missing.pdf   # write it, then: penclone import ${profile ?? 'NAME'} written.pdf --manifest missing.json`,
  };
}

// ---------------------------------------------------------------- render

/**
 * Write text in a profile's handwriting.
 * @param {Record<string, any>} o text | input, out, profile | glyphs, paper, output, pen, color, width, page, margin, size, pages,
 *   lineSpacing, grid, lang, hyphenation (bool), seed, format, glyphSet, preview (bool: also return PNG of page 1),
 *   reroll (words to draw again, see parseRerolls), allowMissing (explicitly omit unavailable characters)
 */
/**
 * Words to draw again: a list or a string separated by | (words may contain commas) of "word" (every occurrence) or "word#2" (the second occurrence);
 * naming a word several times draws it that many times again (another result each time). Returns {ref: count}.
 */
export function parseRerolls(r) {
  const list = Array.isArray(r) ? r : String(r).split('|');
  const out = {};
  for (const item of list.map((x) => String(x).trim()).filter(Boolean)) out[item] = (out[item] ?? 0) + 1;
  return out;
}

export function listCorrections({ profile }) {
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  return { profile, corrections: correctionsOf(readProfile(profile).P) };
}

export function addCorrection({ profile, word, occurrence, rerolls = 1, why, confirmed }) {
  if (confirmed !== true) throw new Error('saving a correction requires explicit user confirmation');
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof word !== 'string' || !word.trim() || /\s/u.test(word.trim()) || /#\d+$/u.test(word.trim())) {
    throw new Error('word: give one exact word without whitespace or a trailing #number');
  }
  if (occurrence !== undefined && (!Number.isSafeInteger(occurrence) || occurrence < 1)) {
    throw new Error('occurrence: use a positive whole number');
  }
  if (!Number.isSafeInteger(rerolls) || rerolls < 1) throw new Error('rerolls: use a positive whole number');
  if (typeof why !== 'string' || !why.trim()) throw new Error('why: explain the confirmed correction');
  const { dir, P } = readProfile(profile);
  const corrections = correctionsOf(P);
  const normalizedWord = word.trim();
  if (corrections.some((c) => c.word === normalizedWord && c.occurrence === occurrence)) {
    throw new Error('a correction for this word and occurrence already exists; remove it before replacing it');
  }
  const correction = {
    id: `c-${randomUUID()}`, word: normalizedWord, ...(occurrence === undefined ? {} : { occurrence }),
    rerolls, why: why.trim(), created: new Date().toISOString(),
  };
  P.corrections = [...corrections, correction];
  writeProfile(dir, P, `save correction ${correction.id} for ${normalizedWord}`, correction.why);
  return { profile, correction };
}

export function removeCorrection({ profile, id }) {
  if (typeof profile !== 'string' || !profile.trim()) throw new Error('profile: give a profile name');
  if (typeof id !== 'string' || !id.trim()) throw new Error('id: give a correction id');
  const { dir, P } = readProfile(profile);
  const corrections = correctionsOf(P);
  const removed = corrections.find((c) => c.id === id);
  if (!removed) throw new Error(`correction not found: ${id}`);
  P.corrections = corrections.filter((c) => c.id !== id);
  writeProfile(dir, P, `remove correction ${id} for ${removed.word}`, removed.why);
  return { profile, removed };
}

export async function render(o) {
  const text = o.text ?? (o.input ? readText(o.input) : null);
  if (text == null) throw new Error('nothing to write: give text or an input file');
  const S = source(o);
  const pref = S.preferences ?? {};
  let tmpDir = null;
  const tmp = () => (tmpDir ??= mkdtempSync(join(tmpdir(), 'penclone-')));
  try {
    const { paper, label } = paperOpt(o.paper, S, tmp);
    const st = styleOpts(o, S);
    const opts = { ...S.layout, paper, penScale: st.penScale };
    const written = libraryStyle(S);
    if (written) opts.style = written;
    const pg = o.page ?? pref.page;
    if (pg) opts.page = pageOpt(pg);
    if (typeof paper === 'object' && paper.type === 'scan' && paper.page && !o.page) opts.page = paper.page;
    if (given(o.margin)) opts.margin = marginOpt(o.margin);
    if (given(o.size)) opts.xHeight = size(o.size, 'size');
    if (given(o.lineSpacing)) opts.lineSpacing = size(o.lineSpacing, 'line spacing');
    if (given(o.grid)) opts.grid = size(o.grid, 'grid');
    const lang = o.lang ?? pref.lang ?? 'de';
    opts.hyphenate = o.hyphenation !== false;
    opts.hyphenator = opts.hyphenate ? await hyphenator(lang) : null;
    opts.seed = o.seed ?? 1;
    opts.rerolls = renderRerolls(S.P, o.reroll);
    const correctionsApplied = correctionsInText(correctionsOf(S.P), text);
    let doc = layout(S.lib, text, opts);
    let fitted = null;
    if (given(o.pages)) {
      // fit to N pages: the largest x-height (and, on blank paper, line distance in proportion) that needs at most N pages
      const N = Number(o.pages);
      if (!Number.isInteger(N) || N < 1) throw new Error('pages: a whole number of pages');
      const natural = opts.xHeight ?? LAYOUT.xHeight, ls = opts.lineSpacing ?? LAYOUT.lineSpacing;
      const at = (s) => layout(S.lib, text, { ...opts, xHeight: s, lineSpacing: ls * s / natural });
      if (doc.pages.length > N) {
        let lo = Math.max(1.0, natural * 0.4), hi = natural, best = at(lo);
        if (best.pages.length > N) throw new Error(`does not fit on ${N} page(s) even at ${lo.toFixed(2)} mm x-height (needs ${best.pages.length})`);
        for (let i = 0; i < 12; i++) {
          const mid = (lo + hi) / 2, d = at(mid);
          if (d.pages.length <= N) { lo = mid; best = d; } else hi = mid;
        }
        doc = best;
      }
      fitted = { pages: N, xHeightMm: +doc.xHeight.toFixed(2), natural: +natural.toFixed(2) };
    }
    const format = (o.format ?? (o.out ? o.out.split('.').pop() : pref.format) ?? 'pdf').toLowerCase();
    if (!FORMATS.includes(format)) throw new Error(`format must be one of ${FORMATS.join(', ')}`);
    const out = o.out ?? (o.input && o.input !== '-' ? o.input.replace(/\.[^./]*$/, '') : 'penclone') + '.' + format;
    needFolderOf(out);
    const style = { output: st.output, pen: st.pen, color: st.color, title: o.input && o.input !== '-' ? basename(o.input) : undefined };
    const res = {
      files: [], format, pages: doc.pages.length,
      lines: doc.pages.reduce((n, p) => n + p.lines.length, 0),
      xHeightMm: +doc.xHeight.toFixed(2), lineSpacingMm: +doc.lineSpacing.toFixed(2),
      paper: label, output: st.output, pen: st.pen, glyphSet: S.glyphSet, glyphs: S.glyphFiles.map((f) => basename(f)),
      measuredFromSamples: Object.keys(S.layout), missing: doc.missing, substituted: doc.substituted, overflow: doc.overflow,
      quality: inspectDocument(doc),
      correctionsApplied,
      hyphenation: opts.hyphenator ? lang : opts.hyphenate ? `no patterns for ${lang}` : 'off',
      missingAdvice: missingAdvice(doc.missing, S.name), fitted,
    };
    if (res.missingAdvice && o.allowMissing !== true) return { ...res, confirmationRequired: true };
    const files = await writeDocument(doc, out, { ...style, format });
    res.files = files.map((f) => resolve(f));
    if (o.preview) {
      const { previewPng } = await import('../engine/preview.js');
      res.previewPng = await previewPng(doc, style, 1, 80);
    }
    return res;
  } finally {
    if (tmpDir) rmSync(tmpDir, { recursive: true, force: true });
  }
}

// ---------------------------------------------------------------- worksheets

/**
 * Write answers into the fields of a scanned page or PDF and fit each text to its box (docs/decisions.md §9).
 * @param {Record<string, any>} o sheet (pdf/png/jpg), page, fields ({fields: [{box: [x, y, w, h] mm, text, size?, min_size?}]}
 *   or a JSON file), out, profile, pen, color, output, seed, allowMissing (explicitly omit unavailable characters)
 */
export async function fill(o) {
  if (!o.sheet) throw new Error('sheet: give the scan or PDF to write on');
  needFile(o.sheet);
  const spec = typeof o.fields === 'string' ? readUserJson(o.fields, 'a JSON file with the answer boxes (docs/guide.md, section 6)') : o.fields;
  const fields = spec?.fields ?? spec;
  if (!Array.isArray(fields) || !fields.length) throw new Error('fields: a list of {box: [x, y, w, h] in mm, text}');
  fields.forEach((f, i) => {
    const what = `field ${i + 1}`;
    if (!Array.isArray(f?.box) || f.box.length !== 4 || f.box.some((v) => !Number.isFinite(mm(v, `${what} box`)))) {
      throw new Error(`${what}: box must be [x, y, width, height] in mm`);
    }
    size(f.box[2], `${what} box width`);
    size(f.box[3], `${what} box height`);
    if (given(f.size)) size(f.size, `${what} size`);
    if (given(f.min_size)) size(f.min_size, `${what} min_size`);
  });
  if (given(o.size)) size(o.size, 'size');
  if (o.out) needFolderOf(o.out);
  const S = source(o);
  const st = styleOpts(o, S);
  const tmp = mkdtempSync(join(tmpdir(), 'penclone-'));
  try {
    const boxes = join(tmp, 'fields.json');
    writeFileSync(boxes, JSON.stringify({ fields: fields.map((f) => ({ box: f.box })) }));
    python('pipeline/scan_paper.py', ['--input', o.sheet, '--out', tmp, '--page', String(o.page ?? spec?.page ?? 1), '--boxes', boxes]);
    const t = readJson(join(tmp, 'template.json'));
    const paper = paperFromTemplate(tmp);
    const [pw, ph] = t.page;
    const H = await hyphenator(o.lang ?? S.preferences?.lang ?? 'de');
    const natural = given(o.size) ? size(o.size, 'size') : S.layout.xHeight ?? LAYOUT.xHeight;
    const ratio = LAYOUT.lineSpacing / LAYOUT.xHeight;          // line distance per x-height without ruled lines (assumption)
    const page = { width: pw, height: ph, lines: [], paper: { ...paper, rules: [], verticals: [] }, top: 0 };
    const report = [];
    const corrections = correctionsOf(S.P);
    const correctionsApplied = [];
    const missing = {};
    fields.forEach((f, i) => {
      for (const correction of correctionsInText(corrections, String(f.text ?? ''))) {
        correctionsApplied.push({ field: i + 1, ...correction });
      }
      const [x, y, w, h] = f.box.map((v) => mm(v, 'box'));
      const rules = (t.fields?.[i]?.rules ?? []).filter((r) => r > y + 1 && r <= y + h + 0.5);
      const maxSize = given(f.size) ? size(f.size, 'size') : natural;
      const minSize = given(f.min_size) ? size(f.min_size, 'min_size') : Math.max(1.4, 0.6 * natural);   // assumption: still readable
      let best = null;
      for (let s = maxSize; s >= minSize - 1e-9; s *= 0.95) {
        let base;
        if (rules.length) {
          const sp = rules.length > 1 ? rules[1] - rules[0] : h;
          if (2.6 * s > sp + 0.01 && s > minSize) continue;              // writing must fit between the lines (assumption)
          base = rules;
        } else {
          // first baseline leaves room for capitals and umlaut dots (about 2.3 x-heights for the first writer, assumption)
          base = [];
          for (let b = y + Math.min(2.4 * s, h * 0.75); b + 0.6 * s <= y + h + 1e-9; b += ratio * s) base.push(b);
          if (!base.length) continue;
        }
        const doc = layout(S.lib, String(f.text ?? ''), {
          ...S.layout, xHeight: s, page: [pw, ph], margin: [0, pw - (x + w) + 0.5 * s, 0, x + 0.5 * s], rules: base, maxPages: 1,
          seed: hash(o.seed ?? 1, 'field', i), hyphenator: H, penScale: st.penScale, rerolls: renderRerolls(S.P, o.reroll),
          ...(libraryStyle(S) ? { style: libraryStyle(S) } : {}),
        });
        best = { s, doc };
        if (!doc.unplaced.length && !doc.overflow.length) break;
      }
      if (!best) { report.push({ field: i + 1, fits: false, reason: 'box too small for one line' }); return; }
      const { s, doc } = best;
      for (const c of Object.keys(doc.missing)) missing[c] = (missing[c] ?? 0) + doc.missing[c];
      page.lines.push(...doc.pages[0].lines);
      const left = doc.unplaced.join(' ');
      report.push({
        field: i + 1, fits: !left && !doc.overflow.length, sizeMm: +s.toFixed(2), lines: doc.pages[0].lines.length,
        onRuledLines: rules.length > 0, notWritten: left || undefined,
        advice: left ? `${[...left].length} characters did not fit even at ${s.toFixed(1)} mm: shorten the text or use a bigger box` : undefined,
      });
    });
    const doc = { pages: [page], missing, substituted: {}, overflow: [], unplaced: [], xHeight: natural, lineSpacing: LAYOUT.lineSpacing };
    const out = o.out ?? o.sheet.replace(/\.[^./]*$/, '') + '-filled.pdf';
    const res = {
      files: [], skewCorrectedDeg: t.skew_deg, glyphSet: S.glyphSet, fields: report,
      quality: inspectDocument(doc), correctionsApplied, missingAdvice: missingAdvice(missing, S.name),
    };
    if (res.missingAdvice && o.allowMissing !== true) return { ...res, confirmationRequired: true };
    const files = await writeDocument(doc, out, { output: st.output, pen: st.pen, color: st.color });
    res.files = files.map((f) => resolve(f));
    if (o.preview) {
      const { previewPng } = await import('../engine/preview.js');
      res.previewPng = await previewPng(doc, { output: st.output, pen: st.pen, color: st.color }, 1, 70);
    }
    return res;
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
}

/** Run the same renderer as `render` but keep its output in a temporary directory. */
export async function check(o) {
  if (o.out || o.format) throw new Error('check uses a temporary render; use render to save a document');
  const dir = mkdtempSync(join(tmpdir(), 'penclone-check-'));
  try {
    const r = await render({ ...o, out: join(dir, 'check.pdf'), format: 'pdf', allowMissing: true });
    return {
      pages: r.pages,
      findings: r.quality,
      correctionsApplied: r.correctionsApplied,
      limitations: 'Automated glyph and geometry checks only; this does not judge legibility or natural-looking handwriting.',
    };
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}

// ---------------------------------------------------------------- profiles

export function listProfiles() {
  const active = activeProfile();
  return listProfileNames().map((n) => {
    const { dir, P } = readProfile(n);
    const has = (f) => existsSync(join(dir, f));
    return {
      name: n, active: n === active, languages: P.languages ?? [], sources: (P.sources ?? []).map((s) => s.id),
      glyphs: ['glyphs.json', 'glyphs-v2.json', 'glyphs-combined.json', 'glyphs-v3.json', 'glyphs-chars.json'].filter(has), measuredLayout: has('layout.json'),
      templates: Object.keys(profileTemplates(dir)), preferences: P.preferences ?? {},
    };
  });
}

export function readProfileOrThrow(name) { return readProfile(name); }

export function createProfile({ name, lang = 'de' }) {
  checkProfileName(name);
  return python('pipeline/profiles.py', ['create', name, '--lang', lang]);
}

export function buildProfile({ profile, only }) {
  return python('pipeline/profiles.py', ['build', profile, ...(only ? ['--only', only] : [])]);
}

/**
 * Add a written sample sheet v2 or character sheet and build what it changes. A profile can hold several sheets; the
 * build uses all of them. When the build fails the import is undone completely and the profile is as it was.
 */
export function importSamples({ profile, pdf, manifest, build = true }) {
  needFile(pdf);
  if (!existsSync(manifest)) throw new Error(`manifest not found: ${manifest} (written next to the sheet by sample-sheet)`);
  readProfile(profile);
  if (/\.(png|jpe?g|tiff?|bmp)$/i.test(pdf)) requireExperimental('scan-import');
  const args = ['add-sample', profile, '--pdf', pdf, '--manifest', manifest, ...(build ? ['--build'] : [])];
  requireEnvironment(needsOf('pipeline/profiles.py', args));          // a missing package is the first thing to fix
  const lines = readUserJson(manifest, 'the manifest of a sample sheet; use the .json file that sample-sheet wrote next to the PDF')?.lines;
  if (!Array.isArray(lines) || !lines.length) throw new Error(`${manifest} is not the manifest of a sample sheet; use the .json file that sample-sheet wrote next to the PDF`);
  return python('pipeline/profiles.py', args);
}

/**
 * Add the writer's own notes: pen strokes (vector PDF or capture) and a text file of what they say (issue #93, experimental).
 * Lines that do not fit the text are skipped. Always builds; a failed build undoes the import completely.
 */
export function importNotes({ profile, file, text }) {
  requireExperimental('notes-import');
  if (!existsSync(file)) throw new Error(`file not found: ${file}`);
  if (!existsSync(text)) throw new Error(`text not found: ${text}`);
  readProfile(profile);
  return python('pipeline/profiles.py', ['add-notes', profile, '--file', file, '--text', text]);
}

/** The written sheets of a profile: id, kind, size, date and a short content hash (nothing of the handwriting itself). */
export function listSources({ profile }) {
  const { P } = readProfile(profile ?? defaultProfile());
  return {
    profile: P.name,
    sources: (P.sources ?? []).map((s) => ({
      id: s.id, sheet: s.sheet ?? s.id, file: s.file, pages: s.pages, sentences: s.sentences, chars: s.chars, added: s.added,
      sha256: s.sha256 ? s.sha256.slice(0, 12) : undefined,
    })),
  };
}

/** Remove one written sheet, or one of its pages, from a profile and rebuild the glyphs from the rest (undone if the rebuild fails). */
export function removeSource({ profile, id, page, confirmed, why }) {
  if (confirmed !== true) throw new Error('removing a sheet requires explicit user confirmation');
  if (page !== undefined && !(Number.isInteger(page) && page >= 1)) throw new Error('page must be a page number of the sheet (1, 2, ...)');
  readProfile(profile);
  return python('pipeline/profiles.py', ['remove-source', profile, id, '--confirm',
    ...(page === undefined ? [] : ['--page', String(page)]), ...(why ? ['--why', why] : [])]);
}

/** Language of a profile's sentences and capture page: its saved preference (init), else its first language, else German. */
export function profileLanguage(profile) {
  const { P } = readProfile(profile);
  return P.preferences?.lang ?? P.languages?.[0] ?? 'de';
}

export const SHEET_LANGUAGES = ['de', 'en'];

/**
 * `lang` (de, en) or the language of `profile` chooses the sentences; a character sheet is the same in every language.
 * `next`: a guided sheet of about 15 minutes with what `profile` still lacks (pipeline/guided_sheet.py).
 */
export function sampleSheet({ out = 'sheet.pdf', chars, lines, lang, profile, next = false }) {
  if (next && (chars || lines)) throw new Error('a guided sheet (next) chooses its own sentences; leave out chars and lines');
  if (next) profile ??= defaultProfile();
  lang ??= profile ? profileLanguage(profile) : undefined;
  if (lang && !SHEET_LANGUAGES.includes(lang)) throw new Error(`no sample sentences for language "${lang}"; use ${SHEET_LANGUAGES.join(' or ')}`);
  if (!/\.pdf$/i.test(out)) throw new Error(`out: the sheet is a PDF, so its name must end in .pdf, got ${out}`);
  needFolderOf(out);
  const args = ['--out', out];
  if (next) args.push('--next', readProfile(profile).dir);
  if (chars) args.push('--chars', chars);
  if (lines) args.push('--lines', String(lines));
  if (lang) args.push('--lang', lang);
  const msg = python('pipeline/make_sheet.py', args);
  const paperTip = !experimentalEnabled() ? '' : ' Experimental paper path: print this sheet, fill it in with print handwriting, and make a straight, evenly lit scan or photo. Import the scanned PDF or image with this sheet manifest. This is experimental and recovers approximate centre lines only; scans have no pen timing, pressure or tilt, and joined cursive is unsupported.';
  return {
    pdf: resolve(out), manifest: resolve(out.replace(/\.pdf$/i, '') + '.json'), output: msg,
    howToWrite: chars
      ? 'Write each line on the ruled line below it: the character between two small n, three times, in your normal size.' + paperTip
      : 'Recommended: open it in a tablet notes app, write every sentence on the line below it normally and at normal speed, then export the written pages as a vector PDF. Or use the capture page in a tablet browser (penclone capture / start_capture).' + paperTip,
    next: 'import the written PDF together with the manifest (penclone import / MCP import_samples)',
  };
}

export function setPreferences({ profile, ...prefs }) {
  const allowed = ['output', 'pen', 'color', 'paper', 'page', 'lang', 'format'];
  const { dir, P } = readProfile(profile ?? defaultProfile());
  const cur = { ...(P.preferences ?? {}) };
  for (const [k, v] of Object.entries(prefs)) {
    if (v === undefined) continue;
    if (!allowed.includes(k)) throw new Error(`unknown preference ${k}; use ${allowed.join(', ')}`);
    if (v === null || v === '') delete cur[k];
    else cur[k] = String(v);
  }
  if (cur.output && !PENS[cur.output]) throw new Error(`output must be paper or ipad, got ${cur.output}`);
  if (cur.pen && !Object.values(PENS).some((set) => set[cur.pen])) {
    throw new Error(`pen "${cur.pen}" does not exist; use ${[...new Set(Object.values(PENS).flatMap((x) => Object.keys(x)))].join(', ')}`);
  }
  if (cur.paper && !PAPERS[cur.paper] && !profileTemplates(dir)[cur.paper]) throw new Error(`unknown paper ${cur.paper}`);
  P.preferences = cur;
  writeProfile(dir, P, `preferences ${JSON.stringify(cur)}`, 'chosen by the user');
  return cur;
}

export function glyphReport({ profile, sheet }) {
  if (sheet) needFolderOf(sheet);
  return python('tools/glyph_report.py', ['--profile', profile ?? defaultProfile(), ...(AUTO_GLYPH_SET ? ['--auto', AUTO_GLYPH_SET] : []), ...(sheet ? ['--sheet', sheet] : [])]);
}

/** Anonymous statistics of a profile for checking the general rules (P5): numbers only, nothing is sent. */
export function validate({ profile }) {
  return JSON.parse(python('pipeline/validate_profile.py', [profile ?? defaultProfile()]));
}

export function exportProfile({ profile, zip }) { return python('pipeline/profiles.py', ['export', profile, zip]); }
export function importProfile({ zip, name }) { if (name !== undefined) checkProfileName(name); return python('pipeline/profiles.py', ['import', zip, ...(name ? ['--name', name] : [])]); }

// ---------------------------------------------------------------- paper templates

/**
 * Add an own paper template to a profile: measured from a scan of an empty page (`from`), or from parameters.
 * @param {{profile: string, name: string, from?: string, type?: string, lineSpacing?: any, grid?: any, margins?: string[], background?: boolean}} o
 */
export function addTemplate(o) {
  const { dir, P } = readProfile(o.profile ?? defaultProfile());
  if (!o.name || !/^[\w.-]+$/.test(o.name)) throw new Error('template name: letters, digits, . _ - only');
  if (PAPERS[o.name]) throw new Error(`"${o.name}" is a built-in paper; choose another name`);
  const spacing = size(o.lineSpacing ?? 8, 'line spacing'), grid = size(o.grid ?? 5, 'grid');   // before anything is written
  if (o.from) needFile(o.from);
  const isNew = !existsSync(join(dir, 'templates', o.name));
  const tdir = ensureDir(join(dir, 'templates', o.name));
  let t;
  if (o.from) {
    try {
      python('pipeline/scan_paper.py', ['--input', o.from, '--out', tdir, ...(o.background === false ? ['--no-background'] : [])]);
    } catch (e) {
      if (isNew) rmSync(tdir, { recursive: true, force: true });
      throw e;
    }
    t = readJson(join(tdir, 'template.json'));
  } else {
    const type = o.type ?? 'lined';
    if (!['blank', 'lined', 'squared', 'dotted'].includes(type)) throw new Error('type: blank, lined, squared or dotted');
    t = { kind: 'built', type, note: 'own template' };
    if (type === 'lined') t.spacing = spacing;
    if (type === 'squared' || type === 'dotted') t.grid = grid;
    if (o.margins?.length) t.margins = o.margins;
    writeFileSync(join(tdir, 'template.json'), JSON.stringify(t, null, 1));
  }
  writeProfile(dir, P, `template ${o.name} (${o.from ? 'scan ' + basename(o.from) : 'parameters'})`, '');
  const { rules, fields, ...summary } = t;
  return { name: o.name, ...summary, rulesFound: rules?.length };
}

export function styles({ profile } = {}) {
  let own = {};
  try { if (profile || listProfileNames().length === 1) own = profileTemplates(readProfile(profile ?? defaultProfile()).dir); } catch { /* no profile */ }
  return {
    papers: Object.fromEntries(Object.entries(PAPERS).map(([k, v]) => [k, v.note])),
    ownTemplates: Object.keys(own),
    pens: Object.fromEntries(Object.entries(PENS).map(([out, set]) => [out, Object.fromEntries(Object.entries(set).map(([k, v]) => [k, v.note]))])),
    pages: Object.keys(PAGES), formats: FORMATS,
    paperOrder: ['explicit choice', 'the worksheet itself (fill)', 'profile preference', 'blank'],
  };
}

// ---------------------------------------------------------------- status: the next step

/**
 * State of penclone and the next step - computed here so CLI, MCP and skill all show the same (docs/decisions.md §11).
 * @param {{profile?: string}} [o]
 */
export function status(o = {}) {
  const profiles = listProfileNames();
  const step = (id, say, cli, mcp, extra = {}) => ({ id, say, cli, mcp, ...extra });
  const environment = o.environment ?? inspectEnvironment();
  const blocking = environment.problems.filter((p) => p.required);
  // Importing needs Python and its packages: until they are there, fixing that is the next step.
  const gate = (next) => (blocking.length
    ? step('fix-environment', `${blocking.map((p) => p.say).join(' ')} Fix this first.`, blocking.map((p) => p.fix).join(' && '), 'run the command in a terminal', { problems: blocking })
    : next);
  if (!profiles.length) {
    return {
      profiles, ready: false, environment,
      next: gate(step('create-profile', 'No handwriting profile yet. Create one, then print or open the sample sheet and write it (about 30 minutes).',
        'penclone profile create NAME && penclone sample-sheet --out sheet.pdf', 'create_profile, then create_sample_sheet')),
    };
  }
  const name = o.profile ?? activeProfile();
  if (!name) {
    return { profiles, ready: false, environment, next: step('choose-profile', `Several profiles: ${profiles.join(', ')}. Choose the usual one (it stays active until switched).`, 'penclone use NAME', 'use_profile') };
  }
  const { dir, P } = readProfile(name);
  const has = (f) => existsSync(join(dir, f));
  const mtime = (f) => (existsSync(f) ? statSync(f).mtimeMs : 0);
  const sources = P.sources ?? [];
  const base = { environment, profiles, profile: name, active: activeProfile(), sources: sources.map((s) => s.id), preferences: P.preferences ?? {} };
  if (!sources.length) {
    return { ...base, ready: false, next: gate(step('write-samples', 'The profile has no handwriting yet. Create the sample sheet, write it, and import it.',
      `penclone sample-sheet${langFlag(P)} --out sheet.pdf   # write it, then: penclone import ${name} written.pdf --manifest sheet.json`,
      'create_sample_sheet, then import_samples')) };
  }
  const v2Sources = sources.filter((s) => (s.sheet ?? s.id) === 'sample-v2'), v2 = v2Sources.length > 0, v1 = sources.some((s) => s.id === 'alphabet-v1');
  const charSrc = sources.filter((s) => s.sheet === 'chars');
  if ((v1 && !has('glyphs.json')) || (v2 && !has('glyphs-v2.json'))) {
    return { ...base, ready: false, next: gate(step('build', 'Samples are imported but not built yet.', `penclone profile build ${name}`, 'build_profile')) };
  }
  const v2Built = mtime(join(dir, 'glyphs-v2.json'));
  if (v2Sources.some((s) => mtime(join(dir, 'samples', s.id, 'sheet.json')) > v2Built)) {
    return { ...base, ready: false, next: gate(step('build', 'A written sheet was added but not built yet.', `penclone profile build ${name}`, 'build_profile')) };
  }
  const charsBuilt = mtime(join(dir, 'glyphs-chars.json'));
  if (charSrc.some((s) => mtime(join(dir, 'samples', s.id, 'sheet.json')) > charsBuilt)) {
    return { ...base, ready: false, next: gate(step('build-chars', 'New characters were imported but not built yet.', `penclone profile build ${name} --only chars`, 'build_profile with only=chars')) };
  }
  const S = loadProfile(name);
  const lang = profileLanguage(name), known = SHEET_LANGUAGES.includes(lang);
  const missing = [...LANGUAGE_CHARS[known ? lang : 'de'].common].filter((c) => !S.lib.chars.has(c)).join('');
  const { thin, stuck } = v2 && known ? thinCharacters(dir, v2Sources, lang) : { thin: '', stuck: '' };
  const optional = [];
  for (const p of environment.problems) optional.push(step(`environment-${p.part}`, `${p.say}${p.required ? ' Importing and some other commands stop until it is fixed.' : ''}`, p.fix, 'run the command in a terminal'));
  if (!Object.keys(P.preferences ?? {}).length) optional.push(step('preferences', 'Optional: choose your usual output, pen and paper (asked once, can be changed).', `penclone init --profile ${name}`, 'set_preferences'));
  if (thin) {
    optional.push(step('more-samples', `Optional: ${[...thin].length} common characters have few variants from your sentences (fewer than ${MIN_VARIANTS.frequent} for frequent letters, ${MIN_VARIANTS.other} for others): ${thin}. A guided sheet of about 15 minutes adds them.`,
      `penclone sample-sheet --next --profile ${name} --out more.pdf   # write it, then: penclone import ${name} written.pdf --manifest more.json; or on a tablet: penclone capture ${name} --next`,
      'create_sample_sheet with next=true, then import_samples; or start_capture with next=true'));
  }
  if (stuck) {
    optional.push(step('stuck-chars', `Optional: penclone could rarely cut these characters out of your sentences: ${stuck}. More sentences will not help; a small character sheet may.`,
      `penclone sample-sheet --chars ${shellQuote(stuck)} --out missing.pdf`, `create_sample_sheet with chars="${stuck}"`));
  }
  if (missing) optional.push(step('missing-chars', `Optional: these common characters are not in your handwriting yet: ${missing}. Ask whether to write them now.`, `penclone sample-sheet --chars ${shellQuote(missing)} --out missing.pdf`, `create_sample_sheet with chars="${missing}"`));
  if (v2 && !has('glyphs-combined.json')) optional.push(step('rebuild', 'Optional: this profile was built by an older version. Building it again gives better letters and spacing; nothing has to be written.', `penclone profile build ${name}`, 'build_profile'));
  if (!has('layout.json')) optional.push(step('measure', 'Optional: word gaps and line drift use assumptions; sample sheet v2 measures your own.', `penclone sample-sheet${langFlag(P)} --out sheet.pdf`, 'create_sample_sheet'));
  return {
    ...base, ready: true, glyphChars: S.lib.chars.size, missingCommonChars: missing, thinCommonChars: thin, measuredLayout: has('layout.json'),
    templates: Object.keys(profileTemplates(dir)),
    next: step('ready', 'Ready. Write text with your handwriting.', `penclone render notes.txt --profile ${name} -o notes.pdf`, 'render_handwriting'),
    optional,
  };
}

/** ` --lang en` for a profile whose sentences are not German, else nothing (German is the default). */
const langFlag = (P) => { const l = P.preferences?.lang ?? P.languages?.[0] ?? 'de'; return l === 'de' || !SHEET_LANGUAGES.includes(l) ? '' : ` --lang ${l}`; };

/** Create the private Python environment (`penclone setup`) and report what is still missing. */
export async function setupEnvironment({ python, force, managed, log } = {}) {
  const environment = await setup({ python, force, managed, log });
  return { environment, summary: describeEnvironment(environment), ready: environment.ok, problems: environment.problems };
}

export { profileDir };
