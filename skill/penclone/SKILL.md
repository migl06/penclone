---
name: penclone
description: Write text in the user's own handwriting (from their real pen strokes) as PDF, SVG, PNG or editable ink, on blank, lined, squared or dotted paper, on their own scanned paper, or into the fields of a scanned worksheet. Use when the user wants notes, letters, cards or worksheet answers in their handwriting, or wants to set up / improve their handwriting profile. Requires the penclone command line on this computer.
---

# penclone

penclone turns text into the user's own handwriting. It needs a **handwriting profile** made from a sample sheet the user
wrote once. Rendering and profile processing run locally. When MCP is connected, its configured host receives tool responses;
page and glyph preview images are not returned unless the user explicitly asks the AI to inspect them. Host-side handling is
outside penclone's control.

Run every step with the command line (`penclone …`, or `node /path/to/penclone/bin/penclone.js …`). Prefer `--json` where
offered and read the result instead of guessing. If an MCP server named penclone is connected, its tools do the same.

## 1. Always start with the status

```bash
penclone status --json
```

Follow `next` (one step). Mention the `optional` steps briefly; do not push them.

| next.id | what to do |
|---|---|
| `fix-environment` | Python or a Python package is missing (`next.problems` and `environment.problems` list each with its `fix`). Ask first, then run `penclone setup`: it downloads numpy, scipy, pillow, pypdfium2 and matplotlib from PyPI into a private environment, and, when the computer has no Python 3.9 or newer, also a pinned uv and a private Python from github.com/astral-sh (about 50 MB, all inside penclone's data folder, no admin rights). Tell the user that before you run it. If `setup` reports that it could not download (offline), give the user the system install command it names (it may need `sudo`), then run `penclone status` again. Never hide the cause behind a retry. |
| `create-profile` | ask for a profile name, `penclone profile create NAME`, then step `write-samples` |
| `write-samples` | iPad in the same Wi-Fi: `penclone capture NAME`, give the user the link, wait until it reports the import. Otherwise `penclone sample-sheet --out sheet.pdf`, explain the tablet/vector option ([references/writing-samples.md](references/writing-samples.md)), wait for the exported vector PDF, then `penclone import NAME written.pdf --manifest sheet.json`. For an English writer use `--lang en` (or a profile created with `--lang en`: the sheet and the capture page then follow it). A profile can hold several sheets: another sheet later adds variants (`penclone profile sources NAME` lists them); `penclone profile remove-source NAME ID --confirm` removes one (add `--page N` for one page of it), only after the user agreed. An import leaves out pages the profile already holds (rescan or second export). A failed import is undone completely. |
| `build` / `build-chars` | `penclone profile build NAME` (with `--only chars` for build-chars) |
| `ready` | write text (step 3) |

## 2. Ask only what matters, once

First time only: language, output (`paper` = pen on paper, `ipad` = digital ink), paper type. Save the answers:

```bash
penclone prefs NAME output=paper paper=lined pen=ballpoint
```

Everything else has defaults (size and spacing are measured from the user's samples). Do not ask about them unless the
user cares.

## 3. Write text

```bash
penclone render notes.txt -o notes.pdf --json      # the active handwriting; --profile NAME only for another one
```

Every line break starts a new line. Options: [references/options.md](references/options.md). Show the result (open the
PDF or a PNG) and ask if it is fine.

**Missing characters - always ask before saving.** If the JSON result has `confirmationRequired: true`, tell the user which
characters are missing and ask what to do:

1. write them now: `penclone sample-sheet --chars "§@" --out missing.pdf` → the user writes each character between two
   small n, three times → `penclone import NAME written.pdf --manifest missing.json` → render again;
2. leave them out: rerun `penclone render ... --allow-missing` only after the user agrees;
3. replace them in the text (e.g. "§" → "Paragraph").

Never replace a missing character silently and never use a font instead.

**Inspect the result before you hand it over, and draw the words again that look wrong.** Rendering is random: most words are
fine, a few are off. With MCP, do not request `preview: true` unless the user explicitly asks the connected AI to inspect the
image; otherwise rely on the report and let the user open the saved local file. Never claim to have visually inspected an
image that was not returned. When the user authorizes a preview, check the known tells:

- a capital that looks like a lower-case letter, or a lower-case letter as big as a capital;
- brackets, digits or punctuation that are tiny next to the rest of the line, or too far from their neighbours;
- two words glued together, or one gap much wider than the others on the line;
- a stroke that looks shaky or broken, a letter that is not the one in the text.

For detectable glyph and layout warnings, the CLI can run a local advisory check:

```bash
penclone check notes.txt --json
```

It reports missing/substituted characters, line overflow, and ink beyond page edges without saving a document. In MCP, use
`check_handwriting` for the same check. Neither judges legibility or naturalness; always inspect the page yourself.

Collect the words and draw only those again, the rest of the page stays as it is:

```bash
penclone render notes.txt -o notes.pdf --reroll "Käse|Brot,#1"   # every "Käse", the first "Brot," (separated by |); MCP: reroll: ["Käse", "Brot,#1"]
```

Look again, at most three rounds. Naming a word twice draws it twice again (another result each time). Tell the user which
words you changed. This only changes the randomness, never the handwriting itself.

Only if the user explicitly confirms that a specific reroll should persist, save it with its reason:

```bash
penclone correction add NAME WORD --why "the capital looked too small" --confirm [--occurrence N] [--rerolls N]
penclone correction list NAME
penclone correction remove NAME CORRECTION_ID
```

Saved corrections affect later renders for that exact word and are reversible. Never infer confirmation from a preview,
reroll, or silence. With MCP, use `save_correction` only after explicit confirmation; `list_corrections` and
`remove_correction` inspect and undo saved entries.

## 4. Own paper from a scan

If the user has their own paper (a notepad, a school block), ask for a scan or photo of an **empty** page:

```bash
penclone template add block --profile NAME --from empty_page.jpg
```

penclone measures paper type, line spacing and margin lines itself - do not estimate them. Then `--paper block`.

## 5. Worksheets and scanned pages

See [references/worksheets.md](references/worksheets.md): look at the page, decide what goes where, give each answer a rough
box in mm; penclone fits the text, writes on printed lines and reports what does not fit.

## Experimental features (off by default)

These are not part of the normal flow. Do not offer or run them unless the user asks. They are off until the user sets
`PENCLONE_EXPERIMENTAL=1` (or adds `--experimental` to a command; for MCP the variable belongs in the server's environment);
without it the commands refuse with a message that says so, and the MCP tools are not listed. State their limits when you use them.
Overview: [docs/known-issues.md](../../docs/known-issues.md).

- **Scanned sample import** (print handwriting only, approximate centre lines, no timing, pressure or tilt): the filled-in penclone
  sheet imported as image or raster PDF with `penclone import NAME written.png --manifest sheet.json`
  ([references/writing-samples.md](references/writing-samples.md)).
- **`--glyph-set combined`** (first `penclone profile build NAME --experimental`): letters of the user's sentences, filled up from the character sheets;
  measured closer to one writer than the default, not yet compared by readers.
- **`--glyph-set v3`**: curated letters of the old alphabet sheet; small human comparisons still tell it from the user's own writing.
- **Handwriting habit review** (advisory-only, never changes rendering, not validated with other writers):

```bash
penclone habit list NAME
penclone habit discover NAME [TEXT_FILE OCCURRENCES_JSON]
penclone habit inspect NAME ID
penclone habit correct NAME ID OCCURRENCE_ID CLASSIFICATION
penclone habit adopt|ignore NAME ID
penclone habit enable|disable NAME
```

With MCP, `list_habits`, `discover_habits`, `decide_habit`, and `set_habits_enabled` return aggregate counts only (never
strokes, images, or raw profile data). `inspect` and `correct` are local CLI-only commands.

## Rules

- Ask before writing files the user did not ask for; use the paths they give.
- Write only in the user's own handwriting (their own profile). Leave signature fields empty for the user to sign by hand.
- Never send handwriting samples, glyph files or profiles anywhere. A rendered page or glyph contact sheet is a separate,
  explicit preview-sharing choice. `penclone validate NAME` gives anonymous numbers the user may choose to share.
