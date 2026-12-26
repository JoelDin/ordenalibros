#!/usr/bin/env bash
# Create src/ordenalibros/assets/icon.icns from icon.png, if it is missing.
set -euo pipefail
cd "$(dirname "$0")/../.."
assets=src/ordenalibros/assets
[ -f "$assets/icon.icns" ] && exit 0

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
set_dir="$work/icon.iconset"
mkdir "$set_dir"
for size in 16 32 128 256 512; do
    sips -z $size $size "$assets/icon.png" --out "$set_dir/icon_${size}x${size}.png" >/dev/null
    sips -z $((size * 2)) $((size * 2)) "$assets/icon.png" --out "$set_dir/icon_${size}x${size}@2x.png" >/dev/null
done
iconutil -c icns "$set_dir" -o "$assets/icon.icns"
