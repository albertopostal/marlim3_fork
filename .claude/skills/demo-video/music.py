"""The music: written here, so nobody else has rights over it. ``track(seconds)`` gives stereo sound at RATE.

Calm and electronic, 96 beats a minute, in D: soft chords, plucked notes with an echo, a round bass and a light beat that
comes and goes. The same seconds always give the same music."""
import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

RATE, BEAT = 48000, 60 / 96
BAR = 4 * BEAT
# D add9 | B minor 7 | G maj7 | A sus: MIDI notes, the bass first
CHORDS = [(38, (57, 62, 64, 66, 69)), (35, (57, 59, 62, 66, 69)), (31, (55, 59, 62, 66, 69)), (33, (57, 59, 62, 64, 69))]
PATTERN = (0, 2, 4, 3, 1, 3, 2, 4)


def hertz(note):
    return 440 * 2 ** ((note - 69) / 12)


def low(x, cut, order=2):
    return sosfilt(butter(order, cut, fs=RATE, output="sos"), x)


def saw(f, n, phase):
    """A soft sawtooth: its first harmonics only."""
    t = np.arange(n) / RATE
    return sum(np.sin(2 * np.pi * f * k * t + phase * k) / k ** 1.5 for k in range(1, 8))


def pad(notes, n, rng):
    env = np.minimum(1, np.minimum(np.arange(n) / (.9 * RATE), (n - np.arange(n)) / (1.2 * RATE)))
    sides = []
    for side in (-1, 1):
        x = sum(saw(hertz(m) * 2 ** (side * d / 1200), n, rng.uniform(0, 6)) for m in notes for d in (3, 8))
        sides.append(low(x, 1900) * env / 14)
    return np.stack(sides)


def pluck(note, n):
    t = np.arange(n) / RATE
    f = hertz(note)
    return (np.sin(2 * np.pi * f * t) + .4 * np.sin(4 * np.pi * f * t) * np.exp(-t * 7) + .15 * np.sin(8 * np.pi * f * t) * np.exp(-t * 14)) * np.exp(-t * 5.5) * np.minimum(1, t / .004)


def bass(note, n):
    t = np.arange(n) / RATE
    f = hertz(note)
    env = np.minimum(1, t / .02) * np.exp(-t * 1.1) * np.minimum(1, (n / RATE - t) / .05)
    return (np.sin(2 * np.pi * f * t) + .3 * np.sin(4 * np.pi * f * t) + .12 * np.sin(6 * np.pi * f * t)) * env


def kick():
    t = np.arange(int(.32 * RATE)) / RATE
    return np.sin(2 * np.pi * (46 * t + 5 * (1 - np.exp(-t * 32)))) * np.exp(-t * 13) * np.minimum(1, t / .002)


def add(out, x, at, gain=1.0, pan=0.0):
    i = int(at * RATE)
    n = min(x.shape[-1], out.shape[1] - i)
    if n > 0:
        x = np.stack([x * (1 - max(0, pan)), x * (1 + min(0, pan))]) if x.ndim == 1 else x
        out[:, i:i + n] += gain * x[:, :n]


def track(seconds):
    rng = np.random.default_rng(3)
    size = int((seconds + 1) * RATE)
    pads, notes, lows, beat = (np.zeros((2, size)) for _ in range(4))
    bars = int(np.ceil(seconds / BAR))
    long = bars > 40
    hat_noise = rng.standard_normal(int(.06 * RATE))
    hat = (hat_noise - low(hat_noise, 7000)) * np.exp(-np.arange(len(hat_noise)) / RATE * 70)
    thump = kick()
    for b in range(bars):
        root, chord = CHORDS[b % 4]
        last = b >= bars - 2
        if last:
            root, chord = CHORDS[0]
        at = b * BAR
        section = (b // 8) % 6  # a long film breathes: the beat rests in one section out of three
        busy = (b >= (4 if long else 2)) and not last
        driven = busy and b >= (8 if long else 4) and not (long and section in (3,)) and not last
        add(pads, pad(chord, int((BAR + .9) * RATE), rng), at)
        if busy:
            up = 12 if (b // 4) % 2 else 0
            for k in range(8):
                if long and k % 2 and section in (3,):
                    continue
                add(notes, pluck(chord[PATTERN[k]] + up, int(1.1 * RATE)), at + k * BEAT / 2, .40 if k % 4 else .55, .5 * (-1) ** k)
        if driven or last:
            add(lows, bass(root, int((BAR if last else 1.5 * BEAT) * RATE)), at, .38)
            if not last:
                add(lows, bass(root, int(BEAT * RATE)), at + 1.5 * BEAT, .27)
                add(lows, bass(root + 12, int(BEAT * RATE)), at + 3 * BEAT, .22)
        if driven:
            for k in range(4):
                add(beat, thump, at + k * BEAT, .40 if k % 2 == 0 else .28)
                add(beat, hat, at + (k + .5) * BEAT, .10, .3)
    echo = np.zeros_like(notes)
    step = int(.75 * BEAT * RATE)
    for k in range(1, 5):
        echo[:, k * step:] += .42 ** k * notes[::(-1) ** k, :-k * step]
    room = rng.standard_normal((2, int(2.2 * RATE))) * np.exp(-np.arange(int(2.2 * RATE)) / RATE * 3.2)
    wet = pads * .5 + notes + echo
    hall = np.stack([low(fftconvolve(wet[c], room[c])[:size], 4500) for c in range(2)]) / 55
    out = pads + .8 * notes + .6 * echo + .5 * hall + lows + beat
    out = out[:, :int(seconds * RATE)]
    n = out.shape[1]
    fade = np.minimum(1, np.minimum(np.arange(n) / (.6 * RATE), (n - np.arange(n)) / (3.0 * RATE)))
    out = np.tanh(out * fade / np.percentile(np.abs(out), 99.9) * .9)
    return out


if __name__ == "__main__":
    import sys
    import soundfile as sf
    sf.write(sys.argv[2], track(float(sys.argv[1])).T, RATE)
