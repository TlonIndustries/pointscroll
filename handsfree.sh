#!/bin/zsh
# Turn PointScroll on/off from anywhere (used by the voice shortcuts).   handsfree.sh on | off | toggle | status
# "on" opens a Terminal window, because Terminal is the app that has camera permission.
DIR="$(cd "$(dirname "$0")" && pwd)"
running() { pgrep -f "pointscroll.py" >/dev/null; }
cmd=${1:-toggle}
[ "$cmd" = toggle ] && { running && cmd=off || cmd=on; }
case $cmd in
  on)  running && { echo "already on"; exit 0; }
       osascript -e "tell application \"Terminal\" to do script \"'$DIR/pointscroll.sh'\"" >/dev/null
       osascript -e 'display notification "Point to scroll. Open hand 4 s = on/off." with title "PointScroll on"' ;;
  off) pkill -f pointscroll.py && osascript -e 'display notification "Camera released." with title "PointScroll off"'; echo off ;;
  status) running && echo on || echo off ;;
esac
