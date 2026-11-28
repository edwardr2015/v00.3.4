#!/bin/bash
# Stream Reader: reads the numbers off trading-bot stream videos into spreadsheets.
# Separate tool - it does not touch BTC Prophet or any of its data.
set -e
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null; then echo "Install Python 3 from https://www.python.org/downloads/macos/ and try again."; read -r; exit 1; fi
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if ! .venv/bin/python -c "import yt_dlp, imageio_ffmpeg, PIL, numpy" >/dev/null 2>&1; then
  echo "First run: installing the tools (needs internet, a few minutes)..."
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt
fi
if [ -z "$(grep -v '^[[:space:]]*#' links.txt 2>/dev/null | tr -d '[:space:]')" ]; then
  echo "links.txt is empty. Open links.txt, paste one YouTube link per line, save, and run this again."
  open -e links.txt 2>/dev/null || true
  read -r; exit 0
fi
if command -v caffeinate >/dev/null 2>&1; then caffeinate -ims -w $$ & fi   # keep the Mac awake while reading
.venv/bin/python watch.py links.txt
echo "Finished. Results are in Downloads/Stream Reader Results. Press Enter to close."
open "$HOME/Downloads/Stream Reader Results" 2>/dev/null || true
read -r
