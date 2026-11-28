#!/usr/bin/env bash
# Install MasterCut.desktop (with this checkout's absolute paths) and the icon for the current user.
set -euo pipefail
root="$(dirname "$(readlink -f "$0")")"
apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
icons="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"

mkdir -p "$apps" "$icons"
cp "$root/src/UI/Resources/Icons/MasterCut.svg" "$icons/MasterCut.svg"
sed -e "s|@ROOT@|$root|g" -e "s|^Icon=.*|Icon=MasterCut|" "$root/MasterCut.desktop" > "$apps/MasterCut.desktop"
chmod +x "$apps/MasterCut.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" || true
echo "Installed $apps/MasterCut.desktop"
