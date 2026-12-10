# Working notes for Claude Code (fork only)

## Commits
- Commits are authored by the repository owner, not by Claude. Before the first commit
  in a session, set the identity to match the owner's existing commits:
  `git config user.name albertopostal` and `git config user.email` to the address of
  commit `5ea7f5d` (`git log -1 --format=%ae 5ea7f5d`).
- Keep the `Co-Authored-By` and `Claude-Session` trailers at the end of each message.
- Commit and push every change; do not open a pull request unless asked.

## Desktop interface (`tools/marlim3_ui`)
- Its own uv project (`tools/marlim3_ui/pyproject.toml`, version `ui-v*` tags); the root
  `pyproject.toml`, `uv.lock` and `.gitignore` stay identical to upstream.
- `resources.py` is the only module that names paths in the engine tree.
- Checks, from `tools/marlim3_ui`: `ruff check .`, `PYTHONPATH=.. lint-imports`,
  `PYTHONPATH=.. python -m marlim3_ui.devtools.mypy_ratchet`,
  `QT_QPA_PLATFORM=offscreen pytest`.
- Every i18n key goes in both `resources/i18n/pt-BR.json` and `en.json`.
