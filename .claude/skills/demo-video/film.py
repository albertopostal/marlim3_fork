"""film.py long|short : the takes of DEMO_WORK/cut, the voice and the music -> marlim3-ui-demo-<length>.mp4, with subtitles to
turn on and, in the long film, chapters."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw
from scipy.ndimage import maximum_filter1d, uniform_filter1d
from scipy.signal import resample_poly

import music
import script
from compose import ACCENT, BACK, BAR, FPS, MUTED, OH, OW, TEXT, bar, font

WORK, RATE, CROSS = Path(os.environ["DEMO_WORK"]), music.RATE, .4
HOLD = 1.16  # s that the last picture of each scene of the long film stays
LEAD, TAIL = .2, 1.07  # s before and after each line of the short film: these set its length
LINES = json.loads((WORK / "voice/lines.json").read_text())
ICON = Path(os.environ["DEMO_REPO"]) / "tools/marlim3_ui/resources/app-icon.png"
UNDER, ALONE = .13, .30  # how loud the music is with the voice, and without it
CARDS = {
    "title": (290, 230, [(610, "Marlim 3 UI", 96, "Bold", TEXT),
                         (705, "Build, run and inspect multiphase-flow models on the desktop", 38, "Regular", MUTED)]),
    "end": (220, 200, [(500, "Marlim 3 UI", 80, "Bold", TEXT),
                       (590, "Windows and Linux  ·  English and Portuguese  ·  Python and Qt", 34, "Regular", MUTED),
                       (690, "github.com/albertopostal/marlim3_fork   ›   tools/marlim3_ui", 34, "SemiBold", ACCENT),
                       (860, "For prototyping and academic purposes only. Not validated for engineering decisions.", 27, "Regular", MUTED)]),
}


def ff(*args):
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", *map(str, args)], check=True)


def lasts(file):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file]))


def card(name, to):
    """A still with the icon and some words; returns the picture."""
    top, size, lines = CARDS[name]
    im = Image.new("RGB", (OW, OH + BAR), BACK)
    icon = Image.open(ICON).convert("RGBA").resize((size, size), Image.LANCZOS)
    im.paste(icon, ((OW - size) // 2, top), icon)
    d = ImageDraw.Draw(im)
    for y, text, points, weight, color in lines:
        d.text((OW // 2, y), text, font=font(points, weight), fill=color, anchor="mm")
    im.save(to)
    return to


def still(name, seconds, to):
    ff("-loop", 1, "-i", card(name, to.with_suffix(".png")), "-t", f"{seconds:.3f}", "-r", FPS, "-c:v", "libx264", "-crf", 10, "-pix_fmt", "yuv420p", to)
    return to


def events(scene):
    log = json.loads((WORK / f"raw/{scene}.json").read_text())
    begin = next(e["t"] for e in log if e["kind"] == "start")
    return [{**e, "t": e["t"] - begin} for e in log]


def long():
    """(file, [(line, seconds after its start)]) of each scene."""
    out = []
    for scene, _chapter in script.LONG:
        if scene in CARDS:
            out.append((still(scene, LINES[scene]["seconds"] + (1.4 if scene == "title" else 3.0), WORK / f"cut/{scene}.mp4"), [(scene, .7)]))
        elif scene == "wait":
            out.append((WORK / "cut/wait.mp4", [("run3", .5)]))
        else:
            out.append((WORK / f"cut/{scene}.mp4", [(e["id"], e["t"]) for e in events(scene) if e["kind"] == "vo"]))
    return out


def short():
    """The short film: the pieces of each line of script.SHORT, as fast as the line asks."""
    out = []
    for i, (line, title, sub, clips) in enumerate(script.SHORT):
        first, last = i == 0, i == len(script.SHORT) - 1
        lead = .5 if first else LEAD
        seconds = LINES[line]["seconds"] + lead + (2.4 if last else TAIL)
        to = WORK / f"cut/{line}.mp4"
        if clips[0][0] in CARDS:
            out.append((still(clips[0][0], seconds, to), [(line, lead)]))
            continue
        Image.fromarray(bar(title, sub).astype(np.uint8)[:, :, ::-1]).save(WORK / f"cut/{line}.png")
        speed = sum(c[3] for c in clips) / seconds
        inputs, graph = [], ""
        for k, (scene, name, after, length) in enumerate(clips):
            at = after + (0 if scene == "quick" else next(e["t"] for e in events(scene) if e["kind"] == "mark" and e["name"] == name))
            assert at + length <= lasts(WORK / f"cut/{scene}.mp4") + .05, f"{line}: {scene} ends before the piece does"
            inputs += ["-ss", f"{at:.3f}", "-t", f"{length:.3f}", "-i", WORK / f"cut/{scene}.mp4"]
            graph += f"[{k}:v]setpts=(PTS-STARTPTS)/{speed:.5f},fps={FPS},crop={OW}:{OH}:0:0[c{k}];"
        n = len(clips)
        graph += "".join(f"[c{k}]" for k in range(n)) + f"concat=n={n}[v];[v]pad={OW}:{OH + BAR}[p];[p][{n}:v]overlay=0:{OH}[o]"
        ff(*inputs, "-i", WORK / f"cut/{line}.png", "-filter_complex", graph, "-map", "[o]", "-t", f"{seconds:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", 10, "-pix_fmt", "yuv420p", to)
        print(f"{line:9} {seconds:5.2f} s, x{speed:.2f}")
        out.append((to, [(line, lead)]))
    return out


def stamp(t):
    return f"{int(t // 3600):02d}:{int(t // 60 % 60):02d}:{int(t % 60):02d},{int(t % 1 * 1000):03d}"


def written(text):
    """The line as it is read, not as it is said."""
    return text.replace("U I", "UI").replace("3-D", "3D")


def subtitles(said, to):
    out = []
    for at, line in said:
        parts = re.split(r"(?<=[.!?:]) (?=[A-Z])", written(LINES[line]["text"]))
        total, t = sum(map(len, parts)), at
        for part in parts:
            end = t + LINES[line]["seconds"] * len(part) / total
            out.append(f"{len(out) + 1}\n{stamp(t)} --> {stamp(end)}\n{part}\n")
            t = end
    to.write_text("\n".join(out), encoding="utf-8")


def chapters(starts, end, to):
    """The chapters of the long film, for the player: (start, name) of each."""
    named = [(t, name) for t, name in starts if name]
    text = [";FFMETADATA1", "title=Marlim 3 UI"]
    for (t, name), (then, _next) in zip(named, [*named[1:], (end, "")]):
        text += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(t * 1000)}", f"END={int(then * 1000)}", f"title={name}"]
    to.write_text("\n".join(text) + "\n", encoding="utf-8")


def sound(said, seconds, to):
    """The voice over the music, which steps back while somebody speaks."""
    size = int(seconds * RATE)
    voice = np.zeros(size)
    for at, line in said:
        x, rate = sf.read(WORK / f"voice/{line}.wav")
        x = resample_poly(x, RATE, rate)
        loud = np.abs(x) > .03
        x *= .115 / np.sqrt((x[loud] ** 2).mean())
        i = int(at * RATE)
        assert i + len(x) <= size, f"{line} does not fit"
        voice[i:i + len(x)] += x
    speaking = maximum_filter1d((np.abs(voice[::480]) > .004).astype(float), 90)  # 100 values a second, held 0.45 s
    speaking = np.repeat(uniform_filter1d(speaking, 45), 480)[:size]
    speaking = np.pad(speaking, (0, size - len(speaking)), mode="edge")
    mix = voice[None] * 1.0 + music.track(seconds)[:, :size] * (ALONE + (UNDER - ALONE) * speaking)
    raw = WORK / f"{to.stem}-raw.wav"
    sf.write(raw, mix.T, RATE, subtype="FLOAT")
    told = subprocess.run(["ffmpeg", "-hide_banner", "-i", raw, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    level = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", told)[-1])
    ff("-i", raw, "-af", f"volume={-16 - level:.2f}dB,alimiter=limit=0.84:level=false", "-ar", RATE, to)


def main(which):
    pieces = {"long": long, "short": short}[which]()
    said, starts, graph, end, before = [], [], "", 0.0, "[p0]"
    hold = HOLD if which == "long" else 0
    for i, (file, lines) in enumerate(pieces):
        start = end - CROSS if i else 0.0
        graph += f"[{i}:v]tpad=stop_mode=clone:stop_duration={hold}[p{i}];"
        if i:
            graph += f"{before}[p{i}]xfade=transition=fade:duration={CROSS}:offset={start:.3f}[x{i}];"
            before = f"[x{i}]"
        said += [(start + at, line) for line, at in lines]
        starts.append((start, script.LONG[i][1] if which == "long" else ""))
        print(f"{start:7.2f} {Path(file).stem}")
        end = start + lasts(file) + hold
    for (at, line), (then, _next) in zip(said, said[1:]):
        assert at + LINES[line]["seconds"] <= then + .02, f"{line} runs over the next line"
    subtitles(said, WORK / f"{which}.srt")
    chapters(starts, end, WORK / f"{which}.txt")
    sound(said, end, WORK / f"{which}.wav")
    graph += f"{before}fade=t=in:d=0.4,fade=t=out:st={end - .7:.3f}:d=0.7,format=yuv420p[v]"
    to = WORK / f"marlim3-ui-demo-{script.NAMES[which]}.mp4"
    ff(*sum((["-i", file] for file, _l in pieces), []), "-i", WORK / f"{which}.wav", "-i", WORK / f"{which}.srt",
       "-i", WORK / f"{which}.txt", "-filter_complex", graph,
       "-map", "[v]", "-map", f"{len(pieces)}:a", "-map", f"{len(pieces) + 1}:s", "-map_metadata", len(pieces) + 2, "-map_chapters", len(pieces) + 2,
       "-c:v", "libx264", "-preset", "medium", "-crf", 20,
       "-c:a", "aac", "-b:a", "192k", "-c:s", "mov_text", "-metadata:s:s:0", "language=eng", "-disposition:s:0", 0,
       "-movflags", "+faststart", to)
    print(f"{to}  {end:.1f} s  {to.stat().st_size / 1e6:.1f} MB")


main(sys.argv[1])
