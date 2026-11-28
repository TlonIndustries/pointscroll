#!/bin/zsh
# Turn PointScroll on/off from anywhere (used by the voice shortcuts).   handsfree.sh on | off | toggle | status
#   on:  starts PointScroll if needed (in a Terminal window, because Terminal has camera permission) and switches scrolling on
#   off: stops PointScroll and releases the camera
DIR="$(cd "$(dirname "$0")" && pwd)"
URL=http://127.0.0.1:8795
running() { pgrep -f "pointscroll.py" >/dev/null; }
enable()  { curl -s -m 3 -X POST -H "Content-Type: application/json" -d "{\"on\": $1}" $URL/enabled >/dev/null; }
cmd=${1:-toggle}
[ "$cmd" = toggle ] && { running && cmd=off || cmd=on; }
case $cmd in
  on)  if running; then enable true; echo "scrolling on"; exit 0; fi
       osascript -e "tell application \"Terminal\" to do script \"'$DIR/pointscroll.sh'\"" >/dev/null
       echo "starting" ;;
  off) pkill -f pointscroll.py && osascript -e 'display notification "Camera released." with title "PointScroll off"'; echo off ;;
  status) running && curl -s -m 3 $URL/state | python3 -c "import json,sys;d=json.load(sys.stdin);print('running, scrolling', 'ON' if d['enabled'] else 'OFF')" 2>/dev/null || echo off ;;
esac
