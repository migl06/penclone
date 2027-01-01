import { LAYOUT, PAPERS, PENS } from '../engine/index.js';
import { FEATURES } from '../lib/experimental.js';

export const defaultHelp = `penclone - text in your own handwriting

Get started:
  penclone setup                    prepare Python packages
  penclone status                   see the next step for this computer
  penclone profile create NAME      start a handwriting profile
  then penclone status              follow the next step it prints

Add your handwriting:
  penclone sample-sheet --out sheet.pdf
  penclone import NAME written.pdf --manifest sheet.json
  penclone capture NAME             or write in a tablet browser

Write:
  penclone render FILE -o FILE.pdf  write a text file (or use --text)

Run penclone <command> --help for options, or penclone help --all for all commands.
Guide: https://migl06.github.io/penclone/guide.html`;

export const allHelp = `penclone commands

Everyday
  setup, status, init                 prepare the computer and see the next step
  profile create NAME                 start a handwriting profile
  sample-sheet, capture, import       add handwriting
  render FILE                         write text

Advanced
  check, fill                         inspect a render; write into worksheet fields
  profile add-sample                  add a sheet using its manifest directly
  profile list|show|build|export|import|sources|remove-source|override|block|unblock
  use, prefs, styles, template        choose handwriting and paper settings
  correction list|add|remove          save or undo a confirmed correction
  report, validate                    inspect glyphs or share anonymous measurements

Integration and experimental
  mcp                                 serve tools over MCP
  habit                               experimental habit review (requires --experimental)
  profile add-notes / import --text / import scan / --glyph-set v3
                                      experimental imports and glyph set (requires --experimental)

Use penclone COMMAND --help for full arguments, options, allowed values and defaults.
Use penclone profile SUBCOMMAND --help for profile options.

Experimental (off by default; set PENCLONE_EXPERIMENTAL=1 or add --experimental):
  penclone habit list|discover|inspect|correct|adopt|ignore|enable|disable ...  ${FEATURES.habits.name}: ${FEATURES.habits.limits}
  penclone import NAME SCAN.png|.jpg|SCAN.pdf --manifest F.json  ${FEATURES['scan-import'].name}: ${FEATURES['scan-import'].limits}
  penclone import NAME NOTES.pdf --text NOTES.txt  ${FEATURES['notes-import'].name}: ${FEATURES['notes-import'].limits}
  --glyph-set v3  ${FEATURES['glyph-set-v3'].name}: ${FEATURES['glyph-set-v3'].limits}`;

const renderCommon = `  --profile NAME       active profile by default
  --paper NAME|SCAN    ${Object.keys(PAPERS).join(', ')}, own template, or scan (default: preference, else blank)
  --output paper|ipad  default: preference, else paper
  --pen NAME           paper: ${Object.keys(PENS.paper).join(', ')}; ipad: ${Object.keys(PENS.ipad).join(', ')} (default: preference)
  --color #RRGGBB      ink color (default: pen color)
  --page SIZE          a4, a5, letter, WxH in mm (default: a4; scan keeps its size)
  --margin MM          one value or top,right,bottom,left (default: 20)
  --size MM            x-height (default: measured, else ${LAYOUT.xHeight} mm)
  --line-spacing MM    blank paper / lined spacing (default: ${LAYOUT.lineSpacing} mm)
  --grid MM            squared / dotted grid size (default: 5 mm)
  --lang de|en         hyphenation language (default: profile language, else de)
  --no-hyphenation     never split words (default: off)
  --pages N            fit to N pages (default: natural page count)
  --seed N             random seed (default: 1)
  --reroll WORDS       reroll words separated by |; add #N for occurrence number
  --glyph-set SET      auto, combined, v1, v2, both (default: auto)
  --glyphs FILE        custom glyph JSON (default: profile library)
  --layout FILE        custom layout JSON (default: profile layout)
  --width MM           stroke width override (default: selected pen)
  --json               print result as JSON (default: off)`;

const fillOptions = `  --profile NAME       active profile by default
  --output paper|ipad  default: preference, else paper
  --pen NAME           default: preference, else ballpoint / pen for output mode
  --color #RRGGBB      ink color (default: selected pen color)
  --size MM            x-height (default: measured from samples)
  --lang de|en         hyphenation language (default: profile language, else de)
  --seed N             random seed (default: 1)
  --reroll WORDS       reroll words separated by |; add #N for occurrence number
  --glyph-set SET      auto, combined, v1, v2, both (default: auto)
  --glyphs FILE        custom glyph JSON (default: profile library)
  --layout FILE        custom layout JSON (default: profile layout)
  --width MM           stroke width override (default: selected pen)
  --json               print result as JSON (default: off)`;

const help = {
  render: `Usage: penclone render FILE|- [options]\nWrite text from a file, stdin, or --text.\n\nOptions:\n${renderCommon}\n  -o, --out FILE       .pdf (default), .svg, .png, .xopp, .inkml, .excalidraw\n  --format NAME        pdf, svg, png, xopp, inkml, excalidraw (default: output extension, else pdf)\n  --text TEXT          write this instead of an input file\n  --allow-missing      confirm by flag that missing characters may be omitted (default: off)\n\nLengths accept mm, cm, in or pt.`,
  check: `Usage: penclone check FILE|- [options]\nCheck locally for detectable missing glyphs, substitutions, overflow and page-edge issues.\n\nOptions:\n${renderCommon}\n  --text TEXT          check this instead of an input file`,
  fill: `Usage: penclone fill SHEET --fields F.json [options]\nWrite text into worksheet fields and fit it to each box.\n\nOptions:\n${fillOptions}\n  --fields FILE        required coordinates and text for each field\n  --sheet-page N       select scan page (default: first page)\n  -o, --out FILE       output path (default: input name + .pdf)\n  --allow-missing      confirm by flag that missing characters may be omitted (default: off)`,
  setup: `Usage: penclone setup [options]\nPrepare a private Python environment and install required packages.\n\nOptions:\n  --python PATH   use this Python (default: discovered Python 3.9+)\n  --managed       install a private Python if needed (default: off)\n  --force         reinstall environment packages (default: off)`,
  status: `Usage: penclone status [--profile NAME] [--json]\nShow environment state and the next step.\n\nOptions:\n  --profile NAME  inspect this profile (default: active profile)\n  --json          print structured status (default: off)`,
  init: `Usage: penclone init [--profile NAME]\nAsk for a profile name, language, output mode and paper, then show the next step. Requires a terminal.\n\nOptions:\n  --profile NAME  use or create this profile (default: first existing profile, else me)`,
  'sample-sheet': `Usage: penclone sample-sheet [options]\nCreate a PDF and matching JSON manifest; write the PDF, then import it.\n\nOptions:\n  --out, -o FILE    PDF path (default: sheet.pdf; chars: missing.pdf; next: more.pdf)\n  --chars CHARS     make a sheet for these characters (default: all sentences)\n  --next            make a sheet for what the profile still lacks (default: off)\n  --lines N         number of lines (default: full sheet)\n  --lang de|en      language (default: profile language, else de)\n  --profile NAME    profile (default: active profile)`,
  import: `Usage: penclone import NAME WRITTEN.pdf|IMAGE --manifest SHEET.json\nAdd a written sample sheet and build the profile.\n\nOptions:\n  --manifest FILE   matching sample-sheet manifest (required for sample sheets)\n  --no-build        import without rebuilding (default: build)\n  --text FILE       experimental notes import with known text (requires --experimental)`,
  capture: `Usage: penclone capture NAME [options]\nWrite a sample sheet in a tablet browser and import the captured strokes.\n\nOptions:\n  --chars CHARS     only these characters (default: all sentences)\n  --next            ask for what the profile still lacks (default: off)\n  --lang de|en      language (default: profile language, else de)\n  --host HOST       listening address (default: 0.0.0.0)\n  --port PORT       listening port (default: 8765)`,
  report: `Usage: penclone report NAME [--sheet FILE]\nShow variant counts and quality measurements for a profile.\n\nOptions:\n  --sheet FILE   also save a glyph contact sheet as PNG (default: no image)`,
  validate: `Usage: penclone validate NAME\nPrint anonymous aggregate numbers for general rule validation; no files are sent.`,
  prefs: `Usage: penclone prefs NAME [key=value ...]\nShow or set preferences. Keys: output, pen, color, paper, page, lang, format. Use key= to clear.\n\nAllowed values: output paper|ipad; language de|en; formats pdf|svg|png|xopp|inkml|excalidraw; pen/paper/page values are listed by penclone styles.\nDefaults: output paper, pen ballpoint, color selected pen color, paper blank, page a4, lang de, format pdf.`,
  styles: `Usage: penclone styles [--profile NAME]\nList built-in papers, pens and formats, and this profile's own templates.\n\nOptions:\n  --profile NAME  include templates for this profile (default: active profile)`,
  template: `Usage: penclone template add NAME --profile PROFILE (--from SCAN | --type TYPE [options])\n       penclone template list --profile PROFILE\nAdd paper measured from an empty scan, or a built-in type.\n\nOptions:\n  --profile NAME        required profile\n  --from FILE           measure an empty scanned page (default: none)\n  --type TYPE           lined, squared, dotted, blank (default: none)\n  --line-spacing MM     line spacing (default: measured or 8 mm)\n  --grid MM             square/dot size (default: 5 mm)\n  --margins LEFT,RIGHT  margins in mm (default: detected)\n  --no-background       omit scan background (default: keep it)`,
  correction: `Usage: penclone correction list PROFILE\n       penclone correction add PROFILE WORD --why REASON --confirm [--occurrence N] [--rerolls N]\n       penclone correction remove PROFILE ID\nSave a reroll only after confirming it; corrections can be removed.\n\nOptions for add:\n  --why TEXT         reason (required)\n  --confirm          explicit confirmation (required to persist)\n  --occurrence N     occurrence in the text (default: all)\n  --rerolls N        reroll count (default: 1)`,
  profile: `Usage: penclone profile SUBCOMMAND [options]\nCreate, inspect, build, back up or manage handwriting profiles.\n\nSubcommands: create, list, show, build, export, import, sources, remove-source, override, block, unblock.\nRun penclone profile SUBCOMMAND --help for exact arguments and options.`,
  'profile create': `Usage: penclone profile create NAME [options]\nCreate an empty profile, or import an alphabet sheet v1.\n\nOptions:\n  --pdf FILE     alphabet sheet (default: none; create empty profile)\n  --sheet NAME   source ID (default: alphabet-v1)\n  --lang LANG    comma-separated de and/or en (default: de)`,
  'profile add-sample': `Usage: penclone profile add-sample NAME --pdf FILE --manifest FILE [options]\nAdd a written sentence or character sheet.\n\nOptions:\n  --pdf FILE       vector PDF, scanned PDF/image, or capture JSON (required)\n  --manifest FILE  sample-sheet manifest (required)\n  --will-build     omit build hint when caller builds immediately (default: off)\n  --build          build immediately; undo the import if build fails (default: off)`,
  'profile add-notes': `Usage: penclone profile add-notes NAME --file FILE --text FILE\nExperimental: add tablet notes with known text and build. Requires --experimental.\n\nOptions:\n  --file FILE  vector PDF or capture JSON (required)\n  --text FILE  UTF-8 text in the same order as the notes (required)`,
  'profile sources': `Usage: penclone profile sources NAME\nList the written sheets in a profile. No options.`,
  'profile remove-source': `Usage: penclone profile remove-source NAME ID [--page N] [--why TEXT] [--confirm]\nRemove one written sheet, or one page, then rebuild. Without --confirm this only previews the change.\n\nOptions:\n  --page N      remove only this page (default: whole source)\n  --why TEXT    reason (default: none)\n  --confirm     perform the removal (default: preview only)`,
  'profile list': `Usage: penclone profile list\nList profiles, languages and sample counts. No options.`,
  'profile show': `Usage: penclone profile show NAME\nShow profile metadata. No options.`,
  'profile override': `Usage: penclone profile override NAME KIND CHARS [--remove] [--why TEXT]\nAdd or remove an optional personal exception.\n\nValues: KIND is clean-dots or align-cap.\nOptions:\n  --remove    remove this exception instead of adding it (default: off)\n  --why TEXT  reason (default: none)`,
  'profile block': `Usage: penclone profile block NAME CHAR VARIANT [--why TEXT]\nBlock a glyph variant from rendering.\n\nOptions:\n  --why TEXT  reason (default: none)`,
  'profile unblock': `Usage: penclone profile unblock NAME CHAR VARIANT [--why TEXT]\nRemove a block on a glyph variant.\n\nOptions:\n  --why TEXT  reason (default: none)`,
  'profile build': `Usage: penclone profile build NAME [--no-fixes] [--only LIBRARY]\nRebuild profile glyph libraries from stored samples.\n\nOptions:\n  --no-fixes        disable post-cut corrections (default: fixes on)\n  --only LIBRARY    v1, v2, chars (default: all available)`,
  'profile export': `Usage: penclone profile export NAME ZIP\nExport a profile backup. No options.`,
  'profile import': `Usage: penclone profile import ZIP [--name NAME]\nImport an exported profile backup.\n\nOptions:\n  --name NAME  rename the imported profile (default: name in archive)`,
  use: `Usage: penclone use [NAME]\nSelect the active profile, or list profiles when NAME is omitted.\n\nNAME default: show current selection.`,
  mcp: `Usage: penclone mcp\nServe penclone tools over MCP using stdin/stdout. Configure the client to run penclone mcp.`,
  habit: `Usage: penclone habit SUBCOMMAND ...\nExperimental profile habit review. Requires PENCLONE_EXPERIMENTAL=1 or --experimental.\n\nSubcommands: list, discover, inspect, correct, adopt, ignore, enable, disable.\nSee docs/known-issues.md for limits.`,
  help: `Usage: penclone help [--all]\nShow the short everyday path, or the complete command catalog.\n\nOptions:\n  --all  show advanced and experimental commands (default: everyday path)`,
};

export function helpFor(command) {
  return help[command] ?? `Usage: penclone ${command} [arguments]\nRun penclone help --all for the command catalog.`;
}
