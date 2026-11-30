#!/usr/bin/env bash
# Neo Explorer installieren (als Paket, sauber wieder entfernbar mit: sudo pacman -R neo-explorer)
# Optional: ./install.sh --standard  → Neo Explorer als Standard-Dateimanager festlegen
set -e
cd "$(dirname "$0")"
sudo pacman -S --needed --noconfirm kio-fuse kde-cli-tools ffmpegthumbnailer poppler 7zip 2>/dev/null || true
makepkg -si --noconfirm -f
rm -rf pkg src neo-explorer-*.pkg.tar.*
FM1="${XDG_DATA_HOME:-$HOME/.local/share}/dbus-1/services/org.freedesktop.FileManager1.service"
if [[ "$1" == "--standard" ]]; then
    xdg-mime default neoexplorer.desktop inode/directory
    # „In Ordner anzeigen“ (Browser, Plasma …) läuft über D-Bus – eigener Eintrag hat Vorrang vor Dolphin
    mkdir -p "$(dirname "$FM1")"
    printf '[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/usr/bin/neoexplorer --dbus\n' > "$FM1"
    pkill -x dolphin 2>/dev/null || true      # falls Dolphin die Schnittstelle gerade belegt
    echo "Neo Explorer ist jetzt der Standard-Dateimanager (auch für „In Ordner anzeigen“)."
    echo "Zurück zu Dolphin: ./install.sh --dolphin"
elif [[ "$1" == "--dolphin" ]]; then
    xdg-mime default org.kde.dolphin.desktop inode/directory
    rm -f "$FM1"
    echo "Dolphin ist wieder der Standard-Dateimanager."
fi
echo "Fertig – Neo Explorer findest du im Startmenü."
