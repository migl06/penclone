// @ts-check
/* MCP server (Model Context Protocol) on stdin/stdout: JSON-RPC 2.0, one message per line. No dependencies.
 * Every tool calls the same function as the command line (lib/commands.js), so both can do the same.
 *
 * Add it to an AI app, e.g. Claude Code:  claude mcp add penclone -- node /path/to/penclone/bin/penclone.js mcp
 * Claude Desktop (claude_desktop_config.json): {"mcpServers": {"penclone": {"command": "node", "args": ["/path/to/penclone/bin/penclone.js", "mcp"]}}} */
import { mkdirSync, readFileSync, rmSync } from 'node:fs';
import { homedir, tmpdir } from 'node:os';
import { dirname, isAbsolute, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createInterface } from 'node:readline';
import * as C from './commands.js';
import { experimentalEnabled } from './experimental.js';
import { PAPERS, PENS } from '../engine/index.js';

const VERSION = JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', 'package.json'), 'utf8')).version;
/** Protocol versions this server is known to work with (tools only); the client's version is accepted if listed. */
const PROTOCOLS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05'];

/** Default folder for outputs when the AI gives no path (AI apps often start servers in "/"). */
export const OUT_DIR = process.env.PENCLONE_OUT || join(homedir(), 'penclone');

const SCAN_TIP =
  ' A printed and scanned penclone sheet can also be imported experimentally with its manifest: use print handwriting, expect approximate centre lines only (no timing, pressure, or tilt), and do not use joined cursive. Tablet vector strokes remain the recommended path.';

/** Text for the AI; the experimental parts appear only when the opt-in switch is on (issue #67). */
const instructions = () => `penclone writes text in the user's own handwriting (from their pen strokes) as PDF, SVG, PNG or editable ink.
1. Call get_status first and follow its "next" step; mention its optional steps briefly.
2. New users: create_profile, then either start_capture (the user writes in the browser of a tablet with a pen) or create_sample_sheet (the user writes it in a notes app on a tablet and gives you the exported PDF; then import_samples).${experimentalEnabled() ? SCAN_TIP : ''}
3. Ask only what matters (language, paper or iPad output, paper type); save the answers with set_preferences. Everything else has defaults.
4. For a preflight without saving a document, call check_handwriting; it uses the same local advisory checks as the CLI. Saved corrections affect later renders; call save_correction only after the user explicitly confirms saving that specific correction. When render_handwriting or fill_page returns confirmationRequired for missing characters, ASK the user: write them now (create_sample_sheet with chars=..., then import_samples), leave them out, or replace them in the text. If they choose to leave them out, call again with allow_missing=true.
5. Worksheets and scanned pages: look at the page, give each answer a rough box in mm from the top-left corner; penclone measures the lines, fits the text and reports whether and how much text does not fit. Previews are not returned to the MCP host by default. Set preview=true only when the user explicitly asks the connected AI to inspect a page or glyph sheet; otherwise use the saved local file.
6. Own paper: add_template with a scan of an empty page; penclone measures line spacing and margins itself - do not estimate them.
7. Several handwritings: the active one is used unless a profile is given. When the user wants another handwriting, call use_profile (it stays active); for a single page in another handwriting pass profile instead. Do not ask which handwriting each time.${experimentalEnabled() ? `\n8. Habit review: discover_habits works only from local known-text/occurrence files, returns aggregate counts only, and never changes rendering. Require the user to adopt or ignore each finding; profile-wide disable state must be preserved.` : ''}
Use absolute file paths. Write only in the user's own handwriting; leave signature fields empty for the user to sign by hand.`;

const str = (description, extra = {}) => ({ type: 'string', description, ...extra });
const num = (description) => ({ type: 'number', description });
const STYLE = {
  profile: str('handwriting profile name (optional if there is only one)'),
  paper: str(`paper: ${Object.keys(PAPERS).join(', ')}; an own template name; or the path of a scan to write on`),
  output: str('paper = pen on paper; ipad = clean digital ink like a notes app', { enum: ['paper', 'ipad'] }),
  pen: str(`pen for output paper: ${Object.keys(PENS.paper).join(', ')}; for ipad: ${Object.keys(PENS.ipad).join(', ')}`),
  color: str('ink colour #rrggbb (default: the pen\'s)'),
};

function renderOptions(a) {
  return {
    text: a.text, profile: a.profile, paper: inPath(a.paper), output: a.output, pen: a.pen, color: a.color,
    page: a.page, margin: a.margin_mm, size: a.size_mm, lineSpacing: a.line_spacing_mm, grid: a.grid_mm,
    seed: a.seed, lang: a.lang, hyphenation: a.hyphenation, pages: a.pages, reroll: a.reroll,
  };
}

const TOOLS = [
  {
    name: 'get_status', description: 'State of penclone (profiles, samples, preferences) and the next step to take. Call this first.',
    inputSchema: { type: 'object', properties: { profile: STYLE.profile } },
    run: (a) => C.status(a),
  },
  {
    name: 'use_profile', description: 'Switch the active handwriting: it is used from now on whenever no profile is given, until switched again. Without name: show the active one and all profiles.',
    inputSchema: { type: 'object', properties: { name: str('profile name') } },
    run: (a) => C.useProfile(a),
  },
  {
    name: 'list_corrections', description: 'List confirmed persistent rendering corrections saved in a profile.',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: STYLE.profile } },
    run: (a) => C.listCorrections(a),
  },
  {
    name: 'save_correction',
    description: 'Save a confirmed reroll for future renders of one exact word in this profile. Call only after the user explicitly confirms saving this correction; include the reason they gave.',
    inputSchema: {
      type: 'object', required: ['profile', 'word', 'why', 'confirmed'],
      properties: {
        profile: str('handwriting profile name'), word: str('one exact word as written in the text'),
        occurrence: num('only this occurrence number; omit to affect every matching occurrence'),
        rerolls: num('reroll count to persist (default 1)'), why: str('the user-confirmed reason'),
        confirmed: { type: 'boolean', description: 'true only after the user explicitly confirmed saving this correction' },
      },
    },
    run: (a) => C.addCorrection(a),
  },
  {
    name: 'remove_correction', description: 'Remove a saved correction by its ID; this affects future renders only.',
    inputSchema: { type: 'object', required: ['profile', 'id'], properties: { profile: STYLE.profile, id: str('correction ID') } },
    run: (a) => C.removeCorrection(a),
  },
  {
    experimental: 'habits',
    name: 'list_habits', description: 'List local handwriting habit findings and profile-wide review enable/disable state. Returns aggregate counts only, never strokes, images or raw profile data.',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: STYLE.profile } },
    run: (a) => C.listHabits(a),
  },
  {
    experimental: 'habits',
    name: 'discover_habits',
    description: 'Run untargeted local sample analysis from the profile sample-v2 capture, or from explicit local known-text and occurrence files; external MCP clients receive aggregate findings only. Occurrences may come from tablet trajectories or scans, but no private crops or strokes are returned.',
    inputSchema: { type: 'object', required: ['profile'], properties: {
      profile: STYLE.profile, text: str('optional local absolute path to a JSON/text known-sample file'),
      occurrences: str('optional local absolute path to an occurrence JSON file'),
    } },
    run: (a) => C.discoverHabits(a),
  },
  {
    experimental: 'habits',
    name: 'decide_habit',
    description: 'Adopt or ignore one reviewed local handwriting habit finding. This does not change rendering.',
    inputSchema: { type: 'object', required: ['profile', 'id', 'decision'], properties: {
      profile: STYLE.profile, id: str('habit finding ID'), decision: str('adopt or ignore', { enum: ['adopt', 'ignore'] }),
    } },
    run: (a) => C.decideHabit(a),
  },
  {
    experimental: 'habits',
    name: 'set_habits_enabled',
    description: 'Enable or disable profile-wide handwriting habit review. Recognition never changes rendering.',
    inputSchema: { type: 'object', required: ['profile', 'enabled'], properties: {
      profile: STYLE.profile, enabled: { type: 'boolean', description: 'whether habit review is enabled' },
    } },
    run: (a) => C.setHabitsEnabled(a),
  },
  {
    name: 'list_profiles', description: 'Handwriting profiles with their samples, glyph libraries, own paper templates and preferences (active: the one used by default).',
    inputSchema: { type: 'object', properties: {} },
    run: () => C.listProfiles(),
  },
  {
    name: 'list_styles', description: 'Built-in papers, own paper templates, pens, page sizes and output formats.',
    inputSchema: { type: 'object', properties: { profile: STYLE.profile } },
    run: (a) => C.styles(a),
  },
  {
    name: 'render_handwriting',
    description: 'Write text in the user\'s handwriting. Every line break starts a new line. Returns saved file(s), applied saved corrections, and local glyph/geometry warnings; these do not judge legibility. If characters are missing, no file is saved until the user chooses to leave them out and the tool is called again with allow_missing=true. A preview image is sent to the connected host only with preview=true, and only when the user explicitly asks the AI to inspect it.',
    inputSchema: {
      type: 'object', required: ['text'],
      properties: {
        text: str('the text to write'), out: str(`output file (.pdf .svg .png .xopp .inkml .excalidraw); default a new PDF in ${OUT_DIR}`),
        ...STYLE, page: str('a4, a5, letter or WIDTHxHEIGHT in mm'), margin_mm: num('page margin in mm'),
        size_mm: num('x-height in mm (default: measured from the samples)'), line_spacing_mm: num('line distance in mm'),
        grid_mm: num('square or dot size for squared/dotted paper'), seed: num('another seed gives another, equally valid version'),
        pages: num('fit the text to this many pages (writes smaller if needed)'),
        reroll: { type: 'array', items: { type: 'string' }, description: 'words to draw again, the rest stays as it is: "word" (every occurrence) or "word#2" (the second one). Use it after looking at the preview: when a word looks wrong (capital that looks like lower case, tiny bracket or digit, glued or far words, shaky stroke)' },
        lang: str('language for hyphenation (de)'), hyphenation: { type: 'boolean', description: 'split long words at line ends (default true)' },
        preview: { type: 'boolean', description: 'share a preview image of page 1 with the connected host only when the user explicitly asks (default false)' },
        allow_missing: { type: 'boolean', description: 'set true only after the user explicitly confirms that missing characters may be left out' },
      },
    },
    run: (a) => C.render({ ...renderOptions(a), out: outPath(a.out, 'pdf'), preview: a.preview === true, allowMissing: a.allow_missing === true }),
  },
  {
    name: 'check_handwriting',
    description: 'Check text with the selected handwriting profile without saving a document. Returns the same local glyph and geometry warnings as the CLI check; it does not judge legibility.',
    inputSchema: {
      type: 'object', required: ['text'],
      properties: {
        text: str('the text to check'), ...STYLE, page: str('a4, a5, letter or WIDTHxHEIGHT in mm'),
        margin_mm: num('page margin in mm'), size_mm: num('x-height in mm (default: measured from the samples)'),
        line_spacing_mm: num('line distance in mm'), grid_mm: num('square or dot size for squared/dotted paper'),
        seed: num('layout seed'), pages: num('fit the text to this many pages (writes smaller if needed)'),
        reroll: { type: 'array', items: { type: 'string' }, description: 'words to draw again: "word" or "word#2"' },
        lang: str('language for hyphenation (de)'), hyphenation: { type: 'boolean', description: 'split long words at line ends (default true)' },
      },
    },
    run: (a) => C.check(renderOptions(a)),
  },
  {
    name: 'fill_page',
    description: 'Write answers into a scanned page or PDF (worksheet, form). Give each answer a rough box [x, y, width, height] in mm from the top-left corner; penclone finds the printed lines inside the box, fits the text (smaller if needed, never unreadably small), and returns field results plus local glyph/geometry warnings. Unplaced text is not echoed; its character count is reported. If characters are missing, no file is saved until the user chooses to leave them out and the tool is called again with allow_missing=true. These warnings do not judge legibility. A preview image is sent to the connected host only with preview=true, and only when the user explicitly asks the AI to inspect it.',
    inputSchema: {
      type: 'object', required: ['sheet', 'fields'],
      properties: {
        sheet: str('path of the scan (png, jpg) or PDF'), page: num('page of a PDF (default 1)'),
        fields: {
          type: 'array', description: 'one entry per answer',
          items: { type: 'object', required: ['box', 'text'], properties: {
            box: { type: 'array', items: { type: 'number' }, minItems: 4, maxItems: 4, description: '[x, y, width, height] in mm' },
            text: str('what to write'), size_mm: num('largest x-height'), min_size_mm: num('smallest x-height allowed'),
          } },
        },
        out: str(`output file; default a new PDF in ${OUT_DIR}`), ...STYLE,
        preview: { type: 'boolean', description: 'share a preview image with the connected host only when the user explicitly asks (default false)' },
        allow_missing: { type: 'boolean', description: 'set true only after the user explicitly confirms that missing characters may be left out' },
      },
    },
    run: (a) => C.fill({
      sheet: inPath(a.sheet), page: a.page, fields: (a.fields ?? []).map((f) => ({ box: f.box, text: f.text, size: f.size_mm, min_size: f.min_size_mm })),
      out: outPath(a.out, 'pdf'), profile: a.profile, output: a.output, pen: a.pen, color: a.color,
      preview: a.preview === true, allowMissing: a.allow_missing === true,
    }),
  },
  {
    name: 'setup_environment',
    description: 'Create penclone\'s private Python environment and install numpy, scipy, pillow, pypdfium2 and matplotlib into it. This downloads packages from PyPI and, when the system has no suitable Python 3, a pinned uv from github.com/astral-sh/uv and a private Python (about 50 MB), so call it only after the user agrees. Everything goes into penclone\'s data folder. get_status shows what is missing.',
    inputSchema: { type: 'object', properties: { force: { type: 'boolean', description: 'delete and recreate the private environment' } } },
    run: (a) => C.setupEnvironment({ force: a.force === true }),
  },
  {
    name: 'create_profile', description: 'Create an empty handwriting profile (samples are added with import_samples).',
    inputSchema: { type: 'object', required: ['name'], properties: { name: str('profile name: letters, digits, . _ -'), lang: str('language (de)') } },
    run: (a) => ({ created: a.name, output: C.createProfile(a) }),
  },
  {
    name: 'create_sample_sheet',
    description: 'Create a sheet to write by hand: the full sample sheet (given sentences, about 30 minutes), a guided sheet of about 15 minutes with what a profile still lacks (next), or only some characters (chars) that are missing. Returns the PDF, the manifest needed for import_samples, and how to write it.',
    inputSchema: { type: 'object', properties: { out: str(`PDF path; default in ${OUT_DIR}`), chars: str('only these characters, e.g. "§@"'), next: { type: 'boolean', description: 'true: guided sheet with the characters that have too few variants in the profile (needs an imported first sheet; German)' }, lang: str('language of the sentences: de or en', { enum: ['de', 'en'] }), profile: str('profile name: the sentences follow its language (set by init / set_preferences lang=)') } },
    run: (a) => C.sampleSheet({ out: outPath(a.out, 'pdf', a.chars ? 'missing' : a.next === true ? 'more' : 'sheet'), chars: a.chars, next: a.next === true, lang: a.lang, profile: a.profile }),
  },
  {
    name: 'import_samples',
    get description() { return 'Add a written sheet and its manifest to a profile, and build the glyphs. Use the vector PDF exported from a tablet notes app, or the capture JSON.' + (experimentalEnabled() ? ' Printed-sheet scans (PDF or image) are experimental and support print handwriting only.' : ''); },
    inputSchema: { type: 'object', required: ['profile', 'pdf', 'manifest'], properties: {
      profile: str('profile name'), get pdf() { return str(experimentalEnabled() ? 'written sheet as vector PDF, or experimental scan as PDF/image' : 'written sheet as a vector PDF'); }, manifest: str('the .json written next to the sheet by create_sample_sheet') } },
    run: (a) => ({ output: C.importSamples({ profile: a.profile, pdf: inPath(a.pdf), manifest: inPath(a.manifest) }) }),
  },
  {
    name: 'start_capture',
    description: 'Start the capture page: returns a link to open in the browser of a tablet with a pen (iPad, Android tablet, Surface; same Wi-Fi). The user writes the sample sheet (or only some characters) with the pen and taps "Done"; the strokes are imported into the profile automatically. The page stays reachable in the local network until then (secret link).',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: str('profile name'), chars: str('only these characters (optional)'), next: { type: 'boolean', description: 'true: guided sheet of about 15 minutes with what the profile still lacks' }, lang: str('language of the sentences and the page: de or en (default: the profile\'s language)', { enum: ['de', 'en'] }) } },
    run: async (a) => {
      const { startCapture } = await import('./capture.js');
      const c = await startCapture({ profile: a.profile, chars: a.chars, next: a.next === true, lang: a.lang, port: 0 });
      c.done.then(() => {});
      return { urls: c.urls, language: c.lang, tell_user: `Open the first link in the browser of your tablet (same Wi-Fi), write each line with the pen, then tap "${c.doneLabel}". Call get_status afterwards.` };
    },
  },
  {
    name: 'list_sources',
    description: 'The written sheets of a handwriting profile (id, kind, size, date, short file hash). A profile can hold several sheets; each import adds one and the build uses all of them.',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: str('profile name') } },
    run: (a) => C.listSources(a),
  },
  {
    name: 'remove_source',
    description: 'Remove one written sheet (see list_sources), or one page of it, from a profile and rebuild the glyphs from the remaining sheets; undone if the rebuild fails. Only after the user explicitly confirmed which sheet to remove.',
    inputSchema: { type: 'object', required: ['profile', 'id', 'confirmed'], properties: {
      profile: str('profile name'), id: str('source id from list_sources, e.g. sample-v2-2 or chars-1'),
      page: num('remove only this page of the sheet (default: the whole sheet)'),
      confirmed: { type: 'boolean', description: 'true only after the user confirmed removing this sheet' }, why: str('short reason for the profile log'),
    } },
    run: (a) => ({ output: C.removeSource({ profile: a.profile, id: a.id, page: a.page, confirmed: a.confirmed === true, why: a.why }) }),
  },
  {
    name: 'build_profile', description: 'Rebuild the glyph libraries of a profile (all, or only v1, v2 or chars).',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: str('profile name'), only: str('v1, v2 or chars', { enum: ['v1', 'v2', 'chars'] }) } },
    run: (a) => ({ output: C.buildProfile(a) }),
  },
  {
    name: 'add_template',
    description: 'Add own paper to a profile: from a scan of an EMPTY page (penclone measures paper type, line spacing and margin lines itself and keeps the scan as background), or from parameters.',
    inputSchema: { type: 'object', required: ['profile', 'name'], properties: {
      profile: str('profile name'), name: str('template name'), from: str('scan or PDF of an empty page'),
      type: str('without a scan: lined, squared, dotted or blank', { enum: ['lined', 'squared', 'dotted', 'blank'] }),
      line_spacing_mm: num('lined: line distance'), grid_mm: num('squared/dotted: grid size'),
      margins: { type: 'array', items: { type: 'string', enum: ['left', 'right'] }, description: 'printed margin lines' },
      background: { type: 'boolean', description: 'keep the scan as background (default true)' } } },
    run: (a) => C.addTemplate({ profile: a.profile, name: a.name, from: inPath(a.from), type: a.type, lineSpacing: a.line_spacing_mm,
      grid: a.grid_mm, margins: a.margins, background: a.background }),
  },
  {
    name: 'set_preferences', description: 'Save the user\'s usual choices in the profile (they can be changed any time; empty string clears one).',
    inputSchema: { type: 'object', required: ['profile'], properties: { ...STYLE, profile: str('profile name'), page: str('a4, a5, letter or WxH mm'),
      lang: str('de'), format: str('pdf, svg, png, xopp, inkml, excalidraw') } },
    run: (a) => C.setPreferences(a),
  },
  {
    name: 'glyph_report', description: 'Quality report of a profile\'s glyphs, with how varied each letter is (enough, thin, too few). A contact sheet image is sent to the connected host only with preview=true, and only when the user explicitly asks the AI to inspect it.',
    inputSchema: { type: 'object', required: ['profile'], properties: {
      profile: str('profile name'),
      preview: { type: 'boolean', description: 'share the full glyph contact sheet with the connected host only when the user explicitly asks (default false)' },
    } },
    run: (a) => {
      const png = join(tmpdir(), `penclone-report-${process.pid}.png`);
      const sheet = a.preview === true ? png : undefined;
      const text = C.glyphReport({ profile: a.profile, sheet });
      if (!sheet) return { report: text };
      try {
        return { report: text, previewPng: readFileSync(png) };
      } finally {
        rmSync(png, { force: true });
      }
    },
  },
  {
    name: 'anonymous_statistics',
    description: 'Numbers only (proportions relative to the x-height, word gaps, line drift) that a volunteer may share to help check penclone\'s general rules. Nothing is sent; show the numbers and let the user decide whether to post them (issue template "Share anonymous statistics").',
    inputSchema: { type: 'object', required: ['profile'], properties: { profile: str('profile name') } },
    run: (a) => C.validate(a),
  },
  {
    name: 'export_profile', description: 'Save a profile as a zip file (backup, other computer).',
    inputSchema: { type: 'object', required: ['profile', 'zip'], properties: { profile: str('profile name'), zip: str('zip file to write') } },
    run: (a) => ({ output: C.exportProfile({ profile: a.profile, zip: outPath(a.zip, 'zip') }) }),
  },
  {
    name: 'import_profile', description: 'Import a profile from a zip file made by export_profile.',
    inputSchema: { type: 'object', required: ['zip'], properties: { zip: str('zip file'), name: str('new name (optional)') } },
    run: (a) => ({ output: C.importProfile({ zip: inPath(a.zip), name: a.name }) }),
  },
];

function inPath(p) {
  if (!p) return p;
  if (PAPERS[p] || !/[\\/.]/.test(p)) return p;            // a paper or template name, not a path
  return isAbsolute(p) ? p : resolve(homedir(), p.replace(/^~[\\/]/, ''));
}

function outPath(p, ext, stem = 'penclone') {
  if (p) return isAbsolute(p) ? p : resolve(homedir(), p.replace(/^~[\\/]/, ''));
  mkdirSync(OUT_DIR, { recursive: true });
  const t = new Date().toISOString().replace(/[-:]/g, '').replace(/\..*/, '').replace('T', '-');
  return join(OUT_DIR, `${stem}-${t}.${ext}`);
}

/** MCP tool result: JSON text (without image bytes) + the preview image, if any. */
function result(r) {
  const content = [];
  const { previewPng, ...rest } = r && typeof r === 'object' && !Array.isArray(r) ? r : { result: r };
  const safe = Array.isArray(rest.fields) ? {
    ...rest,
    fields: rest.fields.map((field) => {
      if (!field || typeof field !== 'object' || Array.isArray(field)) return field;
      const { notWritten, ...summary } = field;
      return typeof notWritten === 'string'
        ? { ...summary, notWrittenCharacters: [...notWritten].length }
        : summary;
    }),
  } : rest;
  content.push({ type: 'text', text: JSON.stringify(safe, null, 1) });
  if (safe.missingAdvice?.ask_user) content.push({ type: 'text', text: safe.missingAdvice.ask_user });
  if (previewPng) content.push({ type: 'image', data: Buffer.from(previewPng).toString('base64'), mimeType: 'image/png' });
  return { content };
}

async function handle(msg) {
  if (!msg || typeof msg !== 'object' || Array.isArray(msg) || msg.jsonrpc !== '2.0' || typeof msg.method !== 'string') {
    const id = msg && typeof msg === 'object' && !Array.isArray(msg) &&
      (msg.id === null || typeof msg.id === 'string' || typeof msg.id === 'number') ? msg.id : null;
    return { jsonrpc: '2.0', id, error: { code: -32600, message: 'Invalid Request' } };
  }
  const { id, method, params } = msg;
  const reply = (res) => (id === undefined ? null : { jsonrpc: '2.0', id, result: res });
  const fail = (code, message) => (id === undefined ? null : { jsonrpc: '2.0', id, error: { code, message } });
  switch (method) {
    case 'initialize': {
      const want = params?.protocolVersion;
      return reply({
        protocolVersion: PROTOCOLS.includes(want) ? want : PROTOCOLS[0],
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: 'penclone', version: VERSION },
        instructions: instructions(),
      });
    }
    case 'ping': return reply({});
    case 'tools/list': return reply({ tools: TOOLS.filter((t) => !t.experimental || experimentalEnabled()).map(({ run, experimental, ...t }) => t) });
    case 'tools/call': {
      const tool = TOOLS.find((t) => t.name === params?.name);
      if (!tool) return fail(-32602, `unknown tool ${params?.name}`);
      try {
        return reply(result(await tool.run(params.arguments ?? {})));
      } catch (e) {
        return reply({ content: [{ type: 'text', text: `penclone: ${e.message}` }], isError: true });
      }
    }
    default:
      if (method?.startsWith('notifications/')) return null;
      return fail(-32601, `method not found: ${method}`);
  }
}

/** Serve on stdin/stdout until stdin closes. */
export function serve(input = process.stdin, output = process.stdout) {
  const rl = createInterface({ input });
  const send = (m) => { if (m) output.write(JSON.stringify(m) + '\n'); };
  let queue = Promise.resolve();
  rl.on('line', (line) => {
    if (!line.trim()) return;
    queue = queue.then(async () => {
      let msg;
      try { msg = JSON.parse(line); } catch { return send({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'parse error' } }); }
      if (Array.isArray(msg)) { for (const m of msg) send(await handle(m)); return; }
      send(await handle(msg));
    });
  });
  return new Promise((res) => rl.on('close', () => queue.then(res)));
}

export { TOOLS, instructions as INSTRUCTIONS };
