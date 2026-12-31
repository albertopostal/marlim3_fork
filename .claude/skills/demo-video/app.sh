#!/bin/bash
# app.sh [theme] : a fresh app on the screen, with clean settings and library, the engine set and some recent models
. "$(dirname "$0")/env.sh"; cd "$DEMO_WORK" || exit 1
[ -f app.pid ] && kill "$(cat app.pid)" 2>/dev/null; sleep .7
[ "$DEMO_LANG" = pt ] && lang=pt-BR || lang=en
rm -rf "$DEMO_HOME/.config" "$DEMO_HOME/.local" "$DEMO_HOME/Documents" cmd.py out.txt
(app_env; setsid "$APP_PY" "$KIT/remote.py" --lang "$lang" --theme "${1:-dark}" > app.log 2>&1 &)
echo "exec(open('$KIT/begin.py').read(), globals())" | "$KIT/do.sh" "$DEMO_WORK/begin.png" 1.5
