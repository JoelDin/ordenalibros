#!/usr/bin/env bash
# Put dist/OrdenaLibros.app in a disk image: packaging/macos/make_dmg.sh OUTPUT.dmg
set -euo pipefail
cd "$(dirname "$0")/../.."
output=$1
mkdir -p "$(dirname "$output")"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
ditto dist/OrdenaLibros.app "$work/OrdenaLibros.app"  # keeps links and the signature intact
ln -s /Applications "$work/Applications"
codesign --verify --deep --strict "$work/OrdenaLibros.app"

# hdiutil sometimes fails with "Resource busy" on build servers; a later try works.
for attempt in 1 2 3 4 5; do
    hdiutil create -volname OrdenaLibros -srcfolder "$work" -fs HFS+ -format UDZO -ov "$output" && exit 0
    echo "hdiutil failed (attempt $attempt)"
    sleep 10
done
exit 1
