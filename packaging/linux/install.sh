#!/bin/sh
# Install OrdenaLibros for the current user, without root. Undo it with: ./install.sh --uninstall
set -eu
id=io.github.joeldin.ordenalibros
here=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
app=$data/ordenalibros-app
command=$HOME/.local/bin/ordenalibros

remove() {
    rm -rf "$app"
    rm -f "$command" "$data/applications/$id.desktop" "$data/icons/hicolor/256x256/apps/$id.png"
}

if [ "${1:-}" = "--uninstall" ]; then
    remove
    echo "OrdenaLibros was removed. Your books were not touched."
    exit 0
fi

if [ "$here" = "$app" ]; then
    echo "OrdenaLibros is already installed here." >&2
    exit 1
fi
remove
mkdir -p "$app" "$HOME/.local/bin" "$data/applications" "$data/icons/hicolor/256x256/apps"
cp -R "$here/." "$app/"
ln -s "$app/app/ordenalibros" "$command"
cp "$here/$id.png" "$data/icons/hicolor/256x256/apps/$id.png"
# The menu may not have ~/.local/bin in its PATH, so it gets the full path.
sed "s|^Exec=.*|Exec=\"$app/app/ordenalibros\"|" "$here/$id.desktop" > "$data/applications/$id.desktop"
update-desktop-database "$data/applications" 2>/dev/null || true
echo "Done. OrdenaLibros is in your applications menu."
echo "To remove it: $app/install.sh --uninstall"
