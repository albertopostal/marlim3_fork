# Working notes for Claude Code (fork only)

## Commits
- Commits are authored by the repository owner, not by Claude. Before the first commit
  in a session, set the identity to match the owner's existing commits:
  `git config user.name albertopostal` and `git config user.email` to the address of
  commit `5ea7f5d` (`git log -1 --format=%ae 5ea7f5d`).
- Keep the `Co-Authored-By` and `Claude-Session` trailers at the end of each message
  (working branch only; see below).
- Commit and push every change; do not open a pull request unless asked.

## Two branches
- **Working branch** (`claude/marlim3-ui-folder-access-xg06f6`): all development happens
  here, with the trailers above. This `CLAUDE.md` exists only here.
- **PR branch** (`desktop-ui-pyside6`): the open pull request to `petrobras/marlim3`,
  based on upstream `main`. Copy finished work into it only when the owner asks:
  `git checkout <working commit> -- tools/marlim3_ui` (plus any other file the change
  needs), one commit authored by the owner, a plain imperative subject, and **no**
  `Co-Authored-By`, `Claude-Session` or other Claude attribution, in commits or in PR
  text. Never bring `CLAUDE.md` into it. Pushing it updates the PR.
- Keep files touched outside `tools/marlim3_ui` to a minimum; today they are
  `.github/workflows/ui.yml`, `.github/workflows/ui-installer.yml`,
  `.github/workflows/build-test-release.yml` (only its `paths-ignore` for the interface),
  `tools/marlim3/_conversores/_conversor_marlim3_tplppl.py` and
  `tools/tests/test_conversor_tplppl.py`. Say so whenever a change adds another.
- This session cannot open or edit the upstream PR (no GitHub access to
  `petrobras/marlim3`); the owner does that on GitHub.

## Desktop interface (`tools/marlim3_ui`)
- Its own uv project (`tools/marlim3_ui/pyproject.toml`, version `ui-v*` tags); the root
  `pyproject.toml`, `uv.lock` and `.gitignore` stay identical to upstream.
- `resources.py` is the only module that names paths in the engine tree.
- Checks, from `tools/marlim3_ui`: `ruff check .`, `PYTHONPATH=.. lint-imports`,
  `PYTHONPATH=.. python -m marlim3_ui.devtools.mypy_ratchet`,
  `PYTHONPATH=.. mypy --strict -p marlim3_ui.core -p marlim3_ui.app` (CI runs it apart from the ratchet),
  `QT_QPA_PLATFORM=offscreen pytest`; the repository's `flake8` (root `.flake8`) is clean
  apart from `C901`.
- Every i18n key goes in both `resources/i18n/pt-BR.json` and `en.json`.
