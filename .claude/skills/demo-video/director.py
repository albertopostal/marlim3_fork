# flake8: noqa: F821 - it runs inside the app, which gives it the names it does not define (remote.py)
# Run in the app (see begin.py): the hand on the mouse and the keyboard, the camera, the voice and the recorder.
# A scene is a generator: it yields while time passes, so the interface goes on working. Events go to raw/<scene>.json.
import importlib, json, os, signal, subprocess, sys, time, traceback
from pathlib import Path
from Xlib import X, XK, display
from Xlib.ext import xtest
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QAbstractButton, QApplication

WORK, SCREEN, SCALE = os.environ["DEMO_WORK"], os.environ["DISPLAY"], 1.5
MODELS = os.environ["DEMO_MODELS"] + "/"
sys.path[:0] = [] if os.environ["KIT"] in sys.path else [os.environ["KIT"]]
import script; script = importlib.reload(script)
X11 = display.Display()
LINES = json.load(open(WORK + "/voice/lines.json"))
log, pos, voice = [], [1280, 1200], {"until": 0.0}


def event(kind, **data): log.append(dict(t=time.time(), kind=kind, **data))
def cap(text, sub=""): event("cap", text=script.worded(text), sub=script.worded(sub))  # the words under the picture
def mark(name): event("mark", name=name)  # a moment that script.SHORT can cut from
def zoom(rect=None): event("zoom", rect=[float(x) for x in rect] if rect else None)  # None: the whole window


# ---- time

def wait(s):
    end = time.time() + s
    while time.time() < end: yield


def until(true, limit=60):
    end = time.time() + limit
    while time.time() < end and not true(): yield


def said(gap=.35):
    """Until the line being said ends."""
    while time.time() < voice["until"] + gap: yield


def say(line, gap=.45):
    """Starts a line of script.VOICE, once the one before it has ended; goes on while it is said."""
    yield from said(gap)
    event("vo", id=line)
    voice["until"] = time.time() + LINES[line]["seconds"]


# ---- places, in pixels of the screen

def pt(widget, fx=.5, fy=.5, dx=0, dy=0):
    p = widget.mapToGlobal(QPoint(int(widget.width() * fx + dx), int(widget.height() * fy + dy)))
    return p.x() * SCALE, p.y() * SCALE


def rect(widget, pad=0):
    a, b = pt(widget, 0, 0), pt(widget, 1, 1)
    return [a[0] - pad, a[1] - pad, b[0] + pad, b[1] + pad]


def union(*r): return [min(a[0] for a in r), min(a[1] for a in r), max(a[2] for a in r), max(a[3] for a in r)]


def texts():
    """What the interface calls each of its English texts, in the language it is in: the scenes only know the English ones."""
    import marlim3_ui
    from marlim3_ui.core import i18n
    folder = Path(marlim3_ui.__file__).parent / "resources/i18n"
    en, now = (json.loads((folder / f"{lang}.json").read_text(encoding="utf-8")) for lang in ("en", i18n.language()))
    out = {}
    for k, text in en.items(): out.setdefault(text.replace("&", ""), set()).add(now[k].replace("&", ""))
    return out


def called(text): return texts().get(text, set()) | {text}


def button_of(text, root=None):
    found = [b for b in (root or w).findChildren(QAbstractButton)
             if b.isVisible() and b.text().replace("&", "").strip() in called(text)]
    if not found: raise LookupError(text)
    return found[0]


def cell(view, row, column, fx=.5):
    r = view.visualRect(view.model().index(row, column))
    p = view.viewport().mapToGlobal(QPoint(int(r.x() + r.width() * fx), r.center().y()))
    return p.x() * SCALE, p.y() * SCALE


def item(view, it, fx=None):
    r = view.visualItemRect(it)
    p = view.viewport().mapToGlobal(QPoint(int(r.x() + min(r.width(), view.viewport().width()) * (fx or .4)), r.center().y()))
    return p.x() * SCALE, p.y() * SCALE


def handle(slider, share):
    """The handle of a slider at ``share`` of its way."""
    g = 11
    return pt(slider, 0, .5, dx=g + (slider.width() - 2 * g) * share)


# ---- the mouse and the keyboard, as the window system sees them

def warp(x, y):
    xtest.fake_input(X11, X.MotionNotify, x=int(x), y=int(y)); X11.flush(); pos[:] = [x, y]


def press(down, b=1):
    xtest.fake_input(X11, X.ButtonPress if down else X.ButtonRelease, b); X11.flush()


def move(p, dur=None):
    x0, y0 = pos; x1, y1 = p
    dur = dur or min(1.0, .35 + ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5 / 2600); start = time.time()
    while (u := (time.time() - start) / dur) < 1:
        k = u * u * u * (u * (6 * u - 15) + 10); warp(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k); yield
    warp(x1, y1); yield


def click(p, dur=None, after=.5, n=1):
    yield from move(p, dur); yield from wait(.12); event("click", x=p[0], y=p[1])
    for _ in range(n): press(1); yield; press(0); yield
    yield from wait(after)


def drag(p, q, dur=2, b=1):
    yield from move(p); yield from wait(.15); event("click", x=p[0], y=p[1])
    press(1, b); yield from wait(.1); yield from move(q, dur); yield from wait(.1); press(0, b)


def wheel(p, notches, gap=.09):
    """Turns the wheel over ``p``: down when positive."""
    yield from move(p)
    for _ in range(abs(notches)): press(1, 5 if notches > 0 else 4); press(0, 5 if notches > 0 else 4); yield from wait(gap)


NAMES = {" ": "space", ".": "period", "-": "minus", ",": "comma", ":": "colon", "/": "slash", "+": "plus", "*": "asterisk", "%": "percent"}


def key(name, mods=()):
    codes = [X11.keysym_to_keycode(XK.string_to_keysym(m)) for m in (*mods, name)]
    for k in codes: xtest.fake_input(X11, X.KeyPress, k)
    for k in reversed(codes): xtest.fake_input(X11, X.KeyRelease, k)
    X11.flush(); yield


NAMES |= {"\u00e1": "aacute", "\u00e3": "atilde", "\u00e7": "ccedilla", "\u00e9": "eacute", "\u00ed": "iacute", "\u00f3": "oacute"}
for _code, _ch in zip(range(248, 256), "\u00e1\u00e3\u00e7\u00e9\u00ed\u00f3"):  # keys that this keyboard lacks, on spare ones
    X11.change_keyboard_mapping(_code, [[XK.string_to_keysym(NAMES[_ch]), XK.string_to_keysym(NAMES[_ch].capitalize())]])
X11.sync()


def typ(text, gap=.07):
    for ch in text:
        shift = ("Shift_L",) if ch.isupper() or ch in ":+*%" else ()
        yield from key(NAMES.get(ch, ch.lower() if ch.isalpha() else ch), shift); yield from wait(gap)


# ---- the recorder

_take = {}


def record(name, scene, fps=30):
    log.clear(); voice["until"] = 0.0; error = []; began = time.time()
    camera = subprocess.Popen(
        ["ffmpeg", "-y", "-nostdin", "-f", "x11grab", "-framerate", str(fps), "-video_size", "2560x1312", "-i", SCREEN, "-c:v",
         "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p", f"{WORK}/raw/{name}.mkv"],
        stderr=open(f"{WORK}/raw/{name}.log", "w"))

    def whole():
        yield from wait(1.2); event("start"); yield from scene; yield from said(.3); event("end"); yield from wait(.3)

    steps, timer = whole(), QTimer(); _take["timer"] = timer

    def tick():
        try: next(steps); return
        except StopIteration: pass
        except Exception: error.append(traceback.format_exc())
        timer.stop(); camera.send_signal(signal.SIGINT); camera.wait()
        json.dump(log, open(f"{WORK}/raw/{name}.json", "w"))
        open(f"{WORK}/raw/{name}.done", "w").write(error[0] if error else f"ok {time.time() - began:.1f} s")
    timer.setTimerType(Qt.TimerType.PreciseTimer); timer.timeout.connect(tick); timer.start(12)
