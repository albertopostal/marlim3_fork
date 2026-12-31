# Sourced by the other scripts. Every folder can be set before calling them.
KIT=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
export KIT
export DEMO_LANG=${DEMO_LANG:-en}                            # en or pt: the voice, the words and the interface
DEMO_BASE=${DEMO_BASE:-/tmp/marlim3-demo}
export DEMO_WORK=${DEMO_WORK:-$DEMO_BASE/$DEMO_LANG}          # recordings, voice, films: apart for each language
export DEMO_REPO=${DEMO_REPO:-$DEMO_BASE/ui}                  # a checkout that has tools/marlim3_ui
export DEMO_ENGINE=${DEMO_ENGINE:-$DEMO_REPO/tools/marlim3/Marlim3}
export DEMO_HOME=${DEMO_HOME:-/home/demo}                     # the home folder that the films show
[ "$DEMO_LANG" = pt ] && models=Modelos || models=Models
export DEMO_MODELS=${DEMO_MODELS:-$DEMO_HOME/$models}
export DEMO_VENV=${DEMO_VENV:-$DEMO_REPO/tools/marlim3_ui/.venv}
export DEMO_TTS=${DEMO_TTS:-$DEMO_BASE/tts}                   # the voice model and its Python environment
UV="uvx uv@$(sed -n 's/^required-version *= *"[=~>]*\([0-9.]*\).*/\1/p' "$DEMO_REPO/tools/marlim3_ui/pyproject.toml" 2>/dev/null | head -1)"
[ "$UV" = "uvx uv@" ] && UV=uv
export UV_PYTHON=3.12 DISPLAY=${DEMO_DISPLAY:-:77}
APP_PY=$DEMO_VENV/bin/python
TTS_PY=$DEMO_TTS/venv/bin/python
app_env() {  # the environment of the app under recording: its own home, and no trace in the user's
  export HOME=$DEMO_HOME XDG_CONFIG_HOME=$DEMO_HOME/.config XDG_DATA_HOME=$DEMO_HOME/.local/share XDG_CACHE_HOME=$DEMO_HOME/.cache
  export QT_SCALE_FACTOR=1.5 QT_QPA_PLATFORM=xcb XCURSOR_SIZE=36 PYTHONDONTWRITEBYTECODE=1
  export PYTHONPATH=$DEMO_REPO/tools:$DEMO_TTS/pylib MARLIM3_UI_NO_SINGLE_INSTANCE=1 MARLIM3_UI_NO_ASSOCIATION=1
}
