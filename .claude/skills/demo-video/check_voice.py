"""check_voice.py [id...] : what a speech recogniser hears in the voice, beside the script: clipped or misread lines show.

Whisper base.en, from the releases of github.com/k2-fsa/sherpa-onnx (setup.sh downloads it)."""
import json
import os
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import sherpa_onnx
import soundfile as sf

VOICE, MODEL = Path(os.environ["DEMO_WORK"]) / "voice", Path(os.environ["DEMO_TTS"]) / "sherpa-onnx-whisper-base.en"
ear = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=str(MODEL / "base.en-encoder.int8.onnx"),
                                                 decoder=str(MODEL / "base.en-decoder.int8.onnx"),
                                                 tokens=str(MODEL / "base.en-tokens.txt"), num_threads=4)


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


for key, line in json.loads((VOICE / "lines.json").read_text()).items():
    if sys.argv[1:] and key not in sys.argv[1:]:
        continue
    sound, rate = sf.read(VOICE / f"{key}.wav", dtype="float32")
    stream = ear.create_stream()
    stream.accept_waveform(rate, np.concatenate([sound, np.zeros(rate, "float32")]))  # an abrupt end is heard as noise
    ear.decode_stream(stream)
    alike = SequenceMatcher(None, words(line["text"]), words(stream.result.text)).ratio()
    print(f"{alike:.2f} {key:9} {stream.result.text.strip()}", flush=True)
