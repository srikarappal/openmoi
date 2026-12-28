#!/bin/sh
# Stills of the film at the seconds given, on one sheet, for looking at.  sh promo/look.sh NAME COLUMNS SECOND...
cd "$(dirname "$0")/.."
FF=$(command -v ffmpeg || echo /opt/homebrew/bin/ffmpeg)
NAME=$1; COLUMNS=$2; shift 2
OUT=recordings/promo/work/$NAME
rm -rf "$OUT"; mkdir -p "$OUT"
FRAMES=$(python3 -c "import sys; print(','.join(str(round(float(s) * 60)) for s in sys.argv[1:]))" "$@")
MOI_FFMPEG=$FF shell/node_modules/.bin/electron promo/render.js --page=film.html --fps=60 --scale=${SCALE:-0.5} --frames=$FRAMES --stills="$OUT" 2>&1 | grep -v "^$" | tail -3
"$FF" -loglevel error -y -pattern_type glob -i "$OUT/f*.jpg" -vf "tile=${COLUMNS}x$(( ($# + COLUMNS - 1) / COLUMNS )):padding=4:color=0x333333" -frames:v 1 -q:v 3 "$OUT.jpg" && echo "$OUT.jpg"
