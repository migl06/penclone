# Changelog

## Unreleased

- **Find the command you need (#185):** `penclone --help` shows the short path from setup to a first page in your handwriting;
  `penclone help --all` lists advanced commands, and `penclone COMMAND --help` shows that command's options and defaults.
- **Install hints:** the guide and the README say where to get Node.js. `penclone setup` also works as root in a container that
  cannot change file owners.
- **See the result first (#25):** the README and the project page show a sample, a study note, a card and an editable ink file, all made
  with the letters of a real writer from the public UJI Pen Characters data set, CC BY 4.0 (`tools/make_demo.py`).
- **A `G` keeps its bar (#167):** a short separate stroke that most of your letters of that kind have is no longer removed as a speck.
  Rebuild a profile once to get it: `penclone profile build NAME`.
- **A hyphen stays a hyphen (#170):** if you write the dot of an `i` beside its stem, words such as `E-Mail` on the sample sheet gave the
  hyphen the ink of the next capital, and every `-` came out as an `M`. Rebuild a profile once to correct it.
- **Double quotes keep both marks (#173):** one of the two marks often went to the letter beside it, so quotes came out as a single mark and
  a `!` or `A` could carry the other. Rebuild a profile once to correct it.
- **Letters keep their dots (#173):** a dot of an `i`, `j`, `ä`, `ö` or `ü` that you write to the side of the letter often went to the letter
  beside it. Rebuild a profile once to correct it.
- **Split letters no longer shift a word (#173):** if you leave white between the strokes of a letter, such as the stem and the bowl of an
  `R`, a word with a `.`, `,`, `:` or `;` could give each letter the ink of its neighbour. Rebuild a profile once to correct it.
- **Short bars of `z`, `Z` and `I` stay (#173):** a bar that you write a little shorter in some words was removed there as a speck. Rebuild
  a profile once to correct it.
- **Shorter blind test (#62):** `research/blind_test.py --short` makes forms of 12 instead of 34 pairs, meant for about 5 minutes. Each
  form shows other sentences. It needs about three times as many raters for the same evidence.
- **Guided sheets in English (#64):** `penclone sample-sheet --next` and `penclone capture NAME --next` now also work for English profiles.
  `penclone status` no longer asks an English profile for `ä`, `ß`, `„`, `€` or `§`, but for `$`. Tested with synthetic writers only so far.
- **More letters from each sheet (#64):** a little white between the strokes of a `w` or `m` made the check of the letter cuts leave out the whole
  word, so `penclone status` asked for more guided sheets than needed. Rebuild a profile once to get the letters: `penclone profile build NAME`.

## 0.2.0 — One library from your sentences, setup without manual Python, guided sheets

Every profile now writes with the letters of your own sentences, `penclone setup` provides Python, and guided sheets add what a profile still lacks.
A blind test with several raters is still open, so there is no claim yet that readers find 0.2.0 more human than 0.1.0-beta.2.

### If you used a beta

- **Rebuild each profile once:** `penclone profile build NAME`. Nothing has to be written again; `penclone status` reminds you.
- **The same text looks different than before,** even with the same `--seed`: letters, joins and spacing now come from your sentences (#65). `--glyph-set v1` and `v2` select the old letters.
- **Unproven features are off by default (#67):** scanned sample import, handwriting habit review (`penclone habit` and its four MCP tools) and `--glyph-set v3` need `PENCLONE_EXPERIMENTAL=1` or `--experimental`. The [feature status](https://github.com/migl06/penclone/blob/main/docs/known-issues.md#feature-status-what-is-on-by-default-67) lists evidence and limits.
- **Poppler is no longer needed (#78),** and a hand-made Python environment can be replaced by `penclone setup`.
- **For scripts:** a command that is used wrongly exits with status 2 instead of 0, and profile names can no longer contain `/`, `\` or `..` (#152).

### New

- **`penclone setup` (#60, #79):** makes a private Python environment from a system Python 3.9 or newer. Without one it downloads a pinned uv, checks its SHA-256 and installs a private Python into penclone's data folder. Every download is listed in [SECURITY.md](https://github.com/migl06/penclone/blob/main/SECURITY.md#downloads). `penclone status` names each missing part with its fix; MCP has `setup_environment`.
- **Windows (#73):** the whole user flow runs in CI on Windows as well as Linux and macOS.
- **Several sheets per profile (#61, #95):** import as many written sheets as you like; the build brings them to one size and pools their letters. `penclone profile sources` lists them, `profile remove-source` removes a sheet or one page. Files and pages that the profile already holds are left out, and a failed import changes nothing.
- **Guided sheets (#64):** `penclone sample-sheet --next` or `penclone capture NAME --next` makes a German sheet of about 15 minutes for the characters that still have too few variants. Tested with synthetic writers only so far.
- **English sample sheet and capture page (#68):** `--lang en`, or a profile created with `--lang en`.
- **How varied your letters are (#72):** `penclone report` says how many really different variants each letter has and how many look-alike pairs a page will show. The limits of its grades are assumptions.
- **Your own notes as material (#93, experimental, off by default):** `penclone import NAME notes.pdf --text notes.txt --experimental` adds letters from pages you have already written on a tablet. Not yet measured with real notes.

### Handwriting

- **One library for every profile (#65, #66):** the letters of a word are chosen together, so that pairs and words from your sentences stay together, with your real joins and without other letters touching. Characters with fewer than 3 sentence letters are filled up from the character sheets and the alphabet sheet. On held-out lines of one writer this is closer to the writer than the old defaults.
- **Cleaner letters (#63, #124, #128, #145, #159):** the build finds the words of a line by its text, puts borders at pen lifts, and leaves out pieces of letters, foreign strokes and floating letters.
- **Letter gaps that hold a word together (#161):** a word is written narrow or wide as a whole instead of drawing every gap on its own.
- **Calculations and units as narrow as you write them (#147):** `6 · 8 = 48` and `24 €` no longer get full word gaps.
- **No more rings for colons (#156):** the dots of separately written `. : ; ! ?` are not larger than your periods in sentences.

### Fixed

- **Clear messages for ordinary mistakes (#152, #117):** a wrong or missing file, an empty text, the empty sheet imported instead of the written one, a full disk during setup, and zero or negative lengths end with one sentence that names the cause and the next step.
- **A plain summary after a build (#163):** `import` and `profile build` say how many letters came out of how many words, instead of printing diagnostics.
- **More tablet exports are read (#111, #113):** pen strokes stored as PDF annotations, and pressure strokes from Xournal++ (checked with synthetic files, not with an export of the app).
- **`report` works on every profile (#57),** also without an alphabet sheet.
- **`capture` uses a free port when its default port is busy,** and suggested commands are quoted safely (#58).
- **No empty line after a word that is wider than the line (#118).**
- **`template add` uses the active handwriting** when `--profile` is missing, and a text file may start with a byte order mark (#152).

### Tests and research

Nothing here changes the output; numbers and limits are in [realism.md](https://github.com/migl06/penclone/blob/main/docs/paper/realism.md).

- The installed package is tested end to end on Linux, macOS and Windows (#59), and letter cuts are scored on synthetic writers with known ink (#126).
- Counters for defects in letter cuts (#108) and whole lines, and a blind-test kit for several raters (#62, #129). The planned goal of halving every defect counter against beta.2 is not met for every counter (section 7.19).
- Coverage of letter variants (#72), slow changes along a line and down a page (#70), one hand or two styles (#95), line habits without a transcript (#94), chosen or random extra sentences (#91).

## 0.1.0-beta.2 — Spacing, habit review, motion evaluation & MCP Registry metadata

- **Optical & contextual spacing (experimental):** Add profile-measured letter/punctuation pair clearance, operator spacing, matched delimiter selection, and held-out spacing evaluation (`tools/spacing_eval.py`). No spacing gain has been shown across writers yet.
- **Writer-constrained v3 glyphs (experimental):** Constrain v3 rendering to writer-observed character and pair evidence; `auto` keeps v1 (`glyphs.json`) as the default renderer.
- **Word-level ink edits (prototype):** Add single-line in-memory `replaceWord` and `undoWordEdit` APIs for regenerating individual words without changing untouched ink.
- **Local handwriting habit review (unvalidated):** Add `penclone habit` (`list`, `discover`, `inspect`, `correct`, `adopt`, `ignore`, `enable`, `disable`) and MCP tools (`list_habits`, `discover_habits`, `decide_habit`, `set_habits_enabled`). Findings are not writer-validated, never change rendering, and MCP returns aggregate counts only.
- **Capture motion evaluation (descriptive-only):** Record aggregate capture motion summaries in `layout.json` and add `tools/motion_eval.py`; all motion signals remain disabled (`enabled: false`) for rendering pending multi-writer human evaluation.
- **Project site, MCP Registry metadata & docs:** Add bilingual static project site (`https://migl06.github.io/penclone/` and `/de/`), `mcpName` in `package.json` and `server.json`, README workflow and text-style boundary summaries, and automated GitHub pre-release creation after npm publish.

## 0.1.0-beta.1 — Beta preview

First packaged beta preview of penclone.

- Render typed German or English text in a profile built from the writer's own print handwriting.
- Export PDF, SVG, PNG, and editable ink for Xournal++, InkML, and Excalidraw.
- Create and manage local handwriting profiles from tablet strokes; sample-sheet scan import is experimental.
- Use the same core workflow through the CLI, MCP server, and Agent Skill.
- Check detectable missing glyphs, substitutions, line overflow, and page-edge clipping locally.
- Confirm before saving renders or worksheets that omit characters missing from the profile.

Known limits: generated writing can still be distinguished from the writer's own; quality evaluation across writers and raters
is incomplete. Joined cursive is unsupported. Scan import is experimental and expects a penclone sample sheet. Installation
requires Node.js, Python packages, and Poppler for scan and worksheet operations; see the [guide](docs/guide.md).
