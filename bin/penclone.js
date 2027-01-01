#!/usr/bin/env node
// @ts-check
/* penclone command line: a thin layer over lib/commands.js, like the MCP server (docs/decisions.md §2, full parity). */
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { createInterface } from 'node:readline/promises';
import * as C from '../lib/commands.js';
import { PAPERS } from '../engine/index.js';
import { describeEnvironment } from '../lib/environment.js';
import { experimentalEnabled, FEATURES, requireExperimental, takeExperimentalFlag } from '../lib/experimental.js';
import { allHelp, defaultHelp, helpFor } from './help.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');

const helpText = () => {
  if (!experimentalEnabled()) return defaultHelp;
  const f = FEATURES;
  return `${defaultHelp}

Experimental (on because PENCLONE_EXPERIMENTAL=1 or --experimental is set):
  penclone habit list|discover|inspect|correct|adopt|ignore|enable|disable ...  ${f.habits.name}: ${f.habits.limits}
  penclone import NAME SCAN.png|.jpg|SCAN.pdf --manifest F.json  ${f['scan-import'].name}: ${f['scan-import'].limits}
  penclone import NAME NOTES.pdf --text NOTES.txt  ${f['notes-import'].name}: ${f['notes-import'].limits}
  --glyph-set v3  ${f['glyph-set-v3'].name}: ${f['glyph-set-v3'].limits}`;
};

const RENDER_OPTS = {
  profile: { type: 'string' }, glyphs: { type: 'string' }, layout: { type: 'string' }, 'glyph-set': { type: 'string' },
  out: { type: 'string', short: 'o' }, text: { type: 'string' }, paper: { type: 'string' }, output: { type: 'string' },
  pen: { type: 'string' }, color: { type: 'string' }, width: { type: 'string' }, page: { type: 'string' },
  margin: { type: 'string' }, size: { type: 'string' }, 'line-spacing': { type: 'string' }, grid: { type: 'string' },
  lang: { type: 'string' }, 'no-hyphenation': { type: 'boolean' }, seed: { type: 'string' }, reroll: { type: 'string' }, json: { type: 'boolean' },
  'allow-missing': { type: 'boolean' },
  fields: { type: 'string' }, 'sheet-page': { type: 'string' }, format: { type: 'string' }, pages: { type: 'string' },
};
const CHECK_OPTS = Object.fromEntries(
  Object.entries(RENDER_OPTS).filter(([name]) => !['out', 'fields', 'sheet-page', 'format', 'allow-missing'].includes(name)),
);
const FILL_OPTS = Object.fromEntries(
  Object.entries(RENDER_OPTS).filter(([name]) => ['profile', 'glyphs', 'layout', 'glyph-set', 'out', 'output', 'pen', 'color', 'width', 'size', 'lang', 'seed', 'reroll', 'json', 'allow-missing', 'fields', 'sheet-page'].includes(name)),
);

const args = (argv, options, extra = {}) => parseArgs({ args: argv, allowPositionals: true, options: { ...options, help: { type: 'boolean', short: 'h' }, ...extra } });

function renderOpts(a) {
  return {
    profile: a.profile, glyphs: a.glyphs, layoutFile: a.layout, glyphSet: a['glyph-set'], out: a.out, text: a.text,
    paper: a.paper, output: a.output, pen: a.pen, color: a.color, width: a.width, page: a.page, margin: a.margin,
    size: a.size, lineSpacing: a['line-spacing'], grid: a.grid, lang: a.lang, hyphenation: !a['no-hyphenation'],
    seed: a.seed, format: a.format, pages: a.pages, reroll: a.reroll, allowMissing: a['allow-missing'] === true,
  };
}

/** Wrong usage: the right one on stderr and exit status 2, so scripts and agents do not take it for success. */
function usage(text) { console.error(text); process.exitCode = 2; }

const list = (o) => Object.entries(o).map(([c, n]) => `${JSON.stringify(c)}×${n}`).join(' ');

async function confirmMissing(r) {
  console.log(`Not in this handwriting and will be left out: ${list(r.missing)}.`);
  console.log(`To add them first: ${r.missingAdvice.cli}`);
  if (!process.stdin.isTTY || !process.stdout.isTTY) {
    console.log('No output was saved. After reviewing the missing characters, rerun with --allow-missing to continue.');
    process.exitCode = 1;
    return false;
  }
  const rl = createInterface({ input: process.stdin, output: process.stdout });
  try {
    const answer = (await rl.question('Continue and leave these characters out? [y/N] ')).trim();
    return /^(y|yes)$/i.test(answer);
  } finally { rl.close(); }
}

function printNext(st) {
  console.log(`→ ${st.next.say}\n  ${st.next.cli}`);
  for (const x of st.optional ?? []) console.log(`  (${x.say})\n    ${x.cli}`);
}

const commands = {
  async render(argv) {
    const { values: a, positionals } = args(argv, RENDER_OPTS);
    if (a.help) return console.log(helpText());
    let r = await C.render({ ...renderOpts(a), input: positionals[0] });
    if (a.json) return console.log(JSON.stringify(r, null, 1));
    if (r.confirmationRequired) {
      if (!await confirmMissing(r)) return console.log('No file written.');
      r = await C.render({ ...renderOpts(a), input: positionals[0], allowMissing: true });
    }
    console.log(`${r.files.join(', ')}: ${r.pages} page(s), ${r.lines} lines, x-height ${r.xHeightMm} mm, line spacing ${r.lineSpacingMm} mm`);
    console.log(`  paper ${r.paper}, ${r.output} / ${r.pen}; glyphs ${r.glyphSet ? `${r.glyphSet}: ` : ''}${r.glyphs.join(' + ')}; from your samples: ${r.measuredFromSamples.join(', ') || 'nothing (defaults are assumptions)'}`);
    if (r.fitted) console.log(`  fitted to ${r.fitted.pages} page(s): x-height ${r.fitted.xHeightMm} mm (natural ${r.fitted.natural} mm)`);
    if (Object.keys(r.substituted).length) console.log(`  drawn with a look-alike: ${list(r.substituted)}`);
    if (r.overflow.length) console.log(`  too long for a line, written past the margin: ${r.overflow.join(', ')}`);
    if (r.missingAdvice) console.log(`  not in your handwriting (left out): ${list(r.missing)}\n  to add them: ${r.missingAdvice.cli}`);
  },
  async check(argv) {
    const { values: a, positionals } = args(argv, CHECK_OPTS);
    if (a.help) return console.log(helpText());
    if (!positionals[0] && a.text == null) return usage('usage: penclone check FILE|- [options]');
    const r = await C.check({ ...renderOpts(a), input: positionals[0] });
    if (a.json) return console.log(JSON.stringify(r, null, 1));
    console.log(`Automated checks for ${r.pages} page(s). ${r.limitations}`);
    if (!r.findings.length) console.log('No findings from the checks that are implemented.');
    for (const f of r.findings) {
      const location = `page ${f.page}, line ${f.line}`;
      const detail = f.character ? ` ${JSON.stringify(f.character)}` : f.word ? ` ${JSON.stringify(f.word)}` : '';
      console.log(`  warning (${location}):${detail} ${f.message} Next: ${f.nextAction}`);
    }
  },
  async fill(argv) {
    const replacements = {
      '--text': 'put each answer in the fields JSON', '--paper': 'the input scan supplies the paper', '--page': 'use --sheet-page to select the scan page',
      '--margin': 'the field boxes define the writing area', '--line-spacing': 'line positions come from the input scan', '--grid': 'grid settings do not apply to a scanned sheet',
      '--no-hyphenation': 'fill uses the language selected by --lang', '--pages': 'fill writes the input sheet once', '--format': 'choose the output format through the extension in --out',
    };
    const unsupported = argv.find((x) => replacements[x]);
    if (unsupported) return usage(`penclone fill does not use ${unsupported}; ${replacements[unsupported]}`);
    const { values: a, positionals } = args(argv, FILL_OPTS);
    if (!positionals[0]) return usage('usage: penclone fill SHEET --fields F.json [options]');
    let r = await C.fill({ ...renderOpts(a), sheet: positionals[0], fields: a.fields, page: a['sheet-page'] ? Number(a['sheet-page']) : undefined });
    if (a.json) return console.log(JSON.stringify(r, null, 1));
    if (r.confirmationRequired) {
      if (!await confirmMissing(r)) return console.log('No file written.');
      r = await C.fill({ ...renderOpts(a), sheet: positionals[0], fields: a.fields, page: a['sheet-page'] ? Number(a['sheet-page']) : undefined, allowMissing: true });
    }
    console.log(`${r.files.join(', ')} (scan straightened by ${r.skewCorrectedDeg}°)`);
    for (const f of r.fields) {
      console.log(`  field ${f.field}: ${f.fits ? 'fits' : 'DOES NOT FIT'}${f.sizeMm ? `, x-height ${f.sizeMm} mm, ${f.lines} line(s)${f.onRuledLines ? ' on the printed lines' : ''}` : ''}${f.advice ? ` - ${f.advice}` : f.reason ? ` - ${f.reason}` : ''}`);
    }
    if (r.missingAdvice) console.log(`  not in your handwriting: ${r.missingAdvice.chars}\n  to add them: ${r.missingAdvice.cli}`);
  },
  async status(argv) {
    const { values: a } = args(argv, { profile: { type: 'string' }, json: { type: 'boolean' } });
    const st = C.status({ profile: a.profile });
    if (a.json) return console.log(JSON.stringify(st, null, 1));
    if (st.profile) {
      console.log(`profile ${st.profile}: ${st.sources.join(', ') || 'no samples'}${st.ready ? `, ${st.glyphChars} characters${st.measuredLayout ? ', line habits measured' : ''}` : ''}`);
      if (Object.keys(st.preferences).length) console.log(`  preferences: ${Object.entries(st.preferences).map(([k, v]) => `${k}=${v}`).join(' ')}`);
    } else if (st.profiles.length) console.log(`profiles: ${st.profiles.join(', ')}`);
    console.log(`environment: ${describeEnvironment(st.environment)}`);
    printNext(st);
  },
  async setup(argv) {
    const { values: a } = args(argv, { python: { type: 'string' }, force: { type: 'boolean' }, managed: { type: 'boolean' } });
    const r = await C.setupEnvironment({ python: a.python, force: a.force, managed: a.managed, log: (line) => console.log(line) });
    console.log(r.summary);
    for (const p of r.problems) console.log(`  ${p.required ? 'missing' : 'optional'}: ${p.say}\n    fix: ${p.fix}`);
    console.log(r.ready ? 'Ready to import. Next: penclone status' : 'Not ready yet. Run the fix commands above, then: penclone status');
    if (!r.ready) process.exitCode = 1;
  },
  async init(argv) {
    const { values: a } = args(argv, { profile: { type: 'string' } });
    if (!process.stdin.isTTY) { console.log('init asks questions; run it in a terminal. Without questions: penclone status'); return; }
    const rl = createInterface({ input: process.stdin, output: process.stdout });
    const ask = async (q, def, choices) => {
      for (;;) {
        const v = (await rl.question(`${q}${choices ? ` (${choices.join('/')})` : ''} [${def}]: `)).trim() || def;
        if (!choices || choices.includes(v)) return v;
        console.log(`  please choose one of: ${choices.join(', ')}`);
      }
    };
    try {
      const names = C.listProfiles().map((p) => p.name);
      const name = a.profile ?? await ask('Name of your handwriting profile', names[0] ?? 'me');
      if (!names.includes(name)) { C.createProfile({ name, lang: 'de' }); console.log(`  created profile ${name}`); }
      const lang = await ask('Language', 'de', ['de', 'en']);
      const output = await ask('Output: pen on paper, or digital ink like on the iPad', 'paper', ['paper', 'ipad']);
      const paper = await ask('Paper', output === 'ipad' ? 'dotted' : 'blank', Object.keys(PAPERS));
      console.log('  saved:', JSON.stringify(C.setPreferences({ profile: name, lang, output, paper })));
      console.log('  pen, colour and sizes start with defaults; change them any time with: penclone prefs', name, 'pen=fineliner');
      printNext(C.status({ profile: name }));
    } finally { rl.close(); }
  },
  async prefs(argv) {
    const [name, ...kv] = argv;
    if (!name) return usage('usage: penclone prefs NAME [key=value ...]   keys: output pen color paper page lang format');
    const set = Object.fromEntries(kv.map((x) => { const i = x.indexOf('='); if (i < 0) throw new Error(`use key=value, got ${x}`); return [x.slice(0, i), x.slice(i + 1)]; }));
    console.log(JSON.stringify(Object.keys(set).length ? C.setPreferences({ profile: name, ...set }) : C.status({ profile: name }).preferences ?? {}, null, 1));
  },
  async template(argv) {
    const [sub, ...rest] = argv;
    const { values: a, positionals } = args(rest, { profile: { type: 'string' }, from: { type: 'string' }, type: { type: 'string' },
      'line-spacing': { type: 'string' }, grid: { type: 'string' }, margins: { type: 'string' }, 'no-background': { type: 'boolean' } });
    if (sub === 'add' && positionals[0]) {
      const r = C.addTemplate({ profile: a.profile, name: positionals[0], from: a.from, type: a.type, lineSpacing: a['line-spacing'],
        grid: a.grid, margins: a.margins?.split(','), background: !a['no-background'] });
      return console.log(JSON.stringify(r, null, 1));
    }
    if (sub === 'list') return console.log(JSON.stringify(C.styles({ profile: a.profile }).ownTemplates));
    usage('usage: penclone template add NAME --profile P (--from SCAN | --type lined|squared|dotted|blank ...)  |  template list --profile P');
  },
  async styles(argv) {
    const { values: a } = args(argv, { profile: { type: 'string' } });
    console.log(JSON.stringify(C.styles({ profile: a.profile }), null, 1));
  },
  async 'sample-sheet'(argv) {
    const { values: a } = args(argv, { out: { type: 'string', short: 'o' }, chars: { type: 'string' }, next: { type: 'boolean' }, lines: { type: 'string' }, lang: { type: 'string' }, profile: { type: 'string' } });
    if (a.chars !== undefined && !a.chars.trim()) return usage('usage: penclone sample-sheet --chars "§@" --out missing.pdf   (name at least one character)');
    const r = C.sampleSheet({ out: a.out ?? (a.chars ? 'missing.pdf' : a.next ? 'more.pdf' : 'sheet.pdf'), chars: a.chars, next: a.next, lines: a.lines, lang: a.lang, profile: a.profile });
    console.log(`${r.pdf}\n${r.howToWrite}\nthen: ${r.next}`);
  },
  async import(argv) {
    const { values: a, positionals } = args(argv, { manifest: { type: 'string' }, text: { type: 'string' }, 'no-build': { type: 'boolean' } });
    if (positionals.length >= 2 && a.text) {
      if (a.manifest || a['no-build']) throw new Error('--text imports your own notes; it cannot be used with --manifest or --no-build');
      return console.log(C.importNotes({ profile: positionals[0], file: positionals[1], text: a.text }));
    }
    if (positionals.length < 2 || !a.manifest) return usage('usage: penclone import NAME WRITTEN.pdf|IMAGE --manifest SHEET.json');
    console.log(C.importSamples({ profile: positionals[0], pdf: positionals[1], manifest: a.manifest, build: !a['no-build'] }));
  },
  async capture(argv) {
    const { values: a, positionals } = args(argv, { chars: { type: 'string' }, next: { type: 'boolean' }, port: { type: 'string' }, host: { type: 'string' }, lang: { type: 'string' } });
    if (!positionals[0]) return usage('usage: penclone capture NAME [--chars C | --next] [--lang de|en] [--port 8765] [--host 0.0.0.0]');
    const { startCapture } = await import('../lib/capture.js');
    const c = await startCapture({ profile: positionals[0], chars: a.chars, next: a.next, lang: a.lang, port: a.port ? Number(a.port) : undefined, host: a.host });
    console.log('Open this in the browser of your tablet (same Wi-Fi) and write with the pen:');
    for (const u of c.urls) console.log('  ' + u);
    console.log('The page is reachable in your local network while this runs; the link contains a secret. Ctrl+C stops it.');
    const r = await c.done;
    console.log(r.ok ? `imported ${r.strokes} strokes\n${r.output}` : `stopped: ${r.error}`);
  },
  async validate(argv) {
    const r = C.validate({ profile: argv[0] });
    console.log(JSON.stringify(r, null, 1));
    console.error('\nOnly numbers relative to your own x-height - no strokes, images or text. If you like, paste them into a new issue:\n'
      + 'https://github.com/migl06/penclone/issues/new?template=share_statistics.yml');
  },
  async report(argv) {
    const { values: a, positionals } = args(argv, { sheet: { type: 'string' } });
    console.log(C.glyphReport({ profile: positionals[0], sheet: a.sheet }));
  },
  async correction(argv) {
    const [sub, ...rest] = argv;
    if (sub === 'list' && rest[0]) return console.log(JSON.stringify(C.listCorrections({ profile: rest[0] }), null, 1));
    if (sub === 'add') {
      const { values: a, positionals } = args(rest, {
        occurrence: { type: 'string' }, rerolls: { type: 'string' }, why: { type: 'string' }, confirm: { type: 'boolean' },
      });
      if (!positionals[0] || !positionals[1]) return usage('usage: penclone correction add PROFILE WORD --why REASON --confirm [--occurrence N] [--rerolls N]');
      return console.log(JSON.stringify(C.addCorrection({
        profile: positionals[0], word: positionals[1], occurrence: a.occurrence === undefined ? undefined : Number(a.occurrence),
        rerolls: a.rerolls === undefined ? 1 : Number(a.rerolls), why: a.why, confirmed: a.confirm,
      }), null, 1));
    }
    if (sub === 'remove' && rest[0] && rest[1]) return console.log(JSON.stringify(C.removeCorrection({ profile: rest[0], id: rest[1] }), null, 1));
    usage('usage: penclone correction list PROFILE | add PROFILE WORD --why REASON --confirm [--occurrence N] [--rerolls N] | remove PROFILE ID');
  },
  async habit(argv) {
    requireExperimental('habits');
    const [sub, ...rest] = argv;
    if (sub === 'list' && rest[0]) return console.log(JSON.stringify(C.listHabits({ profile: rest[0] }), null, 1));
    if (sub === 'discover' && rest[0]) {
      return console.log(JSON.stringify(C.discoverHabits({
        profile: rest[0],
        ...(rest[1] && rest[2] ? { text: rest[1], occurrences: rest[2] } : {}),
      }), null, 1));
    }
    if (sub === 'adopt' && rest[0] && rest[1]) return console.log(JSON.stringify(C.decideHabit({ profile: rest[0], id: rest[1], decision: 'adopt' }), null, 1));
    if (sub === 'ignore' && rest[0] && rest[1]) return console.log(JSON.stringify(C.decideHabit({ profile: rest[0], id: rest[1], decision: 'ignore' }), null, 1));
    if (sub === 'inspect' && rest[0] && rest[1]) return console.log(JSON.stringify(C.inspectHabit({ profile: rest[0], id: rest[1] }), null, 1));
    if (sub === 'correct' && rest[0] && rest[1] && rest[2] && rest[3]) {
      return console.log(JSON.stringify(C.correctHabitOccurrence({
        profile: rest[0], id: rest[1], occurrenceId: rest[2], classification: rest[3],
      }), null, 1));
    }
    if (sub === 'disable' && rest[0]) return console.log(JSON.stringify(C.setHabitsEnabled({ profile: rest[0], enabled: false }), null, 1));
    if (sub === 'enable' && rest[0]) return console.log(JSON.stringify(C.setHabitsEnabled({ profile: rest[0], enabled: true }), null, 1));
    usage('usage: penclone habit list PROFILE | discover PROFILE [TEXT_FILE OCCURRENCES_JSON] | inspect PROFILE ID | correct PROFILE ID OCCURRENCE_ID CLASSIFICATION | adopt PROFILE ID | ignore PROFILE ID | enable PROFILE | disable PROFILE');
  },
  async profile(argv) {
    if (argv[0] === 'sources') {
      const r = C.listSources({ profile: argv[1] });
      for (const x of r.sources) {
        const what = x.sheet === 'chars' ? `characters ${x.chars ?? ''}` : x.sentences ? `${x.sentences} ${x.sheet === 'notes' ? 'lines' : 'sentences'}, ${x.pages} page(s)` : `${x.pages ?? '?'} page(s)`;
        console.log(`${x.id.padEnd(14)} ${String(x.sheet).padEnd(11)} ${what}, added ${x.added ?? '?'}${x.sha256 ? `, file ${x.sha256}` : ''}`);
      }
      if (!r.sources.length) console.log(`profile ${r.profile} has no written sheets yet: penclone import ${r.profile} written.pdf --manifest sheet.json`);
      return;
    }
    C.python('pipeline/profiles.py', argv, { inherit: true });
  },
  async use(argv) {
    const r = C.useProfile({ name: argv[0] });
    if (!r.profiles.length) return console.log('no handwriting profile yet - run: penclone status');
    for (const n of r.profiles) console.log(`${n === r.active ? '*' : ' '} ${n}`);
    if (!r.active) console.log('no active handwriting yet: penclone use NAME');
    else if (argv[0]) console.log(`active handwriting: ${r.active} (used whenever --profile is not given)`);
  },
  async mcp() { (await import('../lib/mcp.js')).serve(); },
  async help(argv) { console.log(argv.includes('--all') ? allHelp : helpText()); },
};

async function main(argv) {
  const [cmd, ...rest] = argv;
  if (cmd === '--version' || cmd === '-v') return console.log(JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).version);
  const f = commands[cmd ?? 'help'] ?? (['-h', '--help'].includes(cmd) ? commands.help : null);
  if (f && rest.some((x) => x === '--help' || x === '-h')) {
    if (cmd === 'help') return console.log(rest.includes('--all') ? allHelp : helpText());
    if (cmd === 'profile' && ['--help', '-h'].includes(rest[0])) return console.log(helpFor('profile'));
    if (cmd === 'profile' && rest[0]) {
      return console.log(helpFor(`profile ${rest[0]}`));
    }
    return console.log(helpFor(cmd ?? 'help'));
  }
  if (!f) { console.error(`unknown command: ${cmd}\n\n${helpText()}`); process.exitCode = 2; return; }
  await f(rest);
}

main(takeExperimentalFlag(process.argv.slice(2))).catch((e) => {
  if (!e.quiet) console.error('penclone:', e.message);          // quiet: the child already printed its message
  process.exitCode = 1;
});
