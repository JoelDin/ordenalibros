#!/usr/bin/env bash
# Pack dist/OrdenaLibros as an AppImage and as a .tar.gz, both in dist/release.
set -euo pipefail
cd "$(dirname "$0")/../.."
id=io.github.joeldin.ordenalibros
linux=packaging/linux
work=build/linux
out=$PWD/dist/release
rm -rf "$work"
mkdir -p "$work" "$out"

# The icon theme folder needs exactly this size; Qt is already here, so no image tool is required.
QT_QPA_PLATFORM=offscreen python - "$work/$id.png" <<'PY'
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

image = QImage("src/ordenalibros/assets/icon.png")
smooth = Qt.TransformationMode.SmoothTransformation
assert image.scaled(256, 256, Qt.AspectRatioMode.KeepAspectRatio, smooth).save(sys.argv[1])
PY

# --- .tar.gz
folder=$work/OrdenaLibros
mkdir "$folder"
cp -R dist/OrdenaLibros "$folder/app"
cp "$linux/$id.desktop" "$linux/install.sh" "$work/$id.png" LICENSE "$folder/"
chmod +x "$folder/install.sh"
tar -C "$work" --owner=0 --group=0 -czf "$out/OrdenaLibros-Linux-x86_64.tar.gz" OrdenaLibros

# --- AppImage
appdir=$work/AppDir
mkdir -p "$appdir/usr/bin" "$appdir/usr/lib" "$appdir/usr/share/"{applications,metainfo,icons/hicolor/256x256/apps}
cp -R dist/OrdenaLibros "$appdir/usr/lib/ordenalibros"
ln -s ../lib/ordenalibros/ordenalibros "$appdir/usr/bin/ordenalibros"
ln -s usr/bin/ordenalibros "$appdir/AppRun"
cp "$linux/$id.desktop" "$appdir/usr/share/applications/"
cp "$linux/$id.metainfo.xml" "$appdir/usr/share/metainfo/$id.appdata.xml"
cp "$work/$id.png" "$appdir/usr/share/icons/hicolor/256x256/apps/"
cp "$work/$id.png" "$appdir/"
ln -s "$id.png" "$appdir/.DirIcon"
ln -s "usr/share/applications/$id.desktop" "$appdir/$id.desktop"

# Fixed versions, checked, because what they produce is what people run.
fetch() {
    curl --fail --silent --show-error --location --retry 3 -o "$2" "$1"
    echo "$3  $2" | sha256sum --check
}
github=https://github.com/AppImage
fetch "$github/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage" "$work/appimagetool" \
    ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
fetch "$github/type2-runtime/releases/download/20251108/runtime-x86_64" "$work/runtime" \
    2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
chmod +x "$work/appimagetool"
# Build servers have no FUSE, so the tool unpacks itself instead of mounting itself.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$work/appimagetool" --runtime-file "$work/runtime" "$appdir" \
    "$out/OrdenaLibros-Linux-x86_64.AppImage"
