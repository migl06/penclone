# User guide

From zero to text in your own handwriting. Deutsch: [de/anleitung.md](de/anleitung.md).

## 1. Install

Until the npm beta is published, install the current GitHub version. It needs Node.js 22, 24, or 26; Python 3 with `numpy scipy pillow`,
and poppler (`pdftocairo`, `pdftoppm`). Poppler is used for scans and worksheets.

```bash
npm install -g --allow-git=all github:migl06/penclone
python3 -m venv "$HOME/.venvs/penclone"
"$HOME/.venvs/penclone/bin/python" -m pip install numpy scipy pillow
export PYTHON="$HOME/.venvs/penclone/bin/python"
sudo apt install poppler-utils                  # macOS: brew install poppler
penclone status
```

The install command explicitly opts in to Git dependencies for this command.
[npm 12 disables them by default](https://docs.npmjs.com/cli/using-npm/config/#allow-git).
Keep the `PYTHON` setting in your shell startup file so penclone uses this environment in future terminals.

The GitHub install follows the repository's default branch; it is not a version-pinned release. `penclone report` also needs
`matplotlib` (`"$HOME/.venvs/penclone/bin/python" -m pip install matplotlib`). Windows is not currently covered by the
documented install and validation path.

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
  write with the pen (the finger scrolls), tap “Fertig” – the strokes are imported at once, with time and pressure.
- **Experimental: on paper and scan it:** fill in the penclone sample sheet, then import the scan or a raster PDF with its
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
drifts and how your lines slope. The sample sheet is in German for now; English sentences come with the English language pack.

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
