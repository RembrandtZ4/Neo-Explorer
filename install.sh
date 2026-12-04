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
    # Standard für Ordner – direkt in mimeapps.list (xdg-mime scheitert unter KDE, wenn „qtpaths“ fehlt)
    for f in "${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/mimeapps.list"; do
        for mime in inode/directory inode/mount-point; do
            kwriteconfig6 --file "$f" --group "Default Applications" --key "$mime" neoexplorer.desktop 2>/dev/null || true
            kwriteconfig6 --file "$f" --group "Added Associations" --key "$mime" "neoexplorer.desktop;org.kde.dolphin.desktop;" 2>/dev/null || true
        done
    done
    xdg-mime default neoexplorer.desktop inode/directory 2>/dev/null || true
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
    # „In Ordner anzeigen“ (Browser, Plasma …) läuft über D-Bus – eigener Eintrag hat Vorrang vor Dolphin
    mkdir -p "$(dirname "$FM1")"
    printf '[D-BUS Service]\nName=org.freedesktop.FileManager1\nExec=/usr/bin/neoexplorer --dbus\n' > "$FM1"
    pkill -x dolphin 2>/dev/null || true      # falls Dolphin die Schnittstelle gerade belegt
    echo "Neo Explorer ist jetzt der Standard-Dateimanager (auch für „In Ordner anzeigen“)."
    echo "Zurück zu Dolphin: ./install.sh --dolphin"
elif [[ "$1" == "--dolphin" ]]; then
    for f in "${XDG_CONFIG_HOME:-$HOME/.config}/mimeapps.list" "${XDG_DATA_HOME:-$HOME/.local/share}/applications/mimeapps.list"; do
        for mime in inode/directory inode/mount-point; do
            kwriteconfig6 --file "$f" --group "Default Applications" --key "$mime" org.kde.dolphin.desktop 2>/dev/null || true
        done
    done
    xdg-mime default org.kde.dolphin.desktop inode/directory 2>/dev/null || true
    kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
    rm -f "$FM1"
    echo "Dolphin ist wieder der Standard-Dateimanager."
fi
echo "Fertig – Neo Explorer findest du im Startmenü."
