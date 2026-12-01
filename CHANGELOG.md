# Changelog

## 0.1.0-beta.2 — Project site & MCP Registry metadata

- Add bilingual static project site (`https://migl06.github.io/penclone/` and `/de/`) and update package `homepage`.
- Add `mcpName` in `package.json` and `server.json` manifest for the official MCP Registry.
- Move the concise workflow and font/cursive/scan scope summary before the research table in both READMEs.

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
requires Node.js, Python packages, and Poppler for scan and worksheet operations; see the [English guide](docs/guide.md) and
[German guide](docs/de/anleitung.md).
