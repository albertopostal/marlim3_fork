#!/bin/bash
# stage.sh up|down : the screen (Xvfb and a window manager) that is recorded
. "$(dirname "$0")/env.sh"; cd "$DEMO_WORK" || exit 1
stop() { for f in app wm screen; do [ -f $f.pid ] && kill "$(cat $f.pid)" 2>/dev/null; rm -f $f.pid; done; }
case $1 in
down) stop ;;
up) stop; sleep .5
  (setsid Xvfb "$DISPLAY" -screen 0 2560x1440x24 +extension GLX +render -noreset >/dev/null 2>&1 & echo $! > screen.pid); sleep 1.5
  (setsid openbox --config-file "$KIT/openbox.xml" >/dev/null 2>&1 & echo $! > wm.pid); sleep .7 ;;
*) echo "stage.sh up|down"; exit 2 ;;
esac
