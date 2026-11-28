#!/bin/zsh
# Start PointScroll. Run it from Terminal (Terminal needs Camera and Accessibility permission). Ctrl+C stops it.
cd "$(dirname "$0")" && exec venv/bin/python pointscroll.py "$@"
