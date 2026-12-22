# Decisions and roadmap

Status: 2026-11-16. Four open questions, each with the decision and its reasoning. Sources: [research.md](research.md).

## 1. German only, or German + English?

**Decision: German first, English as a second language pack, planned from the start.**

- The German character set is a superset of English (plus ä ö ü ß, „ “, €). Anything that writes German can write English.
- Language only lives in a few, clearly separable parts. The engine itself stays language-neutral (Unicode):

| Part | `de` | `en` |
|---|---|---|
| Sentences for the writing sample | chosen by German letter/pair frequency | chosen by English frequency |
| Hyphenation | Liang patterns `de-1996` | `en-us` |
| Quotes, numbers | „…“ ‚…‘, decimal comma | “…” ‘…’, decimal point |
| Important letter pairs | er, en, ch, de, ei, nd, te, in, ie, ge, sch, ck, tz | th, he, in, er, an, re, … |

- Cost of English afterwards: one config file + English sample sentences.
- Repository, README, code and commits are in English so the project can be found internationally.

## 2. CLI, MCP server or skill?

**Decision: core + CLI as the base; an MCP server and an Agent Skill on top. Both must be able to do *everything*.**

- **The look does not depend on it.** CLI, MCP and skill all call the same engine; quality comes only from samples + engine.
- **CLI = most independent:** works without any AI, for people and scripts.
- **MCP = open to many AI apps:** an open protocol supported by Claude, ChatGPT, Cursor, VS Code/Copilot, Zed and others.
  The server runs the code itself, so it also works in chat apps without a terminal.
- **Skill = the complete workflow:** Agent Skills are an open standard too (agentskills.io; Codex, Copilot, Cursor, Gemini CLI and
  others); they need an agent that may run commands on your machine. The skill guides an agent through the *whole* process – from
  the first writing sample to the finished PDF – using the CLI for every step.
- Everything ships as **one npm package** (`penclone`): `npx penclone render …` and `npx penclone mcp`. No duplicated logic.
- Handwriting data is **never** part of the package or the repository; it is found via `PENCLONE_GLYPHS` or
  `~/.config/penclone/glyphs.json`.

Planned usage:

```
penclone render notes.md --profile me --output paper --pen ballpoint --color blue --paper squared --grid 5mm -o notes.pdf
penclone render notes.md --profile me --output paper --pen pencil --paper lined --line-spacing 8mm -o notes.pdf
penclone render notes.md --profile me --output ipad --paper dotted --format xopp -o notes.xopp
penclone mcp        # start the MCP server (stdio)
```

### Rule: full parity

Every capability lives in the core and gets a **CLI command the moment it is built**. MCP tools and the skill are thin layers over
the same commands, so nothing is ever possible in one interface but not in the other.

| Step | CLI | MCP tool | Status |
|---|---|---|---|
| See the state and the next step | `penclone status`, wizard `penclone init` | `get_status` | **done** |
| Create / list profiles | `penclone profile create NAME`, `profile list` | `create_profile`, `list_profiles` | **done** |
| Back up or move a profile | `penclone profile export NAME file.zip` / `import` | `export_profile`, `import_profile` | **done** |
| Create a sample sheet (all sentences, what a profile still lacks, or only missing characters) | `penclone sample-sheet [--chars "§@"] [--next]` | `create_sample_sheet` | **done** |
| Import a written sheet and build | `penclone import NAME sheet.pdf --manifest sheet.json` | `import_samples` | **done** |
| Make the private Python environment, check what is missing | `penclone setup`, `penclone status` | `setup_environment` (asks for the user's agreement first: it downloads from PyPI), `get_status` | **done** |
| List or remove the written sheets of a profile | `penclone profile sources NAME`, `profile remove-source NAME ID --confirm` | `list_sources`, `remove_source` (only with the user's confirmation) | **done** |
| Rebuild the glyph libraries | `penclone profile build NAME [--only v1\|v2\|chars]` | `build_profile` | **done** |
| Quality report, contact sheet | `penclone report NAME --sheet image.png` | `glyph_report` (report; contact sheet only with `preview: true`) | **done** |
| Preferences (output, pen, colour, paper, page, language, format) | `penclone prefs NAME key=value` | `set_preferences` | **done** |
| Own paper template (scan or parameters) | `penclone template add NAME --from scan.pdf` | `add_template` | **done** |
| Write text | `penclone render file.txt --output paper\|ipad --pen … --paper … -o x.pdf\|svg\|png\|xopp\|inkml\|excalidraw` | `render_handwriting` (file + optional preview, off by default) | **done** |
| List papers, pens, formats | `penclone styles` | `list_styles` | **done** |
| Write text into fields of a scan/PDF, fitted | `penclone fill sheet.pdf --fields fields.json` | `fill_page` (report per field + optional preview, off by default) | **done** |
| Anonymous statistics for checking the rules | `penclone validate NAME` | `anonymous_statistics` | **done** |
| Optional personal override (normally not needed) | `penclone profile override …`, `profile block …` | – (CLI only on purpose: should be rare) | done |
| Capture samples on the iPad (time, pressure, tilt) | `penclone capture NAME [--chars C]` | `start_capture` | **done** (recorded; time/pressure not used by the engine yet) |
| Suggest fields on a scan (optional helper) | `penclone detect-fields` | `detect_fields` | planned |
| Fit to a page count | `penclone render --pages N` | option `pages` of `render_handwriting` | **done** |
| Check legibility (OCR) | `penclone check` | `check_legibility` | planned (P4) |
| Handwriting font (OpenType) | `penclone font` | `export_font` | later |

The skill lives in `skill/penclone/` (`SKILL.md` + `references/` for options and the sample-writing guide). It never contains
handwriting data.

### Goal: as human as possible

**Decision: the output should be indistinguishable from the user's own handwriting.** Variation comes from the user's measured
distributions, never from uniform noise; anything regular that a reader would notice (repeated glyphs, constant spacing, parallel
baselines, uniform strokes) is treated as a bug. Scope: the user's own handwriting from their own samples; no signatures (a
plotted signature is not a handwritten one).

## 3. Configurable paper and pen

**Decision: two independent layers – paper (background + where the baseline sits) and pen (what the stroke looks like).**

### Paper

| Option | Look | Effect on the writing |
|---|---|---|
| `blank` | white / slightly cream | lines may drift more and run slightly askew (line model) |
| `lined` | ruled lines, spacing configurable (German Lineatur 27: 9 mm according to one retailer), optional margin | baseline is pulled towards the rule (Kalman model as in Haines), less drift |
| `squared` | 5 mm squares (Lineatur 22 without, 26 with margin) | baseline on a grid line; size so that the x-height has a fixed ratio to the square (parameter) |
| `dotted` | 5 mm dot grid | like squared, more subtle |

Optional on top: scan look (slight paper tint, minimal skew of the whole page, edge shadow) vs. clean print.

### Pen

| Pen | Stroke | Implementation |
|---|---|---|
| `ballpoint` | almost constant width (±5 %), blue or black; darker where slow (curves, stroke start, small ink blob), lighter/thinner on fast straight strokes, fine skips | estimate speed from curvature (two-thirds power law) or from timestamps; ink model after Franke & Rose |
| `pencil` | grey, soft edge, paper grain visible, pressure → darkness | grey value × paper grain noise (SVG `feTurbulence`) × pressure (Sousa & Buchanan) |
| `fineliner` / `gel` | saturated colour, constant width, no texture | simplest variant |
| `highlighter` | wide, translucent, multiply blend, slanted ends | for highlights instead of a CSS rectangle |

Bold = **retracing** (a second, slightly offset stroke), not a thicker line.

## 4. iPad: “digital, in your own handwriting”

Two things, both worth doing:

**a) iPad look as a style** (`--style ipad`): clean vector lines, width from simulated pressure (like
[perfect-freehand](https://github.com/steveruizok/perfect-freehand)), pure colours, templates like note apps (lined, squared,
dotted). Output as PDF that can be imported into GoodNotes/Notability.

**b) The iPad as a capture device for better samples** – the bigger win: a small web page running in Safari on the iPad shows the
sample sentence and records every stroke with **time, pressure and tilt** (Pointer Events with the Apple Pencil). Compared with
the PDF export:

- The character being written is known → no character segmentation heuristics ([known-issues.md](known-issues.md)).
- Timestamps → real speed → sigma-lognormal variation (B4) and a realistic ballpoint stroke.
- Pressure → real stroke width for the iPad look.

**That is why the engine stays in JavaScript/TypeScript** (without DOM dependency): the same engine runs in the browser on the
iPad, in the CLI and MCP server (Node), and in existing HTML pages. Python stays for analysis and glyph building.

## 5. Evidence policy

Every feature and every default value must come from one of three places, and the docs say which:

1. **a cited source** – paper, standard, specification or another legitimate source, marked with its grade (below)
   ([research.md](research.md));
2. **a measurement of your own samples** – e.g. your letter proportions or your writing size relative to the line;
3. otherwise it is marked as an **assumption** in the docs and in the config, so it can be checked later (P4: measure).

The README lists the facts behind each feature.

**Source grades (#97).** A source does not have to come from a well-known venue. For print handwriting, German text and small
data the only study can be a thesis or a student project. Every cited source carries one tag, next to how deeply it was read:

| Tag | What it is |
|---|---|
| `peer-reviewed` | journal or conference paper, standard, specification |
| `preprint/docs` | preprint or technical report, official documentation, README or model card of a maintained project |
| `student` | bachelor, master or seminar thesis, student project report, course paper |
| `informal` | blog post, forum or Q&A answer, tutorial, talk, community experiment |

A source of any grade is usable if it is **legitimate**: the author or institution can be identified, method and data are
described well enough to check the claim, and the claim is something the source measured or argues itself. Anonymous claims
without a method, content farms and sources that only repeat another one are not used (cite the original). Prefer the higher
grade when two sources say the same. The questions to ask come from the grey-literature checklist of Garousi et al.
([research.md §16](research.md#16-sources-that-are-not-peer-reviewed-how-others-handle-them-checked-2026-12-09)): authority of
the producer, methodology (stated aim, method, limits), objectivity (vested interest, conclusions supported by the data) and
date. If a thesis was later published as a paper or book, cite the published version. State a claim from a `student` or
`informal` source with its source ("according to a bachelor thesis"), not as a plain fact.

Any grade can motivate a hypothesis, a design or a test, and its numbers can be quoted with the grade. A **default value or a
number in the docs does not rest on a `student` or `informal` source alone**: until it is measured on the writer's samples, or a
source of a higher grade agrees, it stays marked as an assumption (point 3). The four grades are themselves an assumption about
what is enough to tell sources apart; entries in `research.md` written before this rule are graded when they are touched,
unmarked means not yet graded.

**Only what works is on by default (#67).** A feature without an end-to-end test and evidence stays behind an explicit
opt-in: `PENCLONE_EXPERIMENTAL=1` or `--experimental` (one switch in `lib/experimental.js` and `pipeline/experimental.py`).
Off, it is missing from `help`, the MCP tool list and its instructions, and the skill and README list it apart with its
limits; a call that reaches it anyway stops with one line that names the switch. CLI and MCP stay at full parity, since
both call the same functions in `lib/commands.js`. A rendering default changes only with measured evidence (#62), never
because a feature is moved behind the switch. The table is in [known-issues.md](known-issues.md#feature-status-what-is-on-by-default-67).

## 6. Profiles: your handwriting, saved under a name (implemented)

A profile keeps everything penclone knows about one person's handwriting, **outside the repository**, so it survives updates and
re-downloads: `~/.local/share/penclone/profiles/<name>/` (or `$PENCLONE_HOME`).

| File | Content |
|---|---|
| `profile.json` | name, languages, sample sources, optional **overrides**, and a **log** of every change with date and reason |
| `samples/<source>/` | your sample PDF and its extracted pages |
| `glyphs.json` | the glyph library built from the samples with the general rules |

**How penclone “learns”.** Nothing is trained in the neural-network sense (why: [research.md §9](research.md#9-neural-methods--why-not-yet)).
It improves in two ways:

1. **More samples** (stored in the profile) → more variants per character, better measured proportions and spacing.
2. **General rules** (built into the pipeline, the same for everyone, see [rules.md](rules.md)) → e.g. marks stay as written,
   umlauts take the size of their base letters, confusable variants (a k that reads as h) are skipped. Users cannot change them;
   they change only through reviewed pull requests.

Personal **overrides** exist as a last resort for cases the general rules miss. They are normally empty and logged with a reason;
needing one usually means a general rule is missing.

Profiles can be exported to a zip (backup, another computer) and imported again. They never go into the repository.

## 7. Teaching penclone your handwriting: guided sentences

**Decision: write given sentences, not free text and not alphabet rows.**

- With **given sentences** penclone knows exactly which letter every stroke belongs to. The sentences are chosen so that letters,
  capitals, umlauts, ß, digits, punctuation and the frequent letter pairs are all covered several times (Haines et al.).
- **Alphabet rows** (sample sheet v1) look neater than real writing and hide the size relation between rows – the cause of
  problems A3–A5 in [known-issues.md](known-issues.md).
- **Free text** (“just feed it my notes”) only works if penclone also gets the typed text of what was written (a transcript);
  without it, every letter would have to be recognised first, which adds errors. “Import with transcript” exists as an
  experimental feature (#93, `pipeline/notes.py`): notes add material to a profile that already has a written sheet, and lines that
  do not fit the text are skipped as a whole. On one sheet of a real writer this check works (realism note 7.23). It stays off by default until it has been measured on real notes.

Sample sheet v2 (planned):

| Point | Content | Basis |
|---|---|---|
| Paper | lined template at your usual line spacing | lets penclone measure your writing size *relative to the line* (evidence type 2) |
| Text | German pangrams + sentences chosen greedily for coverage; optionally sentences from your own target text (e.g. your study notes) | Haines: source text selected by letter and pair frequency of a target corpus |
| Coverage goal | each frequent lower-case letter 6–8×, capitals and umlauts several times, frequent pairs (er, en, ch, sch, ck, ei, ie, …) | Haines: substitutes only below 8 exact matches |
| Amount | 2–4 pages, 10–30 minutes; then optional guided sheets of about 15 minutes with what the profile still lacks (`--next`, #64) | Haines: about 4 A4 pages, 10–30 min; the limits of the guided sheets are assumptions (`pipeline/guided_sheet.py`) |
| How to write | normally, at normal speed, with the pen you want to imitate | unfamiliar or slow writing changes the handwriting (Haines) |
| Capture | iPad capture page (time, pressure, tilt) or PDF export from your notes app | timing enables motion-based variation (Martín-Albo et al.) |

## 8. Output: paper or iPad, everything adjustable

**Decision: one option set; every value has a default that is either sourced, measured from your samples, or marked as assumption.**

| Option | Values | Default comes from |
|---|---|---|
| `--output` | `paper` (simulated pen on paper, for printing or a scan look) · `ipad` (clean digital ink like a notes app) | – |
| `--pen` | paper: `ballpoint`, `pencil`, `fineliner`, `gel`, `fountain`, `highlighter` · ipad: `pen`, `pencil`, `highlighter` | pen models: Franke & Rose (ballpoint), Sousa & Buchanan (pencil); iPad width: perfect-freehand |
| `--color`, `--width` | any colour; stroke width in mm | assumption until measured on scans |
| `--paper` | `blank`, `lined`, `squared`, `dotted`, presets `lin22`, `lin26`, `lin27`, `lin28`, or a scan/PDF file as background | German Lineaturen (retailer data; lin27 spacing from one source only) |
| `--line-spacing`, `--grid`, `--margin` | mm | paper preset |
| `--page` | `a4`, `a5`, `letter`, or `WxH` mm | – |
| `--size` | x-height in mm, or `auto` | `auto` = your own ratio of x-height to line spacing, measured on sample sheet v2 |
| `--pages` | fit text to N pages | – |
| `--format` | `pdf`, `svg`, `png`, `xopp`, `excalidraw`, `inkml` | see below |

### Editable on the iPad (GoodNotes)?

Facts: GoodNotes stores notebooks in an **undocumented format**; users have asked for an open format and community attempts to
reverse engineer it are incomplete ([research.md §11](research.md#11-editable-digital-ink)). So penclone **cannot create
editable GoodNotes ink**. What works:

| Target | Strokes editable? | How |
|---|---|---|
| GoodNotes, Notability | no – the writing is the page background or an image | import the PDF and write on top; or PNG lines that can be moved/resized with the lasso |
| Xournal++ (`.xopp`) | **yes** | open format: gzip-compressed XML, same lineage as Xournal `.xoj` |
| Excalidraw (`.excalidraw`, runs in Safari on the iPad) | **yes** (freedraw strokes) | open JSON format |
| OneNote | **yes**, via InkML (Microsoft ink API, beta 2017 – to be verified) | InkML |
| any app reading InkML | **yes** | InkML is a W3C Recommendation (2011) for exchanging digital ink |

## 9. Scanned pages and worksheets: the AI says what goes where, penclone makes it fit

**Decision: the AI (or a person) decides *what* goes *where* and gives a rough box. penclone measures the space and fits the
text. No separate detection step is required.**

1. The AI looks at the page and returns a field list: for each answer a rough box and the text.
2. `penclone fill` writes each text into its box and **fits it**: line breaks with hyphenation; size as close to your natural
   writing size as possible, smaller if needed, but never below a minimum readable size. If a text still does not fit, penclone
   **reports how much is missing** instead of shrinking it unreadably, so the AI can shorten the text or pick a bigger box.
3. penclone **snaps to the page**: if the box contains ruled lines, the writing sits on them (line detection inside the box,
   e.g. Hough transform, Duda & Hart, CACM 1972). The AI's box may therefore be rough.
4. penclone returns the result and fit report per field. MCP does not return a preview by default; `preview: true` is used
   only when the user explicitly asks the connected AI to inspect the image. Otherwise, the user opens the saved local file.

Why penclone measures the space and not the AI:

- Only penclone knows how much room *your* handwriting needs (glyph widths, spacing and line height from your profile).
- Vision-language models understand page content well but are less reliable with exact geometry: in “Vision language models are
  blind” (Rahmanzadehgervi et al., ACCV 2024) four 2024 models solved simple geometric tasks such as “do two lines cross?” with
  56 % accuracy on average (best: 74 %). So the AI gives rough boxes and penclone does the exact geometry.
- penclone stays deterministic and testable, and it works without AI (field list written by hand).

Optional helper: `penclone detect-fields` lists candidate lines and boxes with numbers and a preview image – useful without AI,
or when the AI prefers to pick numbered fields instead of giving coordinates.

Field list (box in mm from the top-left corner; `size` and `min_size` are optional):

```json
{"page": 1, "unit": "mm", "fields": [
  {"box": [25, 80, 160, 12], "text": "Confidentiality, integrity, availability"}
]}
```

```
penclone fill sheet.pdf --fields fields.json --profile me --pen ballpoint -o filled.pdf   # fits, reports overflow
penclone detect-fields sheet.pdf -o fields.json --preview fields.png                      # optional helper
```

MCP tools: `fill_page` (PDF and fit report per field; preview is opt-in), `detect_fields` (optional). The fit report gives
field status and counts, not the literal text that did not fit. The skill describes the loop: look at the page → write the
field list → fill → inspect the local file or an explicitly requested preview → adjust.

Your own paper also works as a template: `--paper my_paper_scan.pdf` uses any scan or PDF as the page background.

## 10. Your data stays local

- Profiles (samples, overrides, glyphs) live in `~/.local/share/penclone/profiles/` – or, if you prefer everything inside the tool
  folder, set `PENCLONE_HOME=./data`. `data/`, `profiles/`, `samples/`, `scans/`, `*.zip`, `*.pdf`, `*.svg` and glyph files are
  git-ignored.
- CI rejects any commit that contains such files (“No handwriting data in the repository”).
- penclone does not upload data. MCP page previews and glyph contact sheets are off by default; with `preview: true`, the
  image is returned to the configured MCP host, whose handling is outside penclone. Do not describe that as a cloud upload
  without evidence about the host.

## 11. Onboarding: penclone knows the next step, the AI (or a wizard) asks only what matters

**Decision: the next step is computed by penclone itself, not guessed by the AI, and every interface shows it the same way.**

- `penclone status` returns the current state and the **next step**, e.g. “no profile → create a sample sheet”, “samples
  imported, not built → build”, “report has warnings → review”, “ready”. The MCP tool `get_status` returns the same; the skill
  tells the agent to call it first and follow it; the wizard `penclone init` walks through the same steps without any AI.
- **Ask only what matters, defaults for the rest.** Progressive disclosure – deferring rarely used options – makes software easier
  to learn and less error-prone (Nielsen 2006, Nielsen Norman Group; empirical evidence is reported to be limited). The first run
  asks three things: language, output (`paper` / `ipad`), paper. Pen, colour and sizes start with defaults.
- **Choices are remembered** as `preferences` in the profile (default output, pen, colour, paper). Preferences are the user's own
  defaults and can always be changed – unlike the general glyph rules, which users cannot change.
- **The AI suggests, the user decides:** from the task the AI proposes options (e.g. “worksheet → write on the scan itself”),
  shows a preview and asks before writing files.
- First run: create profile → open/print the sample sheet → write the sentences (2–4 pages) → import → build and report
  (penclone explains warnings) → first preview → done.

## 12. Paper templates: built in, your own, and how one is chosen

**Decision: built-in templates are generated from parameters (no image files, exact at any size); your own templates live in your
profile; the paper is chosen in a fixed order.**

Built-in templates (in the repository, the same for everyone; every value can be overridden, e.g. `--line-spacing 8mm --page a5`):

| Name | Type | Spacing | Source |
|---|---|---|---|
| `blank` | no lines | – | – |
| `lined-narrow` / `lined-college` / `lined-wide` | lined | 6.35 / 7.1 / 8.7 mm (1/4, 9/32, 11/32 in) | US ruled paper ([Wikipedia](https://en.wikipedia.org/wiki/Ruled_paper) and retailer data) |
| `lin27` | lined, double margin | 9 mm | German Lineatur 27 (one retailer source) |
| `lin22`, `lin26` | squared, without / with margin | 5 mm | German Lineatur 22 / 26 |
| `lin28` | squared, double margin | 5 mm (assumption) | German Lineatur 28 (spacing not found) |
| `dotted` | dot grid | 5 mm (assumption) | – |

Your own templates (stored in your profile, never in the repository):

```
penclone template add my-pad --from empty_page_scan.pdf     # penclone measures line spacing, grid and margins automatically
penclone template add my-pad --type lined --line-spacing 7mm --margin-left 20mm
```

Nobody measures by hand. With `--from`, penclone detects the lines (Hough transform) and can keep the scan as background for a
real paper look. penclone measures rather than the AI because small errors add up: a spacing estimated as 7.0 mm instead of
7.1 mm puts line 30 already 3 mm off the rule, and vision-language models are unreliable with exact geometry (Rahmanzadehgervi
et al., ACCV 2024). The AI's part is to ask which paper you want and to show the choices.

How the paper is chosen (first match wins):

1. explicitly given (`--paper …`, or what the AI passes after asking you)
2. the task: when filling a worksheet, the worksheet scan itself is the paper
3. your profile preference (`preferences.paper`)
4. the paper your samples were written on (sample sheet v2 is lined at your spacing), so size and lines match by default
5. `blank`

`penclone styles` lists built-in and own templates; the MCP tool `list_styles` returns names and available paper, pen, page,
and format choices. It does not return preview images.

## 13. The engine without a browser (P2)

**Decision: plain JavaScript modules (with `// @ts-check` type comments) that run unchanged in Node and in the browser; no build
step and no dependencies.** The same files serve the CLI, the planned MCP server and a future iPad page.

| Part | File | What it does | Basis |
|---|---|---|---|
| Randomness | `engine/rng.js` | one random stream per decision, keyed by what is decided (word + which occurrence, line, hyphen) | known issue C5 |
| Glyphs | `engine/glyphs.js` | loads v1/v2 libraries, measures the x-height, picks look-alikes for missing characters and reports them | – |
| Words | `engine/shape.js` | variant choice (position in the word if the variants carry one), slight deformation, spacing by ink profile | earlier renderer; Haines et al. (positions) |
| Hyphenation | `engine/hyphenate.js`, `engine/hyph/de-1996.js` | Liang's algorithm with the TeX patterns of hyph-utf8 (MIT) | Liang 1983 |
| Lines and pages | `engine/layout.js` | greedy line filling (people write until the line is full), hyphenation only against large gaps, line model | measured habits, [research.md §13](research.md#13-line-habits-measured-from-the-writers-own-sample) |
| Output | `engine/output.js` | SVG per page, PDF 1.4 with vector strokes; one path per line and stroke width | own comparison: straight segments look the same at 600 dpi, files 2.5× smaller |
| Command line | `bin/penclone.js` | `penclone render`; `profile` and `sample-sheet` forward to the Python pipeline until P6 | parity rule §2 |

Line model, in x-heights of the writer (defaults from `layout.json` in the profile, otherwise marked assumptions):

| Value | migl06 (example) | Fallback |
|---|---|---|
| word gap (ink to ink), log-normal from median and quartiles | 1.45 (1.22–1.81) | 1.4 (1.15–1.75), assumption |
| writing sits above the line | 0.23 | 0.2, assumption |
| line slope | −0.1° ± 0.25° | 0° ± 0.25°, assumption |
| slow baseline drift (sd, correlation length) | 0.15, 4.2 | 0.15, 4, assumption |
| x-height | 2.33 mm | 2.5 mm, assumption |
| start of the line, hyphenation gap, line spacing, margins | – | assumptions (not measurable on sample sheet v2) |

Hyphenation is deliberately rare: a word is split only if moving it to the next line would leave more than 6 x-heights empty, or
if it does not fit on a line at all. Handwriting is ragged; the threshold is an assumption to be checked in P4.

## 14. Paper, pens, worksheets, MCP server and skill (P3)

**One function per capability in `lib/commands.js`; the command line (`bin/penclone.js`) and the MCP server (`lib/mcp.js`) are thin
layers over it, the skill (`skill/penclone/`) drives the command line.** That is how the parity rule of §2 is enforced in code.

| Part | Decision | Basis |
|---|---|---|
| MCP server | JSON-RPC 2.0 over stdin/stdout, written without the SDK (no dependencies); tools only; answers carry a JSON report; page previews and glyph contact sheets are returned only with `preview: true`, on explicit user request; server instructions tell the AI to call `get_status` first and to **ask the user about missing characters** | MCP specification (tools, stdio transport) |
| Missing characters | never a font fallback; reported, and the AI asks: write them now on a **character sheet** (`n§n n§n n§n`, the n give size and baseline, so a few characters can be added without the full sheet), leave them out, or replace them | own design; n = x-height letter, the pipeline measures the x-height from such letters |
| Paper | built-in templates drawn as vectors; baselines on the rules; on squared/dotted paper every k-th grid line so the line distance is at least the natural one | §12; k: assumption |
| Own paper from a scan | `pipeline/scan_paper.py`: deskew by projection profiles, rules/squares/dots/margin lines from row and column profiles, spacing refined by a least-squares fit over all lines; cleaned scan kept as background | synthetic test scans (lined 7.1 mm, squared and dotted 5 mm, rotated 1.2°): spacing within 0.01 mm, skew found |
| Worksheets | the AI gives rough boxes; penclone finds answer lines inside a box, tries sizes from the natural one down to 60 % (at least 1.4 mm) and reports text that still does not fit | §9 |
| Pens | presets of colour, width and opacity; pencil grain only in SVG; **iPad look** = filled outlines, thinner where the hand was fast (two-thirds power law), tapered ends | perfect-freehand (approach), Lacquaniti et al. 1983; values are assumptions |
| Editable ink | Xournal++ (`.xopp`, gzip XML), InkML, Excalidraw (`freedraw`) | §8; written from the formats as documented/found, not yet opened in every app |
| Preferences | stored in the profile, used when no option is given; a saved pen that does not exist for the chosen output is ignored | §11 |

iPad capture page (`lib/capture.js`, P1): a small web server in the local network with a 128-bit secret link, one canvas per sheet page, Pencil writes and the finger scrolls, strokes stored in pt from the page top (the pipeline reads them like a PDF export) plus time, pressure and tilt; it stops after the import.

Not done in P3: detect-fields, highlighter, ballpoint ink model (Franke & Rose), pencil grain in PDF.

## 15. PDFs and PNG without poppler (#78)

**Decision: PDFs are read with PDFium through `pypdfium2` (pip), and PNG output is made in Node by rasterising the engine's own
SVG with resvg compiled to WebAssembly (`@resvg/resvg-wasm`, npm). Poppler is no longer needed.** Poppler was the one dependency
that neither pip nor npm could install: Homebrew on macOS, a package name that varies on Linux, and no official Windows
installer (#73).

| Use | Before | Now | File |
|---|---|---|---|
| Pen strokes from a vector PDF (sample sheets v1 and v2) | `pdftocairo -svg`, then a parser for the SVG | PDFium page objects: every stroked path, its matrix, its segments | `pipeline/pdf_strokes.py` |
| Rasterising a scan, a worksheet or an empty page (`scan_paper.py`) | `pdftoppm` | PDFium, grey, at 150 dpi | `pipeline/pdf_strokes.py` |
| PNG pages and previews | `pdftoppm` on the PDF | resvg on the SVG of the same document | `engine/preview.js` |

**Why these two.** For the Python side the issue named pypdfium2; the alternative PyMuPDF is AGPL-licensed, which does not fit
penclone's MIT distribution. For PNG there were three options. (a) Rasterise through the Python helper: PNG output would then
need Python, although rendering is plain Node today and `penclone/node` users would lose it. (c) `pdfjs-dist` with a canvas
package: the canvas packages are native libraries, which is the kind of dependency this change removes. (b) resvg as WebAssembly
has no native part, works the same on all three systems, and needs no PDF round trip because the engine already writes the same
geometry, paper, pen and colour as SVG. Its output differs from poppler's only in anti-aliasing: on a synthetic A4 page at
200 dpi both images have the same size (1654 x 2339) and a mean absolute grey difference of 0.07 of 255 (measured once on
synthetic handwriting; the pencil grain filter and a scanned background render as well).

**What changed for the strokes.** PDFium reads the numbers in the file, which poppler's SVG route did not exactly. Measured on
the synthetic sample sheets (1712 strokes on three A4 pages) and on hand-made PDFs with curves, rectangles, closed paths, several
sub-paths, filled outlines, form XObjects (also nested), rotated pages, crop boxes and an image:

- the strokes agree with `pdftocairo -svg` to 0.0005 pt (its rounding) wherever the page has a whole-number size and no point lies on
  a straight line;
- on A4 (595.28 x 841.89 pt) `pdftocairo -svg` drew the page 0.12 % smaller (it rounds the page up to 596 pt wide), so every
  coordinate was off by up to 0.7 pt; PDFium agrees with the PDF file itself to 0.005 pt (the PDF has two decimals);
- `pdftocairo` dropped points that lie exactly on a straight line (cairo merges collinear segments); PDFium keeps them;
- filled-only paths (outline pens, text, backgrounds) are not strokes, as before; they leave a page without strokes, which is
  the raster-scan fallback case as before.

Ink annotations were missed by the first version of this change: many note apps export the pen as PDF annotations, which are not
page objects, so a sheet written that way looked empty. The visible annotations are now flattened into the page in memory
(`FPDFPage_Flatten`) before the strokes are read. Checked on one real sheet (2034 strokes, all annotations): the same strokes as
`pdftocairo -svg`, to 0.003 pt after the 0.12 % scale above.

`tests/test_pdf_strokes.py` checks the first points against the written strokes, the edge cases, and, where poppler happens to be
installed, the old route as well. Rule positions measured by `scan_paper.py` on a synthetic worksheet moved by up to 0.17 mm
(PDFium's are closer to the drawn lines). Profiles already built keep working: their `pgN.svg` files are read as before.

**Licences of the new dependencies** (recorded as the issue asks; read from the package metadata of the versions in use,
`preprint/docs` grade, not legal advice). `pypdfium2` 5.15.2: BSD-3-Clause and Apache-2.0 for the bindings; the wheel bundles PDFium
(BSD-3-Clause, The PDFium Authors) and the builds of pdfium-binaries (MIT), with the licence texts of the libraries inside
PDFium shipped in the wheel. `@resvg/resvg-wasm` 2.6.2: MPL-2.0, no dependencies, about 2.5 MB. MPL-2.0 is a file-level licence:
penclone installs the package unmodified through npm and copies none of its files, so penclone itself stays MIT. The package is
pinned to one exact version.

## 16. A private Python with a pinned uv (#79)

**Decision: when the computer has no suitable Python 3, `penclone setup` downloads one release of uv from its GitHub releases,
checks its SHA-256 against a table in the code, and lets uv install a private CPython 3.12 and create the environment.**
This is option (b) of the issue. A new user then needs only Node.js: `npm i -g penclone && penclone setup && penclone status`.

| Option | Verdict |
|---|---|
| (a) ask the user to install uv | moves the hard step, does not remove it |
| **(b) penclone downloads a pinned uv, checksum checked** | chosen: one small program per OS, no admin rights, one place to audit |
| (c) keep requiring a system Python and name the exact fix | stays as the fallback when offline and as `--python` / `PYTHON` |

**Order.** `PYTHON` always wins, `--python PATH` is used or refused (never replaced). Otherwise the system Python is tried first, so
users who have one download nothing; the private Python is used when there is none, when it is older than 3.9, when it cannot
make a venv, or when pip finds no wheels for it (a Python newer than numpy and scipy support; pip runs with `--only-binary`, so
this fails in seconds, not after a source build). `--managed` skips the system Python. If the download fails too (offline), the
message gives both reasons and the system install command.

**What is pinned.** The uv version, the SHA-256 of the archive of each of eight targets (Linux gnu and musl, macOS, Windows; x86-64
and arm64), and the Python minor version, 3.12, which CI tests. The uv release carries the list of Python builds with their
SHA-256 inside the binary, so pinning uv also pins the Python patch release (0.13.14: 3.12.16, build 20261201). Checked on that
version: an archive that does not match is rejected with the expected and the computed hash, tested with a mirror serving a modified archive. The pinned
checksums were taken from the release's `sha256.sum`, agree with the digest GitHub shows for each asset and, for all eight archives,
with a hash computed from a fresh download; CI compares the table with the release (`tests/e2e/check_uv_pins.mjs`).

**How it is kept private.** uv and its Python go to `$PENCLONE_HOME/uv`, the environment to `$PENCLONE_HOME/venv` (created with
`--managed-python`, so the system Python is never taken, and `--no-config`, so a user's `uv.toml` changes nothing). The environment
is seeded with pip, so it behaves like any venv. The archive is unpacked in a temporary folder next to the target and moved into
place only after the checksum matched; a failed setup removes the half-made environment.

**Measured** (Linux x86-64, 2026-12-11, PATH holding only `node` and `tar`): `penclone setup` took 49 s on a home
connection: uv 17.7 MB, CPython 33 MB, then the wheels; the data folder grew by about 150 MB (uv and Python) plus 321 MB for the
environment, which is the size of numpy, scipy, matplotlib and pypdfium2 themselves. All 28 steps of the installed-package flow
(`tests/e2e/installed.mjs --private-python`) passed on it.

**Windows (#73).** `uv.exe`, the zip unpacked with the `tar.exe` of Windows 10 and newer, `Scripts\python.exe`; CI runs the whole user flow on `windows-latest`, with a system Python and with the private one. The data folder is `%LOCALAPPDATA%\penclone`. Not tested: the Windows Firewall prompt of `penclone capture` (CI binds 127.0.0.1). **Not covered.** Targets without a pinned
build (32-bit, FreeBSD, s390x and others) need a system Python; `status` then names the system command. Sources: the uv documentation
and release assets (`preprint/docs`, read in part), and measurements on synthetic files above.

## 17. One default glyph library (#65)

**Prepared, not switched: `--glyph-set combined` is meant to become what `auto` selects for every profile. The blind test of #62
decides; until then `auto` stays v1 when `glyphs.json` exists and v2 otherwise.**

| Question | Decision |
|---|---|
| Which letters? | The letters of all sentence sheets, cut by aligning them to templates, without the cuts in which the counters find a defect, plus the letters of confirmed joins. **Not** the agreement gate of #63, which the issue asked for: it removes every join and too much variation (M3 in [realism.md §7.18](paper/realism.md#718-one-library-for-every-profile)). The price is more wrong cuts on synthetic writers, 0.9 % instead of 0.3 % |
| Profiles without an alphabet sheet? | The same way; the writer's own clean letters are the templates |
| What becomes of v1? | It fills only characters with fewer than 3 sentence letters (assumption), after the character sheets, fitted to the writer's heights, widths and slant in sentences (#33). It is neither dropped nor needed |
| Existing profiles? | No new writing: `penclone profile build NAME` makes the library from the stored sheets. A profile with only an alphabet sheet renders with that; one that was not rebuilt uses `glyphs-v2.json` |
| `--glyph-set`? | Stays, for comparisons. The result of `render` and `fill` names the library (`glyphSet`) |

Numbers (writer A, held-out sentences, 5 fresh seeds): size, width and baseline variation and join rate lie inside the writer's range with and without
an alphabet sheet; today's defaults miss all four (v1) or one (v2). In the first run (3 seeds) the join rate of M1 was just below the range. Blind test: **open**.

**To switch after the test:**

1. `AUTO_GLYPH_SET = 'combined'` in `engine/node.js` and `BUILD_COMBINED = True` in `pipeline/profiles.py`. A first build without an alphabet
   sheet then takes about 50 s instead of 5 s.
2. Remove `glyph-set-combined` from `lib/experimental.js`, `lib/commands.js` (`source`) and the help in `bin/penclone.js`.
3. Four tests state the old rule and have to state the new one: three in `tests/app.test.mjs` (`auto keeps v1`, `the combined library`, `glyph report`), one step in
   `tests/e2e/installed.mjs` (`auto renders with`); tried on 2026-12-22, everything else passed.
4. README, known issues and the skill: drop the opt-in note, name the library and write the result of the blind test here and in realism.md.

If raters find M1 as often as beta.2 or more often, nothing is switched, and the result is recorded here.

## Target architecture

```
writing sample ─┬─ iPad web capture (strokes + time + pressure, character known)
                └─ PDF export (shape only, current path)
                      │
                pipeline/ (Python) ──► glyph library (JSON, local, private)
                                              │
engine/ (JavaScript ES modules with type comments, no DOM; only the Node-only PNG writer preview.js has a dependency, §15):
  text ─► layout (line breaking + hyphenation) ─► writer model (glyph choice, spacing, baseline)
       ─► pen renderer (ballpoint | pencil | fineliner | ipad) ─► paper (blank | lined | squared | dotted) ─► SVG/PDF
                                              │
profiles (~/.local/share/penclone/profiles/<name>: samples, overrides + log, glyphs)  ◄── read by every interface

     CLI (Node) ◄─┬─ MCP server   (same commands, full parity)        web/PWA (iPad)
                  └─ skill        (SKILL.md, whole workflow)

outputs: pdf · svg · png · xopp · excalidraw · inkml
```

## Roadmap

| Step | Content | Result |
|---|---|---|
| **P0** ✓ | Glyph bugs A1, A2, A4, A6, A7 ([known-issues.md](known-issues.md)) as general rules R1–R5; automatic row detection | done |
| P1 | Sample v2: German sentences (pangram + frequent pairs), mixed case, word positions; iPad web capture | 6–8 variants, correct proportions |
| **P2** ✓ | DOM-free engine: layout + hyphenation, line model, per-position seeds, one path per line; `penclone render` | done: [§13](#13-the-engine-without-a-browser-p2) |
| **P3** ✓ | Paper (built-in + own scans) + pens + iPad style; worksheets; CLI, MCP server and skill with full parity | done: [§14](#14-paper-pens-worksheets-mcp-server-and-skill-p3); open: detect-fields, highlighter, ink model |
| P4 | Measure: OCR error rate (German TrOCR), HWD, blind test | parameters justified |
| P5 | **Validate the general rules with other writers**, privacy-preserving: `penclone validate` computes only anonymous statistics (no strokes, no images) that volunteers post in an issue | stage 1 (IAM-OnDB) done; tool + issue form done; collecting answers open |
| P6 | **Packaging and user guide**: one npm package (CLI + MCP server; pipeline ported to TypeScript or shipped via pipx so users need no manual Python setup) + end-user guide (EN/DE) | beta `0.1.0-beta.1` and guide published; `penclone setup` and the dependency checks of `penclone status` (#60) make the Python packages automatic, and poppler is no longer needed (#78, [decisions.md §15](decisions.md#15-pdfs-and-png-without-poppler-78)), while Python itself is still installed by hand (#79), so this roadmap item is still open |
| later | English language pack, OpenType export | – |
