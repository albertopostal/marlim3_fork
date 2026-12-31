---
name: demo-video
description: Record, update or re-cut the demo films of the desktop interface (marlim3-ui), with a voiceover and music, in English (10 minutes and 2 minutes) or in Brazilian Portuguese (10 minutes and 1 minute). Use when the owner asks for a video, a new take of a scene, another text, voice, language or length.
---

# Films of the desktop interface

The real app runs on a virtual screen, a script moves the mouse and types, and the takes are cut with a voice and music.
Nothing is a mock-up: the engine runs, and what the film shows is what the app does.

This folder is only for the fork: it never goes to a pull request branch nor to `petrobras/marlim3`.

## Which file does what

| File | What is in it |
|---|---|
| `script.py` | **The text of the voice, the order of the scenes and the cuts of the short film.** Most changes are here. |
| `script_pt.py` | The same in Brazilian Portuguese: voice, words under the picture, chapters, cards and its own short film. |
| `scenes.py` | What the hand does in each scene (`sc_<scene>`): clicks, drags, typing, the words under the picture. One for both languages. |
| `director.py` | The tools of the scenes: `say`, `cap`, `mark`, `zoom`, `click`, `drag`, `typ`, and the recorder. |
| `models.py` | The models that the films open, copied from `demos/` and prepared. |
| `music.py` | The music, made by the code: nobody else has rights over it. |
| `voice.py`, `check_voice.py` | Says the lines (Kokoro, offline), and checks them with a speech recogniser. |
| `compose.py`, `film.py` | A take into a scene (camera, clicks, words); the scenes, the voice and the music into a film. |
| `setup.sh`, `stage.sh`, `app.sh`, `take.sh`, `do.sh` | Install, screen, app, one take, one order to the app. |

## Making the films

A container of the cloud has what they need; `setup.sh` installs the rest (as root, with apt). Everything that is made goes
to `DEMO_WORK` (`/tmp/marlim3-demo/en` or `/pt`), outside the repository, and the app has its own home (`/home/demo`).

```bash
cd .claude/skills/demo-video
export DEMO_LANG=en                 # or pt: set it before everything else, and again in another terminal
./setup.sh                          # the branch origin/desktop-ui-pyside6; another one: ./setup.sh <ref>
. ./env.sh
$TTS_PY voice.py                    # only the lines that changed are said again
$TTS_PY check_voice.py              # 1.00: heard as written. Read the lines below 0.9
./stage.sh up && ./app.sh           # look at $DEMO_WORK/begin.png, and wait for its message to go
for s in start newrun open flow equip views walls cells output text errors run; do ./take.sh $s; done
./take.sh wait 3 1500               # the engine at work: 5 to 10 minutes, start it right after `run`
for s in charts profiles patterns measured calculated pt cooldown geometry equipment pig; do ./take.sh $s; done
for s in goon joined sweep generate batch compare diff network branches; do ./take.sh $s; done
for s in library units prefs look; do ./take.sh $s; done
./stage.sh down
$TTS_PY compose.py <scene>          # each scene above but `wait`; two or three at a time
$TTS_PY compose.py wait; $TTS_PY compose.py quick   # time-lapses, for the long film and for the short one
$TTS_PY film.py short; $TTS_PY film.py long         # the long one takes some minutes
$TTS_PY film.py short subtitled; $TTS_PY film.py long subtitled   # if asked: the same films with the subtitles in the picture
```

The films are `$DEMO_WORK/marlim3-ui-demo-10min.mp4` and `-2min.mp4` (`-pt-10min.mp4` and `-pt-1min.mp4`), with subtitles that can be
turned on, or always there in those that end in `-subtitled`; the long one has chapters.

## What to know before changing something

- **The voice sets the pace.** `say("id")` waits for the line before it, so run `voice.py` before the takes. After a change
  of text in a scene, record that scene again. The short film only needs `film.py short`, as its lines stretch the pictures.
- **A take goes on from the state the one before it left**: `profiles` needs the results of `run`, and `look` is the last one
  because it leaves the app in the other language and light. `before_<scene>` prepares what can be
  prepared and `take.sh` calls it; for one scene alone, do the rest with `do.sh`.
- `cells` and the scenes before `run` show a model without results: for a new take of one of them later, set aside the folder of
  its results and start the app again.
- **`scenes.py` is read again at each take**: change it and record again, without closing the app.
- `echo 'print(w)' | ./do.sh shot.png` runs Python in the app (`w` is its window) and takes a picture: the way to find a
  widget for a new scene. An error in a scene is in `$DEMO_WORK/raw/<scene>.done`.
- A piece of the short film that is longer than what its scene has left stops `film.py`: take less of it, or start earlier.
- `mark("name")` in a scene is a moment that the short film can cut from (`SHORT` in `script.py`).
- `SECONDS` in `script.py` is how long each film is: `film.py` finds the pauses that give it, and stops when too much is said.
- **Two languages, one set of scenes.** The scenes name the interface by its English texts: `button_of`, `part` and `called`
  find what it calls them now in its own i18n files. A caption in English needs its translation in `WORDED` of `script_pt.py`;
  a take stops at one that has none. What is typed, or read in the results, is in `WORDS` of `scenes.py`: the engine names the
  variables in the language of the keys of the model, so `models.py` prepares other models for each language.
- `SOUNDS` says how to pronounce a word that is written another way ("riser" in Portuguese is said "ráizer").
- **The films show one version**: they say what the interface does, not what is new in it.
- The measured data are the simulated ones moved by hand, and the hydrate curve is an example: the captions say so. The numbers
  that the voice says (`cool1`: almost five hours) come from the run, so check them after a change in the model or the engine.
- Do not run other heavy work during a take: the recorder needs the processor.
- `VOICE_NAME` and `SPEED` choose the voice (`af_heart`, a woman, or `am_michael`, a man; in Portuguese `pf_dora`, or `pm_alex`).
- The engine writes two labels of `resumoPermanente.dat` with garbled accents in Portuguese ("Pressao de injeção..."): `summary`
  in `WORDS` keeps them out of the picture. Take it away when the engine writes them well.
- After recording, look at the film itself (`ffmpeg -ss <t> -i film.mp4 -frames:v 1 x.png`), not only at the takes.
