#!/bin/zsh
# PointScroll installer (macOS). Safe to re-run.
set -e
cd "$(dirname "$0")"
command -v brew >/dev/null || { echo "Needs Homebrew: https://brew.sh"; exit 1; }
command -v ffmpeg >/dev/null || brew install ffmpeg
command -v python3 >/dev/null || brew install python
[ -d venv ] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
venv/bin/pip install -q -r requirements.txt
[ -f hand_landmarker.task ] || curl -fL -o hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task
chmod +x pointscroll.sh handsfree.sh
echo
echo "Installed. Next:"
echo "  1. ./pointscroll.sh            (macOS will ask to let Terminal use the camera and control your computer: allow both)"
echo "  2. open http://127.0.0.1:8795  and follow the setup guide"
echo "  Optional voice control: venv/bin/python make_shortcuts.py"
