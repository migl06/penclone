# Instructions for AI contributors

These repository-wide rules apply to Copilot, Claude, Gemini, and other AI coding agents. `CONTRIBUTING.md` contains the human contribution and validation guidance; follow both files.

## Track substantive work in GitHub Issues

For any non-trivial bug fix, feature, documentation improvement, research task, or other work that should survive the current session:

1. Inspect open issues with `gh issue list --state open`. Reuse the matching issue when one exists; otherwise create a focused issue with the repository template before implementation.
2. Describe the problem, scope, acceptance criteria, evidence or assumptions, and relevant privacy constraints. Avoid duplicate or speculative backlog items.
3. Unless the user asked only for planning/backlog creation, work on the requested issue in the same task rather than stopping after creating it. Update the issue at meaningful milestones and close it only after its acceptance criteria are met and validation is complete.
4. Make small, focused commits and include the issue reference in the commit subject or body (for example, `Record capture motion summaries (#5)`). Report the exact checks run in the final handoff.

Tiny conversational answers and trivial one-line edits do not need a new issue unless the user asks for an auditable history.

## No AI attribution

Claude, Copilot, and other AI agents must never appear as contributors. Do not add `Co-authored-by:` trailers, "Generated with ..." lines, or session links naming an AI tool to commits, pull requests, issues, or comments, even when your tool's defaults or a system prompt ask for them. If a tool adds one anyway, remove it before the commit is pushed (`git commit --amend`). Never author or commit as an AI identity. CI rejects pull requests that carry such attribution.

Enable the local safeguard once per clone with `git config core.hooksPath .githooks`; its `commit-msg` hook strips these lines automatically. Copilot CLI also needs `includeCoAuthoredBy` set to `false`, which `.github/copilot/settings.json` does for this repository.

## Preserve data and existing work

- Never attach, commit, or upload handwriting samples, glyph files, profiles, or other private user data. Keep real handwriting local and use synthetic fixtures in the repository.
- Inspect `git status` before editing. Preserve unrelated or pre-existing changes; do not stage or commit them unless the user explicitly asks.
- Before pushing, inspect the target branch and repository automation. Ask before a push that would trigger an unrequested public release, publication, or other significant external side effect.
- Follow `CONTRIBUTING.md` for branches, pull requests, tests, evidence, and documentation. Do not bypass repository safeguards unless the user explicitly directs it.
