#!/bin/sh
# Copy the app (with the data built by tools/build_data.py) onto a Tufty 2350 in disk mode.
# Usage: tools/install.sh [/Volumes/TUFTY]
set -e
VOL="${1:-/Volumes/TUFTY}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DEST="$VOL/apps/national_curriculum"

if [ ! -f "$ROOT/app/national_curriculum/data/index.json" ]; then
  echo "No curriculum data in app/national_curriculum/data/. The data isn't included in the repository," >&2
  echo "so build it first: python3 tools/build_data.py" >&2
  exit 1
fi
if [ ! -d "$VOL/apps" ]; then
  echo "Can't find $VOL/apps. Tap RESET twice to put the Tufty in disk mode, or pass the drive path." >&2
  exit 1
fi

mkdir -p "$DEST"
rsync -rt --delete --exclude '__pycache__' --exclude '._*' --exclude '.DS_Store' \
  "$ROOT/app/national_curriculum/" "$DEST/"
command -v dot_clean >/dev/null && dot_clean -m "$DEST" || true
sync
echo "Installed to $DEST ($(du -sh "$DEST" | cut -f1)). Eject the drive, then open National Curriculum from the menu."
