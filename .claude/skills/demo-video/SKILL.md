---
name: demo-video
description: Record, update or re-cut the demo films of the desktop interface (marlim3-ui), with a voiceover and music, in a 10-minute and a 2-minute version. Use when the owner asks for a video, a new take of a scene, another text, voice, language or length.
---

# Films of the desktop interface

The real app runs on a virtual screen, a script moves the mouse and types, and the takes are cut with a voice and music.
Nothing is a mock-up: the engine runs, and what the film shows is what the app does.

This folder is only for the fork: it never goes to a pull request branch nor to `petrobras/marlim3`.

## Which file does what

| File | What is in it |
|---|---|
| `script.py` | **The text of the voice, the order of the scenes and the cuts of the short film.** Most changes are here. |
| `scenes.py` | What the hand does in each scene (`sc_<scene>`): clicks, drags, typing, the words under the picture. |
| `director.py` | The tools of the scenes: `say`, `cap`, `mark`, `zoom`, `click`, `drag`, `typ`, and the recorder. |
| `models.py` | The models that the films open, copied from `demos/` and prepared. |
| `music.py` | The music, made by the code: nobody else has rights over it. |
| `voice.py`, `check_voice.py` | Says the lines (Kokoro, offline), and checks them with a speech recogniser. |
| `compose.py`, `film.py` | A take into a scene (camera, clicks, words); the scenes, the voice and the music into a film. |
| `setup.sh`, `stage.sh`, `app.sh`, `take.sh`, `do.sh` | Install, screen, app, one take, one order to the app. |

## Making the films

A container of the cloud has what they need; `setup.sh` installs the rest (as root, with apt). Everything that is made goes
to `DEMO_WORK` (`/tmp/marlim3-demo`), outside the repository, and the app has its own home (`/home/demo`).

```bash
cd .claude/skills/demo-video
./setup.sh                          # the branch origin/desktop-ui-pyside6; another one: ./setup.sh <ref>
. ./env.sh
$TTS_PY voice.py                    # only the lines that changed are said again
$TTS_PY check_voice.py              # 1.00: heard as written. Read the lines below 0.9
./stage.sh up && ./app.sh           # look at $DEMO_WORK/begin.png, and wait for its message to go
for s in start newrun open flow equip views walls output text errors run; do ./take.sh $s; done
./take.sh wait 3 1500               # the engine at work: 5 to 10 minutes, start it right after `run`
for s in charts profiles patterns measured calculated pt cooldown geometry equipment pig; do ./take.sh $s; done
for s in goon joined sweep generate batch compare diff network branches; do ./take.sh $s; done
for s in library units prefs look; do ./take.sh $s; done
./stage.sh down
$TTS_PY compose.py <scene>          # each scene above but `wait`; two or three at a time
$TTS_PY compose.py wait; $TTS_PY compose.py quick   # time-lapses, for the long film and for the short one
$TTS_PY film.py short; $TTS_PY film.py long         # the long one takes some minutes
```

The films are `$DEMO_WORK/marlim3-ui-demo-10min.mp4` and `-2min.mp4`, with subtitles that can be turned on; the long one has
chapters.

## What to know before changing something

- **The voice sets the pace.** `say("id")` waits for the line before it, so run `voice.py` before the takes. After a change
  of text in a scene, record that scene again. The short film only needs `film.py short`, as its lines stretch the pictures.
- **A take goes on from the state the one before it left**: `profiles` needs the results of `run`, and `look` is the last one
  because it leaves the app in Portuguese and light. `before_<scene>` prepares what can be
  prepared and `take.sh` calls it; for one scene alone, do the rest with `do.sh`.
- **`scenes.py` is read again at each take**: change it and record again, without closing the app.
- `echo 'print(w)' | ./do.sh shot.png` runs Python in the app (`w` is its window) and takes a picture: the way to find a
  widget for a new scene. An error in a scene is in `$DEMO_WORK/raw/<scene>.done`.
- A piece of the short film that is longer than what its scene has left stops `film.py`: take less of it, or start earlier.
- `mark("name")` in a scene is a moment that the short film can cut from (`SHORT` in `script.py`).
- `HOLD` (long film) and `LEAD`, `TAIL` (short film) in `film.py` are the pauses: they bring the films to 10:00 and 2:00.
- **The films show one version**: they say what the interface does, not what is new in it.
- The measured data are the simulated ones moved by hand, and the hydrate curve is an example: the captions say so. The numbers
  that the voice says (`cool1`: almost five hours) come from the run, so check them after a change in the model or the engine.
- Do not run other heavy work during a take: the recorder needs the processor.
- `VOICE_NAME` and `SPEED` choose the voice (`af_heart`, a woman; `am_michael`, a man). For a film in Portuguese: a voice such as
  `pf_dora` with `lang="pt-br"` in `voice.py`, `--lang pt-BR` in `app.sh`, and the texts of the app in `scenes.py`
  (`button_of`, `part`, `pick`) in Portuguese. `check_voice.py` only hears English.
- After recording, look at the film itself (`ffmpeg -ss <t> -i film.mp4 -frames:v 1 x.png`), not only at the takes.
