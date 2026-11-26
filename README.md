# Neo Explorer

A file manager for KDE Plasma that looks and works like the Windows 11 File Explorer – in the dark silver Neo11 look (matching [Neo11Menu](https://github.com/RembrandtZ4/Neo11Menu) and [Neo11-Icons](https://github.com/RembrandtZ4/Neo11-Icons)).

Written in Python with PySide6 (Qt 6), German interface.

## Features (1.0)

- Windows 11 layout: back/forward/up, clickable address bar (click empty space to type a path), search box, command bar (New, Cut, Copy, Paste, Rename, Delete, Sort, View, More)
- Sidebar: Start, Quick access (standard folders + your own pinned folders), This PC (all drives), Recycle Bin
- Views: extra large / large / medium / small icons, details (Name, Date modified, Type, Size), natural sorting, folders first
- Thumbnails for images (shared freedesktop cache, so Dolphin's thumbnails are reused)
- File actions: copy/move in the background with progress, conflict dialog (Replace / Skip / Keep both, for all), "Name - Kopie" when pasting into the same folder, drag & drop, rename inline (F2), recycle bin (Del), delete permanently (Shift+Del), new folder / text document
- Clipboard compatible with Dolphin and other file managers
- Windows shortcuts: F2, Del, Ctrl+C/X/V, Ctrl+A, Ctrl+Shift+N, Alt+←/→/↑, Backspace, F5, Ctrl+L, Ctrl+F, Ctrl+H, Ctrl+N, Alt+Enter
- Remembers window size, view, sorting, hidden files and pinned folders

Tabs are planned for a later version.

## Install (Arch / CachyOS)

```
git clone https://github.com/RembrandtZ4/Neo-Explorer.git
cd Neo-Explorer
./install.sh              # or: ./install.sh --standard  (make it the default file manager)
```

Remove: `sudo pacman -R neo-explorer`

---

# Neo Explorer (Deutsch)

Ein Dateimanager für KDE Plasma, der aussieht und sich bedient wie der Explorer von Windows 11 – im dunklen Neo11-Silber-Look.

## Funktionen (1.0)

- Windows-11-Aufbau: Zurück/Vor/Hoch, anklickbare Adressleiste (in den leeren Bereich klicken, um einen Pfad einzutippen), Suchfeld, Befehlsleiste
- Seitenleiste: Start, Schnellzugriff (Standardordner + eigene angeheftete Ordner), Dieser PC (alle Laufwerke), Papierkorb
- Ansichten: extra große / große / mittelgroße / kleine Symbole, Details – Ordner zuerst, natürliche Sortierung
- Vorschaubilder für Bilder (gemeinsamer Cache mit Dolphin)
- Dateiaktionen: Kopieren/Verschieben im Hintergrund mit Fortschritt, Konfliktdialog (Ersetzen / Überspringen / Beide behalten), „Name - Kopie“, Drag & Drop, Umbenennen (F2), Papierkorb (Entf), endgültig löschen (Umschalt+Entf), neuer Ordner / Textdokument
- Die gewohnten Windows-Tastenkürzel
- Merkt sich Fenstergröße, Ansicht, Sortierung, versteckte Dateien und angeheftete Ordner

## Installieren

```
git clone https://github.com/RembrandtZ4/Neo-Explorer.git
cd Neo-Explorer
./install.sh              # oder: ./install.sh --standard  (als Standard-Dateimanager)
```

Entfernen: `sudo pacman -R neo-explorer`

## Lizenz

GPL-3.0-or-later © 2026 RembrandtZ4
