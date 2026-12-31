#!/bin/zsh
set -eu
cd -- "${0:A:h}"
export PATH="$PWD/.venv/bin:$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
unset PYTHONPATH PYTHONHOME
exec python3 -B scripts/video_menu.py
