#!/bin/bash
# Screenshot a sports page with headless Chrome and slice it into readable 1400px chunks.
# usage: shot.sh <page-name> [width] [light|dark] [out-dir]
#   e.g. shot.sh plan 390 light /tmp/shots   → /tmp/shots/plan_390_light_0.png, _1.png, …
# Also prints any console errors from the page.
set -euo pipefail
PAGE=${1:?page name, e.g. insights}
W=${2:-1200}
SCHEME=${3:-light}
OUT=${4:-${TMPDIR:-/tmp}/sports-shots}
ENGINE="$(cd "$(dirname "$0")/../../.." && pwd)"
# the project folder: SPORTS_ROOT, else the engine's folder, or its parent when the engine sits inside a project (config.py)
if [ -n "${SPORTS_ROOT:-}" ]; then ROOT="$SPORTS_ROOT"
elif [ ! -f "$ENGINE/config.json" ] && [ -f "$ENGINE/../config.json" ]; then ROOT="$(cd "$ENGINE/.." && pwd)"
else ROOT="$ENGINE"; fi
mkdir -p "$OUT"
TAG="${PAGE}_${W}_${SCHEME}"
EXTRA=""
[ "$SCHEME" = dark ] && EXTRA="--force-dark-mode --blink-settings=preferredColorScheme=0"
URL="file://$ROOT/$PAGE.html"
WIN=$W
if [ "$W" -lt 500 ]; then
  # headless Chrome won't open a window narrower than 500 px (it lays out at 500 and crops), so load the page in a W-wide iframe
  printf '<!doctype html><body style="margin:0"><iframe src="%s" style="border:0;display:block;width:%spx;height:9000px"></iframe>' "$URL" "$W" > "$OUT/$TAG.wrap.html"
  URL="file://$OUT/$TAG.wrap.html"; WIN=500
fi

# shellcheck disable=SC2086
timeout 90 google-chrome --headless=new --disable-gpu --hide-scrollbars $EXTRA --window-size="$WIN",9000 \
  --virtual-time-budget=4000 --screenshot="$OUT/$TAG.png" "$URL" >/dev/null 2>&1
timeout 60 google-chrome --headless=new --disable-gpu --enable-logging=stderr --v=0 --virtual-time-budget=3000 \
  --dump-dom "file://$ROOT/$PAGE.html" 2>&1 >/dev/null | grep -i "uncaught\|console.*error" || true

python3 - "$OUT" "$TAG" "$W" <<'PY'
import sys
from PIL import Image
out, tag, width = sys.argv[1:]
im = Image.open(f"{out}/{tag}.png"); im = im.crop((0, 0, min(int(width), im.size[0]), im.size[1])); w, h = im.size
px = im.convert("L"); bg = px.getpixel((w - 3, h - 3)); bottom = h
for y in range(h - 1, 0, -10):
    if any(abs(px.getpixel((x, y)) - bg) > 12 for x in range(0, w, 20)):
        bottom = y + 30; break
n = 0
for y in range(0, bottom, 1400):
    im.crop((0, y, w, min(y + 1400, bottom))).save(f"{out}/{tag}_{n}.png"); n += 1
print(f"{out}/{tag}_0..{n - 1}.png  (page height {bottom}px{', may be cut at 9000' if bottom >= 8990 else ''})")
PY
