# penclone

[![npm version](https://img.shields.io/npm/v/penclone?label=npm)](https://www.npmjs.com/package/penclone) [![Latest release: see what changed](https://img.shields.io/github/v/release/migl06/penclone?include_prereleases&sort=semver&label=release)](CHANGELOG.md)

**Type a note. Get it back in your own print handwriting as editable pen strokes.**

<a href="https://migl06.github.io/penclone/demo/hero.svg"><img src="https://migl06.github.io/penclone/demo/hero.svg" width="800" alt="Three steps. 1: two sample sentences in a handwriting. 2: another sentence, typed: Lunch moved to 12:30. Please bring the blue folder! 3: that sentence written in the same handwriting."></a>

For personal print handwriting. Local on your computer. German and English.

[**See a demo**](#see-a-demo) · [**Set up my handwriting locally**](#install)

penclone is an open-source, local text-to-handwriting and handwriting-synthesis tool. It turns your own pen strokes into
personal print handwriting and editable digital ink. German and English are supported.

[Project page](https://migl06.github.io/penclone/) · [User guide](docs/guide.md) · [What's new](CHANGELOG.md) · [Accessibility](ACCESSIBILITY.md)

penclone turns your sample sentences into reusable letter shapes, then writes typed text with those shapes. Unlike a font
converter, it uses your own print handwriting and exports editable strokes as well as PDFs and images. It is designed for
personal notes, cards and worksheet answers; it does not support joined cursive.

Typical uses: study notes, letters and cards, answers on worksheets, mockups.

## See a demo

These pages were made with the normal commands of penclone. The letters are real handwriting of one person from the public data set
[UJI Pen Characters](https://doi.org/10.24432/C5FG8S) (CC BY 4.0), written one by one and put into the sample sheets by a script.
They do not show how close penclone gets to your own handwriting; for that see the [realism note](docs/paper/realism.md).

| German study note | English card |
|---|---|
| <a href="https://migl06.github.io/penclone/demo/study-note.svg"><img src="https://migl06.github.io/penclone/demo/study-note.svg" width="400" alt="German study note about cell respiration in handwriting on lined paper, with a numbered list, digits and umlauts"></a> | <a href="https://migl06.github.io/penclone/demo/card.svg"><img src="https://migl06.github.io/penclone/demo/card.svg" width="400" alt="English thank-you card in handwriting"></a> |

The result is ink, not a picture. Download the study note as [Xournal++ file](https://migl06.github.io/penclone/demo/study-note.xopp) and move or erase single strokes:

<img src="https://migl06.github.io/penclone/demo/edit.svg" width="800" alt="Animation: one pen stroke of a handwritten line is selected, moved away and put back">

## Set up my handwriting locally

Start with [installation](#install), then create a profile and write the guided sample
sentences. No account is needed. Your handwriting samples stay on your computer.

> **penclone 0.2.0** · [Release notes](https://github.com/migl06/penclone/releases/tag/v0.2.0) · [See the current limits](docs/known-issues.md).
> This is early software, usable for testing. It needs your own sample sheet and local setup; generated writing can still differ
> visibly from your handwriting, and broader validation is still open. Working: handwriting profiles, sample sheets (full or only
> missing characters), layout with
> German hyphenation and a line model measured from your samples, paper (lined, squared, dotted, German Lineaturen, your own
> scanned paper), pens and an iPad look, worksheets, PDF / SVG / PNG and editable ink (Xournal++, InkML, Excalidraw), MCP server,
> skill. `penclone check` reports missing/look-alike glyphs, line overflow, and ink beyond page edges locally. It does not judge
> legibility or naturalness. Research evaluation with OCR, style metrics and blind
> comparisons exists, but is limited; see [docs/paper/realism.md](docs/paper/realism.md). Details:
> [docs/known-issues.md](docs/known-issues.md),
> [docs/decisions.md](docs/decisions.md).

**Letters:** every profile renders with the letters of your sentences; a character with fewer than 3 of them is filled up from the character
sheets and the old alphabet sheet. Profiles built by an older version need `penclone profile build NAME` once. Current human comparisons are
small and still distinguish generated writing from the writer's own.

**Experimental (off by default).** These features are not part of the list above. They stay off unless you set
`PENCLONE_EXPERIMENTAL=1` (or add `--experimental` to a command; for the MCP server, put the variable in its environment):

- *Scanned handwriting import:* expects the filled-in penclone sample sheet and its manifest, supports print handwriting rather
  than joined cursive, and recovers approximate centre lines from the image. Scan imports contain no pen timing, pressure or tilt.
- *Your own notes* (`penclone import NAME notes.pdf --text notes.txt`): adds letters from pages you have already written on a tablet, if you have
  a text of what they say. Needs a written sample sheet first; lines that do not fit the text are skipped. Tested with synthetic writers and one sheet of a real writer, not yet with real notes.
- *Glyph set v3* (`--glyph-set v3`): curated letters of the old alphabet sheet; not validated.
- *Handwriting habit review* (`penclone habit`, four MCP tools): advisory only, never changes the rendering, not validated with other writers.

The status of every feature, with evidence and limits, is in [docs/known-issues.md](docs/known-issues.md#feature-status-what-is-on-by-default-67).

> **How it works:** Write a sample sheet → import → output any text as PDF or editable pen strokes.
>
> **When penclone fits (and when it does not):** Not a fixed font, but multiple stroke variants from your own pen strokes. For print handwriting with occasional joins, not continuous cursive. Scan import is experimental (without timing, pressure, or tilt data).

## Built on research, not guesswork

Every feature and default comes from a cited source, from a measurement of your own samples, or is marked as an assumption
([evidence policy](docs/decisions.md#5-evidence-policy)). The facts behind the main features:

| Feature | Fact | Source |
|---|---|---|
| Several variants per letter, no visible repeats | People notice repeated glyphs; good synthesis draws glyph choices randomly and only falls back to substitutes when fewer than 8 exact samples exist. | Haines, Mac Aodha, Brostow: *My Text in Your Handwriting*, ACM TOG 2016 |
| Samples written as sentences, not alphabet rows | First and last letters of a word are written differently; unfamiliar text makes writers hesitate and changes the writing; sample text is chosen by letter and letter-pair frequency. | Haines et al. 2016 (citing Srihari et al. 2002) |
| Baseline drifts and comes back | Writers stay near the rule but drift in arcs as the hand pivots; modelled with Kalman smoothing along the line. | Haines et al. 2016 |
| Drift, slope and word gaps are yours | Measured on your own sample sheet: baseline drift as a random walk pulled back to the line (Ornstein-Uhlenbeck, fitted with a variogram), word gaps ink to ink. | own measurement, [research §13](docs/research.md#13-line-habits-measured-from-the-writers-own-sample) |
| Natural variation from movement | Human-like variants of a word: perturb the timing parameters µ and σ of the sigma-lognormal model by ±15 %. | Martín-Albo, Plamondon, Vidal, ICFHR 2014 |
| Ballpoint look | Ink deposit depends on pen force and speed; ballpoint paste shows typical inner-trace patterns. | Franke & Rose, Ink-Deposition Model, IWFHR 2004 |
| Pencil look | Result depends on lead composition, paper texture and pressure. | Sousa & Buchanan, Computer Graphics Forum 2000 |
| iPad look | Stroke width from simulated pressure (thinning, smoothing, taper). | perfect-freehand |
| German hyphenation | Liang's algorithm with TeX patterns (`de-1996`, hyph-utf8, MIT); German needs it more because of long compounds. | Liang 1983; hyph-utf8 |
| Most frequent German letter pairs covered in samples | ER, EN, CH, DE, EI, ND, TE, IN, IE, GE. | University of Wuppertal / HU Berlin tables |
| Spacing by white area | Type designers space letters by the white area next to them, not by the closest point. | HT Letterspacer |
| Measuring legibility and style | German handwriting recogniser (TrOCR, 4.1 % character error rate on its test set); HWD scores handwriting style better than FID. | fhswf/TrOCR_german_handwritten; Pippi et al., BMVC 2023 |
| Editable ink, not just PDFs | GoodNotes' format is undocumented, so its ink cannot be generated; InkML is a W3C standard for exchanging digital ink; Xournal++ and Excalidraw use open formats. | W3C InkML 2011; see research notes |

Full list with links and how deeply each source was read: [docs/research.md](docs/research.md).

## Install

penclone needs Node.js 22, 24, or 26. Creating profiles and importing samples also run Python 3.9 or newer with
`numpy scipy pillow pypdfium2` (and `matplotlib` for `penclone report --sheet`). PDFs are read with PDFium, which pip installs
as part of `pypdfium2`, and PNG output is made in Node.js, so there is no system program to install. Rendering an existing
profile itself runs in Node.js alone.

Get Node.js from [nodejs.org](https://nodejs.org/en/download): the `nodejs` package of some Linux systems is too old
(Ubuntu 24.04 and Debian 12 ship 18).

```bash
npm install -g penclone
penclone setup      # makes a private Python environment and installs the packages from PyPI (about a minute)
penclone status     # lists what is missing, with the one command that fixes it on your system
```

You do not need to install Python first. `setup` uses a Python 3.9 or newer that is already on the computer; when there is none
(or its packages have no wheels), it downloads a pinned [uv](https://github.com/astral-sh/uv) from its GitHub release, checks the
SHA-256, and lets uv install a private Python 3.12 into penclone's data folder (about 50 MB, no admin rights, nothing outside
that folder). [SECURITY.md](SECURITY.md#downloads) lists every download. `penclone setup --managed` always takes the private
Python, `--python PATH` or the `PYTHON` variable use a Python of your own and never download one, and offline `setup` says so
and names the install command of your system, for example `sudo apt install python3 python3-venv` or `brew install python`.
A missing package stops a command with one line and its fix before anything is changed. Windows works (CI runs the whole user flow on `windows-latest`, #73): the data
folder is `%LOCALAPPDATA%\penclone`, `winget install Python.Python.3.12` or `penclone setup` provides Python, and nothing else is needed.

## Three ways to use it

**What is penclone – a CLI, an MCP server or a skill?** All three, over the same functions (`lib/commands.js`), so none can do
more than the others ([why](docs/decisions.md#2-cli-mcp-server-or-skill)):

| Way in | For | Start |
|---|---|---|
| Command line | you, scripts | `penclone --help`; all commands: `penclone help --all` |
| MCP server | AI apps: the AI calls penclone's tools (render, check text, fill a worksheet, add paper from a scan, …); previews are opt-in | `claude mcp add penclone -- penclone mcp` · Claude Desktop: `{"mcpServers": {"penclone": {"command": "penclone", "args": ["mcp"]}}}` |
| Agent Skill | AI agents that run commands on your computer | copy `skill/penclone/` into your agent's skills folder |

With an AI app you can simply say “write these notes in my handwriting on lined paper” or give it a scan of a worksheet; the AI
decides what goes where, penclone measures the page and fits the writing. When characters are missing in your handwriting, the
AI asks you whether to write them now (a small sheet with just those characters), leave them out or replace them.

## Handwriting profiles

Your handwriting is saved under a name and reused. Profiles live **outside the repository**
(`~/.local/share/penclone/profiles/<name>/`), so they survive updates and re-downloads.

```bash
penclone profile create me
penclone sample-sheet --out sheet.pdf                  # write it in a notes app on a tablet, export as PDF (~30 min)
penclone capture me                                    # or: write it in the tablet's browser (records time and pressure)
penclone import me written.pdf --manifest sheet.json   # strokes → glyphs, measures your word gaps and line drift
penclone sample-sheet --next --out more.pdf            # later: 15 minutes with what the profile still lacks
penclone sample-sheet --chars "§@" --out missing.pdf   # later: only characters that are missing
penclone report me --sheet glyphs.png                  # quality report
penclone profile export me me.zip                      # backup / other computer
```

penclone improves through **more samples** (more variants, better proportions) and through **general rules** that are the same
for everyone and built into the pipeline ([docs/rules.md](docs/rules.md)) – e.g. marks stay as written, umlauts get the size of their
base letters, a variant that reads as another letter is skipped. Users cannot change these rules; personal overrides exist only
as a last resort and are normally empty. No neural network is trained.

**Teaching it your handwriting:** write the given sample sentences – not free text, not alphabet rows – normally and at normal
speed ([why](docs/decisions.md#7-teaching-penclone-your-handwriting-guided-sentences)).

## Writing

```bash
penclone render notes.txt -o notes.pdf                                     # your preferences, else blank paper, ballpoint
penclone render notes.txt --paper lin27 --pen fineliner -o notes.pdf       # German Lineatur 27, black fineliner
penclone render notes.txt --output ipad --paper dotted -o notes.pdf        # digital ink like a notes app
penclone render notes.txt -o notes.xopp                                    # editable strokes in Xournal++
penclone check notes.txt --json                                            # local geometry/glyph warnings; no legibility score
penclone correction add me Käse --why "the K looked too small" --confirm   # persist only after your confirmation
penclone correction list me                                               # inspect saved reroll corrections
penclone correction remove me c-...                                       # undo one
penclone template add block --profile me --from empty_page.jpg             # your own paper, measured from a scan
penclone fill worksheet.pdf --fields fields.json -o filled.pdf             # answers fitted into boxes, report per field
penclone prefs me output=paper paper=lined pen=ballpoint                   # remembered defaults
```

Every line break in the text starts a new line. The writing sits on the lines of lined, squared and dotted paper; on squared
paper every second line is used if the squares are smaller than your line height. Missing characters are never replaced by a
font. Before saving, penclone lists missing characters and asks whether to add them, omit them, or change the text. In a
non-interactive CLI run, inspect the JSON warning and rerun with `--allow-missing` to omit them. The same
`--seed` gives the same result, and changing one word leaves the other lines unchanged.
Words can be rerolled for one render; a reroll becomes a profile correction only after explicit confirmation, and can be listed
or removed later.

| Option | Values |
|---|---|
| `--paper` | `blank`, `lined`, `lined-narrow` / `-college` / `-wide` (US), `lin27`, `squared`, `lin22`, `lin26`, `lin28`, `dotted`, your template, or a scan file |
| `--output`, `--pen` | `paper`: `ballpoint`, `fineliner`, `gel`, `fountain`, `pencil` · `ipad`: `pen`, `pencil` |
| `--color`, `--size`, `--line-spacing`, `--grid`, `--margin`, `--page` | colour; x-height, distances in mm; page `a4`/`a5`/`letter`/`WxH` |
| `--pages N` | fit the text to N pages (writes smaller if needed) |
| `--allow-missing` | save after explicitly confirming missing characters may be omitted |
| output file | `.pdf`, `.svg`, `.png`, and editable ink: `.xopp` (Xournal++), `.inkml`, `.excalidraw` |

**Worksheets and scanned pages:** the AI (or you) gives each answer a rough box; penclone straightens the scan, finds printed
answer lines inside the box, fits the text (smaller if needed, never unreadably small) and reports what does not fit
([why](docs/decisions.md#9-scanned-pages-and-worksheets-the-ai-says-what-goes-where-penclone-makes-it-fit)).

GoodNotes/Notability: import the PDF and write on top; the generated strokes cannot be made editable there because the format is
closed ([details](docs/decisions.md#editable-on-the-ipad-goodnotes)).

## How it works

```
samples (tablet) ──► profile ──pipeline/──► glyphs.json + layout.json ──engine/──► PDF · SVG · PNG · xopp · InkML · Excalidraw
                                                                   ▲
                                         lib/commands.js ── CLI (bin/penclone.js) · MCP server (lib/mcp.js) · skill
```

1. **Extract** (`pipeline/svg_strokes.py`): every stroked path becomes a polyline.
2. **Segment** (`pipeline/rows.py`, `build_glyphs.py`): rows by vertical gaps, characters by overlapping x-ranges.
3. **Normalise and apply the general rules**: baseline, x-height, punctuation heights, smoothing, slant; rules R1–R5.
4. **Lay out and render** (`engine/`, no browser needed): random variant per character with its own random stream per word,
   damped random walk for size/rotation, pressure per word and letter, spacing from the ink profile; lines filled like by hand,
   German hyphenation against large gaps, baseline drift and slope per line, baselines on the rules of the paper; one path per
   line. iPad look: filled outlines, thinner where the hand was fast (two-thirds power law), tapered ends.
5. **Scans** (`pipeline/scan_paper.py`): straightened by projection profiles; ruled lines, squares, dots and margin lines found
   and measured, so nobody measures by hand.

The sample sheet layout (v1) is described in [samples/README.md](samples/README.md).

## Privacy

Handwriting is personal. Your samples, glyphs and profiles stay **on your computer**: profiles live in
`~/.local/share/penclone/profiles/` (or `PENCLONE_HOME`, e.g. `./data`), and `samples/`, `data/`, `profiles/`, `scans/`, `*.pdf`,
`*.svg`, `*.zip` and glyph files are git-ignored. CI rejects commits that contain them. In MCP, page previews and glyph
contact sheets are off by default; with `preview: true`, the image is returned to the configured host. Host-side handling is
outside penclone, and this does not establish that an image is uploaded to a cloud service.

## Goal: as human as possible

A page from penclone should look like you wrote it by hand – nobody should be able to tell otherwise. No glyph appears twice,
no line is perfectly straight, no gap is perfectly even. Every random choice (variant, size, slant, pressure, spacing, baseline)
uses measured distributions from *your* samples where available; other values are documented assumptions. Pressure variation is
currently simulated: capture records time and pressure, but the renderer does not use them yet. The aim is writer-specific
variation, not generic jitter. Anything that gives away machine output or cut-out letters – identical repeats, constant spacing,
parallel baselines, uniform strokes – counts as a bug.

penclone writes **your own** handwriting from **your own** samples. Signatures are not part of it: where a handwritten signature
is required, a plotted or printed one does not count.

## FAQ

**What is penclone?** An open-source text-to-handwriting and handwriting-synthesis tool. It renders typed text in your own
print handwriting from pen strokes you provide; it is not a handwriting font.

**Can an AI assistant use penclone?** Yes. penclone includes an MCP server and an Agent Skill that let compatible AI apps
call its writing and worksheet tools. penclone itself is not an AI model.

**Which languages and writing styles does it support?** German-first, with English too (English sample sheet and capture page included; hyphenation exists for German only). It is designed for print handwriting,
not cursive.

**Is penclone ready for production?** Not yet. The current release is `0.2.0` on npm.
It is for early testing; broader validation is still open, and some features remain experimental. See the
[release notes](https://github.com/migl06/penclone/releases/tag/v0.2.0) and [known limitations](docs/known-issues.md).

**Does penclone create a handwriting font?** No. It renders text from a profile built from your own pen strokes. Its outputs
are page documents and editable digital ink, not an installable font.

**Is penclone free?** The source code is available under the MIT license. The CLI and MCP server are distributed in the
`penclone` npm package.

**How do I install it?** Run `npm install -g penclone` and `penclone setup`, then follow the [quickstart](docs/guide.md). `setup` provides
Python for profile creation, sample import, scans and worksheet tools; rendering an existing profile needs Node.js only.

**Are handwriting samples uploaded?** No. Samples and profiles stay on your computer and are not sent by penclone. MCP
page previews and glyph contact sheets are not returned by default; if explicitly requested, the configured MCP host
receives the image and handles it according to its own behavior.

## Contributing

Bug reports, ideas and pull requests are welcome – see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
