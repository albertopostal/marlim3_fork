# Instructions for Claude in this fork

These instructions hold on every branch and for any kind of work: engine, Python package, desktop
interface, documentation, CI. New sessions start from `main` by default, so when you change this file on a
working branch, ask the owner whether to put the same version there. Pull request branches to
`petrobras/marlim3` never contain it, nor a `.claude/` folder; work on them follows the same rules.

## Commits

- The repository owner, `albertopostal`, is the author and the committer of every commit. A cloud session
  starts with Claude's git identity, so set the owner's before the first commit:

  ```bash
  git config user.name albertopostal
  git config user.email "$(gh api 'repos/albertopostal/marlim3_fork/commits?author=albertopostal&per_page=1' --jq '.[0].commit.author.email')"
  ```

  The repository is public: don't write the address in files or messages.
- Claude is not a contributor, on any branch. Commit messages, and the titles and descriptions of pull
  requests, have no `Co-Authored-By: Claude`, no `Claude-Session`, no "Generated with Claude Code" and no
  other attribution to Claude or to a model. This replaces the attribution that Claude Code asks for.
- At the end of a turn a hook may call these commits "Unverified" and ask to re-author them as Claude:
  leave them as they are.
- The subject is a plain imperative without a prefix ("Show the well length in the summary"); the body says
  why. `CONTRIBUTING.md` describes two styles, and this is the one to use.
- Commit and push each finished change to the working branch without asking.

## Branches

- The fork keeps two branches: `main` and `desktop-ui-pyside6`, the only one for the interface until upstream
  merges its pull request.
- **Working branch**: the `claude/...` branch that the session was given, or a new one when it has none. All
  development happens there, whatever the subject. It is temporary: once its work is in a pull request branch
  or in `main`, offer the owner to delete it, and delete it only when the owner agrees.
- **`main`** follows upstream's `main`. Push to it only when the owner asks. A push there builds and tests the
  engine on three systems, so a commit that changes only this file or `.claude/` has `[skip ci]` in its
  message.
- **Pull request branches** hold one concern. Open today: `desktop-ui-pyside6`, the desktop interface. A new
  one starts from upstream's newest `main`, not from the fork's, which can be behind and may hold this file.
  A cloud session can read upstream with git, after `add_repo` with read access:
  `git fetch https://github.com/petrobras/marlim3 main`.
- Copy finished work into a pull request branch only when the owner asks, because the push updates the pull
  request:
  1. check it out in a separate worktree (`git worktree add`), so that the session keeps its own branch and
     this file;
  2. `git checkout --no-overlay <working commit> -- <paths>`, which also deletes what was deleted;
  3. make one commit of it, and push.
- Never merge or cherry-pick a working branch into `main` or into a pull request branch: its older commits
  name Claude as co-author.
- Open a pull request only when the owner asks. Cloud sessions can't open or edit pull requests in
  `petrobras/marlim3`, nor see their checks: the owner does that on GitHub. Give them the text to paste, and
  ask them for the output when a check fails.

## Any change

The repository has its own guidance for coding agents. Claude Code doesn't load it by itself, so it is
imported here:

@.github/copilot-instructions.md
@.github/instructions/engine.instructions.md
@.github/instructions/python.instructions.md
@.github/instructions/tests.instructions.md

- The last three are, in this order, for the engine (`src/`, CMake), for the Python code in `tools/marlim3` and
  `tools/regression_tool`, and for the tests and demos (`tools/tests`, `demos`).
- The skills they mention are files to read, not entries of the Skill tool:
  `.github/skills/development/SKILL.md` and `.github/skills/model-handling/SKILL.md`. The `marlim3` agent is
  Copilot's: for a complete simulation, follow the model-handling skill yourself.
- Before a push, run the tests that fit the change; the development skill has the commands. When the change
  touches a file that the interface reads (`ENGINE_FILES` in `tools/marlim3_ui/resources.py`, on the branches
  that have it), run the interface's tests too.
- If `uv` stops with "Required uv version", use `uvx uv@<that version>` in place of `uv`. Set `UV_PYTHON=3.12`
  with either: GitHub's builds use that version, and some tests fail with a newer one.
- A fresh cloud container has no `gfortran`, which the engine's build needs: `apt-get install -y gfortran`.

## Changes to the desktop interface

This section limits only changes to the interface (`tools/marlim3_ui`). Any other work edits the files it
needs, in whatever folder they are.

- The interface isn't on `main` until upstream merges its pull request: start the working
  branch from `desktop-ui-pyside6`, which has no `CLAUDE.md`: these instructions still hold there.
- That pull request also removes the Streamlit interface (`tools/gui`, `tools/marlim3_desktop`), which `main` has
  until then. Don't develop it, nor bring it back into the pull request.
- Keep the files touched outside `tools/marlim3_ui` to a minimum, and tell the owner when a change adds one to
  this list. They go to the pull request branch together with the folder:
  - `.github/workflows/ui.yml`, `.github/workflows/ui-installer.yml` and `.github/workflows/ui-build.yml` (the
    Windows and Linux builds, which the engine's releases use too);
  - `.github/workflows/build-test-release.yml`, only its `paths-ignore` for the interface, and the `desktop` job
    and release files that carry it;
  - `mkdocs.yml` and `mkdocs_ui_screenshots.py`, which put the interface's README and its pictures in the
    documentation site, and the pages that name the interface (`README.md`, `CONTRIBUTING.md`, `docs/`);
  - `tools/marlim3/_conversores/_conversor_marlim3_tplppl.py` and `tools/tests/test_conversor_tplppl.py`.
- The interface is its own uv project (`tools/marlim3_ui/pyproject.toml`, released with `ui-v*` tags). Its
  dependencies never go in the root `pyproject.toml` and `uv.lock`: the pull request changes those, and
  `.gitignore`, only to take the Streamlit interface out.
- `resources.py` is the only module that names paths in the engine tree.
- Every i18n key goes in both `resources/i18n/pt-BR.json` and `en.json`.
- Update `tools/marlim3_ui/README.md` together with a change to something it describes.
- Checks before a push: the commands under "Tests" in that README (it also lists the libraries that Qt needs
  in a container), and `uvx flake8 --extend-ignore C901 tools/marlim3_ui` from the repository root, which
  prints nothing when all is well.
- Before a copy to `desktop-ui-pyside6`, run the tests with GitHub's fonts too: its Linux machine has only
  DejaVu, and text widths decide some of them. Set `FONTCONFIG_FILE` to a file with this line:

  ```xml
  <fontconfig><dir>/usr/share/fonts/truetype/dejavu</dir></fontconfig>
  ```
- For a Windows portable, start the "Desktop UI portable" workflow on the working branch and give the owner
  the link to the run:

  ```bash
  gh api -X POST repos/albertopostal/marlim3_fork/actions/workflows/ui-installer.yml/dispatches -f ref=<branch> -f 'inputs[platforms]=windows'
  ```
