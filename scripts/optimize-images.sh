#!/usr/bin/env bash
# Turn 712x96 banners into homepage card images: dord.png becomes assets/thumb-dord.webp.
#
#   scripts/optimize-images.sh dord.png [more.png ...]
#
# Needs cwebp (brew install webp). Lossless, so dithering stays crisp.
# Blog article images come from scripts/publish.py instead.
set -euo pipefail

assets="$(cd "$(dirname "$0")/.." && pwd)/assets"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

fail() { echo "Nothing was changed. $1" >&2; exit 1; }

command -v cwebp >/dev/null || fail "cwebp is missing: brew install webp"
[ $# -gt 0 ] || fail "Usage: scripts/optimize-images.sh banner.png [more.png ...]"

# Convert everything before writing anything, so a failure leaves the site as it was.
for file in "$@"; do
  name="$(basename "${file%.*}")"
  name="thumb-${name#thumb-}.webp"
  log="$(cwebp -lossless -z 9 -metadata icc "$file" -o "$tmp/$name" 2>&1)" || fail "$file: $log"
  size="$(sed -n 's/^Dimension: \([0-9]*\) x \([0-9]*\).*/\1x\2/p' <<<"$log")"
  [ "$size" = 712x96 ] || fail "$file is $size. Export it at exactly 712x96: resizing here would blur the dithering."
done

for file in "$tmp"/*.webp; do
  cp "$file" "$assets/"
  echo "assets/$(basename "$file") ($(($(wc -c <"$file") / 1024)) KB)"
done
