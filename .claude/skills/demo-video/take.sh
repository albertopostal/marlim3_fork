#!/bin/bash
# take.sh scene [fps] [limit in s] : records the scene sc_<scene> of scenes.py into raw/<scene>.mkv, with its log.
# When there is a before_<scene>, it prepares the app first, and what it runs is waited for.
. "$(dirname "$0")/env.sh"; cd "$DEMO_WORK" || exit 1
rm -f "raw/$1.done"
grep -q "^def before_$1()" "$KIT/scenes.py" && { echo "load(); before_$1()" | "$KIT/do.sh"; sleep .7
    until echo 'print("idle" if tab() is None or job() is None or ended() else "busy")' | "$KIT/do.sh" | grep -q idle; do sleep 1; done; }
echo "load(); record('$1', sc_$1(), fps=${2:-30})" | "$KIT/do.sh"
for _ in $(seq $((${3:-100}*5))); do [ -f "raw/$1.done" ] && break; sleep .2; done
echo "$1: $(cat "raw/$1.done" 2>/dev/null || echo 'still recording')"
grep -q '^ok' "raw/$1.done" 2>/dev/null
