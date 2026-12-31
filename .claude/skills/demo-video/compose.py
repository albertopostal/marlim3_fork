"""compose.py scene [seconds] : raw/<scene>.mkv and its log -> cut/<scene>.mp4 (1920x1080, 30 fps): the camera moves,
the clicks and the words under the picture. ``seconds``: a time-lapse that lasts so long."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from script import worded

WORK = Path(os.environ["DEMO_WORK"])
W, H, OW, OH, BAR, FPS = 2560, 1312, 1920, 984, 96, 30
BACK, TEXT, MUTED, ACCENT = (9, 11, 16), (245, 247, 250), (168, 178, 196), (91, 155, 255)


def font(size, weight="Regular"):
    return ImageFont.truetype(f"/usr/share/fonts/opentype/inter/Inter-{weight}.otf", size)


def bar(title, sub):
    """The words under the picture, as an image (BGR)."""
    im = Image.new("RGB", (OW, BAR), BACK)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, OW, 1), fill=(38, 44, 58))
    if title:
        d.rounded_rectangle((40, 26, 46, 70), 3, fill=ACCENT)
        d.text((66, 48), title, font=font(34, "SemiBold"), fill=TEXT, anchor="lm")
        x = 66 + d.textlength(title, font=font(34, "SemiBold")) + 26
        d.text((x, 49), sub, font=font(28), fill=MUTED, anchor="lm")
        assert x + d.textlength(sub, font=font(28)) < OW - 40, f"too long: {title} {sub}"
    return np.asarray(im)[:, :, ::-1].astype(np.float32)


def camera(r):
    if not r:
        return W / 2, H / 2, 1.0
    z = max(1.0, min(1.7, W / (r[2] - r[0]) * .97, H / (r[3] - r[1]) * .97))
    w, h = W / z, H / z
    return min(max((r[0] + r[2]) / 2, w / 2), W - w / 2), min(max((r[1] + r[3]) / 2, h / 2), H - h / 2), z


def blend(keys, t, dur, mix):
    i = max(k for k in range(len(keys)) if keys[k][0] <= t)
    u = min(1, (t - keys[i][0]) / dur)
    u = u * u * (3 - 2 * u)
    return keys[i][1] if i == 0 or u >= 1 else mix(keys[i - 1][1], keys[i][1], u)


def compose(name, seconds=None, words=("", ""), to=None):
    log = json.loads((WORK / f"raw/{name}.json").read_text())
    said = (WORK / f"raw/{name}.log").read_text()
    t0 = float(re.search(r"start: ([\d.]+)", said).group(1))
    fps = float(re.search(r"(\d+(?:\.\d+)?) fps", said).group(1))
    a = next(e["t"] for e in log if e["kind"] == "start")
    b = next(e["t"] for e in log if e["kind"] == "end")
    speed = (b - a) / seconds if seconds else 1.0
    caps = [(a - 9, bar(*words))] + [(e["t"], bar(e["text"], e["sub"])) for e in log if e["kind"] == "cap"]
    zooms = [(a - 9, camera(None))] + [(e["t"], camera(e["rect"])) for e in log if e["kind"] == "zoom"]
    clicks = [e for e in log if e["kind"] == "click"]
    source = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-i", WORK / f"raw/{name}.mkv", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                              stdout=subprocess.PIPE, bufsize=W * H * 3)
    film = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH + BAR}", "-r", str(FPS),
                             "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", WORK / f"cut/{to or name}.mp4"],
                            stdin=subprocess.PIPE)
    badge = Image.new("RGB", (330, 50), ACCENT)
    ImageDraw.Draw(badge).text((165, 25), f"{worded('time-lapse')}  ×{speed:.0f}", font=font(26, "SemiBold"), fill=BACK, anchor="mm")
    badge = np.asarray(badge)[:, :, ::-1]
    current, frame, total = -1, None, int((b - a) / speed * FPS)
    for i in range(total):
        t = a + i / FPS * speed
        wanted = max(0, int((t - t0) * fps))
        while current < wanted:
            data = source.stdout.read(W * H * 3)
            if len(data) < W * H * 3:
                break
            frame, current = np.frombuffer(data, np.uint8).reshape(H, W, 3), current + 1
        cx, cy, z = blend(zooms, t, .8, lambda p, q, u: tuple(p[k] + (q[k] - p[k]) * u for k in range(3)))
        s = OW / W * z
        m = np.array([[s, 0, OW / 2 - cx * s], [0, s, OH / 2 - cy * s]])
        if z == 1:
            img = cv2.resize(frame, (OW, OH), interpolation=cv2.INTER_AREA)
        else:
            img = cv2.warpAffine(cv2.GaussianBlur(frame, (0, 0), .45) if s < .95 else frame, m, (OW, OH),
                                 flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        for c in clicks:
            u = (t - c["t"]) / .5
            if not seconds and 0 <= u < 1:
                over = img.copy()
                at = int(c["x"] * s + m[0, 2]), int(c["y"] * s + m[1, 2])
                cv2.circle(over, at, int(10 + 26 * u), (255, 175, 95), 4, cv2.LINE_AA)
                img = cv2.addWeighted(over, (1 - u) * .9, img, 1 - (1 - u) * .9, 0)
        if seconds:
            img[OH - 190:OH - 140, (OW - 330) // 2 - 120:(OW + 330) // 2 - 120] = badge
        under = blend(caps, t, .3, lambda p, q, u: p * (1 - u) + q * u)
        film.stdin.write(np.vstack([img, under.astype(np.uint8)]).tobytes())
    film.stdin.close()
    film.wait()
    source.kill()
    print(to or name, f"{total / FPS:.1f} s", f"x{speed:.1f}" if seconds else "")


if __name__ == "__main__":
    if sys.argv[1] in ("wait", "quick"):  # the engine at work: for the long film, and for the short one
        compose("wait", float(sys.argv[2]) if len(sys.argv) > 2 else {"wait": 10.0, "quick": 4.3}[sys.argv[1]],
                (worded("Live results"), worded("Trends grow while the engine is still running")), sys.argv[1])
    else:
        compose(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else None)
