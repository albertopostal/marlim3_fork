#!/bin/bash
# do.sh [shot.png [delay]] < code.py : runs Python in the interface thread of the app (`w` is its window), then a picture
. "$(dirname "$0")/env.sh"; cd "$DEMO_WORK" || exit 1
rm -f out.txt; cat > cmd.tmp; mv cmd.tmp cmd.py
for _ in $(seq 300); do [ -f out.txt ] && break; sleep .1; done; cat out.txt
[ -n "$1" ] && { sleep "${2:-1}"; ffmpeg -loglevel error -y -f x11grab -video_size 2560x1312 -i "$DISPLAY" -frames:v 1 "$1"; }
true
