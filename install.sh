#!/bin/sh
# Install or update OrdenaLibros on macOS or Linux, for the current user and without root:
#   curl -fsSL https://raw.githubusercontent.com/JoelDin/ordenalibros/main/install.sh | sh
# Downloads the latest release, checks its SHA-256 and installs it. It changes no security setting.
set -eu

release=https://github.com/JoelDin/ordenalibros/releases/latest/download

fail() {
    echo "$1" >&2
    exit 1
}

download() { # NAME: leaves it in $work, checked
    echo "Downloading OrdenaLibros..."
    curl -fL --retry 3 --progress-bar -o "$work/$1" "$release/$1"
    curl -fsSL --retry 3 -o "$work/SHA256SUMS" "$release/SHA256SUMS"
    expected=$(awk -v name="$1" '{ sub(/^\*/, "", $2) } $2 == name { print $1 }' "$work/SHA256SUMS")
    if command -v sha256sum >/dev/null; then
        actual=$(sha256sum "$work/$1")
    else
        actual=$(shasum -a 256 "$work/$1")
    fi
    if [ -z "$expected" ] || [ "${actual%% *}" != "$expected" ]; then
        fail "The download is damaged or was altered, so nothing was installed. Please try again."
    fi
}

install_macos() {
    [ "$(sw_vers -productVersion | cut -d. -f1)" -ge 14 ] || fail "OrdenaLibros needs macOS 14 or newer."
    if pgrep -x OrdenaLibros >/dev/null; then
        fail "OrdenaLibros is open. Close it and run this again."
    fi
    # Asked this way because uname says x86_64 in a terminal that runs under Rosetta.
    if [ "$(sysctl -n hw.optional.arm64 2>/dev/null || echo 0)" = 1 ]; then
        image=OrdenaLibros-macOS-AppleSilicon.dmg
    else
        image=OrdenaLibros-macOS-Intel.dmg
    fi
    download "$image"
    apps=/Applications
    if [ ! -w "$apps" ]; then # not an administrator
        apps=$HOME/Applications
        mkdir -p "$apps"
    fi
    echo "Installing in $apps..."
    mkdir "$work/disk"
    hdiutil attach -quiet -nobrowse -readonly -mountpoint "$work/disk" "$work/$image"
    # The old version is only removed once the new one is complete.
    new=$apps/.OrdenaLibros-new.app
    rm -rf "$new"
    ditto "$work/disk/OrdenaLibros.app" "$new"
    codesign --verify --deep --strict "$new"
    rm -rf "$apps/OrdenaLibros.app"
    mv "$new" "$apps/OrdenaLibros.app"
    open "$apps/OrdenaLibros.app"
    echo "Done. OrdenaLibros is in your Applications folder."
}

install_linux() {
    [ "$(uname -m)" = x86_64 ] || fail "There is only a Linux version for x86-64. Use pipx instead, see the README."
    download OrdenaLibros-Linux-x86_64.tar.gz
    mkdir "$work/files"
    tar -xzf "$work/OrdenaLibros-Linux-x86_64.tar.gz" -C "$work/files"
    "$work"/files/*/install.sh
}

clean() {
    if [ -d "$work/disk" ]; then
        hdiutil detach -quiet "$work/disk" || hdiutil detach -quiet -force "$work/disk" || true
    fi
    rm -rf "$work"
}

# In a function, so that a script cut short while downloading does nothing.
main() {
    work=$(mktemp -d)
    trap clean EXIT
    trap 'exit 1' HUP INT TERM
    case $(uname -s) in
        Darwin) install_macos ;;
        Linux) install_linux ;;
        *) fail "This script is for macOS and Linux. On Windows use install.ps1." ;;
    esac
}

main
