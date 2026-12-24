# Skills

The skills of this repository are in `.github/skills/`, and `CLAUDE.md` says how Claude uses them. This folder
holds only what is the fork's own:

- `demo-video`: records the demo films of the desktop interface, with a voiceover and music.

The folder itself is needed because `.github/skills/development/README.md` names `.claude/skills/`, and
`tools/tests/test_dev_skill.py` checks that the paths named there exist as soon as there is a `.claude` folder.
