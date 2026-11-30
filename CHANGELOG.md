# Changelog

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
