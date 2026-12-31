"""voice.py : says the lines of script.py that changed, into DEMO_WORK/voice, and writes how long each one lasts."""
import hashlib
import json
import os
import re
from pathlib import Path

import numpy as np
import soundfile as sf

import script

OUT = Path(os.environ["DEMO_WORK"]) / "voice"
TTS = Path(os.environ["DEMO_TTS"])
OUT.mkdir(parents=True, exist_ok=True)
index = OUT / "lines.json"
old = json.loads(index.read_text()) if index.exists() else {}
new, engine = {}, None
written = re.compile(r"\b(" + "|".join(map(re.escape, script.SOUNDS)) + r")\b")
for key, text in script.VOICE.items():
    spoken = written.sub(lambda m: script.SOUNDS[m[0]], text)
    mark = hashlib.sha1(f"{script.VOICE_NAME} {script.SPEED} {spoken}".encode()).hexdigest()
    if old.get(key, {}).get("mark") != mark or not (OUT / f"{key}.wav").exists():
        if engine is None:
            from kokoro_onnx import Kokoro
            engine = Kokoro(str(TTS / "kokoro.onnx"), str(TTS / "voices.bin"))
        sound, rate = engine.create(spoken, voice=script.VOICE_NAME, speed=script.SPEED, lang=script.VOICE_LANG)
        loud = np.flatnonzero(np.abs(sound) > 0.01)  # without the silence at its ends
        sound = sound[max(0, loud[0] - rate // 50):loud[-1] + rate // 8]
        sf.write(OUT / f"{key}.wav", sound, rate)
        new[key] = {"mark": mark, "seconds": round(len(sound) / rate, 3), "text": text}
        index.write_text(json.dumps({**old, **new}, indent=1))  # stopped half way, it goes on from here
    else:
        new[key] = {**old[key], "text": text}
index.write_text(json.dumps(new, indent=1))
for name, chosen in (("long", [k for k in new if not k.startswith("s-")]), ("short", [k for k in new if k.startswith("s-")])):
    print(name, f"{sum(new[k]['seconds'] for k in chosen):.1f} s of voice,", sum(len(new[k]["text"].split()) for k in chosen), "words")
