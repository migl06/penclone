# Contributing to penclone

Thanks for helping! Bug reports, ideas and code are all welcome. *Deutsch ist für Issues und Diskussionen ebenfalls in Ordnung.*

## Reporting bugs and ideas

- Open an issue with the **Bug report** or **Feature request** form.
- **Never attach handwriting samples, glyph files or profiles.** Issues are public and handwriting is personal. Text output
  (e.g. `python3 tools/glyph_report.py --profile NAME`) or a small cropped screenshot is enough.
- Security problems: please report them privately (see [SECURITY.md](SECURITY.md)), not in a public issue.

## Proposing code changes

penclone uses the usual GitHub flow. Nobody pushes to `main` directly; every change goes through a pull request that the
maintainer reviews and merges.

AI-assisted contributions must also follow the repository-wide issue and history workflow in [AGENTS.md](AGENTS.md).

1. **Fork** the repository and create a branch: `git switch -c fix-colon-spacing`.
2. Make your change. Keep pull requests small and about one thing.
3. Run the checks locally (the same ones CI runs):
   ```bash
   pip install -r pipeline/requirements.txt
   python3 -m py_compile pipeline/*.py tools/*.py
   node --check engine/handwriting.js
   ```
   If you changed the glyph pipeline and have your own profile, show that `--no-fixes` still reproduces the previous output, and
   describe what changed with fixes on.
4. Write **commit messages in English**, imperative mood, short subject line: `Fix colon spacing in bold text`.
   No AI attribution (`Co-authored-by:` for Claude or Copilot, "Generated with ..."): CI rejects it. Run
   `git config core.hooksPath .githooks` once per clone to have the `commit-msg` hook strip it for you. Do not add
   AI-assistant `Co-authored-by` trailers; CI rejects AI-attributed commits.
5. Open a **pull request** against `main` and fill in the template.
6. CI must pass before merge, and a code owner must approve contributor pull requests. The current code owner is `@migl06`.
   GitHub does not allow PR authors to approve their own PRs. Repository administrators may use the configured
   pull-request-only bypass to merge maintainer-authored PRs after CI passes; external contributions still need a code-owner
   approval. First-time contributors' CI runs may separately need maintainer approval (GitHub's default protection for
   public repositories).

## Evidence policy

penclone tries to base every feature and default on facts ([docs/decisions.md](docs/decisions.md#5-evidence-policy)):
a cited source (paper, standard, specification), a measurement of real samples, or – if neither exists – a clearly marked
assumption. Please say in your pull request which of the three applies, and add new sources to `docs/research.md`.

## Your own files

Put personal scripts, notes and anything tied to your own documents into `local/` – it is git-ignored and never pushed.

## Documentation

English docs live in `docs/`, German ones in `docs/de/`. If you change a topic that exists in both, update both or say in the
pull request that the German part still needs updating.

## Publishing to npm

Merging or pushing to `main` runs CI but does not publish a package. To publish the current version, `migl06` must manually run
the `checks` workflow from the Actions tab on `main` and set its `publish` input to `true`. The workflow runs checks first
and publishes only if npm does not already have that version. Afterward it creates the matching `v<version>` GitHub Release
from that version's section in `CHANGELOG.md`; versions containing a prerelease suffix (such as `-beta.2`) are marked as
pre-releases. If the npm version already exists, the workflow can still create a missing GitHub Release, and it skips a
release that already exists. Publishing uses npm provenance from GitHub Actions.

Publishing uses npm Trusted Publishing (OIDC) configured on the npm package for GitHub user `migl06`, repository `penclone`,
workflow file `ci.yml`, with direct publishing allowed. Workflow runs authenticate via OIDC (`id-token: write`) and need no
npm token. Never paste a token into an issue, pull request, or chat.

After npm and the GitHub Release, the same job lists the version in the official MCP Registry from `server.json`. It
authenticates with GitHub OIDC for the `io.github.migl06` namespace, so it needs no secret, and it downloads a pinned
`mcp-publisher` release and verifies its Sigstore bundle before running it. A version the registry already lists is skipped,
so rerunning the workflow is safe. When you release a new version, set `version` in `package.json` and in both places in
`server.json` (a test checks that they match). To update the pinned `mcp-publisher`, change `MCP_PUBLISHER_VERSION` in
`.github/workflows/ci.yml` to a release tag you have looked at.

## Code of conduct

Be kind and constructive. See [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
