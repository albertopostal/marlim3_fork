#!/bin/bash
# setup.sh [git ref] : everything the films need, once per machine. Default ref: origin/desktop-ui-pyside6.
# Skips what is already there. Set DEMO_ENGINE to an engine already built to save its build.
set -e
. "$(dirname "$0")/env.sh"; REF=${1:-origin/desktop-ui-pyside6}
mkdir -p "$DEMO_WORK"/{raw,cut,voice} "$DEMO_TTS"
need=""; for p in xvfb openbox ffmpeg fonts-inter imagemagick libxcb-cursor0 libxcb-xinerama0 libxcb-icccm4 libxcb-keysyms1 \
  libxcb-shape0 libxkbcommon-x11-0 libegl1 libgl1 libgl1-mesa-dri; do dpkg -s $p >/dev/null 2>&1 || need="$need $p"; done
[ -n "$need" ] && { apt-get update -qq; apt-get install -y -qq $need; }
[ -d "$DEMO_REPO" ] || git -C "$KIT" worktree add --detach "$DEMO_REPO" "$REF"
. "$KIT/env.sh"
[ -x "$APP_PY" ] || (cd "$DEMO_REPO/tools/marlim3_ui" && $UV sync --locked)
[ -d "$DEMO_TTS/pylib/Xlib" ] || $UV pip install -q --target "$DEMO_TTS/pylib" python-xlib
if [ ! -x "$DEMO_ENGINE" ]; then
  dpkg -s gfortran >/dev/null 2>&1 || apt-get install -y -qq gfortran
  (cd "$DEMO_REPO" && cmake --preset gcc-release && cmake --build --preset gcc-release -j"$(nproc)")
fi
# the voice: Kokoro (Apache 2.0), from the releases of github.com/thewh1teagle/kokoro-onnx
B=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
[ -s "$DEMO_TTS/kokoro.onnx" ] || curl -fsSL -o "$DEMO_TTS/kokoro.onnx" $B/kokoro-v1.0.onnx
[ -s "$DEMO_TTS/voices.bin" ] || curl -fsSL -o "$DEMO_TTS/voices.bin" $B/voices-v1.0.bin
[ -x "$TTS_PY" ] || { $UV venv -q "$DEMO_TTS/venv"; VIRTUAL_ENV=$DEMO_TTS/venv $UV pip install -q kokoro-onnx soundfile scipy sherpa-onnx opencv-python-headless pillow; }
[ "$DEMO_LANG" = en ] && ear=base.en || ear=small  # the small one hears every language
[ -d "$DEMO_TTS/sherpa-onnx-whisper-$ear" ] || curl -fsSL \
  https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-$ear.tar.bz2 | tar -xj -C "$DEMO_TTS"
"$TTS_PY" "$KIT/models.py"
echo "ready: $DEMO_WORK"
