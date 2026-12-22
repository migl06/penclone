# User guide

From zero to text in your own handwriting.

## 1. Install

penclone needs Node.js 22, 24, or 26. Profile creation and sample import also run Python 3.9 or newer with
`numpy scipy pillow pypdfium2` (and `matplotlib` for `penclone report --sheet`). PDFs are read with PDFium (installed by pip with
`pypdfium2`) and PNG output is made in Node.js, so no system program is needed.

```bash
npm install -g penclone
penclone setup      # private Python environment in penclone's data folder, packages from PyPI
penclone status     # what is missing, with the one command that fixes it on your system
```

You do not have to install Python first. `setup` uses a Python 3.9 or newer from the system; without one it downloads a pinned
uv (checked against a SHA-256 in penclone) and lets it install a private Python 3.12 into penclone's data folder, about 50 MB, no
admin rights. `penclone setup --managed` always does that, `--python PATH` or the `PYTHON` variable use a Python of your own
and never download one. Offline, `setup` says what it could not fetch and names the system command
(`sudo apt install python3 python3-venv`, `brew install python`, ...). Everything `setup` adds is in `$PENCLONE_HOME`
(`venv/` and `uv/`; default `~/.local/share/penclone`): delete both folders to remove it. Node does not read `HTTP_PROXY` for the uv download
unless `NODE_USE_ENV_PROXY=1` is set (recent Node versions); behind a proxy set it, or install Python yourself. When a package is missing, a command stops with one line and its
fix before it changes anything. On Windows the data folder is `%LOCALAPPDATA%\penclone`, and the whole user flow runs in CI on `windows-latest` (#73). `penclone capture` listens on your network; if Windows Firewall asks, allow Node on private networks, or use `--host 127.0.0.1` for this computer only.

`penclone setup` and the poppler-free PDF and PNG handling exist from 0.2.0. The published beta `0.1.0-beta.2` still needs poppler; make the environment by hand:

```bash
npm install -g penclone@beta
python3 -m venv "$HOME/.venvs/penclone"
"$HOME/.venvs/penclone/bin/python" -m pip install numpy scipy pillow matplotlib
export PYTHON="$HOME/.venvs/penclone/bin/python"      # keep this line in your shell startup file
sudo apt install poppler-utils                        # macOS: brew install poppler
penclone status
```

`penclone status` always tells you the next step.

## 2. Teach it your handwriting (once, about 30 minutes)

```bash
penclone profile create me
penclone sample-sheet --out sheet.pdf
```

`sheet.pdf` contains given sentences, each with a ruled line below. Write them in your normal **print** handwriting
(letters one by one; where you usually join two letters, join them). penclone is not made for cursive.

- **On a tablet with a pen (recommended)** – iPad with Apple Pencil, Android tablet, Surface, …: open the PDF in a notes app
  (GoodNotes, Notability, Xournal++ or similar), write with the pen and export the pages as PDF. The app must keep the strokes
  as vector lines in the export; that gives the cleanest result.
- **Directly in the tablet's browser:** `penclone capture me` prints a link; open it in the browser on the tablet (same Wi-Fi),
  write with the pen (the finger scrolls), tap “Done” (“Fertig” on the German page) – the strokes are imported at once, with time and pressure.
- **Experimental, off by default: on paper and scan it:** (turn it on with `PENCLONE_EXPERIMENTAL=1` or `--experimental`) fill in the penclone sample sheet, then import the scan or a raster PDF with its
  `sheet.json` manifest: `penclone import me written.png --manifest sheet.json`. This recovers approximate centre lines and
  has no timing, pressure or tilt data. It is intended for print handwriting, not cursive; clean, evenly lit scans work best.
  Use a multi-page PDF for a multi-page sample sheet; a single image contains only one page. A scan of *empty* paper as a
  template also works, see 5.

Write every sentence on the line below it, normally and at normal speed – not extra neat. If you slip, cross out the whole
sentence and write it again.

```bash
penclone import me written.pdf --manifest sheet.json
```

penclone assigns the strokes to letters, builds several variants per character and measures your word gaps, how your baseline
drifts and how your lines slope. The sample sheet has German and English sentences: see “English” below.

**Experimental, off by default: your own notes.** If you have pages in your print handwriting from a tablet (vector PDF) and a text
file of what they say, add them after your first sheet:

```bash
penclone import me notes.pdf --text notes.txt --experimental
penclone profile remove-source me notes --confirm      # takes them out again
```

The text needs the same words in the same order; its line breaks do not matter. penclone matches it to the written lines and uses only
lines that no other word fits better. Lines with a word more or less, crossed-out or underlined words, formulas and drawings are skipped, and
the output lists them with the reason, then the letters gained per character. A line is also skipped when penclone is not sure, about three in ten on the sheet we measured. The import takes some seconds per line. Only the strokes and words of the lines that are used are
stored in the profile, on your computer. Not supported: scans and photos, cursive, slanted or curved lines, several columns.

**Guided sheets: fill the gaps.** One sheet gives few variants of capitals, rare letters, digits and punctuation.
`penclone status` lists the characters that have fewer than 6 variants (frequent letters) or 3 (all others) and recommends
a guided sheet: about 15 minutes of German sentences, chosen for what your profile still lacks. Each sheet is optional; how many
you need depends on how many letters penclone can cut out cleanly. The choice looks at your profile, so import one sheet
before you make the next.

```bash
penclone sample-sheet --next --profile me --out more.pdf   # or on the tablet: penclone capture me --next
penclone import me written-more.pdf --manifest more.json
```

`penclone report me` shows how varied your letters are: how many really different variants a letter has, and how many look-alike
pairs a page of text will show compared with a page written by hand. Letters graded *too few* gain most from another sheet.
With an alphabet sheet the report has two sections: new sentence sheets add to the letters of `--glyph-set v2`, not to those of the alphabet sheet.

If `status` names characters that it could rarely cut out of your sentences, write those with `--chars` (see 4).

**More samples later.** A profile can hold several written sheets. Write another sheet on another day (more variants of
every letter, a better average of your word gaps) and import it the same way; the build uses all of them and brings them to
the same size:

```bash
penclone sample-sheet --out sheet2.pdf                          # write it, then:
penclone import me written2.pdf --manifest sheet2.json         # added as sample-v2-2
penclone profile sources me                                     # which sheets the profile holds
penclone profile remove-source me sample-v2-2 --confirm         # take one out again; the glyphs are rebuilt from the rest
penclone profile remove-source me sample-v2 --page 2 --confirm  # or stop using only one page of a sheet
```

The same file cannot be imported twice. A rescan or a second export of a page the profile already holds is recognised by
its ink and left out; if every page is such a repeat, nothing is imported. Writing the same text again is new writing and
counts (the limits of this check are assumptions, tested with synthetic pages only). Removing one page keeps the sheet file
in the profile folder; remove the whole source to delete it.

**Different styles.** A profile pools all its sheets. If you write very differently in, say, fast notes and on a careful
card, use one profile per style (`penclone profile create me-notes`) and choose with `penclone use` or `--profile`. Whether
pooling hurts has not been measured.

If an import fails (a broken PDF, say), it is undone completely and the profile is as
it was before; nothing is left half-way. The statistics of `penclone validate` and the habit review still read the first sheet only.

**English.** The sample sheet and the capture page also exist in English: sentences chosen by English letter and pair
frequency (th, he, in, er, an, …), with apostrophes and English punctuation. Create the profile with `--lang en`, or give the
language once; the sheet and the capture page then follow the profile:

```bash
penclone profile create me --lang en
penclone sample-sheet --profile me --out sheet.pdf    # or: penclone sample-sheet --lang en --out sheet.pdf
penclone capture me                                    # English page on the tablet; --lang de for German
```

The instructions on the sheet are in English for both languages. German stays the default when no language is set.
Hyphenation exists for German only; English text is not hyphenated.

## 3. Write

```bash
penclone render notes.txt -o notes.pdf
penclone render notes.txt --paper lin27 --pen fineliner -o notes.pdf      # German Lineatur 27, fineliner
penclone render notes.txt --paper squared -o notes.pdf                    # squared (every second line)
penclone render notes.txt --output ipad --paper dotted -o notes.pdf       # like a notes app
penclone render notes.txt -o notes.xopp                                   # editable in Xournal++
penclone styles                                                           # everything available
penclone init                                                             # asks language, output and paper once
penclone prefs me paper=lined pen=fineliner                               # change any time; "paper=" clears one
```

penclone renders the text you supply; it does not rewrite wording, spelling or punctuation style. To request a particular
style or to correct errors, change or instruct the text-generating AI before passing the result to penclone. penclone does
not provide controls for intentional misspellings or punctuation changes and does not promise exact preservation of characters
or layouts that its profile does not support.

Check for detectable glyph and page-edge issues without saving a render:

```bash
penclone check notes.txt --json
```

The local advisory report includes missing or substituted characters, line overflow, and ink beyond page edges. It does not
judge legibility or naturalness; inspect the rendered page yourself.

When a render or worksheet contains characters missing from the profile, penclone shows them before saving. In an interactive
CLI run, confirm that you want them omitted. In a non-interactive run, inspect the JSON result and rerun with `--allow-missing`
only if omission is intended. MCP returns `confirmationRequired`; ask the user, then call again with `allow_missing: true` only
if they choose to omit the characters. Otherwise, write them on a targeted sheet or change the text.

If a word looks wrong, reroll it for this render first. Save that reroll for future renders only after the user confirms:

```bash
penclone render notes.txt -o notes.pdf --reroll "Käse"
penclone correction add me Käse --why "the K looked too small" --confirm
penclone correction list me
penclone correction remove me c-...
```

The correction records the exact word and reason in the local profile; it does not learn from previews or rerolls automatically.
In MCP, use `save_correction` only after explicit confirmation, `list_corrections` to inspect, and `remove_correction` to undo.

Habit review is experimental and off by default (set `PENCLONE_EXPERIMENTAL=1` or add `--experimental`; see [known issues](known-issues.md)).
For a profile with a known-text `sample-v2` source, `penclone habit discover PROFILE` maps the expected text to local
occurrences and finds recurring letter-pair or contextual-form candidates. Separate local `TEXT_FILE OCCURRENCES_JSON`
arguments remain available for other occurrence sources. Review findings with `penclone habit list`, inspect matched local
examples with `penclone habit inspect PROFILE ID`, correct individual occurrence classifications with
`penclone habit correct PROFILE ID OCCURRENCE_ID CLASS` (recalculating counts and frequencies and keeping corrections across
later runs), then `adopt` or `ignore` one finding. `disable` turns
all habit review off profile-wide. MCP exposes only the aggregate review, adopt, ignore and disable operations; it never
returns private examples, crops, stroke coordinates or raw profile data. Tablet trajectory/lift evidence can classify an occurrence;
a scan contact alone remains uncertain. Accepted habits are review decisions, not automatic rendering rules.

Several handwritings (your neat and your everyday writing, or one profile for each person who uses penclone on this
computer with their own writing): make one profile for each. One of them is
active and is used without asking; it changes only when you say so:

```bash
penclone use                       # all handwritings, * = active
penclone use neat                  # from now on this one, until you switch again
penclone render letter.txt --profile everyday -o letter.pdf   # another one just this once
```

In an AI app: "use my neat handwriting from now on".

Every line break in the text is a line break on the paper. Long words are split at the end of a line only when a large gap would
be left otherwise. `--seed 2` gives another version of the same text.

## 4. Missing characters

If you never wrote a character (e.g. `§`), penclone will not save a render or worksheet that omits it until you confirm. There
is no font fallback. To add it, write a targeted sheet:

```bash
penclone sample-sheet --chars "§@" --out missing.pdf
# write each character between two small n, three times ("n§n n§n n§n")
penclone import me missing-written.pdf --manifest missing.json
```

## 5. Your own paper

Scan or photograph an **empty** page of your notepad:

```bash
penclone template add pad --profile me --from empty_page.jpg
penclone render notes.txt --paper pad -o notes.pdf
```

penclone straightens the scan, recognises lined, squared, dotted or blank paper, measures line spacing and margin lines, and keeps
the scan as background (`--no-background`: measurements only).

## 6. Worksheets

Give each answer a rough box in mm from the top-left corner (`fields.json`):

```json
{"fields": [{"box": [18, 50, 175, 28], "text": "Confidentiality, integrity and availability"}]}
```

```bash
penclone fill worksheet.pdf --fields fields.json -o filled.pdf
```

penclone writes on printed answer lines inside the box, writes smaller if needed (never unreadably small) and reports what does
not fit. With an AI app (section 7), the AI decides the boxes for you.

## 7. With an AI app (MCP)

```bash
claude mcp add penclone -- penclone mcp          # Claude Code
```

Claude Desktop (`claude_desktop_config.json`): `{"mcpServers": {"penclone": {"command": "penclone", "args": ["mcp"]}}}`.

Then just ask, e.g. “write these notes in my handwriting on lined paper” or “fill in this worksheet” (with a scan). When
characters are missing, the AI asks you what to do. The MCP tool `check_handwriting` runs the same local advisory check as
`penclone check` without saving a document. Files without a given path go to `~/penclone/`. For agents that run commands
there is the skill in `skill/penclone/`.

## 8. Privacy and limits

Samples, glyphs and profiles stay on your computer (`~/.local/share/penclone/`). MCP page previews and glyph contact sheets
are off by default; with `preview: true`, the configured MCP host receives the image and handles it according to its own
behavior. This does not establish that it is uploaded to a cloud service. Backup: `penclone profile export me me.zip`.
To help: `penclone validate me` prints numbers only (proportions, gaps) that you may paste into an issue to check the
general rules. penclone writes your own handwriting in print (not cursive); signatures you still write yourself.

## 9. Experimental JavaScript API: replace one word

The engine can replace a word in a newly rendered, single-line document before exporting it:

```js
import { loadProfile } from 'penclone/node';
import { render, replaceWord, undoWordEdit, toXournal } from 'penclone';

const { lib, layout } = loadProfile('me');
const options = { ...layout, seed: 7 };
const original = render(lib, 'Heute ein kurzer Text', options);
const edit = replaceWord(original, lib, 1, 'neuer', options);
const editableInk = toXournal(edit.document);
const restored = undoWordEdit(edit); // the exact original document
```

Pass the same glyph library and layout options used for the original render. Replacements that need a new line, do not fit
before the next word, or use unsupported characters are rejected without changing the source document. All non-target ink
keeps its original coordinates; the replacement is still vector strokes. This prototype edits only the in-memory document:
it does not read or modify saved files, import scans, or reflow surrounding text.
