# Neo Explorer

A file manager for KDE Plasma that looks and works like the Windows 11 File Explorer – in the dark silver Neo11 look (matching [Neo11Menu](https://github.com/RembrandtZ4/Neo11Menu) and [Neo11-Icons](https://github.com/RembrandtZ4/Neo11-Icons)).

Written in Python with PySide6 (Qt 6), German interface.


![Neo Explorer](docs/screenshots/desktop.png)

| | |
|---|---|
| ![Thumbnails & preview](docs/screenshots/thumbnails.png) | ![This PC](docs/screenshots/this-pc.png) |
| ![Light design](docs/screenshots/light.png) | ![Details](docs/screenshots/details.png) |

<sub>Demo screenshots – Neo11 look with [Neo11-Icons](https://github.com/RembrandtZ4/Neo11-Icons) / Demo-Screenshots im Neo11-Look</sub>

## New in 1.3.1

- 1.3.6: no more crash while copying/duplicating (placeholder image)
- 1.3.7: uniform video thumbnails (correct aspect ratio, black bars), tighter icon grid with adjustable spacing, rubber band fixes (empty tile area, after dragging, across navigation pane), drag hint in Neo look that follows the cursor under Wayland, redesigned copy window with adjustable bars and speed graph, status badge keeps updating, new windows open instantly, less flicker when resizing/maximizing
- 1.3.8: rubber band keeps its selection when released over the navigation pane
- 1.3.9: rubber band no longer stays on screen after releasing the mouse (no mouse grab, watches the button state), Esc cancels it
- 1.3.10: the list now always receives the mouse release after a rubber band (before, Qt kept thinking the button was held)
- 1.3.13: no rubber band after dragging a file on Wayland (the lost mouse release is detected)
- 1.3.14: after a drag with a lost release the list ignores the cursor until the next click
- 1.3.15: scroll bars float over the content like Windows 11 – no strip, completely gone when not in use (option)
- 1.3.16: dropping onto folders works again in the icon views; dragging also starts from anywhere on a selected row/tile
- 1.3.17: moving files/folders into a folder within the same window works (drop handled by Neo Explorer itself)
- 1.3.18: much faster start (video player loaded only when needed, folder sizes counted after the window is up, icon theme index cached) and an optional background mode – new windows open instantly, also from „Show in folder“ (Options ▸ Behaviour)
- 1.3.64: own flat icon set “Neo11” (light yellow, almost square folders, file types with label band, drives, line buttons) from Neo11-Icons is used automatically when installed (`./install-neo11.sh`); Options ▸ Icons: Neo11 / Win11 / Breeze / system
- 1.3.63: queued copy jobs can be started in parallel right away (own window, taskbar shows the sum, „when done“ waits for all); option to start jobs on other drives in parallel automatically
- 1.3.62: F5 keeps expanded network drives (and folders in them) open; sorting search results by name works (folders first, numbers by value)
- 1.3.61: options window all of a piece (no separate dark page area, same glass surface as the main window, translucent fields), now its own window with minimize button and taskbar entry; all small Neo windows follow the same look
- 1.3.60: default: everything is one continuous surface, the active tab is marked only by bright text and a short rounded accent line
- 1.3.59: new default look: active tab and the address/command bars below are equally lightened while the tab strip stays the plain surface – the tab grows out of the toolbar; choice of three looks in Options ▸ Bars
- 1.3.58: tab strip is one continuous surface again by default, only the active tab is softly highlighted (darker strip is an option)
- 1.3.57: tabs in Windows 11 style: the active tab flows seamlessly into the toolbar (rounded top, curved feet, slightly darker tab strip, fine separators); option „Tab style“ and corner radius
- 1.3.56: This PC: a rubber band can be drawn from the free page area too and selects across all sections
- 1.3.55: drives keep a fixed order in the navigation (standard, by name, by mount point or your own – drag in Options ▸ This PC or right-click ▸ Move drive)
- 1.3.54: a hidden spare window is always kept ready (rebuilt after use), so „show in folder“ opens instantly even when a window is already open; option to open it as a new tab instead; starting in the background at login is now on by default
- 1.3.53: „Show in folder“ (FileManager1) answers immediately and reuses the window kept ready in the background – no more 5 s wait (fix from the NeoNote chat); a selected folder is shown in its parent folder again
- 1.3.52: copy diagnostics (NEO_DEBUG_KOPIEREN=1 shows method and speed per file)
- 1.3.51: local copies (without verify) are done by the kernel like cp (copy_file_range/sendfile) – faster between SSDs, instant on the same btrfs
- 1.3.50: a rubber band drawn right after dropping works again (an old safety pause of 0.3 s swallowed it)
- 1.3.49: the rubber band always uses the active highlight colour (after a drag the window briefly counts as inactive and the faded colour made it invisible)
- 1.3.48: the rubber band is drawn on a fresh layer after a drag (was invisible the first time under Wayland)
- 1.3.47: after dragging and dropping, the first rubber band works again (the lost mouse release is handed to Qt)
- 1.3.46: unmounted drives get their own collapsible section „Nicht eingehängt“ in the navigation (state is remembered)
- 1.3.45: unmounted drives in the navigation are really shown faded now, with an expand arrow
- 1.3.44: 21 more columns for the details view (rating with clickable stars, tags, last access, extension, location, owner, permissions, items; date taken, camera, DPI; title, album, year, genre, track, bitrate; frame rate, codec; pages, author), grouped in the column menu; search also finds files by their tags, filter „rating ★★★ and up“
- 1.3.43: copy queue can be reordered (drag, ▲▼, „next“), retry selected or all failed files from the error list (always verified), shut down / restart / sleep / log out when everything is done (countdown)
- 1.3.42: drives are detected live (plug in, remove, mount from anywhere), removable media mount automatically with a hint, unmounted drives in the navigation (expanding mounts them)
- 1.3.41: rubber band selection in the details view no longer loses its start when scrolling; the mouse wheel and scrollbar extend the selection right away
- 1.3.40: copy errors turn the taskbar icon red (Neo11 Taskbar: blinks) until the error list is closed
- 1.3.39: taskbar progress turns yellow immediately when copying is paused (the change used to be throttled away)
- 1.3.38: copy progress on the taskbar icon now stays visible (sent over Neo Explorer's own D-Bus connection – Plasma dropped it as soon as the short-lived sender was gone)
- 1.3.37: options window is wide enough for all tabs ("About" was cut off with larger fonts)
- 1.3.36: search under This PC goes through all mounted drives (option: include network drives and /), deep search also in network folders; properties as a separate window (several at once, Explorer stays usable); all prompts and messages in the Neo look (empty recycle bin, delete permanently, conflicts …); new check boxes: filled field in a selectable colour (or classic tick), clearly visible on the glass surface; copy window with minimize button; speed curve colour selectable
- 1.3.35: properties: sizes above 2 GiB were shown negative
- 1.3.34: fixes: "About" was hidden off the edge of the options tab bar and appeared twice in the More menu (now once, silver icon); pale selection clearer and also when switching to another window; "Check after copying" now also applies to the file being copied; drag hint follows Ctrl/Shift/Alt without moving the mouse and no longer sticks on "Copy"
- 1.3.33: copy window is its own window (not minimized with Neo Explorer, grouped under its taskbar icon), "Always on top" (via KWin on Wayland), copy progress on the taskbar icon; F5 keeps expanded folders and drives in the navigation; servers collapsed at start; cut items shown faded like Windows (Esc cancels); selection turns pale when the list loses focus
- 1.3.32: direct KIO copying for network drives is on by default again (tested: about 100 MB/s to the NAS, like Dolphin)
- 1.3.31: direct KIO copying to network drives: progress now from the bytes actually sent over the network – large files were stopped after 8 s because progress was not measurable
- 1.3.30: direct KIO copying (option) now calls kioclient exactly like in the terminal, its output goes to ~/.cache/neoexplorer/kio-kopieren.log instead of a pipe that could stall it
- 1.3.29: copying to network drives works again: direct KIO copying is off by default (option, still a test) and falls back to normal copying automatically if KIO does not get going within 8 seconds
- 1.3.28: copying to a network drive: progress and speed are shown correctly again (the KDE worker reads the file itself – progress now comes from its read position)
- 1.3.27: About page (Options ▸ About, More ▸ About Neo Explorer): version, credits, components with versions and missing packages, data folders; updater with channels Stable (releases only) and Beta (every new version), automatic check at most once a day, update with one click (build + install, KDE asks for the password), restart button
- 1.3.26: navigation: clicking the indentation left of the arrow does nothing, smooth auto-scroll and auto-expand while dragging, no more jumping back to the open folder after dropping; This PC: clicking empty space clears the selection; server manager: several accounts on the same server keep separate passwords, editing the group no longer jumps to another server
- 1.3.25: network drives much faster: folders no longer query the network once per file (hidden list, creation date), media info on network drives off by default (option), copying to/from network drives goes directly through KDE (KIO) like Dolphin, local copying reads and writes at the same time; server manager fields usable without creating a server first
- 1.3.24: own properties window (General with size/contents, Details with EXIF/media info, Permissions, Previous versions from Snapper snapshots with open/restore); start page like Windows 11 (pinned, favourites with star, recent); search filters (date, kind, size, file contents) and saved searches in the navigation; “Open as administrator” via kio-admin
- 1.3.23: drives: unmounted partitions appear in This PC and mount with a click (udisksctl), eject USB drives and images, mount ISO/IMG files (context menu “Mount as drive”); server manager like FileZilla (SFTP, FTP, FTPS, WebDAV, SMB; groups, start folder, passwords in KWallet, connect on start, own “Servers” section in the navigation, import from FileZilla's sitemanager.xml)
- 1.3.22: export/import all settings as a file (Options ▸ Backup; optional folder views, area selection on import, automatic backup of the old state; `neoexplorer --export FILE` / `--import FILE`); profiles: create, activate live, save, rename, delete, export/import, switch via More ▸ Profile or `neoexplorer --profil NAME`
- 1.3.21: colour palette like NeoNote – round swatches for accent (blue, teal, green, gold, orange, red, pink, violet, silver, white, custom) and background (Neo11, graphite, anthracite, midnight, slate, black, aubergine, forest, light, custom); option to take over NeoNote's colours
- 1.3.20: uniform tiles (all names on one line), images in tiles: show whole / black bars / fill; compact view also tightens icon spacing; folder icons show images from the folder; tabs: reopen closed tab (Ctrl+Shift+T, tab context menu), tabs restored after a crash, drop files onto a tab (tab switches, release moves there)
- 1.3.19: copying to a NAS no longer reports errors when only permissions/attributes can't be set; new problem report (reason per file, copy list, retry failed); search works like Windows (`*`, `*.*`, `*.jpg`, `.mp4`, several words) everywhere; keyboard shortcuts shown in menus (New ▸ Folder Ctrl+Shift+N, Text document Ctrl+Alt+N)
- 1.3.5: **New preview pane**: picture and video still grow with the width, **play videos and music right there** (play/pause, seek, mute), page through PDFs (arrows or wheel), scrollable text, info full/compact/off, loads in the background and opens instantly; **transparency with blur directly on Wayland** (KDE window effects, XWayland fallback) – dragging into other apps works with it; dragging offers "copy" (browsers), cursor feedback on Wayland reworked; **scroll bars hide** and show when scrolling/hovering; rubber band, multi-select and dropping files on "This PC"; colored instead of monochrome small Win11 icons (drives in the navigation); no ghost image after copying; zoom slider matches the buttons; color buttons show the default color; rename by second click in large icons, selecting in the name horizontal only
- 1.3.4: rubber-band selection also in Trash, search results, Recent, Gallery and Timeline, starts right of the name too, no longer sticks to the mouse and no longer lags with the preview pane open; the Preview button shows the pane again (it got 0 px); no more black thumbnails for freshly copied videos, existing thumbnails appear instantly, calm placeholder instead of a big file icon; same icons in all lists; the new copy is selected; zoom slider in Windows 11 style with configurable colors; Ctrl+wheel also in result lists, timeline and gallery
- 1.3.3: no more crash when restoring from or deleting in the Trash / search results
- 1.3.2: after Trash, Recent, Gallery or a search the folder view comes back again (was empty)
- **New views**: **Gallery** (big picture on top, thumbnail strip below), **Columns** (like the macOS Finder) and **Timeline** (grouped by date, with a jump bar) – in the "View" menu, each one optional
- **One zoom for everything**: the slider and Ctrl+wheel step through all views (details → list → small to huge icons); the details view grows first, up to thumbnails
- **Full per-folder views**: sorting, grouping, columns and widths are remembered per folder; folder types like Windows ("Optimize folder for" pictures, videos, music, documents, also detected automatically), "Apply to subfolders", reset
- **Search results, Recent, Gallery and Trash** support every view – switching no longer makes results disappear
- **Trash for all drives** with "Original location" and "Deleted", restore and delete permanently; **Del is instant** (same drive = rename only, runs in the background instead of freezing)
- **Opening files without asking**: the "Choose application" window no longer shows, the default app starts directly
- **Options with OK, Apply and Cancel** (optional live preview), responsive; new pages "Bars" and "This PC"; **gear button** for the options (command bar, title bar or status bar)
- **Configurable**: tab size (width, height, font, ✕, icon, shrink with many tabs), scroll bars (brighter, width, wider on hover), colors and rounding of search and address field, navigation spacing (top, left, bottom, row height), start location (This PC, own folder …) and what a new tab opens
- **This PC**: thicker usage bars like Windows 11, square, height/rounding/colors and thresholds ("getting full", "almost full") configurable
- **Rounded window corners** like Windows 11 (small windows too), modern magnifier in the search box
- **Drag like Windows**: preview with count, hint "Copy / Move to …", Ctrl copies, Shift moves, Alt creates a link, the target folder is highlighted
- **Rename**: only the name before the extension is selected, drag-selecting inside the field works normally
- **Recent**: clear the list or remove single entries; **network places** show their expand arrow right away
- **Pictures with Neo11 icons** (turquoise, with format badge JPG, PNG, RAW …) – update Neo11-Icons for that; app icons like MediaInfo show up correctly again

## New in 1.3.0

- **Undo and redo**: Ctrl+Z / Ctrl+Y (or Ctrl+Shift+Z) for move, copy, rename, new and delete – also in the ⋯ menu and the context menu; errors are shown instead of crashing
- **Rename like Windows**: click an already selected item again after a short pause; the edit field is now solid (the old name no longer shows through)
- **Navigation pane**: cut, copy, paste, rename and delete folders (keyboard and context menu); network places can be expanded like drives
- **Drag & drop from other apps**: Ark extracts straight into the target folder, files from network/phone addresses (KIO), pictures and text from the browser, Flatpak apps (portal)
- **From Dolphin's context menu**, each one can be switched off: duplicate (Ctrl+D), copy to / move to (with recent targets), share (KDE Connect, e-mail), hide/unhide (`.hidden`), rating and tags (Baloo), compare files, checksums (MD5/SHA-1/SHA-256), add to places
- **Small windows in the Neo look**: copy window, options, checksums and comparison get their own title bar and the translucent surface
- **Audio and video files** with the own Neo11 icons (blue, with format badge) even when the Win11 icon theme is used – optional
- Maximizing no longer rebuilds the whole window (no visible redraw)

## New in 1.2.12 – 1.2.23

- **Search in subfolders** like Windows: typing filters the folder at once, a moment later all subfolders are searched (results with their folder, optional)
- **Recent** (recently opened files) and **Gallery** (all pictures and videos, newest first, more folders can be added) in the navigation pane
- **More views**: list, tiles, content; **group by** name, type, date (Today / Yesterday / Last week …) or size
- **More detail columns**: date created, dimensions, length, artist (length/artist need `ffmpeg`); **folder sizes** computed in the background
- **Details in the preview pane**: folder contents, length, dimensions, title, artist, album, created
- **Copying like TeraCopy**: own progress window with speed, time left, pause, skip, a **queue** for several jobs and optional **verification** (checksums read back from disk) – or the KDE system progress instead
- **Undo** (Ctrl+Z) for move, copy, rename, new and delete; rename several files at once (“Name (1)”, “Name (2)” …)
- Context menu: **extract / compress** (ZIP, 7z, TAR, RAR if `rar` is installed), rotate pictures, set as wallpaper, **New** with templates, create shortcut; adjustable width
- **Translucent, continuous surface** like NeoNote with blur behind (KWin), translucent context menus (optional)
- Drag a **tab out** of the tab bar to open it in its own window; checkboxes for selecting; info tips; This PC with your personal folders; F11, F4, Ctrl+Shift+1…8
- Navigation icons from the icon theme (e.g. Win11), own Neo11 icons optional

## Features (1.2)

- **This PC** page like Windows 11: every drive as a tile with a usage bar and free/total space (red when over 90 % full), network drives separately
- **Zoom**: icon size slider in the status bar and Ctrl + mouse wheel (details → list → icons, 48–256 px); the preview pane grows with its width
- Mouse back/forward buttons

- **Tabs** like Windows 11: new tab (Ctrl+T / +), close (Ctrl+W / middle click), drag to reorder, middle click on a folder opens it in a background tab, restore tabs on start (optional)
- **Network**: type `smb://server/share`, `\\server\share` or `sftp://user@host` into the address bar, save network places in the sidebar; places from Dolphin are picked up automatically (uses kio-fuse, passwords via KWallet)
- **Light design** just for Neo Explorer (dark / light / follow system), 6 accent colours, font size, row spacing (compact / normal / spacious)
- Optional: dark frame with **light lists** (sidebar, file list, preview)
- **Windows 11 context menu** with rounded corners: cut, copy, rename and delete as icons at the top, a short list below and “Show more options” for the full menu – entries selectable in the options, or the classic menu
- **Drag & drop** like Windows: drag files and folders onto a folder, the navigation pane or another window, and folders out of the navigation tree – same drive moves, other drive copies (Shift = move, Ctrl = copy)
- **Personal folders right at the top** of the navigation (Desktop, Downloads, Documents, Pictures, Music, Videos) with their own colored icons, plus your pinned folders – optionally the classic “Start” and “Quick access” instead
- **Folder tree in the navigation pane** like Windows: drives and the home folder can be expanded, and the pane expands to the open folder automatically
- **View per folder** like Windows: details, list or icon size are remembered for each folder; *View ▸ Apply this view to all folders* sets the default
- **Sidebar**: adjustable spacing and separator lines between the sections, show/hide every section, collapse sections by clicking them
- **Preview pane** (Alt+P): images, text files, file details
- Hide file extensions, single-click to open, invert selection, choose detail columns (right-click the header)

- Windows 11 layout: back/forward/up, clickable address bar (click empty space to type a path), search box, command bar (New, Cut, Copy, Paste, Rename, Delete, Sort, View, More)
- Sidebar: Start, Quick access (standard folders + your own pinned folders), This PC (all drives), Recycle Bin
- Views: extra large / large / medium / small icons, details (Name, Date modified, Type, Size), natural sorting, folders first
- Thumbnails for images, **videos** (with a small play badge) and **PDFs** – shared freedesktop cache, so Dolphin's thumbnails are reused. Videos need `ffmpegthumbnailer` or `ffmpeg`, PDFs need `poppler`
- File actions: copy/move in the background with progress, conflict dialog (Replace / Skip / Keep both, for all), "Name - Kopie" when pasting into the same folder, drag & drop, rename inline (F2), recycle bin (Del), delete permanently (Shift+Del), new folder / text document
- Clipboard compatible with Dolphin and other file managers
- Windows shortcuts: F2, Del, Ctrl+C/X/V, Ctrl+A, Ctrl+Shift+N, Alt+←/→/↑, Backspace, F5, Ctrl+L, Ctrl+F, Ctrl+H, Ctrl+N, Alt+Enter
- Remembers window size, view, sorting, hidden files and pinned folders

All options: **⋯ → Optionen** (Ctrl+,).

## Install (Arch / CachyOS)

```
git clone https://github.com/RembrandtZ4/Neo-Explorer.git
cd Neo-Explorer
./install.sh              # or: ./install.sh --standard  (make it the default file manager)
```

**Context menu:** your own entries (e.g. "Open with MediaInfo" for audio/video, "Open with Kate" for text) under *Options ▸ Context menu*, plus KDE service menus like in Dolphin. **Selection:** drag a rectangle to select several items.

With `--standard`, Neo Explorer also handles "Show in folder" from browsers and other apps (D-Bus `org.freedesktop.FileManager1`) and selects the file. Back to Dolphin: `./install.sh --dolphin`

Remove: `sudo pacman -R neo-explorer`

---

# Neo Explorer (Deutsch)

Ein Dateimanager für KDE Plasma, der aussieht und sich bedient wie der Explorer von Windows 11 – im dunklen Neo11-Silber-Look.

## Neu in 1.3.1

- 1.3.6: Kein Absturz mehr beim Kopieren/Duplizieren (Platzhalterbild)
- 1.3.7: Video-Vorschaubilder einheitlich (richtiges Seitenverhältnis, schwarze Balken), engeres Raster mit einstellbaren Abständen, Auswahlrahmen-Fixes (leere Kachelfläche, nach dem Ziehen, über die Navigation), Ziehen-Hinweis im Neo-Look und unter Wayland am Zeiger, neues Kopierfenster mit einstellbaren Balken und Tempo-Verlauf, Kopierstatus läuft mit, neue Fenster öffnen sofort, weniger Flackern beim Größenändern/Maximieren
- 1.3.8: Auswahlrahmen behält die Markierung, wenn man über der Navigation loslässt
- 1.3.9: Auswahlrahmen bleibt nach dem Loslassen nicht mehr stehen (keine Maus-Sperre mehr, Tastenzustand wird überwacht), Esc bricht ab
- 1.3.10: Die Liste bekommt nach dem Rahmen immer das Loslassen mit (vorher glaubte Qt, die Taste sei noch gedrückt)
- 1.3.13: Kein Auswahlrahmen mehr nach dem Ziehen einer Datei unter Wayland (verlorenes Loslassen wird erkannt)
- 1.3.14: Nach einem Ziehen mit verlorenem Loslassen ignoriert die Liste die Maus bis zum nächsten Klick
- 1.3.15: Scrollleisten liegen wie bei Windows 11 über dem Inhalt – kein Streifen, ganz weg, wenn nicht benutzt (abschaltbar)
- 1.3.16: Ablegen auf Ordner geht in den Symbolansichten wieder; Ziehen startet auch von jeder Stelle einer markierten Zeile/Kachel
- 1.3.17: Verschieben in einen Ordner im selben Fenster klappt (Ablegen erledigt Neo Explorer selbst)
- 1.3.18: deutlich schnellerer Start (Video-Wiedergabe erst bei Bedarf, Ordnergrößen nach dem Fensteraufbau, Symbolpaket-Verzeichnis zwischengespeichert) und Hintergrund-Bereitschaft – neue Fenster öffnen sofort, auch über „In Ordner anzeigen“ (Optionen ▸ Verhalten)
- 1.3.64: eigener flacher Symbolsatz „Neo11“ (hellgelbe, fast eckige Ordner, Dateitypen mit Kürzel-Band, Laufwerke, Strich-Bedienelemente) aus Neo11-Icons wird automatisch genommen, wenn installiert (`./install-neo11.sh`); Optionen ▸ Symbole: Neo11 / Win11 / Breeze / System
- 1.3.63: wartende Kopieraufträge lassen sich sofort parallel starten (eigenes Fenster, Taskleiste zeigt die Summe, „Wenn alles fertig ist“ wartet auf alle); Option: Aufträge auf anderen Laufwerken automatisch parallel
- 1.3.62: F5 lässt aufgeklappte Netzlaufwerke (und Ordner darin) offen; Sortieren der Suchergebnisse nach Name geht (Ordner zuerst, Zahlen nach Größe)
- 1.3.61: Optionen-Fenster aus einem Guss (keine eigene dunkle Seitenfläche, dieselbe Glasfläche wie das Hauptfenster, durchscheinende Felder), jetzt eigenes Fenster mit Minimieren-Knopf und Taskleisten-Eintrag; alle kleinen Neo-Fenster ziehen mit
- 1.3.60: Standard: alles eine durchgehende Fläche, der aktive Tab nur durch helle Schrift und einen kurzen runden Strich in der Akzentfarbe
- 1.3.59: neuer Standard: aktiver Tab und Adress-/Befehlsleiste gleich leicht aufgehellt, oben bleibt die Fläche – der Tab wächst aus der Leiste heraus; drei Varianten unter Optionen ▸ Leisten
- 1.3.58: Tabstreifen standardmäßig wieder eine durchgehende Fläche, nur der aktive Tab weich hervorgehoben (abgedunkelter Streifen als Option)
- 1.3.57: Tabs im Windows-11-Stil: aktiver Tab geht nahtlos in die Leiste über (oben rund, unten geschwungene Füße, Tabstreifen etwas dunkler, feine Trennstriche); Option „Tab-Stil“ und Eckenradius
- 1.3.56: Dieser PC: Auswahlrahmen auch aus der freien Fläche, markiert über alle Bereiche
- 1.3.55: Laufwerke in der Navigation in fester Reihenfolge (Standard, nach Name, nach Einhängepunkt oder eigene – ziehen unter Optionen ▸ Dieser PC oder Rechtsklick ▸ Laufwerk verschieben)
- 1.3.54: immer ein unsichtbares Ersatzfenster bereit (wird nach Gebrauch nachgebaut) – „Im Ordner anzeigen“ öffnet sofort, auch wenn schon ein Fenster offen ist; wahlweise als neuer Tab; Start im Hintergrund bei der Anmeldung jetzt standardmäßig an
- 1.3.53: „Im Ordner anzeigen“ (FileManager1) antwortet sofort und nutzt das bereitgehaltene Fenster – keine 5 s Wartezeit mehr (Fix aus dem NeoNote-Chat); markierte Ordner werden wieder im übergeordneten Ordner gezeigt
- 1.3.52: Kopier-Diagnose (NEO_DEBUG_KOPIEREN=1 zeigt Weg und Tempo je Datei)
- 1.3.51: lokales Kopieren (ohne Prüfen) übernimmt der Kernel wie cp (copy_file_range/sendfile) – schneller zwischen SSDs, auf demselben btrfs sofort
- 1.3.50: Auswahlrahmen direkt nach dem Ablegen klappt (eine alte Sperre von 0,3 s verschluckte ihn)
- 1.3.49: Auswahlrahmen immer in der aktiven Markierungsfarbe (nach dem Ziehen gilt das Fenster kurz als inaktiv, die blasse Farbe machte ihn unsichtbar)
- 1.3.48: Auswahlrahmen nach dem Ziehen auf frischer Ebene (war unter Wayland beim ersten Mal unsichtbar)
- 1.3.47: nach Ziehen und Ablegen klappt der erste Auswahlrahmen wieder (verlorenes Loslassen wird an Qt nachgereicht)
- 1.3.46: nicht eingehängte Laufwerke im eigenen aufklappbaren Bereich „Nicht eingehängt“ in der Navigation (Zustand wird gemerkt)
- 1.3.45: nicht eingehängte Laufwerke in der Navigation jetzt wirklich blass und mit Aufklapp-Pfeil
- 1.3.44: 21 weitere Spalten für die Detailansicht (Bewertung mit anklickbaren Sternen, Schlagwörter, letzter Zugriff, Dateiendung, Ort, Besitzer, Rechte, Elemente; Aufnahmedatum, Kamera, DPI; Titel, Album, Jahr, Genre, Nr., Bitrate; Bildrate, Format; Seiten, Autor), im Spaltenmenü gruppiert; Suche findet Dateien auch über Schlagwörter, Filter „Bewertung ab ★★★“
- 1.3.43: Warteschlange umsortieren (Ziehen, ▲▼, „Als Nächstes“), markierte oder alle fehlgeschlagenen Dateien aus der Fehlerliste erneut kopieren (immer mit Prüfen), wenn alles fertig ist: herunterfahren / neu starten / Energie sparen / abmelden (mit Countdown)
- 1.3.42: Laufwerke werden live erkannt (Einstecken, Abziehen, Einhängen von überall), Wechselmedien werden automatisch eingehängt mit Hinweis, nicht eingehängte Laufwerke in der Navigation (Aufklappen hängt ein)
- 1.3.41: Rahmen-Markieren in der Detailansicht verliert beim Scrollen nicht mehr den Anfang, Mausrad und Scrollleiste ziehen die Markierung sofort mit
- 1.3.40: Fehler beim Kopieren färben das Taskleisten-Symbol rot (Neo11 Taskleiste: blinkt), bis die Fehlerliste geschlossen ist
- 1.3.39: Taskleisten-Fortschritt wird beim Anhalten sofort gelb (die Änderung ging vorher in der Drosselung unter)
- 1.3.38: Kopierfortschritt auf dem Taskleisten-Symbol bleibt jetzt sichtbar (über Neo Explorers eigene D-Bus-Verbindung – Plasma verwarf ihn, sobald der kurzlebige Absender weg war)
- 1.3.37: Optionen-Fenster ist breit genug für alle Reiter („Über“ war bei größerer Schrift abgeschnitten)
- 1.3.36: Suche unter Dieser PC durchsucht alle eingehängten Laufwerke (Option: auch Netzlaufwerke und /), Tiefensuche auch in Netzwerkordnern; Eigenschaften als eigenes Fenster (mehrere gleichzeitig, Explorer bleibt bedienbar); alle Nachfragen und Meldungen im Neo-Look (Papierkorb leeren, endgültig löschen, Konflikte …); neue Kontrollkästchen: gefülltes Feld in wählbarer Farbe (oder klassischer Haken), gut sichtbar auf der Glasfläche; Kopierfenster mit Minimieren-Knopf; Farbe der Tempo-Kurve wählbar
- 1.3.35: Eigenschaften: Größen über 2 GiB wurden negativ angezeigt
- 1.3.34: Korrekturen: „Über“ lag außerhalb der Reiterleiste der Optionen und stand doppelt im Mehr-Menü (jetzt einmal, silbernes Symbol); blasse Markierung deutlicher, auch beim Wechsel in ein anderes Fenster; „Nach dem Kopieren prüfen“ gilt jetzt auch für die gerade laufende Datei; Ziehen-Hinweis folgt Strg/Umschalt/Alt auch ohne Mausbewegung und hängt nicht mehr auf „Kopieren“
- 1.3.33: Kopierfenster als eigenes Fenster (wird nicht mit Neo Explorer minimiert, liegt unter dessen Taskleisten-Symbol), „Immer im Vordergrund“ (unter Wayland über KWin), Kopierfortschritt auf dem Taskleisten-Symbol; F5 lässt aufgeklappte Ordner und Laufwerke in der Navigation offen; Server beim Start eingeklappt; ausgeschnittene Elemente blass wie bei Windows (Esc bricht ab); Markierung wird blass, wenn die Liste den Fokus verliert
- 1.3.32: Direktes KIO-Kopieren für Netzlaufwerke wieder standardmäßig an (getestet: etwa 100 MB/s aufs NAS, wie Dolphin)
- 1.3.31: Direktes KIO-Kopieren aufs Netzlaufwerk: Fortschritt jetzt aus den tatsächlich gesendeten Bytes – große Dateien wurden nach 8 s abgebrochen, weil der Fortschritt nicht messbar war
- 1.3.30: Direktes Kopieren über KIO (Option) ruft kioclient jetzt genau wie im Terminal auf, Ausgaben landen in ~/.cache/neoexplorer/kio-kopieren.log statt in einer Pipe, die kioclient anhalten konnte
- 1.3.29: Kopieren aufs Netzlaufwerk geht wieder: direktes Kopieren über KIO ist standardmäßig aus (Option, noch Test) und fällt automatisch auf normales Kopieren zurück, wenn KIO nach 8 Sekunden nicht in Gang kommt
- 1.3.28: Kopieren aufs Netzlaufwerk: Fortschritt und Tempo stimmen wieder (der KDE-Worker liest die Datei selbst – Fortschritt kommt jetzt aus seiner Leseposition)
- 1.3.27: Seite „Über“ (Optionen ▸ Über, Mehr ▸ Über Neo Explorer): Version, Credits, verwendete Bausteine mit Versionen und fehlenden Paketen, Datenordner; Updater mit Kanälen Stabil (nur Releases) und Beta (jede neue Version), automatische Prüfung höchstens einmal am Tag, Aktualisieren per Klick (bauen + installieren, KDE fragt nach dem Passwort), Knopf zum Neustarten
- 1.3.26: Navigation: Klick in die Einrückung links vom Pfeil macht nichts, sanftes Mitscrollen und Aufklappen beim Ziehen, kein Zurückspringen zum offenen Ordner nach dem Ablegen; Dieser PC: Klick ins Leere hebt die Markierung auf; Server-Manager: mehrere Zugänge zum selben Server mit getrennten Passwörtern, Ändern der Gruppe springt nicht mehr zu einem anderen Server
- 1.3.25: Netzlaufwerke deutlich schneller: Ordner fragen nicht mehr pro Datei übers Netz nach (Ausblendliste, Erstelldatum), Medien-Infos auf Netzlaufwerken standardmäßig aus (Option), Kopieren von/zu Netzlaufwerken direkt über KDE (KIO) wie Dolphin, lokal lesen und schreiben gleichzeitig; Server-Manager: Felder sofort ausfüllbar, ohne erst „Neuer Server“
- 1.3.24: Eigenes Eigenschaften-Fenster (Allgemein mit Größe/Inhalt, Details mit EXIF/Medieninfos, Berechtigungen, Vorherige Versionen aus Snapper-Snapshots mit Öffnen/Wiederherstellen); Startseite wie Windows 11 (Angeheftet, Favoriten mit Stern, Zuletzt verwendet); Suchfilter (Datum, Art, Größe, Dateiinhalt) und gespeicherte Suchen in der Navigation; „Als Administrator öffnen“ über kio-admin
- 1.3.23: Laufwerke: nicht eingehängte Partitionen erscheinen unter Dieser PC und werden per Klick eingehängt (udisksctl), USB-Laufwerke und Abbilder auswerfen, ISO/IMG bereitstellen (Kontextmenü „Bereitstellen“); Server-Manager wie FileZilla (SFTP, FTP, FTPS, WebDAV, SMB; Gruppen, Startordner, Passwörter in KWallet, beim Start verbinden, eigener Bereich „Server“ in der Navigation, Import aus FileZillas sitemanager.xml)
- 1.3.22: Alle Einstellungen als Datei exportieren/importieren (Optionen ▸ Sichern; wahlweise mit Ordneransichten, beim Import Bereiche wählbar, alter Stand wird automatisch gesichert; `neoexplorer --export DATEI` / `--import DATEI`); Profile: anlegen, live aktivieren, speichern, umbenennen, löschen, exportieren/importieren, Umschalten über Mehr ▸ Profil oder `neoexplorer --profil NAME`
- 1.3.21: Farbpalette wie in NeoNote – runde Farbfelder für Akzent (Blau, Türkis, Grün, Gold, Orange, Rot, Pink, Violett, Silber, Weiß, eigene) und Hintergrund (Neo11, Graphit, Anthrazit, Mitternacht, Schiefer, Schwarz, Aubergine, Wald, Hell, eigene); Schalter „Farben von NeoNote übernehmen“
- 1.3.20: Einheitliche Kacheln (alle Namen auf einer Linie), Bilder in Kacheln: ganz zeigen / schwarze Balken / füllen; Kompakte Ansicht macht auch die Symbolabstände enger; Ordnersymbole zeigen Bilder aus dem Ordner; Tabs: geschlossenen Tab wieder öffnen (Strg+Umschalt+T, Tab-Kontextmenü), Tabs kommen nach einem Absturz wieder, Dateien auf einen Tab ziehen (Tab wechselt, Loslassen verschiebt dorthin)
- 1.3.19: Kopieren aufs NAS meldet keine Fehler mehr, wenn nur Rechte/Zusatzinfos nicht gesetzt werden können; neue Problemliste (Grund je Datei, Liste kopieren, Fehlgeschlagene erneut versuchen); Suche wie bei Windows (`*`, `*.*`, `*.jpg`, `.mp4`, mehrere Wörter) überall; Tastenkürzel in Menüs (Neu ▸ Ordner Strg+Umschalt+N, Textdokument Strg+Alt+N)
- 1.3.5: **Vorschaufenster neu**: Bild und Video-Standbild wachsen mit der Breite mit, **Videos und Musik direkt abspielen** (Play/Pause, Spulen, Ton aus), PDFs seitenweise blättern (Pfeile oder Mausrad), Text mit Bildlauf, Infos ausführlich/kompakt/aus, lädt im Hintergrund und öffnet sofort; **Transparenz mit Unschärfe direkt unter Wayland** (KDE-Fenstereffekte, Rückfall XWayland) – damit klappt auch Ziehen in andere Programme; Ziehen bietet „Kopieren“ an (Browser), Zeiger-Rückmeldung unter Wayland überarbeitet; **Scrollbalken blenden sich aus** und erscheinen beim Scrollen/Überfahren; Rahmen ziehen, mehrere markieren und Dateien ablegen auf „Dieser PC“; farbige statt einfarbige kleine Win11-Symbole (Laufwerke in der Navigation); kein Geisterbild mehr nach dem Kopieren; Zoom-Regler im Stil der Knöpfe; Farbknöpfe zeigen die Standardfarbe; Umbenennen per zweitem Klick in großen Symbolen, Markieren im Namen nur waagrecht
- 1.3.4: Auswahlrahmen auch in Papierkorb, Suchergebnissen, Zuletzt verwendet, Katalog und Zeitleiste, beginnt auch rechts neben dem Namen, bleibt nicht mehr an der Maus hängen und ruckelt nicht mehr bei offener Vorschau; Vorschau-Knopf zeigt das Vorschaufenster wieder (bekam 0 Pixel Breite); keine schwarzen Vorschaubilder mehr bei frisch kopierten Videos, schon erzeugte Vorschaubilder erscheinen sofort, ruhiger Platzhalter statt großem Dateisymbol; gleiche Symbole in allen Listen; neue Kopie ist markiert; Zoom-Regler im Windows-11-Stil mit einstellbaren Farben; Strg+Mausrad auch in Ergebnislisten, Zeitleiste und Galerie
- 1.3.3: Kein Absturz mehr beim Wiederherstellen aus dem Papierkorb bzw. Löschen im Papierkorb und in Suchergebnissen
- 1.3.2: Nach Papierkorb, Zuletzt verwendet, Katalog oder einer Suche erscheint der Ordner wieder (war leer)
- **Neue Ansichten**: **Galerie** (großes Bild oben, Vorschaubilder darunter), **Spalten** (wie der macOS-Finder) und **Zeitleiste** (nach Datum gruppiert, mit Sprungleiste) – im Menü „Anzeigen“, einzeln abschaltbar
- **Ein Zoom für alles**: Regler unten und Strg+Mausrad laufen durch alle Ansichten (Details → Liste → kleine bis riesige Symbole); die Detailansicht wird vorher selbst größer, bis hin zu Vorschaubildern
- **Ansicht je Ordner vollständig**: Sortierung, Gruppierung, Spalten und Breiten werden pro Ordner gemerkt; Ordnertypen wie bei Windows („Ordner optimieren für“ Bilder, Videos, Musik, Dokumente, auch automatisch erkannt), „Ansicht auf Unterordner anwenden“, Zurücksetzen
- **Suchergebnisse, Zuletzt verwendet, Katalog und Papierkorb** können alle Ansichten – Umstellen lässt die Ergebnisse nicht mehr verschwinden
- **Papierkorb für alle Laufwerke** mit „Ursprünglicher Ort“ und „Gelöscht am“, Wiederherstellen und endgültig Löschen; **Löschen mit Entf ist sofort fertig** (auf derselben Platte nur noch umbenannt, im Hintergrund statt einzufrieren)
- **Dateien öffnen ohne Nachfrage**: das Fenster „Anwendung auswählen“ erscheint nicht mehr, die Standardanwendung startet direkt
- **Optionen mit OK, Übernehmen und Abbrechen** (wahlweise Live-Vorschau), reagieren sofort; neue Seiten „Leisten“ und „Dieser PC“; **Zahnrad** für die Optionen (Befehlsleiste, Titelleiste oder Statusleiste)
- **Einstellbar**: Tabgröße (Breite, Höhe, Schrift, ✕, Symbol, schmaler bei vielen Tabs), Scrollbalken (heller, Breite, breiter beim Überfahren), Farben und Rundung von Such- und Adressfeld, Abstände der Navigation (oben, links, unten, Zeilenhöhe), Startort (Dieser PC, eigener Ordner …) und was ein neuer Tab öffnet
- **Dieser PC**: dickere Speicherbalken wie Windows 11, eckig, Höhe/Rundung/Farben und Schwellen („wird knapp“, „fast voll“) einstellbar
- **Runde Fensterecken** wie Windows 11 (auch die kleinen Fenster), moderne Lupe im Suchfeld
- **Ziehen wie Windows**: Vorschau mit Anzahl, Hinweis „Nach … kopieren / verschieben“, Strg kopiert, Umschalt verschiebt, Alt legt eine Verknüpfung an, Zielordner wird hervorgehoben
- **Umbenennen**: nur der Name vor der Endung ist markiert, Markieren per Ziehen im Feld funktioniert normal
- **„Zuletzt verwendet“** leeren oder einzelne Einträge entfernen; **Netzwerkorte** haben sofort einen Aufklapp-Pfeil
- **Bilder mit Neo11-Symbolen** (türkis, mit Formatkürzel JPG, PNG, RAW …) – dafür Neo11-Icons aktualisieren; Programmsymbole wie MediaInfo erscheinen wieder richtig

## Neu in 1.3.0

- **Rückgängig und Wiederholen**: Strg+Z / Strg+Y (oder Strg+Umschalt+Z) für Verschieben, Kopieren, Umbenennen, Neu und Löschen – auch im ⋯-Menü und im Kontextmenü; Fehler werden gemeldet statt abzustürzen
- **Umbenennen wie bei Windows**: markiertes Element nach kurzer Pause noch einmal anklicken; das Eingabefeld ist jetzt deckend (der alte Name scheint nicht mehr durch)
- **Navigation**: Ordner ausschneiden, kopieren, einfügen, umbenennen und löschen (Tastatur und Kontextmenü); Netzwerkorte lassen sich wie Laufwerke aufklappen
- **Drag & Drop aus anderen Programmen**: Ark entpackt direkt in den Zielordner, Dateien von Netzwerk-/Handy-Adressen (KIO), Bilder und Text aus dem Browser, Flatpak-Programme (Portal)
- **Aus Dolphins Kontextmenü**, jeweils abschaltbar: Duplizieren (Strg+D), Kopieren nach / Verschieben nach (mit zuletzt benutzten Zielen), Teilen (KDE Connect, E-Mail), Ausblenden/Einblenden (`.hidden`), Bewertung und Schlagwörter (Baloo), Dateien vergleichen, Prüfsummen (MD5/SHA-1/SHA-256), Zu Orten hinzufügen
- **Kleine Fenster im Neo-Look**: Kopierfenster, Optionen, Prüfsumme und Vergleich mit eigener Titelleiste und durchscheinender Fläche
- **Audio- und Videodateien** mit den eigenen Neo11-Symbolen (blau, mit Formatkürzel), auch wenn das Win11-Symbolpaket aktiv ist – abschaltbar
- Maximieren baut nicht mehr das ganze Fenster neu auf (kein sichtbares Nachzeichnen)

## Neu in 1.2.12 – 1.2.23

- **Suche in Unterordnern** wie bei Windows: Tippen filtert sofort den Ordner, kurz danach werden alle Unterordner durchsucht (Treffer mit Ordner, abschaltbar)
- **Zuletzt verwendet** (zuletzt geöffnete Dateien) und **Katalog** (alle Bilder und Videos, neueste zuerst, weitere Ordner hinzufügbar) in der Navigation
- **Weitere Ansichten**: Liste, Kacheln, Inhalt; **Gruppieren nach** Name, Typ, Datum (Heute / Gestern / Letzte Woche …) oder Größe
- **Weitere Spalten**: Erstelldatum, Abmessungen, Länge, Interpret (Länge/Interpret brauchen `ffmpeg`); **Ordnergrößen** im Hintergrund berechnet
- **Detailbereich im Vorschaufenster**: Ordnerinhalt, Länge, Abmessungen, Titel, Interpret, Album, Erstellt
- **Kopieren wie TeraCopy**: eigenes Fortschrittsfenster mit Tempo, Restzeit, Pause, Überspringen, **Warteschlange** für mehrere Aufträge und **Prüfen** (Prüfsumme frisch von der Platte gelesen) – wahlweise die KDE-Systemanzeige
- **Rückgängig** (Strg+Z) für Verschieben, Kopieren, Umbenennen, Neu und Löschen; mehrere Dateien auf einmal umbenennen („Name (1)“, „Name (2)“ …)
- Kontextmenü: **Entpacken / Komprimieren** (ZIP, 7z, TAR, RAR wenn `rar` installiert ist), Bilder drehen, als Hintergrundbild, **Neu** mit Vorlagen, Verknüpfung erstellen; Breite einstellbar
- **Durchscheinende, durchgehende Fläche** wie bei NeoNote mit Unschärfe dahinter (KWin), durchscheinende Kontextmenüs (abschaltbar)
- **Tab herausziehen** öffnet ihn in einem eigenen Fenster; Kontrollkästchen zum Markieren; Infotips; „Dieser PC“ mit persönlichen Ordnern; F11, F4, Strg+Umschalt+1…8
- Navigationssymbole aus dem Symbolpaket (z. B. Win11), eigene Neo11-Symbole wahlweise

## Funktionen (1.2)

- **Dieser PC** wie unter Windows 11: jedes Laufwerk als Kachel mit Füllbalken und freiem/gesamtem Speicher (rot ab 90 % belegt), Netzlaufwerke getrennt
- **Zoom**: Regler für die Symbolgröße unten rechts und Strg + Mausrad (Details → Liste → Symbole, 48–256 px); das Vorschaufenster wächst mit seiner Breite
- Maustasten Zurück/Vor

- **Tabs** wie unter Windows 11: neuer Tab (Strg+T / +), schließen (Strg+W / Mittelklick), verschieben per Ziehen, Mittelklick auf einen Ordner öffnet ihn im Hintergrund-Tab, Tabs beim Start wiederherstellen (optional)
- **Netzwerk**: `smb://server/freigabe`, `\\server\freigabe` oder `sftp://benutzer@server` in die Adressleiste tippen, Netzwerkorte in der Seitenleiste speichern; Orte aus Dolphin werden automatisch übernommen (über kio-fuse, Passwörter in KWallet)
- **Helles Design** nur für Neo Explorer (dunkel / hell / wie das System), 6 Akzentfarben, Schriftgröße, Zeilenabstand (kompakt / normal / geräumig)
- Optional: dunkler Rahmen mit **hellen Listen** (Seitenleiste, Dateiliste, Vorschau)
- **Kontextmenü wie Windows 11** mit runden Ecken: Ausschneiden, Kopieren, Umbenennen und Löschen als Symbole oben, darunter eine kurze Liste und „Weitere Optionen anzeigen“ für das volle Menü – Einträge in den Optionen wählbar, oder das klassische Menü
- **Ziehen & Ablegen** wie bei Windows: Dateien und Ordner auf einen Ordner, in die Navigation oder in ein anderes Fenster ziehen, Ordner auch aus dem Navigationsbaum heraus – gleiches Laufwerk verschiebt, anderes Laufwerk kopiert (Umschalt = verschieben, Strg = kopieren)
- **Persönliche Ordner direkt oben** in der Navigation (Desktop, Downloads, Dokumente, Bilder, Musik, Videos) mit eigenen farbigen Symbolen, dazu deine angehefteten Ordner – wahlweise klassisch mit „Start“ und „Schnellzugriff“
- **Ordnerbaum im Navigationsbereich** wie bei Windows: Laufwerke und der persönliche Ordner lassen sich aufklappen, und die Navigation klappt automatisch bis zum geöffneten Ordner auf
- **Ansicht je Ordner** wie bei Windows: Details, Liste oder Symbolgröße werden für jeden Ordner gemerkt; *Anzeigen ▸ Diese Ansicht für alle Ordner übernehmen* legt den Standard fest
- **Seitenleiste**: einstellbarer Abstand und Trennlinien zwischen den Bereichen, jeder Bereich ein-/ausblendbar, Bereiche per Klick zuklappen
- **Vorschaufenster** (Alt+P): Bilder, Textdateien, Dateidetails
- Dateiendungen ausblenden, Öffnen per Einfachklick, Auswahl umkehren, Detailspalten wählen (Rechtsklick auf die Spaltenköpfe)

Alle Einstellungen: **⋯ → Optionen** (Strg+,).

- Windows-11-Aufbau: Zurück/Vor/Hoch, anklickbare Adressleiste (in den leeren Bereich klicken, um einen Pfad einzutippen), Suchfeld, Befehlsleiste
- Seitenleiste: Start, Schnellzugriff (Standardordner + eigene angeheftete Ordner), Dieser PC (alle Laufwerke), Papierkorb
- Ansichten: extra große / große / mittelgroße / kleine Symbole, Details – Ordner zuerst, natürliche Sortierung
- Vorschaubilder für Bilder, **Videos** (mit kleinem Abspielsymbol) und **PDFs** – gemeinsamer Cache mit Dolphin. Videos brauchen `ffmpegthumbnailer` oder `ffmpeg`, PDFs brauchen `poppler`
- Dateiaktionen: Kopieren/Verschieben im Hintergrund mit Fortschritt, Konfliktdialog (Ersetzen / Überspringen / Beide behalten), „Name - Kopie“, Drag & Drop, Umbenennen (F2), Papierkorb (Entf), endgültig löschen (Umschalt+Entf), neuer Ordner / Textdokument
- Die gewohnten Windows-Tastenkürzel
- Merkt sich Fenstergröße, Ansicht, Sortierung, versteckte Dateien und angeheftete Ordner

## Installieren

```
git clone https://github.com/RembrandtZ4/Neo-Explorer.git
cd Neo-Explorer
./install.sh              # oder: ./install.sh --standard  (als Standard-Dateimanager)
```

**Kontextmenü:** eigene Einträge (z. B. „Mit MediaInfo öffnen“ für Audio/Video, „Mit Kate öffnen“ für Text) unter *Optionen ▸ Kontextmenü*, dazu KDE-Dienstmenüs wie in Dolphin. **Markieren:** mit der Maus einen Rahmen aufziehen.

Mit `--standard` übernimmt Neo Explorer auch „In Ordner anzeigen“ aus Browsern und anderen Programmen (D-Bus `org.freedesktop.FileManager1`) und markiert die Datei. Zurück zu Dolphin: `./install.sh --dolphin`

Entfernen: `sudo pacman -R neo-explorer`

## Lizenz

GPL-3.0-or-later © 2026 RembrandtZ4
