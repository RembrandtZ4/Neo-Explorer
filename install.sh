#!/usr/bin/env bash
# Neo Explorer installieren (als Paket, sauber wieder entfernbar mit: sudo pacman -R neo-explorer)
# Optional: ./install.sh --standard  → Neo Explorer als Standard-Dateimanager festlegen
set -e
cd "$(dirname "$0")"
sudo pacman -S --needed --noconfirm kio-fuse kde-cli-tools ffmpegthumbnailer poppler 2>/dev/null || true
makepkg -si --noconfirm -f
rm -rf pkg src neo-explorer-*.pkg.tar.*
if [[ "$1" == "--standard" ]]; then
    xdg-mime default neoexplorer.desktop inode/directory
    echo "Neo Explorer ist jetzt der Standard-Dateimanager für Ordner."
    echo "Zurück zu Dolphin: xdg-mime default org.kde.dolphin.desktop inode/directory"
fi
echo "Fertig – Neo Explorer findest du im Startmenü."
