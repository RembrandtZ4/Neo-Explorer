#!/usr/bin/env python3
# Neo Explorer – Dateimanager im Stil des Windows-11-Explorers für KDE Plasma
# Copyright (C) 2026 RembrandtZ4 – GPL-3.0-or-later

import os as _os
import sys as _sys

BUS_NAME = "de.rembrandtz4.NeoExplorer"


def _hand_over():
    """Läuft Neo Explorer schon (auch unsichtbar im Hintergrund), den Aufruf dorthin weiterreichen –
    das Fenster erscheint dann sofort, ohne Python und Qt ein zweites Mal zu laden."""
    if __name__ != "__main__" or any(a in ("--dbus", "--hintergrund", "--neu", "--profile") or a.startswith(("--export", "--import"))
                                     for a in _sys.argv[1:]):
        return
    import shutil as _sh
    import subprocess as _sp
    busctl = _sh.which("busctl")
    if not busctl:
        return
    args = []
    for a in _sys.argv[1:]:
        if not a.startswith("-") and "://" not in a and ":" not in a.split("/")[0]:
            a = _os.path.abspath(_os.path.expanduser(a))
        args.append(a)
    try:
        r = _sp.run([busctl, "--user", "--timeout=3", "call", BUS_NAME, "/", BUS_NAME, "Open", "as",
                     str(len(args)), *args], stdout=_sp.DEVNULL, stderr=_sp.DEVNULL, timeout=4)
    except (OSError, _sp.SubprocessError):
        return
    if r.returncode == 0:
        _sys.exit(0)


_hand_over()

import base64
import ctypes
import ctypes.util
import fnmatch
import hashlib
import html as _html
import json
import math
import errno
import os
import re
import platform
import shlex
import shutil
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from PySide6.QtCore import (QByteArray, QDate, QDateTime, QFileDevice, QFileSystemWatcher, QPoint, QPointF, QRect, QRectF, QCollator, QDir, QEvent, QFileInfo, QItemSelection, QItemSelectionModel, QLocale, QMimeData,
                            QMimeDatabase, QModelIndex, QPersistentModelIndex, QObject, QRunnable, QSettings, QSize, QProcess, QProcessEnvironment, QSortFilterProxyModel, QTime, QTimeZone,
                            QStandardPaths, QStorageInfo, Qt, QThread, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAbstractFileIconProvider, QIconEngine, QColor, QPainterPath, QDesktopServices, QGuiApplication, QIcon, QImage,
                           QCursor, QDrag, QWindow, QFont, QFontMetrics, QMouseEvent, QImageReader, QKeySequence, QPainter, QPalette, QPen, QPixmap, QShortcut,
                           QStandardItem, QStandardItemModel)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractItemView, QStyleOption, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QBoxLayout, QFileIconProvider, QFileSystemModel, QFormLayout, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QColumnView, QListView, QListWidget, QListWidgetItem, QGridLayout, QMainWindow, QSizePolicy, QStyle, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QProgressDialog, QPushButton,
                               QScrollArea, QScrollBar, QSlider, QSpinBox, QSplitter, QStackedWidget, QStyledItemDelegate,
                               QStyleOptionViewItem, QTabBar, QTabWidget, QToolButton, QTreeView, QTreeWidget, QTreeWidgetItem, QWidgetAction,
                               QVBoxLayout, QWidget)

APP_NAME = "Neo Explorer"
APP_ID = "neoexplorer"
VERSION = "1.3.64"

LOCALE = QLocale(QLocale.German, QLocale.Germany)
MIME_DB = QMimeDatabase()
HOME = QDir.homePath()
THIS_PC = "computer:///"
RECENT = "recent:///"
GALLERY = "gallery:///"
TRASH = "trash:///"
START = "start:///"
VIRTUAL = (RECENT, GALLERY, TRASH, START)
DOC_SUFFIXES = {"pdf", "doc", "docx", "odt", "rtf", "txt", "md", "xls", "xlsx", "ods", "csv", "ppt", "pptx", "odp", "epub", "tex"}
AUDIO_SUFFIXES = {"mp3", "flac", "ogg", "opus", "m4a", "aac", "wav", "wma", "alac", "aiff", "ape", "mka"}
TRASH_FILES = os.path.join(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation), "Trash", "files")

IMAGE_SUFFIXES = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()} - {"pdf", "svg", "svgz"}
VIDEO_SUFFIXES = {"mp4", "m4v", "mkv", "webm", "avi", "mov", "wmv", "flv", "mpg", "mpeg", "ts", "m2ts", "mts", "3gp", "ogv", "vob"}
HAS_FFMPEGTHUMB = shutil.which("ffmpegthumbnailer") is not None
HAS_FFMPEG = shutil.which("ffmpeg") is not None
HAS_PDFTOPPM = shutil.which("pdftoppm") is not None
THUMB_SUFFIXES = (IMAGE_SUFFIXES | (VIDEO_SUFFIXES if (HAS_FFMPEGTHUMB or HAS_FFMPEG) else set())
                  | ({"pdf"} if HAS_PDFTOPPM else set()))


def external_thumbnail(path, size=256, at=0.15):
    """Vorschaubild für Videos (ffmpegthumbnailer/ffmpeg) und PDFs (pdftoppm). Gibt ein QImage zurück (evtl. leer).
    at: Stelle im Video (Anteil der Laufzeit)."""
    import tempfile
    suffix = Path(path).suffix[1:].lower()
    with tempfile.TemporaryDirectory(prefix="neoexplorer-") as tmp:
        out = Path(tmp) / "thumb.png"
        try:
            if suffix in VIDEO_SUFFIXES:
                if HAS_FFMPEGTHUMB:
                    subprocess.run(["ffmpegthumbnailer", "-i", path, "-o", str(out), "-s", str(size), "-t", f"{int(at * 100)}%", "-c", "png"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
                if not out.exists() and HAS_FFMPEG:
                    # Bild bei 10 % der Laufzeit – ohne Laufzeit einfach nach 3 Sekunden
                    dur = 0.0
                    try:
                        probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                                "-of", "default=nw=1:nk=1", path], capture_output=True, text=True, timeout=15)
                        dur = float(probe.stdout.strip() or 0)
                    except (OSError, ValueError, subprocess.SubprocessError):
                        pass
                    pos = f"{dur * at:.2f}" if dur > 0 else "3"
                    subprocess.run(["ffmpeg", "-v", "error", "-ss", pos, "-i", path, "-frames:v", "1",
                                    "-vf", f"scale={size}:{size}:force_original_aspect_ratio=decrease", "-y", str(out)],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            elif suffix == "pdf" and HAS_PDFTOPPM:
                subprocess.run(["pdftoppm", "-png", "-singlefile", "-f", "1", "-scale-to", str(size), path, str(out.with_suffix(""))],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return QImage()
        return QImage(str(out)) if out.exists() else QImage()


_PLACEHOLDERS = {}


def placeholder_icon(kind):
    """Ruhiger Platzhalter, bis das Vorschaubild da ist: dunkle Fläche im Bildformat mit kleinem Zeichen."""
    ic = _PLACEHOLDERS.get(kind)
    if ic is not None:
        return ic
    size = 256
    # im Format des späteren Vorschaubilds (Video 16:9, Bild 4:3, PDF hochkant), damit nichts springt
    if kind == "video":
        h = size * 9 / 16
    elif kind == "image":
        h = size * 3 / 4
    else:
        h = size
    pm = QPixmap(size, int(h)) if kind != "pdf" else QPixmap(int(size * 0.72), size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    r = QRectF(pm.rect()).adjusted(2, 2, -2, -2)
    p.setPen(QPen(QColor(255, 255, 255, 40), 2))
    p.setBrush(QColor(255, 255, 255, 18))
    p.drawRoundedRect(r, 10, 10)
    c = r.center()
    p.setPen(QPen(QColor(255, 255, 255, 110), 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if kind == "video":
        p.setBrush(QColor(255, 255, 255, 110))
        p.setPen(Qt.NoPen)
        p.drawPolygon([QPointF(c.x() - 16, c.y() - 22), QPointF(c.x() - 16, c.y() + 22), QPointF(c.x() + 22, c.y())])
    elif kind == "image":
        p.drawPolyline([QPointF(c.x() - 40, c.y() + 26), QPointF(c.x() - 10, c.y() - 8), QPointF(c.x() + 8, c.y() + 10),
                        QPointF(c.x() + 20, c.y() - 2), QPointF(c.x() + 40, c.y() + 26)])
        p.drawEllipse(QPointF(c.x() + 22, c.y() - 24), 8, 8)
    else:
        for i in range(4):
            p.drawLine(QPointF(c.x() - 30, c.y() - 30 + i * 20), QPointF(c.x() + 30, c.y() - 30 + i * 20))
    p.end()
    ic = _PLACEHOLDERS[kind] = QIcon(pm)
    return ic


def mostly_black(img):
    """Fast schwarzes Bild (z. B. aus einer halb kopierten Datei oder einer Abblende am Filmanfang)?"""
    if img.isNull():
        return True
    small = img.scaled(16, 16, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_RGB32)
    total = 0
    for y in range(16):
        for x in range(16):
            c = small.pixelColor(x, y)
            total += c.red() + c.green() + c.blue()
    return total / (16 * 16 * 3) < 14


def keep_drops(view):
    """QListView.setMovement(Static) bzw. setViewMode schaltet Ablegen auf dem Viewport ab – wieder einschalten,
    sonst lässt sich in Symbolansichten nichts auf Ordner ziehen."""
    try:
        view.setMovement(QListView.Static)
        view.viewport().setAcceptDrops(True)
        view.setAcceptDrops(True)
        if view.dragDropMode() == QAbstractItemView.NoDragDrop:
            view.setDragDropMode(QAbstractItemView.DragDrop)
    except RuntimeError:
        pass


def video_share(paths):
    """Anteil der Videos unter den Dateien (für das 16:9-Raster)."""
    files = [p for p in paths if "." in os.path.basename(p)]
    if not files:
        return 0.0
    vids = sum(1 for p in files if p.rsplit(".", 1)[-1].lower() in VIDEO_SUFFIXES)
    return vids / len(files)


def folder_video_share(folder, limit=400):
    try:
        with os.scandir(folder) as it:
            names = [e.path for _i, e in zip(range(limit), it) if not e.name.startswith(".") and e.is_file()]
    except OSError:
        return 0.0
    return video_share(names)


def icon_grid(cfg, s, share, fm):
    """Symbolgröße und Raster für die Symbolansichten: Videoordner 16:9 statt quadratisch, Abstände einstellbar."""
    ih = int(round(s * 9 / 16)) if cfg["iconFitAspect"] and share >= 0.6 else s
    if cfg["density"] == "compact":        # Kompakte Ansicht: alle Abstände enger
        text_h = fm.lineSpacing() * 2 + 4
        return QSize(s, ih), QSize(s + max(4, int(cfg["iconGapX"]) // 2), ih + text_h + int(cfg["iconGapY"]) // 2)
    text_h = fm.lineSpacing() * 2 + 12
    return QSize(s, ih), QSize(s + max(8, int(cfg["iconGapX"])), ih + text_h + int(cfg["iconGapY"]))


_FIT_CACHE = {}
_FOLDER_IMGS = {}       # Ordner → (Zeitpunkt, [Bilder]) für die Ordnervorschau
_FOLDER_ICONS = {}


def folder_images(path, n=3):
    """Die ersten paar Bilder eines Ordners (nur lokale Ordner, höchstens 150 Einträge ansehen)."""
    now = time.monotonic()
    hit = _FOLDER_IMGS.get(path)
    if hit is not None and now - hit[0] < 8:
        return hit[1]
    found = []
    if not is_network(path):
        try:
            with os.scandir(path) as it:
                for k, e in enumerate(it):
                    if k > 150 or len(found) >= 12:
                        break
                    if e.name.startswith("."):
                        continue
                    suf = e.name.rpartition(".")[2].lower()
                    if suf in IMAGE_SUFFIXES and e.is_file():
                        found.append(e.path)
        except OSError:
            pass
        found = sorted(found, key=lambda p: os.path.basename(p).lower())[:n]
    if len(_FOLDER_IMGS) > 2000:
        _FOLDER_IMGS.clear()
    _FOLDER_IMGS[path] = (now, found)
    return found


def folder_preview_icon(base, pms, size):
    """Ordnersymbol mit bis zu drei Bildern, die vorn herausschauen (wie Windows 11)."""
    key = (base.cacheKey(), tuple(p.cacheKey() for p in pms), size)
    hit = _FOLDER_ICONS.get(key)
    if hit is not None:
        return hit
    if len(_FOLDER_ICONS) > 1500:
        _FOLDER_ICONS.clear()
    dpr = 2
    out = QPixmap(size * dpr, size * dpr)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setRenderHint(QPainter.Antialiasing)
    S = size * dpr
    bp = base.pixmap(S, S)
    if bp.isNull():                             # kein Ordnersymbol im Theme: schlichte Mappe zeichnen
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(232, 180, 60))
        p.drawRoundedRect(QRectF(S * 0.06, S * 0.18, S * 0.4, S * 0.2), 3 * dpr, 3 * dpr)
        p.drawRoundedRect(QRectF(S * 0.06, S * 0.26, S * 0.88, S * 0.62), 4 * dpr, 4 * dpr)
    else:
        p.drawPixmap(0, 0, bp.scaled(S, S, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    card_w, card_h = int(S * 0.46), int(S * 0.36)
    cx, cy = S // 2, int(S * 0.62)
    offs = {1: [(0, 0, 0)], 2: [(-0.14, 0.02, -8), (0.14, 0, 6)],
            3: [(-0.2, 0.03, -10), (0.2, 0.03, 10), (0, 0, 0)]}[len(pms)]
    for pm, (dx, dy, ang) in zip(pms, offs):
        sc = pm.scaled(card_w, card_h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.save()
        p.translate(cx + dx * S, cy + dy * S)
        p.rotate(ang)
        r = QRectF(-card_w / 2, -card_h / 2, card_w, card_h)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(r.translated(0, S * 0.012), 3 * dpr, 3 * dpr)
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(r.adjusted(-2 * dpr, -2 * dpr, 2 * dpr, 2 * dpr), 3 * dpr, 3 * dpr)
        p.drawPixmap(r.toRect(), sc, QRect((sc.width() - card_w) // 2, (sc.height() - card_h) // 2, card_w, card_h))
        p.restore()
    p.end()
    out.setDevicePixelRatio(dpr)
    ic = QIcon(out)
    _FOLDER_ICONS[key] = ic
    return ic


def fitted_thumb(pm, path, fit, aspect):
    """Vorschaubild für die Kachel: mit schwarzen Balken (bars) oder als füllender Ausschnitt (fill)."""
    key = (path, pm.cacheKey(), fit, round(aspect, 3))
    hit = _FIT_CACHE.get(key)
    if hit is not None:
        return hit
    if len(_FIT_CACHE) > 3000:
        _FIT_CACHE.clear()
    w = max(pm.width(), pm.height(), 64)
    h = max(16, int(round(w * aspect)))
    out = QPixmap(w, h)
    out.fill(QColor(0, 0, 0) if fit == "bars" else Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if fit == "fill":
        sc = pm.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap(0, 0, sc, (sc.width() - w) // 2, (sc.height() - h) // 2, w, h)
    else:
        sc = pm.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p.drawPixmap((w - sc.width()) // 2, (h - sc.height()) // 2, sc)
    p.end()
    _FIT_CACHE[key] = out
    return out


def video_box(img, w=256, h=144):
    """Video-Vorschaubild in eine einheitliche 16:9-Fläche einpassen – richtiges Seitenverhältnis,
    fehlender Platz als schwarze Balken (alle Videos gleich groß, kleine Cache-Bilder werden vergrößert)."""
    try:
        dpr = max(1.0, QGuiApplication.primaryScreen().devicePixelRatio())
    except Exception:  # noqa: BLE001
        dpr = 1.0
    w, h = int(w * dpr), int(h * dpr)
    out = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    out.fill(QColor(0, 0, 0))
    if not img.isNull():
        sc = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        p = QPainter(out)
        p.drawImage((w - sc.width()) // 2, (h - sc.height()) // 2, sc)
        p.end()
    for k in ("Thumb::URI", "Thumb::MTime"):
        if img.text(k):
            out.setText(k, img.text(k))
    return out


def add_play_badge(img):
    """Kleines Abspielsymbol unten links – so erkennt man Videos auf einen Blick."""
    img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    d = max(14, int(min(img.width(), img.height()) * 0.3))
    r = QRectF(6, img.height() - d - 6, d, d)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 150))
    p.drawEllipse(r)
    p.setBrush(QColor(255, 255, 255, 235))
    c = r.center()
    k = d * 0.22
    p.drawPolygon([QPointF(c.x() - k * 0.8, c.y() - k), QPointF(c.x() - k * 0.8, c.y() + k), QPointF(c.x() + k * 1.1, c.y())])
    p.end()
    return img
NET_FS = {"cifs", "smb3", "smbfs", "nfs", "nfs4", "fuse.sshfs", "fuse.kio-fuse", "fuse.rclone", "davfs", "fuse.davfs2"}
NET_SCHEMES = ("smb", "sftp", "ftp", "ftps", "fish", "webdav", "webdavs", "nfs", "afc", "admin")
KIOFUSE_RE = re.compile(r"^(/run/user/\d+/kio-fuse-[^/]+/)([^/]+)/(.*)$")

# ── Einstellungen ─────────────────────────────────────────────────────────────

DEFAULTS = {
    "theme": "dark",            # dark | light | system
    "listsLight": False,        # bei dunklem Design: Seitenleiste, Dateiliste und Vorschau hell
    "ownTitlebar": True,        # Tabs in der Titelleiste wie Windows 11 (eigene Fensterknöpfe, nach Neustart)
    "dividers": True,           # Linien unter der Befehlsleiste und zwischen Navigation und Liste
    "glass": False,             # durchgehende, durchscheinende Fläche (wie NeoNote) – wirkt nach Neustart
    "glassOpacity": 80,         # Deckkraft in Prozent
    "glassBlur": True,          # Unschärfe dahinter (KWin; startet dafür über XWayland)
    "glassMenus": True,         # Kontextmenüs ebenfalls durchscheinend
    "neoNavIcons": False,
    "neoMediaIcons": True,      # Audio-/Videodateien mit den eigenen Neo11-Symbolen (blau, mit Formatkürzel)       # eigene Neo11-Navigationssymbole statt der aus dem Symbolpaket
    "accent": "silver",
    "accentCustom": "#3d8fe0",  # eigene Akzentfarbe („…“ in der Palette)
    "bgColor": "",              # Hintergrund: "" = Neo11-Standard, "light" = hell, sonst Farbe (#rrggbb)
    "neonoteColors": False,
    "activeProfile": "",        # zuletzt aktiviertes Profil (Optionen ▸ Sichern)     # Akzent und Hintergrund von NeoNote übernehmen
    "iconTheme": "auto",        # auto (Neo11, sonst Win11) | system | neo11 | win11 | breeze | breeze-dark
    "fontSize": 10,
    "density": "normal",        # compact | normal | spacious
    "sidebarGap": 16,
    "sidebarLines": True,
    "showQuick": True,
    "showRecent": True,         # „Zuletzt verwendet“ in der Navigation
    "showGallery": True,        # „Katalog“ (alle Bilder und Videos) in der Navigation
    "galleryFolders": "",       # weitere Ordner für den Katalog, durch | getrennt
    "searchSub": True,          # Suche schließt Unterordner ein (wie Windows)
    "searchPC": True,           # Suche unter „Dieser PC“ durchsucht alle Laufwerke
    "searchNetwork": True,      # Netzlaufwerke (kio-fuse) mit durchsuchen
    "searchSystem": False,      # „/“ mit durchsuchen (viele Systemdateien)
    "searchTags": True,         # Suche findet auch Dateien über ihre Schlagwörter
    "tabDragOut": True,         # Tab aus der Leiste ziehen → eigenes Fenster
    "copyDisplay": "own",       # Fortschritt: "own" = eigenes Fenster, "system" = KDE-Benachrichtigung (kioclient)
    "copyQueue": True,          # weitere Aufträge in die Warteschlange statt gleichzeitig
    "copyVerify": False,        # nach dem Kopieren mit Prüfsumme kontrollieren
    "copyParallelAuto": False,  # neue Aufträge auf anderen Platten gleich parallel starten statt warten
    "afterDelay": 60,           # „Wenn alles fertig ist: Herunterfahren …“ – Countdown in Sekunden
    "afterOnError": False,      # auch dann herunterfahren, wenn beim Kopieren Fehler auftraten
    "showPC": True,
    "showNetwork": True,
    "showServers": True,
    "startPage": True,          # Startseite wie Windows 11 (Angeheftet, Favoriten, Zuletzt verwendet)
    "favorites": [],            # Dateien/Ordner mit Stern (Startseite)
    "savedSearches": "[]",      # gespeicherte Suchen (JSON)
    "ownProperties": True,      # eigenes Eigenschaften-Fenster statt KDE-Dialog        # Bereich „Server“ in der Navigation (Server-Manager)
    "showUnmounted": True,      # Dieser PC: nicht eingehängte Partitionen zeigen (per Klick einhängen)
    "sidebarUnmounted": True,   # Navigation: nicht eingehängte Laufwerke zeigen (Aufklappen hängt ein)
    "driveSort": "standard",    # Reihenfolge der Laufwerke: standard / name / mount / custom
    "driveOrder": [],           # eigene Reihenfolge (Einhängepunkte), bei driveSort = custom
    "unmountedCollapsed": False,  # Bereich „Nicht eingehängt“ in der Navigation zugeklappt (wird gemerkt)
    "autoMount": True,          # Wechselmedien (USB, SD, CD) beim Einstecken automatisch einhängen
    "plugAction": "notify",     # beim Einstecken: "none" / "notify" (Hinweis mit Öffnen) / "open" (Tab öffnen)
    "servers": "[]",            # Server-Manager: Liste als JSON (Passwörter liegen in KWallet)
    "showTrash": True,
    "singleClick": False,
    "renameSelectExt": False,   # Umbenennen: Endung mit markieren (Windows: nein)
    "slowClickRename": True,
    # Funktionen aus Dolphins Kontextmenü (jede einzeln abschaltbar)
    "dolphinItems": "duplicate,copyto,moveto,share,hide,tags,compare,checksum,places",
    "recentTargets": "",        # zuletzt benutzte Ziele für „Kopieren nach / Verschieben nach“    # markiertes Element nach kurzer Pause noch einmal anklicken → umbenennen
    "startMode": "home",        # pc | home | recent | last | custom
    "showExtensions": True,
    "showHidden": False,
    "foldersFirst": True,
    "thumbnails": True,
    "windowInProcess": True,    # neues Fenster / Tab herausziehen im laufenden Programm (schnell)
    "menuShortcuts": True,      # Tastenkürzel in Menüs anzeigen
    "tabDrop": True,            # Dateien auf einen Tab ziehen → Tab wechselt / dorthin ablegen
    "folderPreview": True,      # Ordnersymbol zeigt Bilder aus dem Ordner (große Symbole)
    "keepRunning": True,        # nach dem letzten Fenster unsichtbar weiterlaufen → neue Fenster sofort
    "autostartBackground": True,   # bei der Anmeldung schon im Hintergrund starten
    "spareWindow": True,        # immer ein unsichtbares Fenster vorgebaut halten („Im Ordner anzeigen“ sofort)
    "fm1Target": "window",      # „Im Ordner anzeigen“ aus anderen Programmen: "window" (neues Fenster) / "tab"
    "iconGapX": 24,             # Abstand zwischen Symbolen waagrecht (große Symbole, Galerie-Raster)
    "iconGapY": 8,              # … und senkrecht
    "iconFitAspect": True,
    "uniformTiles": True,       # alle Kacheln gleich hohe Bildfläche – Namen stehen auf einer Linie
    "imageFit": "fit",          # Bilder in der Kachel: fit (ganz, freie Ränder) | bars (schwarze Balken) | fill (Ausschnitt)      # Raster an die Form der Vorschaubilder anpassen (Videoordner: 16:9 statt quadratisch)
    "netThumbnails": False,
    "netMedia": False,          # Länge/Abmessungen/Interpret auch auf Netzlaufwerken (liest jede Datei an)
    "kioCopy": True,
    "copyOwnWindow": True,
    "copyGraphColor": "",       # Tempo-Kurve unter „Mehr Details“ ("" = Akzentfarbe)
    "checkColor": "",           # Kontrollkästchen: Farbe der Markierung ("" = Akzentfarbe)
    "checkStyle": "fill",       # "fill" = gefülltes Kästchen, "check" = klassischer Haken
    "serversCollapsed": True,   # Bereich „Server“ in der Navigation beim Start eingeklappt      # Kopierfenster als eigenständiges Fenster (nicht mit dem Explorer minimiert)
    "copyOnTop": False,         # Kopierfenster immer im Vordergrund
    "taskbarProgress": True,    # Kopierfortschritt auf dem Taskleisten-Symbol            # Netzlaufwerke direkt über KIO kopieren (wie Dolphin; fällt bei Problemen automatisch zurück)
    "updateChannel": "stable",  # Updates: "stable" = nur Releases, "beta" = jede Version auf main
    "updateAuto": True,         # beim Start höchstens einmal am Tag prüfen
    "updateLast": 0,
    "dragExpandDelay": 700,     # ms: Ordner in der Navigation klappt beim Ziehen darüber auf
    "confirmTrash": False,
    "statusBar": True,
    "previewPane": False,
    "viewMode": "details",
    "folderViews": True,
    "expandToFolder": True,
    "personalFolders": True,
    "ctxStyle": "win11",        # Kontextmenü: win11 (kompakt mit Symbolleiste) | classic (alles in einer Liste)
    "ctxItems": "openwith,newtab,pin,terminal,copypath,properties",   # Einträge im Windows-11-Menü    # Navigation: persönliche Ordner direkt oben statt „Start“ und „Schnellzugriff“     # Navigation bis zum geöffneten Ordner aufklappen – wie Windows        # Ansicht (Details/Symbole/Größe) für jeden Ordner einzeln merken – wie Windows
    "iconSize": 112,
    "ctxCustom": "",            # eigene Kontextmenü-Einträge (JSON); leer = Vorgaben (MediaInfo, Kate)
    "serviceMenus": True,
    "ctxWidth": 260,            # Mindestbreite des Kontextmenüs in Pixel
    "pcFolders": True,          # „Dieser PC“: persönliche Ordner über den Laufwerken
    "infoTips": True,           # Infotip beim Drüberfahren (Typ, Größe, Datum)
    "checkBoxes": False,        # Kontrollkästchen zum Markieren
    "folderSizes": True,        # Ordnergröße in der Spalte „Größe“ (im Hintergrund, nicht auf Netzlaufwerken)
    "groupBy": "none",          # Gruppieren nach: none | name | type | date | size
    "neoImageIcons": True,      # Bilddateien mit eigenen Neo11-Symbolen (Formatkürzel)
    "roundCorners": True,       # Fenster mit runden Ecken wie Windows 11 (rahmenloses Fenster, nach Neustart)
    "cornerRadius": 8,
    "scrollAlpha": 35,          # Helligkeit des Scrollbalkens (Deckkraft in %)
    "scrollWidth": 6,
    "scrollWidthHover": 12,
    "scrollAlwaysWide": False,
    "scrollAutoHide": True,     # Scrollbalken nur beim Scrollen/Überfahren zeigen (wie Windows 11)
    "scrollOverlay": True,      # Scrollleiste über dem Inhalt (ohne eigenen Streifen, wie Windows 11)
    "tabStyle": "merged",       # aktiver Tab: "merged" (geht wie bei Windows 11 in die Leiste über) / "tile" (bisher)
    "tabRadius": 8,             # Eckenradius der Tabs
    "tabLook": "plain",         # verschmolzene Tabs: "plain" = alles eine Fläche, aktiver Tab nur durch Schrift + Strich;
                                # "lift" = Tab + Leisten darunter leicht heller; "flat" = nur der Tab leicht heller;
                                # "dark" = Tabstreifen abgedunkelt (Windows 11)
    "tabMinWidth": 130,
    "tabMaxWidth": 230,
    "tabHeight": 32,
    "tabFont": 0,               # 0 = wie überall
    "tabClose": "always",       # always | hover | active
    "tabIcons": True,
    "tabShrink": True,
    "gearPos": "cmdbar",        # cmdbar | title | status | off
    "searchIcon": "neo",        # neo | theme | off
    "searchBg": "", "searchFocusBg": "", "searchBorder": "", "searchRadius": 5,
    "addrLikeSearch": False,
    "addrBg": "", "addrFocusBg": "", "addrBorder": "", "addrRadius": 5,
    "sidebarTop": 6, "sidebarLeft": 4, "sidebarBottom": 6, "sidebarRow": 0,
    "barHeight": 13, "barRadius": 0, "barColor": "silver", "barCustom": "#26a0da",
    "barFullColor": "", "barFullAt": 90, "barWarn": False, "barWarnColor": "", "barWarnAt": 75,
    "barBg": "", "barGradient": False,
    # Balken im Kopierfenster
    "copyBarHeight": 8, "copyFileBarHeight": 4, "copyBarRound": True, "copyBarColor": "", "copyFileBarColor": "",
    "copyVerifyColor": "", "copyBarBg": "", "copyBarLikeDrive": False, "copyGraph": True,
    "startFolder": "",
    "newTabMode": "start",      # start | pc | home | same
    "folderTemplates": True,    # Ordnertypen (Videos, Bilder …) mit eigener Standardansicht
    "detailsZoom": True,        # Strg+Mausrad/Regler: Details erst größer, dann nächste Ansicht
    "detailsZoomLevel": 0,
    "viewGallery": True, "viewColumns": True, "viewTimeline": True,
    "dragHint": True,
    "thumbPlaceholder": True,
    "previewWidth": 320,
    "monoSmallIcons": False,
    "previewInfo": "full",      # full | compact | off – Infos unter der Vorschau
    "previewAutoplay": False,
    "previewPlayer": True,
    "glassBackend": "wayland",  # wayland (KWindowEffects, direkt) | xwayland (bisheriger Weg über X11)      # Videos/Musik in der Vorschau abspielbar (QtMultimedia)    # kleine Win11-Symbole als einfarbige Striche (statt farbig)
    "sliderTrack": "", "sliderFill": "", "sliderHandle": "", "sliderHandleSize": 12, "sliderWidth": 120,
    "sliderAll": False,   # ruhige Fläche statt großem Dateisymbol, bis das Vorschaubild da ist
    "recentTrack": True,
    "optionsPreview": False,
    "searchViewMode": "details",
    "extraCols": "",            # sichtbare Zusatzspalten (Nummern, kommagetrennt)       # Aktionen aus KDE-Dienstmenüs (kio/servicemenus) anzeigen – wie in Dolphin
}

CTX_CUSTOM_DEFAULT = [
    {"name": "Mit MediaInfo öffnen", "cmd": "mediainfo-gui %F", "types": "audio/*;video/*", "icon": "mediainfo"},
    {"name": "Mit Kate öffnen", "cmd": "kate %F",
     "types": "text/*;application/json;application/xml;application/x-shellscript;application/x-desktop", "icon": "kate"},
]

ACCENTS = {  # Name, Farbe auf dunklem Grund, Farbe auf hellem Grund – Werte wie in NeoNote
    "silver": ("Silber (Neo11)", "#a8a8a8", "#7a7a7a"),
    "blue": ("Blau", "#3d8fe0", "#1f6fc0"),
    "teal": ("Türkis", "#1fb5ad", "#0f8a84"),
    "green": ("Grün", "#43b05c", "#2a8a40"),
    "gold": ("Gold", "#d4a72c", "#9a7410"),
    "orange": ("Orange", "#f08a24", "#c06010"),
    "red": ("Rot", "#e5484d", "#c42b30"),
    "pink": ("Pink", "#e84393", "#c02270"),
    "purple": ("Violett", "#8e6cf0", "#6a48d0"),
    "white": ("Weiß", "#eef0f3", "#5c6470"),
}

BACKGROUNDS = [  # Wert für bgColor, Name, Farbe – "" = Neo11-Standard, "light" = helles Design
    ("", "Neo11 (Standard)", "#1f1f1f"), ("#14171c", "Graphit", "#14171c"), ("#1f2023", "Anthrazit", "#1f2023"),
    ("#0e1322", "Mitternacht", "#0e1322"), ("#252a33", "Schiefer", "#252a33"), ("#030303", "Schwarz", "#030303"),
    ("#1d1520", "Aubergine", "#1d1520"), ("#0f1a15", "Wald", "#0f1a15"), ("light", "Hell", "#f3f3f3"),
]


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t)).name()


def tinted_colors(base, bg, light):
    """Flächenfarben aus einer Hintergrundfarbe ableiten (wie die Hintergründe in NeoNote)."""
    c = dict(base)
    if light:
        c.update(window=bg, side=bg, strip=_mix(bg, "#000000", 0.05), bar=_mix(bg, "#ffffff", 0.5))
        return c
    w = lambda t: _mix(bg, "#ffffff", t)  # noqa: E731
    c.update(window=bg, side=bg, strip=_mix(bg, "#000000", 0.15), bar=w(0.05), base=_mix(bg, "#000000", 0.08),
             field=w(0.09), fieldBorder=w(0.14), fieldFocus=_mix(bg, "#000000", 0.08), border=w(0.1),
             menu=w(0.07), menuBorder=w(0.15), button=w(0.1), buttonBorder=w(0.17), buttonHover=w(0.14))
    return c


def neonote_colors():
    """Akzent und Hintergrund aus NeoNote lesen (nur lesen – NeoNote wird nicht verändert)."""
    files = [QSettings("NeoNote", "NeoNote").fileName()]
    files += [str(p) for p in Path.home().glob(".var/app/*/config/NeoNote/NeoNote.conf")]
    for f in files:
        if not os.path.isfile(f):
            continue
        st = QSettings(f, QSettings.IniFormat)
        acc, bg = st.value("theme/accent", ""), st.value("theme/bg", "")
        if QColor(str(acc)).isValid() or QColor(str(bg)).isValid():
            return (str(acc) if QColor(str(acc)).isValid() else None, str(bg) if QColor(str(bg)).isValid() else None)
    return None, None


class SwatchRow(QWidget):
    """Runde Farbfelder wie in NeoNote ▸ Darstellung – gewähltes Feld mit Ring, „…“ für eigene Farbe."""

    def __init__(self, items, current, pick, custom=None):
        super().__init__()
        self.items, self.current, self.pick, self.custom = items, current, pick, custom
        self.hover = -1
        self.D, self.G = 26, 8
        self.setMouseTracking(True)
        n = len(items) + (1 if custom else 0)
        self.setFixedSize(n * (self.D + self.G) + 4, self.D + 8)

    def _rect(self, i):
        return QRectF(4 + i * (self.D + self.G), 4, self.D, self.D)

    def _at(self, pos):
        for i in range(len(self.items) + (1 if self.custom else 0)):
            if self._rect(i).adjusted(-3, -3, 3, 3).contains(QPointF(pos)):
                return i
        return -1

    def set_current(self, value):
        self.current = value
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        known = [v for v, _l, _c in self.items]
        for i, (value, _label, color) in enumerate(self.items):
            self._dot(p, i, QColor(color), value == self.current)
        if self.custom:
            i = len(self.items)
            cur = self.current not in known
            r = self._rect(i)
            col = QColor(self.custom()) if cur else None
            if col is not None and col.isValid():
                self._dot(p, i, col, True)
            else:
                p.setPen(QPen(QColor(150, 150, 150, 200 if self.hover == i else 140), 1.2))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(r.adjusted(1, 1, -1, -1))
            p.setPen(QColor("#1c1c1c") if col is not None and col.lightness() > 150 else QColor("#e6e6e6"))
            f = p.font()
            f.setBold(True)
            p.setFont(f)
            p.drawText(r, Qt.AlignCenter, "…")
        p.end()

    def _dot(self, p, i, col, sel):
        r = self._rect(i)
        if sel:
            p.setPen(QPen(QColor(self.palette().color(QPalette.WindowText)), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(r.adjusted(-3, -3, 3, 3))
        p.setPen(QPen(QColor(128, 128, 128, 120), 1))
        p.setBrush(col)
        d = 0 if self.hover == i or sel else 2
        p.drawEllipse(r.adjusted(d, d, -d, -d))

    def mouseMoveEvent(self, e):
        i = self._at(e.position().toPoint())
        if i != self.hover:
            self.hover = i
            n = len(self.items)
            self.setToolTip(self.items[i][1] if 0 <= i < n else ("Eigene Farbe …" if i == n else ""))
            self.update()

    def leaveEvent(self, _e):
        self.hover = -1
        self.update()

    def mouseReleaseEvent(self, e):
        i = self._at(e.position().toPoint())
        if 0 <= i < len(self.items):
            self.pick(self.items[i][0])
        elif i == len(self.items) and self.custom:
            start = QColor(self.custom() or "#3d8fe0")
            col = QColorDialog.getColor(start, self, "Eigene Farbe")
            if col.isValid():
                self.pick(None, col.name())


DARK = dict(strip="#1a1a1a", window="#1f1f1f", bar="#272727", side="#1f1f1f", base="#1c1c1c", field="#2f2f2f",
            fieldBorder="#3a3a3a", fieldFocus="#1c1c1c", text="#e6e6e6", textStrong="#ffffff", textDim="#b5b5b5",
            textOff="#6b6b6b", hover="rgba(255,255,255,0.06)", hover2="rgba(255,255,255,0.11)", border="#333333",
            menu="#2b2b2b", menuBorder="#3c3c3c", scroll="#4a4a4a", scrollHover="#7a7a7a", button="#333333",
            buttonBorder="#444444", buttonHover="#3d3d3d")
LIGHT = dict(strip="#e9e9e9", window="#f3f3f3", bar="#f9f9f9", side="#f9f9f9", base="#ffffff", field="#ffffff",
             fieldBorder="#d4d4d4", fieldFocus="#ffffff", text="#1b1b1b", textStrong="#000000", textDim="#5c5c5c",
             textOff="#a3a3a3", hover="rgba(0,0,0,0.045)", hover2="rgba(0,0,0,0.085)", border="#e3e3e3",
             menu="#fbfbfb", menuBorder="#d9d9d9", scroll="#c4c4c4", scrollHover="#8f8f8f", button="#fdfdfd",
             buttonBorder="#d0d0d0", buttonHover="#f0f0f0")

ROW_HEIGHTS = {"compact": (24, 26), "normal": (28, 30), "spacious": (34, 36)}  # Liste, Seitenleiste

STYLE = """
QDialog { background: %(window)s; color: %(text)s; }
QMainWindow { background: %(mainwin)s; color: %(text)s; }
QWidget#central { background: %(central)s; color: %(text)s; border: %(cborder)s; }
QWidget { color: %(text)s; font-size: %(font)spt; }
QWidget#tabstrip { background: %(stripbg)s; }
QWidget#topbar, QWidget#commandbar { background: %(bar)s; }
QWidget#commandbar { border-bottom: 1px solid %(divider)s; }
QTabBar#tabs { background: transparent; }
QTabBar#tabs::tab { background: transparent; color: %(textDim)s; padding: %(tabpad)spx 6px %(tabpad)spx 12px; margin: 6px 1px 0 1px;
    border-top-left-radius: %(tabrad)spx; border-top-right-radius: %(tabrad)spx;
    font-size: %(tabfont)spt; }
QTabBar#tabs::tab:hover { background: %(hover)s; color: %(text)s; }
QTabBar#tabs::tab:selected { background: %(tabsel)s; color: %(text)s; }
QTabBar#tabs QToolButton { background: %(strip)s; border-radius: 4px; }
QTabBar#tabs QToolButton#tabclose { padding: 0; border-radius: 4px; font-size: 8pt; min-width: 18px; max-width: 18px;
    min-height: 18px; max-height: 18px; color: %(textDim)s; background: transparent; }
QTabBar#tabs QToolButton#tabclose:hover { background: %(hover2)s; color: %(text)s; }
QToolButton#newtab { margin-top: 6px; padding: 4px; }
QToolButton#winbtn { border: none; border-radius: 0; padding: 0; min-width: 46px; max-width: 46px; min-height: 36px; }
QToolButton#winbtn:hover { background: %(hover2)s; }
QToolButton#winclose { border: none; border-radius: 0; padding: 0; min-width: 46px; max-width: 46px; min-height: 36px; }
QToolButton#winclose:hover { background: #c42b1c; color: #ffffff; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 4px 7px; color: %(text)s; }
QToolButton:hover { background: %(hover)s; }
QToolButton:pressed, QToolButton:checked { background: %(hover2)s; }
QToolButton:disabled { color: %(textOff)s; }
QToolButton::menu-indicator { image: none; width: 0; }
QLineEdit { background: %(field)s; border: 1px solid %(fieldBorder)s; border-radius: 5px; padding: 5px 8px;
    selection-background-color: %(accentStrong)s; selection-color: #ffffff; }
QLineEdit:focus { border: 1px solid %(accent)s; background: %(fieldFocus)s; }
QWidget#breadcrumb { background: %(addrbg)s; border: 1px solid %(addrborder)s; border-radius: %(addrradius)spx; }
QWidget#breadcrumb QLineEdit { border-radius: %(addrradius)spx; }
QWidget#breadcrumb QLineEdit:focus { background: %(addrfocus)s; }
QLineEdit#search { background: %(searchbg)s; border: 1px solid %(searchborder)s; border-radius: %(searchradius)spx; }
QLineEdit#search:focus { background: %(searchfocus)s; border: 1px solid %(accent)s; }
QWidget#breadcrumb QToolButton { padding: 3px 5px; border-radius: 4px; }
QWidget#breadcrumb QToolButton:disabled { color: %(text)s; }
QLabel#crumbsep, QLabel#dim { color: %(textDim)s; }
QTreeWidget#sidebar { background: %(side)s; border: none; outline: 0; padding: %(sbtop)spx 4px %(sbbottom)spx %(sbleft)spx; }
QTreeWidget#sidebar::item { border-radius: 5px; padding-left: 2px; }
QTreeWidget#sidebar::item:hover { background: %(hover)s; }
QTreeWidget#sidebar::item:selected { background: %(sel)s; color: %(textStrong)s; }
QTreeWidget#sidebar::branch, QTreeWidget#sidebar::branch:selected, QTreeWidget#sidebar::branch:hover { background: transparent; border: none; image: none; }
QTreeView#details, QListView#icons { background: %(base)s; border: none; outline: 0; }
QTreeView#details::item { height: %(row)spx; border: none; }
QTreeView#details::item:hover, QListView#icons::item:hover { background: %(hover)s; }
QTreeView#details::item:selected, QListView#icons::item:selected { background: %(sel)s; color: %(textStrong)s; }
QTreeView#details[dimsel="true"]::item:selected { background: %(selDim)s; color: %(text)s; }
QListView#icons[dimsel="true"]::item:selected { background: %(selDim)s; color: %(text)s; border: 1px solid %(selDimEdge)s; }
QListView#icons::item { border-radius: 6px; padding: 4px; }
QColumnView#columns, QColumnView#columns QListView { background: %(base)s; border: none; outline: 0; }
QColumnView#columns QListView { border-right: 1px solid %(divider)s; }
QColumnView#columns QListView::item { min-height: %(row)spx; border-radius: 5px; padding: 0 4px; }
QColumnView#columns QListView::item:hover { background: %(hover)s; }
QColumnView#columns QListView::item:selected { background: %(sel)s; color: %(textStrong)s; }
QListWidget#timelinejump { background: transparent; border: none; outline: 0; padding-top: 8px; }
QListWidget#timelinejump::item { padding: 4px 8px; border-radius: 4px; color: %(textDim)s; }
QListWidget#timelinejump::item:hover { background: %(hover)s; color: %(text)s; }
QListWidget#timelinejump::item:selected { background: %(sel)s; color: %(textStrong)s; }
QHeaderView { background: %(base)s; }
QHeaderView::section { background: %(base)s; color: %(textDim)s; border: none; border-right: 1px solid %(border)s; padding: 5px 8px; }
QHeaderView::section:hover { background: %(hover)s; }
QSplitter::handle:horizontal { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 transparent, stop:0.39 transparent,
    stop:0.4 %(divider)s, stop:0.6 %(divider)s, stop:0.61 transparent, stop:1 transparent); }
QSplitter::handle:horizontal:hover { background: %(accent)s; }
QListWidget#drives, QListWidget#pcfolders { background: %(base)s; border: none; outline: 0; }
QListWidget#pcfolders::item { border-radius: 6px; padding: 4px; }
QListWidget#pcfolders::item:hover { background: %(hover)s; }
QListWidget#pcfolders::item:selected { background: %(sel)s; color: %(text)s; }
QListWidget#pcfolders[dimsel="true"]::item:selected { background: %(selDim)s; border: 1px solid %(selDimEdge)s; }
QLabel#section { font-weight: bold; padding: 6px 2px 2px 2px; }
QWidget#drivespage { background: %(base)s; }
QWidget#statusbar { background: %(statusbg)s; }
QWidget#statusbar QLabel { color: %(textDim)s; }
QWidget#preview { background: %(side)s; }
QPlainTextEdit { background: %(base)s; border: 1px solid %(border)s; border-radius: 6px; padding: 4px; }
QMenu { background: %(menu)s; border: 1px solid %(menuBorder)s; border-radius: 8px; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 10px; border-radius: 4px; }
QMenu QToolButton#ctxbtn { border: none; border-radius: 5px; padding: 6px; background: transparent; }
QMenu QToolButton#ctxbtn:hover { background: %(hover2)s; }
QMenu QToolButton#ctxbtn:disabled { opacity: 0.4; }
QMenu::item:selected { background: %(hover2)s; }
QMenu::item:disabled { color: %(textOff)s; }
QMenu::separator { height: 1px; background: %(menuBorder)s; margin: 4px 6px; }
QMenu#ctx { min-width: %(ctxw)spx; }
QToolTip { background: %(menu)s; color: %(text)s; border: 1px solid %(menuBorder)s; padding: 4px; }
QScrollBar:vertical { background: transparent; width: %(sbw)spx; margin: 2px; }
QScrollBar:vertical:hover { width: %(sbwh)spx; }
QScrollBar::handle:vertical { background: %(scroll)s; border-radius: %(sbr)spx; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: %(scrollHover)s; border-radius: %(sbrh)spx; }
QScrollBar::handle:vertical:pressed { background: %(scrollPress)s; }
QScrollBar[neoshow="true"]::handle:vertical, QScrollBar[neoshow="true"]::handle:horizontal,
QScrollBar:vertical:hover::handle:vertical, QScrollBar:horizontal:hover::handle:horizontal { background: %(scrollShown)s; }
QScrollBar[neoshow="true"]::handle:vertical:hover, QScrollBar[neoshow="true"]::handle:horizontal:hover { background: %(scrollHover)s; }
QScrollBar:horizontal { background: transparent; height: %(sbw)spx; margin: 2px; }
QScrollBar:horizontal:hover { height: %(sbwh)spx; }
QScrollBar::handle:horizontal { background: %(scroll)s; border-radius: %(sbr)spx; min-width: 30px; }
QScrollBar::handle:horizontal:hover { background: %(scrollHover)s; border-radius: %(sbrh)spx; }
QScrollBar::handle:horizontal:pressed { background: %(scrollPress)s; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QPushButton { background: %(button)s; border: 1px solid %(buttonBorder)s; border-radius: 5px; padding: 6px 14px; }
QPushButton:hover { background: %(buttonHover)s; }
QPushButton:default { border: 1px solid %(accent)s; }
QComboBox, QSpinBox { background: %(field)s; border: 1px solid %(fieldBorder)s; border-radius: 5px; padding: 4px 8px; min-height: 20px; }
QComboBox:hover, QSpinBox:hover { border: 1px solid %(accent)s; }
QComboBox QAbstractItemView { background: %(menu)s; border: 1px solid %(menuBorder)s; outline: 0;
    selection-background-color: %(sel)s; selection-color: %(textStrong)s; }
QTabWidget::pane { border: 1px solid %(border)s; border-radius: 8px; top: -1px; background: %(window)s; }
QTabWidget QTabBar::tab { background: transparent; padding: 7px 14px; border: none; border-bottom: 2px solid transparent; color: %(textDim)s; }
QTabWidget QTabBar::tab:selected { color: %(text)s; border-bottom: 2px solid %(accent)s; }
QTabWidget QTabBar::tab:hover { color: %(text)s; }
QCheckBox { spacing: 8px; }
QProgressBar { background: %(field)s; border: none; border-radius: 3px; height: 6px; text-align: center; }
QProgressBar::chunk { background: %(accent)s; border-radius: 3px; }
"""



_LIGHT_ICON_CACHE = {}


def light_icon(*names):
    """Symbol aus dem hellen Breeze-Thema (für helle Listen bei dunklem Design).
    Silberne Neo11-Symbole wären auf weißem Grund kaum zu sehen; gelbe Ordner behalten wir."""
    for n in names:
        if not n:
            continue
        if n.startswith("folder") and not QIcon.fromTheme(n).isNull():
            return QIcon.fromTheme(n)
        if n in _LIGHT_ICON_CACHE:
            return _LIGHT_ICON_CACHE[n]
        for base in [Path(p) / "breeze" for p in QIcon.themeSearchPaths()] + [Path("/usr/share/icons/breeze")]:
            for sub in ("places", "devices", "apps", "actions", "mimetypes", "status"):
                for size in ("32", "22", "48", "64", "16"):
                    p = base / sub / size / f"{n}.svg"
                    if p.exists():
                        ic = QIcon(str(p))
                        _LIGHT_ICON_CACHE[n] = ic
                        return ic
    return theme_icon(*names)

def tinted_icon(icon, color, size=32):
    """Symbol einfarbig einfärben (z. B. Neo11-Silber)."""
    pm = icon.pixmap(size, size)
    if pm.isNull():
        return icon
    out = QPixmap(pm.size())
    out.setDevicePixelRatio(pm.devicePixelRatio())
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(color))
    p.end()
    return QIcon(out)


def sel_dim(sel):
    """Blasse Markierung für Listen ohne Fokus (wie Windows: grau statt kräftig)."""
    m = re.match(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", str(sel).replace(" ", ""))
    if m:
        r, g, b, a = m.groups()
        grey = (int(r) + int(g) + int(b)) // 3
        return f"rgba({grey},{grey},{grey},{float(a) * 0.4:.3f})"
    q = QColor(sel)
    q.setAlphaF(q.alphaF() * 0.5)
    return f"rgba({q.red()},{q.green()},{q.blue()},{q.alphaF():.3f})"


def hex_rgba(hexcolor, alpha):
    c = QColor(hexcolor)
    return f"rgba({c.red()},{c.green()},{c.blue()},{alpha})"


def _icon_from_painter(draw, size=16):
    ic = QIcon()
    for scale in (1, 2, 3):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(scale, scale)
        draw(p)
        p.end()
        pm.setDevicePixelRatio(scale)
        ic.addPixmap(pm)
    return ic


def neo_search_icon(color):
    """Moderne Lupe im Windows-11-Stil: dünner Kreis, kurzer runder Griff."""
    def draw(p):
        p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(2.25, 2.25, 8.5, 8.5))
        p.drawLine(QPointF(9.9, 9.9), QPointF(13.6, 13.6))
    return _icon_from_painter(draw)


def neo_gear_icon(color):
    """Zahnrad: acht runde Zähne, Loch in der Mitte – flach, passend zur Lupe."""
    import math

    def draw(p):
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        cx = cy = 8.0
        pts = []
        for i in range(16):
            ang = math.pi * 2 * i / 16 - math.pi / 16
            r = 7.0 if i % 2 == 0 else 5.4
            for d in (-0.12, 0.12):
                pts.append(QPointF(cx + r * math.cos(ang + d), cy + r * math.sin(ang + d)))
        path.moveTo(pts[0])
        for q in pts[1:]:
            path.lineTo(q)
        path.closeSubpath()
        hole = QPainterPath()
        hole.addEllipse(QPointF(cx, cy), 2.3, 2.3)
        p.setPen(QPen(color, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawPath(hole)
    return _icon_from_painter(draw)


def drag_cursor_pixmap(action):
    """Zeiger beim Ziehen im Neo11-Stil: Pfeil mit kleiner Plakette (+ Kopieren, → Verschieben, ↗ Verknüpfung)."""
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    arrow = [QPointF(1, 1), QPointF(1, 17), QPointF(5, 13), QPointF(8, 20), QPointF(11, 19), QPointF(8, 12), QPointF(13, 12)]
    p.setPen(QPen(QColor("#202020"), 1.2))
    p.setBrush(QColor("#ffffff"))
    p.drawPolygon(arrow)
    badge = QRectF(13, 15, 16, 16)
    p.setPen(QPen(QColor("#ffffff"), 1.2))
    p.setBrush(QColor({Qt.CopyAction: "#26a06a", Qt.MoveAction: "#3b82e6", Qt.LinkAction: "#9358e8"}.get(action, "#3b82e6")))
    p.drawRoundedRect(badge, 4, 4)
    p.setPen(QPen(QColor("#ffffff"), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    c = badge.center()
    if action == Qt.CopyAction:
        p.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 4, c.y()))
        p.drawLine(QPointF(c.x(), c.y() - 4), QPointF(c.x(), c.y() + 4))
    elif action == Qt.MoveAction:
        p.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 4, c.y()))
        p.drawPolyline([QPointF(c.x() + 1, c.y() - 3), QPointF(c.x() + 4, c.y()), QPointF(c.x() + 1, c.y() + 3)])
    else:
        p.drawLine(QPointF(c.x() - 3, c.y() + 3), QPointF(c.x() + 3, c.y() - 3))
        p.drawPolyline([QPointF(c.x() - 1, c.y() - 3), QPointF(c.x() + 3, c.y() - 3), QPointF(c.x() + 3, c.y() + 1)])
    p.end()
    return pm


class ScrollFader(QObject):
    """Scrollbalken wie Windows 11 erst beim Scrollen/Überfahren einblenden, nach kurzer Zeit wieder aus.
    Der Griff wird nur durchsichtig – Platz bleibt, nichts springt."""

    def __init__(self, app):
        super().__init__(app)
        self.enabled = True
        self.timers = {}
        app.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QScrollBar) and not obj.property("neofader"):
            obj.setProperty("neofader", True)
            obj.valueChanged.connect(lambda *_a, b=obj: self.flash(b))
            obj.rangeChanged.connect(lambda *_a, b=obj: self.flash(b, 600))
        return False

    def flash(self, bar, ms=1100):
        if not self.enabled:
            return
        try:
            if not bar.property("neoshow"):
                bar.setProperty("neoshow", True)
                bar.style().unpolish(bar)
                bar.style().polish(bar)
                bar.update()
            t = self.timers.get(id(bar))
            if t is None:
                t = QTimer(bar)
                t.setSingleShot(True)
                t.timeout.connect(lambda b=bar: self._hide(b))
                self.timers[id(bar)] = t
            t.start(ms)
        except RuntimeError:
            pass

    def _hide(self, bar):
        try:
            if bar.isSliderDown():
                self.timers[id(bar)].start(800)
                return
            bar.setProperty("neoshow", False)
            bar.style().unpolish(bar)
            bar.style().polish(bar)
            bar.update()
        except RuntimeError:
            pass


class OverlayBar(QWidget):
    """Selbst gezeichnete, schmale Scrollleiste über dem Inhalt (wie Windows 11): nur der Griff, ohne Schiene.
    Gekoppelt an die (unsichtbare) echte Leiste der Liste."""

    def __init__(self, area, real, orient, win):
        super().__init__(area)
        self.real, self.orient, self.win = real, orient, win
        self.hover = False
        self.drag = None              # (Startposition, Startwert)
        self.shown = False
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fade)
        real.valueChanged.connect(lambda *_: self.flash())
        real.rangeChanged.connect(lambda *_: self.update())

    def flash(self, ms=1100):
        self.shown = True
        self.update()
        self.timer.start(ms)

    def _fade(self):
        if self.drag is not None or self.hover:
            self.timer.start(800)
            return
        self.shown = False
        self.update()

    def active(self):
        return self.real.maximum() > self.real.minimum()

    def _length(self):
        return self.height() if self.orient == Qt.Vertical else self.width()

    def handle_rect(self):
        r = self.real
        L = self._length() - 4
        rng = r.maximum() - r.minimum()
        if rng <= 0 or L <= 0:
            return QRectF()
        page = max(1, r.pageStep())
        hl = max(30.0, L * page / (rng + page))
        hl = min(hl, L)
        pos = 2 + (L - hl) * (r.value() - r.minimum()) / rng
        cfg = self.win.cfg
        w = cfg["scrollWidthHover"] if (self.hover or self.drag is not None or cfg["scrollAlwaysWide"]) else cfg["scrollWidth"]
        w = max(2, min(w, (self.width() if self.orient == Qt.Vertical else self.height()) - 4))
        if self.orient == Qt.Vertical:
            return QRectF(self.width() - w - 2, pos, w, hl)
        return QRectF(pos, self.height() - w - 2, hl, w)

    def paintEvent(self, _e):
        if not self.active():
            return
        c, cfg = self.win.colors, self.win.cfg
        if self.drag is not None:
            col = c.get("scrollPress")
        elif self.hover:
            col = c.get("scrollHover")
        elif self.shown or not cfg["scrollAutoHide"]:
            col = c.get("scrollShown")
        else:
            return
        r = self.handle_rect()
        if r.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(qcolor(col or "rgba(255,255,255,0.35)"))
        rad = min(r.width(), r.height()) / 2
        p.drawRoundedRect(r, rad, rad)

    def enterEvent(self, e):
        self.hover = True
        self.flash(1500)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover = False
        self.update()
        self.timer.start(700)
        super().leaveEvent(e)

    def _coord(self, pos):
        return pos.y() if self.orient == Qt.Vertical else pos.x()

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or not self.active():
            return super().mousePressEvent(e)
        hr = self.handle_rect()
        p = e.position()
        lo, hi = (hr.top(), hr.bottom()) if self.orient == Qt.Vertical else (hr.left(), hr.right())
        if lo - 3 <= self._coord(p) <= hi + 3:          # ganze Breite der Leiste greift den Griff
            self.drag = (self._coord(p), self.real.value())
        else:
            before = self._coord(p) < (hr.top() if self.orient == Qt.Vertical else hr.left())
            self.real.triggerAction(QScrollBar.SliderPageStepSub if before else QScrollBar.SliderPageStepAdd)
        self.flash()
        e.accept()

    def mouseMoveEvent(self, e):
        if self.drag is not None and e.buttons() & Qt.LeftButton:
            r = self.real
            hr = self.handle_rect()
            L = self._length() - 4 - (hr.height() if self.orient == Qt.Vertical else hr.width())
            rng = r.maximum() - r.minimum()
            if L > 0:
                d = self._coord(e.position()) - self.drag[0]
                r.setValue(int(round(self.drag[1] + d * rng / L)))
            e.accept()
            return
        if self.drag is not None:
            self.drag = None
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self.drag = None
        self.update()
        self.timer.start(900)
        e.accept()

    def wheelEvent(self, e):
        QApplication.sendEvent(self.parentWidget().viewport(), e)


class OverlayScroll(QObject):
    """Scrollleisten wie Windows 11: liegen über dem Inhalt statt daneben – kein Streifen, die Liste läuft bis
    an den Rand. Die echten Leisten bleiben unsichtbar (Qt rechnet mit ihnen weiter), sichtbar ist eine eigene,
    selbst gezeichnete Leiste darüber."""

    def __init__(self, area, win):
        super().__init__(area)
        self.area, self.win = area, win
        self.policies = (area.verticalScrollBarPolicy(), area.horizontalScrollBarPolicy())
        self.bars = {}
        for orient, real in ((Qt.Vertical, area.verticalScrollBar()), (Qt.Horizontal, area.horizontalScrollBar())):
            ov = OverlayBar(area, real, orient, win)
            real.rangeChanged.connect(lambda *_: QTimer.singleShot(0, self.place))
            self.bars[orient] = ov
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.installEventFilter(self)
        area.viewport().installEventFilter(self)
        QTimer.singleShot(0, self.place)

    def detach(self):
        for ov in self.bars.values():
            ov.hide()
            ov.deleteLater()
        self.bars = {}
        try:
            self.area.setVerticalScrollBarPolicy(self.policies[0])
            self.area.setHorizontalScrollBarPolicy(self.policies[1])
            self.area.removeEventFilter(self)
            self.area.viewport().removeEventFilter(self)
        except RuntimeError:
            pass

    def place(self):
        try:
            g = self.area.viewport().geometry()
        except RuntimeError:
            return
        cfg = self.win.cfg
        thick = max(cfg["scrollWidth"], cfg["scrollWidthHover"]) + 6      # Greiffläche (unsichtbar breiter)
        vb, hb = self.bars.get(Qt.Vertical), self.bars.get(Qt.Horizontal)
        if vb is not None:
            on = vb.active() and self.policies[0] != Qt.ScrollBarAlwaysOff
            vb.setGeometry(g.right() + 1 - thick, g.top(), thick, g.height())
            vb.setVisible(on)
            if on:
                vb.raise_()
        if hb is not None:
            on = hb.active() and self.policies[1] != Qt.ScrollBarAlwaysOff
            right = g.width() - (thick if vb is not None and vb.isVisible() else 0)
            hb.setGeometry(g.left(), g.bottom() + 1 - thick, max(10, right), thick)
            hb.setVisible(on)
            if on:
                hb.raise_()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            QTimer.singleShot(0, self.place)
        return False


def overlay_scrollbars(win):
    """Überlagernde Scrollleisten in den Listen des Fensters ein- bzw. ausschalten."""
    from PySide6.QtWidgets import QAbstractScrollArea
    on = bool(win.cfg["scrollOverlay"])
    for area in win.centralWidget().findChildren(QAbstractScrollArea):
        if isinstance(area, QColumnView) or isinstance(area.parentWidget(), QColumnView):
            continue
        cur = getattr(area, "_overlay", None)
        if cur is None and area.verticalScrollBarPolicy() == Qt.ScrollBarAlwaysOff \
                and area.horizontalScrollBarPolicy() == Qt.ScrollBarAlwaysOff:
            continue                                   # bewusst ohne Leisten (z. B. Laufwerkslisten)
        if on and cur is None:
            area._overlay = OverlayScroll(area, win)
        elif not on and cur is not None:
            cur.detach()
            area._overlay = None
        elif cur is not None:
            cur.place()


def style_extras(cfg, light, font):
    """Werte für das Stylesheet aus den Optionen: Scrollbalken, Tabs, Seitenleiste."""
    a = max(0.05, min(0.95, cfg["scrollAlpha"] / 100))
    base = "0,0,0" if light else "255,255,255"
    w, wh = cfg["scrollWidth"], max(cfg["scrollWidth"], cfg["scrollWidthHover"])
    if cfg["scrollAlwaysWide"]:
        w = wh
    pad = max(2, (cfg["tabHeight"] - 18) // 2)
    shown = f"rgba({base},{a:.2f})"
    return dict(scroll="transparent" if cfg["scrollAutoHide"] else shown, scrollShown=shown,
                scrollHover=f"rgba({base},{min(0.95, a + 0.2):.2f})",
                scrollPress=f"rgba({base},{min(0.98, a + 0.35):.2f})", sbw=w + 4, sbwh=wh + 4,
                sbr=max(1, w // 2), sbrh=max(1, wh // 2),
                tabmin=cfg["tabMinWidth"], tabmax=max(cfg["tabMinWidth"], cfg["tabMaxWidth"]), tabpad=pad,
                tabfont=cfg["tabFont"] or font,
                sbtop=cfg["sidebarTop"], sbleft=cfg["sidebarLeft"], sbbottom=cfg["sidebarBottom"])


def checkbox_qss(cfg, c):
    """Kontrollkästchen im Neo-Look: kräftiger Rahmen, angehakt = Feld in frei wählbarer Farbe
    (statt kleinem Haken). Gilt für alle Kästchen – Optionen, Kopierfenster, Dialoge und Listen."""
    col = QColor(cfg["checkColor"] or c.get("accent") or "#a8a8a8")
    if not col.isValid():
        col = QColor("#a8a8a8")
    edge = QColor(c.get("textDim") or "#999999")
    d = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "neoexplorer" / "check"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return ""
    hexc, hexe = col.name(), edge.name()
    style = cfg["checkStyle"]
    inner = (f'<rect x="4" y="4" width="10" height="10" rx="2.2" fill="{hexc}"/>' if style == "fill" else
             f'<path d="M4.6 9.3 L7.6 12.2 L13.6 5.8" fill="none" stroke="{hexc}" stroke-width="2.1" '
             f'stroke-linecap="round" stroke-linejoin="round"/>')
    files = {
        "off": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="none" stroke="{hexe}" stroke-width="1.6"/>',
        "on": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="none" stroke="{hexc}" stroke-width="1.6"/>' + inner,
        "mid": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="none" stroke="{hexc}" stroke-width="1.6"/>'
               f'<rect x="4.5" y="7.8" width="9" height="2.4" rx="1.2" fill="{hexc}"/>',
        "offdis": f'<rect x="1" y="1" width="16" height="16" rx="4" fill="none" stroke="{hexe}" stroke-opacity="0.4" stroke-width="1.6"/>',
        "ondis": (f'<g opacity="0.45"><rect x="1" y="1" width="16" height="16" rx="4" fill="none" stroke="{hexc}" '
                  f'stroke-width="1.6"/>{inner}</g>'),
    }
    paths = {}
    for k, body in files.items():
        f = d / f"{k}-{style}-{hexc[1:]}-{hexe[1:]}.svg"
        if not f.exists():
            try:
                f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 18 18">{body}</svg>')
            except OSError:
                return ""
        paths[k] = f.as_posix()
    rules = []
    for sel in ("QCheckBox::indicator", "QAbstractItemView::indicator", "QGroupBox::indicator"):
        rules.append(f"{sel} {{ width: 18px; height: 18px; }}")
        rules.append(f"{sel}:unchecked {{ image: url({paths['off']}); }}")
        rules.append(f"{sel}:checked {{ image: url({paths['on']}); }}")
        rules.append(f"{sel}:indeterminate {{ image: url({paths['mid']}); }}")
        rules.append(f"{sel}:unchecked:disabled {{ image: url({paths['offdis']}); }}")
        rules.append(f"{sel}:checked:disabled {{ image: url({paths['ondis']}); }}")
    return "\n".join(rules)


def slider_qss(cfg, c):
    """Schieberegler im Windows-11-Stil (dünne Schiene, runder Griff); Farben einstellbar."""
    def css(v, fallback):
        if not v:
            return fallback
        q = qcolor(v)
        return f"rgba({q.red()},{q.green()},{q.blue()},{q.alphaF():.3f})"
    # Standard wie die Ansichts-Knöpfe daneben: gedämpftes Grau, heller Griff ohne dunklen Ring
    dim = QColor(c["textDim"])
    txt = QColor(c["text"])
    track = css(cfg["sliderTrack"], f"rgba({dim.red()},{dim.green()},{dim.blue()},0.30)")
    fill = css(cfg["sliderFill"], f"rgba({dim.red()},{dim.green()},{dim.blue()},0.85)")
    handle = css(cfg["sliderHandle"], txt.name())
    edge = f"rgba({dim.red()},{dim.green()},{dim.blue()},0.55)"
    h = max(8, min(24, cfg["sliderHandleSize"]))
    sels = ["QSlider"] if cfg["sliderAll"] else ["QSlider#zoom", "QSlider#seek"]
    w = cfg["sliderWidth"]
    hover = txt.lighter(115).name() if txt.lightness() > 128 else txt.darker(130).name()

    def each(sub):
        return ", ".join(f"{x}{sub}" for x in sels)
    return (f"QSlider#zoom {{ min-width: {w}px; max-width: {w}px; }}\n"
            f"{each('::groove:horizontal')} {{ height: 3px; background: {track}; border-radius: 1px; }}\n"
            f"{each('::sub-page:horizontal')} {{ background: {fill}; border-radius: 1px; }}\n"
            f"{each('::add-page:horizontal')} {{ background: {track}; border-radius: 1px; }}\n"
            f"{each('::handle:horizontal')} {{ background: {handle}; border: 1px solid {edge}; width: {h - 2}px; "
            f"height: {h - 2}px; margin: -{(h - 3) // 2 + 1}px 0; border-radius: {h // 2}px; }}\n"
            f"{each('::handle:horizontal:hover')} {{ background: {hover}; }}\n")


def field_styles(cfg, c):
    """Such- und Adressfeld: Standard wie bisher (Werte aus dem Design), eigene Farben optional."""
    def css(v, fallback):
        if not v:
            return fallback
        q = qcolor(v)
        return f"rgba({q.red()},{q.green()},{q.blue()},{q.alphaF():.3f})"
    out = dict(searchbg=css(cfg["searchBg"], c["topfield"]), searchborder=css(cfg["searchBorder"], c["topborder"]),
               searchfocus=css(cfg["searchFocusBg"], c["fieldFocus"]), searchradius=cfg["searchRadius"])
    if cfg["addrLikeSearch"]:
        out.update(addrbg=out["searchbg"], addrborder=out["searchborder"], addrfocus=out["searchfocus"],
                   addrradius=out["searchradius"])
    else:
        out.update(addrbg=css(cfg["addrBg"], c["topfield"]), addrborder=css(cfg["addrBorder"], c["topborder"]),
                   addrfocus=css(cfg["addrFocusBg"], c["fieldFocus"]), addrradius=cfg["addrRadius"])
    return out


def human_size(n):
    return LOCALE.formattedDataSize(n, 1, QLocale.DataSizeTraditionalFormat)



# ── Ablegen aus anderen Programmen (Ark, Browser, Netzwerk, Flatpak) ─────────

ARK_SERVICE = "application/x-kde-ark-dndextract-service"
ARK_PATH = "application/x-kde-ark-dndextract-path"
PORTAL_MIME = "application/vnd.portal.filetransfer"


def drop_kind(md):
    """Was wurde abgelegt? 'ark', 'files', 'portal', 'image', 'text' oder None."""
    if md is None:
        return None
    if md.hasFormat(ARK_SERVICE) and md.hasFormat(ARK_PATH):
        return "ark"
    if md.hasUrls() and any(not u.isEmpty() for u in md.urls()):
        return "files"
    if md.hasFormat(PORTAL_MIME):
        return "portal"
    if md.hasImage():
        return "image"
    if md.hasText() and md.text().strip():
        return "text"
    return None


def can_accept_drop(md):
    return drop_kind(md) is not None


def ark_extract_to(md, target):
    """Ark entpackt die herausgezogenen Dateien selbst in den Zielordner (wie bei Dolphin)."""
    service = bytes(md.data(ARK_SERVICE)).decode(errors="replace").strip()
    path = bytes(md.data(ARK_PATH)).decode(errors="replace").strip()
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusInterface
        iface = QDBusInterface(service, path, "org.kde.ark.DndExtract", QDBusConnection.sessionBus())
        if iface.isValid():
            iface.asyncCall("extractSelectedFilesTo", target)
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        subprocess.Popen(["busctl", "--user", "call", service, path, "org.kde.ark.DndExtract",
                          "extractSelectedFilesTo", "s", target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False


def portal_files(md):
    """Dateien aus einem Flatpak-Programm über das XDG-Portal abholen."""
    key = bytes(md.data(PORTAL_MIME)).decode(errors="replace").strip("\0 \n")
    if not key:
        return []
    try:
        r = subprocess.run(["busctl", "--user", "--json=short", "call", "org.freedesktop.portal.Documents",
                            "/org/freedesktop/portal/documents", "org.freedesktop.portal.FileTransfer",
                            "RetrieveFiles", "sa{sv}", key, "0"], capture_output=True, text=True, timeout=20)
        data = json.loads(r.stdout or "{}").get("data", [[]])
        return [p for p in (data[0] if data else []) if os.path.exists(p)]
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


def unique_path(folder, name):
    """„Name (2).ext“ wie im Windows-Explorer, falls „Name.ext“ schon existiert."""
    target = os.path.join(folder, name)
    if not os.path.lexists(target):
        return target
    p = Path(name)
    stem, suffix = (p.stem, p.suffix) if not p.name.startswith(".") or p.suffix else (p.name, "")
    i = 2
    while True:
        cand = os.path.join(folder, f"{stem} ({i}){suffix}")
        if not os.path.lexists(cand):
            return cand
        i += 1


ICON_PREFS = {"neoNav": False}


def icon_theme_installed(name):
    return name in installed_icon_themes()


def installed_icon_themes():
    paths = QIcon.themeSearchPaths() + [str(Path.home() / ".local/share/icons"), str(Path.home() / ".icons"),
                                         "/usr/share/icons", "/usr/local/share/icons"]
    out = []
    for p in paths:
        try:
            for d in os.listdir(p):
                if d not in out and os.path.isfile(os.path.join(p, d, "index.theme")):
                    out.append(d)
        except OSError:
            pass
    return out


def find_win11_theme(light):
    """Win11-Symbolpaket finden – Name je nach Installation „Win11-dark“, „Win11-default-dark“ usw."""
    themes = [t for t in installed_icon_themes() if t.lower().startswith("win11")]
    if not themes:
        return None
    dark = [t for t in themes if "dark" in t.lower()]
    plain = [t for t in themes if "dark" not in t.lower() and "light" not in t.lower()]
    pick = (plain or themes) if light else (dark or themes)
    for pref in ("Win11", "Win11-default") if light else ("Win11-dark", "Win11-default-dark"):
        if pref in pick:
            return pref
    return sorted(pick, key=len)[0]


def find_neo11_theme(light):
    """Flache Neo11-Symbole (aus Neo11-Icons, install-neo11.sh): „Neo11“ für helle, „Neo11-Dark“ für dunkle Flächen."""
    themes = installed_icon_themes()
    for t in (("Neo11", "Neo11-Dark") if light else ("Neo11-Dark", "Neo11")):
        if t in themes:
            return t
    return None


def neo_nav_default():
    """Wahl aus Neo Settings (~/.config/neo11-icons.conf, Schlüssel navigation=neo11) als Vorgabe übernehmen."""
    try:
        for line in (Path.home() / ".config/neo11-icons.conf").read_text().splitlines():
            k, _, v = line.partition("=")
            if k.strip().lower() == "navigation":
                return v.strip().lower() in ("neo11", "soft", "flat", "1", "true", "ja")
    except OSError:
        pass
    return False


DEFAULTS["neoNavIcons"] = neo_nav_default()


class ThemeFiles:  # noqa: D101
    """Symbole direkt aus den Dateien eines Symbolpakets laden.

    Unter KDE holt QIcon.fromTheme() die Symbole über KIconLoader immer aus dem *System*-Symbolpaket –
    QIcon.setThemeName() wirkt dort nicht. Für ein eigenes Paket (z. B. Win11) suchen wir die Dateien selbst."""

    def __init__(self, inherit=True, prefixes=None):
        self.theme = None
        self.files = {}          # Name → [(Größe, Pfad)]
        self.cache = {}
        self.inherit = inherit
        self.prefixes = prefixes

    def set_theme(self, theme):
        if theme == self.theme:
            return
        self.theme, self.files, self.cache = theme, {}, {}
        if theme:
            if self._from_cache(theme):
                return
            self._used = []
            self._load(theme)
            self._to_cache(theme)

    # Das Durchsuchen eines großen Symbolpakets (Win11: Zehntausende Dateien) kostete bei jedem Start ~0,4 s.
    # Das Ergebnis wird deshalb gespeichert und nur neu ermittelt, wenn sich am Paket etwas geändert hat.
    def _cache_file(self, theme):
        key = hashlib.md5(f"{theme}|{self.inherit}|{self.prefixes}".encode()).hexdigest()[:12]
        return os.path.join(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation),
                            "neoexplorer", f"icons-{key}.json")

    @staticmethod
    def _signature(bases):
        sig = []
        for b in bases:
            for p in [b, os.path.join(b, "index.theme"), os.path.join(b, "icon-theme.cache")]:
                try:
                    sig.append([p, os.stat(p).st_mtime_ns])
                except OSError:
                    sig.append([p, 0])
            try:
                with os.scandir(b) as it:
                    for e in it:
                        if e.is_dir():
                            sig.append([e.path, e.stat().st_mtime_ns])
                            with os.scandir(e.path) as it2:          # zweite Ebene (z. B. 48/apps)
                                for e2 in it2:
                                    if e2.is_dir():
                                        sig.append([e2.path, e2.stat().st_mtime_ns])
            except OSError:
                pass
        return sorted(sig)

    def _from_cache(self, theme):
        try:
            with open(self._cache_file(theme)) as f:
                data = json.load(f)
            if data.get("v") != 2 or data.get("sig") != self._signature(data.get("bases", [])):
                return False
            self.files = {k: [tuple(x) for x in v] for k, v in data["files"].items()}
            return True
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def _to_cache(self, theme):
        try:
            fn = self._cache_file(theme)
            os.makedirs(os.path.dirname(fn), exist_ok=True)
            bases = getattr(self, "_used", [])
            with open(fn + ".tmp", "w") as f:
                json.dump({"v": 2, "bases": bases, "sig": self._signature(bases), "files": self.files}, f)
            os.replace(fn + ".tmp", fn)
        except OSError:
            pass

    @staticmethod
    def _bases(theme):
        paths = [str(Path.home() / ".local/share/icons"), str(Path.home() / ".icons")] + QIcon.themeSearchPaths() + \
            ["/usr/share/icons", "/usr/local/share/icons"]
        out = []
        for p in paths:
            d = os.path.join(p, theme)
            if os.path.isdir(d) and os.path.realpath(d) not in [os.path.realpath(x) for x in out]:
                out.append(d)
        return out

    def _load(self, theme, seen=None):
        seen = seen if seen is not None else set()
        if theme in seen or theme in ("hicolor", "") or len(seen) > 6:
            return
        seen.add(theme)
        bases = self._bases(theme)
        getattr(self, "_used", []).extend(bases)
        inherits = []
        for base in bases:
            idx = os.path.join(base, "index.theme")
            if not inherits and os.path.isfile(idx):
                try:
                    for line in open(idx, errors="replace"):
                        if line.strip().lower().startswith("inherits="):
                            inherits = [t.strip() for t in line.split("=", 1)[1].split(",") if t.strip()]
                            break
                except OSError:
                    pass
            for root, dirs, files in os.walk(base, followlinks=True):
                dirs[:] = [d for d in dirs if "@" not in d]
                size = 0
                for part in os.path.relpath(root, base).split(os.sep):
                    m = re.match(r"^(\d+)(x\d+)?$", part)
                    if m:
                        size = int(m.group(1))
                    elif part == "scalable":
                        size = 512
                    elif part.endswith("-small") and size == 512:
                        size = 31          # Neo11: kleine Fassung ohne Formatkürzel (bis 31 px wie in index.theme)
                for f in files:
                    if f.endswith((".svg", ".png", ".svgz")):
                        name = f.rsplit(".", 1)[0]
                        if self.prefixes and not name.startswith(self.prefixes):
                            continue
                        lst = self.files.setdefault(name, [])
                        if not lst or lst[0][2] == theme:          # zuerst gefundenes Paket gewinnt
                            lst.append((size, os.path.join(root, f), theme))
        if self.inherit:
            for t in inherits:
                self._load(t, seen)

    def icon(self, name):
        if not self.theme:
            return None
        ic = self.cache.get(name)
        if ic is not None:
            return ic
        entries = self.files.get(name)
        if not entries:
            self.cache[name] = QIcon()
            return self.cache[name]
        entries = sorted(entries)
        svgs = {sz: path for sz, path, _t in entries if path.endswith(".svg")}
        if len(svgs) > 1 and len(svgs) == len(entries):
            # Mehrere SVG-Fassungen (z. B. Neo11: klein ohne Kürzel, groß mit): QIcon.addFile wählt bei SVG nicht
            # nach Größe, sondern nimmt immer die zuletzt hinzugefügte – deshalb eigene Auswahl je Größe.
            ic = QIcon(SizedSvgEngine(sorted(svgs.items())))
            self.cache[name] = ic
            return ic
        ic = QIcon()
        if not ICON_PREFS.get("monoSmall"):
            # Win11 hat in 22/24 px oft nur einfarbige Strich-Symbole (z. B. Laufwerke) – die wirken in der
            # Navigation wie leere Kästchen. Gibt es eine farbige Fassung, die einfarbigen weglassen.
            colored = [e for e in entries if not is_mono_svg(e[1])]
            if colored and len(colored) < len(entries):
                entries = colored
        for size, path, _t in entries:
            if size:
                ic.addFile(path, QSize(size, size))
            else:
                ic.addFile(path)
        self.cache[name] = ic
        return ic


class SizedSvgEngine(QIconEngine):
    """Symbol aus mehreren SVG-Dateien: je angefragter Größe die kleinste Fassung, die dafür gedacht ist."""

    def __init__(self, entries):
        super().__init__()
        self.entries = entries                 # [(größte Größe, Pfad)] aufsteigend
        _SVG_ENGINES.append(self)              # Python-Objekt am Leben halten (QIcon hält nur den C++-Teil)

    def _path(self, extent):
        for size, path in self.entries:
            if extent <= size:
                return path
        return self.entries[-1][1]

    def scaledPixmap(self, size, mode, state, scale):
        w, h = max(1, size.width()), max(1, size.height())
        path = self._path(min(w, h))
        key = (path, w, h, int(mode.value if hasattr(mode, "value") else mode), round(scale, 2))
        pm = _SVG_PIX.get(key)
        if pm is None:
            img = QImage(round(w * scale), round(h * scale), QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
            r = QSvgRenderer(path)
            p = QPainter(img)
            r.render(p)
            p.end()
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(scale)
            if mode == QIcon.Disabled:
                app = QApplication.instance()
                if app:
                    pm = app.style().generatedIconPixmap(QIcon.Disabled, pm, QStyleOption())
            if len(_SVG_PIX) > 3000:
                _SVG_PIX.clear()
            _SVG_PIX[key] = pm
        return pm

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def paint(self, painter, rect, mode, state):
        scale = painter.device().devicePixelRatioF() if painter.device() else 1.0
        painter.drawPixmap(rect, self.scaledPixmap(rect.size(), mode, state, scale))

    def actualSize(self, size, mode, state):
        return size

    def availableSizes(self, mode=QIcon.Normal, state=QIcon.Off):
        return [QSize(s, s) for s, _p in self.entries if s < 512]

    def clone(self):
        return SizedSvgEngine(self.entries)


_SVG_ENGINES = []
_SVG_PIX = {}
_MONO_CACHE = {}
_MONO_COLORS = {"363636", "dedede", "f2f2f2", "ffffff", "000000", "fff", "000"}


def is_mono_svg(path):
    """Einfarbiges Strich-Symbol (nur Grau/Weiß/Schwarz bzw. currentColor)?"""
    v = _MONO_CACHE.get(path)
    if v is None:
        try:
            if not path.endswith(".svg") or os.path.getsize(path) > 6000:
                v = False
            else:
                txt = open(path, encoding="utf-8", errors="ignore").read().lower()
                cols = set(re.findall(r"#([0-9a-f]{6}|[0-9a-f]{3})\b", txt))
                v = bool(cols) and cols <= _MONO_COLORS or (not cols and "currentcolor" in txt)
        except OSError:
            v = False
        _MONO_CACHE[path] = v
    return v


THEME_FILES = ThemeFiles()
MEDIA_PREFIXES = ("audio-", "video-", "application-ogg", "application-vnd.rn-realmedia")
IMAGE_PREFIXES = ("image-",)
NEO_MEDIA = ThemeFiles(inherit=False, prefixes=MEDIA_PREFIXES + IMAGE_PREFIXES)   # Audio/Video aus Neo11-Silber (eigener Entwurf)


def theme_icon(*names):
    if (ICON_PREFS.get("neoMedia") or ICON_PREFS.get("neoImage")) and NEO_MEDIA.theme:
        want = (MEDIA_PREFIXES if ICON_PREFS.get("neoMedia") else ()) + (IMAGE_PREFIXES if ICON_PREFS.get("neoImage") else ())
        for n in names:
            if n and want and n.startswith(want):
                ic = NEO_MEDIA.icon(n)
                if ic is not None and not ic.isNull():
                    return ic
    # Erst im gewählten Paket (z. B. Win11). Programmsymbole (mediainfo, kate …) fehlen dort oft – die kommen
    # dann aus dem System (hicolor), bevor ein allgemeines Ersatzsymbol (application-x-executable) gewinnt.
    for n in names:
        if not n or (n.startswith("neo11-nav") and not ICON_PREFS["neoNav"]):
            continue
        if THEME_FILES.theme:
            ic = THEME_FILES.icon(n)
            if ic is not None and not ic.isNull():
                return ic
        if "-" not in n or "." in n:          # Programmname (mediainfo, org.kde.kate) statt Ersatzsymbol
            ic = QIcon.fromTheme(n)
            if not ic.isNull():
                return ic
    for n in names:
        if not n or (n.startswith("neo11-nav") and not ICON_PREFS["neoNav"]):
            continue
        ic = QIcon.fromTheme(n)
        if not ic.isNull():
            return ic
    return QIcon()


def run_detached(cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False


def open_file(path):
    """Datei mit der Standardanwendung öffnen – direkt über KDE, damit nicht das Auswahlfenster
    des Portals („Anwendung auswählen“) erscheint."""
    url = QUrl.fromLocalFile(path).toString()
    for cmd in ((KIOCLIENT, "exec", url) if KIOCLIENT else None, ("kde-open", url), ("gio", "open", path),
                ("xdg-open", path)):
        if cmd and cmd[0] and shutil.which(cmd[0]) and run_detached(list(cmd)):
            return True
    return QDesktopServices.openUrl(QUrl.fromLocalFile(path))


KIOCLIENT = shutil.which("kioclient") or shutil.which("kioclient6") or shutil.which("kioclient5")
AUTH_ERRORS = ("nicht erlaubt", "not permitted", "Berechtigung", "ermission denied", "verweigert", "ccess denied",
               "Anmeldung", "login", "authentif", "uthentication")


def kio(*args):
    return [KIOCLIENT or "kioclient", *args]


def desktop_apps_for(path):
    """Programme, die laut .desktop-Dateien diesen Dateityp öffnen können (für „Öffnen mit“)."""
    mt = MIME_DB.mimeTypeForFile(path)
    wanted = [mt.name(), *mt.allAncestors()]
    dirs = [Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "applications"]
    dirs += [Path(d) / "applications" for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
    found, seen = [], set()
    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.desktop")):
            if f.name in seen:
                continue
            seen.add(f.name)
            entry, section = {}, None
            try:
                for line in f.read_text(errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith("["):
                        section = line
                        continue
                    if section == "[Desktop Entry]" and "=" in line:
                        k, v = line.split("=", 1)
                        entry.setdefault(k.strip(), v.strip())
            except OSError:
                continue
            if entry.get("NoDisplay") == "true" or entry.get("Hidden") == "true" or not entry.get("Exec"):
                continue
            types = [t for t in entry.get("MimeType", "").split(";") if t]
            rank = min((wanted.index(t) for t in types if t in wanted), default=None)
            if rank is None:
                continue
            name = entry.get("Name[de]") or entry.get("Name") or f.stem
            found.append((rank, name.lower(), name, entry.get("Icon", ""), entry["Exec"], f.name))
    found.sort()
    return [(name, icon, exe, fid) for _r, _n, name, icon, exe, fid in found]


def launch_desktop_exec(exe, path):
    import shlex
    try:
        parts = shlex.split(exe)
    except ValueError:
        parts = exe.split()
    url = QUrl.fromLocalFile(path).toString()
    out, used = [], False
    for part in parts:
        if part in ("%f", "%F"):
            out.append(path)
            used = True
        elif part in ("%u", "%U"):
            out.append(url)
            used = True
        elif part in ("%i", "%c", "%k"):
            continue
        else:
            out.append(part.replace("%%", "%"))
    if not used:
        out.append(path)
    return run_detached(out)


def expand_exec(exe, paths):
    """Befehl aus Exec-Zeile bauen: %f/%u je Datei (mehrere Aufrufe), %F/%U alle auf einmal."""
    import shlex
    try:
        parts = shlex.split(exe)
    except ValueError:
        parts = exe.split()
    multi = any("%F" in p or "%U" in p for p in parts)
    single = any("%f" in p or "%u" in p for p in parts)
    groups = [paths] if multi or not single else [[p] for p in paths]
    cmds = []
    for group in groups:
        out, used = [], False
        for part in parts:
            if part in ("%f", "%F"):
                out += group
                used = True
            elif part in ("%u", "%U"):
                out += [QUrl.fromLocalFile(p).toString() for p in group]
                used = True
            elif part in ("%i", "%c", "%k", "%n", "%N", "%d", "%D"):
                continue
            elif re.search(r"%[fFuU]", part):             # z. B. sh -c "programm %f" (Dienstmenüs)
                urls = lambda: " ".join(shlex.quote(QUrl.fromLocalFile(p).toString()) for p in group)
                files = " ".join(shlex.quote(p) for p in group)
                part = re.sub(r"%[fF]", lambda _m: files, part)
                part = re.sub(r"%[uU]", lambda _m: urls(), part)
                out.append(part.replace("%%", "%"))
                used = True
            else:
                out.append(part.replace("%%", "%"))
        if not used:
            out += group
        cmds.append(out)
    return cmds


def run_exec(exe, paths):
    ok = True
    for cmd in expand_exec(exe, paths):
        ok = run_detached(cmd) and ok
    return ok


def types_match(types, path):
    """Passt eine Datei zu „audio/*;video/*;.nfo;inode/directory;all/allfiles“?"""
    is_dir = os.path.isdir(path)
    mt = MIME_DB.mimeTypeForFile(path)
    names = {mt.name(), *mt.allAncestors()}
    for t in (t.strip() for t in re.split(r"[;,]", types or "") if t.strip()):
        if t in ("*", "all/all"):
            return True
        if t == "all/allfiles":
            if not is_dir:
                return True
            continue
        if t.startswith("."):
            if not is_dir and path.lower().endswith(t.lower()):
                return True
            continue
        if t.endswith("/*"):
            if any(n.startswith(t[:-1]) for n in names):
                return True
            continue
        if t in names:
            return True
    return False


def custom_ctx_entries(cfg):
    raw = cfg["ctxCustom"]
    try:
        entries = json.loads(raw) if raw else CTX_CUSTOM_DEFAULT
    except ValueError:
        entries = CTX_CUSTOM_DEFAULT
    return [e for e in entries if isinstance(e, dict) and e.get("name") and e.get("cmd")]


def program_of(exe):
    import shlex
    try:
        return shlex.split(exe)[0]
    except (ValueError, IndexError):
        return ""


def custom_actions_for(cfg, paths):
    """Eigene Einträge, die zu allen markierten Dateien passen und deren Programm installiert ist."""
    out = []
    for e in custom_ctx_entries(cfg):
        prog = program_of(e["cmd"])
        if not prog or not shutil.which(prog):
            continue
        if all(types_match(e.get("types", "*"), p) for p in paths):
            out.append(e)
    return out


_SERVICE_MENUS = None


def service_menus():
    """KDE-Dienstmenüs (wie in Dolphin): [(Datei-Eintrag, [Aktionen])] – einmal eingelesen."""
    global _SERVICE_MENUS
    if _SERVICE_MENUS is not None:
        return _SERVICE_MENUS
    data = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation))
    dirs = [data / "kio/servicemenus", data / "kservices5/ServiceMenus"]
    for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
        if d:
            dirs += [Path(d) / "kio/servicemenus", Path(d) / "kservices5/ServiceMenus"]
    lang = (QLocale.system().name() or "de").split("_")[0]
    found, seen = [], set()
    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.desktop")):
            if f.name in seen:
                continue
            seen.add(f.name)
            sections, cur = {}, None
            try:
                for line in f.read_text(errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith("[") and line.endswith("]"):
                        cur = sections.setdefault(line[1:-1], {})
                    elif cur is not None and "=" in line and not line.startswith("#"):
                        k, v = line.split("=", 1)
                        cur.setdefault(k.strip(), v.strip())
            except OSError:
                continue
            head = sections.get("Desktop Entry", {})
            if head.get("Hidden") == "true":
                continue
            types = head.get("MimeType") or head.get("X-KDE-ServiceTypes", "")
            types = ";".join(t for t in re.split(r"[;,]", types) if t and not t.startswith("KonqPopupMenu"))
            acts = []
            for a in [a for a in head.get("Actions", "").split(";") if a]:
                sec = sections.get(f"Desktop Action {a}", {})
                if not sec.get("Exec"):
                    continue
                name = sec.get(f"Name[{lang}]") or sec.get("Name") or a
                acts.append({"name": name, "icon": sec.get("Icon", ""), "cmd": sec["Exec"]})
            if acts and types:
                sub = head.get(f"X-KDE-Submenu[{lang}]") or head.get("X-KDE-Submenu", "")
                found.append({"types": types, "submenu": sub, "actions": acts,
                              "min": int(head.get("X-KDE-MinNumberOfUrls", "0") or 0),
                              "max": int(head.get("X-KDE-MaxNumberOfUrls", "0") or 0)})
    _SERVICE_MENUS = found
    return found


def add_extra_actions(win, menu, paths):
    """Eigene Einträge direkt ins Menü; KDE-Dienstmenüs (falls an) als Untermenü „Aktionen“."""
    if not paths:
        return
    for e in custom_actions_for(win.cfg, paths):
        menu.addAction(theme_icon(e.get("icon", ""), program_of(e["cmd"]), "application-x-executable"), e["name"],
                       lambda c=e["cmd"], p=list(paths): run_exec(c, p))
    if not win.cfg["serviceMenus"]:
        return
    groups = []
    for sm in service_menus():
        if sm["min"] and len(paths) < sm["min"] or sm["max"] and len(paths) > sm["max"]:
            continue
        if all(types_match(sm["types"], p) for p in paths):
            groups.append(sm)
    if not groups:
        return
    sub = menu.addMenu(theme_icon("system-run", "application-x-executable"), "Aktionen")
    for sm in groups:
        target = sub.addMenu(sm["submenu"]) if sm["submenu"] else sub
        for a in sm["actions"]:
            target.addAction(theme_icon(a["icon"], "application-x-executable"), a["name"],
                             lambda c=a["cmd"], p=list(paths): run_exec(c, p))


class _BandOverlay(QWidget):
    """Sichtbarer Auswahlrahmen (Akzentfarbe, halb durchsichtig)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _e):
        # immer die Farbe der aktiven Fenstergruppe: nach dem Ziehen gilt das Fenster unter Wayland kurz als
        # inaktiv – die inaktive Markierungsfarbe ist im Neo11-Farbschema so blass, dass der Rahmen verschwand
        c = self.palette().color(QPalette.Active, QPalette.Highlight)
        p = QPainter(self)
        fill = QColor(c)
        fill.setAlpha(55)
        p.fillRect(self.rect(), fill)
        line = QColor(c)
        line.setAlpha(200)
        p.setPen(QPen(line, 1))
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))


DOUBLE_EXTS = (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst", ".tar.lz", ".tar.lzma", ".tar.lz4", ".tar.br")


def base_name_length(name, is_dir=False):
    """Länge des Namens ohne Endung – wie Windows markiert nur dieser Teil beim Umbenennen."""
    if is_dir:
        return len(name)
    low = name.lower()
    for ext in DOUBLE_EXTS:
        if low.endswith(ext) and len(name) > len(ext):
            return len(name) - len(ext)
    dot = name.rfind(".")
    return dot if dot > 0 else len(name)


def select_base_name(editor, is_dir=False, with_ext=False):
    try:
        text = editor.text()
    except RuntimeError:          # Editor schon wieder zu
        return
    n = len(text) if with_ext else base_name_length(text, is_dir)
    editor.setSelection(0, n)


class RenameEditGuard(QObject):
    """Umbenennen-Feld: Klick setzt Anker an die Klickstelle, Ziehen markiert von dort aus. Solange das Feld
    offen ist, scrollt die Liste nicht selbst mit (sonst wandert der Text unter der Maus weg)."""

    def __init__(self, editor, view):
        super().__init__(editor)
        self.view = view
        self.auto = view.hasAutoScroll()
        view.setAutoScroll(False)
        editor.installEventFilter(self)
        editor.destroyed.connect(self._restore)

    def _restore(self, *_):
        try:
            self.view.setAutoScroll(self.auto)
        except RuntimeError:
            pass

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and not ev.modifiers():
            pos = obj.cursorPositionAt(ev.position().toPoint())
            obj.deselect()
            obj.setCursorPosition(pos)
            self._anchor = pos
        elif t == QEvent.MouseMove and ev.buttons() & Qt.LeftButton and getattr(self, "_anchor", None) is not None:
            # Nur die waagrechte Richtung zählt: über/unter dem Feld markiert Qt sonst bis zum Ende bzw. Anfang
            x = ev.position().toPoint().x()
            cur = obj.cursorPositionAt(QPoint(x, obj.height() // 2))
            a = self._anchor
            obj.setSelection(a, cur - a) if cur != a else obj.setCursorPosition(a)
            return True
        elif t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            self._anchor = None
        return False


class CheckDelegate(QStyledItemDelegate):
    """Kontrollkästchen zum Markieren (Option „checkBoxes“): Detailansicht links vor dem Symbol,
    Symbolansicht oben links auf dem Symbol (beim Drüberfahren oder wenn markiert)."""

    def __init__(self, win, view):
        super().__init__(view)
        self.win, self.view = win, view
        self.editing = None

    def enabled(self):
        return self.win.cfg["checkBoxes"]

    # ── Umbenennen direkt in der Liste: deckendes Feld, alter Name wird nicht mehr gemalt ──
    def createEditor(self, parent, option, index):
        ed = super().createEditor(parent, option, index)
        if ed is not None:
            c = self.win.colors
            bg = QColor(c["window"])
            bg.setAlpha(255)
            ed.setObjectName("renameedit")
            ed.setAutoFillBackground(True)
            ed.setStyleSheet(f"QLineEdit#renameedit {{ background: {bg.name()}; color: {c['text']}; "
                             f"border: 1px solid {c['accent']}; border-radius: 4px; padding: 1px 4px; }}")
            self.editing = QPersistentModelIndex(index)
            ed.destroyed.connect(self._editor_gone)
            if isinstance(ed, QLineEdit):
                ed.setDragEnabled(False)
                ed._rename_guard = RenameEditGuard(ed, self.view)
        return ed

    def setEditorData(self, editor, index):
        super().setEditorData(editor, index)
        if isinstance(editor, QLineEdit):
            path = index.data(QFileSystemModel.FilePathRole) or index.data(Qt.UserRole)
            is_dir = isinstance(path, str) and os.path.isdir(path)
            QTimer.singleShot(0, lambda e=editor, d=is_dir: select_base_name(e, d, self.win.cfg["renameSelectExt"]))

    def _editor_gone(self, *_):
        self.editing = None
        try:
            self.view.viewport().update()
        except RuntimeError:                 # Liste wird gerade abgebaut (Programmende)
            pass

    def destroyEditor(self, editor, index):
        self.editing = None
        super().destroyEditor(editor, index)

    def _is_editing(self, index):
        return (self.editing is not None and self.editing.isValid() and index.column() == COL_NAME
                and self.editing.row() == index.row() and self.editing.parent() == index.parent())

    def updateEditorGeometry(self, editor, option, index):
        opt = QStyleOptionViewItem(option)
        if self._first_of_group(index) is not None:
            opt.rect = opt.rect.adjusted(0, self.GROUP_H, 0, 0)
        if isinstance(self.view, QTreeView) and self.enabled() and index.column() == COL_NAME:
            opt.rect = opt.rect.adjusted(24, 0, 0, 0)
        super().updateEditorGeometry(editor, opt, index)

    def box_rect(self, rect, index=None):
        if index is not None and self._first_of_group(index) is not None:
            rect = rect.adjusted(0, self.GROUP_H, 0, 0)
        if isinstance(self.view, QTreeView):
            return QRect(rect.left() + 5, rect.center().y() - 7, 15, 15)
        return QRect(rect.left() + 6, rect.top() + 6, 17, 17)

    GROUP_H = 34

    def _first_of_group(self, index):
        proxy = self.win.proxy
        if proxy.group == "none" or not isinstance(self.view, QTreeView):
            return None
        src = proxy.mapToSource(index.siblingAtColumn(0))
        key, label = proxy.group_of(src)
        if index.row() == 0:
            return label
        prev = proxy.mapToSource(index.sibling(index.row() - 1, 0))
        return label if proxy.group_of(prev)[0] != key else None

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        v = self.view
        if isinstance(v, QListView) and v.viewMode() == QListView.IconMode and self.win.cfg["uniformTiles"]:
            # immer die volle Bildfläche – sonst rutscht bei flachen Bildern der Name nach oben
            option.decorationSize = v.iconSize()

    def sizeHint(self, option, index):
        sz = super().sizeHint(option, index)
        mode = getattr(self.win, "view_mode", "")
        if isinstance(self.view, QListView) and mode in ("tiles", "content"):
            return self.view.gridSize()
        if self._first_of_group(index) is not None:
            sz.setHeight(sz.height() + self.GROUP_H)
        return sz

    def _paint_group(self, p, option, index, label):
        c = getattr(self.win, "pane_colors", self.win.colors)
        r = QRect(option.rect.left(), option.rect.top(), option.rect.width(), self.GROUP_H)
        p.save()
        line_y = r.top() + r.height() // 2 + 2
        if index.column() == COL_NAME or self.view.header().visualIndex(index.column()) == 0:
            f = QFont(option.font)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor(c["text"]))
            fm = p.fontMetrics()
            tx = r.left() + 8
            p.drawText(tx, r.top() + 4, r.width() - 10, r.height() - 4, Qt.AlignLeft | Qt.AlignVCenter, label)
            x0 = tx + fm.horizontalAdvance(label) + 10
        else:
            x0 = r.left()
        col = QColor(c["textDim"])
        col.setAlphaF(0.35)
        p.setPen(QPen(col, 1))
        if x0 < r.right():
            p.drawLine(x0, line_y, r.right(), line_y)
        p.restore()

    def _paint_tile(self, p, option, index, mode):
        c = getattr(self.win, "pane_colors", self.win.colors)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        opt.icon = QIcon()
        self.view.style().drawPrimitive(QStyle.PE_PanelItemViewItem, opt, p, self.view)
        r = option.rect.adjusted(6, 4, -6, -4)
        ic = index.data(Qt.DecorationRole)
        isz = 48
        if isinstance(ic, QIcon):
            ic.paint(p, QRect(r.left(), r.center().y() - isz // 2, isz, isz))
        proxy = self.win.proxy
        src = proxy.mapToSource(index)
        fs = proxy.fs
        name = index.data(Qt.DisplayRole) or ""
        typ = proxy._type(src)
        is_dir = fs.isDir(src)
        size = proxy.data(index.siblingAtColumn(COL_SIZE)) if not is_dir or proxy.folder_sizes else ""
        date = LOCALE.toString(fs.lastModified(src), "dd.MM.yyyy HH:mm")
        x = r.left() + isz + 12
        p.save()
        fm = p.fontMetrics()
        lh = fm.height()
        dim = QColor(c["textDim"])
        if mode == "tiles":
            w = r.right() - x
            lines = [(name, QColor(c["text"])), (typ, dim), (size, dim)]
            lines = [l for l in lines if l[0]]
            y = r.center().y() - len(lines) * lh // 2
            for txt, colr in lines:
                p.setPen(colr)
                p.drawText(x, y, w, lh, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(txt, Qt.ElideRight, w))
                y += lh
        else:
            split = x + int((r.right() - x) * 0.6)
            w1, w2 = split - x - 10, r.right() - split
            y = r.center().y() - lh
            p.setPen(QColor(c["text"]))
            p.drawText(x, y, w1, lh, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(name, Qt.ElideRight, w1))
            p.setPen(dim)
            p.drawText(x, y + lh, w1, lh, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(typ, Qt.ElideRight, w1))
            p.drawText(split, y, w2, lh, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(f"Geändert: {date}", Qt.ElideRight, w2))
            if size:
                p.drawText(split, y + lh, w2, lh, Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(f"Größe: {size}", Qt.ElideRight, w2))
            line = QColor(c["textDim"])
            line.setAlphaF(0.18)
            p.setPen(line)
            p.drawLine(option.rect.left() + 4, option.rect.bottom(), option.rect.right() - 4, option.rect.bottom())
        p.restore()

    def paint(self, p, option, index):
        cut = getattr(self.win, "cut_paths", None)
        if cut:
            path = index.data(PATH_ROLE)
            if path is None and index.model() is getattr(self.win, "proxy", None):
                path = self.win.fs.filePath(self.win.proxy.mapToSource(index.siblingAtColumn(0)))
            if path and os.path.abspath(path) in cut:
                p.save()
                p.setOpacity(0.45)                 # ausgeschnitten: blass wie bei Windows
                try:
                    self._paint(p, option, index)
                finally:
                    p.restore()
                return
        self._paint(p, option, index)

    def _paint(self, p, option, index):
        hover = getattr(self.win, "_drop_hover", None)
        if hover is not None and hover.isValid() and index.column() == 0 and hover.row() == index.row() \
                and hover.parent() == index.parent():
            c = getattr(self.win, "pane_colors", self.win.colors)
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            col = QColor(c["accent"])
            p.setPen(QPen(col, 1.5))
            col.setAlphaF(0.18)
            p.setBrush(col)
            r = QRectF(option.rect).adjusted(1, 1, -1, -1)
            if isinstance(self.view, QTreeView):
                r.setRight(self.view.viewport().width() - 2)
            p.drawRoundedRect(r, 5, 5)
            p.restore()
        label = self._first_of_group(index)
        if label is not None:
            self._paint_group(p, option, index, label)
            option = QStyleOptionViewItem(option)
            option.rect = option.rect.adjusted(0, self.GROUP_H, 0, 0)
        if self._is_editing(index):
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            opt.text = ""
            if isinstance(self.view, QTreeView) and self.enabled():
                opt.rect = opt.rect.adjusted(24, 0, 0, 0)
            self.view.style().drawControl(QStyle.CE_ItemViewItem, opt, p, self.view)
            return
        mode = getattr(self.win, "view_mode", "")
        if isinstance(self.view, QListView) and mode in ("tiles", "content"):
            self._paint_tile(p, option, index, mode)
            if not self.enabled():
                return
        elif not self.enabled() or index.column() != COL_NAME:
            return super().paint(p, option, index)
        tree = isinstance(self.view, QTreeView)
        if mode in ("tiles", "content") and not tree:
            pass
        elif tree:
            opt = QStyleOptionViewItem(option)
            self.initStyleOption(opt, index)
            st = self.view.style()
            st.drawPrimitive(QStyle.PE_PanelItemViewItem, opt, p, self.view)
            shifted = QStyleOptionViewItem(option)
            shifted.rect = option.rect.adjusted(24, 0, 0, 0)
            super().paint(p, shifted, index)
        else:
            super().paint(p, option, index)
        selected = bool(option.state & QStyle.State_Selected)
        if not (tree or selected or option.state & QStyle.State_MouseOver):
            return
        r = self.box_rect(option.rect)
        c = getattr(self.win, "pane_colors", self.win.colors)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        if selected:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["accent"]))
            p.drawRoundedRect(QRectF(r), 3.5, 3.5)
            pen = QPen(QColor("#1c1c1c" if QColor(c["accent"]).lightness() > 150 else "#ffffff"), 1.8)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            p.setPen(pen)
            x, y, w, h = r.x(), r.y(), r.width(), r.height()
            p.drawPolyline([QPointF(x + w * 0.24, y + h * 0.52), QPointF(x + w * 0.43, y + h * 0.72),
                            QPointF(x + w * 0.78, y + h * 0.3)])
        else:
            bg = QColor(c["window"]) if "window" in c else QColor("#202020")
            bg.setAlphaF(0.85)
            p.setBrush(bg)
            p.setPen(QPen(QColor(c["textDim"]), 1.2))
            p.drawRoundedRect(QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5), 3.5, 3.5)
        p.restore()


class SlowRename(QObject):
    """Wie Windows: Ein bereits markiertes Element nach kurzer Pause noch einmal auf den Namen
    klicken (kein Doppelklick) → Umbenennen."""

    def __init__(self, win, view):
        super().__init__(view)
        self.win, self.view = win, view
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._fire)
        self.index = None
        self.press = None
        view.viewport().installEventFilter(self)

    def cancel(self):
        self.timer.stop()
        self.index = None

    def _on_name(self, idx, pos):
        r = self.view.visualRect(idx)
        icon = self.view.iconSize()
        if isinstance(self.view, QTreeView):
            if idx.column() != COL_NAME:
                return False
            left = r.left() + icon.width() + 10 + (24 if self.win.cfg["checkBoxes"] else 0)
            return pos.x() > left
        # Symbolansichten: der Name steht unter dem (Vorschau-)Bild – das ist oft niedriger als die Symbolgröße
        lines = 2 if self.view.wordWrap() else 1
        text_h = self.view.fontMetrics().height() * lines + 8
        if self.view.viewMode() == QListView.ListMode:
            return pos.x() > r.left() + icon.width() + 6
        return pos.y() > r.bottom() - text_h

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.MouseButtonDblClick:
            self.cancel()
        elif t == QEvent.MouseButtonPress:
            self.cancel()
            if (ev.button() != Qt.LeftButton or ev.modifiers() != Qt.NoModifier or not self.win.cfg["slowClickRename"]
                    or self.win.cfg["singleClick"]):
                return False
            pos = ev.position().toPoint()
            idx = self.view.indexAt(pos)
            if not idx.isValid():
                return False
            sm = self.view.selectionModel()
            rows = sm.selectedRows(0) if isinstance(self.view, QTreeView) else sm.selectedIndexes()
            if len(rows) == 1 and rows[0].row() == idx.row() and rows[0].parent() == idx.parent() \
                    and self._on_name(idx, pos):
                self.index = QPersistentModelIndex(idx.siblingAtColumn(COL_NAME))
                self.press = pos
                self.drags = GhostPress.drags
                self.timer.start(QApplication.doubleClickInterval() + 60)
        elif t == QEvent.MouseMove and self.index is not None and ev.buttons():
            if (ev.position().toPoint() - self.press).manhattanLength() >= QApplication.startDragDistance():
                self.cancel()
        return False

    def _fire(self):
        idx = self.index
        self.index = None
        if idx is None or not idx.isValid() or QApplication.mouseButtons() != Qt.NoButton:
            return
        if getattr(self, "drags", GhostPress.drags) != GhostPress.drags:    # dazwischen wurde gezogen
            return
        if self.view.state() == QAbstractItemView.EditingState:
            return
        self.view.setCurrentIndex(QModelIndex(idx))
        self.view.edit(QModelIndex(idx))


BAND_DEBUG = bool(os.environ.get("NEO_DEBUG_RAHMEN"))
COPY_DEBUG = bool(os.environ.get("NEO_DEBUG_KOPIEREN"))


class GhostPress(QObject):
    """Erkennt ein „Geister-Drücken“: Nach dem Ziehen einer Datei verschluckt Wayland das Loslassen; Qt glaubt
    weiter, die linke Taste sei unten, und meldet beim nächsten Betreten ein Drücken, das niemand gemacht hat.
    Regel: zwei Mal „gedrückt“ ohne „losgelassen“ dazwischen → das zweite ist ein Geist, bis zum nächsten
    echten Loslassen bzw. einer Bewegung ohne Taste."""
    _inst = None
    drags = 0                    # Zähler: wie oft schon gezogen wurde (langsamer Umbenennen-Klick prüft ihn)
    fixed = False                # nach dem letzten Ziehen hat das Nachreichen des Loslassens geklappt

    @classmethod
    def install(cls):
        if cls._inst is None and QApplication.instance() is not None:
            cls._inst = GhostPress(QApplication.instance())
            QApplication.instance().installEventFilter(cls._inst)
        return cls._inst

    def __init__(self, parent):
        super().__init__(parent)
        self.down = False
        self.ghost = False
        self.sticky = False         # nach einem Ziehen gesetzt: nur ein echtes Loslassen hebt es auf
        self.synthetic = False      # gerade nachgereichtes Loslassen (nach dem Ziehen)

    @classmethod
    def after_drag(cls):
        """Nach QDrag.exec: Meldet Qt die linke Taste noch als gedrückt, ging das Loslassen verloren."""
        g = cls.install()
        cls.drags += 1
        if g is None:
            return
        stale = bool(QGuiApplication.mouseButtons() & Qt.LeftButton)
        if stale:
            # Wayland hat das Loslassen beim Ziehen verschluckt – Qt den richtigen Zustand selbst beibringen:
            # ein Loslassen über QTest läuft durch die normale Ereigniskette (QWindowSystemInterface) und setzt
            # QGuiApplication.mouseButtons und den Gedrückt-Zustand der Liste zurück
            try:
                from PySide6.QtTest import QTest
                win = QGuiApplication.topLevelAt(QCursor.pos()) or QGuiApplication.focusWindow()
                if win is not None:
                    g.synthetic = True
                    try:
                        QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, win.mapFromGlobal(QCursor.pos()))
                    finally:
                        g.synthetic = False
                    stale = bool(QGuiApplication.mouseButtons() & Qt.LeftButton)
                    if BAND_DEBUG:
                        print(f"[rahmen] nach dem Ziehen: Loslassen nachgereicht → Taste laut Qt jetzt "
                              f"{'immer noch unten' if stale else 'los'}", flush=True)
            except Exception as e:  # noqa: BLE001
                if BAND_DEBUG:
                    print(f"[rahmen] Loslassen nachreichen ging nicht: {e}", flush=True)
        if BAND_DEBUG:
            print(f"[rahmen] nach dem Ziehen: Taste laut Qt {'noch unten → Geist-Modus' if stale else 'los'}", flush=True)
        cls.fixed = not stale
        if stale:
            g.ghost = g.sticky = g.down = True
        else:
            g.ghost = g.sticky = g.down = False

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove) and isinstance(obj, QWindow):
            try:
                if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                    if self.down:
                        self.ghost = True
                        if BAND_DEBUG:
                            print("[rahmen] Geister-Drücken erkannt (Loslassen ging beim Ziehen verloren)", flush=True)
                    self.down = True
                elif t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
                    if BAND_DEBUG and self.ghost:
                        print("[rahmen] Loslassen – Geist-Modus beendet", flush=True)
                    self.down = False
                    self.ghost = self.sticky = False
                elif t == QEvent.MouseMove and not (ev.buttons() & Qt.LeftButton) and not self.sticky:
                    self.down = False
                    self.ghost = False
            except Exception:  # noqa: BLE001
                pass
        return False


def ghost_active():
    g = GhostPress._inst
    return g is not None and (g.ghost or g.synthetic)


class RubberBand(QObject):
    """Rahmen aufziehen zum Markieren – in der Symbol- und in der Detailansicht (dort ab den Spalten
    neben dem Namen oder dem freien Bereich, wie im Windows-Explorer)."""

    def __init__(self, view):
        super().__init__(view)
        self.v = view
        self.overlay = _BandOverlay(view.viewport())
        self.start = None
        self.active = False
        self.base = None
        self.pressed = False            # eigener Tastenzustand: nur ein Drücken in DIESER Liste startet einen Rahmen
        GhostPress.install()
        view.viewport().installEventFilter(self)

    def reset(self):
        """Nach einem Datei-Ziehen: unter Wayland kommt das Loslassen nie bei der Liste an – alles zurücksetzen."""
        self._reset_at = time.monotonic()
        self.pressed = False
        self.start = None
        self._swallow = False
        self._finish()
        # Nach einem Ziehen unter Wayland blieb der Rahmen beim ersten Mal unsichtbar (markiert wurde aber) –
        # die Rahmen-Ebene frisch anlegen, statt die alte weiterzuverwenden
        try:
            old = self.overlay
            self.overlay = _BandOverlay(self.v.viewport())
            old.hide()
            old.deleteLater()
        except RuntimeError:
            pass

    def _offset(self):
        """Wie weit der Inhalt verschoben ist – in Pixeln. Die Scrollleisten taugen dafür nicht überall:
        die Detailansicht scrollt zeilenweise (Wert = Zeilennummer). Deshalb über die Lage der ersten Zeile."""
        try:
            model = self.v.model()
            root = self.v.rootIndex()
            if model is not None and model.rowCount(root) > 0:
                vr = self.v.visualRect(model.index(0, 0, root))
                if vr.isValid():
                    return QPoint(-vr.x(), -vr.y())
        except (RuntimeError, TypeError):
            pass
        return QPoint(self.v.horizontalScrollBar().value(), self.v.verticalScrollBar().value())

    def _can_start(self, pos):
        idx = self.v.indexAt(pos)
        if not idx.isValid():
            return True
        if not (idx.flags() & Qt.ItemIsSelectable):          # z. B. Überschrift in der Zeitleiste
            return True
        try:
            sel = self.v.selectionModel().isSelected(idx) or self.v.selectionModel().isSelected(idx.siblingAtColumn(0))
        except Exception:  # noqa: BLE001
            sel = False
        if sel and not QGuiApplication.keyboardModifiers():
            return False             # wie Windows: auf einer markierten Zeile/Kachel anfassen = alles Markierte ziehen
        if not isinstance(self.v, QTreeView):
            return not self._on_painted_item(idx, pos)
        if idx.column() != COL_NAME:
            return True
        # wie Windows: rechts neben dem Namenstext beginnt ebenfalls ein Rahmen
        r = self.v.visualRect(idx)
        text = str(idx.data(Qt.DisplayRole) or "")
        right = r.left() + self.v.iconSize().width() + 14 + self.v.fontMetrics().horizontalAdvance(text) + 12
        dlg = self.v.itemDelegate()
        if isinstance(dlg, CheckDelegate) and dlg.enabled():
            right += 24
        return pos.x() > right

    def _on_painted_item(self, idx, pos):
        """In Symbolansichten zählt nur das gezeichnete Bild und die Beschriftung als „auf der Datei“ –
        die leere Fläche der Rasterzelle (z. B. unter einem 16:9-Video) startet einen Rahmen."""
        v = self.v
        if not isinstance(v, QListView) or v.viewMode() != QListView.IconMode:
            return True
        try:
            opt = QStyleOptionViewItem()
            v.initViewItemOption(opt)
            opt.rect = v.visualRect(idx)
            v.itemDelegateForIndex(idx).initStyleOption(opt, idx)
            st = v.style()
            ir = st.subElementRect(QStyle.SE_ItemViewItemDecoration, opt, v)
            tr = st.subElementRect(QStyle.SE_ItemViewItemText, opt, v)
            ic = idx.data(Qt.DecorationRole)
            if isinstance(ic, QIcon) and not ic.isNull():
                a = ic.actualSize(opt.decorationSize)
                if a.isValid() and a.width() > 0:
                    ir = QRect(ir.center().x() - a.width() // 2, ir.center().y() - a.height() // 2, a.width(), a.height())
            # Beschriftung höchstens zwei Zeilen und nur so breit wie der Text
            fm = v.fontMetrics()
            text = str(idx.data(Qt.DisplayRole) or "")
            tw = min(tr.width(), fm.horizontalAdvance(text) + 8)
            th = min(tr.height(), fm.lineSpacing() * (2 if fm.horizontalAdvance(text) > tr.width() else 1) + 6)
            tr = QRect(tr.center().x() - tw // 2, tr.top(), tw, th)
            return ir.adjusted(-4, -4, 4, 4).contains(pos) or tr.adjusted(-4, -2, 4, 2).contains(pos)
        except Exception:  # noqa: BLE001
            return True

    def _activate(self):
        # Kein grabMouse mehr: unter Wayland konnte die Maus-Sperre das Loslassen „verschlucken“ – dann blieb
        # der Rahmen stehen. Qt liefert die Bewegungen nach dem Drücken ohnehin an die Liste (implizit).
        self.active = True
        QApplication.instance().installEventFilter(self)     # Loslassen auch außerhalb der Liste mitbekommen
        # Scrollen während des Rahmens (Mausrad, Leiste, Rand-Scrollen): Markierung sofort nachziehen
        if not getattr(self, "_sb_hooked", False):
            self._sb_hooked = True
            for sb in (self.v.verticalScrollBar(), self.v.horizontalScrollBar()):
                sb.valueChanged.connect(self._scrolled)
        if getattr(self, "_watch", None) is None:
            # Wächter: ist die linke Taste nicht mehr gedrückt, ist der Rahmen weg – egal, ob das
            # Loslassen-Ereignis ankam oder nicht
            self._watch = QTimer(self)
            self._watch.setInterval(40)
            self._watch.timeout.connect(self._check_buttons)
        self._watch.start()

    def _check_buttons(self):
        if not self.active:
            self._watch.stop()
            return
        if not (QGuiApplication.mouseButtons() & Qt.LeftButton):
            self.pressed = False
            self._finish()

    def _scrolled(self, *_):
        if self.active and self.start is not None and getattr(self, "_last_pos", None) is not None:
            QTimer.singleShot(0, lambda: self.active and self.start is not None and self._update(self._last_pos))

    def _finish(self):
        was = self.active
        self.start, self.active = None, False
        self.overlay.hide()
        if getattr(self, "_watch", None) is not None:
            self._watch.stop()
        if was:
            QApplication.instance().removeEventFilter(self)
        return was

    def eventFilter(self, obj, ev):
        try:
            vp = self.v.viewport()
        except RuntimeError:                      # Liste wird gerade abgebaut
            return False
        if obj is not vp and not self.active:
            return False
        try:
            return self._filter(obj, ev, vp)
        except Exception:  # noqa: BLE001 – nie mit festgehaltener Maus hängen bleiben
            self._finish()
            return False

    def _filter(self, obj, ev, vp):
        t = ev.type()
        if BAND_DEBUG and t in (QEvent.DragEnter, QEvent.DragLeave, QEvent.Drop) and obj is vp:
            print(f"[rahmen] {t.name} an der Liste", flush=True)
        if BAND_DEBUG and t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove) \
                and (self.active or self.start is not None or t != QEvent.MouseMove):
            print(f"[rahmen] {t.name} an {type(obj).__name__}{'(liste)' if obj is vp else ''} "
                  f"tasten={int(ev.buttons().value)} global={int(QGuiApplication.mouseButtons().value)} "
                  f"aktiv={self.active} start={self.start is not None} gedrückt={self.pressed}", flush=True)
        if obj is vp and ghost_active() and t in (QEvent.MouseButtonPress, QEvent.MouseMove, QEvent.MouseButtonDblClick):
            # Geister-Drücken nach einem Datei-Ziehen: weder Rahmen noch Markieren – die Taste ist gar nicht unten
            if self.active or self.start is not None:
                self.pressed = False
                self._finish()
            return True
        if t == QEvent.Wheel and obj is vp and self.active and self.start is not None:
            # Mausrad während des Rahmens: selbst scrollen, Qt bekommt das Rad nicht (sonst greift dessen
            # eigenes Markieren) – die Markierung wächst über _scrolled sofort mit
            if BAND_DEBUG:
                print(f"[rahmen] Wheel an der Liste delta={ev.angleDelta().y()} tasten={int(ev.buttons().value)}", flush=True)
            sb = self.v.verticalScrollBar()
            if ev.modifiers() & Qt.ShiftModifier or (ev.angleDelta().y() == 0 and ev.angleDelta().x() != 0):
                sb = self.v.horizontalScrollBar()
            pd = ev.pixelDelta()
            ad = ev.angleDelta()
            if self.v.verticalScrollMode() == QAbstractItemView.ScrollPerPixel and not pd.isNull() and sb is self.v.verticalScrollBar():
                step = -pd.y()
            else:
                d = ad.y() or ad.x()
                step = -round(d / 120 * QApplication.wheelScrollLines() * max(1, sb.singleStep()))
                if step == 0 and d:
                    step = -1 if d > 0 else 1
            self._last_pos = vp.mapFromGlobal(ev.globalPosition().toPoint())
            sb.setValue(sb.value() + step)
            return True
        if self.active and obj is not vp and not isinstance(obj, QWidget):
            # Ereignisse an das Fenster selbst (QWindow) NIE schlucken – sonst kommt das Loslassen nicht mehr
            # bei den Qt-Widgets an und Qt glaubt weiter, die Taste sei gedrückt (Rahmen/Markieren „klebt“)
            return False
        if self.active and obj is not vp:
            # anwendungsweit: Loslassen irgendwo oder Fenster verliert den Fokus → Rahmen beenden
            if t == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
                self.pressed = False
                self._finish()
                return True
            if t in (QEvent.WindowDeactivate, QEvent.FocusOut) and isinstance(obj, QWidget) and obj.isWindow():
                self.pressed = False
                self._finish()
                return False
            if (t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton) or t == QEvent.ApplicationDeactivate:
                self.pressed = False
                keep = self._keep_selection()
                self._finish()
                if t == QEvent.MouseButtonRelease:
                    # Navigation o. Ä. bekommt das Loslassen nicht (kein „Klick“) – die Liste aber schon,
                    # damit Qt dort nicht im Zustand „Taste gedrückt“ hängen bleibt
                    rel = QMouseEvent(QEvent.MouseButtonRelease, QPointF(vp.mapFromGlobal(ev.globalPosition().toPoint())),
                                      ev.globalPosition(), Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
                    QApplication.sendEvent(vp, rel)
                    keep()
                    return True
                keep()
                return False
            if t == QEvent.MouseMove and isinstance(obj, QWidget):
                # unter Wayland hält grabMouse die Maus nicht immer fest: Bewegungen über Navigation,
                # Spaltenkopf usw. selbst auf die Liste umrechnen – Rahmen und Markierung bleiben
                if not (ev.buttons() & Qt.LeftButton):
                    self.pressed = False
                    self._finish()
                    return False
                pos = vp.mapFromGlobal(ev.globalPosition().toPoint())
                self._autoscroll(pos)
                self._update(pos)
                return True
            return False
        if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
            self.pressed = True
            pos = ev.position().toPoint()
            if self.active:
                self._finish()
            self.active = False
            dlg = self.v.itemDelegate()
            if isinstance(dlg, CheckDelegate) and dlg.enabled():
                idx = self.v.indexAt(pos)
                if idx.isValid():
                    idx0 = idx.siblingAtColumn(COL_NAME)
                    if dlg.box_rect(self.v.visualRect(idx0), idx0).adjusted(-3, -3, 3, 3).contains(pos):
                        sm = self.v.selectionModel()
                        flags = QItemSelectionModel.SelectionFlag.Toggle
                        if isinstance(self.v, QTreeView):
                            flags |= QItemSelectionModel.SelectionFlag.Rows
                        sm.select(idx0, flags)
                        sm.setCurrentIndex(idx0, QItemSelectionModel.SelectionFlag.NoUpdate)
                        self.start = None
                        self._swallow = True
                        return True
            self.start = (pos + self._offset()) if self._can_start(pos) and not ev.modifiers() & Qt.ShiftModifier else None
            if (self.start is not None and time.monotonic() - getattr(self, "_reset_at", 0) < 0.3
                    and not GhostPress.fixed):
                # (seit 1.3.50 nur noch, wenn das Nachreichen des Loslassens nicht geklappt hat – sonst ist das
                # Drücken echt: wer gleich nach dem Ablegen einen Rahmen zieht, bekam sonst Qts Markieren ohne Rahmen)
                # Drücken direkt nach dem Ablegen einer Datei: unter Wayland kann das ein Nachzügler des Ziehens
                # sein – daraus keinen Rahmen machen
                if BAND_DEBUG:
                    print("[rahmen] Drücken direkt nach dem Ziehen – kein Rahmen", flush=True)
                self.start = None
            return False
        if t == QEvent.MouseMove and self.start is not None and (
                not self.pressed or not (ev.buttons() & Qt.LeftButton)):
            self.start = None                                  # Taste ist schon los – Rahmen nicht weiterziehen
            return self._finish()
        if t == QEvent.MouseMove and self.start is not None and self.pressed and ev.buttons() & Qt.LeftButton:
            pos = ev.position().toPoint()
            if not self.active:
                if (pos + self._offset() - self.start).manhattanLength() < 5:
                    return False
                self._activate()
                sm = self.v.selectionModel()
                self.base = QItemSelection(sm.selection()) if ev.modifiers() & Qt.ControlModifier else QItemSelection()
                self.overlay.show()
                self.overlay.raise_()
                if BAND_DEBUG:
                    print(f"[rahmen] Rahmen sichtbar={self.overlay.isVisible()} Ebene={id(self.overlay) & 0xffff:x} "
                          f"Fenster aktiv={self.v.window().isActiveWindow()}", flush=True)
            self._autoscroll(pos)
            self._update(pos)
            return True
        if getattr(self, "_swallow", False) and t in (QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick):
            if t == QEvent.MouseButtonRelease:
                self._swallow = False
            return True
        if t == QEvent.MouseButtonRelease and ev.button() == Qt.LeftButton:
            self.pressed = False
            self.start = None
            if self.active:
                # Loslassen NICHT schlucken: die Liste braucht es, sonst bleibt sie im Zustand „Taste gedrückt“
                # und markiert beim nächsten Bewegen weiter („Rahmen klebt“). Was sie dabei an der Markierung
                # ändert (Klick ins Leere hebt sie auf), wird gleich danach wiederhergestellt.
                keep = self._keep_selection()
                self._finish()
                QTimer.singleShot(0, keep)
            return False
        return False

    def _keep_selection(self):
        """Aktuelle Markierung merken – die zurückgegebene Funktion stellt sie wieder her."""
        sm = self.v.selectionModel()
        sel = QItemSelection(sm.selection())
        cur = QPersistentModelIndex(sm.currentIndex())

        def restore():
            try:
                sm.select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)
                if cur.isValid():
                    sm.setCurrentIndex(QModelIndex(cur), QItemSelectionModel.SelectionFlag.NoUpdate)
            except RuntimeError:
                pass
        return restore

    def _autoscroll(self, pos):
        vp = self.v.viewport().rect()
        sb = self.v.verticalScrollBar()
        # Detailansicht scrollt zeilenweise: dort eine Zeile statt 20 (das wären 20 Zeilen)
        step = 20 if self.v.verticalScrollMode() == QAbstractItemView.ScrollPerPixel else 1
        if pos.y() < vp.top() + 8:
            sb.setValue(sb.value() - step)
        elif pos.y() > vp.bottom() - 8:
            sb.setValue(sb.value() + step)

    def _update(self, pos):
        self._last_pos = QPoint(pos)
        off = self._offset()
        a = self.start - off
        r = QRect(a, pos).normalized()
        old = self.overlay.geometry()
        self.overlay.setGeometry(r.intersected(self.v.viewport().rect().adjusted(0, 0, 1, 1)))
        self.overlay.update()
        self.v.viewport().update(old.united(self.overlay.geometry()))
        model = self.v.model()
        root = self.v.rootIndex()
        sel = QItemSelection(self.base)
        try:
            last = max(0, model.columnCount(root) - 1)
        except TypeError:                      # QListWidget: columnCount ist in PySide nicht erreichbar
            last = 0
        for row in range(model.rowCount(root)):
            idx = model.index(row, 0, root)
            vr = self.v.visualRect(idx)
            if isinstance(self.v, QTreeView):
                vr = QRect(0, vr.top(), self.v.viewport().width(), vr.height())
            if vr.isValid() and vr.intersects(r) and idx.flags() & Qt.ItemIsSelectable:
                sel.select(idx, model.index(row, last, root))
        sm = self.v.selectionModel()
        sm.select(sel, QItemSelectionModel.SelectionFlag.ClearAndSelect)


# ── Archive ──────────────────────────────────────────────────────────────────

ARCHIVE_SUFFIXES = (".zip", ".7z", ".rar", ".tar", ".tar.gz", ".tgz", ".tar.xz", ".txz", ".tar.bz2", ".tbz2",
                    ".tar.zst", ".gz", ".xz", ".bz2", ".iso", ".cab", ".jar")
HAS_7Z = shutil.which("7z") or shutil.which("7za") or shutil.which("7zz")
HAS_RAR = shutil.which("rar")
HAS_UNRAR = shutil.which("unrar")
HAS_BSDTAR = shutil.which("bsdtar")


def is_archive(path):
    n = path.lower()
    return os.path.isfile(path) and any(n.endswith(s) for s in ARCHIVE_SUFFIXES)


def archive_stem(path):
    name = os.path.basename(path)
    low = name.lower()
    for suf in sorted(ARCHIVE_SUFFIXES, key=len, reverse=True):
        if low.endswith(suf):
            return name[: -len(suf)] or name
    return Path(name).stem


def extract_archive(path, dest):
    """Archiv nach dest entpacken – 7-Zip, unrar, bsdtar oder Python (ZIP/TAR)."""
    import tarfile
    import zipfile
    os.makedirs(dest, exist_ok=True)
    low = path.lower()
    if low.endswith(".rar") and HAS_UNRAR and not HAS_7Z:
        cmd = [HAS_UNRAR, "x", "-o+", path, dest + os.sep]
    elif HAS_7Z:
        cmd = [HAS_7Z, "x", "-y", f"-o{dest}", path]
    elif HAS_BSDTAR:
        cmd = [HAS_BSDTAR, "-xf", path, "-C", dest]
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            z.extractall(dest)
        return
    elif tarfile.is_tarfile(path):
        with tarfile.open(path) as t:
            t.extractall(dest, filter="data")
        return
    else:
        raise RuntimeError("Kein Programm zum Entpacken gefunden (7-Zip oder bsdtar installieren).")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-500:] or "Entpacken fehlgeschlagen")


def create_archive(paths, target, fmt):
    """paths in ein Archiv packen. fmt: zip, 7z, tar.gz, tar.xz, rar"""
    import tarfile
    import zipfile
    base = os.path.dirname(paths[0])
    names = [os.path.relpath(p, base) for p in paths]
    if fmt == "zip" and not HAS_7Z:
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            for p, n in zip(paths, names):
                if os.path.isdir(p):
                    for root, _dirs, files in os.walk(p):
                        for f in files:
                            full = os.path.join(root, f)
                            z.write(full, os.path.relpath(full, base))
                else:
                    z.write(p, n)
        return
    if fmt in ("tar.gz", "tar.xz"):
        with tarfile.open(target, "w:" + fmt.split(".")[1]) as t:
            for p, n in zip(paths, names):
                t.add(p, arcname=n)
        return
    if fmt == "rar":
        cmd = [HAS_RAR, "a", "-r", "-ep1", target, *paths]
    else:
        cmd = [HAS_7Z, "a", "-t" + fmt, target, *names]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=base)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-500:] or "Packen fehlgeschlagen")


class Task(QThread):
    """Beliebige Python-Funktion im Hintergrund ausführen."""
    done = Signal(object)   # None oder Fehlertext

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.fn()
            self.done.emit(None)
        except Exception as e:  # noqa: BLE001
            self.done.emit(str(e))


# ── Papierkorb wiederherstellen (für Rückgängig) ─────────────────────────────

def trash_dirs_for(path):
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share")
    dirs = [(os.path.join(data, "Trash"), None)]
    try:
        top = QStorageInfo(os.path.dirname(path) or "/").rootPath()
    except Exception:  # noqa: BLE001
        top = "/"
    uid = os.getuid()
    for d in (os.path.join(top, f".Trash-{uid}"), os.path.join(top, ".Trash", str(uid))):
        if os.path.isdir(d):
            dirs.append((d, top))
    return dirs


def home_trash():
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(HOME, ".local/share")
    return os.path.join(data, "Trash")


def all_trash_dirs():
    """Alle Papierkörbe: im Home-Ordner und auf jedem eingehängten Laufwerk (.Trash-<uid>, .Trash/<uid>)."""
    uid = os.getuid()
    out = [(home_trash(), None)]
    seen = {os.path.realpath(out[0][0])}
    for st in QStorageInfo.mountedVolumes():
        if not st.isValid() or not st.isReady():
            continue
        top = st.rootPath()
        for d in (os.path.join(top, f".Trash-{uid}"), os.path.join(top, ".Trash", str(uid))):
            if os.path.isdir(os.path.join(d, "files")) and os.path.realpath(d) not in seen:
                seen.add(os.path.realpath(d))
                out.append((d, top))
    return out


def _trash_target(path):
    """Papierkorb-Ordner auf demselben Laufwerk wie path (nach freedesktop-Standard) – oder None."""
    try:
        dev = os.lstat(path).st_dev
    except OSError:
        return None
    home = home_trash()
    try:
        os.makedirs(os.path.join(home, "files"), exist_ok=True)
        os.makedirs(os.path.join(home, "info"), exist_ok=True)
        if os.stat(home).st_dev == dev:
            return home, None
    except OSError:
        pass
    try:
        top = QStorageInfo(os.path.dirname(os.path.abspath(path)) or "/").rootPath()
    except Exception:  # noqa: BLE001
        return None
    uid = os.getuid()
    shared = os.path.join(top, ".Trash")
    candidates = []
    try:
        st = os.lstat(shared)
        if not os.path.islink(shared) and os.path.isdir(shared) and st.st_mode & 0o1000:   # Sticky-Bit
            candidates.append(os.path.join(shared, str(uid)))
    except OSError:
        pass
    candidates.append(os.path.join(top, f".Trash-{uid}"))
    for d in candidates:
        try:
            os.makedirs(os.path.join(d, "files"), mode=0o700, exist_ok=True)
            os.makedirs(os.path.join(d, "info"), mode=0o700, exist_ok=True)
            if os.stat(d).st_dev == dev:
                return d, top
        except OSError:
            continue
    return None


def fast_trash(path):
    """In den Papierkorb verschieben – auf demselben Laufwerk nur umbenennen (sofort fertig).
    True bei Erfolg, False wenn das nicht geht (dann übernimmt kioclient/gio)."""
    from urllib.parse import quote
    from datetime import datetime
    path = os.path.abspath(path)
    tgt = _trash_target(path)
    if not tgt:
        return False
    tdir, top = tgt
    base = os.path.basename(path.rstrip("/")) or "Element"
    rel = path if top is None else os.path.relpath(path, top)
    info_txt = (f"[Trash Info]\nPath={quote(rel, safe='/')}\n"
                f"DeletionDate={datetime.now().strftime('%Y-%m-%dT%H:%M:%S')}\n")
    stem, ext = os.path.splitext(base)
    for n in range(1, 10000):
        name = base if n == 1 else f"{stem} ({n}){ext}"
        info = os.path.join(tdir, "info", name + ".trashinfo")
        try:
            fd = os.open(info, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        except OSError:
            return False
        dest = os.path.join(tdir, "files", name)
        if os.path.lexists(dest):
            os.close(fd)
            os.remove(info)
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(info_txt)
        try:
            os.rename(path, dest)
        except OSError:
            try:
                os.remove(info)
            except OSError:
                pass
            return False
        return True
    return False


def trash_entries():
    """Inhalt aller Papierkörbe: dict(path, name, orig, date, info)."""
    from urllib.parse import unquote
    out = []
    for tdir, top in all_trash_dirs():
        info_dir = os.path.join(tdir, "info")
        try:
            names = os.listdir(info_dir)
        except OSError:
            continue
        for f in names:
            if not f.endswith(".trashinfo"):
                continue
            fp = os.path.join(info_dir, f)
            item = os.path.join(tdir, "files", f[: -len(".trashinfo")])
            if not os.path.lexists(item):
                continue
            try:
                txt = open(fp, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            m = re.search(r"^Path=(.*)$", txt, re.M)
            d = re.search(r"^DeletionDate=(.*)$", txt, re.M)
            orig = unquote(m.group(1)) if m else ""
            if top and orig and not orig.startswith("/"):
                orig = os.path.join(top, orig)
            out.append({"path": item, "name": os.path.basename(orig) if orig else os.path.basename(item),
                        "orig": orig, "date": d.group(1) if d else "", "info": fp})
    return out


def trash_is_empty():
    for tdir, _top in all_trash_dirs():
        try:
            if any(n.endswith(".trashinfo") for n in os.listdir(os.path.join(tdir, "info"))):
                return False
        except OSError:
            continue
    return True


def restore_entry(entry):
    """Ein Element an seinen ursprünglichen Ort zurücklegen; bei Namensgleichheit „Name (2)“. Gibt Ziel zurück."""
    orig = entry["orig"]
    if not orig:
        raise OSError("Ursprünglicher Ort unbekannt")
    os.makedirs(os.path.dirname(orig), exist_ok=True)
    dest = orig
    if os.path.lexists(dest):
        stem, ext = os.path.splitext(os.path.basename(orig))
        for n in range(2, 1000):
            cand = os.path.join(os.path.dirname(orig), f"{stem} ({n}){ext}")
            if not os.path.lexists(cand):
                dest = cand
                break
    shutil.move(entry["path"], dest)
    try:
        os.remove(entry["info"])
    except OSError:
        pass
    return dest


def empty_all_trash():
    errors = []
    for tdir, _top in all_trash_dirs():
        for sub in ("files", "info"):
            d = os.path.join(tdir, sub)
            try:
                names = os.listdir(d)
            except OSError:
                continue
            for n in names:
                p = os.path.join(d, n)
                try:
                    if os.path.isdir(p) and not os.path.islink(p):
                        shutil.rmtree(p)
                    else:
                        os.remove(p)
                except OSError as e:
                    errors.append(f"{n}: {e}")
        try:
            os.remove(os.path.join(tdir, "directorysizes"))
        except OSError:
            pass
    return errors


class TrashJob(QThread):
    """Löschen in den Papierkorb im Hintergrund – die Oberfläche bleibt bedienbar."""
    done = Signal(list, str)      # erfolgreich verschobene Pfade, Fehlermeldung

    def __init__(self, paths, mode="trash", parent=None):
        super().__init__(parent)
        self.paths, self.mode = paths, mode

    def run(self):
        ok, rest, err = [], [], ""
        if self.mode == "empty":
            errs = empty_all_trash()
            self.done.emit([], "\n".join(errs[:20]))
            return
        for p in self.paths:
            try:
                (ok if fast_trash(p) else rest).append(p)
            except Exception:  # noqa: BLE001
                rest.append(p)
        if rest:
            urls = [QUrl.fromLocalFile(p).toString() for p in rest]
            for cmd in ((kio("move", *urls, "trash:/") if KIOCLIENT else None), ["gio", "trash", *rest]):
                if not cmd:
                    continue
                try:
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
                except (FileNotFoundError, subprocess.TimeoutExpired):
                    continue
                if r.returncode == 0:
                    ok += rest
                    rest = []
                else:
                    err = (r.stderr or r.stdout).strip()
                break
            else:
                err = "Kein Papierkorb-Werkzeug gefunden (kioclient aus kde-cli-tools oder gio)."
        self.done.emit(ok, err if rest else "")


def restore_from_trash(orig):
    """Zuletzt gelöschte Version von orig aus dem Papierkorb zurückholen. True bei Erfolg."""
    from urllib.parse import unquote
    best = None
    for tdir, top in trash_dirs_for(orig):
        info = os.path.join(tdir, "info")
        if not os.path.isdir(info):
            continue
        for f in os.listdir(info):
            if not f.endswith(".trashinfo"):
                continue
            fp = os.path.join(info, f)
            try:
                txt = open(fp, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            m = re.search(r"^Path=(.*)$", txt, re.M)
            d = re.search(r"^DeletionDate=(.*)$", txt, re.M)
            if not m:
                continue
            p = unquote(m.group(1))
            if top and not p.startswith("/"):
                p = os.path.join(top, p)
            if os.path.abspath(p) == os.path.abspath(orig):
                date = d.group(1) if d else ""
                if best is None or date > best[0]:
                    best = (date, fp, os.path.join(tdir, "files", f[: -len(".trashinfo")]))
    if not best or os.path.lexists(orig):
        return False
    shutil.move(best[2], orig)
    try:
        os.remove(best[1])
    except OSError:
        pass
    return True


def templates_dir():
    try:
        r = subprocess.run(["xdg-user-dir", "TEMPLATES"], capture_output=True, text=True, timeout=3)
        d = r.stdout.strip()
        if d and os.path.isdir(d) and os.path.abspath(d) != HOME:
            return d
    except (OSError, subprocess.SubprocessError):
        pass
    for name in ("Vorlagen", "Templates"):
        d = os.path.join(HOME, name)
        if os.path.isdir(d):
            return d
    return None


class Runner(QThread):
    """Befehl im Hintergrund ausführen, ohne die Oberfläche zu blockieren."""
    done = Signal(int, str, str)

    def __init__(self, cmd, parent=None, timeout=300):
        super().__init__(parent)
        self.cmd, self.timeout = cmd, timeout

    def run(self):
        try:
            r = subprocess.run(self.cmd, capture_output=True, text=True, timeout=self.timeout)
            self.done.emit(r.returncode, r.stdout, r.stderr)
        except FileNotFoundError:
            self.done.emit(127, "", f"{self.cmd[0]} wurde nicht gefunden.")
        except subprocess.TimeoutExpired:
            self.done.emit(124, "", "Zeitüberschreitung.")


def kiofuse_match(path):
    return KIOFUSE_RE.match(path.rstrip("/") + "/")


def hide_password(text):
    text = re.sub(r"(://[^/:@\s]+):[^@/\s]*@", r"\1@", text)
    return re.sub(r"^([^/@:\s]+):[^@/\s]*@", r"\1@", text)


def net_bytes():
    """(empfangen, gesendet) aller Netzwerkschnittstellen außer lo."""
    rx = tx = 0
    try:
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                name, _sep, rest = line.partition(":")
                if name.strip() == "lo":
                    continue
                v = rest.split()
                rx += int(v[0])
                tx += int(v[8])
    except (OSError, ValueError, IndexError):
        pass
    return rx, tx


def _proc_tree(pid):
    """pid und alle Nachkommen (KIO startet die Worker als Kindprozesse von kioclient)."""
    kids = {}
    try:
        for d in os.listdir("/proc"):
            if d.isdigit():
                try:
                    with open(f"/proc/{d}/stat") as f:
                        ppid = int(f.read().rsplit(")", 1)[1].split()[1])
                    kids.setdefault(ppid, []).append(int(d))
                except (OSError, ValueError, IndexError):
                    pass
    except OSError:
        return [pid]
    out, todo = [], [pid]
    while todo:
        p = todo.pop()
        out.append(p)
        todo += kids.get(p, [])
    return out


def source_read_pos(pid, src, track):
    """Wie weit ist die Quelldatei gelesen? Lesezeiger aus /proc/<pid>/fdinfo des Prozesses, der sie offen hat
    (bei smb liest der Worker die Datei selbst – kioclient sieht die Daten gar nicht)."""
    real = os.path.realpath(src)
    hit = track.get("fd")
    if hit:
        try:
            with open(f"/proc/{hit[0]}/fdinfo/{hit[1]}") as f:
                for line in f:
                    if line.startswith("pos:"):
                        track["last"] = int(line.split()[1])
                        return track["last"]
        except (OSError, ValueError):
            track.pop("fd", None)
    now = time.monotonic()
    if now - track.get("scan", 0) < 0.6:             # /proc nicht bei jedem Takt durchsuchen
        return track.get("last", 0)
    track["scan"] = now
    for p in _proc_tree(pid):
        try:
            for fd in os.listdir(f"/proc/{p}/fd"):
                try:
                    if os.readlink(f"/proc/{p}/fd/{fd}") == real:
                        track["fd"] = (p, fd)
                        return source_read_pos(pid, src, track)
                except OSError:
                    continue
        except OSError:
            continue
    return track.get("last", 0)


def kiofuse_mountpoint():
    try:
        with open("/proc/mounts") as f:
            for line in f:
                parts = line.split()
                if len(parts) > 2 and parts[2] == "fuse.kio-fuse":
                    return parts[1].replace("\\040", " ")
    except OSError:
        pass
    return None


def kiofuse_roots(urls):
    """Lokale kio-fuse-Pfade der Netzwerkorte, die gerade verbunden sind (nicht verbundene werden nicht
    angefasst – sonst würde jede Suche erst alle Server anwählen)."""
    mp = kiofuse_mountpoint()
    if not mp:
        return []
    out = []
    for url in urls:
        u = QUrl(url)
        if not u.scheme() or not u.host():
            continue
        base = os.path.join(mp, u.scheme())
        try:
            mounted = os.listdir(base)             # nur, was kio-fuse schon kennt (lokal, kein Netz)
        except OSError:
            continue
        host = u.host()
        hit = next((a for a in mounted if a == host or a.endswith("@" + host) or a.split(":")[0].endswith(host)), None)
        if not hit:
            continue
        root = os.path.join(base, hit, u.path().strip("/"))
        out.append(root.rstrip("/"))
    return out


def kio_url(path):
    """kio-fuse-Pfad → vollständige KIO-Adresse (mit Anmeldename, sauber kodiert) für kioclient."""
    m = kiofuse_match(path)
    if not m:
        return None
    rest = path[len(m.group(1)) + len(m.group(2)) + 1:].lstrip("/")
    auth, _sep, sub = rest.partition("/")
    u = QUrl()
    u.setScheme(m.group(2))
    u.setAuthority(auth, QUrl.TolerantMode)
    u.setPath("/" + sub, QUrl.DecodedMode)
    return u.toString(QUrl.FullyEncoded) if u.isValid() and u.host() else None


def remote_url(path):
    """Lokalen kio-fuse-Pfad zurück in die Netzwerkadresse übersetzen (für Adressleiste und Tabs)."""
    m = kiofuse_match(path)
    return f"{m.group(2)}://{hide_password(m.group(3))}".rstrip("/") if m else None


def url_with_login(url, user, password):
    u = QUrl(url)
    u.setUserName(user)
    u.setPassword(password)
    return u.toString(QUrl.FullyEncoded)


def wallet_key(url, with_user=True):
    """Schlüssel in KWallet – mit Benutzer, damit mehrere Zugänge zum selben Server sich nicht überschreiben."""
    u = QUrl(url)
    user = f"{u.userName()}@" if with_user and u.userName() else ""
    return f"{u.scheme()}://{user}{u.host()}{u.path()}".rstrip("/")


KWALLET = shutil.which("kwallet-query")


def _wallet_get(key):
    try:
        r = subprocess.run([KWALLET, "-f", "Neo Explorer", "-r", key, "kdewallet"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0 or "\n" not in r.stdout:
        return None
    user, password = r.stdout.rstrip("\n").split("\n", 1)
    return (user, password) if user else None


def wallet_read(url):
    if not KWALLET:
        return None
    want = QUrl(url).userName()
    hit = _wallet_get(wallet_key(url)) if want else None
    if hit:
        return hit
    old = _wallet_get(wallet_key(url, with_user=False))   # Einträge von vor 1.3.26 (ohne Benutzer im Schlüssel)
    if old and (not want or old[0] == want):
        return old
    return None


def wallet_write(url, user, password):
    if not KWALLET:
        return False
    u = QUrl(url)
    if user and not u.userName():
        u.setUserName(user)
        url = u.toString(QUrl.FullyEncoded)
    try:
        r = subprocess.run([KWALLET, "-f", "Neo Explorer", "-w", wallet_key(url), "kdewallet"],
                           input=f"{user}\n{password}", capture_output=True, text=True, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def is_network(path):
    if kiofuse_match(path):
        return True
    try:
        return bytes(QStorageInfo(path).fileSystemType()).decode() in NET_FS
    except Exception:  # noqa: BLE001
        return False


def volume_name(st):
    rp = st.rootPath()
    name = st.name() or st.displayName()
    return os.path.basename(rp.rstrip("/")) if not name or name == rp else name


def title_for(path):
    if path == THIS_PC:
        return "Dieser PC"
    if path == START:
        return "Start"
    if path == RECENT:
        return "Zuletzt verwendet"
    if path == GALLERY:
        return "Katalog"
    if path == TRASH:
        return "Papierkorb"
    if path == HOME:
        return "Persönlicher Ordner"
    if path == "/":
        return "System"
    if kiofuse_match(path):
        return hide_password(os.path.basename(path.rstrip("/")))
    if os.path.abspath(path) == os.path.abspath(TRASH_FILES):
        return "Papierkorb"
    return os.path.basename(path.rstrip("/")) or path


def kde_network_places():
    """Netzwerk-Orte, die in Dolphin/KDE angelegt wurden (user-places.xbel)."""
    f = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "user-places.xbel"
    out = []
    try:
        root = ET.parse(f).getroot()
    except (OSError, ET.ParseError):
        return out
    for b in root.iter("bookmark"):
        href = b.get("href", "")
        if href.split(":", 1)[0] not in NET_SCHEMES:
            continue
        if any(el.tag.endswith("IsHidden") and (el.text or "").strip() == "true" for el in b.iter()):
            continue
        out.append(((b.findtext("title") or href).strip(), href))
    return out


def drive_list():
    """Alle sinnvollen Laufwerke für „Dieser PC“: System, eigene Partitionen, Datenplatten, USB, Netzlaufwerke."""
    out = []
    for st in QStorageInfo.mountedVolumes():
        if not (st.isValid() and st.isReady()):
            continue
        rp = st.rootPath()
        fs = bytes(st.fileSystemType()).decode()
        net = fs in NET_FS and fs != "fuse.kio-fuse"
        if not (rp in ("/", "/home") or rp.startswith(("/mnt/", "/run/media/", "/media/")) or (net and not rp.startswith("/run/user/"))):
            continue
        removable = rp.startswith(("/run/media/", "/media/"))
        name = "System" if rp == "/" else "Persönliche Daten (/home)" if rp == "/home" else volume_name(st)
        icon = ("drive-harddisk-root|drive-harddisk" if rp == "/" else "folder-network|network-server" if net
                else "drive-removable-media-usb|drive-removable-media|drive-harddisk" if removable else "drive-harddisk")
        dev = bytes(st.device()).decode(errors="replace")
        if dev.startswith("/dev/loop"):
            icon = "media-optical|drive-optical|drive-removable-media"
        out.append(dict(name=name, root=rp, free=st.bytesAvailable(), total=st.bytesTotal(), icon=icon, net=net, fs=fs,
                        dev=dev, eject=removable or dev.startswith("/dev/loop")))
    return sort_drives(out)


def sort_drives(items, cfg=None):
    """Feste Reihenfolge der Laufwerke (beim Start hängt das System parallel ein – die Reihenfolge wechselt sonst).
    items: dicts mit name, root, net. Modus driveSort: standard / name / mount / custom (driveOrder)."""
    cfg = cfg or Config()
    mode = cfg["driveSort"]
    base = lambda d: (d.get("net", False), d["root"] != "/", d["root"] != "/home")
    if mode == "name":
        key = lambda d: base(d) + (d["name"].lower(),)
    elif mode == "mount":
        key = lambda d: base(d) + (d["root"].lower(),)
    elif mode == "custom":
        order = [x for x in cfg.list("driveOrder") if isinstance(x, str)]
        pos = {r: i for i, r in enumerate(order)}
        key = lambda d: (0, pos[d["root"]]) if d["root"] in pos else (1,) + base(d) + (d["name"].lower(),)
    else:
        key = lambda d: base(d) + (d["name"].lower(),)
    return sorted(items, key=key)


MOUNTABLE_FS = {"ntfs", "ntfs3", "ext4", "ext3", "ext2", "btrfs", "exfat", "vfat", "xfs", "f2fs", "hfsplus", "iso9660", "udf"}
SKIP_PARTS = ("efi", "microsoft reserved", "windows recovery", "bios boot", "swap", "linux reserved")


def unmounted_partitions():
    """Partitionen mit Dateisystem, die (noch) nicht eingehängt sind – z. B. die Spiele-Platte. Einhängen per udisksctl."""
    try:
        r = subprocess.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,LABEL,FSTYPE,SIZE,MOUNTPOINTS,TYPE,HOTPLUG,PARTTYPENAME,MODEL"],
                           capture_output=True, text=True, timeout=5)
        data = json.loads(r.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    out = []

    def walk(devs, model=""):
        for d in devs or []:
            kids = d.get("children")
            m = d.get("model") or model
            if kids:
                walk(kids, m)
                continue
            fs = (d.get("fstype") or "").lower()
            if fs not in MOUNTABLE_FS or d.get("type") not in ("part", "disk", "loop", "rom"):
                continue
            if any(mp for mp in (d.get("mountpoints") or []) if mp):
                continue
            ptype = (d.get("parttypename") or "").lower()
            if any(k in ptype for k in SKIP_PARTS) or int(d.get("size") or 0) < 256 * 1024 ** 2:
                continue
            label = d.get("label") or ""
            size = int(d.get("size") or 0)
            name = label or f"{human_size(size)}-Laufwerk ({d.get('name')})"
            icon = ("drive-removable-media-usb|drive-removable-media" if d.get("hotplug")
                    else "media-optical|drive-optical" if fs in ("iso9660", "udf") else "drive-harddisk")
            out.append(dict(name=name, root="", dev=d.get("path"), free=0, total=size, icon=icon, net=False, fs=fs,
                            unmounted=True, eject=False, model=(m or "").strip()))
    walk(data.get("blockdevices"))
    out.sort(key=lambda d: d["name"].lower())
    return out


def udisks_mountpoint(text):
    """„Mounted /dev/sdb1 at /run/media/don/Games“ → Pfad (udisksctl läuft mit LC_ALL=C)."""
    m = re.search(r"\bat (/.+?)\.?\s*$", (text or "").strip())
    return m.group(1) if m else None


def device_mountpoint(dev):
    try:
        r = subprocess.run(["lsblk", "-no", "MOUNTPOINTS", dev], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    mps = [x for x in r.stdout.splitlines() if x.strip()]
    return mps[0] if mps else None


class Config:
    def __init__(self):
        self.s = QSettings(APP_ID, APP_ID)

    def __getitem__(self, key):
        d = DEFAULTS[key]
        return self.s.value(key, d, type(d))

    def __setitem__(self, key, value):
        self.s.setValue(key, value)

    def list(self, key):
        v = self.s.value(key, [])
        if isinstance(v, str):
            v = [v]
        return list(v or [])

    def reset(self):
        for k in DEFAULTS:
            self.s.remove(k)


# ── Symbole ───────────────────────────────────────────────────────────────────

SPECIAL_DIRS = {}


class IconProvider(QAbstractFileIconProvider):
    """Symbole aus dem Icon-Theme anhand des MIME-Typs – wie Dolphin/KDE."""

    def __init__(self):
        super().__init__()
        self.cache = {}

    def icon(self, arg):
        if not isinstance(arg, QFileInfo):
            kind = {QAbstractFileIconProvider.Folder: "folder", QAbstractFileIconProvider.Drive: "drive-harddisk",
                    QAbstractFileIconProvider.Computer: "computer", QAbstractFileIconProvider.Trashcan: "user-trash"}
            return theme_icon(kind.get(arg, "text-x-generic"))
        if arg.isDir():
            key = SPECIAL_DIRS.get(arg.absoluteFilePath(), "folder")
        else:
            mt = MIME_DB.mimeTypeForFile(arg, QMimeDatabase.MatchExtension)
            key = mt.iconName() + "|" + mt.genericIconName()
        ic = self.cache.get(key)
        if ic is None:
            ic = theme_icon(*key.split("|"), "folder" if arg.isDir() else "text-x-generic")
            self.cache[key] = ic
        return ic


# ── Vorschaubilder ────────────────────────────────────────────────────────────

class ThumbSignals(QObject):
    ready = Signal(str, QImage)
    failed = Signal(str, bool)     # Pfad, „Datei wird noch geschrieben“


class ThumbJob(QRunnable):
    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        path = self.path
        try:
            st = os.stat(path)
            mtime = int(st.st_mtime)
        except OSError:
            self.signals.failed.emit(path, False)
            return
        if time.time() - st.st_mtime < 4:
            # Datei wird gerade geschrieben (Kopieren, Herunterladen) – später noch einmal versuchen
            self.signals.failed.emit(path, True)
            return
        uri = QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)
        md5 = hashlib.md5(uri.encode()).hexdigest()
        cache = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "thumbnails" / "large" / f"{md5}.png"
        if cache.exists():
            img = QImage(str(cache))
            if not img.isNull() and img.text("Thumb::MTime") == str(mtime):
                self.signals.ready.emit(path, img)
                return
        if Path(path).suffix[1:].lower() in IMAGE_SUFFIXES:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and (size.width() > 256 or size.height() > 256):
                reader.setScaledSize(size.scaled(256, 256, Qt.KeepAspectRatio))
            img = reader.read()
        else:
            img = external_thumbnail(path, 256)   # Videos und PDFs
            if Path(path).suffix[1:].lower() in VIDEO_SUFFIXES and mostly_black(img):
                for at in (0.4, 0.65):              # Abblende o. ä. – an späterer Stelle versuchen
                    alt = external_thumbnail(path, 256, at)
                    if not alt.isNull() and not mostly_black(alt):
                        img = alt
                        break
        if img.isNull():
            self.signals.failed.emit(path, False)
            return
        img.setText("Thumb::URI", uri)
        img.setText("Thumb::MTime", str(mtime))
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            img.save(str(cache), "PNG")
        except OSError:
            pass
        self.signals.ready.emit(path, img)


class ThumbCache(QObject):
    """Vorschaubilder, gemerkt nach Pfad + Änderungszeit + Größe (eine fertig kopierte Datei bekommt ein neues Bild).
    Schon vorhandene Bilder aus dem freedesktop-Cache werden sofort gelesen, neue im Hintergrund erzeugt."""
    updated = Signal(str)

    def __init__(self):
        super().__init__()
        self.entries, self.pending, self.failed = {}, set(), {}
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, QThread.idealThreadCount() // 2))
        self.signals = ThumbSignals()
        self.signals.ready.connect(self._ready)
        self.signals.failed.connect(self._failed)
        self.retry = {}
        self.retry_timer = QTimer(self)
        self.retry_timer.setInterval(2500)
        self.retry_timer.timeout.connect(self._retry)

    @property
    def pixmaps(self):
        return {p: e[1] for p, e in self.entries.items()}

    def peek(self, path):
        e = self.entries.get(path)
        return e[1] if e is not None else None

    @staticmethod
    def _stamp(path):
        try:
            st = os.stat(path)
            return (int(st.st_mtime), st.st_size)
        except OSError:
            return None

    def get(self, path):
        stamp = self._stamp(path)
        e = self.entries.get(path)
        if e is not None and e[0] == stamp:
            return e[1]
        if path in self.pending or path in self.retry:
            return e[1] if e is not None and stamp is None else None
        if self.failed.get(path) == stamp:
            return None
        if stamp is not None and time.time() - stamp[0] >= 4:
            img = self._from_disk(path, stamp[0])          # schon erzeugt (auch von Dolphin) – sofort da
            if img is not None:
                self._store(path, img, stamp)
                return self.entries[path][1]
        self.pending.add(path)
        self.pool.start(ThumbJob(path, self.signals))
        return None

    @staticmethod
    def _from_disk(path, mtime):
        uri = QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)
        md5 = hashlib.md5(uri.encode()).hexdigest()
        base = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "thumbnails"
        # nur große Bilder übernehmen – kleine 128er (z. B. von Dolphin) wirken in großen Symbolen winzig/unscharf
        for sub in ("x-large", "large"):
            f = base / sub / f"{md5}.png"
            if f.exists():
                img = QImage(str(f))
                if not img.isNull() and img.text("Thumb::MTime") == str(mtime):
                    return img
        return None

    def _store(self, path, img, stamp):
        if Path(path).suffix[1:].lower() in VIDEO_SUFFIXES:
            img = add_play_badge(video_box(img))     # alle Videos gleich groß, Abspielknopf gleich groß
        self.entries[path] = (stamp, QPixmap.fromImage(img))

    def _ready(self, path, img):
        self.pending.discard(path)
        self.failed.pop(path, None)
        self._store(path, img, self._stamp(path))
        self.updated.emit(path)

    def _failed(self, path, busy):
        self.pending.discard(path)
        if busy:
            self.retry[path] = True
            if not self.retry_timer.isActive():
                self.retry_timer.start()
        else:
            self.failed[path] = self._stamp(path)

    def _retry(self):
        paths, self.retry = list(self.retry), {}
        if not paths:
            self.retry_timer.stop()
            return
        for p in paths:
            self.entries.pop(p, None)
            self.updated.emit(p)        # Ansicht fragt neu nach → get() startet erneut

    def forget(self, paths):
        for p in paths:
            self.entries.pop(p, None)
            self.failed.pop(p, None)
            self.updated.emit(p)

    def clear(self):
        self.entries.clear()
        self.pending.clear()
        self.failed.clear()


# ── Datenmodell ───────────────────────────────────────────────────────────────

COL_NAME, COL_SIZE, COL_TYPE, COL_DATE = 0, 1, 2, 3
COL_CREATED, COL_DIMS, COL_LENGTH, COL_ARTIST = 4, 5, 6, 7          # zusätzliche Spalten (standardmäßig aus)
# ab 1.3.44: weitere Spalten (Spaltenkopf ▸ Rechtsklick, gruppiert wie bei Windows „Weitere …“)
(COL_ACCESSED, COL_EXT, COL_PATH, COL_OWNER, COL_PERMS, COL_COUNT, COL_RATING, COL_TAGS,
 COL_TAKEN, COL_CAMERA, COL_DPI, COL_TITLE, COL_ALBUM, COL_YEAR, COL_GENRE, COL_TRACK, COL_BITRATE,
 COL_FPS, COL_CODEC, COL_PAGES, COL_AUTHOR) = range(8, 29)
OLD_N_COLS = 8                       # so viele Spalten hatten gespeicherte Ansichten vor 1.3.44
EXTRA_COLS = (COL_CREATED, COL_DIMS, COL_LENGTH, COL_ARTIST) + tuple(range(8, 29))
N_COLS = 29
COL_MENU = [("Allgemein", [COL_CREATED, COL_ACCESSED, COL_EXT, COL_PATH, COL_OWNER, COL_PERMS, COL_COUNT]),
            ("Bewertung und Schlagwörter", [COL_RATING, COL_TAGS]),
            ("Bilder", [COL_DIMS, COL_TAKEN, COL_CAMERA, COL_DPI]),
            ("Musik", [COL_ARTIST, COL_TITLE, COL_ALBUM, COL_YEAR, COL_GENRE, COL_TRACK, COL_LENGTH, COL_BITRATE]),
            ("Video", [COL_LENGTH, COL_DIMS, COL_FPS, COL_CODEC, COL_BITRATE]),
            ("Dokumente", [COL_PAGES, COL_AUTHOR, COL_TITLE])]
NUM_COLS = {COL_SIZE, COL_LENGTH, COL_COUNT, COL_YEAR, COL_TRACK, COL_BITRATE, COL_FPS, COL_PAGES, COL_DPI}
# Strg+Umschalt+1 … 8 wie im Windows-Explorer
VIEW_SHORTCUT_MODES = ["xl", "large", "medium", "small", "list", "details", "tiles", "content"]
COL_LABELS = {COL_NAME: "Name", COL_SIZE: "Größe", COL_TYPE: "Typ", COL_DATE: "Änderungsdatum",
              COL_CREATED: "Erstelldatum", COL_DIMS: "Abmessungen", COL_LENGTH: "Länge", COL_ARTIST: "Interpret",
              COL_ACCESSED: "Letzter Zugriff", COL_EXT: "Dateiendung", COL_PATH: "Ort", COL_OWNER: "Besitzer",
              COL_PERMS: "Rechte", COL_COUNT: "Elemente", COL_RATING: "Bewertung", COL_TAGS: "Schlagwörter",
              COL_TAKEN: "Aufnahmedatum", COL_CAMERA: "Kamera", COL_DPI: "Auflösung (DPI)", COL_TITLE: "Titel",
              COL_ALBUM: "Album", COL_YEAR: "Jahr", COL_GENRE: "Genre", COL_TRACK: "Nr.", COL_BITRATE: "Bitrate",
              COL_FPS: "Bildrate", COL_CODEC: "Format (Video/Audio)", COL_PAGES: "Seiten", COL_AUTHOR: "Autor"}
GROUPS = [("none", "(Keine)"), ("name", "Name"), ("type", "Typ"), ("date", "Änderungsdatum"), ("size", "Größe")]
HAS_FFPROBE = shutil.which("ffprobe")
MEDIA_SUFFIXES = VIDEO_SUFFIXES | {"mp3", "flac", "ogg", "oga", "opus", "m4a", "aac", "wav", "wma", "ape", "wv", "mka", "aiff", "alac"}


def fmt_duration(sec):
    sec = int(round(sec or 0))
    h, rest = divmod(sec, 3600)
    m, s_ = divmod(rest, 60)
    return f"{h}:{m:02d}:{s_:02d}" if h else f"{m}:{s_:02d}"


def probe_media(path):
    """Länge, Interpret, Album, Titel und Bildgröße per ffprobe."""
    if not HAS_FFPROBE:
        return {}
    try:
        r = subprocess.run([HAS_FFPROBE, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", path],
                           capture_output=True, text=True, timeout=8)
        data = json.loads(r.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    fmt = data.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    out = {}
    try:
        out["duration"] = float(fmt.get("duration") or 0)
    except ValueError:
        pass
    for key in ("artist", "album_artist", "album", "title", "genre"):
        if tags.get(key):
            out[key] = tags[key]
    m = re.match(r"\s*(\d{4})", tags.get("date") or tags.get("year") or "")
    if m:
        out["year"] = int(m.group(1))
    m = re.match(r"\s*(\d+)", tags.get("track") or "")
    if m:
        out["track"] = int(m.group(1))
    try:
        if fmt.get("bit_rate"):
            out["bitrate"] = int(fmt["bit_rate"])
    except ValueError:
        pass
    vc = ac = ""
    for st in data.get("streams", []):
        if st.get("codec_type") == "video" and (st.get("disposition") or {}).get("attached_pic") != 1:
            if st.get("width") and "dims" not in out:
                out["dims"] = (int(st["width"]), int(st["height"]))
            vc = vc or (st.get("codec_name") or "")
            fr = st.get("avg_frame_rate") or st.get("r_frame_rate") or ""
            try:
                a, b = fr.split("/") if "/" in fr else (fr, "1")
                if float(b) and float(a) and "fps" not in out:
                    out["fps"] = float(a) / float(b)
            except ValueError:
                pass
        elif st.get("codec_type") == "audio":
            ac = ac or (st.get("codec_name") or "")
    nice = {"h264": "H.264", "hevc": "H.265", "av1": "AV1", "vp9": "VP9", "mpeg4": "MPEG-4", "aac": "AAC",
            "mp3": "MP3", "ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS", "flac": "FLAC", "opus": "Opus", "vorbis": "Vorbis"}
    codecs = [nice.get(c, c.upper()) for c in (vc, ac) if c]
    if codecs:
        out["codec"] = " / ".join(codecs)
    return out


def exif_basic(path):
    """Aufnahmedatum, Kamera und DPI – für JPEG/TIFF ohne Zusatzprogramm, sonst über exiftool (falls da)."""
    import struct
    out = {}
    try:
        with open(path, "rb") as f:
            head = f.read(2)
            if head == b"\xff\xd8":                       # JPEG: APP1-Segment mit „Exif“ suchen
                tiff = None
                while True:
                    m = f.read(4)
                    if len(m) < 4 or m[0] != 0xFF:
                        break
                    seg, ln = m[1], struct.unpack(">H", m[2:])[0]
                    if seg == 0xE1:
                        data = f.read(ln - 2)
                        if data[:6] == b"Exif\x00\x00":
                            tiff = data[6:]
                        break
                    if seg in (0xDA, 0xD9):
                        break
                    f.seek(ln - 2, 1)
            elif head in (b"II", b"MM"):
                f.seek(0)
                tiff = f.read(256 * 1024)
            else:
                tiff = None
    except OSError:
        tiff = None
    if tiff and len(tiff) > 8:
        try:
            end = "<" if tiff[:2] == b"II" else ">"

            def ifd(off):
                n = struct.unpack(end + "H", tiff[off:off + 2])[0]
                tags = {}
                for i in range(n):
                    e = off + 2 + 12 * i
                    tag, typ, cnt = struct.unpack(end + "HHI", tiff[e:e + 8])
                    val = tiff[e + 8:e + 12]
                    if typ == 2:                              # ASCII
                        o = struct.unpack(end + "I", val)[0] if cnt > 4 else None
                        raw = tiff[o:o + cnt] if o is not None else val[:cnt]
                        tags[tag] = raw.split(b"\x00")[0].decode(errors="replace").strip()
                    elif typ == 5:                            # RATIONAL
                        o = struct.unpack(end + "I", val)[0]
                        a, b = struct.unpack(end + "II", tiff[o:o + 8])
                        tags[tag] = a / b if b else 0
                    elif typ == 3:
                        tags[tag] = struct.unpack(end + "H", val[:2])[0]
                    elif typ == 4:
                        tags[tag] = struct.unpack(end + "I", val)[0]
                return tags
            ifd0 = ifd(struct.unpack(end + "I", tiff[4:8])[0])
            make, model = ifd0.get(0x010F, ""), ifd0.get(0x0110, "")
            if model:
                out["camera"] = model if make and model.lower().startswith(make.split()[0].lower()) else f"{make} {model}".strip()
            if ifd0.get(0x011A):
                out["dpi"] = int(round(ifd0[0x011A]))
            if 0x8769 in ifd0:
                ex = ifd(ifd0[0x8769])
                dt = ex.get(0x9003) or ex.get(0x9004)
                if dt:
                    out["taken"] = dt
            if "taken" not in out and ifd0.get(0x0132):
                out["taken"] = ifd0[0x0132]
        except (struct.error, IndexError, ValueError, ZeroDivisionError):
            pass
    elif shutil.which("exiftool"):
        try:
            r = subprocess.run(["exiftool", "-s2", "-Make", "-Model", "-DateTimeOriginal", "-XResolution", path],
                               capture_output=True, text=True, timeout=6)
            kv = dict(line.partition(": ")[::2] for line in r.stdout.splitlines())
            if kv.get("Model"):
                out["camera"] = kv["Model"] if kv.get("Make", "").split(" ")[0].lower() in kv["Model"].lower() \
                    else f"{kv.get('Make', '')} {kv['Model']}".strip()
            if kv.get("DateTimeOriginal"):
                out["taken"] = kv["DateTimeOriginal"]
            if kv.get("XResolution", "").isdigit():
                out["dpi"] = int(kv["XResolution"])
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    if out.get("taken"):
        m = re.match(r"(\d{4})[:-](\d\d)[:-](\d\d)[ T](\d\d):(\d\d)", out["taken"])
        if m:
            y, mo, d, h, mi = m.groups()
            out["taken_sort"] = f"{y}{mo}{d}{h}{mi}"
            out["taken"] = f"{d}.{mo}.{y} {h}:{mi}"
    return out


def doc_info(path):
    """Seiten, Autor und Titel: PDF über pdfinfo, Office/LibreOffice-Dateien aus ihren Metadaten (ZIP)."""
    suf = path.rsplit(".", 1)[-1].lower()
    out = {}
    if suf == "pdf" and shutil.which("pdfinfo"):
        try:
            r = subprocess.run(["pdfinfo", path], capture_output=True, text=True, timeout=6)
            for line in r.stdout.splitlines():
                k, _sep, v = line.partition(":")
                v = v.strip()
                if k == "Pages" and v.isdigit():
                    out["pages"] = int(v)
                elif k == "Author" and v:
                    out["author"] = v
                elif k == "Title" and v:
                    out["title"] = v
        except (OSError, subprocess.SubprocessError):
            pass
    elif suf in ("docx", "xlsx", "pptx", "odt", "ods", "odp"):
        import zipfile
        try:
            with zipfile.ZipFile(path) as z:
                if suf.startswith("o"):
                    xml = z.read("meta.xml").decode(errors="replace")
                    pages = re.search(r'meta:page-count="(\d+)"', xml)
                    author = re.search(r"<meta:initial-creator>(.*?)</", xml) or re.search(r"<dc:creator>(.*?)</", xml)
                else:
                    xml = z.read("docProps/core.xml").decode(errors="replace")
                    try:
                        app = z.read("docProps/app.xml").decode(errors="replace")
                    except KeyError:
                        app = ""
                    pages = re.search(r"<Pages>(\d+)</Pages>", app) or re.search(r"<Slides>(\d+)</Slides>", app)
                    author = re.search(r"<dc:creator>(.*?)</", xml)
                title = re.search(r"<dc:title>(.*?)</", xml)
                if pages:
                    out["pages"] = int(pages.group(1))
                if author and author.group(1).strip():
                    out["author"] = _html.unescape(author.group(1).strip())
                if title and title.group(1).strip():
                    out["title"] = _html.unescape(title.group(1).strip())
        except (OSError, KeyError, zipfile.BadZipFile, ValueError):
            pass
    return out


def name_sort_text(name, is_dir):
    """Sortierwert für Namen als Text (Qt kann Python-Tupel nicht vergleichen): Ordner zuerst, Groß/Klein egal,
    Zahlen nach Größe („Datei 2“ vor „Datei 10“), Umlaute wie die Grundbuchstaben."""
    t = name.casefold()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        t = t.replace(a, b)
    t = re.sub(r"\d+", lambda m: m.group().lstrip("0").zfill(16), t)
    return ("0" if is_dir else "1") + t


def perm_string(fi):
    p = fi.permissions()
    bits = [(QFileDevice.ReadOwner, "r"), (QFileDevice.WriteOwner, "w"), (QFileDevice.ExeOwner, "x"),
            (QFileDevice.ReadGroup, "r"), (QFileDevice.WriteGroup, "w"), (QFileDevice.ExeGroup, "x"),
            (QFileDevice.ReadOther, "r"), (QFileDevice.WriteOther, "w"), (QFileDevice.ExeOther, "x")]
    return "".join(ch if p & b else "-" for b, ch in bits)


def dir_size(path, limit=200000):
    """Größe eines Ordners (rekursiv, ohne Verknüpfungen zu folgen). Bricht nach limit Einträgen ab."""
    total, n, stack = 0, 0, [path]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    n += 1
                    if n > limit:
                        return total
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    return total


class MetaSignals(QObject):
    ready = Signal(str, str, object)


class MetaJob(QRunnable):
    def __init__(self, path, kind, signals):
        super().__init__()
        self.path, self.kind, self.signals = path, kind, signals

    def run(self):
        val = None
        try:
            if self.kind == "dirsize":
                val = dir_size(self.path)
            elif self.kind == "media":
                val = probe_media(self.path)
            elif self.kind == "exif":
                val = exif_basic(self.path)
            elif self.kind == "doc":
                val = doc_info(self.path)
            elif self.kind == "count":
                with os.scandir(self.path) as it:
                    val = {"n": sum(1 for _ in it)}
            elif self.kind == "dims":
                sz = QImageReader(self.path).size()
                val = (sz.width(), sz.height()) if sz.isValid() else ()
        except Exception:  # noqa: BLE001
            val = None
        try:
            self.signals.ready.emit(self.path, self.kind, val if val is not None else {})
        except RuntimeError:
            pass                                  # Fenster wurde inzwischen geschlossen


class MetaCache(QObject):
    """Ordnergrößen und Medien-Infos im Hintergrund ermitteln und merken."""
    updated = Signal(str)

    START_DELAY = 1.5      # Sekunden nach Programmstart: erst das Fenster aufbauen, dann Ordner durchzählen

    def __init__(self):
        super().__init__()
        self.data, self.pending = {}, set()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(2)
        self.signals = MetaSignals()
        self.signals.ready.connect(self._ready)
        self.born = time.monotonic()
        self.held = []
        self._hold_timer = None

    def get(self, path, kind):
        key = (path, kind)
        if key in self.data:
            return self.data[key]
        if key not in self.pending:
            self.pending.add(key)
            wait = self.START_DELAY - (time.monotonic() - self.born)
            if wait > 0:
                # Beim Start zurückhalten: das Durchzählen (os.walk) bremst über den Python-GIL den Fensteraufbau
                self.held.append(key)
                if not self._hold_timer:
                    self._hold_timer = True
                    QTimer.singleShot(int(wait * 1000) + 10, self._release)
            else:
                self.pool.start(MetaJob(path, kind, self.signals))
        return None

    def drop_queued(self):
        """Noch nicht gestartete Aufträge verwerfen (Ordnerwechsel) – laufende dürfen fertig werden."""
        self.pool.clear()
        self.held = []
        self.pending.clear()

    def _release(self):
        self._hold_timer = False
        held, self.held = self.held, []
        for path, kind in held:
            if (path, kind) in self.pending:
                self.pool.start(MetaJob(path, kind, self.signals))

    def _ready(self, path, kind, val):
        self.pending.discard((path, kind))
        self.data[(path, kind)] = val
        self.updated.emit(path)

    def clear(self):
        self.pool.clear()
        self.data.clear()
        self.pending.clear()
        self.held = []


class NeoFS(QFileSystemModel):
    """Dateisystem-Modell mit zusätzlichen Spalten (Werte liefert der FileProxy)."""

    def columnCount(self, parent=QModelIndex()):
        return N_COLS

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and section in COL_LABELS:
            return COL_LABELS[section]
        return super().headerData(section, orientation, role)


def size_group(n):
    for lim, label in ((0, "Leer"), (16 * 1024, "Winzig (0–16 KB)"), (1024 ** 2, "Klein (16 KB–1 MB)"),
                       (128 * 1024 ** 2, "Mittel (1–128 MB)"), (1024 ** 3, "Groß (128 MB–1 GB)"),
                       (4 * 1024 ** 3, "Riesig (1–4 GB)")):
        if n <= lim:
            return label
    return "Gigantisch (> 4 GB)"


SIZE_GROUP_ORDER = ["Leer", "Winzig (0–16 KB)", "Klein (16 KB–1 MB)", "Mittel (1–128 MB)", "Groß (128 MB–1 GB)",
                    "Riesig (1–4 GB)", "Gigantisch (> 4 GB)"]


def date_group(dt):
    from PySide6.QtCore import QDate
    d = dt.date()
    today = QDate.currentDate()
    days = d.daysTo(today)
    if days <= 0:
        return 0, "Heute"
    if days == 1:
        return 1, "Gestern"
    week_start = today.addDays(-(today.dayOfWeek() - 1))
    if d >= week_start:
        return 2, "Anfang dieser Woche"
    if d >= week_start.addDays(-7):
        return 3, "Letzte Woche"
    if d.year() == today.year() and d.month() == today.month():
        return 4, "Anfang dieses Monats"
    last_month = today.addMonths(-1)
    if d.year() == last_month.year() and d.month() == last_month.month():
        return 5, "Letzter Monat"
    if d.year() == today.year():
        return 6, "Anfang dieses Jahres"
    return 7, "Früher"


class FileProxy(QSortFilterProxyModel):
    def __init__(self, fsmodel, thumbs):
        super().__init__()
        self.fs = fsmodel
        self.thumbs = thumbs
        self.root_source = QModelIndex()
        self.pattern = ""
        self.thumbnails = False
        self.show_ext = True
        self.folders_first = True
        self.folder_sizes = False
        self.group = "none"
        self.meta = None
        self.show_hidden = False
        self._hidden_cache = {}
        self._fold_wait = {}
        self.folder_preview = False
        self.collator = QCollator(LOCALE)
        self.collator.setNumericMode(True)
        self.collator.setCaseSensitivity(Qt.CaseInsensitive)
        self.setSourceModel(fsmodel)
        self.setDynamicSortFilter(True)
        thumbs.updated.connect(self._thumb_updated)

    def set_root(self, src_index):
        self.root_source = src_index
        refilter(self)

    def set_pattern(self, text):
        self.pattern = text.casefold()
        self._match = name_matcher(text) if text.strip() else None
        refilter(self)

    def hidden_names(self, folder):
        """Namen aus der .hidden-Datei eines Ordners (wie Dolphin/KDE). Je Ordner nur alle paar Sekunden
        nachsehen – vorher wurde für jede Zeile gefragt, auf Netzlaufwerken hunderte Anfragen pro Ordner."""
        now = time.monotonic()
        c = self._hidden_cache.get(folder)
        ttl = 30 if c and c[3] else 3
        if c and now - c[0] < ttl:
            return c[2]
        f = os.path.join(folder, ".hidden")
        try:
            mt = os.stat(f).st_mtime
        except OSError:
            mt = None
        if c and c[1] == mt:
            self._hidden_cache[folder] = (now, mt, c[2], c[3])
            return c[2]
        names = set()
        if mt is not None:
            try:
                names = {l.strip() for l in open(f, errors="replace") if l.strip()}
            except OSError:
                pass
        net = c[3] if c else is_network(folder)
        self._hidden_cache[folder] = (now, mt, names, net)
        return names

    def forget_hidden(self, folder=None):
        if folder is None:
            self._hidden_cache.clear()
        else:
            self._hidden_cache.pop(folder, None)

    def filterAcceptsRow(self, row, parent):
        if parent == self.root_source:
            if self.pattern and getattr(self, "_match", None) is not None:
                name = self.fs.fileName(self.fs.index(row, 0, parent))
                if not self._match(name):
                    if not (getattr(self, "tag_search", False) and getattr(self, "meta_ok", True)):
                        return False
                    t = get_tags(self.fs.filePath(self.fs.index(row, 0, parent)))
                    if not (t and self._match(",".join(t))):
                        return False
            if not self.show_hidden:
                folder = self.fs.filePath(parent)
                if folder:
                    names = self.hidden_names(folder)
                    if names and self.fs.fileName(self.fs.index(row, 0, parent)) in names:
                        return False
        return True

    def group_of(self, src):
        """(Reihenfolge, Überschrift) der Gruppe eines Eintrags."""
        fs = self.fs
        g = self.group
        is_dir = fs.isDir(src)
        if g == "type":
            t = self._type(src)
            return (0 if is_dir else 1, t), t
        if g == "date":
            o, label = date_group(fs.lastModified(src))
            return (o, ""), label
        if g == "size":
            if is_dir:
                return (-1, ""), "Ordner"
            label = size_group(fs.size(src))
            return (SIZE_GROUP_ORDER.index(label), ""), label
        if g == "name":
            ch = (fs.fileName(src)[:1] or "#").upper()
            if not ch.isalpha():
                ch = "0–9" if ch.isdigit() else "#"
            return (0 if ch in ("#", "0–9") else 1, ch), ch
        return (0, ""), ""

    def size_of(self, src):
        if self.fs.isDir(src):
            if self.folder_sizes and self.meta is not None:
                v = self.meta.get(self.fs.filePath(src), "dirsize")
                return v if isinstance(v, int) else -1
            return -1
        return self.fs.size(src)

    def extra_value(self, src, col, display=True):
        """Werte der zusätzlichen Spalten (Medien-Infos aus dem Hintergrund)."""
        fs = self.fs
        empty = "" if display else None
        if col == COL_CREATED:
            fi = fs.fileInfo(src)                  # vom Modell zwischengespeichert – kein neues stat (Netz!)
            dt = fi.birthTime()
            if not dt.isValid():
                dt = fi.metadataChangeTime()
            return LOCALE.toString(dt, "dd.MM.yyyy HH:mm") if display else dt
        if col == COL_ACCESSED:
            dt = fs.fileInfo(src).lastRead()
            return (LOCALE.toString(dt, "dd.MM.yyyy HH:mm") if display else dt) if dt.isValid() else empty
        if col == COL_EXT:
            if fs.isDir(src):
                return empty
            name = fs.fileName(src)
            return name.rsplit(".", 1)[-1].lower() if "." in name[1:] else empty
        if col == COL_PATH:
            return os.path.dirname(fs.filePath(src))
        if col == COL_OWNER:
            return fs.fileInfo(src).owner()
        if col == COL_PERMS:
            return perm_string(fs.fileInfo(src))
        path = fs.filePath(src)
        ok = self.meta is not None and getattr(self, "meta_ok", True)
        if col in (COL_RATING, COL_TAGS):
            if not ok:                              # auf Netzlaufwerken ohne Medien-Infos: nicht nachsehen
                return empty
            if col == COL_RATING:
                r = get_rating(path)
                return ("★" * r + "☆" * (5 - r) if r else "") if display else r
            t = get_tags(path)
            return ", ".join(t) if display else (", ".join(t).casefold() or None)
        if col == COL_COUNT:
            if not fs.isDir(src) or not ok:
                return empty
            v = self.meta.get(path, "count")
            n = (v or {}).get("n")
            return empty if n is None else (str(n) if display else n)
        if fs.isDir(src) or not ok:
            return empty
        suf = Path(path).suffix[1:].lower()
        if col in (COL_TAKEN, COL_CAMERA, COL_DPI):
            if suf not in IMAGE_SUFFIXES and suf not in ("heic", "heif", "cr2", "nef", "arw", "dng", "raf", "orf", "rw2"):
                return empty
            info = self.meta.get(path, "exif") or {}
            if col == COL_TAKEN:
                return info.get("taken", "") if display else info.get("taken_sort")
            if col == COL_CAMERA:
                return info.get("camera", "") if display else (info.get("camera") or None)
            v = info.get("dpi")
            return (str(v) if v else "") if display else v
        if col in (COL_PAGES, COL_AUTHOR) or (col == COL_TITLE and suf in DOC_SUFFIXES):
            if suf not in ("pdf", "docx", "xlsx", "pptx", "odt", "ods", "odp"):
                return empty
            info = self.meta.get(path, "doc") or {}
            key = {COL_PAGES: "pages", COL_AUTHOR: "author", COL_TITLE: "title"}[col]
            v = info.get(key)
            return (str(v) if v else "") if display else v
        if col == COL_DIMS:
            if suf in IMAGE_SUFFIXES:
                v = self.meta.get(path, "dims")
            elif suf in VIDEO_SUFFIXES:
                v = (self.meta.get(path, "media") or {}).get("dims")
            else:
                return "" if display else None
            if not v:
                return "" if display else None
            return f"{v[0]} × {v[1]}" if display else v[0] * v[1]
        if suf not in MEDIA_SUFFIXES:
            return "" if display else None
        info = self.meta.get(path, "media") or {}
        if col == COL_LENGTH:
            d = info.get("duration")
            return (fmt_duration(d) if d else "") if display else d
        if col == COL_ARTIST:
            return info.get("artist") or info.get("album_artist") or ""
        if col in (COL_TITLE, COL_ALBUM, COL_GENRE):
            v = info.get({COL_TITLE: "title", COL_ALBUM: "album", COL_GENRE: "genre"}[col]) or ""
            return v if display else (v.casefold() or None)
        if col in (COL_YEAR, COL_TRACK):
            v = info.get("year" if col == COL_YEAR else "track")
            return (str(v) if v else "") if display else v
        if col == COL_BITRATE:
            v = info.get("bitrate")
            return (f"{round(v / 1000)} kbit/s" if v else "") if display else v
        if col == COL_FPS:
            v = info.get("fps")
            return (f"{v:.3g} fps" if v else "") if display else v
        if col == COL_CODEC:
            return info.get("codec", "") if display else (info.get("codec") or None)
        return empty

    def lessThan(self, left, right):
        fs = self.fs
        ldir, rdir = fs.isDir(left), fs.isDir(right)
        asc = self.sortOrder() == Qt.AscendingOrder
        if self.group != "none":
            gl, gr = self.group_of(left)[0], self.group_of(right)[0]
            if gl != gr:
                return (gl < gr) if asc else (gl > gr)       # Gruppen immer in fester Reihenfolge
        if self.folders_first and ldir != rdir:
            return ldir if asc else rdir
        col = left.column()
        if col == COL_SIZE:
            a, b = self.size_of(left), self.size_of(right)
            if a != b:
                return a < b
        elif col in EXTRA_COLS:
            a, b = self.extra_value(left, col, False), self.extra_value(right, col, False)
            if a != b and a is not None and b is not None:
                try:
                    return a < b
                except TypeError:
                    pass
            if (a is None) != (b is None):
                return b is None
        elif col == COL_DATE:
            a, b = fs.lastModified(left), fs.lastModified(right)
            if a != b:
                return a < b
        elif col == COL_TYPE:
            a, b = self._type(left), self._type(right)
            if a != b:
                return self.collator.compare(a, b) < 0
        return self.collator.compare(fs.fileName(left.siblingAtColumn(0)), fs.fileName(right.siblingAtColumn(0))) < 0

    def _type(self, src):
        if self.fs.isDir(src):
            return "Dateiordner"
        return MIME_DB.mimeTypeForFile(self.fs.filePath(src), QMimeDatabase.MatchExtension).comment()

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        src = self.mapToSource(index)
        col = index.column()
        if role == Qt.DisplayRole:
            if col == COL_NAME and not self.show_ext and not self.fs.isDir(src):
                name = self.fs.fileName(src)
                if "." in name[1:]:
                    return name.rsplit(".", 1)[0]
            if col == COL_SIZE:
                if self.fs.isDir(src):
                    if not self.folder_sizes:
                        return ""
                    v = self.size_of(src)
                    return human_size(v) if v >= 0 else "…"
                return human_size(self.fs.size(src))
            if col in EXTRA_COLS:
                return self.extra_value(src, col)
            if col == COL_TYPE:
                return self._type(src)
            if col == COL_DATE:
                return LOCALE.toString(self.fs.lastModified(src), "dd.MM.yyyy HH:mm")
        elif role == Qt.ToolTipRole and getattr(self, "infotips", True):
            name = self.fs.fileName(src)
            date = LOCALE.toString(self.fs.lastModified(src), "dd.MM.yyyy HH:mm")
            if self.fs.isDir(src):
                return f"{name}\nOrdner\nGeändert: {date}"
            return f"{name}\nTyp: {self._type(src)}\nGröße: {human_size(self.fs.size(src))}\nGeändert: {date}"
        elif role == Qt.TextAlignmentRole and col in NUM_COLS:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        elif role == Qt.DecorationRole and col == COL_NAME and self.thumbnails:
            path = self.fs.filePath(src)
            if getattr(self, "folder_preview", False) and self.fs.isDir(src):
                imgs = folder_images(path)
                if imgs:
                    pms = []
                    for ip in imgs:
                        pm = self.thumbs.get(ip)
                        if pm is None:
                            self._fold_wait[ip] = path
                        else:
                            pms.append(pm)
                    if pms:
                        return folder_preview_icon(self.fs.fileIcon(src), pms, getattr(self, "tile_px", 96))
                return super().data(index, role)
            suf = Path(path).suffix[1:].lower()
            if suf in THUMB_SUFFIXES and not self.fs.isDir(src):
                pm = self.thumbs.get(path)
                if pm is not None:
                    fit = getattr(self, "image_fit", "fit")
                    if fit != "fit" and suf not in VIDEO_SUFFIXES:
                        pm = fitted_thumb(pm, path, fit, getattr(self, "tile_aspect", 1.0))
                    return QIcon(pm)
                if getattr(self, "placeholder", True):
                    return placeholder_icon("video" if suf in VIDEO_SUFFIXES else "pdf" if suf == "pdf" else "image")
        return super().data(index, role)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole and section in COL_LABELS:
            return COL_LABELS[section]
        return super().headerData(section, orientation, role)

    def _meta_updated(self, path):
        src = self.fs.index(path)
        if src.isValid():
            a = self.mapFromSource(src)
            if a.isValid():
                self.dataChanged.emit(a.siblingAtColumn(0), a.siblingAtColumn(N_COLS - 1), [Qt.DisplayRole])

    def _thumb_updated(self, path):
        folder = self._fold_wait.pop(path, None)
        if folder is not None:                  # Bild für eine Ordnervorschau – den Ordner neu zeichnen
            fsrc = self.fs.index(folder)
            fidx = self.mapFromSource(fsrc) if fsrc.isValid() else QModelIndex()
            if fidx.isValid():
                self.dataChanged.emit(fidx, fidx, [Qt.DecorationRole])
            return
        src = self.fs.index(path)
        if src.isValid():
            idx = self.mapFromSource(src)
            if idx.isValid():
                self.dataChanged.emit(idx, idx, [Qt.DecorationRole])
                # Größe des Bilds kann sich ändern (Platzhalter → Vorschaubild): Ansicht neu anordnen und
                # ganz neu zeichnen, sonst bleibt unter dem Bild ein „Geisterbild“ stehen
                if not hasattr(self, "_relayout"):
                    self._relayout = QTimer(self)
                    self._relayout.setSingleShot(True)
                    self._relayout.setInterval(60)
                    self._relayout.timeout.connect(self._do_relayout)
                self._relayout.start()

    def _do_relayout(self):
        for v in getattr(self, "views", ()):
            try:
                if v.isVisible():
                    v.scheduleDelayedItemsLayout()
                    v.viewport().update()
            except RuntimeError:
                pass

    def flags(self, index):
        f = super().flags(index)
        return f | Qt.ItemIsEditable if index.isValid() and index.column() == 0 else f

    # Ziehen & Ablegen: selbst erledigen (Ordner, andere Laufwerke, Fortschritt) statt QFileSystemModel
    drop_handler = None

    def mimeTypes(self):
        return list(super().mimeTypes()) + [ARK_SERVICE, ARK_PATH, PORTAL_MIME, "application/x-qt-image",
                                             "image/png", "text/plain"]

    def canDropMimeData(self, data, action, row, column, parent):
        return can_accept_drop(data) and self.drop_handler is not None

    def dropMimeData(self, data, action, row, column, parent):
        if not can_accept_drop(data) or self.drop_handler is None:
            return False
        target = None
        if parent.isValid():
            p = self.fs.filePath(self.mapToSource(parent))
            if os.path.isdir(p):
                target = p
        return self.drop_handler(data, target)


# ── Hintergrundarbeiten ───────────────────────────────────────────────────────

class FileWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, jobs, move):
        super().__init__()
        self.jobs, self.move, self.cancel = jobs, move, False
        self.done_jobs = []

    def run(self):
        errors = []
        total = len(self.jobs)
        for i, (src, dst) in enumerate(self.jobs):
            if self.cancel:
                break
            self.progress.emit(i, total, os.path.basename(src))
            try:
                if os.path.lexists(dst) and os.path.abspath(src) != os.path.abspath(dst):
                    if os.path.isdir(dst) and not os.path.islink(dst):
                        shutil.rmtree(dst)
                    else:
                        os.remove(dst)
                if self.move:
                    shutil.move(src, dst)
                elif os.path.isdir(src) and not os.path.islink(src):
                    shutil.copytree(src, dst, symlinks=True)
                else:
                    shutil.copy2(src, dst, follow_symlinks=False)
                self.done_jobs.append((src, dst))
            except Exception as e:  # noqa: BLE001 – Fehler sammeln und am Ende anzeigen
                errors.append(f"{os.path.basename(src)}: {e}")
        self.progress.emit(total, total, "")
        self.finished.emit(errors)


# ── Kopieren wie TeraCopy: Warteschlange, Tempo, Restzeit, Pause, Prüfen ─────

CHUNK = 4 * 1024 * 1024


def fmt_eta(sec):
    if sec is None or sec < 0 or sec > 360000:
        return "–"
    sec = int(sec)
    if sec < 60:
        return f"{sec} s"
    if sec < 3600:
        return f"{sec // 60}:{sec % 60:02d} min"
    return f"{sec // 3600}:{sec % 3600 // 60:02d} h"


def drop_cache(fd):
    """Seiten aus dem Zwischenspeicher werfen, damit beim Prüfen wirklich von der Platte gelesen wird."""
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    except (AttributeError, OSError):
        pass


def file_hash(path, engine=None):
    h = hashlib.blake2b(digest_size=32)
    with open(path, "rb") as f:
        drop_cache(f.fileno())
        while True:
            if engine is not None:
                engine.pause_ev.wait()
                if engine.cancel_task or engine.skip_file:
                    return None
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
            if engine is not None:
                engine._verified(len(b))
    return h.hexdigest()


class SkipFile(Exception):
    pass


class CancelTask(Exception):
    pass


def copy_meta(sp, dp, res=None):
    """Zeitstempel, Rechte und Zusatzinfos übernehmen – ohne die Kopie als fehlgeschlagen zu werten.
    Auf NAS/SMB/NFS lassen sich Rechte oder erweiterte Attribute oft nicht setzen (EPERM/ENOTSUP);
    die Datei selbst ist dann trotzdem vollständig kopiert."""
    try:
        shutil.copystat(sp, dp, follow_symlinks=False)
        return
    except OSError:
        pass
    try:
        st = os.stat(sp, follow_symlinks=False)
        os.utime(dp, ns=(st.st_atime_ns, st.st_mtime_ns), follow_symlinks=False)
    except (OSError, NotImplementedError):
        pass
    if res is not None:
        res["meta_warn"] = res.get("meta_warn", 0) + 1


def plain_error(e):
    """Fehlermeldung verständlich auf Deutsch."""
    import errno as _en
    no = getattr(e, "errno", None)
    text = {_en.ENOSPC: "Nicht genug Speicherplatz auf dem Ziel", _en.EACCES: "Keine Berechtigung",
            _en.EPERM: "Vorgang nicht erlaubt", _en.ENOENT: "Datei nicht (mehr) vorhanden",
            _en.EROFS: "Ziel ist schreibgeschützt", _en.ENAMETOOLONG: "Name zu lang für das Ziel",
            _en.EIO: "Lese-/Schreibfehler", _en.ETIMEDOUT: "Zeitüberschreitung (Netzwerk)",
            _en.EHOSTUNREACH: "Netzwerkziel nicht erreichbar", _en.ENOTCONN: "Netzwerkverbindung getrennt",
            _en.EINVAL: "Ungültiger Name für das Ziel (z. B. Zeichen wie : ? * auf NTFS/SMB)"}.get(no)
    return f"{text} ({e.strerror or e})" if text else str(e)


class KioStalled(Exception):
    pass


class CopyEngine(QThread):
    """Arbeitet eine Warteschlange von Kopier-/Verschiebeaufträgen nacheinander ab."""
    status = Signal(dict)
    task_done = Signal(dict)     # move, done, errors, verify_failed, verified, cancelled
    queue_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        import threading
        from collections import deque
        self.lock = threading.Lock()
        self.queue = deque()
        self.pause_ev = threading.Event()
        self.pause_ev.set()
        self.cancel_task = self.cancel_all = self.skip_file = False
        self.verify = False
        self.kio_direct = True
        self.current = None
        self._snap = {}
        self._last_emit = 0.0

    # Steuerung (aus dem GUI-Thread)
    def add(self, jobs, move, verify, target):
        with self.lock:
            self.queue.append({"jobs": jobs, "move": move, "verify": verify, "target": target})
        self.queue_changed.emit()
        if not self.isRunning():
            self.cancel_all = False
            self.start()

    def pending(self):
        with self.lock:
            return list(self.queue)

    def remove_pending(self, i):
        with self.lock:
            if 0 <= i < len(self.queue):
                del self.queue[i]
        self.queue_changed.emit()

    def take_pending(self, i):
        """Auftrag i aus der Warteschlange herausnehmen (z. B. um ihn parallel zu starten)."""
        with self.lock:
            if not (0 <= i < len(self.queue)):
                return None
            items = list(self.queue)
            t = items.pop(i)
            self.queue.clear()
            self.queue.extend(items)
        self.queue_changed.emit()
        return t

    def move_pending(self, i, j):
        """Auftrag i in der Warteschlange an Stelle j schieben (0 = als Nächstes)."""
        with self.lock:
            n = len(self.queue)
            if not (0 <= i < n) or i == j:
                return
            j = max(0, min(n - 1, j))
            items = list(self.queue)
            t = items.pop(i)
            items.insert(j, t)
            self.queue.clear()
            self.queue.extend(items)
        self.queue_changed.emit()

    def set_paused(self, paused):
        (self.pause_ev.clear if paused else self.pause_ev.set)()

    def paused(self):
        return not self.pause_ev.is_set()

    def cancel(self, everything=False):
        if everything:
            with self.lock:
                self.queue.clear()
            self.cancel_all = True
            self.queue_changed.emit()
        self.cancel_task = True
        self.pause_ev.set()

    def busy(self):
        return self.isRunning()

    # Arbeit (im Hintergrund)
    def run(self):
        while True:
            with self.lock:
                if not self.queue or self.cancel_all:
                    self.current = None
                    return
                task = self.queue.popleft()
                self.current = task
            self.queue_changed.emit()
            self.cancel_task = self.skip_file = False
            self.verify = task["verify"]
            self._run_task(task)

    def _emit(self, force=False):
        now = time.monotonic()
        if not force and now - self._last_emit < 0.12:
            return
        self._last_emit = now
        s = self._snap
        el = max(0.001, now - s["start"] - s["paused_for"])
        moved = s["bytes_done"] + s["verify_done"]
        speed = moved / el
        rest = (s["bytes_total"] - s["bytes_done"]) + (s["verify_total"] - s["verify_done"])
        res = getattr(self, "_res", None)
        errs = (len(res["errors"]) + len(res["verify_failed"])) if res else 0
        snap = dict(s, speed=speed, eta=(rest / speed) if speed > 1 else None, paused=self.paused(),
                    queued=len(self.queue), errors=errs)
        self.status.emit(snap)

    def _verified(self, n):
        self._snap["verify_done"] += n
        self._emit()

    def _plan(self, jobs, move):
        """Aufträge in einzelne Dateien zerlegen. Verschieben auf demselben Laufwerk = Umbenennen."""
        plan, total = [], 0
        for src, dst in jobs:
            if self.cancel_task:
                break
            try:
                same_dev = os.stat(src, follow_symlinks=False).st_dev == os.stat(os.path.dirname(dst) or "/").st_dev
            except OSError:
                same_dev = False
            if move and same_dev:
                plan.append((src, dst, "rename", []))
                continue
            items = []
            if os.path.isdir(src) and not os.path.islink(src):
                items.append(("dir", src, dst, 0))
                for folder, dirs, files in os.walk(src):
                    rel = os.path.relpath(folder, src)
                    base = dst if rel == "." else os.path.join(dst, rel)
                    for d in list(dirs):
                        sp = os.path.join(folder, d)
                        if os.path.islink(sp):
                            items.append(("link", sp, os.path.join(base, d), 0))
                            dirs.remove(d)
                        else:
                            items.append(("dir", sp, os.path.join(base, d), 0))
                    for f in files:
                        sp = os.path.join(folder, f)
                        if os.path.islink(sp):
                            items.append(("link", sp, os.path.join(base, f), 0))
                        else:
                            try:
                                n = os.path.getsize(sp)
                            except OSError:
                                n = 0
                            items.append(("file", sp, os.path.join(base, f), n))
                            total += n
            elif os.path.islink(src):
                items.append(("link", src, dst, 0))
            else:
                n = os.path.getsize(src) if os.path.exists(src) else 0
                items.append(("file", src, dst, n))
                total += n
            plan.append((src, dst, "copy", items))
        return plan, total

    def _run_task(self, task):
        move, jobs = task["move"], task["jobs"]
        res = {"move": move, "done": [], "errors": [], "verify_failed": [], "verified": 0, "cancelled": False,
               "target": task["target"], "failed": [], "meta_warn": 0}
        self._res = res
        self._snap = {"move": move, "target": task["target"], "name": "Wird vorbereitet …", "src": "",
                      "file_done": 0, "file_total": 0, "bytes_done": 0, "bytes_total": 0, "files_done": 0,
                      "files_total": 0, "verify_done": 0, "verify_total": 0, "verifying": False,
                      "start": time.monotonic(), "paused_for": 0.0}
        self._emit(True)
        plan, total = self._plan(jobs, move)
        nfiles = sum(1 for _s, _d, kind, items in plan for it in items if it[0] == "file") + \
            sum(1 for _s, _d, kind, _i in plan if kind == "rename")
        self._snap.update(bytes_total=total, files_total=nfiles,
                          verify_total=total if self.verify else 0, start=time.monotonic())
        for src, dst, kind, items in plan:
            if self.cancel_task:
                res["cancelled"] = True
                break
            try:
                if os.path.lexists(dst) and os.path.abspath(src) != os.path.abspath(dst):
                    if os.path.isdir(dst) and not os.path.islink(dst):
                        shutil.rmtree(dst)
                    else:
                        os.remove(dst)
                if kind == "rename":
                    self._snap.update(name=os.path.basename(src), src=src)
                    os.rename(src, dst)
                    self._snap["files_done"] += 1
                    res["done"].append((src, dst))
                    self._emit()
                    continue
                ok = self._copy_items(items, res)
                if ok and move:
                    if os.path.isdir(src) and not os.path.islink(src):
                        shutil.rmtree(src)
                    else:
                        os.remove(src)
                if ok:
                    res["done"].append((src, dst))
            except CancelTask:
                res["cancelled"] = True
                break
            except Exception as e:  # noqa: BLE001
                res["errors"].append(f"{os.path.basename(src)}: {plain_error(e)}")
                res["failed"].append((src, dst))
        self._snap["name"] = ""
        self._emit(True)
        self.task_done.emit(res)

    def _copy_items(self, items, res):
        ok = True
        dirs = []
        for kind, sp, dp, size in items:
            if self.cancel_task:
                raise CancelTask()
            try:
                if kind == "dir":
                    os.makedirs(dp, exist_ok=True)
                    dirs.append((sp, dp))
                elif kind == "link":
                    if os.path.lexists(dp):
                        os.remove(dp)
                    os.symlink(os.readlink(sp), dp)
                else:
                    self._copy_file(sp, dp, size, res)
            except SkipFile:
                ok = False
                res["errors"].append(f"{os.path.basename(sp)}: übersprungen")
                try:
                    os.remove(dp)
                except OSError:
                    pass
                self.skip_file = False
            except CancelTask:
                try:
                    if kind == "file":
                        os.remove(dp)
                except OSError:
                    pass
                raise
            except Exception as e:  # noqa: BLE001
                ok = False
                res["errors"].append(f"{os.path.basename(sp)}: {plain_error(e)}")
                if kind == "file":
                    res["failed"].append((sp, dp))
        for sp, dp in reversed(dirs):
            copy_meta(sp, dp, res)
        return ok

    def _wait_pause(self):
        s = self._snap
        if not self.pause_ev.is_set():
            t0 = time.monotonic()
            self._emit(True)
            self.pause_ev.wait()
            s["paused_for"] += time.monotonic() - t0

    def _copy_file(self, sp, dp, size, res):
        s = self._snap
        s.update(name=os.path.basename(sp), src=sp, file_done=0, file_total=size, verifying=False)
        self._emit(True)
        h = hashlib.blake2b(digest_size=32) if self.verify else None
        use_kio = self.kio_direct and (kiofuse_match(sp) or kiofuse_match(dp)) and KIOCLIENT and \
            kio_url(dp if kiofuse_match(dp) else sp)
        if use_kio:
            try:
                self._copy_kio(sp, dp, size)
            except KioStalled:                     # KIO kommt nicht in Gang → wie bisher über kio-fuse kopieren
                use_kio = False
                self.kio_direct = False            # für den Rest dieses Auftrags nicht nochmal versuchen
                s["bytes_done"] -= s["file_done"]
                s["file_done"] = 0
        if use_kio:
            if h is not None:                      # Prüfsumme der Quelle für den Vergleich danach
                got = file_hash(sp, self)
                if got is None:
                    raise CancelTask() if self.cancel_task else SkipFile()
                h = got
        else:
            net = bool(kiofuse_match(sp) or kiofuse_match(dp)) or is_network(os.path.dirname(dp)) \
                or is_network(os.path.dirname(sp))
            # ohne Prüfen: der Kernel kopiert (wie cp); mit Prüfen bleibt es beim eigenen Lesen, weil die
            # Prüfsumme der Quelle dabei gleich mitläuft (sonst müsste die Quelle ein zweites Mal gelesen werden)
            t0 = time.monotonic()
            done = (not net) and h is None and self._copy_kernel(sp, dp, size, False)
            if not done:
                self._how = "Netz" if net else ("eigenes Lesen (Prüfen an)" if h is not None else "eigenes Lesen")
                h = self._copy_stream(sp, dp, size, h)
            if COPY_DEBUG:
                dt = max(0.001, time.monotonic() - t0)
                print(f"[kopieren] {os.path.basename(sp)}: {human_size(size)} in {dt:.2f} s = "
                      f"{size / dt / 1e6:.0f} MB/s über {self._how}", flush=True)
            copy_meta(sp, dp, res)
        s["files_done"] += 1
        if h is None and self.verify:              # „Prüfen“ erst während dieser Datei eingeschaltet
            got = file_hash(sp, self)
            if got is None:
                raise CancelTask() if self.cancel_task else SkipFile()
            h = got
        if h is not None:
            s["verifying"] = True
            self._emit(True)
            got = file_hash(dp, self)
            if got is None:
                if self.cancel_task:
                    raise CancelTask()
                raise SkipFile()
            if got != (h if isinstance(h, str) else h.hexdigest()):
                res["verify_failed"].append(dp)
                res.setdefault("verify_pairs", []).append((sp, dp))
            else:
                res["verified"] += 1
            s["verifying"] = False


    def _copy_kernel(self, sp, dp, size, verify):
        """Lokal → lokal: der Kernel kopiert direkt (copy_file_range, sonst sendfile) – ohne den Umweg über
        Python-Speicher. Auf demselben btrfs ggf. sofort (Reflink). False = Kernel kann es nicht, normal kopieren."""
        s = self._snap
        step = 64 * 1024 * 1024
        mode = "range" if hasattr(os, "copy_file_range") else "sendfile"
        self._how = "copy_file_range"
        with open(sp, "rb") as fi, open(dp, "wb") as fo:
            fdi, fdo = fi.fileno(), fo.fileno()
            try:
                os.posix_fadvise(fdi, 0, 0, os.POSIX_FADV_SEQUENTIAL)
            except (AttributeError, OSError):
                pass
            pos = 0
            while True:
                self._wait_pause()
                if self.cancel_task:
                    raise CancelTask()
                if self.skip_file:
                    raise SkipFile()
                try:
                    if mode == "range":
                        n = os.copy_file_range(fdi, fdo, step)
                    else:
                        n = os.sendfile(fdo, fdi, pos, step)
                except OSError as e:
                    if pos == 0 and e.errno in (errno.EXDEV, errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP,
                                                errno.ENOTSUP, errno.EBADF):
                        if mode == "range":            # z. B. zwischen verschiedenen Dateisystemen → sendfile
                            mode = "sendfile"
                            self._how = f"sendfile (copy_file_range: {errno.errorcode.get(e.errno, e.errno)})"
                            continue
                        return False                   # auch sendfile geht nicht → normal kopieren
                    raise
                if n == 0:
                    if pos == 0 and size > 0:          # nichts kopiert, obwohl die Datei Inhalt hat
                        if mode == "range":
                            mode = "sendfile"
                            continue
                        return False
                    break
                pos += n
                s["file_done"] += n
                s["bytes_done"] += n
                self._emit()
            if verify:                                 # Ziel danach wirklich von der Platte lesen
                fo.flush()
                os.fsync(fdo)
                drop_cache(fdo)
        return True

    def _copy_stream(self, sp, dp, size, h):
        """Lesen und Schreiben gleichzeitig: ein Lese-Thread füllt eine Warteschlange, hier wird geschrieben.
        Vorher lief beides abwechselnd – im Netzwerk wartete jedes Stück auf das vorige."""
        import queue
        import threading
        s = self._snap
        net = bool(kiofuse_match(sp) or kiofuse_match(dp)) or is_network(os.path.dirname(dp))
        chunk = CHUNK * 4
        q = queue.Queue(maxsize=4)
        stop = threading.Event()

        def reader():
            try:
                with open(sp, "rb") as fi:
                    while not stop.is_set():
                        b = fi.read(chunk)
                        q.put(b)
                        if not b:
                            return
            except BaseException as e:  # noqa: BLE001
                q.put(e)

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        try:
            with open(dp, "wb") as fo:
                while True:
                    self._wait_pause()
                    if self.cancel_task:
                        raise CancelTask()
                    if self.skip_file:
                        raise SkipFile()
                    b = q.get()
                    if isinstance(b, BaseException):
                        raise b
                    if not b:
                        break
                    fo.write(b)
                    if h is not None:
                        h.update(b)
                    s["file_done"] += len(b)
                    s["bytes_done"] += len(b)
                    self._emit()
                if h is not None:
                    fo.flush()
                    os.fsync(fo.fileno())
                    drop_cache(fo.fileno())
        finally:
            stop.set()
            while t.is_alive():                    # Leser freigeben, falls er an der vollen Warteschlange hängt
                try:
                    q.get_nowait()
                except queue.Empty:
                    t.join(0.05)
        return h

    def _copy_kio(self, sp, dp, size):
        """Netzlaufwerk (kio-fuse): direkt über KIO kopieren wie Dolphin – ohne den Umweg über das
        FUSE-Dateisystem (das schreibt erst lokal zwischen und lädt danach hoch). Fortschritt aus /proc/…/io."""
        import signal
        s = self._snap
        src = kio_url(sp) if kiofuse_match(sp) else QUrl.fromLocalFile(sp).toString(QUrl.FullyEncoded)
        dst = kio_url(dp) if kiofuse_match(dp) else QUrl.fromLocalFile(dp).toString(QUrl.FullyEncoded)
        if os.path.lexists(dp):                    # Ersetzen wurde vorher bestätigt – genau wie im Terminal kopieren
            os.remove(dp)
        log_dir = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "neoexplorer"
        log_dir.mkdir(parents=True, exist_ok=True)
        log = open(log_dir / "kio-kopieren.log", "ab")
        log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} {hide_password(src)} → {hide_password(dst)}\n".encode())
        log.flush()
        env = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}   # Umleitung (xcb) nicht vererben
        # Ausgabe in eine Datei statt in eine Pipe: eine volle, ungelesene Pipe hält kioclient sonst an
        proc = subprocess.Popen([KIOCLIENT, "--noninteractive", "copy", src, dst],
                                stdout=log, stderr=log, env=env, start_new_session=True)
        self._kio_log = log
        t_start = time.monotonic()
        base = s["bytes_done"]
        local_dst = not kiofuse_match(dp)
        stopped = False
        track = {}
        try:
            while proc.poll() is None:
                if not self.pause_ev.is_set() and not stopped:
                    os.killpg(proc.pid, signal.SIGSTOP)
                    stopped = True
                if stopped and self.pause_ev.is_set():
                    os.killpg(proc.pid, signal.SIGCONT)
                    stopped = False
                if stopped:
                    self._wait_pause()
                    continue
                if self.cancel_task or self.skip_file:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                    raise CancelTask() if self.cancel_task else SkipFile()
                done = 0
                if local_dst:
                    for cand in (dp, dp + ".part"):
                        try:
                            done = max(done, os.stat(cand).st_size)
                        except OSError:
                            pass
                else:
                    # Hochladen: KIO-Worker läuft nicht immer als Kindprozess – darum zusätzlich die gesendeten
                    # Bytes des Rechners zählen (/proc/net/dev); der größere Wert gilt
                    done = source_read_pos(proc.pid, sp, track)
                    tx = net_bytes()[1]
                    track.setdefault("tx0", tx)
                    done = max(done, tx - track["tx0"])
                if size and done < 64 * 1024 and time.monotonic() - t_start > 8:
                    os.killpg(proc.pid, signal.SIGKILL)   # nach 8 s kaum etwas übertragen: KIO hängt (z. B. Anmeldung)
                    proc.wait()
                    if local_dst:
                        try:
                            os.remove(dp)
                        except OSError:
                            pass
                    raise KioStalled()
                done = max(s["file_done"], min(max(0, done), max(0, size - 1)))
                s["bytes_done"] = base + done
                s["file_done"] = done
                self._emit()
                time.sleep(0.2)
        finally:
            if stopped and proc.poll() is None:
                os.killpg(proc.pid, signal.SIGCONT)
            try:
                log.write(f"Ende: Code {proc.poll()}, {s.get('file_done', 0)} von {size} Bytes\n".encode())
                log.close()
            except (OSError, ValueError):
                pass
        if proc.returncode != 0:
            raise OSError(f"KIO-Kopie fehlgeschlagen (Code {proc.returncode}) – Details in ~/.cache/neoexplorer/kio-kopieren.log")
        s["bytes_done"] = base + size
        s["file_done"] = size
        self._emit(True)
        try:
            os.stat(dp)                            # kio-fuse soll die neue Datei gleich kennen
        except OSError:
            pass


class NeoTitle(QWidget):
    """Eigene Titelleiste für kleine Fenster (Kopieren, Optionen …) – passend zum Hauptfenster."""

    def __init__(self, dlg, closable=True, minimizable=False):
        super().__init__(dlg)
        self.dlg = dlg
        self.setObjectName("neotitle")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 0, 0, 0)
        lay.setSpacing(0)
        self.label = QLabel(dlg.windowTitle())
        f = self.label.font()
        f.setBold(True)
        self.label.setFont(f)
        lay.addWidget(self.label, 1)
        if minimizable:
            m = QToolButton()
            m.setObjectName("winbtn")
            m.setText("\u2014")
            m.setToolTip("Minimieren")
            m.setAutoRaise(True)
            m.clicked.connect(dlg.showMinimized)
            lay.addWidget(m, 0, Qt.AlignTop)
        if closable:
            b = QToolButton()
            b.setObjectName("winclose")
            b.setText("\u2715")
            b.setToolTip("Schließen")
            b.setAutoRaise(True)
            b.clicked.connect(dlg.close)
            lay.addWidget(b, 0, Qt.AlignTop)
        dlg.windowTitleChanged.connect(self.label.setText)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.dlg.windowHandle():
            self.dlg.windowHandle().startSystemMove()


def neo_seamless(dlg, win):
    """Kleines Fenster aus einem Guss: Reiter-Seitenfläche, Bildlaufbereiche und Seiten durchsichtig – sichtbar ist
    nur die eine Fläche des Fensters; Eingabefelder bei Glas leicht durchscheinend."""
    name = dlg.objectName() or "neodlg"
    light = QColor(getattr(win, "colors", DARK).get("window", "#202020")).lightness() > 128
    glass = getattr(win, "glass", win.cfg["glass"])
    c = getattr(win, "colors", DARK)
    fldb = ("rgba(0,0,0,0.12)" if light else "rgba(255,255,255,0.12)") if glass else c.get("fieldBorder", "#444")
    qss = f"""
        QDialog#{name} QTabWidget::pane {{ background: transparent; border: none; border-top: 1px solid {fldb};
            border-radius: 0; top: -1px; }}
        QDialog#{name} QTabWidget, QDialog#{name} QStackedWidget, QDialog#{name} QScrollArea,
        QDialog#{name} QScrollArea > QWidget, QDialog#{name} QScrollArea > QWidget > QWidget {{ background: transparent; }}"""
    if glass:
        fld = "rgba(0,0,0,0.04)" if light else "rgba(255,255,255,0.06)"
        qss += f"""
        QDialog#{name} QComboBox, QDialog#{name} QSpinBox, QDialog#{name} QLineEdit, QDialog#{name} QPlainTextEdit,
        QDialog#{name} QTextEdit, QDialog#{name} QListWidget, QDialog#{name} QTreeWidget {{
            background: {fld}; border: 1px solid {fldb}; border-radius: 6px; }}
        QDialog#{name} QComboBox {{ padding: 3px 8px; }}"""
    dlg.setStyleSheet(dlg.styleSheet() + qss)
    for area in dlg.findChildren(QScrollArea):
        area.viewport().setAutoFillBackground(False)
        if area.widget() is not None:
            area.widget().setAutoFillBackground(False)


def neo_frame(dlg, win, closable=True, minimizable=False):
    """Kleines Fenster im Neo-Look: eigene Titelleiste (wenn im Hauptfenster aktiv) und dieselbe
    durchscheinende Fläche mit Unschärfe wie das Hauptfenster (wenn Transparenz an ist)."""
    cfg = win.cfg
    lay = dlg.layout()
    if cfg["ownTitlebar"] and isinstance(lay, QBoxLayout):
        dlg.setWindowFlags((dlg.windowFlags() | Qt.FramelessWindowHint) & ~Qt.WindowContextHelpButtonHint)
        m = lay.contentsMargins()
        lay.setContentsMargins(m.left(), 6, max(6, m.right() - 10), m.bottom())
        lay.insertWidget(0, NeoTitle(dlg, closable, minimizable))
    c = getattr(win, "colors", DARK)
    name = dlg.objectName() or "neodlg"
    dlg.setObjectName(name)
    if getattr(win, "glass", cfg["glass"]):
        a = max(0.3, min(1.0, cfg["glassOpacity"] / 100))
        dlg.setAttribute(Qt.WA_TranslucentBackground, True)
        fill = qcolor(hex_rgba(c["window"], min(1.0, a + 0.06)))
        edge = QColor(c["border"])

        class _Surface(QObject):
            """Durchscheinende Fläche selbst malen – bei durchsichtigen Fenstern malt Qt den Hintergrund nicht."""
            def eventFilter(self, obj, ev):
                if ev.type() == QEvent.Paint:
                    p = QPainter(obj)
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(edge, 1))
                    p.setBrush(fill)
                    rr = max(2, min(16, cfg["cornerRadius"])) if cfg["roundCorners"] else 8
                    p.drawRoundedRect(QRectF(obj.rect()).adjusted(0.5, 0.5, -0.5, -0.5), rr, rr)
                    p.end()
                return False
        dlg._surface = _Surface(dlg)
        dlg.installEventFilter(dlg._surface)
        if cfg["glassBlur"]:
            class _Blur(QObject):
                def eventFilter(self, obj, ev):
                    if ev.type() in (QEvent.Show, QEvent.Resize):
                        QTimer.singleShot(0, lambda: set_kde_blur(obj, True, 8))
                    return False
            dlg._blur = _Blur(dlg)
            dlg.installEventFilter(dlg._blur)
    elif cfg["ownTitlebar"] and cfg["roundCorners"]:
        dlg.setAttribute(Qt.WA_TranslucentBackground, True)
        fill2 = QColor(c["window"])
        edge2 = QColor(c["border"])
        rad = max(2, min(16, cfg["cornerRadius"]))

        class _Solid(QObject):
            def eventFilter(self, obj, ev):
                if ev.type() == QEvent.Paint:
                    p = QPainter(obj)
                    p.setRenderHint(QPainter.Antialiasing)
                    p.setPen(QPen(edge2, 1))
                    p.setBrush(fill2)
                    p.drawRoundedRect(QRectF(obj.rect()).adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
                    p.end()
                return False
        dlg._surface = _Solid(dlg)
        dlg.installEventFilter(dlg._surface)
        dlg.setStyleSheet(f"QDialog#{name} {{ background: transparent; }}")
    elif cfg["ownTitlebar"]:
        dlg.setStyleSheet(f"QDialog#{name} {{ border: 1px solid {c['border']}; }}")
    neo_seamless(dlg, win)                   # aus einem Guss: keine eigene Seitenfläche hinter Reitern/Bildlauf


class CopyReport(QDialog):
    """Ergebnis eines Kopierauftrags mit Problemen – im Neo-Look, mit Grund je Datei, Kopieren der Liste und
    erneutem Versuch für die fehlgeschlagenen Dateien."""

    def __init__(self, explorer, r):
        super().__init__(explorer)
        self.ex, self.r = explorer, r
        self.setWindowTitle("Kopieren – Probleme")
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.resize(620, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(8)
        n_err, n_ver = len(r["errors"]), len(r["verify_failed"])
        ok = len(r["done"])
        head = QLabel(f"<b>{ok} Element{'' if ok == 1 else 'e'} übertragen</b>"
                      + (f" · {n_err} nicht übertragen" if n_err else "")
                      + (f" · {n_ver} weichen vom Original ab" if n_ver else ""))
        head.setTextFormat(Qt.RichText)
        lay.addWidget(head)
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        pairs = dict((dp, (sp, dp)) for sp, dp in r.get("verify_pairs", []))
        for t in r["verify_failed"]:
            it = QListWidgetItem("Abweichung: " + t)
            it.setForeground(QColor("#ff9b8a"))
            it.setData(Qt.UserRole, pairs.get(t))
            self.list.addItem(it)
        failed = list(r.get("failed", []))
        for t in r["errors"]:
            it = QListWidgetItem(t)
            it.setForeground(QColor("#ff9b8a"))
            pair = next((pr for pr in failed if t.startswith(os.path.basename(pr[0].rstrip("/")) + ":")), None)
            if pair:
                failed.remove(pair)
            it.setData(Qt.UserRole, pair)
            self.list.addItem(it)
        self.list.itemSelectionChanged.connect(self._sel_changed)
        lay.addWidget(self.list, 1)
        if r.get("meta_warn"):
            hint = QLabel(f"Hinweis: Bei {r['meta_warn']} Element{'' if r['meta_warn'] == 1 else 'en'} konnten Rechte "
                          "oder Zusatzinfos auf dem Ziel nicht übernommen werden – der Inhalt ist vollständig kopiert.")
            hint.setWordWrap(True)
            hint.setObjectName("dim")
            lay.addWidget(hint)
        row = QHBoxLayout()
        b_copy = QPushButton("Liste kopieren")
        b_copy.clicked.connect(self._copy_list)
        row.addWidget(b_copy)
        row.addStretch(1)
        self.b_sel = QPushButton("Markierte erneut kopieren")
        self.b_sel.setEnabled(False)
        self.b_sel.clicked.connect(lambda: self._retry(True))
        row.addWidget(self.b_sel)
        self.b_retry = QPushButton("Alle erneut kopieren")
        self.b_retry.setEnabled(bool(self._pairs(False)))
        self.b_retry.clicked.connect(lambda: self._retry(False))
        row.addWidget(self.b_retry)
        b_close = QPushButton("Schließen")
        b_close.clicked.connect(self.close)
        row.addWidget(b_close)
        for b in (b_copy, self.b_sel, self.b_retry, b_close):
            b.setObjectName("copybtn")
        lay.addLayout(row)
        self.setObjectName("copywin")
        neo_frame(self, explorer)
        c = explorer.colors
        self.setStyleSheet(self.styleSheet() +
                           f"QPushButton#copybtn {{ background: {c['hover']}; color: {c['text']}; border: 1px solid "
                           f"{c['buttonBorder']}; border-radius: 6px; padding: 5px 14px; }}"
                           f"QPushButton#copybtn:hover {{ background: {c.get('hover2', c['buttonHover'])}; }}"
                           f"QPushButton#copybtn:disabled {{ color: {c['textDim']}; }}"
                           f"QListWidget {{ background: transparent; border: 1px solid {c['fieldBorder']}; border-radius: 6px; }}")

    def _copy_list(self):
        lines = [self.list.item(i).text() for i in range(self.list.count())]
        QGuiApplication.clipboard().setText("\n".join(lines))

    def _pairs(self, selected):
        items = self.list.selectedItems() if selected else [self.list.item(i) for i in range(self.list.count())]
        out = []
        for it in items:
            pr = it.data(Qt.UserRole)
            if pr and os.path.exists(pr[0]) and tuple(pr) not in out:
                out.append(tuple(pr))
        return out

    def _sel_changed(self):
        self.b_sel.setEnabled(bool(self._pairs(True)))

    def _retry(self, selected=False):
        """Erneut als eigener Auftrag – gleiches Ziel, immer mit Prüfen; die fehlerhafte Kopie wird ersetzt."""
        jobs = self._pairs(selected)
        if not jobs:
            return
        ex = self.ex
        ex.engine.kio_direct = ex.cfg["kioCopy"]
        ex.engine.add(jobs, self.r["move"], True, os.path.dirname(jobs[0][1]))
        QTimer.singleShot(350, lambda: ex.copy_window.show() if ex.engine.busy() else None)
        if selected:
            for it in self.list.selectedItems():
                self.list.takeItem(self.list.row(it))
            if self.list.count():
                return
        self.close()


class NeoBar(QWidget):
    """Fortschrittsbalken im Neo-Look (Höhe, Farbe, runde/eckige Enden aus den Optionen)."""

    def __init__(self, win, kind="total"):
        super().__init__()
        self.win, self.kind = win, kind
        self.frac = 0.0
        self.verifying = False
        self.apply()

    def apply(self):
        cfg = self.win.cfg
        h = cfg["barHeight"] if cfg["copyBarLikeDrive"] and self.kind == "total" else \
            cfg["copyBarHeight"] if self.kind == "total" else cfg["copyFileBarHeight"]
        self.setFixedHeight(max(2, int(h)))
        self.update()

    def setValue(self, v):              # 0 … 1000 wie QProgressBar
        f = max(0.0, min(1.0, v / 1000))
        if abs(f - self.frac) > 0.0005:
            self.frac = f
            self.update()

    def _color(self):
        cfg, c = self.win.cfg, self.win.colors
        if self.verifying:
            return qcolor(cfg["copyVerifyColor"] or "#6ccb5f")
        if cfg["copyBarLikeDrive"]:
            return DriveDelegate.bar_color(DriveDelegate(self.win), 0.0, c)
        key = "copyBarColor" if self.kind == "total" else "copyFileBarColor"
        if cfg[key]:
            return qcolor(cfg[key])
        col = QColor(c["accent"])
        if self.kind != "total":
            col.setAlphaF(0.75)
        return col

    def paintEvent(self, _e):
        cfg, c = self.win.cfg, self.win.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        if cfg["copyBarLikeDrive"]:
            rad = min(cfg["barRadius"], r.height() / 2)
            bgc = cfg["barBg"]
        else:
            rad = r.height() / 2 if cfg["copyBarRound"] else 0
            bgc = cfg["copyBarBg"]
        bg = qcolor(bgc) if bgc else qcolor(c["fieldBorder"])
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(r, rad, rad)
        if self.frac > 0:
            fill = QRectF(r.left(), r.top(), max(r.height() if rad else 2.0, r.width() * self.frac), r.height())
            p.setBrush(self._color())
            p.drawRoundedRect(fill, rad, rad)


class SpeedGraph(QWidget):
    """Tempo-Verlauf als Kurve wie bei Windows 11 („Mehr Details“)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.points = []            # (Anteil fertig, Tempo)
        self.setFixedHeight(64)

    def reset(self):
        self.points = []
        self.update()

    def add(self, frac, speed):
        if self.points and frac < self.points[-1][0] - 0.02:
            self.points = []        # neuer Auftrag
        if not self.points or frac - self.points[-1][0] >= 0.004:
            self.points.append((frac, float(speed or 0)))
            self.update()

    def paintEvent(self, _e):
        c = self.win.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        edge = qcolor(c["fieldBorder"])
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r, 6, 6)
        if len(self.points) < 2:
            return
        top = max(sp for _f, sp in self.points) or 1
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.moveTo(r.left(), r.bottom())
        for f, sp in self.points:
            path.lineTo(r.left() + f * r.width(), r.bottom() - (sp / top) * (r.height() - 8))
        last = self.points[-1][0]
        path.lineTo(r.left() + last * r.width(), r.bottom())
        path.closeSubpath()
        acc = QColor(self.win.cfg["copyGraphColor"] or self.win.colors["accent"])
        fill = QColor(acc)
        fill.setAlphaF(0.28)
        p.setPen(QPen(acc, 1.2))
        p.setBrush(fill)
        p.drawPath(path)
        p.setPen(qcolor(c["textDim"]))
        p.drawText(r.adjusted(8, 4, -8, -4), Qt.AlignTop | Qt.AlignRight, f"max. {human_size(int(top))}/s")


AFTER_ACTIONS = (("none", "Nichts tun"), ("shutdown", "PC herunterfahren"), ("reboot", "Neu starten"),
                 ("suspend", "Energie sparen"), ("logout", "Abmelden"))


def power_action(key):
    """Herunterfahren/Neustart/Abmelden über KDE (Sitzung wird sauber beendet, Programme fragen ggf. nach),
    sonst systemd. Energie sparen über logind."""
    kde = {"shutdown": "logoutAndShutdown", "reboot": "logoutAndReboot", "logout": "logout"}.get(key)
    from PySide6.QtDBus import QDBus, QDBusConnection, QDBusMessage
    if kde:
        msg = QDBusMessage.createMethodCall("org.kde.Shutdown", "/Shutdown", "org.kde.Shutdown", kde)
        reply = QDBusConnection.sessionBus().call(msg, QDBus.Block, 5000)
        if reply.type() != QDBusMessage.ErrorMessage:
            return True
    cmd = {"shutdown": ["systemctl", "poweroff"], "reboot": ["systemctl", "reboot"],
           "suspend": ["systemctl", "suspend"], "logout": ["loginctl", "terminate-session", os.environ.get("XDG_SESSION_ID", "")]}.get(key)
    return bool(cmd) and QProcess.startDetached(cmd[0], cmd[1:])


class PowerCountdown(QDialog):
    """„PC wird in 60 s heruntergefahren“ – mit Abbrechen und Sofort."""

    def __init__(self, explorer, key, secs):
        # eigenes Fenster: das Explorer-Fenster kann längst geschlossen (im Hintergrund geparkt) sein
        super().__init__(None)
        self.setWindowFlag(Qt.Window, True)
        self.setWindowIcon(explorer.windowIcon())
        self.ex = explorer
        explorer._power_dlg = self
        self.key, self.left = key, max(5, int(secs))
        self.setWindowTitle("Kopieren fertig")
        self.setAttribute(Qt.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 18, 22, 16)
        lay.setSpacing(10)
        self.label = QLabel()
        self.label.setTextFormat(Qt.RichText)
        lay.addWidget(self.label)
        self.bar = QProgressBar()
        self.bar.setRange(0, self.left)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        row.addStretch(1)
        now = QPushButton("Jetzt")
        now.clicked.connect(self._go)
        cancel = QPushButton("Abbrechen")
        cancel.setDefault(True)
        cancel.clicked.connect(self.close)
        for b in (now, cancel):
            b.setObjectName("copybtn")
            row.addWidget(b)
        lay.addLayout(row)
        self.setObjectName("copywin")
        neo_frame(self, explorer)
        c = explorer.colors
        self.setStyleSheet(self.styleSheet() +
                           f"QPushButton#copybtn {{ background: {c['hover']}; color: {c['text']}; border: 1px solid "
                           f"{c['buttonBorder']}; border-radius: 6px; padding: 5px 16px; }}"
                           f"QProgressBar {{ background: {c['hover']}; border: none; border-radius: 3px; }}"
                           f"QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}")
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        self._show()
        self.resize(420, self.sizeHint().height())

    def _show(self):
        verb = dict(AFTER_ACTIONS).get(self.key, "")
        self.label.setText(f"<b>Alle Kopieraufträge sind fertig.</b><br>{verb} in <b>{self.left} s</b> …")
        self.bar.setValue(self.left)

    def _tick(self):
        self.left -= 1
        if self.left <= 0:
            self._go()
            return
        self._show()

    def _go(self):
        self.timer.stop()
        self.close()
        if not power_action(self.key):
            neo_warning(self.ex, APP_NAME, "Das hat nicht geklappt – bitte selbst ausführen.")


class CopyWindow(QDialog):
    """Eigenes Fortschrittsfenster: Datei, Gesamtfortschritt, Tempo, Restzeit, Warteschlange."""

    def __init__(self, explorer, engine):
        # Eigenständiges Fenster (ohne Eltern): wird nicht mit dem Explorer minimiert, liegt in der Taskleiste
        # unter dem Neo-Explorer-Symbol (gleiches Programm)
        own = explorer.cfg["copyOwnWindow"]
        super().__init__(None if own else explorer)
        self.ex, self.engine = explorer, engine
        if own:
            self.setWindowFlag(Qt.Window, True)
            self.setWindowIcon(explorer.windowIcon())
            explorer.destroyed.connect(self.deleteLater)
        self.setWindowTitle("Kopieren – Neo Explorer")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(False)
        self.setMinimumWidth(520)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(6)
        self.route = QLabel("Wird vorbereitet …")         # „Kopieren nach **Ziel**“
        self.route.setTextFormat(Qt.RichText)
        self.route.setWordWrap(True)
        lay.addWidget(self.route)
        self.head = QLabel("0 %")
        self.head.setObjectName("copypct")
        lay.addWidget(self.head)
        self.total = NeoBar(explorer, "total")
        lay.addWidget(self.total)
        lay.addSpacing(2)
        self.info = QLabel()
        self.info.setObjectName("dim")
        lay.addWidget(self.info)
        lay.addSpacing(4)
        self.file = QLabel()
        self.file.setObjectName("dim")
        lay.addWidget(self.file)
        self.filebar = NeoBar(explorer, "file")
        lay.addWidget(self.filebar)
        self.more = QToolButton()
        self.more.setObjectName("copymore")
        self.more.setCheckable(True)
        self.more.setAutoRaise(True)
        self.more.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.more.setArrowType(Qt.RightArrow)
        self.more.setText("Mehr Details")
        self.more.setChecked(bool(explorer.cfg["copyGraph"]))
        self.more.toggled.connect(self._toggle_more)
        lay.addWidget(self.more, 0, Qt.AlignLeft)
        self.graph = SpeedGraph(explorer)
        lay.addWidget(self.graph)
        self.verify = QCheckBox("Nach dem Kopieren prüfen (Prüfsumme, von der Platte gelesen)")
        self.verify.setChecked(explorer.cfg["copyVerify"])
        self.verify.toggled.connect(self._verify_toggled)
        lay.addWidget(self.verify)
        self.on_top = QCheckBox("Immer im Vordergrund")
        self.on_top.setChecked(explorer.cfg["copyOnTop"])
        self.on_top.toggled.connect(self._on_top_toggled)
        lay.addWidget(self.on_top)
        self.queue_label = QLabel("Warteschlange")
        self.queue_label.setObjectName("dim")
        lay.addWidget(self.queue_label)
        self.queue = QListWidget()
        self.queue.setMaximumHeight(110)
        self.queue.setContextMenuPolicy(Qt.CustomContextMenu)
        self.queue.customContextMenuRequested.connect(self._queue_menu)
        # Reihenfolge per Ziehen ändern
        self.queue.setDragDropMode(QAbstractItemView.InternalMove)
        self.queue.setDefaultDropAction(Qt.MoveAction)
        self.queue.model().rowsMoved.connect(self._queue_moved)
        lay.addWidget(self.queue)
        qrow = QHBoxLayout()
        qrow.setSpacing(4)
        self.q_btns = []
        for label, tip, fn in (("▲", "Nach oben", lambda: self._queue_step(-1)),
                               ("▼", "Nach unten", lambda: self._queue_step(1)),
                               ("Als Nächstes", "Diesen Auftrag als nächsten ausführen", lambda: self._queue_to(0)),
                               ("Parallel starten", "Diesen Auftrag sofort zusätzlich starten (eigenes Fenster)",
                                lambda: self.queue.currentRow() >= 0
                                and self.ex.start_parallel(self.engine, self.queue.currentRow())),
                               ("Entfernen", "Aus der Warteschlange entfernen", self._queue_remove)):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.setObjectName("copybtn")
            b.clicked.connect(fn)
            qrow.addWidget(b)
            self.q_btns.append(b)
        qrow.addStretch(1)
        lay.addLayout(qrow)
        arow = QHBoxLayout()
        self.after_label = QLabel("Wenn alles fertig ist:")
        arow.addWidget(self.after_label)
        self.after = QComboBox()
        for key, label in AFTER_ACTIONS:
            self.after.addItem(label, key)
        self.after.setToolTip("Gilt, wenn die ganze Warteschlange abgearbeitet ist – vorher kommt ein Countdown "
                              "zum Abbrechen. Wird nicht gemerkt.")
        self.after.currentIndexChanged.connect(lambda *_: setattr(self.ex, "_after_errors", False))
        arow.addWidget(self.after)
        arow.addStretch(1)
        lay.addLayout(arow)
        lay.addSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.btn_pause = QPushButton("Anhalten")
        self.btn_pause.clicked.connect(self._toggle_pause)
        self.btn_skip = QPushButton("Datei überspringen")
        self.btn_skip.clicked.connect(lambda: setattr(self.engine, "skip_file", True))
        self.btn_cancel = QPushButton("Abbrechen")
        self.btn_cancel.clicked.connect(lambda: self.engine.cancel())
        self.btn_all = QPushButton("Alle abbrechen")
        self.btn_all.clicked.connect(lambda: self.engine.cancel(everything=True))
        for b in (self.btn_pause, self.btn_skip, self.btn_cancel, self.btn_all):
            b.setObjectName("copybtn")
            b.setCursor(Qt.PointingHandCursor)
        row.addWidget(self.btn_pause)
        row.addWidget(self.btn_skip)
        row.addStretch(1)
        row.addWidget(self.btn_cancel)
        row.addWidget(self.btn_all)
        lay.addLayout(row)
        self._toggle_more(self.more.isChecked())
        engine.status.connect(self.update_status)
        engine.queue_changed.connect(self.fill_queue)
        self.setObjectName("copywin")
        neo_frame(self, explorer, minimizable=explorer.cfg["copyOwnWindow"])
        self.apply_look()
        self.fill_queue()

    def apply_look(self):
        """Farben/Balken aus den Optionen übernehmen (auch nachträglich aus dem Optionen-Fenster)."""
        c = self.ex.colors
        self.total.apply()
        self.filebar.apply()
        hover = c.get("hover2", c["buttonHover"])
        self.setStyleSheet((self.styleSheet().split("/*neo*/")[0]) + "/*neo*/"
                           f"QPushButton#copybtn {{ background: {c['hover']}; color: {c['text']}; border: 1px solid "
                           f"{c['buttonBorder']}; border-radius: 6px; padding: 5px 14px; }}"
                           f"QPushButton#copybtn:hover {{ background: {hover}; }}"
                           f"QPushButton#copybtn:pressed {{ background: {c['sel']}; }}"
                           f"QLabel#copypct {{ font-size: {int(c.get('font', 10) * 2)}pt; font-weight: 600; }}"
                           f"QToolButton#copymore {{ color: {c['textDim']}; background: transparent; border: none; padding: 2px 0; }}"
                           f"QToolButton#copymore:hover {{ color: {c['text']}; }}"
                           f"QListWidget {{ background: transparent; border: 1px solid {c['fieldBorder']}; border-radius: 6px; }}")

    def _toggle_more(self, on):
        self.more.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.graph.setVisible(on)
        self.ex.cfg["copyGraph"] = on
        self.adjustSize()

    def _verify_toggled(self, on):
        """Gilt sofort – auch für die Datei, die gerade kopiert wird (sie wird danach geprüft)."""
        self.engine.verify = on
        self.ex.cfg["copyVerify"] = on
        snap = self.engine._snap
        if snap and snap.get("bytes_total"):
            snap["verify_total"] = snap["bytes_total"] if on else snap.get("verify_done", 0)

    def _on_top_toggled(self, on):
        self.ex.cfg["copyOnTop"] = on
        self._apply_on_top()

    def _apply_on_top(self):
        on = self.ex.cfg["copyOnTop"]
        if QGuiApplication.platformName().startswith("wayland"):
            kwin_keep_above(self.windowTitle(), on)     # Wayland: nur KWin darf das
        else:
            vis = self.isVisible()
            self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
            if vis:
                self.show()

    def showEvent(self, e):
        super().showEvent(e)
        if self.ex.cfg["copyOnTop"]:
            QTimer.singleShot(150, self._apply_on_top)

    def hideEvent(self, e):
        super().hideEvent(e)
        self._last = None
        if not _TB_ERROR[0]:                    # Fehler bleibt rot, bis die Fehlerliste zu ist
            self.ex._tb_aggregate()

    def _toggle_pause(self):
        p = not self.engine.paused()
        self.engine.set_paused(p)
        self.btn_pause.setText("Fortsetzen" if p else "Anhalten")
        # Farbe in der Taskleiste sofort umschalten (gelb = angehalten, bei mehreren: wenn alle angehalten)
        if getattr(self, "_last", None):
            self._last["paused"] = p
        self.ex._tb_aggregate()

    def _queue_menu(self, pos):
        it = self.queue.itemAt(pos)
        if it is None:
            return
        row = self.queue.row(it)
        n = self.queue.count()
        m = QMenu(self)
        a = m.addAction("Als Nächstes ausführen", lambda: self.engine.move_pending(row, 0))
        a.setEnabled(row > 0)
        a = m.addAction("Nach oben", lambda: self.engine.move_pending(row, row - 1))
        a.setEnabled(row > 0)
        a = m.addAction("Nach unten", lambda: self.engine.move_pending(row, row + 1))
        a.setEnabled(row < n - 1)
        a = m.addAction("Ans Ende", lambda: self.engine.move_pending(row, n - 1))
        a.setEnabled(row < n - 1)
        m.addSeparator()
        m.addAction(theme_icon("media-playback-start"), "Jetzt parallel starten",
                    lambda: self.ex.start_parallel(self.engine, row))
        m.addSeparator()
        m.addAction("Aus der Warteschlange entfernen", lambda: self.engine.remove_pending(row))
        m.exec(self.queue.viewport().mapToGlobal(pos))

    def _queue_moved(self, _parent, start, _end, _dest, row):
        # Qt hat die Zeile schon verschoben – Ziel umrechnen (row = Einfügeposition vor dem Entfernen)
        j = row - 1 if row > start else row
        QTimer.singleShot(0, lambda: self.engine.move_pending(start, j))

    def _queue_step(self, d):
        r = self.queue.currentRow()
        if r >= 0:
            self.engine.move_pending(r, r + d)
            QTimer.singleShot(0, lambda: self.queue.setCurrentRow(max(0, min(self.queue.count() - 1, r + d))))

    def _queue_to(self, j):
        r = self.queue.currentRow()
        if r >= 0:
            self.engine.move_pending(r, j)
            QTimer.singleShot(0, lambda: self.queue.setCurrentRow(j))

    def _queue_remove(self):
        r = self.queue.currentRow()
        if r >= 0:
            self.engine.remove_pending(r)

    def fill_queue(self):
        self.queue.clear()
        for t in self.engine.pending():
            n = len(t["jobs"])
            what = os.path.basename(t["jobs"][0][0].rstrip("/")) if n == 1 else f"{n} Elemente"
            self.queue.addItem(f"{'Verschieben' if t['move'] else 'Kopieren'}: {what} → {title_for(t['target'])}")
        has = self.queue.count() > 0
        self.queue.setVisible(has)
        self.queue_label.setVisible(has)
        self.btn_all.setVisible(has)
        for b in self.q_btns:
            b.setVisible(has)
        self.adjustSize()

    def update_status(self, s):
        verb = "Verschieben" if s["move"] else "Kopieren"
        bt, bd = max(1, s["bytes_total"]), s["bytes_done"]
        vt, vd = s["verify_total"], s["verify_done"]
        frac = (bd + vd) / max(1, bt + vt) if s["bytes_total"] else (s["files_done"] / max(1, s["files_total"]))
        pct = int(frac * 100)
        tgt_plain = title_for(s["target"])
        # „Kopieren – Neo Explorer“ bleibt im Titel: daran erkennt KWin das Fenster für „Immer im Vordergrund“
        self.setWindowTitle(f"{pct} % – {verb} nach {tgt_plain}" + (" (angehalten)" if s["paused"] else "")
                            + " · Kopieren – Neo Explorer")
        self._last = dict(s, _frac=frac)
        if self.ex.cfg["taskbarProgress"]:
            self.ex._tb_aggregate()             # Summe aller laufenden Kopiervorgänge (auch parallele)
        self.head.setText(f"{pct} %" + ("  – angehalten" if s["paused"] else ""))
        tgt = tgt_plain.replace("&", "&amp;").replace("<", "&lt;")
        self.route.setText(f"{verb} nach <b>{tgt}</b>")
        self.total.setValue(int(frac * 1000))
        self.total.verifying = self.filebar.verifying = bool(s["verifying"])
        self.graph.add(frac, s["speed"])
        speed = f"{human_size(int(s['speed']))}/s" if s["speed"] else "–"
        self.info.setText(f"{speed}   ·   noch {fmt_eta(s['eta'])}   ·   {s['files_done']} von {s['files_total']} Dateien"
                          f"   ·   {human_size(bd)} von {human_size(s['bytes_total'])}")
        if s["name"]:
            self.file.setText(("Wird geprüft: " if s["verifying"] else "") + s["name"])
        ft = s["file_total"]
        self.filebar.setValue(int(s["file_done"] / ft * 1000) if ft else 0)
        self.btn_pause.setText("Fortsetzen" if s["paused"] else "Anhalten")

    def closeEvent(self, e):
        if self.engine.busy():
            self.hide()            # weiterarbeiten – über die Statusleiste wieder öffnen
            e.ignore()
            return
        super().closeEvent(e)


_TB_ERROR = [False]   # Fehlerliste offen → Symbol bleibt rot
_TB_LAST = [None, 0.0, None, 0]   # Schlüssel, Zeit, letzter Anteil, letzte Anzahl


def taskbar_progress(frac, count=0, paused=False, error=False):
    """Fortschritt auf dem Neo-Explorer-Symbol der Taskleiste (Unity-LauncherEntry über D-Bus, kann Plasma).
    frac None = ausblenden. Gesendet über die eigene, dauerhafte D-Bus-Verbindung: Plasma verwirft die
    Anzeige, sobald der Absender vom Bus verschwindet – mit einem kurzlebigen gdbus-Aufruf war sie
    deshalb sofort wieder weg."""
    now = time.monotonic()
    key = None if frac is None else (round(frac, 2), count, paused, error)
    last = _TB_LAST[0]
    # Drosseln nur bei reinem Fortschritt – Anhalten/Fortsetzen/Fehler gehen sofort raus,
    # sonst bliebe die Farbe stehen (während der Pause kommen keine neuen Meldungen)
    state_changed = last is None or key is None or last[2:] != (paused, error)
    if key == last or (not state_changed and now - _TB_LAST[1] < 0.5 and frac < 1):
        return
    _TB_LAST[0], _TB_LAST[1] = key, now
    _TB_LAST[2], _TB_LAST[3] = frac, count
    try:
        from PySide6.QtDBus import QDBusConnection, QDBusMessage
    except ImportError:
        return
    if frac is None:
        props = {"progress-visible": False, "count-visible": False, "urgent": False}
    else:
        # „x-neo-state“ ist ein eigener Zusatz (Neo11 Taskleiste: Fehler = rot, blinkt);
        # andere Taskleisten kennen nur „urgent“ und zeigen dann ihre Hinweisfarbe
        props = {"progress": float(max(0.0, min(1.0, frac))), "progress-visible": True,
                 "count": int(count), "count-visible": count > 1, "urgent": bool(paused or error),
                 "x-neo-state": "error" if error else ("paused" if paused else "normal")}
    msg = QDBusMessage.createSignal("/de/rembrandtz4/NeoExplorer/launcher", "com.canonical.Unity.LauncherEntry", "Update")
    msg.setArguments([f"application://{APP_ID}.desktop", props])
    QDBusConnection.sessionBus().send(msg)


def kwin_keep_above(title_part, on):
    """Wayland: Fenster dieses Programms mit title_part im Titel über KWin „immer im Vordergrund“ setzen."""
    busctl = shutil.which("busctl")
    if not busctl:
        return
    js = ("const pid = %d; const part = %s;\n"
          "for (const w of workspace.windowList()) {\n"
          "  if (w.pid === pid && w.caption.indexOf(part) >= 0) { w.keepAbove = %s; }\n"
          "}\n") % (os.getpid(), json.dumps(title_part.split(" · ")[-1]), "true" if on else "false")
    f = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "neoexplorer" / "kwin-vordergrund.js"
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(js)
        name = "neoexplorer-vordergrund"
        base = [busctl, "--user", "--timeout=3", "call", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"]
        subprocess.run(base + ["unloadScript", "s", name], capture_output=True, timeout=4)
        r = subprocess.run(base + ["loadScript", "ss", str(f), name], capture_output=True, text=True, timeout=4)
        m = re.search(r"(-?\d+)", r.stdout or "")
        if m and int(m.group(1)) >= 0:
            sid = m.group(1)
            for path in (f"/Scripting/Script{sid}", f"/{sid}"):
                rr = subprocess.run([busctl, "--user", "--timeout=3", "call", "org.kde.KWin", path, "org.kde.kwin.Script", "run"],
                                    capture_output=True, timeout=4)
                if rr.returncode == 0:
                    break
        QTimer.singleShot(1500, lambda: subprocess.run(base + ["unloadScript", "s", name], capture_output=True, timeout=4))
    except (OSError, subprocess.SubprocessError):
        pass


class NetMount(QThread):
    """Netzwerkadresse (smb://, sftp:// …) über kio-fuse als lokalen Ordner einhängen."""
    done = Signal(str, str, str)  # url, lokaler Pfad, Fehler

    def __init__(self, url, parent=None):
        super().__init__(parent)
        self.url = url

    def run(self):
        cmd = ["busctl", "--user", "--timeout=180", "call", "org.kde.KIOFuse", "/org/kde/KIOFuse",
               "org.kde.KIOFuse.VFS", "mountUrl", "s", self.url]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=200)
        except FileNotFoundError:
            self.done.emit(self.url, "", "busctl wurde nicht gefunden.")
            return
        except subprocess.TimeoutExpired:
            self.done.emit(self.url, "", "Zeitüberschreitung beim Verbinden.")
            return
        out = r.stdout.strip()
        if r.returncode == 0 and out.startswith("s "):
            try:
                self.done.emit(self.url, json.loads(out[2:]), "")
                return
            except ValueError:
                pass
        err = (r.stderr or out).strip()
        if any(s in err for s in ("ServiceUnknown", "not provided by any .service", "was not provided", "activatable")):
            err = "Für Netzwerkadressen wird kio-fuse benötigt:\n\nsudo pacman -S kio-fuse"
        self.done.emit(self.url, "", err or "Unbekannter Fehler.")


# ── Adressleiste mit Pfadsegmenten ────────────────────────────────────────────

class Breadcrumb(QWidget):
    navigate = Signal(str)
    navigate_url = Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("breadcrumb")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.stack = QStackedWidget(self)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(2, 1, 2, 1)
        lay.addWidget(self.stack)
        self.crumbs = QWidget()
        self.crumb_layout = QHBoxLayout(self.crumbs)
        self.crumb_layout.setContentsMargins(4, 0, 4, 0)
        self.crumb_layout.setSpacing(0)
        self.edit = QLineEdit()
        self.edit.setFrame(False)
        self.edit.setStyleSheet("QLineEdit{background:transparent;border:none;padding:3px 6px;}")
        self.edit.returnPressed.connect(self._commit)
        self.edit.installEventFilter(self)
        self.stack.addWidget(self.crumbs)
        self.stack.addWidget(self.edit)
        self.path = HOME
        self.setFixedHeight(34)

    @staticmethod
    def segments(path):
        if path == THIS_PC:
            return [("Dieser PC", THIS_PC)], "computer"
        if path == RECENT:
            return [("Zuletzt verwendet", RECENT)], "document-open-recent"
        if path == START:
            return [("Start", START)], "user-home"
        if path == GALLERY:
            return [("Katalog", GALLERY)], "folder-pictures"
        if path == TRASH:
            return [("Papierkorb", TRASH)], "user-trash"
        m = kiofuse_match(path)
        if m:
            acc = (m.group(1) + m.group(2)).rstrip("/")
            out = [("Netzwerk", None)]
            for part in [p for p in m.group(3).split("/") if p]:
                acc += "/" + part
                out.append((hide_password(part), acc))
            return out, "folder-network"
        if path == HOME or path.startswith(HOME + "/"):
            out, acc = [("Persönlicher Ordner", HOME)], Path(HOME)
            for part in Path(path).relative_to(HOME).parts:
                acc = acc / part
                out.append((part, str(acc)))
            return out, "user-home"
        st = QStorageInfo(path)
        rp = st.rootPath() if st.isValid() else "/"
        if rp and rp != "/" and (path == rp or path.startswith(rp.rstrip("/") + "/")):
            out, acc = [("Dieser PC", THIS_PC), (volume_name(st), rp)], Path(rp)
            for part in Path(path).relative_to(rp).parts:
                acc = acc / part
                out.append((part, str(acc)))
            return out, "folder-network" if is_network(path) else "drive-harddisk"
        out, acc = [("Dieser PC", THIS_PC), ("System", "/")], Path("/")
        for part in Path(path).parts[1:]:
            acc = acc / part
            out.append((part, str(acc)))
        return out, "folder"

    def set_path(self, path):
        self.path = path
        while self.crumb_layout.count():
            w = self.crumb_layout.takeAt(0).widget()
            if w:
                w.deleteLater()
        parts, icon_name = self.segments(path)
        icon = QToolButton()
        icon.setIcon(theme_icon(icon_name, "folder"))
        icon.setAutoRaise(True)
        icon.clicked.connect(self.start_edit)
        self.crumb_layout.addWidget(icon)
        for label, target in parts:
            sep = QLabel("›")
            sep.setObjectName("crumbsep")
            self.crumb_layout.addWidget(sep)
            b = QToolButton()
            b.setText(label)
            b.setAutoRaise(True)
            if target:
                b.clicked.connect(lambda _=False, t=target: self.navigate.emit(t))
            else:
                b.setEnabled(False)
            self.crumb_layout.addWidget(b)
        self.crumb_layout.addStretch(1)
        self.stack.setCurrentWidget(self.crumbs)

    def mousePressEvent(self, e):
        self.start_edit()

    def start_edit(self):
        self.edit.setText("Dieser PC" if self.path == THIS_PC else remote_url(self.path) or self.path)
        self.stack.setCurrentWidget(self.edit)
        self.edit.setFocus()
        self.edit.selectAll()

    def _commit(self):
        raw = self.edit.text().strip()
        self.stack.setCurrentWidget(self.crumbs)
        if raw.lower() in ("dieser pc", "computer:", "computer:/", "computer:///", "arbeitsplatz"):
            self.navigate.emit(THIS_PC)
            return
        if raw.lower().rstrip("/") in ("trash:", "papierkorb"):
            self.navigate.emit(TRASH)
            return
        if raw.lower().rstrip("/") in ("recent:", "zuletzt verwendet"):
            self.navigate.emit(RECENT)
            return
        if raw.split(":", 1)[0].lower() in NET_SCHEMES and "://" in raw:
            self.navigate_url.emit(raw)
            return
        if raw.startswith("\\\\"):  # Windows-Schreibweise \\server\freigabe
            self.navigate_url.emit("smb:" + raw.replace("\\", "/"))
            return
        text = os.path.expanduser(raw)
        if text.startswith("file://"):
            text = QUrl(text).toLocalFile()
        if os.path.isdir(text):
            self.navigate.emit(os.path.abspath(text))
        else:
            neo_warning(self, APP_NAME, f"„{raw}“ wurde nicht gefunden.")

    def eventFilter(self, obj, ev):
        if obj is self.edit:
            if ev.type() == QEvent.FocusOut:
                self.stack.setCurrentWidget(self.crumbs)
            elif ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
                self.stack.setCurrentWidget(self.crumbs)
                return True
        return super().eventFilter(obj, ev)


# ── Seitenleiste ──────────────────────────────────────────────────────────────

SPACER_ROLE = Qt.UserRole + 10
PIN_ROLE = Qt.UserRole + 1
NET_ROLE = Qt.UserRole + 2
OWN_NET_ROLE = Qt.UserRole + 3
SERVER_ROLE = Qt.UserRole + 31
SEARCH_ROLE = Qt.UserRole + 32
ACTION_ROLE = Qt.UserRole + 4
HEADER_ROLE = Qt.UserRole + 5
TREE_ROLE = Qt.UserRole + 6     # Ordnerbaum in der Navigation (Start, Laufwerke und ihre Unterordner)
DUMMY_ROLE = Qt.UserRole + 7    # Platzhalter, damit ein noch nicht geladener Ordner aufklappbar ist
DEV_ROLE = Qt.UserRole + 33     # nicht eingehängtes Laufwerk in der Navigation (/dev/…)
DRIVE_ROLE = Qt.UserRole + 34   # eingehängtes Laufwerk unter „Dieser PC“ in der Navigation (Einhängepunkt)
LOADED_ROLE = Qt.UserRole + 8
NET_BUSY_ROLE = Qt.UserRole + 9  # Netzwerkort wird gerade für den Ordnerbaum verbunden


def rounded_region(w, h, r):
    """Abgerundetes Rechteck als Liste kleiner Rechtecke (x, y, b, h) – für die KWin-Unschärfe-Region."""
    if r <= 0:
        return []
    rects = []
    for y in range(r):
        dy = r - y - 0.5
        inset = int(math.ceil(r - math.sqrt(max(0.0, r * r - dy * dy))))
        rects.append((inset, y, w - 2 * inset, 1))
        rects.append((inset, h - 1 - y, w - 2 * inset, 1))
    rects.append((0, r, w, h - 2 * r))
    return rects


_KWE = {}


def kwindoweffects():
    """KDEs KWindowEffects::enableBlurBehind aus libKF6WindowSystem (geht auch unter Wayland) – oder None."""
    if "fn" in _KWE:
        return _KWE["fn"]
    fn = None
    try:
        lib = ctypes.CDLL("libKF6WindowSystem.so.6")
        fn = lib._ZN14KWindowEffects16enableBlurBehindEP7QWindowbRK7QRegion
        fn.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_void_p]
        fn.restype = None
    except (OSError, AttributeError):
        fn = None
    _KWE["fn"] = fn
    return fn


def set_wayland_blur(widget, on, radius=0):
    """Unschärfe unter Wayland über KWindowEffects (KWin-Protokoll org_kde_kwin_blur)."""
    fn = kwindoweffects()
    win = widget.windowHandle()
    if fn is None or win is None:
        return False
    try:
        import shiboken6
        if on and radius > 0:
            from PySide6.QtGui import QRegion
            region = QRegion()
            for x, y, w, h in rounded_region(widget.width(), widget.height(), int(radius)):
                region = region.united(QRegion(x, y, w, h))
        else:
            from PySide6.QtGui import QRegion
            region = QRegion()                     # leer = ganzes Fenster
        fn(shiboken6.getCppPointer(win)[0], bool(on), shiboken6.getCppPointer(region)[0])
        return True
    except Exception:  # noqa: BLE001
        return False


def set_kde_blur(widget, on, radius=0):
    """Unschärfe hinter dem Fenster: unter Wayland über KWindowEffects, unter X11/XWayland über
    _KDE_NET_WM_BLUR_BEHIND_REGION."""
    if QGuiApplication.platformName() == "wayland":
        return set_wayland_blur(widget, on, radius)
    if QGuiApplication.platformName() != "xcb":
        return False
    try:
        lib = ctypes.util.find_library("X11")
        if not lib:
            return False
        x = ctypes.cdll.LoadLibrary(lib)
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XInternAtom.restype = ctypes.c_ulong
        x.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        x.XChangeProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
        x.XDeleteProperty.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong]
        x.XFlush.argtypes = [ctypes.c_void_p]
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        dpy = x.XOpenDisplay(None)
        if not dpy:
            return False
        atom = x.XInternAtom(dpy, b"_KDE_NET_WM_BLUR_BEHIND_REGION", 0)
        wid = int(widget.winId())
        if on:
            dpr = widget.devicePixelRatioF()
            rects = rounded_region(int(widget.width() * dpr), int(widget.height() * dpr), int(round(radius * dpr)))
            flat = [int(v) for rc in rects for v in rc]
            data = (ctypes.c_long * max(1, len(flat)))(*flat) if flat else (ctypes.c_long * 1)(0)
            x.XChangeProperty(dpy, wid, atom, 6, 32, 0, data, len(flat))      # leere Region = ganzes Fenster
        else:
            x.XDeleteProperty(dpy, wid, atom)
        x.XFlush(dpy)
        x.XCloseDisplay(dpy)
        return True
    except Exception:  # noqa: BLE001
        return False


MENU_SHORTCUTS = {
    "Ordner": "Ctrl+Shift+N", "Neuer Ordner": "Ctrl+Shift+N", "Textdokument": "Ctrl+Alt+N",
    "Ausschneiden": "Ctrl+X", "Kopieren": "Ctrl+C", "Einfügen": "Ctrl+V", "Umbenennen": "F2",
    "Löschen": "Del", "In den Papierkorb": "Del", "In den Papierkorb verschieben": "Del",
    "Endgültig löschen": "Shift+Del", "Eigenschaften": "Alt+Return", "Duplizieren": "Ctrl+D",
    "Alles auswählen": "Ctrl+A", "Rückgängig": "Ctrl+Z", "Wiederholen": "Ctrl+Y", "Aktualisieren": "F5",
    "In neuem Fenster öffnen": "Ctrl+N", "Neuer Tab": "Ctrl+T", "Als Pfad kopieren": "Ctrl+Shift+C",
    "Ausgeblendete Elemente anzeigen": "Ctrl+H", "Vorschaufenster": "Alt+P",
}


def show_menu_shortcuts(menu, on=True):
    """Tastenkürzel grau rechts neben Menüeinträgen anzeigen (nur Anzeige – ausgelöst wird über QShortcut)."""
    if not on:
        return
    for a in menu.actions():
        sub = a.menu()
        if sub is not None:
            show_menu_shortcuts(sub, on)
            continue
        if a.isSeparator() or not a.shortcut().isEmpty():
            if not a.shortcut().isEmpty():
                a.setShortcutVisibleInContextMenu(True)
            continue
        text = a.text().replace("&", "").rstrip(" …").strip()
        key = MENU_SHORTCUTS.get(text)
        if key:
            a.setShortcut(QKeySequence(key))
            a.setShortcutContext(Qt.WidgetShortcut)      # löst nicht doppelt aus
            a.setShortcutVisibleInContextMenu(True)


def round_menu(menu):
    """Menüs mit runden Ecken wie bei Windows 11: Fenster durchsichtig, Hintergrund malt das Stylesheet."""
    if not menu.testAttribute(Qt.WA_TranslucentBackground):
        menu.setAttribute(Qt.WA_TranslucentBackground, True)
        menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    return menu


DOLPHIN_ITEMS = [("duplicate", "Duplizieren (Strg+D)"), ("copyto", "Kopieren nach …"), ("moveto", "Verschieben nach …"),
                 ("share", "Teilen (KDE Connect, E-Mail)"), ("hide", "Ausblenden / Einblenden"),
                 ("tags", "Schlagwörter und Bewertung"), ("compare", "Dateien vergleichen"),
                 ("checksum", "Prüfsumme berechnen"), ("places", "Zu Orten hinzufügen")]

CTX_ITEMS = [("openwith", "Öffnen mit"), ("newtab", "In neuem Tab öffnen"), ("newwindow", "In neuem Fenster öffnen"),
             ("pin", "An Schnellzugriff anheften"), ("terminal", "Im Terminal öffnen"),
             ("copypath", "Als Pfad kopieren"), ("properties", "Eigenschaften")]


def item_depth(index):
    d = 0
    p = index.parent()
    while p.isValid():
        d += 1
        p = p.parent()
    return d


def chevron_rect(rect, depth):
    """Bereich des Aufklapp-Pfeils eines Baum-Eintrags."""
    return QRect(rect.left() + 14 * depth + 1, rect.top(), 13, rect.height())


class NeoTabBar(QTabBar):
    """Tabs mit einstellbarer Breite; bei vielen Tabs werden sie schmaler (wie Windows 11/Browser)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.hover = -1
        self.setMouseTracking(True)
        self.setAcceptDrops(True)

    def tabSizeHint(self, i):
        h = super().tabSizeHint(i)
        cfg = self.win.cfg
        lo, hi = cfg["tabMinWidth"], max(cfg["tabMinWidth"], cfg["tabMaxWidth"])
        w = max(lo, min(hi, h.width()))
        if cfg["tabShrink"] and self.count():
            strip = self.parentWidget()
            avail = self.width()
            if strip is not None:
                other = sum(c.width() for c in strip.findChildren(QWidget, options=Qt.FindDirectChildrenOnly)
                            if c is not self and c.isVisible())
                avail = strip.width() - other - 24
            w = max(72, min(w, max(200, avail) // self.count()))
        return QSize(w, max(h.height(), cfg["tabHeight"]))

    def showEvent(self, e):
        super().showEvent(e)
        if self.parentWidget() is not None and not getattr(self, "_watching", False):
            self.parentWidget().installEventFilter(self)
            self._watching = True

    def minimumTabSizeHint(self, i):
        return QSize(72 if self.win.cfg["tabShrink"] else self.tabSizeHint(i).width(), super().minimumTabSizeHint(i).height())


    # ── Dateien auf einen Tab ziehen: kurz warten → Tab wechselt; loslassen → in den Ordner des Tabs ──
    def _drop_target(self, e):
        i = self.tabAt(e.position().toPoint())
        if i < 0:
            return i, None
        st = self.win.tab_states.get(self.tabData(i))
        path = st["path"] if st else None
        return i, (path if path and path != THIS_PC and os.path.isdir(path) else None)

    def dragEnterEvent(self, e):
        if self.win.cfg["tabDrop"] and can_accept_drop(e.mimeData()):
            self.setAcceptDrops(True)
            e.acceptProposedAction()
            return
        e.ignore()

    def dragMoveEvent(self, e):
        i, path = self._drop_target(e)
        if not path:
            self.win.hide_drag_hint()
            e.ignore()
            return
        if i != self.currentIndex():
            if getattr(self, "_drag_tab", -1) != i:
                self._drag_tab = i
                if not hasattr(self, "_switch_timer"):
                    self._switch_timer = QTimer(self)
                    self._switch_timer.setSingleShot(True)
                    self._switch_timer.setInterval(700)
                    self._switch_timer.timeout.connect(
                        lambda: 0 <= self._drag_tab < self.count() and self.setCurrentIndex(self._drag_tab))
                self._switch_timer.start()
        action = self.win.drop_action_for(e.mimeData(), path)
        if not (e.possibleActions() & action):
            action = Qt.CopyAction
        e.setDropAction(action)
        e.accept()
        self.win.show_drag_hint(action, path, self, e.position().toPoint())

    def dragLeaveEvent(self, e):
        self._drag_tab = -1
        if hasattr(self, "_switch_timer"):
            self._switch_timer.stop()
        self.win.hide_drag_hint()

    def dropEvent(self, e):
        self.dragLeaveEvent(e)
        _i, path = self._drop_target(e)
        if not path:
            e.ignore()
            return
        action = self.win.drop_action_for(e.mimeData(), path)
        if not (e.possibleActions() & action):
            action = Qt.CopyAction
        self.win.handle_drop(e.mimeData(), path)
        e.setDropAction(action)
        e.accept()

    def mouseMoveEvent(self, e):
        i = self.tabAt(e.position().toPoint())
        if i != self.hover:
            self.hover = i
            self.win.update_tab_close()
            self.update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        self.hover = -1
        self.win.update_tab_close()
        self.update()
        super().leaveEvent(e)

    # ── Stil „verschmolzen“ (Windows 11): Streifen mit Aussparung, aktiver Tab geht in die Leiste über ──
    def _merged(self):
        return getattr(self.win, "_tab_merged", False)

    def selected_path(self, target):
        """Umriss des aktiven Tabs in Koordinaten von target: oben runde Ecken, unten nach außen geschwungen."""
        i = self.currentIndex()
        if i < 0:
            return None
        r = self.tabRect(i)
        if r.isEmpty():
            return None
        tl = self.mapTo(target, r.topLeft())
        x0, x1 = tl.x() + 1, tl.x() + r.width() - 1
        top = tl.y() + 6                              # Abstand oben wie im Stylesheet (margin-top)
        bottom = target.height()
        rad = max(0, min(16, self.win.cfg["tabRadius"]))
        foot = min(8, rad) if rad else 0
        p = QPainterPath()
        p.moveTo(x0 - foot, bottom)
        if foot:
            p.quadTo(x0, bottom, x0, bottom - foot)
        p.lineTo(x0, top + rad)
        if rad:
            p.quadTo(x0, top, x0 + rad, top)
        p.lineTo(x1 - rad, top)
        if rad:
            p.quadTo(x1, top, x1, top + rad)
        p.lineTo(x1, bottom - foot)
        if foot:
            p.quadTo(x1, bottom, x1 + foot, bottom)
        p.closeSubpath()
        return p

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Paint and obj is self.parentWidget() and self._merged():
            fill = getattr(self.win, "_strip_fill", None)
            tf = getattr(self.win, "_tab_fill", None)
            if fill is not None or tf is not None:
                pa = QPainter(obj)
                pa.setRenderHint(QPainter.Antialiasing)
                sel = self.selected_path(obj)
                if fill is not None:
                    full = QPainterPath()
                    full.addRect(QRectF(obj.rect()))
                    pa.fillPath(full.subtracted(sel) if sel is not None else full, fill)
                if sel is not None and tf is not None:
                    pa.fillPath(sel, tf)
                pa.end()
            return False
        if ev.type() == QEvent.Resize and obj is self.parentWidget() and self.win.cfg["tabShrink"]:
            self.updateGeometry()
        return False

    def paintEvent(self, e):
        super().paintEvent(e)
        if not self._merged():
            return
        r = self.tabRect(self.currentIndex()) if self.currentIndex() >= 0 else QRect()
        if r != getattr(self, "_last_sel", None):
            self._last_sel = r
            if self.parentWidget() is not None:
                self.parentWidget().update()          # Aussparung im Streifen mitziehen
        pa = QPainter(self)
        pa.setRenderHint(QPainter.Antialiasing)
        if self.win.cfg["tabLook"] == "plain" and self.currentIndex() >= 0:
            # kurzer, runder Strich unter dem aktiven Tab (wie die Markierung in Windows-11-Menüs)
            tr = self.tabRect(self.currentIndex())
            acc = QColor(self.win.colors.get("accent", "#6aa1e8")) if hasattr(self, "win") else QColor("#6aa1e8")
            wbar = min(28, max(16, tr.width() // 6))
            pa.setPen(Qt.NoPen)
            pa.setBrush(acc)
            pa.drawRoundedRect(QRectF(tr.center().x() - wbar / 2, tr.bottom() - 3, wbar, 3), 1.5, 1.5)
        pa.setRenderHint(QPainter.Antialiasing, False)
        # feine Trennstriche zwischen inaktiven Tabs (nicht neben dem aktiven oder dem überfahrenen)
        col = QColor(self.palette().color(QPalette.WindowText))
        col.setAlpha(55)
        pa.setPen(QPen(col, 1))
        cur, hov = self.currentIndex(), self.hover
        for i in range(self.count() - 1):
            if {i, i + 1} & {cur, hov}:
                continue
            x = self.tabRect(i).right()
            cy = self.tabRect(i).center().y() + 3
            pa.drawLine(x, cy - 8, x, cy + 8)
        pa.end()


class SidebarTree(QTreeWidget):
    """Navigation: Ordner aus dem Baum lassen sich herausziehen (wie im Windows-Explorer)."""

    def startDrag(self, actions):
        it = self.currentItem()
        path = it.data(0, Qt.UserRole) if it is not None else None
        # Laufwerke, „Start“ und Schnellzugriff bleiben an ihrem Platz – nur Unterordner im Baum
        if (it is None or not it.data(0, TREE_ROLE) or it.parent() is None or it.parent().data(0, HEADER_ROLE)
                or not isinstance(path, str) or not os.path.isdir(path)):
            return
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(path)])
        drag = QDrag(self)
        drag.setMimeData(md)
        drag.setPixmap(it.icon(0).pixmap(32, 32))
        drag.exec(Qt.CopyAction | Qt.MoveAction, Qt.MoveAction)
        GhostPress.after_drag()


class SidebarDelegate(QStyledItemDelegate):
    def __init__(self, win):
        super().__init__()
        self.win = win

    def sizeHint(self, option, index):
        if index.data(SPACER_ROLE):
            return QSize(10, max(2, self.win.cfg["sidebarGap"]))
        s = super().sizeHint(option, index)
        return QSize(s.width(), self.win.side_row)

    def paint(self, painter, option, index):
        cut = getattr(self.win, "cut_paths", None)
        path = index.data(Qt.UserRole) if cut else None
        # nicht eingehängte Laufwerke blass (Textfarbe allein greift nicht – das Stylesheet überschreibt sie)
        if index.data(DEV_ROLE) or (isinstance(path, str) and os.path.abspath(path) in cut):
            painter.save()
            painter.setOpacity(0.5 if index.data(DEV_ROLE) else 0.45)
            try:
                self._paint(painter, option, index)
            finally:
                painter.restore()
            return
        self._paint(painter, option, index)

    def _paint(self, painter, option, index):
        if index.data(SPACER_ROLE):
            if self.win.cfg["sidebarLines"]:
                painter.save()
                painter.setPen(QPen(QColor(getattr(self.win, "pane_colors", DARK)["border"]), 1))
                y = option.rect.center().y()
                painter.drawLine(option.rect.left() + 8, y, option.rect.right() - 8, y)
                painter.restore()
            return
        depth = item_depth(index)
        if index.data(TREE_ROLE) or index.data(NET_ROLE) or index.data(DEV_ROLE):
            # Baum wie im Windows-Explorer: Pfeil links, Einrückung je Ebene (Netzwerkorte schon vor dem Einhängen)
            full = QRect(option.rect)
            option = QStyleOptionViewItem(option)
            option.rect.adjust(14 * depth + 14, 0, 0, 0)
            super().paint(painter, option, index)
            model = index.model()
            if model.rowCount(index) > 0:
                painter.save()
                painter.setRenderHint(QPainter.Antialiasing)
                col = QColor(getattr(self.win, "pane_colors", DARK)["textDim"])
                if index.data(NET_BUSY_ROLE):
                    col.setAlphaF(col.alphaF() * 0.4)          # wird gerade eingehängt
                painter.setPen(QPen(col, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                r = chevron_rect(full, depth)
                c = QPointF(r.center().x() + 0.5, r.center().y() + 0.5)
                expanded = self.win.sidebar.isExpanded(index)
                if expanded:
                    painter.drawPolyline([QPointF(c.x() - 3.5, c.y() - 1.5), c + QPointF(0, 2), QPointF(c.x() + 3.5, c.y() - 1.5)])
                else:
                    painter.drawPolyline([QPointF(c.x() - 1.5, c.y() - 3.5), c + QPointF(2, 0), QPointF(c.x() - 1.5, c.y() + 3.5)])
                painter.restore()
            return
        if depth:  # Einrückung selbst zeichnen, damit die Markierung nicht links übersteht
            option = QStyleOptionViewItem(option)
            option.rect.adjust(14, 0, 0, 0)
        super().paint(painter, option, index)


# ── Vorschaufenster ───────────────────────────────────────────────────────────

# QtMultimedia erst beim ersten Abspielen laden: das Anlegen von Wiedergabe/Videofläche (FFmpeg, Grafik)
# kostete beim Start über eine Sekunde, obwohl die meisten Sitzungen nie etwas abspielen
try:
    import importlib.util as _ilu
    HAS_MULTIMEDIA = bool(_ilu.find_spec("PySide6.QtMultimedia") and _ilu.find_spec("PySide6.QtMultimediaWidgets"))
except (ImportError, ValueError):     # Paket qt6-multimedia fehlt – Vorschau dann nur als Standbild
    HAS_MULTIMEDIA = False
_MM = {}


def mm():
    """QtMultimedia-Klassen (QMediaPlayer, QAudioOutput, QVideoWidget) bei Bedarf laden."""
    if not _MM:
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        from PySide6.QtMultimediaWidgets import QVideoWidget
        _MM.update(QAudioOutput=QAudioOutput, QMediaPlayer=QMediaPlayer, QVideoWidget=QVideoWidget)
    return _MM


def _playing(player):
    return player is not None and player.playbackState() == mm()["QMediaPlayer"].PlaybackState.PlayingState

HAS_PDFTOPPM = shutil.which("pdftoppm")
HAS_PDFINFO = shutil.which("pdfinfo")


class _PreviewSignals(QObject):
    ready = Signal(int, QImage, dict)


class _PreviewJob(QRunnable):
    """Großes Vorschaubild und Medien-Infos im Hintergrund laden (die Oberfläche bleibt bedienbar)."""

    def __init__(self, token, path, size, page, signals):
        super().__init__()
        self.token, self.path, self.size, self.page, self.signals = token, path, size, page, signals

    def run(self):
        path, info = self.path, {}
        suf = Path(path).suffix[1:].lower()
        img = QImage()
        try:
            if suf in MEDIA_SUFFIXES:
                info = probe_media(path)
            if suf in IMAGE_SUFFIXES:
                reader = QImageReader(path)
                reader.setAutoTransform(True)
                sz = reader.size()
                if sz.isValid():
                    info["dims"] = (sz.width(), sz.height())
                    if sz.width() > self.size or sz.height() > self.size:
                        reader.setScaledSize(sz.scaled(self.size, self.size, Qt.KeepAspectRatio))
                img = reader.read()
            elif suf == "pdf" and HAS_PDFTOPPM:
                if HAS_PDFINFO:
                    r = subprocess.run([HAS_PDFINFO, path], capture_output=True, text=True, timeout=10)
                    m = re.search(r"^Pages:\s+(\d+)", r.stdout, re.M)
                    if m:
                        info["pages"] = int(m.group(1))
                import tempfile
                with tempfile.TemporaryDirectory() as td:
                    out = os.path.join(td, "p")
                    subprocess.run([HAS_PDFTOPPM, "-f", str(self.page), "-l", str(self.page), "-png",
                                    "-scale-to", str(self.size), "-singlefile", path, out],
                                   capture_output=True, timeout=30)
                    img = QImage(out + ".png")
            elif suf in VIDEO_SUFFIXES:
                img = external_thumbnail(path, self.size)
                if mostly_black(img):
                    for at in (0.4, 0.65):
                        alt = external_thumbnail(path, self.size, at)
                        if not alt.isNull() and not mostly_black(alt):
                            img = alt
                            break
            elif suf in THUMB_SUFFIXES:
                img = external_thumbnail(path, self.size)
        except Exception:  # noqa: BLE001
            pass
        self.signals.ready.emit(self.token, img, info)


class PreviewImage(QLabel):
    """Bild, das mit der Breite des Vorschaufensters mitwächst (Seitenverhältnis bleibt)."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.src = None
        self.badge = False

    def set_image(self, img, badge=False):
        self.src = img if img is not None and not img.isNull() else None
        self.badge = badge
        self._render()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._render()

    def _render(self):
        if self.src is None:
            return
        w, h = max(40, self.width() - 4), max(40, self.height() - 4)
        img = self.src.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if self.badge:
            img = add_play_badge(img)
        self.setPixmap(QPixmap.fromImage(img))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class PreviewPane(QWidget):
    """Vorschaufenster: Bild/Standbild wächst mit, Videos und Musik direkt abspielen, Text mit Bildlauf,
    PDF seitenweise blättern; Infos darunter (ausführlich, kompakt oder aus)."""
    CFG = None

    def __init__(self):
        super().__init__()
        self.setObjectName("preview")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setMinimumWidth(220)
        self.token = 0
        self.path = None
        self.page = 1
        self.pages = 0
        self.signals = _PreviewSignals()
        self.signals.ready.connect(self._ready)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(2)
        self._last = ([], None)
        self._big_timer = QTimer(self)
        self._big_timer.setSingleShot(True)
        self._big_timer.setInterval(250)
        self._big_timer.timeout.connect(self._load_big)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)
        self.stack = QStackedWidget()
        self.image = PreviewImage()
        self.image.clicked.connect(self._image_clicked)
        self.stack.addWidget(self.image)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.stack.addWidget(self.text)
        self.player = None
        self.video = None            # Videofläche entsteht erst beim ersten Abspielen (schnellerer Start)
        lay.addWidget(self.stack, 1)
        # Bedienleiste (Abspielen / PDF-Seiten)
        self.controls = QWidget()
        cl = QHBoxLayout(self.controls)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(6)
        self.btn_play = QToolButton()
        self.btn_play.setAutoRaise(True)
        self.btn_play.clicked.connect(self.toggle_play)
        self.pos = QSlider(Qt.Horizontal)
        self.pos.setObjectName("seek")
        self.pos.sliderMoved.connect(lambda v: self.player.setPosition(v) if self.player else None)
        self.time = QLabel("0:00")
        self.time.setObjectName("dim")
        self.btn_mute = QToolButton()
        self.btn_mute.setAutoRaise(True)
        self.btn_mute.setCheckable(True)
        self.btn_mute.toggled.connect(self._mute)
        self.btn_prev = QToolButton()
        self.btn_prev.setText("‹")
        self.btn_prev.setAutoRaise(True)
        self.btn_prev.clicked.connect(lambda: self._page(-1))
        self.page_label = QLabel()
        self.page_label.setObjectName("dim")
        self.btn_next = QToolButton()
        self.btn_next.setText("›")
        self.btn_next.setAutoRaise(True)
        self.btn_next.clicked.connect(lambda: self._page(1))
        for wdg in (self.btn_play, self.pos, self.time, self.btn_mute, self.btn_prev, self.page_label, self.btn_next):
            cl.addWidget(wdg, 1 if wdg is self.pos else 0)
        cl.addStretch(0)
        lay.addWidget(self.controls)
        self.name = QLabel()
        self.name.setWordWrap(True)
        f = self.name.font()
        f.setBold(True)
        self.name.setFont(f)
        self.info = QLabel()
        self.info.setObjectName("dim")
        self.info.setWordWrap(True)
        self.info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.name)
        lay.addWidget(self.info)
        self._update_icons()
        self.show_paths([])

    # ── Einstellungen ──
    def cfg(self, key, default):
        c = PreviewPane.CFG
        try:
            return c[key] if c is not None else default
        except KeyError:
            return default

    def _update_icons(self):
        col = self.palette().color(self.foregroundRole())
        self.btn_play.setIcon(self._glyph("pause" if _playing(self.player) else "play", col))
        self.btn_mute.setIcon(self._glyph("mute" if self.btn_mute.isChecked() else "sound", col))

    @staticmethod
    def _glyph(kind, color):
        def draw(p):
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            if kind == "play":
                p.drawPolygon([QPointF(4, 2.5), QPointF(4, 13.5), QPointF(13.5, 8)])
            elif kind == "pause":
                p.drawRoundedRect(QRectF(3.5, 2.5, 3, 11), 1, 1)
                p.drawRoundedRect(QRectF(9.5, 2.5, 3, 11), 1, 1)
            else:
                p.drawPolygon([QPointF(2, 6), QPointF(5, 6), QPointF(9, 2.5), QPointF(9, 13.5), QPointF(5, 10), QPointF(2, 10)])
                p.setPen(QPen(color, 1.3, Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                if kind == "sound":
                    p.drawArc(QRectF(8, 4.5, 5, 7), -60 * 16, 120 * 16)
                    p.drawArc(QRectF(8, 2.5, 7.5, 11), -60 * 16, 120 * 16)
                else:
                    p.drawLine(QPointF(11, 6), QPointF(15, 10))
                    p.drawLine(QPointF(15, 6), QPointF(11, 10))
        return _icon_from_painter(draw)

    # ── Anzeigen ──
    def hideEvent(self, e):
        self.stop()
        super().hideEvent(e)

    def stop(self):
        if self.player is not None:
            self.player.stop()
        self._update_icons()

    def show_paths(self, paths, icon=None):
        self.stop()
        self.token += 1
        self._last = (list(paths), icon)
        self.path = None
        self.controls.hide()
        self.stack.setCurrentWidget(self.image)
        info_mode = self.cfg("previewInfo", "full")
        self.name.setVisible(info_mode != "off")
        self.info.setVisible(info_mode == "full")
        if not paths:
            self.image.set_image(None)
            self.image.setPixmap(theme_icon("view-preview", "document-preview").pixmap(64, 64))
            self.name.setText("")
            self.info.setVisible(True)
            self.info.setText("Wählen Sie eine Datei aus, um eine Vorschau anzuzeigen.")
            return
        if len(paths) > 1:
            self.image.set_image(None)
            self.image.setPixmap(theme_icon("edit-select-all", "folder").pixmap(96, 96))
            self.name.setText(f"{len(paths)} Elemente ausgewählt")
            size = sum(os.path.getsize(p) for p in paths if os.path.isfile(p))
            self.info.setText(f"Gesamtgröße der Dateien: {human_size(size)}" if size else "")
            return
        path = self.path = paths[0]
        fi = QFileInfo(path)
        mt = MIME_DB.mimeTypeForFile(path)
        suf = fi.suffix().lower()
        self.page, self.pages = 1, 0
        # sofort: vorhandenes kleines Vorschaubild bzw. Symbol – das große kommt im Hintergrund
        small = None
        app = QApplication.instance()
        for w in app.topLevelWidgets() if app else ():
            th = getattr(w, "thumbs", None)
            if th is not None:
                pm = th.peek(path)
                if pm is not None:
                    small = pm.toImage()
                break
        if small is not None:
            self.image.set_image(small)
        else:
            self.image.set_image(None)
            ic = icon if icon is not None and not icon.isNull() else theme_icon(
                mt.iconName(), mt.genericIconName(), "folder" if fi.isDir() else "text-x-generic")
            self.image.setPixmap(ic.pixmap(128, 128))
        self.name.setText(fi.fileName() or path)
        self._base_lines = self._lines(fi, mt)
        self.info.setText("\n".join(self._base_lines))
        if not fi.isDir() and (suf in IMAGE_SUFFIXES or suf in THUMB_SUFFIXES or suf in MEDIA_SUFFIXES):
            self._big_timer.start()
        if not fi.isDir() and mt.inherits("text/plain") and fi.size() < 20_000_000:
            try:
                with open(path, "rb") as fh:
                    data = fh.read(400_000)
                self.text.setPlainText(data.decode("utf-8", errors="replace"))
                self.stack.setCurrentWidget(self.text)
            except OSError:
                pass
        if not fi.isDir() and suf in MEDIA_SUFFIXES and HAS_MULTIMEDIA and self.cfg("previewPlayer", True):
            self._show_player_controls(video=suf in VIDEO_SUFFIXES)
            if self.cfg("previewAutoplay", False):
                QTimer.singleShot(300, lambda t=self.token: self.play() if t == self.token else None)

    def _lines(self, fi, mt):
        lines = ["Typ: " + ("Dateiordner" if fi.isDir() else mt.comment())]
        if not fi.isDir():
            lines.append(f"Größe: {human_size(fi.size())}")
        else:
            try:
                with os.scandir(fi.filePath()) as it:
                    n = sum(1 for _ in it)
                lines.append(f"Inhalt: {n} Element" + ("" if n == 1 else "e"))
            except OSError:
                pass
        lines.append("Geändert: " + LOCALE.toString(fi.lastModified(), "dd.MM.yyyy HH:mm"))
        born = fi.birthTime()
        if born.isValid():
            lines.append("Erstellt: " + LOCALE.toString(born, "dd.MM.yyyy HH:mm"))
        stars = get_rating(fi.filePath())
        if stars:
            lines.append("Bewertung: " + "★" * stars + "☆" * (5 - stars))
        tags = get_tags(fi.filePath())
        if tags:
            lines.append("Schlagwörter: " + ", ".join(tags))
        return lines

    def _load_big(self):
        if not self.path:
            return
        size = int(max(self.width(), self.height()) * max(1.0, self.devicePixelRatioF()))
        size = max(256, min(1600, size))
        self.pool.start(_PreviewJob(self.token, self.path, size, self.page, self.signals))

    def _ready(self, token, img, info):
        if token != self.token:
            return                                    # inzwischen andere Datei gewählt
        suf = Path(self.path or "").suffix[1:].lower()
        if not img.isNull() and self.stack.currentWidget() is self.image:
            self.image.set_image(img, badge=suf in VIDEO_SUFFIXES and not HAS_MULTIMEDIA)
        extra = []
        if info.get("duration"):
            extra.append(f"Länge: {fmt_duration(info['duration'])}")
        if info.get("dims"):
            extra.append(f"Abmessungen: {info['dims'][0]} × {info['dims'][1]}")
        for key, label in (("title", "Titel"), ("artist", "Interpret"), ("album", "Album")):
            if info.get(key):
                extra.append(f"{label}: {info[key]}")
        if info.get("pages"):
            self.pages = info["pages"]
            extra.append(f"Seiten: {self.pages}")
            if self.pages > 1:
                self.controls.show()
                for wdg in (self.btn_play, self.pos, self.time, self.btn_mute):
                    wdg.hide()
                for wdg in (self.btn_prev, self.page_label, self.btn_next):
                    wdg.show()
                self.page_label.setText(f"Seite {self.page} von {self.pages}")
        if extra:
            lines = list(self._base_lines)
            lines[2:2] = extra
            self.info.setText("\n".join(lines))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.path:
            self._big_timer.start()              # bei deutlich größerem Fenster schärferes Bild nachladen

    # ── PDF ──
    def _page(self, step):
        if not self.pages:
            return
        self.page = max(1, min(self.pages, self.page + step))
        self.page_label.setText(f"Seite {self.page} von {self.pages}")
        self.token += 1
        self._load_big()

    def wheelEvent(self, e):
        if self.pages > 1 and self.stack.currentWidget() is self.image:
            self._page(1 if e.angleDelta().y() < 0 else -1)
            return
        super().wheelEvent(e)

    # ── Abspielen ──
    def _show_player_controls(self, video):
        self.controls.show()
        for wdg in (self.btn_prev, self.page_label, self.btn_next):
            wdg.hide()
        for wdg in (self.btn_play, self.pos, self.time, self.btn_mute):
            wdg.show()
        self.pos.setRange(0, 0)
        self.time.setText("0:00")
        self._is_video = video
        self._update_icons()

    def _ensure_player(self):
        if self.player is None:
            m = mm()
            if self.video is None:
                self.video = m["QVideoWidget"]()
                self.stack.addWidget(self.video)
            self.player = m["QMediaPlayer"](self)
            self.audio = m["QAudioOutput"](self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video)
            self.player.durationChanged.connect(lambda d: self.pos.setRange(0, int(d)))
            self.player.positionChanged.connect(self._position)
            self.player.playbackStateChanged.connect(lambda *_: self._update_icons())
            self.audio.setMuted(self.btn_mute.isChecked())
        return self.player

    def _position(self, ms):
        if not self.pos.isSliderDown():
            self.pos.setValue(int(ms))
        d = self.player.duration() if self.player else 0
        self.time.setText(f"{fmt_duration(ms / 1000)} / {fmt_duration(d / 1000)}" if d else fmt_duration(ms / 1000))

    def _image_clicked(self):
        if self.path and Path(self.path).suffix[1:].lower() in MEDIA_SUFFIXES and HAS_MULTIMEDIA \
                and self.cfg("previewPlayer", True):
            self.toggle_play()

    def play(self):
        if not self.path or not HAS_MULTIMEDIA:
            return
        pl = self._ensure_player()
        if pl.source() != QUrl.fromLocalFile(self.path):
            pl.setSource(QUrl.fromLocalFile(self.path))
        if getattr(self, "_is_video", False):
            self.stack.setCurrentWidget(self.video)
        pl.play()
        self._update_icons()

    def toggle_play(self):
        if _playing(self.player):
            self.player.pause()
        else:
            self.play()
        self._update_icons()

    def _mute(self, on):
        if self.player is not None:
            self.audio.setMuted(on)
        self._update_icons()


# ── Dieser PC ─────────────────────────────────────────────────────────────────

DRIVE_ROLE = Qt.UserRole + 20


class DriveDelegate(QStyledItemDelegate):
    def __init__(self, win):
        super().__init__()
        self.win = win

    def sizeHint(self, option, index):
        return QSize(320, 70 + self.win.cfg["barHeight"])

    def bar_color(self, frac, c):
        cfg = self.win.cfg
        dark_bg = QColor(c["text"]).lightness() > 128
        if frac >= cfg["barFullAt"] / 100:
            return qcolor(cfg["barFullColor"] or "#e5383b")
        if cfg["barWarn"] and frac >= cfg["barWarnAt"] / 100:
            return qcolor(cfg["barWarnColor"] or "#e8912d")
        mode = cfg["barColor"]
        if mode == "accent":
            return QColor(c["accent"])
        if mode == "win11":
            return QColor("#26a0da" if dark_bg else "#0067c0")
        if mode == "custom":
            return qcolor(cfg["barCustom"] or "#26a0da")
        return QColor(ACCENTS["silver"][1] if dark_bg else ACCENTS["silver"][2])

    def paint(self, p, option, index):
        d = index.data(DRIVE_ROLE)
        if not d:
            return
        cfg = self.win.cfg
        c = getattr(self.win, "pane_colors", self.win.colors)
        r = option.rect.adjusted(4, 4, -4, -4)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        state = option.state
        if state & QStyle.State_Selected or state & QStyle.State_MouseOver:
            dim = bool(state & QStyle.State_Selected) and option.widget is not None and \
                option.widget.property("dimsel") is True
            col = QColor(c["textStrong"])
            col.setAlphaF((0.06 if dim else 0.12) if state & QStyle.State_Selected else 0.06)
            p.setPen(QPen(QColor(128, 128, 128, 70), 1) if dim else Qt.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(r, 6, 6)
        icon = (light_icon if self.win.lists_light else theme_icon)(*d["icon"].split("|"))
        if d.get("unmounted"):
            p.setOpacity(0.55)
        icon.paint(p, r.left() + 8, r.top() + (r.height() - 48) // 2, 48, 48)
        p.setOpacity(1.0)
        x = r.left() + 68
        w = r.right() - x - 10
        p.setPen(QColor(c["text"]))
        f = option.font
        p.setFont(f)
        fm = p.fontMetrics()
        p.drawText(x, r.top() + 6, w, fm.height(), Qt.AlignLeft | Qt.AlignVCenter, fm.elidedText(d["name"], Qt.ElideRight, w))
        if d.get("unmounted"):
            p.setPen(QColor(c["textDim"]))
            small = QFont(f)
            small.setPointSizeF(max(7.0, f.pointSizeF() - 1))
            p.setFont(small)
            p.drawText(x, r.top() + 10 + fm.height(), w, fm.height() * 2, Qt.AlignLeft | Qt.TextWordWrap,
                       f"Nicht eingehängt · {human_size(d['total'])} · {d['fs']}\nZum Einhängen öffnen")
            p.restore()
            return
        total, free = d["total"], d["free"]
        used = max(0, total - free)
        frac = used / total if total else 0
        bh = cfg["barHeight"]
        rad = min(cfg["barRadius"], bh / 2)
        bar = QRectF(x, r.top() + 10 + fm.height(), w, bh)
        # Hintergrund mit feinem Rahmen wie bei Windows 11
        bg = qcolor(cfg["barBg"]) if cfg["barBg"] else QColor(c["fieldBorder"])
        edge = QColor(c["textDim"])
        edge.setAlphaF(0.35)
        p.setPen(QPen(edge, 1))
        p.setBrush(bg)
        p.drawRoundedRect(bar.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        if frac > 0:
            full = self.bar_color(frac, c)
            fill = QRectF(bar.left() + 1, bar.top() + 1, max(2.0, (bar.width() - 2) * frac), bar.height() - 2)
            if cfg["barGradient"]:
                from PySide6.QtGui import QLinearGradient
                g = QLinearGradient(fill.topLeft(), fill.topRight())
                g.setColorAt(0, full.lighter(130))
                g.setColorAt(1, full)
                p.setBrush(g)
            else:
                p.setBrush(full)
            p.setPen(Qt.NoPen)
            fr = max(0.0, rad - 1)
            p.drawRoundedRect(fill, fr, fr)
        p.setPen(QColor(c["textDim"]))
        small = QFont(f)
        small.setPointSizeF(max(7.0, f.pointSizeF() - 1))
        p.setFont(small)
        text = f"{human_size(free)} frei von {human_size(total)}" if total else "Größe unbekannt"
        p.drawText(x, int(bar.bottom()) + 4, w, fm.height(), Qt.AlignLeft | Qt.AlignVCenter, text)
        p.restore()


# ── Suche in Unterordnern, „Zuletzt verwendet“, Katalog ──────────────────────

def recent_files(limit=300):
    """Zuletzt geöffnete Dateien aus recently-used.xbel (GTK/KDE) und ~/.local/share/RecentDocuments."""
    from datetime import datetime
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    found = {}
    try:
        root = ET.parse(data / "recently-used.xbel").getroot()
        for b in root.iter("bookmark"):
            url = QUrl(b.get("href", ""))
            if not url.isLocalFile():
                continue
            stamp = b.get("visited") or b.get("modified") or ""
            try:
                t = datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
            except ValueError:
                t = 0
            found[url.toLocalFile()] = max(t, found.get(url.toLocalFile(), 0))
    except (OSError, ET.ParseError):
        pass
    try:
        for d in (data / "RecentDocuments").glob("*.desktop"):
            for line in d.read_text(errors="replace").splitlines():
                if line.startswith("URL="):
                    url = QUrl(line[4:].strip().replace("[$e]", ""))
                    path = url.toLocalFile() if url.isLocalFile() else os.path.expanduser(line[4:].strip())
                    if path:
                        found[path] = max(d.stat().st_mtime, found.get(path, 0))
                    break
    except OSError:
        pass
    out = [(p, t) for p, t in found.items() if os.path.exists(p)]
    out.sort(key=lambda e: -e[1])
    return out[:limit]


def forget_recent(paths=None):
    """„Zuletzt verwendet“: einzelne Einträge (paths) oder alles (None) entfernen – die Dateien selbst bleiben."""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    want = None if paths is None else {os.path.abspath(p) for p in paths}
    xbel = data / "recently-used.xbel"
    try:
        tree = ET.parse(xbel)
        root = tree.getroot()
        changed = False
        for b in list(root.findall("bookmark")):
            url = QUrl(b.get("href", ""))
            if want is None or (url.isLocalFile() and os.path.abspath(url.toLocalFile()) in want):
                root.remove(b)
                changed = True
        if changed:
            tmp = xbel.with_suffix(".xbel.neo-tmp")
            tree.write(tmp, encoding="UTF-8", xml_declaration=True)
            os.replace(tmp, xbel)
    except (OSError, ET.ParseError):
        pass
    try:
        for d in (data / "RecentDocuments").glob("*.desktop"):
            if want is None:
                d.unlink()
                continue
            for line in d.read_text(errors="replace").splitlines():
                if line.startswith("URL="):
                    url = QUrl(line[4:].strip().replace("[$e]", ""))
                    path = url.toLocalFile() if url.isLocalFile() else os.path.expanduser(line[4:].strip())
                    if path and os.path.abspath(path) in want:
                        d.unlink()
                    break
    except OSError:
        pass


class WalkJob(QThread):
    """Durchsucht Ordner im Hintergrund – für die Suche in Unterordnern und den Katalog."""
    found = Signal(list)
    done = Signal(int)

    def __init__(self, roots, match, hidden=False, limit=5000, parent=None, test=None, tags=False):
        super().__init__(parent)
        self.roots, self.match, self.hidden, self.limit, self.test = roots, match, hidden, limit, test
        self.tags = tags                       # auch Schlagwörter durchsuchen (xattr user.xdg.tags)
        self.stop = False

    def run(self):
        batch, n, last = [], 0, time.monotonic()
        for root in self.roots:
            for folder, dirs, files in os.walk(root, onerror=lambda e: None):
                if self.stop:
                    return
                if not self.hidden:
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    files = [f for f in files if not f.startswith(".")]
                nd = len(dirs)
                for k, name in enumerate(dirs + files):
                    full = os.path.join(folder, name)
                    if not self.match(name):
                        if not (self.tags and k >= nd):
                            continue
                        t = get_tags(full)                 # über Schlagwörter gefunden
                        if not (t and self.match(",".join(t))):
                            continue
                    if self.test is not None and not self.test(full, k < nd):
                        continue
                    batch.append(full)
                    n += 1
                    if n >= self.limit:
                        self.found.emit(batch)
                        self.done.emit(n)
                        return
                if batch and time.monotonic() - last > 0.25:
                    self.found.emit(batch)
                    batch, last = [], time.monotonic()
        if batch:
            self.found.emit(batch)
        self.done.emit(n)


SEARCH_DATES = [("", "Beliebig"), ("today", "Heute"), ("yesterday", "Gestern"), ("week", "Diese Woche"),
                ("month", "Letzte 30 Tage"), ("year", "Dieses Jahr"), ("older", "Älter als ein Jahr")]
SEARCH_KINDS = [("", "Alle Arten"), ("folder", "Ordner"), ("image", "Bilder"), ("video", "Videos"), ("music", "Musik"),
                ("doc", "Dokumente"), ("archive", "Archive")]
SEARCH_RATINGS = [("", "Jede Bewertung"), ("1", "★ und mehr"), ("2", "★★ und mehr"), ("3", "★★★ und mehr"),
                  ("4", "★★★★ und mehr"), ("5", "★★★★★")]
SEARCH_SIZES = [("", "Beliebige Größe"), ("empty", "Leer (0 KB)"), ("tiny", "Winzig (< 16 KB)"), ("small", "Klein (< 1 MB)"),
                ("medium", "Mittel (1–128 MB)"), ("large", "Groß (128 MB–1 GB)"), ("huge", "Riesig (> 1 GB)")]


def search_filter(f):
    """Filter wie im Windows-Explorer (Änderungsdatum, Art, Größe) → Prüffunktion(pfad, ist_ordner) oder None."""
    date, kind, size = f.get("date") or "", f.get("kind") or "", f.get("size") or ""
    rating = int(f.get("rating") or 0)
    if not (date or kind or size or rating):
        return None
    now = QDateTime.currentDateTime()
    day0 = QDateTime(QDate.currentDate(), QTime(0, 0)).toSecsSinceEpoch()
    lo, hi = None, None
    if date == "today":
        lo = day0
    elif date == "yesterday":
        lo, hi = day0 - 86400, day0
    elif date == "week":
        lo = day0 - (QDate.currentDate().dayOfWeek() - 1) * 86400
    elif date == "month":
        lo = now.toSecsSinceEpoch() - 30 * 86400
    elif date == "year":
        lo = QDateTime(QDate(QDate.currentDate().year(), 1, 1), QTime(0, 0)).toSecsSinceEpoch()
    elif date == "older":
        hi = now.toSecsSinceEpoch() - 365 * 86400
    sizes = {"empty": (0, 0), "tiny": (0, 16 * 1024 - 1), "small": (0, 1024 ** 2 - 1), "medium": (1024 ** 2, 128 * 1024 ** 2),
             "large": (128 * 1024 ** 2, 1024 ** 3), "huge": (1024 ** 3 + 1, None)}
    kinds = {"image": IMAGE_SUFFIXES, "video": VIDEO_SUFFIXES, "music": AUDIO_SUFFIXES, "doc": DOC_SUFFIXES}

    def test(path, is_dir):
        if rating and (is_dir or get_rating(path) < rating):
            return False
        if kind == "folder" and not is_dir:
            return False
        if kind and kind != "folder":
            if is_dir:
                return False
            if kind == "archive":
                if not is_archive(path):
                    return False
            elif path.rsplit(".", 1)[-1].lower() not in kinds.get(kind, ()) or "." not in os.path.basename(path):
                return False
        if size and is_dir:
            return False
        if date or size:
            try:
                st = os.stat(path)
            except OSError:
                return False
            if lo is not None and st.st_mtime < lo:
                return False
            if hi is not None and st.st_mtime >= hi:
                return False
            if size:
                a, b = sizes[size]
                if st.st_size < a or (b is not None and st.st_size > b):
                    return False
        return True
    return test


class ContentJob(QThread):
    """Suche im Dateiinhalt mit ripgrep (sonst grep) – liefert Dateien, in denen der Text vorkommt."""
    found = Signal(list)
    done = Signal(int)

    def __init__(self, roots, text, hidden=False, test=None, limit=5000, parent=None):
        super().__init__(parent)
        self.roots, self.text, self.hidden, self.test, self.limit = roots, text, hidden, test, limit
        self.stop = False

    def run(self):
        rg = shutil.which("rg")
        if rg:
            cmd = [rg, "-l", "-i", "-F", "--no-messages", "--max-filesize", "50M"] + (["--hidden"] if self.hidden else [])
            cmd += ["--", self.text, *self.roots]
        else:
            cmd = ["grep", "-rIlis", "-F"] + ([] if self.hidden else ["--exclude-dir=.*", "--exclude=.*"])
            cmd += ["--", self.text, *self.roots]
        n, batch, last = 0, [], time.monotonic()
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace")
        except OSError:
            self.done.emit(0)
            return
        for line in proc.stdout:
            if self.stop:
                proc.kill()
                return
            p = line.rstrip("\n")
            if not p or (self.test is not None and not self.test(p, False)):
                continue
            batch.append(p)
            n += 1
            if n >= self.limit:
                proc.kill()
                break
            if time.monotonic() - last > 0.25:
                self.found.emit(batch)
                batch, last = [], time.monotonic()
        if batch:
            self.found.emit(batch)
        proc.wait()
        self.done.emit(n)


def name_matcher(text):
    """Suchbegriff wie im Windows-Explorer: `*` und `*.*` = alles (auch Ordner und Dateien ohne Endung),
    `*.mp4` / `foto?.jpg` = Platzhalter, `.mp4` = Endung, mehrere Wörter = alle müssen vorkommen.
    Groß-/Kleinschreibung egal."""
    tokens = [t for t in text.strip().casefold().split() if t]
    tokens = [t for t in tokens if t not in ("*", "*.*")]
    if not tokens:
        return lambda n: True
    tests = []
    for t in tokens:
        if any(c in t for c in "*?["):
            if t.endswith(".*") and "." not in t[:-2].replace("*", ""):
                stem = t[:-2]                               # „bild*.*“ = Name beginnt so, Endung egal
                tests.append(lambda n, s=stem: fnmatch.fnmatchcase(n, s) or fnmatch.fnmatchcase(n.rsplit(".", 1)[0], s))
            else:
                tests.append(lambda n, t=t: fnmatch.fnmatchcase(n, t))
        elif t.startswith(".") and t.count(".") == 1:
            tests.append(lambda n, t=t: n.endswith(t))     # „.mp4“ = Endung
        else:
            tests.append(lambda n, t=t: t in n)
    return lambda n: all(f(n.casefold()) for f in tests)


def refilter(proxy):
    """Filter neu anwenden – ohne die veraltete invalidateFilter() (Warnung im Terminal ab Qt 6.10)."""
    if hasattr(proxy, "beginFilterChange") and hasattr(proxy, "endFilterChange"):
        try:
            proxy.beginFilterChange()
            proxy.endFilterChange()
            return
        except Exception:  # noqa: BLE001
            pass
    proxy.invalidate()


class NameFilterProxy(QSortFilterProxyModel):
    """Filter für Ergebnislisten mit denselben Suchregeln wie überall (Platzhalter wie Windows)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._match = None

    def set_query(self, text):
        q = (text or "").strip()
        self._match = name_matcher(q) if q else None
        refilter(self)

    def filterAcceptsRow(self, row, parent):
        if self._match is None:
            return True
        idx = self.sourceModel().index(row, 0, parent)
        return self._match(str(idx.data(Qt.DisplayRole) or ""))


PATH_ROLE = Qt.UserRole
SORT_ROLE = Qt.UserRole + 1


class ResultsPage(QWidget):
    """Liste ohne festen Ordner: Suchergebnisse, „Zuletzt verwendet“ und Katalog."""

    def __init__(self, explorer):
        super().__init__()
        self.ex = explorer
        self.mode = None
        self.items = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.note = QLabel()
        self.note.setObjectName("resultsnote")
        self.note.setContentsMargins(12, 6, 12, 6)
        lay.addWidget(self.note)
        # Suchfilter wie im Windows-Explorer
        self.fbar = QWidget()
        fl = QHBoxLayout(self.fbar)
        fl.setContentsMargins(10, 0, 10, 6)
        fl.setSpacing(6)
        self.f_boxes = {}
        for key, items in (("date", SEARCH_DATES), ("kind", SEARCH_KINDS), ("size", SEARCH_SIZES),
                           ("rating", SEARCH_RATINGS)):
            c = QComboBox()
            for v, label in items:
                c.addItem(label, v)
            c.currentIndexChanged.connect(lambda _=0, k=key, c=c: self._filter_changed(k, c.currentData()))
            fl.addWidget(c)
            self.f_boxes[key] = c
        self.f_content = QCheckBox("Auch im Dateiinhalt")
        self.f_content.setToolTip("Dateien finden, in denen der Suchtext vorkommt (ripgrep bzw. grep)")
        self.f_content.toggled.connect(lambda v: self._filter_changed("content", v))
        fl.addWidget(self.f_content)
        fl.addStretch(1)
        b = QPushButton("Filter zurücksetzen")
        b.clicked.connect(self._filter_reset)
        fl.addWidget(b)
        b = QPushButton("Suche speichern …")
        b.clicked.connect(lambda: self.ex.save_search())
        fl.addWidget(b)
        self.fbar.setVisible(False)
        lay.addWidget(self.fbar)
        self.cjob = None
        self.model = QStandardItemModel(0, 4)
        self.model.setHorizontalHeaderLabels(["Name", "Ordner", "Änderungsdatum", "Größe"])
        self.model.setSortRole(SORT_ROLE)
        self.filter = NameFilterProxy()
        self.filter.setSourceModel(self.model)
        self.filter.setSortRole(SORT_ROLE)
        self.filter.setFilterCaseSensitivity(Qt.CaseInsensitive)
        self.filter.setFilterKeyColumn(0)
        self.stack = QStackedWidget()
        self.tree = QTreeView()
        self.tree.setObjectName("details")
        self.tree.setModel(self.filter)
        self.tree.setRootIsDecorated(False)
        self.tree.setSortingEnabled(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setDragEnabled(True)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().resizeSection(0, 300)
        self.tree.header().resizeSection(1, 320)
        self.tree.header().resizeSection(2, 150)
        self.tree.header().resizeSection(3, 90)
        self.grid = QListView()
        self.grid.setObjectName("icons")
        self.grid.setModel(self.filter)
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setMovement(QListView.Static)
        self.grid.setUniformItemSizes(True)
        self.grid.setIconSize(QSize(160, 160))
        self.grid.setGridSize(QSize(176, 176))
        self.grid.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.grid.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.grid.setDragEnabled(True)
        for v in (self.tree, self.grid):
            v.setContextMenuPolicy(Qt.CustomContextMenu)
            v.customContextMenuRequested.connect(lambda pos, v=v: self.ex.results_menu(v, pos))
            v.activated.connect(self._activated)
            v.doubleClicked.connect(self._activated)
            self.stack.addWidget(v)
        for v in (self.tree, self.grid):
            v.selectionModel().selectionChanged.connect(lambda *_: self.ex.selection_changed())
            v.setMouseTracking(True)
            v._band = RubberBand(v)                    # Rahmen aufziehen wie in der Ordneransicht
            v.viewport().installEventFilter(explorer)  # Strg+Mausrad
        lay.addWidget(self.stack, 1)
        self.icons = explorer.icon_provider          # dieselben Symbole wie in der Ordneransicht
        self.big = False
        self.job = None
        self.old_jobs = []
        explorer.thumbs.updated.connect(self._thumb)

    def view(self):
        return self.stack.currentWidget()

    def _filter_changed(self, key, value):
        if getattr(self, "_filter_loading", False):
            return
        self.ex.search_filters[key] = value
        if self.mode == "search":
            QTimer.singleShot(0, self.ex._start_deep_search)

    def _filter_reset(self):
        self.ex.search_filters = {}
        self.sync_filters()
        if self.mode == "search":
            QTimer.singleShot(0, self.ex._start_deep_search)

    def sync_filters(self):
        f = self.ex.search_filters
        self._filter_loading = True
        for key, c in self.f_boxes.items():
            c.setCurrentIndex(max(0, c.findData(f.get(key) or "")))
        self.f_content.setChecked(bool(f.get("content")))
        self._filter_loading = False

    def set_mode(self, mode, size=112):
        """Alle Ansichten auch für Suchergebnisse, „Zuletzt verwendet“, Katalog und Papierkorb."""
        self.big = False
        if self.mode == START:
            mode = "details"                     # Startseite: Gruppen gibt es nur in der Liste
        g = self.grid
        row = self.ex.colors.get("row", 28)
        if mode == "details":
            lvl = max(0, min(3, int(getattr(self.ex, "details_zoom", 0))))
            icon, rowh = self.ex.DETAILS_ZOOM[lvl]
            icon = icon or (20 if row < 32 else 24)
            self.tree.setIconSize(QSize(icon, icon))
            self.tree.setStyleSheet(f"QTreeView#details::item {{ height: {rowh}px; }}" if rowh else "")
            self.big = lvl >= 2
            self._refresh_icons()
            self.stack.setCurrentWidget(self.tree)
            return
        if mode in ("small", "list"):
            g.setViewMode(QListView.ListMode)
            g.setFlow(QListView.LeftToRight if mode == "small" else QListView.TopToBottom)
            g.setWrapping(True)
            g.setIconSize(QSize(20, 20))
            g.setGridSize(QSize(260, row + 2))
        elif mode in ("tiles", "content"):
            g.setViewMode(QListView.ListMode)
            g.setFlow(QListView.LeftToRight if mode == "tiles" else QListView.TopToBottom)
            g.setWrapping(mode == "tiles")
            g.setIconSize(QSize(48, 48))
            g.setGridSize(QSize(300 if mode == "tiles" else max(400, g.viewport().width() - 4), 64))
        else:
            s = max(48, min(256, int(size or 112)))
            g.setViewMode(QListView.IconMode)
            g.setFlow(QListView.LeftToRight)
            g.setWrapping(True)
            isz, grid = icon_grid(self.ex.cfg, s, self._video_share(), g.fontMetrics())
            g.setIconSize(isz)
            g.setGridSize(grid)
            self.big = s >= 64
        g.setWordWrap(True)
        self.stack.setCurrentWidget(g)
        self._refresh_icons()

    def _video_share(self):
        try:
            paths = [self.model.item(r).data(Qt.UserRole) for r in range(min(400, self.model.rowCount()))]
        except Exception:  # noqa: BLE001
            return 0.0
        return video_share([p for p in paths if isinstance(p, str)])

    def _use_thumb(self, path):
        return (self.mode == GALLERY or getattr(self, "big", False)) and self.ex.cfg["thumbnails"] and \
            path.rsplit(".", 1)[-1].lower() in THUMB_SUFFIXES

    def _refresh_icons(self):
        for p, it in self.items.items():
            if self._use_thumb(p):
                pm = self.ex.thumbs.get(p)
                if pm:
                    it.setIcon(QIcon(pm))

    def stop(self):
        if self.cjob:
            self.cjob.stop = True
            try:
                self.cjob.found.disconnect()
                self.cjob.done.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.old_jobs.append(self.cjob)
            self.cjob.finished.connect(lambda j=self.cjob: self.old_jobs.remove(j) if j in self.old_jobs else None)
            self.cjob = None
        if self.job:
            self.job.stop = True
            try:
                self.job.found.disconnect()
                self.job.done.disconnect()
            except (RuntimeError, TypeError):
                pass
            self.old_jobs.append(self.job)
            self.job.finished.connect(lambda j=self.job: self.old_jobs.remove(j) if j in self.old_jobs else None)
            self.job = None

    def shutdown(self):
        self.stop()
        for j in list(self.old_jobs):
            j.wait(3000)

    def clear(self):
        self.stop()
        # Auswahl-Signale ruhig stellen: sonst ruft update_status → prune() mitten im Leeren erneut removeRows
        # auf (das ließ Neo Explorer beim Wiederherstellen aus dem Papierkorb abstürzen)
        self._busy = True
        sms = [v.selectionModel() for v in (self.tree, self.grid)]
        for sm in sms:
            sm.blockSignals(True)
            sm.clear()
        try:
            self.model.removeRows(0, self.model.rowCount())
            self.items = {}
            self.filter.set_query("")
        finally:
            for sm in sms:
                sm.blockSignals(False)
            self._busy = False

    def start(self, mode, roots=None, text=""):
        self.clear()
        self.mode = mode
        self.fbar.setVisible(mode == "search")
        if mode == "search":
            self.sync_filters()
        self.tree.setSortingEnabled(mode != START)
        self.tree.setRootIsDecorated(False)
        self.filter.setRecursiveFilteringEnabled(mode == START)
        self.stack.setCurrentWidget(self.grid if mode == GALLERY else self.tree)
        if mode == START:
            self.model.setHorizontalHeaderLabels(["Name", "Ort", "Geändert", "Größe"])
            self.note.setVisible(False)
            self.fill_start()
            return
        if mode == GALLERY:
            self.tree.sortByColumn(2, Qt.DescendingOrder)     # neueste Bilder zuerst
        else:
            self.tree.sortByColumn(0, Qt.AscendingOrder)
        hidden = self.ex.cfg["showHidden"]
        self.model.setHorizontalHeaderLabels(["Name", "Ursprünglicher Ort", "Gelöscht am", "Größe"] if mode == TRASH
                                             else ["Name", "Ordner", "Änderungsdatum", "Größe"])
        if mode == TRASH:
            self.note.setVisible(False)
            self.tree.sortByColumn(2, Qt.DescendingOrder)          # zuletzt gelöscht zuerst
            self.add_trash(trash_entries())
            self._watch_trash()
            return
        if mode == RECENT:
            self.note.setText("Zuletzt geöffnete Dateien")
            if self.ex.cfg["recentTrack"]:
                self.add([p for p, _t in recent_files()], keep_order=True)
            self.note.setVisible(False)
            return
        if mode == GALLERY:
            folders = [r for r in roots if os.path.isdir(r)]
            self.note.setText("Bilder und Videos aus: " + ", ".join(title_for(r) for r in folders) if folders
                              else "Kein Bilderordner gefunden.")
            self.note.setVisible(True)
            exts = IMAGE_SUFFIXES | VIDEO_SUFFIXES
            match = lambda n: n.rsplit(".", 1)[-1].lower() in exts if "." in n else False
        else:
            where = (f"Dieser PC ({len(roots)} Orte)" if len(roots) > 1 else title_for(roots[0]))
            self.note.setText(f"Suche nach „{text}“ in {where} und allen Unterordnern …")
            self.note.setVisible(True)
            match = name_matcher(text)
        filt = self.ex.search_filters if mode == "search" else {}
        test = search_filter(filt)
        self._found = 0
        self._left = 1
        if mode == "search" and filt.get("content") and text.strip() not in ("", "*", "*.*"):
            self._left = 2
            self.cjob = ContentJob(roots, text.strip(), hidden, test, parent=self)
            self.cjob.found.connect(self.add)
            self.cjob.done.connect(self._done)
            self.cjob.start()
        tags = mode == "search" and self.ex.cfg["searchTags"] and not any(is_network(r) for r in roots)
        self.job = WalkJob(roots, match, hidden, parent=self, test=test, tags=tags)
        self.job.found.connect(self.add)
        self.job.done.connect(self._done)
        self.job.start()

    def _done(self, n):
        self._left = getattr(self, "_left", 1) - 1
        if self._left > 0:
            self._found = getattr(self, "_found", 0) + n
            return
        self.job = None
        self.cjob = None
        if self.mode == GALLERY:
            self.ex.update_status()
            return
        n = len(self.items)
        txt = self.note.text().replace(" …", "")
        self.note.setText(f"{txt}: {n} Ergebnis" + ("" if n == 1 else "se") + (" (Grenze erreicht)" if n >= 5000 else ""))
        self.ex.update_status()

    def fill_start(self):
        """Startseite wie bei Windows 11: Angeheftet, Favoriten, Zuletzt verwendet – als Gruppen."""
        ex = self.ex
        loc = QStandardPaths.writableLocation
        std = [loc(x) for x in (QStandardPaths.DesktopLocation, QStandardPaths.DownloadLocation,
                                QStandardPaths.DocumentsLocation, QStandardPaths.PicturesLocation,
                                QStandardPaths.MusicLocation, QStandardPaths.MoviesLocation)]
        pinned = [p for p in std if p and p != HOME and os.path.isdir(p)] + [p for p in ex.pinned() if p not in std]
        favs = [p for p in ex.cfg.list("favorites") if os.path.lexists(p)]
        recent = [p for p, _t in recent_files(60)] if ex.cfg["recentTrack"] else []
        recent = [p for p in recent if p not in favs][:25]
        for title, paths in (("Angeheftet", pinned), ("Favoriten", favs), ("Zuletzt verwendet", recent)):
            head = QStandardItem(f"{title}  ({len(paths)})")
            f = head.font()
            f.setBold(True)
            head.setFont(f)
            head.setEditable(False)
            head.setSelectable(False)
            row = [head] + [QStandardItem("") for _ in range(3)]
            for it in row[1:]:
                it.setEditable(False)
                it.setSelectable(False)
            self.model.appendRow(row)
            self.add(paths, keep_order=True, parent=head)
            if not paths:
                hint = QStandardItem("Favoriten: Rechtsklick auf eine Datei ▸ „Zu Favoriten hinzufügen“" if title == "Favoriten"
                                     else "Noch nichts da")
                hint.setEditable(False)
                hint.setSelectable(False)
                hint.setForeground(QColor(ex.colors.get("textDim", "#999")))
                head.appendRow([hint] + [QStandardItem("") for _ in range(3)])
        for r in range(self.filter.rowCount()):
            self.tree.setFirstColumnSpanned(r, QModelIndex(), True)
            self.tree.expand(self.filter.index(r, 0))

    def add(self, paths, keep_order=False, parent=None):
        loc = LOCALE
        for i, p in enumerate(paths):
            if p in self.items:
                continue
            fi = QFileInfo(p)
            name = QStandardItem(fi.fileName() or p)
            name.setData(p, PATH_ROLE)
            name.setData(name_sort_text(fi.fileName(), fi.isDir()) if not keep_order else i, SORT_ROLE)
            name.setToolTip(p)
            if self._use_thumb(p):
                pm = self.ex.thumbs.get(p)
                name.setIcon(QIcon(pm) if pm else self.icons.icon(fi))
            else:
                name.setIcon(self.icons.icon(fi))
            folder = QStandardItem(title_for(fi.path()) if fi.path() == HOME else fi.path().replace(HOME, "~", 1))
            folder.setData(fi.path().lower(), SORT_ROLE)
            mod = QStandardItem(loc.toString(fi.lastModified(), "dd.MM.yyyy HH:mm"))
            mod.setData(fi.lastModified().toSecsSinceEpoch(), SORT_ROLE)
            size = QStandardItem("" if fi.isDir() else human_size(fi.size()))
            size.setData(-1 if fi.isDir() else fi.size(), SORT_ROLE)
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row = [name, folder, mod, size]
            for it in row:
                it.setEditable(False)
            (parent or self.model).appendRow(row)
            self.items[p] = name
        self.ex.update_status()

    def add_trash(self, entries):
        loc = LOCALE
        for e in entries:
            p = e["path"]
            if p in self.items:
                continue
            fi = QFileInfo(p)
            name = QStandardItem(e["name"])
            name.setData(p, PATH_ROLE)
            name.setData(name_sort_text(e["name"], fi.isDir()), SORT_ROLE)
            name.setToolTip(e["orig"] or p)
            name.setIcon(self.icons.icon(fi))
            od = os.path.dirname(e["orig"]) if e["orig"] else ""
            folder = QStandardItem(od.replace(HOME, "~", 1) if od.startswith(HOME) else od)
            folder.setData(od.lower(), SORT_ROLE)
            dt = QDateTime.fromString(e["date"], Qt.ISODate)
            mod = QStandardItem(loc.toString(dt, "dd.MM.yyyy HH:mm") if dt.isValid() else e["date"])
            mod.setData(dt.toSecsSinceEpoch() if dt.isValid() else 0, SORT_ROLE)
            size = QStandardItem("" if fi.isDir() else human_size(fi.size()))
            size.setData(-1 if fi.isDir() else fi.size(), SORT_ROLE)
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row = [name, folder, mod, size]
            for it in row:
                it.setEditable(False)
            self.model.appendRow(row)
            self.items[p] = name
        self.ex.update_status()

    def _watch_trash(self):
        """Papierkörbe beobachten – Änderungen (auch aus Dolphin) erscheinen sofort."""
        if not hasattr(self, "trash_watch"):
            self.trash_watch = QFileSystemWatcher(self)
            self.trash_timer = QTimer(self)
            self.trash_timer.setSingleShot(True)
            self.trash_timer.setInterval(300)
            self.trash_timer.timeout.connect(self._trash_changed)
            self.trash_watch.directoryChanged.connect(lambda *_: self.trash_timer.start())
        dirs = [os.path.join(t, "info") for t, _ in all_trash_dirs() if os.path.isdir(os.path.join(t, "info"))]
        old = self.trash_watch.directories()
        if old:
            self.trash_watch.removePaths(old)
        if dirs:
            self.trash_watch.addPaths(dirs)

    def _trash_changed(self):
        if self.mode == TRASH and self.ex.current == TRASH:
            sel = set(self.selected_paths())
            self.clear()
            self.mode = TRASH
            self.add_trash(trash_entries())
            if sel:
                v = self.view()
                for r in range(self.filter.rowCount()):
                    idx = self.filter.index(r, 0)
                    if self.model.item(self.filter.mapToSource(idx).row(), 0).data(PATH_ROLE) in sel:
                        v.selectionModel().select(idx, QItemSelectionModel.Select | QItemSelectionModel.Rows)
        self.ex.update_trash_icon_only()

    def _thumb(self, path):
        it = self.items.get(path)
        if it is not None and self._use_thumb(path):
            pm = self.ex.thumbs.peek(path)
            if pm:
                it.setIcon(QIcon(pm))

    def _activated(self, idx):
        p = self.filter.mapToSource(idx)
        it = self.model.itemFromIndex(p.siblingAtColumn(0))
        path = it.data(PATH_ROLE) if it is not None else None
        if path:
            self.ex.open_path(path)

    def selected_paths(self):
        v = self.view()
        rows = v.selectionModel().selectedRows(0) if v is self.tree else v.selectionModel().selectedIndexes()
        out = []
        for idx in rows:
            it = self.model.itemFromIndex(self.filter.mapToSource(idx).siblingAtColumn(0))
            path = it.data(PATH_ROLE) if it is not None else None
            if path and path not in out:
                out.append(path)
        return out

    def count(self):
        if self.mode == START:
            return len(self.items)
        return self.filter.rowCount()

    def prune(self):
        """Gelöschte oder verschobene Einträge entfernen."""
        if getattr(self, "_busy", False):
            return
        self._busy = True
        try:
            self._prune()
        finally:
            self._busy = False

    def _prune(self):
        if self.mode == START:
            return
        for r in reversed(range(self.model.rowCount())):
            p = self.model.item(r, 0).data(PATH_ROLE)
            if p and not os.path.lexists(p):
                self.items.pop(p, None)
                self.model.removeRow(r)


# ── Zusätzliche Ansichten: Galerie, Spalten, Zeitleiste ────────────────────

class GalleryView(QWidget):
    """Großes Bild oben, Vorschaubilder als Leiste darunter (Pfeiltasten/Mausrad blättern, Doppelklick öffnet)."""

    def __init__(self, ex):
        super().__init__()
        self.ex = ex
        self.setObjectName("galleryview")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.big = PreviewPane()
        self.big.setObjectName("gallerybig")
        lay.addWidget(self.big, 1)
        v = self.list_view = QListView()
        v.setObjectName("icons")
        ex._setup_view(v)
        v.setViewMode(QListView.IconMode)
        v.setFlow(QListView.LeftToRight)
        v.setWrapping(False)
        v.setMovement(QListView.Static)
        v.setIconSize(QSize(96, 96))
        v.setGridSize(QSize(124, 132))
        v.setFixedHeight(150)
        v.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        v.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.setTextElideMode(Qt.ElideMiddle)
        v.selectionModel().currentChanged.connect(lambda *_: self._show_current())
        v.viewport().installEventFilter(self)
        lay.addWidget(v)

    def zoom(self, up):
        v = self.list_view
        s = max(48, min(192, v.iconSize().width() + (16 if up else -16)))
        v.setIconSize(QSize(s, s))
        v.setGridSize(QSize(s + 28, s + 36))
        v.setFixedHeight(s + 54)

    def load(self, ex):
        if ex.current in VIRTUAL or ex.current == THIS_PC:
            return
        self.list_view.setRootIndex(ex.details.rootIndex())
        ex.proxy.thumbnails = ex.cfg["thumbnails"] and (ex.cfg["netThumbnails"] or not is_network(ex.current))
        QTimer.singleShot(0, self._select_first)

    def _select_first(self):
        v = self.list_view
        root = v.rootIndex()
        if v.currentIndex().isValid() and v.currentIndex().parent() == root:
            self._show_current()
            return
        model = v.model()
        for r in range(model.rowCount(root)):
            idx = model.index(r, 0, root)
            if not self.ex.fs.isDir(self.ex.proxy.mapToSource(idx)):
                v.setCurrentIndex(idx)
                return
        self.big.show_paths([])

    def _show_current(self):
        idx = self.list_view.currentIndex()
        if not idx.isValid():
            self.big.show_paths([])
            return
        src = self.ex.proxy.mapToSource(idx)
        self.big.show_paths([self.ex.fs.filePath(src)], self.ex.fs.fileIcon(src))

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Wheel and not ev.modifiers():
            v = self.list_view
            step = -1 if ev.angleDelta().y() > 0 else 1
            idx = v.currentIndex()
            nxt = idx.sibling(idx.row() + step, 0) if idx.isValid() else v.model().index(0, 0, v.rootIndex())
            if nxt.isValid():
                v.setCurrentIndex(nxt)
                v.scrollTo(nxt)
            return True
        return False


class ColumnsView(QColumnView):
    """Spalten wie im macOS-Finder: jeder Unterordner öffnet sich als neue Spalte rechts daneben."""

    def __init__(self, ex):
        super().__init__()
        self.ex = ex
        self.list_view = self
        self.setObjectName("columns")
        self.setModel(ex.proxy)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setResizeGripsVisible(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: ex.context_menu(self, pos))
        self.doubleClicked.connect(self._activated)
        self.info = PreviewPane()
        self.info.setMinimumWidth(240)
        self.setPreviewWidget(self.info)
        self.updatePreviewWidget.connect(self._preview)
        self.selectionModel().selectionChanged.connect(ex.selection_changed)
        self.selectionModel().currentChanged.connect(self._follow)
        self.setColumnWidths([260] * 8)

    def load(self, ex):
        if ex.current in VIRTUAL or ex.current == THIS_PC:
            return
        self.setRootIndex(ex.details.rootIndex())

    def _activated(self, idx):
        path = self.ex.fs.filePath(self.ex.proxy.mapToSource(idx))
        if not os.path.isdir(path):
            open_file(path)

    def _preview(self, idx):
        src = self.ex.proxy.mapToSource(idx)
        self.info.show_paths([self.ex.fs.filePath(src)], self.ex.fs.fileIcon(src))

    def _follow(self, idx, _prev=None):
        """Adressleiste folgt der zuletzt gewählten Spalte (ohne den Ordner zu wechseln)."""
        if not idx.isValid():
            return
        path = self.ex.fs.filePath(self.ex.proxy.mapToSource(idx))
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        if folder:
            self.ex.crumb.set_path(folder)

    def selected_paths(self):
        seen, out = set(), []
        for idx in self.selectionModel().selectedIndexes():
            if idx.column() != 0:
                continue
            p = self.ex.fs.filePath(self.ex.proxy.mapToSource(idx))
            if p and p not in seen:
                seen.add(p)
                out.append(p)
        return out


class _TimelineList(QListWidget):
    def mimeData(self, items):
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(it.data(PATH_ROLE)) for it in items if it.data(PATH_ROLE)])
        return md

    def mimeTypes(self):
        return ["text/uri-list"]


class TimelineView(QWidget):
    """Zeitleiste: Dateien nach Datum gruppiert (Heute, Gestern, Woche, Monate, Jahre) mit großen Vorschaubildern,
    Überschrift bleibt beim Scrollen oben stehen, rechts eine Sprungleiste."""

    THUMB = 150

    def __init__(self, ex):
        super().__init__()
        self.ex = ex
        self.items = {}
        self.headers = []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(0)
        v = self.list_view = _TimelineList()
        v.setObjectName("icons")
        v.setViewMode(QListView.IconMode)
        v.setResizeMode(QListView.Adjust)
        v.setMovement(QListView.Static)
        v.setFlow(QListView.LeftToRight)
        v.setWrapping(True)
        v.setSpacing(6)
        v.setUniformItemSizes(False)
        v.setIconSize(QSize(self.THUMB, self.THUMB))
        v.setWordWrap(True)
        v.setTextElideMode(Qt.ElideMiddle)
        v.setSelectionMode(QAbstractItemView.ExtendedSelection)
        v.setDragEnabled(True)
        v.setDragDropMode(QAbstractItemView.DragOnly)
        v.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        v.setContextMenuPolicy(Qt.CustomContextMenu)
        v.customContextMenuRequested.connect(lambda pos: ex.context_menu(v, pos))
        v.itemDoubleClicked.connect(self._open)
        v.itemSelectionChanged.connect(ex.selection_changed)
        v._band = RubberBand(v)
        v.viewport().installEventFilter(ex)
        v.verticalScrollBar().valueChanged.connect(self._sticky)
        self.sticky = QLabel(v.viewport())
        self.sticky.setObjectName("timelinehead")
        self.sticky.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.sticky.hide()
        ll.addWidget(v)
        lay.addWidget(left, 1)
        j = self.jump = QListWidget()
        j.setObjectName("timelinejump")
        j.setFixedWidth(110)
        j.setFrameShape(QFrame.NoFrame)
        j.itemClicked.connect(lambda it: self._jump(it.data(Qt.UserRole)))
        lay.addWidget(j)
        ex.thumbs.updated.connect(self._thumb)

    def load(self, ex):
        if ex.current in VIRTUAL or ex.current == THIS_PC:
            return
        v = self.list_view
        v.clear()
        self.items, self.headers = {}, []
        self.jump.clear()
        entries = []
        try:
            with os.scandir(ex.current) as it:
                for e in it:
                    if (e.name.startswith(".") and not ex.cfg["showHidden"]) or e.is_dir(follow_symlinks=False):
                        continue
                    try:
                        entries.append((e.stat().st_mtime, e.path, e.name))
                    except OSError:
                        pass
        except OSError:
            pass
        entries.sort(reverse=True)
        icons = ex.icon_provider
        width = max(400, v.viewport().width() - 24)
        last = None
        for mtime, path, name in entries[:5000]:
            dt = QDateTime.fromSecsSinceEpoch(int(mtime))
            label = self._label(dt)
            if label != last:
                h = QListWidgetItem(label)
                h.setFlags(Qt.NoItemFlags)
                f = h.font()
                f.setBold(True)
                f.setPointSizeF(f.pointSizeF() * 1.15)
                h.setFont(f)
                h.setSizeHint(QSize(width, 38))
                h.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                h.setData(Qt.UserRole + 50, True)
                v.addItem(h)
                self.headers.append(h)
                j = QListWidgetItem(label)
                j.setData(Qt.UserRole, len(self.headers) - 1)
                self.jump.addItem(j)
                last = label
            it = QListWidgetItem(name)
            it.setData(PATH_ROLE, path)
            it.setToolTip(path)
            it.setSizeHint(QSize(self.THUMB + 24, self.THUMB + 44))
            pm = ex.thumbs.get(path) if ex.cfg["thumbnails"] and name.rsplit(".", 1)[-1].lower() in THUMB_SUFFIXES else None
            it.setIcon(QIcon(pm) if pm else icons.icon(QFileInfo(path)))
            v.addItem(it)
            self.items[path] = it
        QTimer.singleShot(0, self._sticky)

    def zoom(self, up):
        self.THUMB = max(72, min(256, self.THUMB + (24 if up else -24)))
        v = self.list_view
        v.setIconSize(QSize(self.THUMB, self.THUMB))
        for it in self.items.values():
            it.setSizeHint(QSize(self.THUMB + 24, self.THUMB + 44))
        v.doItemsLayout()

    @staticmethod
    def _label(dt):
        today = QDate.currentDate()
        d = dt.date()
        if d == today:
            return "Heute"
        if d == today.addDays(-1):
            return "Gestern"
        if d >= today.addDays(-(today.dayOfWeek() - 1)):
            return "Diese Woche"
        if d.year() == today.year() and d.month() == today.month():
            return "Diesen Monat"
        if d.year() == today.year():
            return LOCALE.toString(d, "MMMM")
        return LOCALE.toString(d, "MMMM yyyy")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        w = max(400, self.list_view.viewport().width() - 24)
        for h in self.headers:
            h.setSizeHint(QSize(w, 38))
        self._sticky()

    def _thumb(self, path):
        it = self.items.get(path)
        if it is not None:
            pm = self.ex.thumbs.peek(path)
            if pm:
                it.setIcon(QIcon(pm))

    def _open(self, it):
        p = it.data(PATH_ROLE)
        if p:
            self.ex.open_path(p)

    def _jump(self, i):
        if 0 <= i < len(self.headers):
            self.list_view.scrollToItem(self.headers[i], QAbstractItemView.PositionAtTop)

    def _sticky(self, *_):
        """Überschrift der obersten sichtbaren Gruppe oben festhalten."""
        v = self.list_view
        cur = None
        for h in self.headers:
            if v.visualItemRect(h).top() <= 2:
                cur = h
            else:
                break
        if cur is None or v.visualItemRect(cur).bottom() > 0:
            self.sticky.hide()
            return
        c = self.ex.pane_colors if hasattr(self.ex, "pane_colors") else self.ex.colors
        self.sticky.setText("  " + cur.text())
        self.sticky.setStyleSheet(f"background: {c['base'] if c['base'] != 'transparent' else c['window']}; "
                                  f"color: {c['text']}; font-weight: bold; padding: 6px 4px;")
        self.sticky.setGeometry(0, 0, v.viewport().width(), 34)
        self.sticky.show()
        self.sticky.raise_()
        for i in range(self.jump.count()):
            self.jump.item(i).setSelected(self.headers[self.jump.item(i).data(Qt.UserRole)] is cur)

    def selected_paths(self):
        return [it.data(PATH_ROLE) for it in self.list_view.selectedItems() if it.data(PATH_ROLE)]


class DrivesPage(QWidget):
    open_drive = Signal(str, bool)  # Pfad, neuer Tab

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("drivespage")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(2)
        self.lists = {}
        # Persönliche Ordner (wie „Ordner“ bei Windows 11) – abschaltbar
        self.folder_head = QLabel("Ordner")
        self.folder_head.setObjectName("section")
        fl = self.folder_list = QListWidget()
        fl.setObjectName("pcfolders")
        fl.setViewMode(QListView.IconMode)
        fl.setResizeMode(QListView.Adjust)
        fl.setMovement(QListView.Static)
        fl.setWrapping(True)
        fl.setIconSize(QSize(56, 56))
        fl.setGridSize(QSize(120, 100))
        fl.setUniformItemSizes(True)
        fl.setWordWrap(True)
        fl.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        fl.setContextMenuPolicy(Qt.CustomContextMenu)
        fl.customContextMenuRequested.connect(self._folder_menu)
        fl.itemDoubleClicked.connect(lambda it: None if win.cfg["singleClick"] else self._open_folder(it))
        fl.itemClicked.connect(lambda it: self._open_folder(it) if win.cfg["singleClick"] else None)
        fl.installEventFilter(self)
        fl.viewport().installEventFilter(self)
        lay.addWidget(self.folder_head)
        lay.addWidget(fl)
        for key, label in (("local", "Geräte und Laufwerke"), ("net", "Netzlaufwerke")):
            head = QLabel(label)
            head.setObjectName("section")
            lst = QListWidget()
            lst.setObjectName("drives")
            lst.setViewMode(QListView.IconMode)
            lst.setResizeMode(QListView.Adjust)
            lst.setMovement(QListView.Static)
            lst.setWrapping(True)
            lst.setGridSize(QSize(330, 84))
            lst.setUniformItemSizes(True)
            lst.setItemDelegate(DriveDelegate(win))
            lst.setMouseTracking(True)
            lst.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            lst.setContextMenuPolicy(Qt.CustomContextMenu)
            lst.customContextMenuRequested.connect(lambda pos, l=lst: self._menu(l, pos))
            lst.itemDoubleClicked.connect(lambda it: None if win.cfg["singleClick"] else self._open(it))
            lst.itemClicked.connect(lambda it: self._open(it) if win.cfg["singleClick"] else None)
            lst.installEventFilter(self)
            lst.viewport().installEventFilter(self)
            lay.addWidget(head)
            lay.addWidget(lst)
            self.lists[key] = (head, lst)
        lay.addStretch(1)
        # Rahmen aufziehen und mehrere markieren; Dateien auf Ordner/Laufwerke ziehen
        for lst in self.all_lists():
            lst.setSelectionMode(QAbstractItemView.ExtendedSelection)
            lst.setAcceptDrops(True)
            lst.viewport().setAcceptDrops(True)
            lst._band = RubberBand(lst)
            lst.itemSelectionChanged.connect(lambda l=lst: self._exclusive(l))

    def all_lists(self):
        return [self.folder_list] + [lst for _h, lst in self.lists.values()]

    def _exclusive(self, lst):
        """Neue Auswahl ohne Strg in einer Liste hebt die Auswahl in den anderen Listen auf."""
        if QGuiApplication.keyboardModifiers() & (Qt.ControlModifier | Qt.ShiftModifier) or not lst.selectedItems():
            return
        for other in self.all_lists():
            if other is not lst and other.selectedItems():
                other.blockSignals(True)
                other.clearSelection()
                other.blockSignals(False)

    def selected_roots(self):
        out = []
        for it in self.folder_list.selectedItems():
            out.append(it.data(Qt.UserRole))
        for _h, lst in self.lists.values():
            for it in lst.selectedItems():
                d = it.data(DRIVE_ROLE)
                if d and d.get("root"):
                    out.append(d["root"])
        return [p for p in out if p]

    def _item_path(self, lst, it):
        if it is None:
            return None
        if lst is self.folder_list:
            return it.data(Qt.UserRole)
        d = it.data(DRIVE_ROLE)
        return d.get("root") if d else None

    def _fill_folders(self, match=lambda n: True):
        fl = self.folder_list
        fl.clear()
        show = self.win.cfg["pcFolders"]
        if show:
            loc = lambda k: QStandardPaths.writableLocation(k)
            for name, key, icon in (("Desktop", QStandardPaths.DesktopLocation, "user-desktop"),
                                    ("Dokumente", QStandardPaths.DocumentsLocation, "folder-documents"),
                                    ("Downloads", QStandardPaths.DownloadLocation, "folder-download"),
                                    ("Bilder", QStandardPaths.PicturesLocation, "folder-pictures"),
                                    ("Musik", QStandardPaths.MusicLocation, "folder-music"),
                                    ("Videos", QStandardPaths.MoviesLocation, "folder-videos")):
                path = loc(key)
                if not path or not os.path.isdir(path) or os.path.abspath(path) == HOME or not match(name):
                    continue
                it = QListWidgetItem(theme_icon(icon, "folder"), name)
                it.setData(Qt.UserRole, path)
                it.setToolTip(path)
                fl.addItem(it)
        visible = show and fl.count() > 0
        self.folder_head.setVisible(visible)
        fl.setVisible(visible)
        self._fit(fl)

    def _open_folder(self, it, new_tab=False):
        path = it.data(Qt.UserRole)
        if path:
            self.open_drive.emit(path, new_tab)

    def _folder_menu(self, pos):
        it = self.folder_list.itemAt(pos)
        if not it:
            return
        path = it.data(Qt.UserRole)
        m = round_menu(QMenu(self))
        m.setObjectName("ctx")
        m.addAction(theme_icon("document-open"), "Öffnen", lambda: self._open_folder(it))
        m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self._open_folder(it, True))
        m.addAction(theme_icon("window-new"), "In neuem Fenster öffnen", lambda: self.win.new_window(path))
        m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", lambda: self.win.open_terminal(path))
        m.addSeparator()
        m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.win.properties([path]))
        m.exec(self.folder_list.viewport().mapToGlobal(pos))

    def fill(self, pattern=""):
        drives = drive_list()
        match = name_matcher(pattern)
        self._fill_folders(match)
        for key, (head, lst) in self.lists.items():
            lst.setGridSize(QSize(330, 76 + self.win.cfg["barHeight"]))
            lst.clear()
            items = [d for d in drives if d["net"] == (key == "net") and match(d["name"])]
            if key == "local" and self.win.cfg["showUnmounted"]:
                items += [d for d in unmounted_partitions() if match(d["name"])]
            for d in items:
                it = QListWidgetItem(d["name"])
                it.setData(DRIVE_ROLE, d)
                used = d["total"] - d["free"]
                pct = int(round(100 * used / d["total"])) if d["total"] else 0
                if d.get("unmounted"):
                    it.setToolTip(f"{d['dev']}  ({d['fs']}){'  ·  ' + d['model'] if d.get('model') else ''}\n"
                                  f"Größe: {human_size(d['total'])}\nNicht eingehängt – öffnen hängt das Laufwerk ein")
                else:
                    it.setToolTip(f"{d['root']}  ({d['fs']})\nBelegt: {human_size(used)} ({pct} %)\nFrei: {human_size(d['free'])}\n"
                                  f"Gesamt: {human_size(d['total'])}")
                lst.addItem(it)
            head.setVisible(bool(items))
            lst.setVisible(bool(items))
            self._fit(lst)
        return sum(1 for d in drives if match(d["name"]))

    def _fit(self, lst):
        if not lst.count():
            return
        per_row = max(1, (lst.viewport().width() or self.width() - 28) // lst.gridSize().width())
        rows = (lst.count() + per_row - 1) // per_row
        lst.setFixedHeight(rows * lst.gridSize().height() + 6)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit(self.folder_list)
        for _head, lst in self.lists.values():
            self._fit(lst)

    def _open(self, it, new_tab=False):
        d = it.data(DRIVE_ROLE)
        if d and d.get("unmounted"):
            self.win.mount_device(d["dev"], new_tab)
        elif d:
            self.open_drive.emit(d["root"], new_tab)

    def _menu(self, lst, pos):
        it = lst.itemAt(pos)
        if not it:
            return
        d = it.data(DRIVE_ROLE)
        if not it.isSelected():
            lst.clearSelection()
            it.setSelected(True)
        roots = self.selected_roots()
        if len(roots) > 1:
            m = QMenu(self)
            m.addAction(theme_icon("tab-new"), f"{len(roots)} in neuen Tabs öffnen",
                        lambda: [self.open_drive.emit(r, True) for r in roots])
            m.addSeparator()
            m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.win.properties(roots))
            m.exec(lst.viewport().mapToGlobal(pos))
            return
        m = QMenu(self)
        if d.get("unmounted"):
            m.addAction(theme_icon("media-mount", "drive-harddisk"), "Einhängen und öffnen", lambda: self._open(it))
            m.addAction(theme_icon("tab-new"), "Einhängen, in neuem Tab öffnen", lambda: self._open(it, True))
            m.addAction(theme_icon("media-mount", "drive-harddisk"), "Nur einhängen",
                        lambda: self.win.mount_device(d["dev"], None))
            m.exec(lst.viewport().mapToGlobal(pos))
            return
        m.addAction(theme_icon("document-open"), "Öffnen", lambda: self._open(it))
        m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self._open(it, True))
        m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", lambda: self.win.open_terminal(d["root"]))
        if d.get("eject") and d.get("dev"):
            m.addSeparator()
            m.addAction(theme_icon("media-eject"), "Auswerfen", lambda: self.win.eject_device(d["dev"], d["root"]))
        m.addSeparator()
        m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.win.properties([d["root"]]))
        m.exec(lst.viewport().mapToGlobal(pos))

    def clear_all(self):
        for lst in self.all_lists():
            if lst.selectedItems():
                lst.clearSelection()
        self.win.update_status()

    def mousePressEvent(self, e):
        """Klick auf den Seitenhintergrund (zwischen/neben den Bereichen) hebt die Markierung auf –
        Ziehen von dort zieht einen Rahmen über die ganze Seite (alle Bereiche)."""
        if e.button() == Qt.LeftButton:
            add = bool(e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))
            if not add:
                self.clear_all()
            self._pband = {"start": e.position().toPoint(), "active": False, "add": add,
                           "before": {id(l): {l.row(i) for i in l.selectedItems()} for l in self.all_lists()}}
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        pb = getattr(self, "_pband", None)
        if pb is None or not (e.buttons() & Qt.LeftButton):
            return super().mouseMoveEvent(e)
        pos = e.position().toPoint()
        if not pb["active"]:
            if (pos - pb["start"]).manhattanLength() < QApplication.startDragDistance():
                return
            pb["active"] = True
            if not hasattr(self, "_pover"):
                self._pover = _BandOverlay(self)
            self._pover.show()
            self._pover.raise_()
        r = QRect(pb["start"], pos).normalized()
        self._pover.setGeometry(r.intersected(self.rect()))
        self._pover.update()
        # in allen Bereichen markieren, was der Rahmen schneidet
        for lst in self.all_lists():
            if not lst.isVisible():
                continue
            before = pb["before"].get(id(lst), set()) if pb["add"] else set()
            off = lst.viewport().mapTo(self, QPoint(0, 0))
            lst.blockSignals(True)
            for row in range(lst.count()):
                vr = lst.visualItemRect(lst.item(row)).translated(off)
                want = vr.intersects(r) or row in before
                if lst.item(row).isSelected() != want:
                    lst.item(row).setSelected(want)
            lst.blockSignals(False)
            lst.viewport().update()
        self.win.update_status()
        e.accept()

    def mouseReleaseEvent(self, e):
        pb = getattr(self, "_pband", None)
        self._pband = None
        if pb is not None and pb["active"]:
            self._pover.hide()
            self.win.update_status()
            e.accept()
            return
        super().mouseReleaseEvent(e)

    def eventFilter(self, obj, ev):
        fl = self.folder_list
        t = ev.type()
        if t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and ev.button() == Qt.LeftButton:
            lst = next((l for l in self.all_lists() if obj is l.viewport()), None)
            if lst is not None:
                pos = ev.position().toPoint()
                if t == QEvent.MouseButtonPress:
                    self._empty_press = (lst, pos) if lst.itemAt(pos) is None else None
                else:
                    ep, self._empty_press = getattr(self, "_empty_press", None), None
                    if (ep and ep[0] is lst and (pos - ep[1]).manhattanLength() < 5 and lst.itemAt(pos) is None
                            and not (ev.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier))):
                        QTimer.singleShot(0, self.clear_all)   # Klick ins Leere einer Kachelfläche
        if t in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop, QEvent.DragLeave):
            lst = next((l for l in self.all_lists() if obj is l.viewport()), None)
            if lst is not None:
                if t == QEvent.DragLeave:
                    self.win.hide_drag_hint()
                    return False
                it = lst.itemAt(ev.position().toPoint())
                path = self._item_path(lst, it)
                md = ev.mimeData()
                ok = bool(path) and os.path.isdir(path) and can_accept_drop(md)
                if not ok:
                    self.win.hide_drag_hint()
                    if t == QEvent.DragEnter and can_accept_drop(md):
                        ev.acceptProposedAction()      # weiterziehen erlauben, bis ein Ziel darunter ist
                    else:
                        ev.ignore()
                    return True
                action = self.win.drop_action_for(md, path)
                if not (ev.possibleActions() & action):
                    action = Qt.CopyAction
                if t == QEvent.Drop:
                    self.win.hide_drag_hint()
                    self.win.handle_drop(md, path)
                    ev.setDropAction(action)
                    ev.accept()
                    return True
                lst.setCurrentItem(it)
                ev.setDropAction(action)
                ev.accept()
                self.win.show_drag_hint(action, path, obj, ev.position().toPoint())
                return True
        if obj is fl and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            if fl.currentItem():
                self._open_folder(fl.currentItem())
            return True
        if obj is fl.viewport() and ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.MiddleButton:
            it = fl.itemAt(ev.position().toPoint())
            if it:
                self._open_folder(it, True)
            return True
        for _head, lst in self.lists.values():
            if obj is lst and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter):
                if lst.currentItem():
                    self._open(lst.currentItem())
                return True
            if obj is lst.viewport() and ev.type() == QEvent.MouseButtonRelease and ev.button() == Qt.MiddleButton:
                it = lst.itemAt(ev.position().toPoint())
                if it:
                    self._open(it, True)
                return True
        return super().eventFilter(obj, ev)


# ── Optionen ──────────────────────────────────────────────────────────────────

class ColorButton(QPushButton):
    """Farbknopf für die Optionen: zeigt die Farbe, öffnet den Farbwähler; leer = Standard."""
    changed = Signal(str)

    def __init__(self, value="", default_label="Standard", alpha=False, default_color=None):
        super().__init__()
        self.value, self.default_label, self.alpha = value, default_label, alpha
        self.default_color = default_color       # Farbe, die „Standard“ bedeutet (None = ohne Farbe)
        self.clicked.connect(self._pick)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda _p: self.set_value(""))
        self.setToolTip("Klicken: Farbe wählen · Rechtsklick: zurück auf Standard")
        self._update()

    def set_value(self, v):
        self.value = v or ""
        self._update()
        self.changed.emit(self.value)

    @staticmethod
    def _swatch(color):
        """Farbfeld; ohne Farbe ein leeres Feld mit Schrägstrich („ohne“)."""
        pm = QPixmap(16, 16)
        pm.fill(Qt.transparent)
        pp = QPainter(pm)
        pp.setRenderHint(QPainter.Antialiasing)
        pp.setPen(QPen(QColor(128, 128, 128), 1))
        pp.setBrush(color if color is not None else Qt.NoBrush)
        pp.drawRoundedRect(QRectF(0.5, 0.5, 15, 15), 3, 3)
        if color is None:
            pp.setPen(QPen(QColor(200, 80, 80), 1.3))
            pp.drawLine(QPointF(3, 13), QPointF(13, 3))
        pp.end()
        return QIcon(pm)

    def _update(self):
        if self.value:
            c = qcolor(self.value)
            self.setIcon(self._swatch(c))
            self.setText(c.name().upper())
        else:
            d = self.default_color() if callable(self.default_color) else self.default_color
            self.setIcon(self._swatch(qcolor(d) if d else None))
            self.setText(self.default_label)

    def _pick(self):
        from PySide6.QtWidgets import QColorDialog
        start = qcolor(self.value) if self.value else QColor("#808080")
        opts = QColorDialog.ShowAlphaChannel if self.alpha else QColorDialog.ColorDialogOption(0)
        c = QColorDialog.getColor(start, self, "Farbe wählen", opts)
        if c.isValid():
            self.set_value(c.name(QColor.HexArgb) if self.alpha and c.alpha() < 255 else c.name())


class OptionsDialog(QDialog):
    """Optionen wie bei Windows: Änderungen sammeln, dann „Übernehmen“, „OK“ oder „Abbrechen“.
    Wahlweise Live-Vorschau – „Abbrechen“ stellt dann den alten Stand wieder her."""

    def __init__(self, win, page_name=None):
        # eigenständiges Fenster (minimierbar, eigener Taskleisten-Eintrag) statt Unterfenster des Explorers
        super().__init__(None)
        self.setWindowFlag(Qt.Window, True)
        self.setWindowIcon(win.windowIcon())
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.win = win
        cfg = win.cfg
        self.pending = {}
        self.snapshot = {}
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(150)
        self.preview_timer.timeout.connect(self.win.apply_settings)
        self.setWindowTitle("Optionen")
        self.setMinimumWidth(720)
        self.resize(760, 640)
        lay = QVBoxLayout(self)
        self.tabs = tabs = QTabWidget()
        tabs.setUsesScrollButtons(False)       # alle Reiter sichtbar (sonst lag „Über“ außerhalb)
        lay.addWidget(tabs)
        get = self.get

        def page():
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            w = QWidget()
            w.setObjectName("optpage")
            f = QFormLayout(w)
            f.setContentsMargins(18, 18, 18, 18)
            f.setVerticalSpacing(10)
            f.setHorizontalSpacing(18)
            area.setWidget(w)
            return area, f

        def combo(key, items):
            c = QComboBox()
            for value, label in items:
                c.addItem(label, value)
            c.setCurrentIndex(max(0, c.findData(get(key))))
            c.currentIndexChanged.connect(lambda _=0, k=key, c=c: self.set(k, c.currentData()))
            return c

        def check(key, label):
            c = QCheckBox(label)
            c.setChecked(get(key))
            c.toggled.connect(lambda v, k=key: self.set(k, v))
            return c

        def slider(key, lo, hi, suffix=" px", step=1):
            row = QHBoxLayout()
            sl = QSlider(Qt.Horizontal)
            sl.setRange(lo, hi)
            sl.setSingleStep(step)
            sl.setPageStep(step * 4)
            sl.setValue(get(key))
            lab = QLabel(f"{get(key)}{suffix}")
            lab.setMinimumWidth(52)
            sl.valueChanged.connect(lambda v, k=key, l=lab: (l.setText(f"{v}{suffix}"), self.set(k, v)))
            row.addWidget(sl, 1)
            row.addWidget(lab)
            return row

        def spin(key, lo, hi, suffix=" px", step=1):
            sp = QSpinBox()
            sp.setRange(lo, hi)
            sp.setSingleStep(step)
            sp.setSuffix(suffix)
            sp.setValue(get(key))
            sp.setMaximumWidth(140)
            sp.valueChanged.connect(lambda v, k=key: self.set(k, v))
            return sp

        c0 = win.colors

        def theme_default(key):
            return {"barCustom": "#26a0da", "barFullColor": "#e5383b", "barWarnColor": "#e8912d",
                    "barBg": c0["fieldBorder"], "sliderTrack": c0["fieldBorder"], "sliderFill": c0["textDim"],
                    "sliderHandle": c0["text"], "searchFocusBg": c0["fieldFocus"], "addrFocusBg": c0["fieldFocus"],
                    "copyBarColor": c0.get("accent"), "copyFileBarColor": c0.get("accent"), "copyVerifyColor": "#6ccb5f",
                    "copyBarBg": c0["fieldBorder"], "copyGraphColor": c0.get("accent"),
                    "checkColor": c0.get("accent")}.get(key)

        def color(key, default_label="Standard", alpha=False):
            b = ColorButton(get(key), default_label, alpha, theme_default(key))
            b.setMaximumWidth(240)
            b.changed.connect(lambda v, k=key: self.set(k, v))
            return b

        def dim(text):
            lab = QLabel(text)
            lab.setWordWrap(True)
            lab.setObjectName("dim")
            return lab

        self.check, self.combo = check, combo

        # ── Darstellung ──
        w, f = page()
        theme_box = combo("theme", [("dark", "Dunkel"), ("light", "Hell"), ("system", "Wie das System")])
        f.addRow("Design:", theme_box)
        f.addRow("", check("listsLight", "Helle Listen bei dunklem Design (Seitenleiste, Dateiliste, Vorschau)"))

        def pick_accent(value, custom=None):
            if custom:
                self.set("accentCustom", custom)
                value = "custom"
            self.set("accent", value)
            acc_row.set_current(value)
        acc_row = SwatchRow([(k, v[0], v[1]) for k, v in ACCENTS.items()], get("accent"), pick_accent,
                            custom=lambda: get("accentCustom"))
        f.addRow("Akzentfarbe:", acc_row)

        def pick_bg(value, custom=None):
            value = custom or value
            if value == "light":
                theme_box.setCurrentIndex(theme_box.findData("light"))
            elif get("theme") != "dark":
                theme_box.setCurrentIndex(theme_box.findData("dark"))
            self.set("bgColor", "" if value == "light" else value)
            bg_row.set_current(value)
        cur_bg = "light" if get("theme") == "light" and not get("bgColor") else get("bgColor")
        bg_row = SwatchRow(BACKGROUNDS, cur_bg, pick_bg,
                           custom=lambda: get("bgColor") if get("bgColor") not in [v for v, _l, _c in BACKGROUNDS] else None)
        f.addRow("Hintergrund:", bg_row)
        f.addRow("Kontrollkästchen:", combo("checkStyle", [("fill", "Gefülltes Feld"), ("check", "Haken")]))
        f.addRow("", color("checkColor", "Akzentfarbe (Standard)"))
        nn = check("neonoteColors", "Farben von NeoNote übernehmen (Akzent und Hintergrund)")
        have_nn = any(neonote_colors())
        nn.setEnabled(have_nn or get("neonoteColors"))
        if not have_nn:
            nn.setToolTip("NeoNote-Einstellungen nicht gefunden")
        f.addRow("", nn)
        f.addRow("Symbole:", combo("iconTheme", [("auto", "Automatisch (Neo11, sonst Win11, wenn installiert)"), ("system", "Wie das System"),
                                                ("neo11", "Neo11 (flach)"), ("win11", "Win11"), ("breeze", "Breeze"), ("breeze-dark", "Breeze Dark")]))
        found = [t for t in installed_icon_themes() if t.lower().startswith("win11")]
        neo = [t for t in ("Neo11", "Neo11-Dark") if icon_theme_installed(t)]
        f.addRow("", dim(f"Aktiv: {QIcon.themeName()}   ·   Neo11 gefunden: {'ja' if neo else 'nein (Neo11-Icons ▸ install-neo11.sh)'}"
                         f"   ·   Win11 gefunden: {', '.join(found) if found else 'nein'}"))
        f.addRow("", check("neoNavIcons", "Eigene Neo11-Navigationssymbole statt Symbolpaket"))
        f.addRow("", check("monoSmallIcons", "Kleine Symbole als einfarbige Striche (Win11), statt farbig"))
        f.addRow("Neo11-Dateisymbole:", check("neoMediaIcons", "Audio und Video (blau, mit Formatkürzel)"))
        f.addRow("", check("neoImageIcons", "Bilder und Grafiken (türkis, mit Formatkürzel)"))
        f.addRow("Trennlinien:", check("dividers", "Linien unter der Befehlsleiste und neben der Navigation"))
        f.addRow("Titelleiste:", check("ownTitlebar", "Tabs in der Titelleiste wie Windows 11 (nach Neustart)"))
        f.addRow("Fensterecken:", check("roundCorners", "Abgerundet wie Windows 11 (nach Neustart)"))
        f.addRow("Eckenradius:", slider("cornerRadius", 2, 16))
        f.addRow("Transparenz:", check("glass", "Durchscheinende Fläche wie NeoNote (nach Neustart)"))
        f.addRow("Deckkraft:", slider("glassOpacity", 40, 100, " %"))
        f.addRow("", check("glassBlur", "Unschärfe dahinter (nach Neustart)"))
        f.addRow("Unschärfe über:", combo("glassBackend", [("wayland", "Wayland direkt (empfohlen)"),
                                                          ("xwayland", "XWayland (bisheriger Weg)")]))
        f.addRow("", dim(f"Aktiv: {QGuiApplication.platformName()} · KDE-Fenstereffekte "
                         f"{'gefunden' if kwindoweffects() else 'nicht gefunden'}"))
        f.addRow("", check("glassMenus", "Kontextmenüs ebenfalls durchscheinend"))
        f.addRow("Schriftgröße:", spin("fontSize", 8, 16, " pt"))
        f.addRow("Zeilenabstand:", combo("density", [("compact", "Kompakt"), ("normal", "Normal"), ("spacious", "Geräumig")]))
        f.addRow("Scrollbalken:", slider("scrollAlpha", 10, 90, " %"))
        f.addRow("Breite:", spin("scrollWidth", 3, 16))
        f.addRow("Breite beim Überfahren:", spin("scrollWidthHover", 3, 20))
        f.addRow("", check("scrollAlwaysWide", "Immer breit anzeigen"))
        f.addRow("", check("scrollAutoHide", "Nur beim Scrollen oder Überfahren einblenden"))
        f.addRow("", check("scrollOverlay", "Über dem Inhalt (ohne eigenen Streifen, wie Windows 11)"))
        tabs.addTab(w, "Darstellung")

        # ── Leisten: Tabs, Zahnrad, Suchfeld, Adressfeld ──
        w, f = page()
        f.addRow("Tab-Stil:", combo("tabStyle", [("merged", "Verschmolzen – aktiver Tab geht in die Leiste über (Windows 11)"),
                                                  ("tile", "Kachel (bisher)")]))
        f.addRow("Tabs – Eckenradius:", spin("tabRadius", 0, 16))
        f.addRow("Tab und Leisten:", combo("tabLook", [
            ("plain", "Alles eine Fläche – aktiver Tab mit hellem Text und Strich"),
            ("lift", "Tab und Leisten darunter leicht heller, oben die Fläche"),
            ("flat", "Eine Fläche – nur der Tab leicht heller"),
            ("dark", "Tabstreifen oben abgedunkelt (Windows 11)")]))
        f.addRow("Tabs – Breite min.:", spin("tabMinWidth", 60, 300))
        f.addRow("Breite max.:", spin("tabMaxWidth", 100, 500))
        f.addRow("Höhe:", spin("tabHeight", 24, 48))
        f.addRow("Schriftgröße:", combo("tabFont", [(0, "Wie überall")] + [(n, f"{n} pt") for n in range(8, 15)]))
        f.addRow("Schließen-✕:", combo("tabClose", [("always", "Immer"), ("hover", "Nur beim Überfahren"),
                                                     ("active", "Nur beim aktiven Tab")]))
        f.addRow("", check("tabIcons", "Symbol im Tab anzeigen"))
        f.addRow("", check("tabShrink", "Bei vielen Tabs schmaler werden (statt zu scrollen)"))
        f.addRow("", check("tabDrop", "Dateien auf einen Tab ziehen: Tab wechselt, Loslassen legt dort ab"))
        f.addRow("Zahnrad (Optionen):", combo("gearPos", [("cmdbar", "Rechts in der Befehlsleiste"),
                                                          ("title", "In der Titelleiste"), ("status", "Unten in der Statusleiste"),
                                                          ("off", "Ausblenden")]))
        f.addRow("Suchfeld – Lupe:", combo("searchIcon", [("neo", "Neo11 (modern)"), ("theme", "Aus dem Symbolpaket"),
                                                          ("off", "Ausblenden")]))
        f.addRow("Hintergrund:", color("searchBg", "Ohne (wie bisher)", True))
        f.addRow("Beim Hineinklicken:", color("searchFocusBg", "Standard", True))
        f.addRow("Rahmen:", color("searchBorder", "Ohne", True))
        f.addRow("Eckenradius:", spin("searchRadius", 0, 18))
        f.addRow("Adressfeld:", check("addrLikeSearch", "Wie das Suchfeld"))
        f.addRow("Hintergrund:", color("addrBg", "Ohne (wie bisher)", True))
        f.addRow("Beim Hineinklicken:", color("addrFocusBg", "Standard", True))
        f.addRow("Rahmen:", color("addrBorder", "Ohne", True))
        f.addRow("Eckenradius:", spin("addrRadius", 0, 18))
        f.addRow("Zoom-Regler – Schiene:", color("sliderTrack", "Standard", True))
        f.addRow("Gefüllter Teil:", color("sliderFill", "Wie die Knöpfe"))
        f.addRow("Griff:", color("sliderHandle", "Wie die Knöpfe"))
        f.addRow("Griffgröße:", spin("sliderHandleSize", 10, 24))
        f.addRow("Breite:", spin("sliderWidth", 80, 300))
        f.addRow("", check("sliderAll", "Gleicher Stil für alle Schieberegler (auch in den Optionen)"))
        f.addRow("", dim("Farbknöpfe: Klick wählt eine Farbe (mit Deckkraft), Rechtsklick setzt auf Standard zurück."))
        tabs.addTab(w, "Leisten")

        # ── Seitenleiste ──
        w, f = page()
        f.addRow("Abstand zwischen Bereichen:", slider("sidebarGap", 0, 48))
        f.addRow("Abstand oben:", slider("sidebarTop", 0, 48))
        f.addRow("Abstand links:", slider("sidebarLeft", 0, 32))
        f.addRow("Abstand unten:", slider("sidebarBottom", 0, 48))
        f.addRow("Zeilenhöhe:", combo("sidebarRow", [(0, "Wie Zeilenabstand")] + [(n, f"{n} px") for n in range(22, 46, 2)]))
        f.addRow("", check("sidebarLines", "Trennlinien zwischen den Bereichen"))
        f.addRow("Bereiche:", check("showQuick", "Schnellzugriff"))
        f.addRow("", check("startPage", "Start (angeheftete Ordner, Favoriten, zuletzt verwendet – wie Windows 11)"))
        f.addRow("", check("showRecent", "Zuletzt verwendet"))
        f.addRow("", check("showGallery", "Katalog (alle Bilder und Videos)"))
        f.addRow("", check("showPC", "Dieser PC"))
        f.addRow("", check("showNetwork", "Netzwerk"))
        f.addRow("", check("showServers", "Server (aus dem Server-Manager)"))
        f.addRow("", check("showTrash", "Papierkorb (alle Laufwerke)"))
        tabs.addTab(w, "Seitenleiste")

        # ── Dieser PC ──
        w, f = page()
        f.addRow("", check("pcFolders", "Persönliche Ordner über den Laufwerken anzeigen"))
        f.addRow("", check("showUnmounted", "Nicht eingehängte Partitionen zeigen (per Klick einhängen)"))
        f.addRow("", check("sidebarUnmounted", "Nicht eingehängte Laufwerke auch in der Navigation (Aufklappen hängt ein)"))
        f.addRow("", check("autoMount", "Wechselmedien (USB-Stick, SD-Karte, CD) beim Einstecken automatisch einhängen"))
        f.addRow("Beim Einstecken:", combo("plugAction", [("notify", "Hinweis mit „Öffnen“ zeigen"),
                                                          ("open", "Gleich in neuem Tab öffnen"), ("none", "Nichts tun")]))
        ds = combo("driveSort", [("standard", "System zuerst, dann nach Name"), ("name", "Nach Name"),
                                 ("mount", "Nach Einhängepunkt (/mnt/…)"), ("custom", "Eigene Reihenfolge (unten ziehen)")])
        f.addRow("Laufwerke sortieren:", ds)
        order = QListWidget()
        order.setDragDropMode(QAbstractItemView.InternalMove)
        order.setDefaultDropAction(Qt.MoveAction)
        order.setMaximumHeight(170)
        order.setToolTip("Laufwerke an die gewünschte Stelle ziehen – gilt für die Navigation und „Dieser PC“")
        cur = Config()
        cur_mode = get("driveSort")
        tmp = {"driveSort": "custom" if cur_mode == "custom" else cur_mode, "driveOrder": cur.list("driveOrder")}

        class _C(dict):
            def list(self, k):
                return list(self.get(k) or [])
        for d in sort_drives([x for x in drive_list() if not x["net"]], _C(tmp)):
            it = QListWidgetItem(theme_icon(*d["icon"].split("|")), f"{d['name']}   ({d['root']})")
            it.setData(Qt.UserRole, d["root"])
            order.addItem(it)

        def moved(*_):
            roots = [order.item(i).data(Qt.UserRole) for i in range(order.count())]
            self.set("driveOrder", roots)
            if ds.currentData() != "custom":
                ds.setCurrentIndex(ds.findData("custom"))
        order.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, moved))
        f.addRow("", order)
        f.addRow("Speicherbalken – Höhe:", slider("barHeight", 4, 20))
        f.addRow("Eckenradius:", slider("barRadius", 0, 10))
        f.addRow("Farbe:", combo("barColor", [("silver", "Silber (Neo11)"), ("accent", "Akzentfarbe"),
                                               ("win11", "Blau wie Windows 11"), ("custom", "Eigene Farbe")]))
        f.addRow("Eigene Farbe:", color("barCustom", "#26A0DA"))
        f.addRow("Fast voll – Farbe:", color("barFullColor", "Rot (Standard)"))
        f.addRow("Fast voll ab:", slider("barFullAt", 70, 99, " %"))
        f.addRow("", check("barWarn", "Zwischenstufe „wird knapp“"))
        f.addRow("Wird knapp – Farbe:", color("barWarnColor", "Orange (Standard)"))
        f.addRow("Wird knapp ab:", slider("barWarnAt", 50, 95, " %"))
        f.addRow("Hintergrund:", color("barBg", "Standard", True))
        f.addRow("", check("barGradient", "Farbverlauf statt Volltonfarbe"))
        tabs.addTab(w, "Dieser PC")

        # Kontextmenü (Rechtsklick)
        w, f = page()
        cw = QSpinBox()
        cw.setRange(180, 520)
        cw.setSingleStep(20)
        cw.setSuffix(" px")
        cw.setValue(get("ctxWidth"))
        cw.valueChanged.connect(lambda v: self.set("ctxWidth", v))
        f.addRow("Breite:", cw)
        f.addRow("Stil:", combo("ctxStyle", [("win11", "Windows 11 – kompakt, Symbolleiste oben, „Weitere Optionen“"),
                                             ("classic", "Klassisch – alle Einträge in einer Liste")]))
        chosen = set(get("ctxItems").split(","))
        boxes = {}

        def save_items():
            self.set("ctxItems", ",".join(k for k, _l in CTX_ITEMS if boxes[k].isChecked()))
        for i, (key, label) in enumerate(CTX_ITEMS):
            c = QCheckBox(label)
            c.setChecked(key in chosen)
            c.toggled.connect(lambda _v: save_items())
            boxes[key] = c
            f.addRow("Einträge:" if i == 0 else "", c)
        hint = QLabel("Ausschneiden, Kopieren, Umbenennen und Löschen stehen immer als Symbole oben im Menü. "
                      "Alles andere findest du unter „Weitere Optionen anzeigen“.")
        hint.setWordWrap(True)
        hint.setObjectName("dim")
        f.addRow("", hint)
        dchosen = set(get("dolphinItems").split(","))
        dboxes = {}

        def save_ditems():
            self.set("dolphinItems", ",".join(k for k, _l in DOLPHIN_ITEMS if dboxes[k].isChecked()))
        for i, (key, label) in enumerate(DOLPHIN_ITEMS):
            c = QCheckBox(label)
            c.setChecked(key in dchosen)
            c.toggled.connect(lambda _v: save_ditems())
            dboxes[key] = c
            f.addRow("Wie Dolphin:" if i == 0 else "", c)

        # Eigene Einträge (z. B. „Mit MediaInfo öffnen“ für Audio/Video, „Mit Kate öffnen“ für Text)
        custom = [dict(e) for e in custom_ctx_entries(cfg)]
        lst = QListWidget()
        lst.setMinimumHeight(110)

        def fill_custom():
            lst.clear()
            for e in custom:
                ok = bool(shutil.which(program_of(e["cmd"])))
                it = QListWidgetItem(theme_icon(e.get("icon", ""), program_of(e["cmd"]), "application-x-executable"),
                                     f"{e['name']}   –   {e.get('types') or 'alle Dateien'}"
                                     + ("" if ok else "   (Programm nicht installiert)"))
                lst.addItem(it)

        def save_custom():
            self.set("ctxCustom", json.dumps(custom, ensure_ascii=False))
            fill_custom()

        def edit_entry(e=None):
            d = QDialog(self)
            d.setWindowTitle("Eintrag bearbeiten" if e else "Eintrag hinzufügen")
            fl = QFormLayout(d)
            name = QLineEdit((e or {}).get("name", ""))
            cmd = QLineEdit((e or {}).get("cmd", ""))
            types = QLineEdit((e or {}).get("types", ""))
            icon = QLineEdit((e or {}).get("icon", ""))
            name.setPlaceholderText("Mit MediaInfo öffnen")
            cmd.setPlaceholderText("mediainfo-gui %F")
            types.setPlaceholderText("audio/*;video/*   oder   .txt;.log   (leer = alle Dateien)")
            icon.setPlaceholderText("mediainfo   (Symbolname, optional)")
            fl.addRow("Name:", name)
            fl.addRow("Befehl:", cmd)
            fl.addRow("Dateitypen:", types)
            fl.addRow("Symbol:", icon)
            tip = QLabel("%f = eine Datei (bei mehreren je ein Aufruf), %F = alle markierten Dateien auf einmal. "
                         "Dateitypen: MIME-Typen wie text/* oder Endungen wie .nfo, getrennt mit ;")
            tip.setWordWrap(True)
            tip.setObjectName("dim")
            fl.addRow("", tip)
            bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
            bb.accepted.connect(d.accept)
            bb.rejected.connect(d.reject)
            fl.addRow(bb)
            d.resize(520, d.sizeHint().height())
            if d.exec() != QDialog.Accepted or not name.text().strip() or not cmd.text().strip():
                return None
            return {"name": name.text().strip(), "cmd": cmd.text().strip(),
                    "types": types.text().strip(), "icon": icon.text().strip()}

        def add():
            e = edit_entry()
            if e:
                custom.append(e)
                save_custom()

        def change():
            r = lst.currentRow()
            if 0 <= r < len(custom):
                e = edit_entry(custom[r])
                if e:
                    custom[r] = e
                    save_custom()

        def remove():
            r = lst.currentRow()
            if 0 <= r < len(custom):
                del custom[r]
                save_custom()

        lst.itemDoubleClicked.connect(lambda _it: change())
        btns = QHBoxLayout()
        for label, fn in (("Hinzufügen …", add), ("Bearbeiten …", change), ("Entfernen", remove)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            btns.addWidget(b)
        btns.addStretch(1)
        box = QVBoxLayout()
        box.addWidget(lst)
        box.addLayout(btns)
        fill_custom()
        f.addRow("Eigene Einträge:", box)
        f.addRow("", check("serviceMenus", "Aktionen aus KDE-Dienstmenüs anzeigen (wie in Dolphin, unter „Aktionen“)"))
        tabs.addTab(w, "Kontextmenü")

        # ── Verhalten ──
        w, f = page()
        f.addRow("Öffnen mit:", combo("singleClick", [(False, "Doppelklick"), (True, "Einfachklick")]))
        f.addRow("Umbenennen:", check("slowClickRename", "Markiertes Element nach kurzer Pause noch einmal anklicken"))
        f.addRow("", check("renameSelectExt", "Dateiendung mit markieren"))
        start = combo("startMode", [("start", "Startseite"), ("pc", "Dieser PC"), ("home", "Persönlicher Ordner"),
                                    ("recent", "Zuletzt verwendet"), ("last", "Tabs vom letzten Mal"),
                                    ("custom", "Eigener Ordner …")])
        f.addRow("Beim Start:", start)
        folder_row = QHBoxLayout()
        self.start_folder = QLineEdit(get("startFolder"))
        self.start_folder.setPlaceholderText("Ordner, z. B. /mnt/Media")
        self.start_folder.textChanged.connect(lambda t: self.set("startFolder", t.strip()))
        pick = QPushButton("Durchsuchen …")

        def choose():
            from PySide6.QtWidgets import QFileDialog
            d = QFileDialog.getExistingDirectory(self, "Ordner beim Start", self.start_folder.text() or HOME)
            if d:
                self.start_folder.setText(d)
                start.setCurrentIndex(start.findData("custom"))
        pick.clicked.connect(choose)
        folder_row.addWidget(self.start_folder, 1)
        folder_row.addWidget(pick)
        f.addRow("Eigener Ordner:", folder_row)
        f.addRow("Neuer Tab öffnet:", combo("newTabMode", [("start", "Wie beim Start"), ("pc", "Dieser PC"),
                                                         ("home", "Persönlicher Ordner"), ("same", "Aktuellen Ordner")]))
        f.addRow("Anzeige:", check("showExtensions", "Dateinamenerweiterungen anzeigen"))
        f.addRow("", check("showHidden", "Ausgeblendete Elemente anzeigen"))
        f.addRow("", check("foldersFirst", "Ordner vor Dateien anzeigen"))
        f.addRow("", check("expandToFolder", "Navigationsbereich bis zum geöffneten Ordner erweitern (wie Windows)"))
        f.addRow("", check("personalFolders", "Persönliche Ordner direkt anzeigen (ohne „Start“ und „Schnellzugriff“)"))
        f.addRow("", check("thumbnails", "Vorschaubilder statt Symbolen anzeigen"))
        f.addRow("", check("thumbPlaceholder", "Bis das Vorschaubild da ist: ruhige Fläche statt Dateisymbol"))
        f.addRow("", check("iconFitAspect", "Raster an die Vorschaubilder anpassen (Videoordner im 16:9-Format)"))
        f.addRow("", check("uniformTiles", "Alle Kacheln gleich groß – Namen auf einer Linie"))
        f.addRow("", check("folderPreview", "Ordnersymbole zeigen Bilder aus dem Ordner (ab mittleren Symbolen)"))
        f.addRow("Bilder in Kacheln:", combo("imageFit", [("fit", "Ganz zeigen (freie Ränder)"),
                                                           ("bars", "Ganz zeigen mit schwarzen Balken"),
                                                           ("fill", "Kachel füllen (Ränder abschneiden)")]))
        f.addRow("Abstand Symbole waagrecht:", slider("iconGapX", 0, 80))
        f.addRow("Abstand Symbole senkrecht:", slider("iconGapY", 0, 80))
        f.addRow("Vorschaufenster:", combo("previewInfo", [("full", "Vorschau + Details"), ("compact", "Vorschau + Name"),
                                                         ("off", "Nur Vorschau")]))
        f.addRow("", check("previewPlayer", "Videos und Musik in der Vorschau abspielen"))
        f.addRow("", check("previewAutoplay", "… automatisch abspielen"))
        f.addRow("", check("netThumbnails", "Vorschaubilder auch auf Netzlaufwerken"))
        f.addRow("", check("netMedia", "Medien-Infos (Länge, Abmessungen, Interpret) auch auf Netzlaufwerken – bremst große Ordner"))
        f.addRow("", check("statusBar", "Statusleiste anzeigen"))
        f.addRow("", check("infoTips", "Infotip beim Drüberfahren (Typ, Größe, Datum)"))
        f.addRow("", check("folderSizes", "Ordnergröße anzeigen (wird im Hintergrund berechnet, nicht auf Netzlaufwerken)"))
        f.addRow("Ansichten:", check("folderViews", "Ansicht für jeden Ordner einzeln merken (Sortierung, Spalten, Gruppen …)"))
        f.addRow("", check("folderTemplates", "Vorlagen je Ordnertyp (Videos, Bilder, Musik, Dokumente)"))
        f.addRow("", check("detailsZoom", "Zoomen: Details erst vergrößern, dann zur nächsten Ansicht"))
        f.addRow("", check("viewGallery", "Ansicht „Galerie“ anbieten"))
        f.addRow("", check("viewColumns", "Ansicht „Spalten“ anbieten"))
        f.addRow("", check("viewTimeline", "Ansicht „Zeitleiste“ anbieten"))
        reset_views = QPushButton("Ansicht aller Ordner zurücksetzen")
        reset_views.clicked.connect(self._reset_views)
        f.addRow("", reset_views)
        f.addRow("Suche:", check("searchSub", "Suche schließt Unterordner ein"))
        f.addRow("", check("searchPC", "Unter „Dieser PC“ alle Laufwerke durchsuchen"))
        f.addRow("", check("searchNetwork", "Netzlaufwerke mit durchsuchen (langsamer)"))
        f.addRow("", check("searchTags", "Auch Schlagwörter durchsuchen (Dateien mit passendem Schlagwort finden)"))
        f.addRow("", check("searchSystem", "Unter „Dieser PC“ auch das Systemlaufwerk (/) durchsuchen"))
        f.addRow("Tabs:", check("tabDragOut", "Tab herausziehen öffnet ein eigenes Fenster"))
        f.addRow("", check("windowInProcess", "Neue Fenster im laufenden Programm öffnen (schneller)"))
        f.addRow("Menüs:", check("menuShortcuts", "Tastenkürzel in Menüs anzeigen (z. B. Neu ▸ Ordner  Strg+Umschalt+N)"))
        f.addRow("Eigenschaften:", check("ownProperties", "Eigenes Fenster (Berechtigungen, vorherige Versionen) statt KDE-Dialog"))
        f.addRow("Start:", check("keepRunning", "Im Hintergrund bereithalten – neue Fenster öffnen sofort"))
        f.addRow("", check("autostartBackground", "Schon bei der Anmeldung im Hintergrund starten"))
        f.addRow("", check("spareWindow", "Immer ein Fenster unsichtbar vorbereiten (auch wenn schon eines offen ist)"))
        f.addRow("„Im Ordner anzeigen“:", combo("fm1Target", [("window", "Neues Fenster öffnen (wie Windows)"),
                                                               ("tab", "Neuer Tab im offenen Fenster")]))
        f.addRow("Markieren:", check("checkBoxes", "Kontrollkästchen zum Markieren anzeigen"))
        f.addRow("Ziehen:", check("dragHint", "Hinweis beim Ziehen („Nach … kopieren / verschieben“)"))
        f.addRow("Löschen:", check("confirmTrash", "Vor dem Verschieben in den Papierkorb nachfragen"))
        f.addRow("Zuletzt verwendet:", check("recentTrack", "Zuletzt verwendete Dateien anzeigen"))
        clear_recent = QPushButton("Liste „Zuletzt verwendet“ leeren …")
        clear_recent.clicked.connect(self.win.clear_recent)
        f.addRow("", clear_recent)
        tabs.addTab(w, "Verhalten")

        # ── Kopieren ──
        w, f = page()
        f.addRow("Fortschritt:", combo("copyDisplay", [("own", "Eigenes Fenster (Tempo, Restzeit, Pause)"),
                                                       ("system", "KDE-Systemanzeige (Benachrichtigung)")]))
        f.addRow("", check("copyQueue", "Neue Aufträge in die Warteschlange stellen"))
        f.addRow("Prüfen:", check("copyVerify", "Nach dem Kopieren prüfen (Prüfsumme von der Platte)"))
        f.addRow("Countdown vor Herunterfahren:", slider("afterDelay", 10, 300, " s", 5))
        f.addRow("", check("afterOnError", "Auch herunterfahren, wenn beim Kopieren Fehler auftraten"))
        f.addRow("", check("copyParallelAuto", "Aufträge auf anderen Laufwerken gleich parallel starten (statt warten)"))
        f.addRow("Fenster:", check("copyOwnWindow", "Kopierfenster als eigenes Fenster (wird nicht mit Neo Explorer minimiert)"))
        f.addRow("", check("taskbarProgress", "Fortschritt auf dem Neo-Explorer-Symbol in der Taskleiste zeigen"))
        f.addRow("", check("copyOnTop", "Kopierfenster immer im Vordergrund"))
        f.addRow("Netzwerk:", check("kioCopy", "Netzlaufwerke direkt über KDE (KIO) kopieren – schnell wie Dolphin"))
        f.addRow("", dim("Die KDE-Systemanzeige nutzt kioclient. Prüfen, Pause und Warteschlange gibt es nur im eigenen Fenster."))
        f.addRow("Balken:", check("copyBarLikeDrive", "Wie die Speicherbalken unter „Dieser PC“ (Höhe, Farbe, Ecken)"))
        f.addRow("Gesamt – Höhe:", slider("copyBarHeight", 2, 24))
        f.addRow("Datei – Höhe:", slider("copyFileBarHeight", 2, 16))
        f.addRow("", check("copyBarRound", "Runde Enden"))
        f.addRow("Gesamt – Farbe:", color("copyBarColor", "Akzentfarbe (Standard)"))
        f.addRow("Tempo-Kurve – Farbe:", color("copyGraphColor", "Akzentfarbe (Standard)"))
        f.addRow("Datei – Farbe:", color("copyFileBarColor", "Akzentfarbe (Standard)"))
        f.addRow("Prüfen – Farbe:", color("copyVerifyColor", "Grün (Standard)"))
        f.addRow("Hintergrund:", color("copyBarBg", "Standard", True))
        f.addRow("", check("copyGraph", "„Mehr Details“ mit Tempo-Verlauf aufgeklappt"))
        tabs.addTab(w, "Kopieren")

        # ── Sichern & Profile ──
        w, f = page()
        f.addRow("", dim("Alle Einstellungen als Datei mitnehmen – z. B. auf einen anderen Rechner."))
        self.exp_views = QCheckBox("Ansicht je Ordner mitnehmen (Sortierung, Spalten, Ansicht)")
        self.exp_views.setChecked(True)
        f.addRow("Datei:", self.exp_views)
        row = QHBoxLayout()
        for label, slot in (("Exportieren …", self._export), ("Importieren …", self._import),
                            ("Sicherungen anzeigen", self._show_backups)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch(1)
        f.addRow("", row)
        f.addRow("", dim("Vor jedem Import und jedem Profilwechsel wird der alte Stand automatisch gesichert."))
        self.prof_list = QListWidget()
        self.prof_list.setMinimumHeight(150)
        self.prof_list.itemDoubleClicked.connect(lambda *_: self._prof_activate())
        f.addRow("Profile:", self.prof_list)
        grid = QGridLayout()
        for k, (label, slot) in enumerate((("Neu aus aktuellem Stand …", self._prof_new), ("Aktivieren", self._prof_activate),
                                           ("Aktuellen Stand speichern", self._prof_save), ("Umbenennen …", self._prof_rename),
                                           ("Löschen", self._prof_delete), ("Exportieren …", self._prof_export),
                                           ("Importieren …", self._prof_import))):
            b = QPushButton(label)
            b.clicked.connect(slot)
            grid.addWidget(b, k // 3, k % 3)
        f.addRow("", grid)
        f.addRow("", dim("Umschalten auch über Mehr ▸ Profil oder per Befehl: neoexplorer --profil NAME"))
        self._fill_profiles()
        tabs.addTab(w, "Sichern")
        self.about_page = AboutPage(self, win)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(self.about_page)
        tabs.addTab(area, "Über")

        bottom = QHBoxLayout()
        self.live = QCheckBox("Änderungen sofort als Vorschau zeigen")
        self.live.setChecked(cfg["optionsPreview"])
        self.live.toggled.connect(self._toggle_live)
        reset = QPushButton("Standard wiederherstellen")
        reset.clicked.connect(self.reset)
        bottom.addWidget(self.live)
        bottom.addStretch(1)
        bottom.addWidget(reset)
        lay.addLayout(bottom)
        bb = QDialogButtonBox()
        self.ok_btn = bb.addButton("OK", QDialogButtonBox.AcceptRole)
        cancel = bb.addButton("Abbrechen", QDialogButtonBox.RejectRole)
        self.apply_btn = bb.addButton("Übernehmen", QDialogButtonBox.ApplyRole)
        self.ok_btn.setDefault(True)
        self.apply_btn.setEnabled(False)
        self.ok_btn.clicked.connect(self.accept)
        cancel.clicked.connect(self.reject)
        self.apply_btn.clicked.connect(self.apply)
        lay.addWidget(bb)
        if page_name:
            for i in range(tabs.count()):
                if tabs.tabText(i) == page_name:
                    tabs.setCurrentIndex(i)
        self.setObjectName("optionsdlg")
        neo_frame(self, win, minimizable=True)

        # alle Reiter müssen hineinpassen (bei größerer Schrift wurde „Über“ abgeschnitten)
        need = self.tabs.tabBar().sizeHint().width() + self.layout().contentsMargins().left() + \
            self.layout().contentsMargins().right() + 24
        self.setMinimumWidth(min(need, 1600))
        if self.width() < need:
            self.resize(need, self.height())

    # Werte: was im Dialog eingestellt, aber noch nicht übernommen ist, hat Vorrang
    def get(self, key):
        return self.pending[key] if key in self.pending else self.win.cfg[key]

    def set(self, key, value):
        cfg = self.win.cfg
        if key not in self.pending and cfg[key] == value:
            return
        self.pending[key] = value
        self.apply_btn.setEnabled(True)
        if self.live.isChecked():
            self.snapshot.setdefault(key, cfg[key])
            cfg[key] = value
            self.preview_timer.start()

    def _toggle_live(self, on):
        self.win.cfg["optionsPreview"] = on
        if on and self.pending:
            for k, v in self.pending.items():
                self.snapshot.setdefault(k, self.win.cfg[k])
                self.win.cfg[k] = v
            self.preview_timer.start()

    def apply(self):
        self.preview_timer.stop()
        if not self.pending and not self.snapshot:
            return
        for k, v in self.pending.items():
            self.win.cfg[k] = v
        self.pending.clear()
        self.snapshot.clear()
        self.apply_btn.setEnabled(False)
        self.win.apply_settings()

    def accept(self):
        self.apply()
        super().accept()

    def reject(self):
        self.preview_timer.stop()
        if self.snapshot:
            for k, v in self.snapshot.items():
                self.win.cfg[k] = v
            self.snapshot.clear()
            self.win.apply_settings()
        self.pending.clear()
        super().reject()

    # ── Sichern & Profile ──
    def _fill_profiles(self):
        self.prof_list.clear()
        act = self.win.cfg["activeProfile"]
        for name, _f, views in list_profiles():
            it = QListWidgetItem(("✓  " if name == act else "     ") + name + ("   (mit Ordneransichten)" if views else ""))
            it.setData(Qt.UserRole, name)
            self.prof_list.addItem(it)
        if not self.prof_list.count():
            it = QListWidgetItem("Noch keine Profile – „Neu aus aktuellem Stand …“ legt eins an")
            it.setFlags(Qt.NoItemFlags)
            self.prof_list.addItem(it)

    def _prof_name(self):
        it = self.prof_list.currentItem()
        return it.data(Qt.UserRole) if it is not None else None

    def _commit_pending(self):
        if self.pending or self.snapshot:
            self.apply()

    def _reopen(self):
        idx = self.tabs.currentIndex()
        super().accept()
        QTimer.singleShot(0, lambda: self.win.show_options(self.tabs.tabText(idx)))

    def _ask_name(self, title, text=""):
        from PySide6.QtWidgets import QInputDialog
        name, ok = QInputDialog.getText(self, title, "Name des Profils:", text=text)
        name = name.strip()
        return name if ok and name else None

    def _prof_new(self):
        name = self._ask_name("Neues Profil")
        if not name:
            return
        if any(n == name for n, _f, _v in list_profiles()) and neo_question(
                self, "Neues Profil", f"Ein Profil „{name}“ gibt es schon. Überschreiben?") != QMessageBox.Yes:
            return
        views = neo_question(self, "Neues Profil", "Sollen die Ansichten je Ordner zum Profil gehören?\n\n"
                                     "Nein = alle Profile teilen sich die Ordneransichten.",
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes
        self._commit_pending()
        save_profile(self.win.cfg, name, views)
        self.win.cfg["activeProfile"] = name
        self._fill_profiles()

    def _prof_activate(self):
        name = self._prof_name()
        if not name:
            return
        self._commit_pending()
        backup_settings(self.win.cfg, "vor-profilwechsel")
        if activate_profile(self.win.cfg, name):
            reload_all_windows()
            self.win.status.setText(f"Profil „{name}“ aktiv")
            self._reopen()

    def _prof_save(self):
        name = self._prof_name()
        if not name:
            return
        self._commit_pending()
        views = next((v for n, _f, v in list_profiles() if n == name), False)
        save_profile(self.win.cfg, name, views)
        self.win.cfg["activeProfile"] = name
        self._fill_profiles()
        self.win.status.setText(f"Aktueller Stand im Profil „{name}“ gespeichert")

    def _prof_rename(self):
        old = self._prof_name()
        if not old:
            return
        new = self._ask_name("Profil umbenennen", old)
        if not new or new == old:
            return
        f = _profile_file(old)
        try:
            data = read_settings_file(f)
            data["profile"] = new
            write_settings_file(_profile_file(new), data)
            if _profile_file(new) != f:
                f.unlink()
        except (OSError, ValueError) as e:
            neo_warning(self, "Profil umbenennen", str(e))
            return
        if self.win.cfg["activeProfile"] == old:
            self.win.cfg["activeProfile"] = new
        self._fill_profiles()

    def _prof_delete(self):
        name = self._prof_name()
        if not name or neo_question(self, "Profil löschen", f"Profil „{name}“ löschen?\n\n"
                                            "Die aktuellen Einstellungen bleiben, wie sie sind.") != QMessageBox.Yes:
            return
        try:
            _profile_file(name).unlink()
        except OSError:
            pass
        if self.win.cfg["activeProfile"] == name:
            self.win.cfg["activeProfile"] = ""
        self._fill_profiles()

    def _prof_export(self):
        name = self._prof_name()
        if not name:
            return
        from PySide6.QtWidgets import QFileDialog
        target, _ = QFileDialog.getSaveFileName(self, "Profil exportieren", os.path.join(HOME, f"{name}.neoexplorer.json"),
                                                "Neo-Explorer-Einstellungen (*.json)")
        if target:
            shutil.copyfile(_profile_file(name), target)

    def _prof_import(self):
        from PySide6.QtWidgets import QFileDialog
        src, _ = QFileDialog.getOpenFileName(self, "Profil importieren", HOME, "Neo-Explorer-Einstellungen (*.json)")
        if not src:
            return
        try:
            data = read_settings_file(src)
        except (OSError, ValueError) as e:
            neo_warning(self, "Profil importieren", f"Die Datei lässt sich nicht lesen:\n{e}")
            return
        name = self._ask_name("Profil importieren", data.get("profile") or Path(src).name.split(".")[0])
        if not name:
            return
        data.update(profile=name, withViews=bool(data.get("withViews") or data.get("folderViews")))
        write_settings_file(_profile_file(name), data)
        self._fill_profiles()

    def _export(self):
        from PySide6.QtWidgets import QFileDialog
        stamp = QDate.currentDate().toString("yyyy-MM-dd")
        target, _ = QFileDialog.getSaveFileName(self, "Einstellungen exportieren",
                                                os.path.join(HOME, f"neoexplorer-{stamp}.neoexplorer.json"),
                                                "Neo-Explorer-Einstellungen (*.json)")
        if not target:
            return
        self._commit_pending()
        try:
            write_settings_file(target, settings_snapshot(self.win.cfg, views=self.exp_views.isChecked()))
        except OSError as e:
            neo_warning(self, "Exportieren", str(e))
            return
        self.win.status.setText(f"Einstellungen exportiert: {target}")

    def _import(self):
        from PySide6.QtWidgets import QFileDialog
        src, _ = QFileDialog.getOpenFileName(self, "Einstellungen importieren", HOME, "Neo-Explorer-Einstellungen (*.json)")
        if not src:
            return
        try:
            data = read_settings_file(src)
        except (OSError, ValueError) as e:
            neo_warning(self, "Importieren", f"Die Datei lässt sich nicht lesen:\n{e}")
            return
        d = QDialog(self)
        d.setWindowTitle("Einstellungen importieren")
        lay = QVBoxLayout(d)
        lay.addWidget(QLabel(f"Datei von Neo Explorer {data.get('version', '?')}, erstellt "
                             f"{(data.get('created') or '?').replace('T', ' ')[:16]}.\nWas soll übernommen werden?"))
        c_opt = QCheckBox(f"Optionen ({len(data.get('options') or {})})")
        c_opt.setChecked(True)
        c_view = QCheckBox(f"Ansicht je Ordner ({len(data.get('folderViews') or {})} Einträge)")
        c_view.setChecked(bool(data.get("folderViews")))
        c_view.setEnabled(bool(data.get("folderViews")))
        c_repl = QCheckBox("Bisherige Ordneransichten vorher löschen")
        c_extra = QCheckBox(f"Weiteres, z. B. eigene Kontextmenü-Einträge ({len(data.get('extra') or {})})")
        c_extra.setChecked(bool(data.get("extra")))
        c_extra.setEnabled(bool(data.get("extra")))
        for c in (c_opt, c_view, c_repl, c_extra):
            lay.addWidget(c)
        note = QLabel("Der jetzige Stand wird vorher gesichert (Sicherungen anzeigen).")
        note.setObjectName("dim")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Übernehmen")
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        lay.addWidget(bb)
        neo_frame(d, self.win)
        if d.exec() != QDialog.Accepted:
            return
        self.pending.clear()
        self.snapshot.clear()
        backup_settings(self.win.cfg)
        n = settings_apply(self.win.cfg, data, options=c_opt.isChecked(), views=c_view.isChecked(),
                           extra=c_extra.isChecked(), replace_views=c_repl.isChecked())
        reload_all_windows()
        self.win.status.setText(f"Einstellungen importiert ({n} Werte)")
        self._reopen()

    def _show_backups(self):
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        self.win.add_tab(str(BACKUP_DIR))
        super().accept()

    def _reset_views(self):
        if neo_question(self, "Ansichten zurücksetzen",
                                "Die gemerkten Ansichten aller Ordner löschen? Alle Ordner zeigen danach die Standardansicht.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) == QMessageBox.Yes:
            self.win.reset_all_folder_views()

    def reset(self):
        if neo_question(self, "Standard wiederherstellen", "Alle Optionen auf die Vorgaben zurücksetzen?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        self.pending.clear()
        self.snapshot.clear()
        self.win.cfg.reset()
        self.win.apply_settings()
        idx = self.tabs.currentIndex()
        super().accept()
        QTimer.singleShot(0, lambda: self.win.show_options(self.tabs.tabText(idx)))


class LoginDialog(QDialog):
    def __init__(self, parent, url, user=""):
        super().__init__(parent)
        self.setWindowTitle("Anmeldung erforderlich")
        self.setMinimumWidth(420)
        lay = QVBoxLayout(self)
        info = QLabel(f"Für <b>{QUrl(url).host()}{QUrl(url).path()}</b> werden Benutzername und Passwort benötigt.")
        info.setWordWrap(True)
        lay.addWidget(info)
        f = QFormLayout()
        self.user = QLineEdit(user or QUrl(url).userName())
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        f.addRow("Benutzername:", self.user)
        f.addRow("Passwort:", self.password)
        lay.addLayout(f)
        self.remember = QCheckBox("Zugangsdaten merken (in KWallet)")
        self.remember.setChecked(bool(KWALLET))
        self.remember.setEnabled(bool(KWALLET))
        lay.addWidget(self.remember)
        hint = QLabel("Das sind die Samba-Zugangsdaten des Servers – auf dem Raspberry Pi z. B. der Benutzer aus OpenMediaVault.")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Verbinden")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        (self.password if self.user.text() else self.user).setFocus()


# ── Server-Manager (wie bei FileZilla) ────────────────────────────────────────

SERVER_PROTOS = [("sftp", "SFTP – SSH-Dateiübertragung", 22), ("ftp", "FTP", 21), ("ftps", "FTPS (FTP über TLS)", 990),
                 ("webdav", "WebDAV", 80), ("webdavs", "WebDAV über HTTPS", 443), ("smb", "SMB / Windows-Freigabe", 445)]
DEFAULT_PORTS = {k: port for k, _l, port in SERVER_PROTOS}


def server_url(srv):
    proto = srv.get("proto") or "sftp"
    host = (srv.get("host") or "").strip()
    u = QUrl()
    u.setScheme(proto)
    u.setHost(host)
    if srv.get("user") and srv.get("auth", "password") != "anon":
        u.setUserName(srv["user"])
    port = int(srv.get("port") or 0)
    if port and port != DEFAULT_PORTS.get(proto):
        u.setPort(port)
    path = (srv.get("path") or "").strip()
    u.setPath("/" + path.lstrip("/") if path else "/")
    return u.toString(QUrl.FullyEncoded)


def disk_of(dev):
    """/dev/sdb1 → /dev/sdb, /dev/nvme0n1p2 → /dev/nvme0n1 (über lsblk)."""
    try:
        r = subprocess.run(["lsblk", "-no", "PKNAME", dev], capture_output=True, text=True, timeout=5)
        name = r.stdout.strip().splitlines()[0] if r.stdout.strip() else ""
    except (OSError, subprocess.SubprocessError):
        return None
    return f"/dev/{name}" if name else None


def is_hotplug(dev):
    try:
        r = subprocess.run(["lsblk", "-dno", "HOTPLUG", dev], capture_output=True, text=True, timeout=5)
        return r.stdout.strip() == "1"
    except (OSError, subprocess.SubprocessError):
        return False


class DriveWatcher(QObject):
    """Merkt, wenn Laufwerke eingesteckt/abgezogen oder ein-/ausgehängt werden – egal von wem (Neo Explorer,
    Plasma-Gerätemelder, Dolphin, fstab). Liest dafür jede Sekunde /proc/partitions und /proc/self/mountinfo
    (winzige Dateien, kein Prozessaufruf). Hängt neue Wechselmedien auf Wunsch selbst ein (wie Windows)."""
    changed = Signal()
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = DriveWatcher(QApplication.instance())
        return cls._inst

    def __init__(self, parent):
        super().__init__(parent)
        self.parts = self._partitions()
        self.mounts = self._mountinfo()
        self.procs = []
        self.pending = QTimer(self)
        self.pending.setSingleShot(True)
        self.pending.setInterval(300)
        self.pending.timeout.connect(self.changed)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.poll)
        self.timer.start()

    @staticmethod
    def _partitions():
        try:
            with open("/proc/partitions") as f:
                return {ln.split()[-1] for ln in f.read().splitlines()[2:] if ln.split()}
        except OSError:
            return set()

    @staticmethod
    def _mountinfo():
        try:
            with open("/proc/self/mountinfo") as f:
                return f.read()
        except OSError:
            return ""

    def poll(self):
        parts, mounts = self._partitions(), self._mountinfo()
        added = parts - self.parts
        if parts != self.parts or mounts != self.mounts:
            self.parts, self.mounts = parts, mounts
            self.pending.start()
        if added:
            # udev braucht einen Moment, bis Dateisystem/Bezeichnung bekannt sind
            QTimer.singleShot(1200, lambda a=sorted(added): self._new_devices(a))

    def _new_devices(self, names):
        cfg = Config()
        try:
            r = subprocess.run(["lsblk", "-J", "-b", "-o", "NAME,PATH,LABEL,FSTYPE,SIZE,MOUNTPOINTS,TYPE,HOTPLUG,RM"]
                               + [f"/dev/{n}" for n in names], capture_output=True, text=True, timeout=5)
            data = json.loads(r.stdout or "{}")
        except (OSError, subprocess.SubprocessError, ValueError):
            return
        found = []

        def walk(devs):
            for d in devs or []:
                if d.get("children"):
                    walk(d["children"])
                    continue
                fs = (d.get("fstype") or "").lower()
                if fs not in MOUNTABLE_FS or not (d.get("hotplug") or d.get("rm")):
                    continue
                if d.get("name") not in names or any(mp for mp in (d.get("mountpoints") or []) if mp):
                    continue
                found.append(d)
        walk(data.get("blockdevices"))
        for d in found:
            name = d.get("label") or f"{human_size(int(d.get('size') or 0))}-Laufwerk"
            if cfg["autoMount"] and shutil.which("udisksctl"):
                self._mount(d["path"], name, cfg["plugAction"])
            elif cfg["plugAction"] != "none":
                w = self.target()
                if w:
                    w.show_drive_toast(name, None, d["path"])

    def _mount(self, dev, name, action):
        p = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("LC_ALL", "C")
        p.setProcessEnvironment(env)
        self.procs.append(p)

        def fin(*_):
            out = bytes(p.readAllStandardOutput()).decode(errors="replace")
            err = bytes(p.readAllStandardError()).decode(errors="replace")
            if p in self.procs:
                self.procs.remove(p)
            path = udisks_mountpoint(out) or device_mountpoint(dev)
            self.pending.start()
            if action == "none":
                return
            w = self.target()
            if not w:
                return
            if path and action == "open":
                w.add_tab(path)
            else:
                w.show_drive_toast(name, path, dev, err.strip() if not path else "")
        p.finished.connect(fin)
        p.start("udisksctl", ["mount", "-b", dev, "--no-user-interaction"])

    @staticmethod
    def target():
        """Fenster für Hinweise: das aktive, sonst das zuletzt sichtbare."""
        aw = QApplication.activeWindow()
        if isinstance(aw, Explorer) and aw.isVisible():
            return aw
        vis = [w for w in explorers() if w.isVisible()]
        return vis[-1] if vis else None


class DriveToast(QFrame):
    """Kleiner Hinweis unten rechts im Fenster (z. B. „USB-Stick eingesteckt – Öffnen“)."""

    def __init__(self, win, text, sub, buttons):
        super().__init__(win)
        self.setObjectName("drivetoast")
        c = getattr(win, "pane_colors", DARK)
        self.setStyleSheet(f"#drivetoast {{ background: {c.get('menuBg', '#2b2f36')}; border: 1px solid "
                           f"{c.get('border', '#4a505a')}; border-radius: 8px; }} #drivetoast QLabel {{ background: transparent; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 8, 10)
        lay.setSpacing(10)
        ic = QLabel()
        ic.setPixmap(theme_icon("drive-removable-media-usb", "drive-removable-media", "drive-harddisk").pixmap(32, 32))
        lay.addWidget(ic)
        tx = QVBoxLayout()
        tx.setSpacing(1)
        t = QLabel(f"<b>{_html.escape(text)}</b>")
        tx.addWidget(t)
        if sub:
            d = QLabel(_html.escape(sub))
            d.setStyleSheet(f"color: {c.get('textDim', '#9aa0a8')};")
            tx.addWidget(d)
        lay.addLayout(tx, 1)
        for label, fn in buttons:
            b = QPushButton(label)
            b.clicked.connect(lambda _=False, fn=fn: (fn(), self.close()))
            lay.addWidget(b)
        x = QToolButton()
        x.setText("✕")
        x.setAutoRaise(True)
        x.clicked.connect(self.close)
        lay.addWidget(x)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        QTimer.singleShot(9000, self._fade)

    def place(self):
        w = self.parentWidget()
        self.resize(max(360, self.sizeHint().width()), self.sizeHint().height())
        self.move(w.width() - self.width() - 18, w.height() - self.height() - 46)

    def _fade(self):
        try:
            if self.underMouse():
                QTimer.singleShot(3000, self._fade)
                return
            self.close()
        except RuntimeError:
            pass


def _fz_remote_dir(text):
    """FileZilla-Startordner „1 0 4 home 3 don“ → /home/don (Längenangabe vor jedem Teil)."""
    text = (text or "").strip()
    if not text:
        return ""
    parts = text.split(" ", 2)
    if len(parts) < 3:
        return ""
    rest, segs = parts[2], []
    while rest:
        n, _sp, rest = rest.partition(" ")
        try:
            k = int(n)
        except ValueError:
            break
        segs.append(rest[:k])
        rest = rest[k + 1:]
    return "/" + "/".join(segs) if segs else ""


def filezilla_sites(path=None):
    """Server aus FileZillas Servermanager (~/.config/filezilla/sitemanager.xml) – Passwörter sind dort base64."""
    import xml.etree.ElementTree as ET
    f = Path(path) if path else Path.home() / ".config/filezilla/sitemanager.xml"
    root = ET.parse(f).getroot()
    protos = {"0": "ftp", "1": "sftp", "3": "ftps", "4": "ftps", "6": "ftp"}
    out = []

    def walk(node, group):
        for ch in node:
            if ch.tag == "Folder":
                walk(ch, ((group + " / ") if group else "") + (ch.text or "").strip())
            elif ch.tag == "Server":
                pw = ch.find("Pass")
                password = ""
                if pw is not None and pw.text:
                    password = (base64.b64decode(pw.text).decode(errors="replace")
                                if pw.get("encoding") == "base64" else pw.text)
                logon = ch.findtext("Logontype") or "1"
                srv = dict(id=hashlib.md5(os.urandom(8)).hexdigest()[:10],
                           name=(ch.findtext("Name") or ch.findtext("Host") or "Server").strip(), group=group,
                           proto=protos.get(ch.findtext("Protocol") or "0", "ftp"), host=(ch.findtext("Host") or "").strip(),
                           port=int(ch.findtext("Port") or 0), user=(ch.findtext("User") or "").strip(),
                           path=_fz_remote_dir(ch.findtext("RemoteDir")),
                           auth="anon" if logon == "0" else "key" if logon == "5" else "password",
                           keyfile=(ch.findtext("Keyfile") or "").strip(), sidebar=True, autoconnect=False)
                out.append((srv, password))
    servers = root.find("Servers")
    walk(servers if servers is not None else root, "")
    return out


class ServerManager(QDialog):
    """Server anlegen, in Gruppen ordnen und per Klick verbinden – SFTP, FTP, FTPS, WebDAV, SMB über kio-fuse."""

    def __init__(self, win, select=None):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Server-Manager")
        self.resize(860, 600)
        self.items = win.servers()
        self.cur = None
        self.pw_new = {}
        root = QHBoxLayout()
        left = QVBoxLayout()
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(lambda *_: self._pick())
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._connect() if it.data(0, Qt.UserRole) else None)
        left.addWidget(self.tree, 1)
        grid = QGridLayout()
        for k, (label, slot) in enumerate((("Neuer Server", self._new), ("Duplizieren", self._dup),
                                           ("Löschen", self._delete), ("Aus FileZilla importieren …", self._import_fz))):
            b = QPushButton(label)
            b.clicked.connect(slot)
            grid.addWidget(b, k // 2, k % 2)
        left.addLayout(grid)
        root.addLayout(left, 2)
        form = QFormLayout()
        form.setVerticalSpacing(8)
        self.f_name = QLineEdit()
        self.f_group = QComboBox()
        self.f_group.setEditable(True)
        self.f_proto = QComboBox()
        for k, label, _port in SERVER_PROTOS:
            self.f_proto.addItem(label, k)
        self.f_host = QLineEdit()
        self.f_host.setPlaceholderText("z. B. 192.168.178.20 oder ftp.beispiel.de")
        self.f_port = QSpinBox()
        self.f_port.setRange(0, 65535)
        self.f_port.setSpecialValueText("Standard")
        self.f_auth = QComboBox()
        for k, label in (("password", "Benutzer und Passwort"), ("key", "SSH-Schlüssel (ssh-agent / ~/.ssh/config)"),
                         ("anon", "Anonym")):
            self.f_auth.addItem(label, k)
        self.f_user = QLineEdit()
        self.f_pw = QLineEdit()
        self.f_pw.setEchoMode(QLineEdit.Password)
        self.f_pw.setPlaceholderText("unverändert" if KWALLET else "KWallet nicht gefunden – wird beim Verbinden abgefragt")
        self.f_key = QLineEdit()
        self.f_key.setPlaceholderText("~/.ssh/id_ed25519 (nur zur Erinnerung – Anmeldung über ssh-agent)")
        self.f_path = QLineEdit()
        self.f_path.setPlaceholderText("/ (Startordner auf dem Server)")
        self.f_side = QCheckBox("In der Navigation unter „Server“ zeigen")
        self.f_auto = QCheckBox("Beim Start von Neo Explorer verbinden")
        form.addRow("Name:", self.f_name)
        form.addRow("Gruppe:", self.f_group)
        form.addRow("Protokoll:", self.f_proto)
        form.addRow("Server:", self.f_host)
        form.addRow("Port:", self.f_port)
        form.addRow("Anmeldung:", self.f_auth)
        form.addRow("Benutzer:", self.f_user)
        form.addRow("Passwort:", self.f_pw)
        form.addRow("Schlüssel:", self.f_key)
        form.addRow("Startordner:", self.f_path)
        form.addRow("", self.f_side)
        form.addRow("", self.f_auto)
        self.f_url = QLabel()
        self.f_url.setObjectName("dim")
        self.f_url.setWordWrap(True)
        self.f_url.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Adresse:", self.f_url)
        hint = QLabel("Passwörter liegen in KWallet, nicht in den Einstellungen. Verbunden wird über kio-fuse – "
                      "danach gehen Vor/Zurück, Tabs, Vorschau und Ziehen wie in lokalen Ordnern.")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        form.addRow("", hint)
        right = QVBoxLayout()
        right.addLayout(form)
        right.addStretch(1)
        btns = QHBoxLayout()
        btns.addStretch(1)
        for label, slot in (("Verbinden", self._connect), ("In neuem Tab", lambda: self._connect(True)),
                            ("Schließen", self.accept)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            btns.addWidget(b)
        right.addLayout(btns)
        self.form_box = QWidget()
        self.form_box.setLayout(right)
        root.addWidget(self.form_box, 3)
        outer = QVBoxLayout(self)
        outer.addLayout(root)
        for w in (self.f_name, self.f_host, self.f_user, self.f_path, self.f_key):
            w.textEdited.connect(lambda *_: self._store())
        self.f_pw.textEdited.connect(lambda *_: self._store())
        self.f_group.currentTextChanged.connect(lambda *_: self._store(regroup=False))
        self.f_group.lineEdit().editingFinished.connect(lambda: self._fill(self.cur["id"]) if self.cur else None)
        self.f_proto.currentIndexChanged.connect(lambda *_: self._store())
        self.f_port.valueChanged.connect(lambda *_: self._store())
        self.f_auth.currentIndexChanged.connect(lambda *_: self._store())
        self.f_side.toggled.connect(lambda *_: self._store())
        self.f_auto.toggled.connect(lambda *_: self._store())
        self._fill(select)
        neo_frame(self, win)

    # Liste
    def _fill(self, select=None):
        self._loading = True
        self.tree.clear()
        groups = {}
        target = None
        for srv in sorted(self.items, key=lambda x: ((x.get("group") or "").lower(), (x.get("name") or "").lower())):
            g = (srv.get("group") or "").strip()
            parent = self.tree
            if g:
                parent = groups.get(g)
                if parent is None:
                    parent = groups[g] = QTreeWidgetItem(self.tree, [g])
                    parent.setIcon(0, theme_icon("folder"))
                    parent.setFlags(Qt.ItemIsEnabled)
                    parent.setExpanded(True)
            it = QTreeWidgetItem(parent, [srv.get("name") or srv.get("host") or "Server"])
            it.setIcon(0, theme_icon("network-server", "folder-network"))
            it.setData(0, Qt.UserRole, srv["id"])
            it.setToolTip(0, hide_password(server_url(srv)))
            if srv["id"] == select:
                target = it
        self.f_group.blockSignals(True)
        self.f_group.clear()
        self.f_group.addItem("")
        for g in sorted(groups):
            self.f_group.addItem(g)
        self.f_group.blockSignals(False)
        self.tree.expandAll()
        self._loading = False
        if target is None:
            target = next((self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())
                           if self.tree.topLevelItem(i).data(0, Qt.UserRole)), None)
            if target is None and self.tree.topLevelItemCount():
                g = self.tree.topLevelItem(0)
                target = g.child(0) if g.childCount() else None
        if target is not None:
            self.tree.setCurrentItem(target)
        self._pick()

    def _srv(self):
        it = self.tree.currentItem()
        sid = it.data(0, Qt.UserRole) if it is not None else None
        return next((x for x in self.items if x["id"] == sid), None)

    def _pick(self):
        if getattr(self, "_loading", False):
            return
        srv = self.cur = self._srv()
        self._loading = True
        srv = srv or {}
        self.f_name.setText(srv.get("name", ""))
        self.f_group.setCurrentText(srv.get("group", ""))
        self.f_proto.setCurrentIndex(max(0, self.f_proto.findData(srv.get("proto", "sftp"))))
        self.f_host.setText(srv.get("host", ""))
        self.f_port.setValue(int(srv.get("port") or 0))
        self.f_auth.setCurrentIndex(max(0, self.f_auth.findData(srv.get("auth", "password"))))
        self.f_user.setText(srv.get("user", ""))
        self.f_pw.setText(self.pw_new.get(srv.get("id"), ""))
        self.f_key.setText(srv.get("keyfile", ""))
        self.f_path.setText(srv.get("path", ""))
        self.f_side.setChecked(srv.get("sidebar", True))
        self.f_auto.setChecked(srv.get("autoconnect", False))
        self._loading = False
        self._update_form()

    def _update_form(self):
        auth = self.f_auth.currentData()
        self.f_user.setEnabled(auth != "anon")
        self.f_pw.setEnabled(auth == "password")
        self.f_key.setEnabled(auth == "key")
        self.f_url.setText(hide_password(server_url(self.cur)) if self.cur else "")

    def _store(self, regroup=False):
        if getattr(self, "_loading", False):
            return
        if self.cur is None:                       # Felder ohne gewählten Server ausgefüllt → neuen anlegen
            self.cur = dict(id=hashlib.md5(os.urandom(8)).hexdigest()[:10], sidebar=True, autoconnect=False)
            self.items.append(self.cur)
            self._loading = True
            sel = self.cur["id"]
            it = QTreeWidgetItem(self.tree, ["Neuer Server"])
            it.setIcon(0, theme_icon("network-server", "folder-network"))
            it.setData(0, Qt.UserRole, sel)
            self.tree.setCurrentItem(it)
            self._loading = False
        srv = self.cur
        srv.update(name=self.f_name.text().strip(), group=self.f_group.currentText().strip(),
                   proto=self.f_proto.currentData(), host=self.f_host.text().strip(), port=self.f_port.value(),
                   auth=self.f_auth.currentData(), user=self.f_user.text().strip(), keyfile=self.f_key.text().strip(),
                   path=self.f_path.text().strip(), sidebar=self.f_side.isChecked(), autoconnect=self.f_auto.isChecked())
        if self.f_pw.text():
            self.pw_new[srv["id"]] = self.f_pw.text()
        it = self.tree.currentItem()
        if it is not None:
            it.setText(0, srv["name"] or srv["host"] or "Server")
        self._update_form()
        self._save()

    def _save(self):
        self.win.cfg["servers"] = json.dumps(self.items, ensure_ascii=False)

    def _flush_passwords(self):
        for sid, pw in list(self.pw_new.items()):
            srv = next((x for x in self.items if x["id"] == sid), None)
            if srv and srv.get("user"):
                wallet_write(server_url(srv), srv["user"], pw)
        self.pw_new.clear()

    # Knöpfe
    def _new(self, base=None):
        srv = dict(base or {}, id=hashlib.md5(os.urandom(8)).hexdigest()[:10])
        if not base:
            srv.update(name="Neuer Server", group=(self.cur or {}).get("group", ""), proto="sftp", host="", port=0,
                       auth="password", user="", path="", keyfile="", sidebar=True, autoconnect=False)
        else:
            srv["name"] = (base.get("name") or "Server") + " (Kopie)"
        self.items.append(srv)
        self._save()
        self._fill(srv["id"])
        self.f_name.setFocus()
        self.f_name.selectAll()

    def _dup(self):
        if self.cur:
            self._new(dict(self.cur))

    def _delete(self):
        srv = self.cur
        if not srv or neo_question(self, "Server löschen", f"„{srv.get('name')}“ aus dem Server-Manager löschen?") != QMessageBox.Yes:
            return
        self.items = [x for x in self.items if x["id"] != srv["id"]]
        self.pw_new.pop(srv["id"], None)
        self._save()
        self._fill()

    def _import_fz(self):
        f = Path.home() / ".config/filezilla/sitemanager.xml"
        if not f.exists():
            from PySide6.QtWidgets import QFileDialog
            name, _ = QFileDialog.getOpenFileName(self, "sitemanager.xml von FileZilla", str(Path.home()), "FileZilla (*.xml)")
            if not name:
                return
            f = Path(name)
        try:
            sites = filezilla_sites(f)
        except (OSError, ValueError, Exception) as e:  # noqa: BLE001
            neo_warning(self, "Import", f"Die Datei ließ sich nicht lesen:\n{e}")
            return
        have = {(x.get("proto"), x.get("host"), x.get("user"), x.get("port")) for x in self.items}
        new = [(srv, pw) for srv, pw in sites if (srv["proto"], srv["host"], srv["user"], srv["port"]) not in have]
        if not new:
            neo_information(self, "Import", "Alle Server aus FileZilla sind schon vorhanden.")
            return
        pw_count = 0
        for srv, pw in new:
            self.items.append(srv)
            if pw and srv["user"] and wallet_write(server_url(srv), srv["user"], pw):
                pw_count += 1
        self._save()
        self._fill(new[0][0]["id"])
        msg = f"{len(new)} Server aus FileZilla übernommen."
        if pw_count:
            msg += f"\n{pw_count} Passwörter liegen jetzt in KWallet."
        if any(s["proto"] == "ftps" for s, _p in new):
            msg += "\n\nHinweis: FTPS klappt nur, wenn KDE es unterstützt – sonst Protokoll auf SFTP oder FTP stellen."
        neo_information(self, "Import", msg)

    def _connect(self, new_tab=False):
        srv = self.cur
        if not srv or not srv.get("host"):
            return
        self._flush_passwords()
        self.accept()
        self.win.connect_server(srv, new_tab)

    def accept(self):
        self._flush_passwords()
        self._save()
        super().accept()

    def reject(self):
        self.accept()


# ── Eigenes Eigenschaften-Fenster (Allgemein, Details, Berechtigungen, Vorherige Versionen) ──

class SizeJob(QThread):
    # Python-Zahlen statt Qt-int: int ist 32 Bit – ab 2 GiB kamen negative Größen heraus
    done = Signal(object, object, object, object)  # Größe, Größe auf Datenträger, Dateien, Ordner

    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = paths
        self.stop = False

    def run(self):
        size = disk = files = dirs = 0
        last = time.monotonic()
        stack = []
        for p in self.paths:
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if stat.S_ISDIR(st.st_mode):
                stack.append(p)
            else:
                size += st.st_size
                disk += getattr(st, "st_blocks", 0) * 512
                files += 1
        while stack and not self.stop:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        try:
                            st = e.stat(follow_symlinks=False)
                        except OSError:
                            continue
                        if stat.S_ISDIR(st.st_mode):
                            dirs += 1
                            stack.append(e.path)
                        else:
                            files += 1
                            size += st.st_size
                            disk += getattr(st, "st_blocks", 0) * 512
            except OSError:
                pass
            if time.monotonic() - last > 0.3:
                self.done.emit(size, disk, files, dirs)
                last = time.monotonic()
        self.done.emit(size, disk, files, dirs)


def snapshot_versions(path):
    """Ältere Stände einer Datei/eines Ordners in Snapper-Snapshots (btrfs): [(Nr, Datum, Beschreibung, Pfad)].
    Gibt (Liste, Hinweis) zurück – Hinweis, wenn /.snapshots nicht lesbar ist."""
    path = os.path.abspath(path)
    found, note = [], ""
    for mnt in sorted({"/", "/home", QStorageInfo(path).rootPath() or "/"}, key=len, reverse=True):
        if not (path == mnt or path.startswith(mnt.rstrip("/") + "/")):
            continue
        snapdir = os.path.join(mnt, ".snapshots")
        if not os.path.isdir(snapdir):
            continue
        rel = os.path.relpath(path, mnt)
        try:
            nums = [d for d in os.listdir(snapdir) if d.isdigit()]
        except PermissionError:
            note = (f"{snapdir} ist nur mit Administratorrechten lesbar. „Als Administrator öffnen“ zeigt die Snapshots, "
                    "oder: sudo chmod 755 " + snapdir)
            continue
        except OSError:
            continue
        for n in sorted(nums, key=int, reverse=True):
            cand = os.path.join(snapdir, n, "snapshot", rel)
            if not os.path.lexists(cand):
                continue
            date, desc = "", ""
            try:
                import xml.etree.ElementTree as ET
                info = ET.parse(os.path.join(snapdir, n, "info.xml")).getroot()
                date = (info.findtext("date") or "").strip()
                desc = (info.findtext("description") or "").strip()
            except (OSError, Exception):  # noqa: BLE001
                pass
            if date:
                dt = QDateTime.fromString(date, "yyyy-MM-dd HH:mm:ss")
                dt.setTimeZone(QTimeZone.utc())
                date = LOCALE.toString(dt.toLocalTime(), "dd.MM.yyyy HH:mm") if dt.isValid() else date
            try:
                mt = os.lstat(cand).st_mtime
            except OSError:
                mt = 0
            found.append((int(n), date, desc, cand, mt))
        if found:
            break
    # gleiche Stände nur einmal zeigen (Änderungszeit + Größe)
    out, seen = [], set()
    for n, date, desc, cand, mt in found:
        try:
            key = (mt, os.lstat(cand).st_size) if not os.path.isdir(cand) else (n,)
        except OSError:
            key = (n,)
        if key in seen:
            continue
        seen.add(key)
        out.append((n, date, desc, cand))
    return out, note


class PropertiesDialog(QDialog):
    def __init__(self, win, paths):
        # eigenes Fenster (nicht modal): Explorer bleibt bedienbar, mehrere gleichzeitig möglich
        super().__init__(None)
        self.setWindowFlag(Qt.Window, True)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setWindowIcon(win.windowIcon())
        win.destroyed.connect(self.close)
        self.win, self.paths = win, paths
        one = len(paths) == 1
        p = paths[0]
        name = os.path.basename(p.rstrip("/")) or p
        self.setWindowTitle(f"Eigenschaften von „{name}“" if one else f"Eigenschaften – {len(paths)} Elemente")
        self.resize(520, 600)
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        lay.addWidget(tabs)
        tabs.addTab(self._general(), "Allgemein")
        if one and not os.path.isdir(p):
            tabs.addTab(self._details(p), "Details")
        if one:
            tabs.addTab(self._perms(p), "Berechtigungen")
            tabs.addTab(self._versions(p), "Vorherige Versionen")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel | QDialogButtonBox.Apply)
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.button(QDialogButtonBox.Apply).setText("Übernehmen")
        bb.accepted.connect(lambda: (self.apply(), self.accept()))
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Apply).clicked.connect(self.apply)
        lay.addWidget(bb)
        if hasattr(win, "_kde_properties"):
            more = QPushButton("KDE-Dialog …")
            more.setToolTip("Den KDE-Eigenschaften-Dialog öffnen (mehr Einstellungen)")
            more.clicked.connect(lambda: (win._kde_properties(paths), self.reject()))
            bb.addButton(more, QDialogButtonBox.ResetRole)
        neo_frame(self, win, minimizable=True)

    def done(self, r):
        job = getattr(self, "size_job", None)
        if job is not None:
            job.stop = True
            job.wait(2000)
        super().done(r)

    # Allgemein
    def _general(self):
        w = QWidget()
        f = QFormLayout(w)
        f.setVerticalSpacing(8)
        paths = self.paths
        p = paths[0]
        one = len(paths) == 1
        fi = QFileInfo(p)
        head = QHBoxLayout()
        ic = QLabel()
        icon = self.win.icon_provider.icon(fi) if one else theme_icon("folder-documents", "folder")
        pm = self.win.thumbs.peek(p) if one and not fi.isDir() else None
        ic.setPixmap(QPixmap(pm).scaled(48, 48, Qt.KeepAspectRatio, Qt.SmoothTransformation) if pm else icon.pixmap(48, 48))
        head.addWidget(ic)
        self.name_edit = QLineEdit(fi.fileName() if one else f"{len(paths)} Elemente")
        self.name_edit.setEnabled(one and os.access(os.path.dirname(p) or "/", os.W_OK))
        head.addWidget(self.name_edit, 1)
        f.addRow(head)
        if one:
            kind = "Ordner" if fi.isDir() else MIME_DB.mimeTypeForFile(fi).comment()
            if fi.isSymLink():
                kind += f" (Verknüpfung → {fi.symLinkTarget()})"
            f.addRow("Typ:", self._sel(kind))
            if not fi.isDir():
                app = default_app_name(p)
                if app:
                    f.addRow("Öffnen mit:", self._sel(app))
        f.addRow("Ort:", self._sel(os.path.dirname(p) if one else os.path.commonpath(paths)))
        self.size_lbl = self._sel("wird berechnet …")
        self.disk_lbl = self._sel("")
        f.addRow("Größe:", self.size_lbl)
        f.addRow("Größe auf Datenträger:", self.disk_lbl)
        if any(os.path.isdir(x) for x in paths) or not one:
            self.count_lbl = self._sel("")
            f.addRow("Inhalt:", self.count_lbl)
        if one:
            loc = LOCALE
            st = os.lstat(p)
            birth = fi.birthTime()
            if birth.isValid():
                f.addRow("Erstellt:", self._sel(loc.toString(birth, "dddd, d. MMMM yyyy, HH:mm:ss")))
            f.addRow("Geändert:", self._sel(loc.toString(fi.lastModified(), "dddd, d. MMMM yyyy, HH:mm:ss")))
            f.addRow("Letzter Zugriff:", self._sel(loc.toString(fi.lastRead(), "dddd, d. MMMM yyyy, HH:mm:ss")))
            self.ro = QCheckBox("Schreibgeschützt (für alle)")
            self.ro.setChecked(not (st.st_mode & 0o222))
            self.ro.setEnabled(os.access(p, os.W_OK) or st.st_uid == os.getuid())
            self.hidden = QCheckBox("Versteckt (Name mit Punkt)")
            self.hidden.setChecked(fi.fileName().startswith("."))
            f.addRow("Attribute:", self.ro)
            f.addRow("", self.hidden)
            try:
                sv = QStorageInfo(p)
                f.addRow("Laufwerk:", self._sel(f"{volume_name(sv) or title_for(sv.rootPath())} · {bytes(sv.fileSystemType()).decode()} · "
                                                f"{human_size(sv.bytesAvailable())} frei"))
            except Exception:  # noqa: BLE001
                pass
        self.size_job = SizeJob(paths, self)
        self.size_job.done.connect(self._sizes)
        self.size_job.start()
        return w

    def _sizes(self, size, disk, files, dirs):
        self.size_lbl.setText(f"{human_size(size)}  ({LOCALE.toString(size)} Bytes)")
        self.disk_lbl.setText(f"{human_size(disk)}  ({LOCALE.toString(disk)} Bytes)")
        if hasattr(self, "count_lbl"):
            self.count_lbl.setText(f"{LOCALE.toString(files)} Dateien, {LOCALE.toString(dirs)} Ordner")

    @staticmethod
    def _sel(text):
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        return lab

    # Details
    def _details(self, p):
        w = QWidget()
        f = QFormLayout(w)
        f.setVerticalSpacing(6)
        suf = Path(p).suffix[1:].lower()
        rows = []
        if suf in IMAGE_SUFFIXES:
            r = QImageReader(p)
            size = r.size()
            if size.isValid():
                rows.append(("Abmessungen", f"{size.width()} × {size.height()} Pixel"))
            rows.append(("Format", bytes(r.format()).decode().upper()))
            img = r.read() if os.path.getsize(p) < 80 * 1024 ** 2 else QImage()
            keys = {"Exif.Image.Make": "Kamerahersteller", "Exif.Image.Model": "Kameramodell",
                    "Exif.Photo.DateTimeOriginal": "Aufnahmedatum", "Exif.Photo.FNumber": "Blende",
                    "Exif.Photo.ExposureTime": "Belichtungszeit", "Exif.Photo.ISOSpeedRatings": "ISO",
                    "Exif.Photo.FocalLength": "Brennweite"}
            for k in img.textKeys() if not img.isNull() else []:
                rows.append((keys.get(k, k), img.text(k)[:200]))
            exif = exif_info(p)
            rows += [(k, v) for k, v in exif if (k, v) not in rows]
        if suf in MEDIA_SUFFIXES:
            info = probe_media(p)
            if info.get("duration"):
                rows.append(("Länge", fmt_duration(info["duration"])))
            if info.get("dims"):
                rows.append(("Bildgröße", f"{info['dims'][0]} × {info['dims'][1]}"))
            for k, label in (("title", "Titel"), ("artist", "Interpret"), ("album_artist", "Albuminterpret"), ("album", "Album")):
                if info.get(k):
                    rows.append((label, info[k]))
        rating = get_rating(p)
        if rating:
            rows.append(("Bewertung", "★" * rating + "☆" * (5 - rating)))
        tags = get_tags(p)
        if tags:
            rows.append(("Schlagwörter", ", ".join(tags)))
        try:
            mt = MIME_DB.mimeTypeForFile(p)
            rows.append(("MIME-Typ", mt.name()))
        except Exception:  # noqa: BLE001
            pass
        if not rows:
            rows.append(("", "Keine weiteren Angaben"))
        for k, v in rows:
            f.addRow(f"{k}:" if k else "", self._sel(str(v)))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(w)
        return area

    # Berechtigungen
    def _perms(self, p):
        w = QWidget()
        lay = QVBoxLayout(w)
        st = os.lstat(p)
        try:
            import pwd
            import grp
            owner = pwd.getpwuid(st.st_uid).pw_name
            group = grp.getgrgid(st.st_gid).gr_name
        except (KeyError, ImportError):
            owner, group = str(st.st_uid), str(st.st_gid)
        f = QFormLayout()
        f.addRow("Besitzer:", self._sel(owner))
        f.addRow("Gruppe:", self._sel(group))
        lay.addLayout(f)
        grid = QGridLayout()
        grid.addWidget(QLabel(""), 0, 0)
        for c, label in enumerate(("Lesen", "Schreiben", "Ausführen" if not os.path.isdir(p) else "Öffnen"), 1):
            grid.addWidget(QLabel(label), 0, c)
        self.perm_boxes = {}
        mine = st.st_uid == os.getuid()
        for r, (label, shift) in enumerate((("Besitzer", 6), ("Gruppe", 3), ("Andere", 0)), 1):
            grid.addWidget(QLabel(label), r, 0)
            for c, bit in enumerate((4, 2, 1), 1):
                cb = QCheckBox()
                cb.setChecked(bool(st.st_mode & (bit << shift)))
                cb.setEnabled(mine)
                grid.addWidget(cb, r, c)
                self.perm_boxes[bit << shift] = cb
        lay.addLayout(grid)
        self.perm_mode = stat.S_IMODE(st.st_mode)
        self.perm_lbl = QLabel()
        self.perm_lbl.setObjectName("dim")
        lay.addWidget(self.perm_lbl)
        for cb in self.perm_boxes.values():
            cb.toggled.connect(self._perm_text)
        self._perm_text()
        if os.path.isdir(p) and mine:
            self.perm_rec = QCheckBox("Auch für alle enthaltenen Dateien und Ordner übernehmen")
            lay.addWidget(self.perm_rec)
        if not mine:
            hint = QLabel(f"Gehört „{owner}“ – ändern nur mit Administratorrechten (Rechtsklick ▸ Als Administrator öffnen).")
            hint.setObjectName("dim")
            hint.setWordWrap(True)
            lay.addWidget(hint)
        lay.addStretch(1)
        return w

    def _perm_bits(self):
        mode = self.perm_mode & ~0o777
        for bit, cb in self.perm_boxes.items():
            if cb.isChecked():
                mode |= bit
        return mode

    def _perm_text(self):
        m = self._perm_bits()
        self.perm_lbl.setText(f"Oktal: {m & 0o7777:04o}   ·   {stat.filemode(m | stat.S_IFREG)[1:]}")

    # Vorherige Versionen
    def _versions(self, p):
        w = QWidget()
        lay = QVBoxLayout(w)
        info = QLabel("Ältere Stände aus Snapper-Snapshots (btrfs). Öffnen zeigt den alten Stand, "
                      "Wiederherstellen kopiert ihn zurück (bei gleichem Namen wirst du gefragt).")
        info.setWordWrap(True)
        info.setObjectName("dim")
        lay.addWidget(info)
        self.ver_list = QTreeWidget()
        self.ver_list.setHeaderLabels(["Datum", "Snapshot", "Beschreibung"])
        self.ver_list.setRootIsDecorated(False)
        self.ver_list.itemDoubleClicked.connect(lambda it, _c: self._ver_open(it))
        lay.addWidget(self.ver_list, 1)
        self.ver_note = QLabel("Wird gesucht …")
        self.ver_note.setWordWrap(True)
        self.ver_note.setObjectName("dim")
        lay.addWidget(self.ver_note)
        row = QHBoxLayout()
        row.addStretch(1)
        for label, slot in (("Öffnen", lambda: self._ver_open(self.ver_list.currentItem())),
                            ("Wiederherstellen …", lambda: self._ver_restore(self.ver_list.currentItem()))):
            b = QPushButton(label)
            b.clicked.connect(slot)
            row.addWidget(b)
        lay.addLayout(row)
        QTimer.singleShot(50, lambda: self._ver_fill(p))
        return w

    def _ver_fill(self, p):
        versions, note = snapshot_versions(p)
        for n, date, desc, cand in versions:
            it = QTreeWidgetItem([date or "?", f"#{n}", desc])
            it.setData(0, Qt.UserRole, cand)
            self.ver_list.addTopLevelItem(it)
        for c in range(3):
            self.ver_list.resizeColumnToContents(c)
        if versions:
            self.ver_list.setCurrentItem(self.ver_list.topLevelItem(0))
        self.ver_note.setText(note or ("" if versions else "Keine vorherigen Versionen gefunden "
                                       "(kein Snapper-Snapshot enthält dieses Element)."))

    def _ver_open(self, it):
        if it is None:
            return
        cand = it.data(0, Qt.UserRole)
        if os.path.isdir(cand):
            self.win.add_tab(cand)
        else:
            self.win.open_path(cand)

    def _ver_restore(self, it):
        if it is None:
            return
        cand = it.data(0, Qt.UserRole)
        target = os.path.dirname(self.paths[0])
        if neo_question(self, "Wiederherstellen", f"Den Stand vom {it.text(0)} nach „{target}“ zurückkopieren?\n\n"
                                "Gibt es die Datei dort noch, kannst du ersetzen oder beide behalten.") != QMessageBox.Yes:
            return
        self.win.transfer([cand], target, False)
        self.accept()

    # Übernehmen
    def apply(self):
        p = self.paths[0]
        if len(self.paths) != 1 or not os.path.lexists(p):
            return
        try:
            if hasattr(self, "perm_boxes") and self.perm_boxes and next(iter(self.perm_boxes.values())).isEnabled():
                mode = self._perm_bits()
                if mode != self.perm_mode:
                    os.chmod(p, mode)
                    self.perm_mode = mode
                if getattr(self, "perm_rec", None) is not None and self.perm_rec.isChecked():
                    for folder, dirs, files in os.walk(p):
                        for d in dirs:
                            os.chmod(os.path.join(folder, d), mode)
                        for fname in files:
                            fp = os.path.join(folder, fname)
                            if not os.path.islink(fp):
                                os.chmod(fp, mode & ~0o111 | (os.lstat(fp).st_mode & 0o111))
            if hasattr(self, "ro") and self.ro.isEnabled():
                st = os.lstat(p)
                cur_ro = not (st.st_mode & 0o222)
                if self.ro.isChecked() != cur_ro:
                    os.chmod(p, (st.st_mode & ~0o222) if self.ro.isChecked() else (st.st_mode | 0o200))
            new = self.name_edit.text().strip()
            if hasattr(self, "hidden"):
                base = new.lstrip(".") if new else new
                new = ("." + base) if self.hidden.isChecked() else base
            if new and new != os.path.basename(p) and "/" not in new:
                dst = os.path.join(os.path.dirname(p), new)
                if os.path.lexists(dst):
                    neo_warning(self, "Umbenennen", f"„{new}“ gibt es dort schon.")
                    return
                os.rename(p, dst)
                self.win.push_undo(("rename", [(p, dst)]))
                self.paths = [dst]
                self.name_edit.setText(new)
        except OSError as e:
            neo_warning(self, "Eigenschaften", plain_error(e))


def has_kio_admin():
    pats = ["/usr/lib/qt6/plugins/kf6/kio/admin.so", "/usr/lib64/qt6/plugins/kf6/kio/admin.so",
            "/usr/lib/x86_64-linux-gnu/qt6/plugins/kf6/kio/admin.so"]
    return any(os.path.exists(x) for x in pats)


def exif_info(path):
    """Ein paar EXIF-Angaben über exiftool oder exiv2, falls installiert (sonst leer)."""
    tool = shutil.which("exiftool")
    out = []
    try:
        if tool:
            r = subprocess.run([tool, "-s2", "-Make", "-Model", "-DateTimeOriginal", "-ExposureTime", "-FNumber", "-ISO",
                                "-FocalLength", "-LensModel", "-GPSPosition", path], capture_output=True, text=True, timeout=6)
            names = {"Make": "Kamerahersteller", "Model": "Kameramodell", "DateTimeOriginal": "Aufnahmedatum",
                     "ExposureTime": "Belichtungszeit", "FNumber": "Blende", "ISO": "ISO", "FocalLength": "Brennweite",
                     "LensModel": "Objektiv", "GPSPosition": "GPS-Position"}
            for line in r.stdout.splitlines():
                k, _sep, v = line.partition(": ")
                if k in names and v:
                    out.append((names[k], v))
    except (OSError, subprocess.SubprocessError):
        pass
    return out


def default_app_name(path):
    try:
        mt = MIME_DB.mimeTypeForFile(path).name()
        r = subprocess.run(["xdg-mime", "query", "default", mt], capture_output=True, text=True, timeout=3)
        desktop = r.stdout.strip()
        if not desktop:
            return ""
        for base in QStandardPaths.standardLocations(QStandardPaths.ApplicationsLocation):
            f = Path(base) / desktop
            if f.exists():
                for line in f.read_text(errors="replace").splitlines():
                    if line.startswith("Name="):
                        return line[5:]
        return desktop.removesuffix(".desktop")
    except (OSError, subprocess.SubprocessError):
        return ""


# ── Über Neo Explorer, Updater (Kanal Stabil = Releases, Beta = jede Version auf main) ──

GITHUB_REPO = "RembrandtZ4/Neo-Explorer"
PYSIDE_VERSION = QT_VERSION = "?"
REPO_URL = f"https://github.com/{GITHUB_REPO}"


def version_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))
    return tuple(int(x) for x in nums[:4]) or (0,)


def _http_get(url, timeout=15, head=False):
    # urllib erst beim ersten Gebrauch laden – aber im Hauptthread (siehe UpdateCheck.start): ein Import im
    # Hintergrund-Thread blieb unter PySide6 hängen
    import urllib.request
    req = urllib.request.Request(url, method="HEAD" if head else "GET",
                                 headers={"User-Agent": f"{APP_NAME}/{VERSION}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return (r.geturl() if head else r.read().decode("utf-8", errors="replace"))


def release_notes(readme, newer_than, upto):
    """Änderungen aus dem README (deutsche Zeilen bevorzugt) für alle Versionen > installiert und <= Ziel."""
    lo, hi = version_tuple(newer_than), version_tuple(upto)
    found = {}
    for line in readme.splitlines():
        m = re.match(r"^- (\d+\.\d+\.\d+): (.+)$", line.strip())
        if not m:
            continue
        v = version_tuple(m.group(1))
        if lo < v <= hi:
            text = m.group(2)
            german = bool(re.search(r"[äöüß]| und | der | die ", text))
            if m.group(1) not in found or german:
                found[m.group(1)] = text
    return [(v, found[v]) for v in sorted(found, key=version_tuple, reverse=True)]


class UpdateCheck(QThread):
    result = Signal(dict)
    failed = Signal(str)

    def __init__(self, channel, parent=None):
        super().__init__(parent)
        self.channel = channel
        __import__("urllib.request")   # im Hauptthread vorladen (Import im Thread hing)

    def run(self):
        try:
            info = {"channel": self.channel}
            stable, stable_url, body = None, f"{REPO_URL}/releases/latest", ""
            try:
                d = json.loads(_http_get(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"))
                stable, stable_url, body = d.get("tag_name"), d.get("html_url") or stable_url, d.get("body") or ""
            except Exception:  # noqa: BLE001 – API-Limit o. Ä.: Weiterleitung der Release-Seite lesen
                try:
                    final = _http_get(f"{REPO_URL}/releases/latest", head=True)
                    m = re.search(r"/releases/tag/(v?[0-9][0-9A-Za-z.\-]*)$", final)
                    stable = m.group(1) if m else None
                except Exception:  # noqa: BLE001
                    stable = None
            info.update(stable=stable.lstrip("v") if stable else None, stable_tag=stable, stable_url=stable_url, body=body)
            target, ref = info["stable"], stable
            if self.channel == "beta":
                pkg = _http_get(f"https://raw.githubusercontent.com/{GITHUB_REPO}/main/PKGBUILD")
                m = re.search(r"^pkgver=(\S+)", pkg, re.M)
                main_v = m.group(1) if m else None
                pre, pre_tag = None, None
                try:
                    rels = json.loads(_http_get(f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=10"))
                    pres = [r for r in rels if r.get("prerelease") and r.get("tag_name")]
                    if pres:
                        pre_tag = max(pres, key=lambda r: version_tuple(r["tag_name"]))["tag_name"]
                        pre = pre_tag.lstrip("v")
                except Exception:  # noqa: BLE001
                    pass
                cands = [(main_v, "main"), (pre, pre_tag), (info["stable"], stable)]
                cands = [c for c in cands if c[0]]
                if cands:
                    target, ref = max(cands, key=lambda c: version_tuple(c[0]))
            info.update(target=target, ref=ref)
            if target and version_tuple(target) > version_tuple(VERSION):
                try:
                    readme = _http_get(f"https://raw.githubusercontent.com/{GITHUB_REPO}/{ref}/README.md")
                    info["notes"] = release_notes(readme, VERSION, target)
                except Exception:  # noqa: BLE001
                    info["notes"] = []
            self.result.emit(info)
        except Exception as e:  # noqa: BLE001
            self.failed.emit(str(e) or e.__class__.__name__)


def update_script(ref):
    """Neue Version bauen und installieren, ohne den eigenen Git-Ordner anzufassen:
    frisch klonen (Tag bzw. main), makepkg, Installation über pkexec (KDE fragt nach dem Passwort)."""
    branch = shlex.quote(ref)
    return f"""set -e
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo "▸ Lade {ref} von GitHub …"
git clone -q --depth 1 --branch {branch} {REPO_URL}.git "$tmp/neo"
cd "$tmp/neo"
echo "▸ Baue das Paket …"
makepkg -f --noconfirm --nodeps 2>&1 | grep -E '^(==>|  ->)' || true
pkg=$(ls neo-explorer-*.pkg.tar.* | head -1)
[ -n "$pkg" ] || {{ echo "Paket wurde nicht gebaut"; exit 1; }}
echo "▸ Installiere $pkg (Passwort-Abfrage von KDE) …"
pkexec pacman -U --noconfirm "$PWD/$pkg"
echo "✓ Fertig"
"""


COMPONENTS = [  # Anzeige, Paket, Befehl zum Prüfen, wofür
    ("kio-fuse", "kio-fuse", None, "Netzlaufwerke (smb://, sftp:// …)"),
    ("kio-admin", "kio-admin", None, "Als Administrator öffnen"),
    ("KDE-Werkzeuge (kioclient)", "kde-cli-tools", "kioclient", "Papierkorb, Öffnen mit, Kopieren übers Netz"),
    ("FFmpeg (ffprobe)", "ffmpeg", "ffprobe", "Video-Vorschaubilder, Länge/Interpret"),
    ("ffmpegthumbnailer", "ffmpegthumbnailer", "ffmpegthumbnailer", "Video-Vorschaubilder (schneller)"),
    ("Qt Multimedia FFmpeg", "qt6-multimedia-ffmpeg", None, "Videos/Musik im Vorschaufenster abspielen"),
    ("Poppler (pdftoppm)", "poppler", "pdftoppm", "PDF-Vorschau"),
    ("udisks2 (udisksctl)", "udisks2", "udisksctl", "Laufwerke einhängen/auswerfen, ISO bereitstellen"),
    ("ripgrep", "ripgrep", "rg", "Schnelle Suche im Dateiinhalt"),
    ("7-Zip", "7zip", "7z", "Entpacken/Komprimieren"),
    ("ExifTool", "perl-image-exiftool", "exiftool", "Kamera-Angaben in den Eigenschaften"),
    ("KWallet (kwallet-query)", "kwallet", "kwallet-query", "Passwörter für Netzlaufwerke/Server"),
    ("Konsole", "konsole", "konsole", "Im Terminal öffnen"),
    ("Git", "git", "git", "Updates installieren"),
    ("makepkg (base-devel)", "pacman", "makepkg", "Updates bauen"),
]


def component_versions():
    pkgs = [c[1] for c in COMPONENTS]
    have = {}
    if shutil.which("pacman"):
        try:
            r = subprocess.run(["pacman", "-Q", *pkgs], capture_output=True, text=True, timeout=10)
            for line in r.stdout.splitlines():
                name, _sp, ver = line.partition(" ")
                have[name] = ver
        except (OSError, subprocess.SubprocessError):
            pass
    out = []
    out.append(("Python", platform.python_version(), "Programmiersprache", True))
    out.append(("PySide6 / Qt", f"{PYSIDE_VERSION} / Qt {QT_VERSION}", "Oberfläche", True))
    for label, pkg, cmd, why in COMPONENTS:
        ver = have.get(pkg)
        ok = bool(ver) or bool(cmd and shutil.which(cmd))
        if pkg == "kio-admin" and not ok:
            ok = has_kio_admin()
        out.append((label, ver or ("installiert" if ok else f"fehlt – sudo pacman -S {pkg}"), why, ok))
    return out


class ComponentJob(QThread):
    done = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        global PYSIDE_VERSION, QT_VERSION
        import PySide6
        from PySide6.QtCore import qVersion
        PYSIDE_VERSION, QT_VERSION = PySide6.__version__, qVersion()

    def run(self):
        try:
            self.done.emit(component_versions())
        except Exception:  # noqa: BLE001
            self.done.emit([])


class AboutPage(QWidget):
    """Optionen ▸ Über: Version, Credits, Updater (Stabil/Beta), Bausteine, Datenordner."""

    def __init__(self, dlg, win):
        super().__init__()
        self.dlg, self.win = dlg, win
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 10)
        lay.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(16)
        ic = QLabel()
        ic.setPixmap(theme_icon(APP_ID, "system-file-manager").pixmap(72, 72))
        head.addWidget(ic, 0, Qt.AlignTop)
        tv = QVBoxLayout()
        tv.setSpacing(2)
        t1 = QLabel(APP_NAME)
        f = t1.font()
        f.setPointSizeF(f.pointSizeF() + 6)
        f.setWeight(QFont.DemiBold)
        t1.setFont(f)
        self.ver_lbl = QLabel(f"Version {VERSION}")
        self.ver_lbl.setObjectName("dim")
        t3 = QLabel("Dateimanager im Stil des Windows-11-Explorers – für KDE Plasma.")
        t3.setWordWrap(True)
        for w_ in (t1, self.ver_lbl, t3):
            tv.addWidget(w_)
        head.addLayout(tv, 1)
        lay.addLayout(head)
        cr = QLabel(f"Idee, Gestaltung und Tests: <b>RembrandtZ4</b><br>Programmiert gemeinsam mit Claude (Anthropic)<br>"
                    f"© 2026 RembrandtZ4 · Lizenz: GPL-3.0 · <a href=\"{REPO_URL}\">{REPO_URL.removeprefix('https://')}</a>")
        cr.setTextFormat(Qt.RichText)
        cr.setOpenExternalLinks(True)
        cr.setWordWrap(True)
        lay.addWidget(cr)

        lay.addSpacing(4)
        lay.addWidget(QLabel("<b>Updates</b>"))
        row = QHBoxLayout()
        row.addWidget(QLabel("Kanal:"))
        self.channel = QComboBox()
        self.channel.addItem("Stabil – nur Releases", "stable")
        self.channel.addItem("Beta – jede neue Version", "beta")
        self.channel.setCurrentIndex(max(0, self.channel.findData(win.cfg["updateChannel"])))
        self.channel.currentIndexChanged.connect(self._channel_changed)
        row.addWidget(self.channel)
        self.auto = QCheckBox("Automatisch prüfen (höchstens einmal am Tag)")
        self.auto.setChecked(win.cfg["updateAuto"])
        self.auto.toggled.connect(lambda v: win.cfg.__setitem__("updateAuto", v))
        row.addWidget(self.auto)
        row.addStretch(1)
        lay.addLayout(row)
        row = QHBoxLayout()
        self.check_btn = QPushButton("Nach Updates suchen")
        self.check_btn.clicked.connect(self.check)
        self.install_btn = QPushButton("Jetzt aktualisieren")
        self.install_btn.setVisible(False)
        self.install_btn.clicked.connect(self.install)
        self.restart_btn = QPushButton("Neu starten")
        self.restart_btn.setVisible(False)
        self.restart_btn.clicked.connect(restart_app)
        for b in (self.check_btn, self.install_btn, self.restart_btn):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.state = QLabel("")
        self.state.setWordWrap(True)
        self.state.setTextFormat(Qt.RichText)
        self.state.setOpenExternalLinks(True)
        lay.addWidget(self.state)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(150)
        self.log.setVisible(False)
        lay.addWidget(self.log)

        lay.addSpacing(4)
        lay.addWidget(QLabel("<b>Verwendete Bausteine</b>"))
        self.comp = QTreeWidget()
        self.comp.setHeaderLabels(["Baustein", "Version", "Wofür"])
        self.comp.setRootIsDecorated(False)
        self.comp.setMinimumHeight(170)
        lay.addWidget(self.comp, 1)
        thanks = QLabel("Danke an alle Projekte hier – ohne sie gäbe es Neo Explorer nicht.")
        thanks.setObjectName("dim")
        lay.addWidget(thanks)

        lay.addWidget(QLabel("<b>Datenordner</b>"))
        grid = QGridLayout()
        cache = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "neoexplorer"
        for r, (label, path) in enumerate((("Einstellungen", os.path.dirname(win.cfg.s.fileName())), ("Profile", str(PROFILE_DIR)),
                                           ("Sicherungen", str(BACKUP_DIR)), ("Zwischenspeicher", str(cache)))):
            grid.addWidget(QLabel(label + ":"), r, 0)
            pl = QLabel(path)
            pl.setTextInteractionFlags(Qt.TextSelectableByMouse)
            pl.setObjectName("dim")
            grid.addWidget(pl, r, 1)
            b = QPushButton("Öffnen")
            b.clicked.connect(lambda _=False, p=path: self._open_dir(p))
            grid.addWidget(b, r, 2)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)

        self.info = getattr(QApplication.instance(), "_update_info", None)
        if self.info:
            self._show(self.info)
        self.cjob = ComponentJob(win)
        self.cjob.done.connect(lambda rows: self._components(rows) if not _deleted(self) else None)
        win._comp_job = self.cjob
        self.cjob.start()

    def _open_dir(self, p):
        os.makedirs(p, exist_ok=True)
        self.win.add_tab(p)
        self.dlg.accept()

    def _components(self, rows):
        for label, ver, why, ok in rows:
            it = QTreeWidgetItem([label, ver, why])
            if not ok:
                it.setForeground(1, QColor("#e5484d"))
            self.comp.addTopLevelItem(it)
        for c in range(3):
            self.comp.resizeColumnToContents(c)

    def _channel_changed(self):
        self.win.cfg["updateChannel"] = self.channel.currentData()
        self.check()

    def check(self):
        self.check_btn.setEnabled(False)
        self.install_btn.setVisible(False)
        self.state.setText("Suche nach Updates …")
        job = UpdateCheck(self.channel.currentData(), self.win)   # am Fenster: darf die Optionen überleben
        self.win._update_jobs = [j for j in getattr(self.win, "_update_jobs", []) if j.isRunning()] + [job]

        def ok(info):
            QApplication.instance()._update_info = info
            self.win.cfg["updateLast"] = int(time.time())
            for w in explorers():
                w._mark_update(info)
            try:
                self._result(info)
            except RuntimeError:
                pass

        def bad(e):
            try:
                self.check_btn.setEnabled(True)
                self.state.setText(f"Keine Verbindung zu GitHub ({html_escape(e)}).")
            except RuntimeError:
                pass
        job.result.connect(ok)
        job.failed.connect(bad)
        job.start()

    def _result(self, info):
        self.check_btn.setEnabled(True)
        self._show(info)

    def _show(self, info):
        self.info = info
        target, stable = info.get("target"), info.get("stable")
        cur = version_tuple(VERSION)
        kind = ("Release" if stable and version_tuple(stable) == cur else
                "Beta-Version" if not stable or cur > version_tuple(stable) else "ältere Version")
        self.ver_lbl.setText(f"Version {VERSION} · {kind}" + (f" · neuestes Release: {stable}" if stable else ""))
        if not target:
            self.state.setText("Noch kein Release auf GitHub – im Kanal „Beta“ gibt es jede neue Version.")
            return
        t = version_tuple(target)
        if t > cur:
            notes = info.get("notes") or []
            lines = "".join(f"<li><b>{html_escape(v)}</b>: {html_escape(n)}</li>" for v, n in notes[:8])
            link = info.get("stable_url") if info.get("ref") == info.get("stable_tag") else f"{REPO_URL}/commits/main"
            self.state.setText(f"<b>Update verfügbar: {html_escape(target)}</b> (installiert: {VERSION}) · "
                               f"<a href=\"{link}\">Auf GitHub ansehen</a>" + (f"<ul>{lines}</ul>" if lines else ""))
            self.install_btn.setVisible(True)
            self.install_btn.setEnabled(True)
            self.install_btn.setText(f"Auf {target} aktualisieren")
        elif t < cur and info.get("channel") == "stable":
            self.state.setText(f"Du hast {VERSION} (Beta). Das neueste Release ist {target} – älter. "
                               "Der Kanal „Stabil“ meldet sich wieder, sobald ein neueres Release erscheint.")
            self.install_btn.setVisible(True)
            self.install_btn.setEnabled(True)
            self.install_btn.setText(f"Auf Release {target} zurückgehen …")
        else:
            self.state.setText(f"Neo Explorer ist aktuell ({VERSION}).")

    def install(self):
        info = self.info or {}
        target, ref = info.get("target"), info.get("ref")
        if not target or not ref:
            return
        if version_tuple(target) < version_tuple(VERSION) and neo_question(
                self, "Ältere Version", f"Wirklich von {VERSION} auf das ältere Release {target} zurückgehen?") != QMessageBox.Yes:
            return
        if not (shutil.which("git") and shutil.which("makepkg") and shutil.which("pkexec")):
            neo_warning(self, "Aktualisieren", "Dafür werden git, makepkg (base-devel) und pkexec gebraucht.\n\n"
                                "Von Hand: cd ~/Neo-Explorer && git pull && ./install.sh --standard")
            return
        self.install_btn.setEnabled(False)
        self.check_btn.setEnabled(False)
        self.log.setVisible(True)
        self.log.clear()
        # Prozess hängt am Hauptfenster: Schließen der Optionen bricht eine laufende Installation nicht ab
        proc = self.proc = QProcess(self.win)
        self.win._update_proc = proc
        proc.setProcessChannelMode(QProcess.MergedChannels)

        def out(p=proc):
            text = bytes(p.readAllStandardOutput()).decode(errors="replace").rstrip()
            try:
                self.log.appendPlainText(text)
            except RuntimeError:
                pass
        proc.readyReadStandardOutput.connect(out)

        def fin(code, _st, t=target, win=self.win):
            try:
                self._installed(code, t)
            except RuntimeError:                   # Optionen schon zu – Meldung in der Statusleiste
                win.status.setText(f"Neo Explorer {t} installiert – bitte neu starten" if code == 0
                                   else "Aktualisieren hat nicht geklappt")
        proc.finished.connect(fin)
        proc.start("bash", ["-c", update_script(ref)])

    def _installed(self, code, target):
        self.check_btn.setEnabled(True)
        if code == 0:
            self.state.setText(f"<b>Version {html_escape(target)} ist installiert.</b> Zum Übernehmen Neo Explorer neu starten.")
            self.restart_btn.setVisible(True)
            QApplication.instance()._update_info = None
        else:
            self.state.setText("Aktualisieren hat nicht geklappt – Ausgabe siehe oben. Von Hand: "
                               "<code>cd ~/Neo-Explorer &amp;&amp; git pull &amp;&amp; ./install.sh --standard</code>")
            self.install_btn.setEnabled(True)


def _deleted(obj):
    try:
        from shiboken6 import isValid
        return not isValid(obj)
    except ImportError:
        return False


def html_escape(t):
    return _html.escape(str(t))


def restart_app():
    """Neue Version laden: frisch starten (eigener Prozess), dann alles hier beenden."""
    exe = shutil.which("neoexplorer") or os.path.abspath(sys.argv[0])
    subprocess.Popen(["sh", "-c", f"sleep 1; exec {shlex.quote(exe)} --neu"], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    quit_all()


# ── Nachfragen und Meldungen im Neo-Look (statt der grauen Standard-Fenster) ──

_BTN_TEXT = {QMessageBox.Yes: "Ja", QMessageBox.No: "Nein", QMessageBox.Ok: "OK", QMessageBox.Cancel: "Abbrechen",
             QMessageBox.Save: "Speichern", QMessageBox.Discard: "Verwerfen", QMessageBox.Retry: "Wiederholen",
             QMessageBox.Ignore: "Ignorieren", QMessageBox.Abort: "Abbrechen", QMessageBox.Close: "Schließen",
             QMessageBox.YesToAll: "Ja, alle", QMessageBox.NoToAll: "Nein, keine"}
_ICONS = {"question": ("dialog-question", "help-about"), "warning": ("dialog-warning",),
          "information": ("dialog-information",), "critical": ("dialog-error",)}


def _explorer_of(w):
    while w is not None:
        if isinstance(w, Explorer):
            return w
        ex = getattr(w, "win", None) or getattr(w, "ex", None)
        if isinstance(ex, Explorer):
            return ex
        w = w.parentWidget() if isinstance(w, QWidget) else None
    wins = explorers()
    return wins[0] if wins else None


class NeoMessage(QDialog):
    """Nachfrage/Meldung mit Neo-Titelleiste, Glasfläche und Neo-Knöpfen."""

    def __init__(self, parent, kind, title, text, buttons, default=None, icon=None, check=None):
        super().__init__(parent)
        self.setWindowTitle(title or APP_NAME)
        self.choice = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(12)
        row = QHBoxLayout()
        row.setSpacing(14)
        ic = QLabel()
        names = (icon,) if icon else _ICONS.get(kind, ("dialog-information",))
        ic.setPixmap(theme_icon(*names).pixmap(40, 40))
        row.addWidget(ic, 0, Qt.AlignTop)
        lab = QLabel(text)
        lab.setWordWrap(True)
        lab.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lab.setMinimumWidth(320)
        lab.setMaximumWidth(560)
        row.addWidget(lab, 1)
        lay.addLayout(row)
        self.check = None
        if check:
            self.check = QCheckBox(check)
            lay.addWidget(self.check)
        btns = QHBoxLayout()
        btns.addStretch(1)
        first = None
        for value, label in buttons:
            b = QPushButton(label)
            b.setObjectName("copybtn")
            b.setMinimumWidth(96)
            b.clicked.connect(lambda _=False, v=value: self._pick(v))
            btns.addWidget(b)
            if value == default or (default is None and first is None):
                first = b
        if first is not None:
            first.setDefault(True)
            first.setFocus()
        lay.addLayout(btns)
        ex = _explorer_of(parent)
        if ex is not None:
            neo_frame(self, ex)
            c = ex.colors
            self.setStyleSheet(self.styleSheet() +
                               f"QPushButton#copybtn {{ background: {c['hover']}; color: {c['text']}; border: 1px solid "
                               f"{c['buttonBorder']}; border-radius: 6px; padding: 6px 14px; }}"
                               f"QPushButton#copybtn:hover {{ background: {c['buttonHover']}; }}"
                               f"QPushButton#copybtn:default {{ border: 1px solid {c['accent']}; }}")

    def _pick(self, v):
        self.choice = v
        self.accept()


def _neo_box(kind, parent, title, text, buttons=None, default=None, icon=None, yes_text=None):
    std = buttons if buttons is not None else (QMessageBox.Yes | QMessageBox.No if kind == "question" else QMessageBox.Ok)
    order = [QMessageBox.Yes, QMessageBox.YesToAll, QMessageBox.Ok, QMessageBox.Save, QMessageBox.Retry,
             QMessageBox.Ignore, QMessageBox.Discard, QMessageBox.No, QMessageBox.NoToAll, QMessageBox.Abort,
             QMessageBox.Close, QMessageBox.Cancel]
    flags = std.value if hasattr(std, "value") else int(std)
    def label(b):
        if yes_text and b == QMessageBox.Yes:
            return yes_text
        if yes_text and b == QMessageBox.No:
            return "Abbrechen"
        return _BTN_TEXT.get(b, "OK")
    items = [(b, label(b)) for b in order if flags & (b.value if hasattr(b, "value") else int(b))]
    if not items:
        items = [(QMessageBox.Ok, "OK")]
    if _explorer_of(parent) is None:               # ohne Hauptfenster: Standard-Fenster
        fn = {"question": QMessageBox.question, "warning": QMessageBox.warning,
              "information": QMessageBox.information, "critical": QMessageBox.critical}[kind]
        return fn(parent, title, text, std, default or QMessageBox.NoButton)
    d = NeoMessage(parent, kind, title, text, items, default, icon)
    d.exec()
    if d.choice is None:                           # Fenster geschlossen = Nein/Abbrechen
        for b in (QMessageBox.No, QMessageBox.Cancel, QMessageBox.Close):
            if any(v == b for v, _l in items):
                return b
        return items[-1][0]
    return d.choice


def neo_question(parent, title, text, buttons=None, default=None, **kw):
    return _neo_box("question", parent, title, text, buttons, default, **kw)


def neo_warning(parent, title, text, buttons=None, default=None, **kw):
    return _neo_box("warning", parent, title, text, buttons, default, **kw)


def neo_information(parent, title, text, buttons=None, default=None, **kw):
    return _neo_box("information", parent, title, text, buttons, default, **kw)


def neo_critical(parent, title, text, buttons=None, default=None, **kw):
    return _neo_box("critical", parent, title, text, buttons, default, **kw)


class NetDialog(QDialog):
    def __init__(self, parent, name="", url=""):
        super().__init__(parent)
        self.setWindowTitle("Netzwerkadresse hinzufügen")
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        f = QFormLayout()
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("z. B. NAS")
        self.url = QLineEdit(url)
        self.url.setPlaceholderText("smb://server/freigabe")
        f.addRow("Name:", self.name)
        f.addRow("Adresse:", self.url)
        lay.addLayout(f)
        hint = QLabel("Beispiele:  smb://192.168.178.20/Daten  ·  \\\\server\\freigabe  ·  sftp://benutzer@server/home")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Hinzufügen")
        bb.button(QDialogButtonBox.Cancel).setText("Abbrechen")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def values(self):
        url = self.url.text().strip()
        if url.startswith("\\\\"):
            url = "smb:" + url.replace("\\", "/")
        name = self.name.text().strip() or url.split("://", 1)[-1].strip("/")
        return name, url


# ── Hauptfenster ──────────────────────────────────────────────────────────────

def xattr_supported(path):
    try:
        os.listxattr(path)
        return hasattr(os, "setxattr")
    except (OSError, AttributeError):
        return False


def get_rating(path):
    try:
        return int(os.getxattr(path, "user.baloo.rating").decode() or 0) // 2
    except (OSError, ValueError, AttributeError):
        return 0


def get_tags(path):
    try:
        return [t for t in os.getxattr(path, "user.xdg.tags").decode(errors="replace").split(",") if t]
    except (OSError, AttributeError):
        return []


def add_kde_place(title, url):
    """Eintrag in ~/.local/share/user-places.xbel ergänzen (mit Sicherung)."""
    import xml.etree.ElementTree as ET
    f = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "user-places.xbel"
    try:
        if not f.exists():
            return False
        ET.register_namespace("bookmark", "http://www.freedesktop.org/standards/desktop-bookmarks")
        ET.register_namespace("mime", "http://www.freedesktop.org/standards/shared-mime-info")
        ET.register_namespace("kdepriv", "http://www.kde.org/kdepriv")
        tree = ET.parse(f)
        root = tree.getroot()
        if any(b.get("href", "").rstrip("/") == url.rstrip("/") for b in root.iter("bookmark")):
            return True
        shutil.copy2(f, str(f) + ".neo-bak")
        bm = ET.SubElement(root, "bookmark", {"href": url})
        ET.SubElement(bm, "title").text = title
        info = ET.SubElement(bm, "info")
        md = ET.SubElement(info, "metadata", {"owner": "http://freedesktop.org"})
        ET.SubElement(md, "{http://www.freedesktop.org/standards/desktop-bookmarks}icon", {"name": "folder"})
        tree.write(f, encoding="UTF-8", xml_declaration=True)
        return True
    except (OSError, ET.ParseError):
        return False


class ChecksumJob(QThread):
    result = Signal(str, str)
    progress = Signal(int)

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path
        self.stop = False

    def run(self):
        hs = {"MD5": hashlib.md5(), "SHA-1": hashlib.sha1(), "SHA-256": hashlib.sha256()}
        total = max(1, os.path.getsize(self.path))
        done = 0
        try:
            with open(self.path, "rb") as f:
                while not self.stop:
                    b = f.read(CHUNK)
                    if not b:
                        break
                    for h in hs.values():
                        h.update(b)
                    done += len(b)
                    self.progress.emit(int(done * 1000 / total))
        except OSError as e:
            self.result.emit("Fehler", str(e))
            return
        if not self.stop:
            for k, h in hs.items():
                self.result.emit(k, h.hexdigest())


class ChecksumDialog(QDialog):
    def __init__(self, win, path):
        super().__init__(win)
        self.setWindowTitle(f"Prüfsumme – {os.path.basename(path)}")
        self.setMinimumWidth(620)
        self.setAttribute(Qt.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(f"<b>{os.path.basename(path)}</b> · {human_size(os.path.getsize(path))}"))
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        lay.addWidget(self.bar)
        form = QFormLayout()
        self.fields = {}
        for k in ("MD5", "SHA-1", "SHA-256"):
            row = QHBoxLayout()
            e = QLineEdit("wird berechnet …")
            e.setReadOnly(True)
            b = QPushButton("Kopieren")
            b.clicked.connect(lambda _c=False, e=e: QGuiApplication.clipboard().setText(e.text()))
            row.addWidget(e, 1)
            row.addWidget(b)
            form.addRow(k + ":", row)
            self.fields[k] = e
        lay.addLayout(form)
        self.check = QLineEdit()
        self.check.setPlaceholderText("Erwartete Prüfsumme hier einfügen zum Vergleichen")
        self.check.textChanged.connect(self._compare)
        lay.addWidget(self.check)
        self.verdict = QLabel()
        lay.addWidget(self.verdict)
        neo_frame(self, win)
        self.job = ChecksumJob(path, self)
        self.job.result.connect(self._result)
        self.job.progress.connect(self.bar.setValue)
        self.job.start()

    def _result(self, k, v):
        if k in self.fields:
            self.fields[k].setText(v)
        else:
            self.verdict.setText(f"Fehler: {v}")
        self._compare()

    def _compare(self, *_):
        t = self.check.text().strip().lower()
        if not t:
            self.verdict.setText("")
            return
        hit = [k for k, e in self.fields.items() if e.text().lower() == t]
        self.verdict.setText(f"✔ Stimmt überein ({hit[0]})" if hit else "✘ Stimmt nicht überein")

    def closeEvent(self, e):
        self.job.stop = True
        self.job.wait(2000)
        super().closeEvent(e)


class DiffDialog(QDialog):
    """Einfacher Vergleich zweier Textdateien, wenn kein Vergleichsprogramm installiert ist."""

    def __init__(self, win, a, b):
        super().__init__(win)
        import difflib
        self.setWindowTitle(f"Vergleich: {os.path.basename(a)} ↔ {os.path.basename(b)}")
        self.resize(900, 600)
        self.setAttribute(Qt.WA_DeleteOnClose)
        lay = QVBoxLayout(self)
        view = QPlainTextEdit()
        view.setReadOnly(True)
        f = QFont("monospace")
        f.setStyleHint(QFont.Monospace)
        view.setFont(f)
        try:
            la = open(a, errors="replace").read().splitlines()
            lb = open(b, errors="replace").read().splitlines()
            diff = list(difflib.unified_diff(la, lb, os.path.basename(a), os.path.basename(b), lineterm=""))
            view.setPlainText("\n".join(diff) if diff else "Die Dateien sind inhaltlich gleich.")
        except (OSError, UnicodeError) as e:
            view.setPlainText(f"Vergleich nicht möglich: {e}")
        lay.addWidget(view)
        neo_frame(self, win)


class DragHint(QWidget):
    """Hinweis beim Ziehen („Kopieren nach **Ziel**“) im Neo-Look. Liegt als Ebene im Hauptfenster statt als
    eigenes Fenster – unter Wayland dürfen Programme freie Fenster nicht verschieben, so folgt es zuverlässig."""

    ICONS = {Qt.CopyAction: ("edit-copy", "Kopieren nach"), Qt.MoveAction: ("go-next|arrow-right", "Verschieben nach"),
             Qt.LinkAction: ("insert-link|emblem-symbolic-link", "Verknüpfung erstellen in")}

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.action, self.target = None, ""
        self.hide()

    def set_hint(self, action, target):
        if (action, target) == (self.action, self.target):
            return
        self.action, self.target = action, target
        verb = self.ICONS.get(action, ("", ""))[1]
        f = self.font()
        fb = QFont(f)
        fb.setBold(True)
        w = QFontMetrics(f).horizontalAdvance(verb + " ") + QFontMetrics(fb).horizontalAdvance(target)
        h = max(QFontMetrics(f).height(), 18) + 14
        self.resize(min(520, 12 + 18 + 8 + w + 14), h)
        self.update()

    def place(self, pos):
        """pos in Fensterkoordinaten (Mauszeiger) – rechts unterhalb, aber immer im Fenster."""
        x, y = pos.x() + 18, pos.y() + 22
        win = self.parentWidget().rect()
        x = max(4, min(x, win.width() - self.width() - 4))
        if y + self.height() > win.height() - 4:
            y = pos.y() - self.height() - 10
        self.move(x, max(4, y))
        if not self.isVisible():
            self.show()
        self.raise_()

    def paintEvent(self, _e):
        c = self.win.colors
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        bg = qcolor(c["menu"])
        if bg.alpha() > 245:
            bg.setAlpha(240)
        p.setPen(QPen(qcolor(c["menuBorder"]), 1))
        p.setBrush(bg)
        p.drawRoundedRect(r, 8, 8)
        icon_name, verb = self.ICONS.get(self.action, ("", ""))
        ic = theme_icon(icon_name)
        x = 12
        ir = QRect(x, (self.height() - 18) // 2, 18, 18)
        if not ic.isNull():
            ic.paint(p, ir)
        else:                                    # kein passendes Symbol im Symbolpaket: eigenes Zeichen
            p.setPen(QColor(c["accent"]))
            p.drawText(ir, Qt.AlignCenter, {Qt.CopyAction: "+", Qt.MoveAction: "→", Qt.LinkAction: "↗"}.get(self.action, ""))
        x += 18 + 8
        p.setPen(qcolor(c["text"]))
        f = self.font()
        p.setFont(f)
        tr = QRect(x, 0, self.width() - x - 10, self.height())
        p.drawText(tr, Qt.AlignVCenter | Qt.AlignLeft, verb + " ")
        x += QFontMetrics(f).horizontalAdvance(verb + " ")
        fb = QFont(f)
        fb.setBold(True)
        p.setFont(fb)
        p.setPen(qcolor(c["textStrong"]))
        name = QFontMetrics(fb).elidedText(self.target, Qt.ElideMiddle, max(20, self.width() - x - 12))
        p.drawText(QRect(x, 0, self.width() - x - 10, self.height()), Qt.AlignVCenter | Qt.AlignLeft, name)


class FrameOverlay(QWidget):
    """1-px-Rand um das rahmenlose Fenster – liegt obenauf und lässt alle Klicks durch."""

    def __init__(self, win):
        super().__init__(win)
        self.color = QColor("#3a3a3a")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        win.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if obj is self.parent() and ev.type() in (QEvent.Resize, QEvent.Show):
            self.setGeometry(obj.rect())
            self.raise_()
        return False

    radius = 0

    def paintEvent(self, _e):
        p = QPainter(self)
        r = self.radius
        if r > 0:
            # Runde Ecken: außerhalb des abgerundeten Rechtecks die Pixel des Fensters löschen (Fenster ist
            # durchsichtig angelegt), dann den Rand weich gezeichnet darüber
            from PySide6.QtGui import QPainterPath
            p.setRenderHint(QPainter.Antialiasing)
            outer = QPainterPath()
            outer.addRect(QRectF(self.rect()))
            inner = QPainterPath()
            inner.addRoundedRect(QRectF(self.rect()), r, r)
            p.setCompositionMode(QPainter.CompositionMode_Clear)
            p.fillPath(outer.subtracted(inner), Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setPen(QPen(self.color, 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), r - 0.5, r - 0.5)
            return
        p.setPen(QPen(self.color, 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))


class Explorer(QMainWindow):
    def __init__(self, start_path=None):
        super().__init__()
        self.cfg = Config()
        self.lists_light = False
        self.settings = self.cfg.s
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(theme_icon(APP_ID, "system-file-manager"))
        self.current = HOME
        self.engine = CopyEngine(self)
        self._copy_window = None                     # erst bei Bedarf bauen (dann stimmen Farben und Look)
        self.engine.task_done.connect(self._task_done)
        self.engine.status.connect(self._copy_status)
        self.engine.finished.connect(lambda: QTimer.singleShot(100, self._copy_idle))
        self.mounts = []
        DriveWatcher.get().changed.connect(self._drives_changed)
        self.tab_states, self.next_tab = {}, 1
        self.closed_tabs = []
        self.search_filters = {}
        self.cut_paths = set()
        self._iconed = []
        self.base_icon_theme = QIcon.themeName()
        self.colors = DARK
        self.side_row = 30
        self.glass = self.cfg["glass"]                    # Umschalten wirkt erst nach Neustart
        self.frameless = self.cfg["ownTitlebar"]
        if self.frameless:
            self.setWindowFlag(Qt.FramelessWindowHint, True)
        # Runde Ecken wie Windows 11: rahmenloses Fenster durchsichtig anlegen, Ecken selbst ausschneiden
        self.corner = max(2, min(16, self.cfg["cornerRadius"])) if (self.frameless and self.cfg["roundCorners"]) else 0
        if self.glass or self.corner:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.view_mode = "details"
        self.icon_size = 112

        loc = QStandardPaths.writableLocation
        for loc_id, icon in ((QStandardPaths.DesktopLocation, "user-desktop"), (QStandardPaths.DownloadLocation, "folder-download"),
                             (QStandardPaths.DocumentsLocation, "folder-documents"), (QStandardPaths.PicturesLocation, "folder-pictures"),
                             (QStandardPaths.MusicLocation, "folder-music"), (QStandardPaths.MoviesLocation, "folder-videos")):
            if loc(loc_id) and loc(loc_id) != HOME:
                SPECIAL_DIRS[loc(loc_id)] = icon + "|folder"
        self.fs = NeoFS()
        self.icon_provider = IconProvider()
        self.undo_stack = []
        self.redo_stack = []
        self.fs.setIconProvider(self.icon_provider)
        self.fs.setReadOnly(False)
        self.fs.setRootPath("")
        self.thumbs = ThumbCache()
        self.proxy = FileProxy(self.fs, self.thumbs)
        self.meta = MetaCache()
        self.proxy.meta = self.meta
        self.meta.updated.connect(self.proxy._meta_updated)
        self.proxy.drop_handler = self.handle_drop
        self.fs.directoryLoaded.connect(lambda p: self.update_status() if p == self.current else None)
        self._tree_timer = QTimer(self)
        self._tree_timer.setSingleShot(True)
        self._tree_timer.setInterval(300)
        self._tree_timer.timeout.connect(self.refresh_tree)
        self.fs.rowsInserted.connect(lambda *_: self._tree_timer.start())
        self.fs.rowsRemoved.connect(lambda *_: self._tree_timer.start())
        self.fs.fileRenamed.connect(lambda *_: self._tree_timer.start())
        self.fs.fileRenamed.connect(self._on_renamed)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        self.frame_overlay = FrameOverlay(self) if self.frameless else None
        if self.frame_overlay is not None:
            self.frame_overlay.radius = self.corner
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_tabstrip())
        root.addWidget(self._build_topbar())
        root.addWidget(self._build_commandbar())

        self.splitter = QSplitter()
        self.splitter.setHandleWidth(5)
        self.splitter.addWidget(self._build_sidebar())
        self.views = QStackedWidget()
        self._build_views()
        self.drives = DrivesPage(self)
        self.drives.open_drive.connect(lambda path, nt: self.add_tab(path) if nt else self.navigate(path))
        self.views.addWidget(self.drives)
        self.results = ResultsPage(self)
        self.views.addWidget(self.results)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(450)
        self.search_timer.timeout.connect(self._start_deep_search)
        self.search_origin = None
        self.splitter.addWidget(self.views)
        PreviewPane.CFG = self.cfg
        self.preview = PreviewPane()
        self.splitter.addWidget(self.preview)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setCollapsible(1, False)
        self.splitter.setCollapsible(2, False)
        sizes = self.settings.value("splitter")
        self.splitter.setSizes([int(s) for s in sizes] if sizes else [240, 860, 300])
        root.addWidget(self.splitter, 1)
        root.addWidget(self._build_statusbar())

        self._build_shortcuts()
        QGuiApplication.styleHints().colorSchemeChanged.connect(
            lambda *_: self.apply_settings() if self.cfg["theme"] == "system" else None)
        self.apply_settings(initial=True)
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1240, 760)
        QGuiApplication.clipboard().dataChanged.connect(self.update_actions)
        QApplication.instance().installEventFilter(self)  # Maustasten „Zurück“/„Vor“ überall im Fenster

        paths = []
        if start_path:
            paths = [start_path]
        elif self.cfg["startMode"] == "last":
            paths = [p for p in self.cfg.list("tabs") if p == THIS_PC or p in VIRTUAL or os.path.isdir(p)]
        self.tabbar.blockSignals(True)
        for p in paths or [self.start_location()]:
            self.add_tab(p, activate=False)
        idx = self.settings.value("currentTab", 0, int) if not start_path and len(paths) > 1 else 0
        self.tabbar.setCurrentIndex(min(max(idx, 0), self.tabbar.count() - 1))
        self.tabbar.blockSignals(False)
        self.load_tab(self.tabbar.currentIndex())
        QTimer.singleShot(3000, self.autoconnect_servers)
        QTimer.singleShot(12000, self.auto_update_check)
        QApplication.instance().focusChanged.connect(self._focus_dim)
        QApplication.clipboard().dataChanged.connect(self._clipboard_changed)
        QTimer.singleShot(0, self._clipboard_changed)

    def start_location(self):
        """Ort beim Start (Optionen ▸ Verhalten ▸ „Beim Start“)."""
        mode = self.cfg["startMode"]
        if mode == "pc":
            return THIS_PC
        if mode == "start":
            return START if self.cfg["startPage"] else HOME
        if mode == "recent":
            return RECENT if self.cfg["recentTrack"] else HOME
        if mode == "custom":
            p = os.path.expanduser(self.cfg["startFolder"] or "")
            return p if p and os.path.isdir(p) else THIS_PC
        return HOME

    def new_tab_path(self):
        mode = self.cfg["newTabMode"]
        if mode == "pc":
            return THIS_PC
        if mode == "home":
            return HOME
        if mode == "same":
            return getattr(self, "current", HOME) or HOME
        return HOME if self.cfg["startMode"] == "last" else self.start_location()

    def new_tab(self):
        self.add_tab(self.new_tab_path())

    def place_gear(self):
        """Zahnrad für die Optionen – Ort wählbar (Befehlsleiste, Titelleiste, Statusleiste) oder aus."""
        if not hasattr(self, "gear"):
            self.gear = QToolButton()
            self.gear.setObjectName("gear")
            self.gear.setToolTip("Optionen (Strg+,) · Rechtsklick: Seite wählen")
            self.gear.setAutoRaise(True)
            self.gear.setIcon(neo_gear_icon(QColor(self.colors["text"])))
            self.gear.setIconSize(QSize(16, 16))
            self.gear.clicked.connect(lambda: self.show_options())
            self.gear.setContextMenuPolicy(Qt.CustomContextMenu)

            def menu(pos):
                m = QMenu(self)
                for name in ("Darstellung", "Leisten", "Seitenleiste", "Dieser PC", "Kontextmenü", "Verhalten", "Kopieren"):
                    m.addAction(name, lambda n=name: self.show_options(n))
                m.exec(self.gear.mapToGlobal(pos))
            self.gear.customContextMenuRequested.connect(menu)
        self.gear.setIcon(neo_gear_icon(QColor(self.colors["textDim" if self.cfg["gearPos"] == "status" else "text"])))
        pos = self.cfg["gearPos"]
        if pos == "title" and not getattr(self, "frameless", False):
            pos = "cmdbar"
        targets = {"cmdbar": getattr(self, "cmd_layout", None), "title": getattr(self, "title_layout", None),
                   "status": getattr(self, "status_layout", None)}
        lay = targets.get(pos)
        if lay is None:
            self.gear.setParent(None)
            self.gear.hide()
            return
        if self.gear.parent() is not lay.parentWidget() or getattr(self, "_gear_pos", None) != pos:
            old = self.gear.parentWidget()
            if old is not None and old.layout() is not None:
                old.layout().removeWidget(self.gear)
            if pos == "cmdbar":
                lay.addWidget(self.gear)
            elif pos == "title":
                lay.insertWidget(lay.count() - 3, self.gear, 0, Qt.AlignVCenter)
            else:
                lay.insertWidget(lay.count() - 2 if lay.count() > 2 else lay.count(), self.gear)
            self._gear_pos = pos
        self.gear.show()

    def update_search_icon(self):
        mode = self.cfg["searchIcon"]
        act = getattr(self, "search_icon_action", None)
        if act is None:
            return
        if mode == "off":
            act.setVisible(False)
            return
        act.setVisible(True)
        if mode == "theme":
            act.setIcon(theme_icon("edit-find", "system-search"))
        else:
            act.setIcon(neo_search_icon(QColor(self.colors["textDim"])))

    # ── Aufbau ──
    def _ic(self, obj, names):
        names = names.split("|") if isinstance(names, str) else names
        obj.setIcon(theme_icon(*names))
        self._iconed.append((obj, names))
        return obj

    def _button(self, icon, text=None, tip=None, slot=None, menu=None, text_beside=False):
        b = QToolButton()
        self._ic(b, icon)
        b.setIconSize(QSize(18, 18))
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text_beside else Qt.ToolButtonIconOnly)
        b.setToolTip(tip or text or "")
        if slot:
            b.clicked.connect(lambda *_: slot())
        if menu:
            b.setMenu(menu)
            b.setPopupMode(QToolButton.InstantPopup)
        return b

    def _fill_profile_menu(self, m):
        m.clear()
        act = self.cfg["activeProfile"]
        names = [n for n, _f, _v in list_profiles()]
        for name in names:
            a = m.addAction(name, lambda n=name: self.switch_profile(n))
            a.setCheckable(True)
            a.setChecked(name == act)
        if not names:
            m.addAction("Noch keine Profile").setEnabled(False)
        m.addSeparator()
        m.addAction("Profile verwalten …", lambda: self.show_options("Sichern"))

    def switch_profile(self, name):
        backup_settings(self.cfg, "vor-profilwechsel")
        if activate_profile(self.cfg, name):
            reload_all_windows()
            self.status.setText(f"Profil „{name}“ aktiv")

    def _act(self, menu, icon, text, slot, checkable=False, shortcut=None):
        a = menu.addAction(text)
        if icon:
            self._ic(a, icon)
        a.triggered.connect(lambda *_: slot())
        a.setCheckable(checkable)
        if shortcut:
            a.setShortcut(shortcut)
            a.setShortcutVisibleInContextMenu(True)
            a.setShortcutContext(Qt.WidgetShortcut)  # die echten Kürzel laufen über QShortcut
        return a

    def _build_tabstrip(self):
        w = QWidget()
        w.setObjectName("tabstrip")
        w.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(6, 0, 6, 0)
        lay.setSpacing(2)
        self.tabbar = NeoTabBar(self)
        self.tabbar.setObjectName("tabs")
        self.tabbar.setDocumentMode(True)
        self.tabbar.setMovable(True)
        self.tabbar.setExpanding(False)
        self.tabbar.setElideMode(Qt.ElideRight)
        self.tabbar.setUsesScrollButtons(True)
        self.tabbar.setDrawBase(False)
        self.tabbar.setIconSize(QSize(16, 16))
        self.tabbar.currentChanged.connect(self.load_tab)
        self.tabbar.tabMoved.connect(lambda *_: self.save_tabs_soon())
        self.tabbar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabbar.customContextMenuRequested.connect(self.tab_menu)
        self.tabbar.tabBarDoubleClicked.connect(lambda i: self.new_tab() if i < 0 else None)
        self.tabbar.installEventFilter(self)
        lay.addWidget(self.tabbar, 0, Qt.AlignBottom)      # Tabs sitzen unten auf – der aktive geht in die Leiste über
        w.installEventFilter(self.tabbar)
        plus = self._button("tab-new|list-add", tip="Neuer Tab (Strg+T)", slot=self.new_tab)
        plus.setObjectName("newtab")
        lay.addWidget(plus)
        lay.addStretch(1)
        self.tabstrip = w
        self.title_layout = lay
        if self.frameless:
            lay.setContentsMargins(6, 0, 0, 0)
            w.installEventFilter(self)
            for name, text, tip, slot in (("winbtn", "\u2014", "Minimieren", self.showMinimized),
                                          ("winbtn", "\u25a1", "Maximieren", self.toggle_maximized),
                                          ("winclose", "\u2715", "Schließen", self.close)):
                b = QToolButton()
                b.setObjectName(name)
                b.setText(text)
                b.setToolTip(tip)
                b.setAutoRaise(True)
                b.clicked.connect(slot)
                lay.addWidget(b, 0, Qt.AlignTop)
                if tip == "Maximieren":
                    self.btn_max = b
        return w

    def toggle_maximized(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and hasattr(self, "details"):
            # anderes Fenster aktiv → Markierung blass; zurück → wieder kräftig
            self._focus_dim(None, QApplication.focusWidget() if self.isActiveWindow() else None)
        if e.type() == QEvent.WindowStateChange and getattr(self, "btn_max", None):
            maxed = self.isMaximized()
            self.btn_max.setText("\u2750" if maxed else "\u25a1")
            self.btn_max.setToolTip("Verkleinern" if maxed else "Maximieren")
            if getattr(self, "frame_overlay", None):       # nur den Rand umschalten – nichts neu aufbauen
                self.frame_overlay.setVisible(not (maxed or self.isFullScreen()))
            if self.glass and self.cfg["glassBlur"]:
                # sofort setzen (vorher 60 ms später → kurz falscher Unschärfe-Bereich = Flackern)
                self._apply_blur_region()

    def _resize_edges(self, gpos):
        """Ränder eines rahmenlosen Fensters zum Ziehen der Größe (6 px)."""
        if not self.frameless or self.isMaximized() or self.isFullScreen():
            return Qt.Edges()
        p = self.mapFromGlobal(gpos)
        m, w, h = 6, self.width(), self.height()
        e = Qt.Edges()
        if p.x() < m:
            e |= Qt.LeftEdge
        elif p.x() > w - m:
            e |= Qt.RightEdge
        if p.y() < m:
            e |= Qt.TopEdge
        elif p.y() > h - m:
            e |= Qt.BottomEdge
        return e

    def _build_topbar(self):
        w = QWidget()
        w.setObjectName("topbar")
        w.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 6)
        lay.setSpacing(4)
        self.btn_back = self._button("go-previous", tip="Zurück (Alt+←)", slot=self.go_back)
        self.btn_fwd = self._button("go-next", tip="Vor (Alt+→)", slot=self.go_forward)
        self.btn_up = self._button("go-up", tip="Übergeordneter Ordner (Alt+↑)", slot=self.go_up)
        self.btn_reload = self._button("view-refresh", tip="Aktualisieren (F5)", slot=self.refresh)
        for b in (self.btn_back, self.btn_fwd, self.btn_up, self.btn_reload):
            lay.addWidget(b)
        lay.addSpacing(4)
        self.crumb = Breadcrumb()
        self.crumb.navigate.connect(self.navigate)
        self.crumb.navigate_url.connect(self.connect_network)
        lay.addWidget(self.crumb, 1)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Durchsuchen")
        self.search.setClearButtonEnabled(True)
        self.search_icon_action = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        self.search.setFixedWidth(260)
        self.search.setFixedHeight(34)
        self.search.textChanged.connect(self.on_search)
        lay.addWidget(self.search)
        return w

    def _build_commandbar(self):
        w = QWidget()
        w.setObjectName("commandbar")
        w.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(2)
        new_menu = QMenu(self)
        new_menu.aboutToShow.connect(lambda m=new_menu: self.fill_new_menu(m))
        lay.addWidget(self._button("list-add", "Neu", "Neues Element erstellen", menu=new_menu, text_beside=True))
        lay.addWidget(self._sep())
        self.btn_cut = self._button("edit-cut", "Ausschneiden", "Ausschneiden (Strg+X)", self.cut)
        self.btn_copy = self._button("edit-copy", "Kopieren", "Kopieren (Strg+C)", self.copy)
        self.btn_paste = self._button("edit-paste", "Einfügen", "Einfügen (Strg+V)", self.paste)
        self.btn_rename = self._button("edit-rename|document-edit", "Umbenennen", "Umbenennen (F2)", self.rename)
        self.btn_delete = self._button("edit-delete", "Löschen", "In den Papierkorb (Entf)", self.trash)
        for b in (self.btn_cut, self.btn_copy, self.btn_paste, self.btn_rename, self.btn_delete):
            lay.addWidget(b)
        lay.addWidget(self._sep())

        sort_menu = QMenu(self)
        self.sort_actions = {}
        for col in (COL_NAME, COL_DATE, COL_TYPE, COL_SIZE, *EXTRA_COLS):
            self.sort_actions[col] = self._act(sort_menu, None, COL_LABELS[col], lambda c=col: self.sort_by(c), True)
        sort_menu.addSeparator()
        self.group_menu = sort_menu.addMenu("Gruppieren nach")
        self.group_actions = {}
        for key, label in GROUPS:
            self.group_actions[key] = self._act(self.group_menu, None, label, lambda k=key: self.set_group(k), True)
        sort_menu.addSeparator()
        self.act_asc = self._act(sort_menu, None, "Aufsteigend", lambda: self.sort_by(None, Qt.AscendingOrder), True)
        self.act_desc = self._act(sort_menu, None, "Absteigend", lambda: self.sort_by(None, Qt.DescendingOrder), True)
        lay.addWidget(self._button("view-sort|view-sort-ascending", "Sortieren", "Sortieren", menu=sort_menu, text_beside=True))

        view_menu = QMenu(self)
        self.view_actions = {}
        for key, label, icon in (("xl", "Extra große Symbole", "view-preview"), ("large", "Große Symbole", "view-list-icons"),
                                 ("medium", "Mittelgroße Symbole", "view-list-icons"), ("small", "Kleine Symbole", "view-list-icons"),
                                 ("list", "Liste", "view-list-text"), ("details", "Details", "view-list-details"),
                                 ("tiles", "Kacheln", "view-list-tree|view-list-icons"), ("content", "Inhalt", "view-list-details")):
            n = VIEW_SHORTCUT_MODES.index(key) + 1
            self.view_actions[key] = self._act(view_menu, icon, f"{label}\tStrg+Umschalt+{n}",
                                               lambda k=key: self.set_view_mode(k), True)
        view_menu.addSeparator()
        for key, label, icon, keys in (("gallery", "Galerie", "view-preview|image-x-generic", "Strg+Umschalt+9"),
                                       ("columns", "Spalten", "view-list-tree|view-split-left-right", "Strg+Umschalt+0"),
                                       ("timeline", "Zeitleiste", "view-calendar|office-calendar", "Strg+Alt+T")):
            self.view_actions[key] = self._act(view_menu, icon, f"{label}\t{keys}", lambda k=key: self.set_view_mode(k), True)
        view_menu.aboutToShow.connect(lambda: [self.view_actions[k].setVisible(self.cfg["view" + k.capitalize()])
                                               for k in ("gallery", "columns", "timeline")])
        view_menu.addSeparator()
        kind_menu = view_menu.addMenu("Ordner optimieren für")
        self.kind_actions = {}
        for key, label in self.FOLDER_KINDS:
            self.kind_actions[key] = self._act(kind_menu, None, label, lambda k=key: self.set_folder_kind(k), True)
        kind_menu.aboutToShow.connect(lambda: [a.setChecked(k == (getattr(self, "_folder_kind", None) or "general"))
                                               for k, a in self.kind_actions.items()])
        self._act(view_menu, None, "Ansicht auf Unterordner anwenden", self.apply_to_subfolders)
        self._act(view_menu, None, "Ansicht dieses Ordners zurücksetzen", self.reset_folder_view)
        self._act(view_menu, None, "Diese Ansicht für alle Ordner übernehmen", self.view_for_all_folders)
        self.act_compact = self._act(view_menu, None, "Kompakte Ansicht",
                                     lambda: self.set_option("density", "normal" if self.cfg["density"] == "compact" else "compact"), True)
        show_menu = view_menu.addMenu("Einblenden")
        self.act_preview = self._act(show_menu, "view-split-left-right|view-preview", "Vorschaufenster",
                                     lambda: self.toggle_option("previewPane"), True, "Alt+P")
        self.act_statusbar = self._act(show_menu, None, "Statusleiste", lambda: self.toggle_option("statusBar"), True)
        self.act_ext = self._act(show_menu, None, "Dateinamenerweiterungen", lambda: self.toggle_option("showExtensions"), True)
        self.act_hidden = self._act(show_menu, None, "Ausgeblendete Elemente", lambda: self.toggle_option("showHidden"), True, "Ctrl+H")
        lay.addWidget(self._button("view-list-details", "Anzeigen", "Ansicht wählen", menu=view_menu, text_beside=True))
        lay.addWidget(self._sep())

        more = QMenu(self)
        self.act_undo = self._act(more, "edit-undo", "Rückgängig", self.undo, shortcut="Ctrl+Z")
        self.act_redo = self._act(more, "edit-redo", "Wiederholen", self.redo, shortcut="Ctrl+Y")
        more.addSeparator()
        self._act(more, "edit-select-all", "Alles auswählen", self.select_all, shortcut="Ctrl+A")
        self._act(more, "edit-select-none", "Auswahl aufheben", self.select_none)
        self._act(more, "edit-select-invert|edit-select", "Auswahl umkehren", self.invert_selection)
        more.addSeparator()
        self._act(more, "folder-network|network-server", "Netzwerkadresse hinzufügen …", self.add_network_place)
        self._act(more, "network-server|folder-network", "Server-Manager …", self.show_servers)
        self._act(more, "utilities-terminal", "Im Terminal öffnen", self.open_terminal)
        more.addSeparator()
        self._act(more, "document-properties", "Eigenschaften", self.properties, shortcut="Alt+Return")
        self._act(more, "configure|settings-configure", "Optionen", self.show_options, shortcut="Ctrl+,")
        self.update_action = more.addAction(theme_icon("system-software-update", "update-none"), "Update verfügbar",
                                            lambda: self.show_options("Über"))
        self.update_action.setVisible(False)
        prof_menu = more.addMenu("Profil")
        prof_menu.aboutToShow.connect(lambda m=prof_menu: self._fill_profile_menu(m))
        about = more.addAction(tinted_icon(theme_icon("help-about", "documentinfo"), "#c9ced6"), f"Über {APP_NAME}",
                               lambda: self.show_options("Über"))
        about.setIconVisibleInMenu(True)
        self._act(more, "application-exit", f"{APP_NAME} beenden", quit_all, shortcut="Ctrl+Q")
        lay.addWidget(self._button("view-more-horizontal-symbolic|overflow-menu|application-menu", "Mehr", "Weitere Optionen", menu=more))
        lay.addStretch(1)
        self.btn_preview = self._button("view-split-left-right|view-preview", "Vorschau", "Vorschaufenster (Alt+P)",
                                        lambda: self.toggle_option("previewPane"), text_beside=True)
        self.btn_preview.setCheckable(True)
        lay.addWidget(self.btn_preview)
        self.cmd_layout = lay
        return w

    def _sep(self):
        f = QFrame()
        f.setFrameShape(QFrame.VLine)
        f.setFixedHeight(22)
        f.setStyleSheet("color: palette(mid);")
        return f

    def _build_sidebar(self):
        self.sidebar = SidebarTree()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setIndentation(0)
        self.sidebar.setIconSize(QSize(20, 20))
        self.sidebar.setRootIsDecorated(False)
        self.sidebar.setItemDelegate(SidebarDelegate(self))
        self.sidebar.itemClicked.connect(self._sidebar_clicked)
        self.sidebar.itemExpanded.connect(self._load_tree_children)
        self.sidebar.setAcceptDrops(True)
        self.sidebar.viewport().setAcceptDrops(True)
        self.sidebar.setDragEnabled(True)
        self.sidebar.setDragDropMode(QAbstractItemView.DragDrop)
        self.sidebar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._sidebar_menu)
        self.sidebar.setMinimumWidth(170)
        self.sidebar.viewport().installEventFilter(self)
        return self.sidebar

    def _sidebar_item(self, parent, label, path, icon, tip=None):
        it = QTreeWidgetItem(parent, [label])
        it.setIcon(0, (light_icon if self.lists_light else theme_icon)(*icon.split("|"), "folder"))
        it.setData(0, Qt.UserRole, path)
        it.setToolTip(0, tip or path or "")
        return it

    def _sidebar_header(self, label, icon):
        it = QTreeWidgetItem(self.sidebar, [label])
        it.setIcon(0, (light_icon if self.lists_light else theme_icon)(*icon.split("|")))
        it.setFlags(Qt.ItemIsEnabled)
        it.setData(0, HEADER_ROLE, True)
        return it

    # ── Ordnerbaum in der Navigation ──
    def _subdirs(self, path):
        try:
            with os.scandir(path) as it:
                dirs = [e for e in it if e.is_dir(follow_symlinks=True)
                        and (self.cfg["showHidden"] or not e.name.startswith("."))]
        except OSError:
            return []
        coll = QCollator(LOCALE)
        coll.setNumericMode(True)
        coll.setCaseSensitivity(Qt.CaseInsensitive)
        return sorted(dirs, key=lambda e: coll.sortKey(e.name))

    def _has_subdirs(self, path):
        try:
            with os.scandir(path) as it:
                for e in it:
                    if e.is_dir(follow_symlinks=True) and (self.cfg["showHidden"] or not e.name.startswith(".")):
                        return True
        except OSError:
            pass
        return False

    def _tree_root(self, item):
        item.setData(0, TREE_ROLE, True)
        self._add_dummy(item)
        return item

    def _add_dummy(self, item):
        path = item.data(0, Qt.UserRole)
        if path and is_network(path):
            # im Netzwerk nicht vorab nachsehen (langsam) – Pfeil zeigen, beim Aufklappen laden
            self._net_dummy(item)
            return
        if path and self._has_subdirs(path):
            d = QTreeWidgetItem(item, [""])
            d.setData(0, DUMMY_ROLE, True)
            d.setFlags(Qt.NoItemFlags)

    def _net_dummy(self, item):
        d = QTreeWidgetItem(item, [""])
        d.setData(0, DUMMY_ROLE, True)
        d.setFlags(Qt.NoItemFlags)

    def _expand_network(self, item):
        """Netzwerkort im Ordnerbaum aufklappen: erst über kio-fuse verbinden, dann Unterordner laden."""
        if item.data(0, NET_BUSY_ROLE):
            return
        url = item.data(0, NET_ROLE)
        item.setData(0, NET_BUSY_ROLE, True)
        saved = wallet_read(url)
        target = url_with_login(url, saved[0], saved[1]) if saved else url
        job = NetMount(target, self)

        def done(_u, path, error, item=item, url=url):
            item.setData(0, NET_BUSY_ROLE, None)
            try:
                item.text(0)
            except RuntimeError:            # Navigation wurde inzwischen neu aufgebaut
                return
            if path and not error:
                item.setData(0, Qt.UserRole, path)
                item.setData(0, TREE_ROLE, True)
                item.setData(0, LOADED_ROLE, None)
                self._load_tree_children(item)
                item.setExpanded(True)
                pend = getattr(self, "_pending_restore", None)
                if pend:                       # F5: Unterordner im Netzlaufwerk wieder aufklappen
                    QTimer.singleShot(0, lambda p=set(pend): self._restore_expanded({("path", x[1]) for x in p}))
            else:
                item.setExpanded(False)
                self.connect_network(url)   # Anmeldung abfragen bzw. Fehler zeigen
        job.done.connect(done)
        job.finished.connect(lambda: self.mounts.remove(job) if job in self.mounts else None)
        self.mounts.append(job)
        job.start()

    def _load_tree_children(self, item):
        if item.data(0, ACTION_ROLE) == "mount":
            # Aufklappen eines nicht eingehängten Laufwerks: einhängen, danach baut sich die Navigation neu auf
            QTimer.singleShot(0, lambda: item.setExpanded(False))
            self.mount_device(item.data(0, DEV_ROLE), None, expand=True)
            return
        if item.data(0, NET_ROLE) and not item.data(0, TREE_ROLE):
            self._expand_network(item)
            return
        if not item.data(0, TREE_ROLE) or item.data(0, LOADED_ROLE):
            return
        item.setData(0, LOADED_ROLE, True)
        for i in reversed(range(item.childCount())):
            if item.child(i).data(0, DUMMY_ROLE):
                item.removeChild(item.child(i))
        for e in self._subdirs(item.data(0, Qt.UserRole)):
            self._tree_child(item, e.name, e.path)

    def _tree_child(self, parent, name, path, pos=None):
        icon = SPECIAL_DIRS.get(path, "folder")
        child = self._sidebar_item(parent, name, path, icon)
        if pos is not None:
            parent.removeChild(child)
            parent.insertChild(pos, child)
        child.setData(0, TREE_ROLE, True)
        self._add_dummy(child)
        return child

    def refresh_tree(self):
        """Ordnerbaum mit dem Dateisystem abgleichen (nach Verschieben, Umbenennen, Löschen …).
        Aufgeklappte Ordner bleiben aufgeklappt."""
        if not hasattr(self, "sidebar"):
            return
        stack = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.data(0, HEADER_ROLE):
                stack += [it.child(i) for i in range(it.childCount())]
                continue
            if not it.data(0, TREE_ROLE):
                continue
            path = it.data(0, Qt.UserRole)
            if not isinstance(path, str):
                continue
            if it.data(0, LOADED_ROLE):
                want = [(e.name, e.path) for e in self._subdirs(path)]
                want_paths = {p for _n, p in want}
                for i in reversed(range(it.childCount())):
                    c = it.child(i)
                    if c.data(0, Qt.UserRole) not in want_paths:
                        it.removeChild(c)
                have = {it.child(i).data(0, Qt.UserRole) for i in range(it.childCount())}
                for pos, (name, p) in enumerate(want):
                    if p not in have:
                        self._tree_child(it, name, p, pos)
                stack += [it.child(i) for i in range(it.childCount())]
            elif is_network(path):
                continue
            else:
                dummies = [it.child(i) for i in range(it.childCount()) if it.child(i).data(0, DUMMY_ROLE)]
                has = self._has_subdirs(path)
                if has and not dummies:
                    self._add_dummy(it)
                elif not has:
                    for d in dummies:
                        it.removeChild(d)
        self._sync_sidebar(scroll=False)

    def _reveal_in_tree(self, path):
        """Wie Windows: Laufwerk/Start und alle Ordner bis zum geöffneten Ordner aufklappen."""
        if not self.cfg["expandToFolder"] or not path or path == THIS_PC or is_network(path):
            return None
        best, best_len = None, -1
        stack = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
        while stack:
            it = stack.pop()
            p = it.data(0, Qt.UserRole)
            if it.data(0, TREE_ROLE) and (it.parent() is None or it.parent().data(0, HEADER_ROLE)):
                # Ordner im persönlichen Bereich nicht über „System“ (/) aufklappen – das wäre ein riesiger Baum
                if p == "/" and (path == HOME or path.startswith(HOME.rstrip("/") + "/")):
                    continue
                if isinstance(p, str) and (path == p or path.startswith(p.rstrip("/") + "/")) and len(p) > best_len:
                    best, best_len = it, len(p)
            if it.data(0, HEADER_ROLE):
                stack += [it.child(i) for i in range(it.childCount())]
        if best is None:
            return None
        node = best
        while node.data(0, Qt.UserRole) != path:
            self._load_tree_children(node)
            node.setExpanded(True)
            nxt = None
            for i in range(node.childCount()):
                c = node.child(i)
                cp = c.data(0, Qt.UserRole)
                if isinstance(cp, str) and (path == cp or path.startswith(cp.rstrip("/") + "/")):
                    nxt = c
                    break
            if nxt is None:
                return node
            node = nxt
        return node

    def _sidebar_spacer(self):
        it = QTreeWidgetItem(self.sidebar, [""])
        it.setFlags(Qt.NoItemFlags)
        it.setData(0, SPACER_ROLE, True)

    def fill_sidebar(self):
        sb = self.sidebar
        keep_scroll = sb.verticalScrollBar().value()
        first = not getattr(self, "_sidebar_built", False)
        self._sidebar_built = True
        expanded = self._sidebar_expanded() if not first else set()
        after = getattr(self, "_expand_after_mount", None)
        if after:                                   # eben über die Navigation eingehängt → gleich aufgeklappt zeigen
            expanded.add(("path", after))
            self._expand_after_mount = None
        collapsed = {sb.topLevelItem(i).text(0) for i in range(sb.topLevelItemCount())
                     if sb.topLevelItem(i).data(0, HEADER_ROLE) and not sb.topLevelItem(i).isExpanded()}
        sb.clear()
        cfg = self.cfg
        loc = QStandardPaths.writableLocation
        personal = [("Desktop", loc(QStandardPaths.DesktopLocation), "neo11-nav-desktop|user-desktop"),
                    ("Downloads", loc(QStandardPaths.DownloadLocation), "neo11-nav-downloads|folder-download"),
                    ("Dokumente", loc(QStandardPaths.DocumentsLocation), "neo11-nav-documents|folder-documents"),
                    ("Bilder", loc(QStandardPaths.PicturesLocation), "neo11-nav-pictures|folder-pictures"),
                    ("Musik", loc(QStandardPaths.MusicLocation), "neo11-nav-music|folder-music"),
                    ("Videos", loc(QStandardPaths.MoviesLocation), "neo11-nav-videos|folder-videos")]
        if cfg["startPage"]:
            self._sidebar_item(sb, "Start", START, "neo11-nav-home|user-home|go-home",
                               "Angeheftete Ordner, Favoriten und zuletzt verwendete Dateien")
        if cfg["showRecent"] and cfg["recentTrack"]:
            self._sidebar_item(sb, "Zuletzt verwendet", RECENT, "neo11-nav-recent|document-open-recent|folder-recent",
                               "Zuletzt geöffnete Dateien")
        if cfg["showGallery"]:
            self._sidebar_item(sb, "Katalog", GALLERY, "neo11-nav-gallery|folder-pictures|image-x-generic",
                               "Alle Bilder und Videos")
        if (cfg["showRecent"] and cfg["recentTrack"]) or cfg["showGallery"]:
            self._sidebar_spacer()
        if cfg["personalFolders"]:
            # Wie im Windows-Explorer: die persönlichen Ordner direkt oben, darunter angeheftete Ordner
            for label, path, icon in personal:
                if path and os.path.isdir(path) and path != HOME:
                    self._tree_root(self._sidebar_item(sb, label, path, icon))
            for path in self.pinned():
                it = self._tree_root(self._sidebar_item(sb, title_for(path), path, "folder"))
                it.setData(0, PIN_ROLE, True)
        else:
            self._tree_root(self._sidebar_item(sb, "Persönlicher Ordner" if cfg["startPage"] else "Start", HOME, "user-home"))
        if cfg["showQuick"] and not cfg["personalFolders"]:
            self._sidebar_spacer()
            quick = self._sidebar_header("Schnellzugriff", "starred-symbolic|bookmarks|starred")
            loc = QStandardPaths.writableLocation
            std = [("Desktop", loc(QStandardPaths.DesktopLocation), "user-desktop"),
                   ("Downloads", loc(QStandardPaths.DownloadLocation), "folder-download"),
                   ("Dokumente", loc(QStandardPaths.DocumentsLocation), "folder-documents"),
                   ("Bilder", loc(QStandardPaths.PicturesLocation), "folder-pictures"),
                   ("Musik", loc(QStandardPaths.MusicLocation), "folder-music"),
                   ("Videos", loc(QStandardPaths.MoviesLocation), "folder-videos")]
            for label, path, icon in std:
                if path and os.path.isdir(path) and path != HOME:
                    self._sidebar_item(quick, label, path, icon)
            for path in self.pinned():
                it = self._sidebar_item(quick, title_for(path), path, "folder")
                it.setData(0, PIN_ROLE, True)
        if cfg["showPC"]:
            self._sidebar_spacer()
            pc = self._sidebar_header("Dieser PC", "computer")
            pc.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            pc.setData(0, Qt.UserRole, THIS_PC)
            pc.setToolTip(0, "Alle Laufwerke mit freiem Speicherplatz anzeigen")
            vols = []
            for st in QStorageInfo.mountedVolumes():
                rp = st.rootPath()
                if not (st.isValid() and st.isReady()):
                    continue
                if rp != "/" and not rp.startswith(("/mnt/", "/run/media/", "/media/")):
                    continue
                net = bytes(st.fileSystemType()).decode() in NET_FS
                name = "System" if rp == "/" else volume_name(st)
                vols.append(dict(name=name, root=rp, net=net, st=st))
            for d in sort_drives(vols, cfg):        # feste Reihenfolge statt Einhänge-Reihenfolge
                rp, st, net, name = d["root"], d["st"], d["net"], d["name"]
                icon = ("drive-harddisk-root|drive-harddisk" if rp == "/" else "folder-network|network-server" if net else
                        "drive-removable-media|drive-harddisk" if rp.startswith(("/run/media", "/media")) else "drive-harddisk")
                it = self._sidebar_item(pc, name, rp, icon,
                                        f"{rp}\n{human_size(st.bytesFree())} frei von {human_size(st.bytesTotal())}")
                it.setData(0, DRIVE_ROLE, rp)
                self._tree_root(it)
        unmounted = unmounted_partitions() if cfg["sidebarUnmounted"] and cfg["showPC"] else []
        if cfg["showNetwork"]:
            self._sidebar_spacer()
            netroot = self._sidebar_header("Netzwerk", "network-workgroup|network-wired|folder-network")
            seen = set()
            for name, url in self.network_places():
                it = self._sidebar_item(netroot, name, None, "folder-network|network-server", url)
                it.setData(0, NET_ROLE, url)
                it.setData(0, OWN_NET_ROLE, True)
                self._net_dummy(it)
                seen.add(url.rstrip("/"))
            for name, url in kde_network_places():
                if url.rstrip("/") in seen:
                    continue
                it = self._sidebar_item(netroot, name, None, "folder-network|network-server", url)
                it.setData(0, NET_ROLE, url)
                self._net_dummy(it)
            add = self._sidebar_item(netroot, "Netzwerkadresse hinzufügen", None, "list-add", "smb://, sftp://, ftp:// …")
            add.setData(0, ACTION_ROLE, "add-net")
            add.setForeground(0, QColor(getattr(self, "pane_colors", DARK)["textDim"]))
        saved = self.saved_searches()
        if saved:
            self._sidebar_spacer()
            sh = self._sidebar_header("Gespeicherte Suchen", "edit-find|system-search")
            for entry in saved:
                it = self._sidebar_item(sh, entry["name"], None, "edit-find|system-search",
                                        f"„{entry.get('text')}“ in {entry.get('root')}")
                it.setData(0, ACTION_ROLE, "saved-search")
                it.setData(0, SEARCH_ROLE, entry["name"])
        if unmounted:
            # eigener Bereich „Nicht eingehängt“: blass, Aufklappen/Anklicken hängt ein (danach unter Dieser PC)
            self._sidebar_spacer()
            uh = self._sidebar_header("Nicht eingehängt", "drive-harddisk")
            uh.setToolTip(0, "Laufwerke, die noch nicht eingehängt sind – Anklicken oder Aufklappen hängt sie ein")
            for d in unmounted:
                it = self._sidebar_item(uh, d["name"], None, d["icon"],
                                        f"{d['dev']} · {human_size(d['total'])} · {d['fs']}\nNicht eingehängt – "
                                        f"Anklicken oder Aufklappen hängt es ein")
                it.setData(0, DEV_ROLE, d["dev"])
                it.setData(0, ACTION_ROLE, "mount")
                self._net_dummy(it)
            if first and cfg["unmountedCollapsed"]:
                collapsed.add("Nicht eingehängt")
        servers = [x for x in self.servers() if x.get("sidebar", True) and x.get("host")]
        if cfg["showServers"] and servers:
            self._sidebar_spacer()
            sroot = self._sidebar_header("Server", "network-server|folder-network")
            groups = {}
            for srv in sorted(servers, key=lambda x: ((x.get("group") or "").lower(), (x.get("name") or "").lower())):
                parent = sroot
                g = (srv.get("group") or "").strip()
                if g:
                    parent = groups.get(g)
                    if parent is None:
                        parent = groups[g] = self._sidebar_item(sroot, g, None, "folder", g)
                        parent.setData(0, ACTION_ROLE, "group")
                url = server_url(srv)
                it = self._sidebar_item(parent, srv.get("name") or srv["host"], None, "network-server|folder-network",
                                        hide_password(url))
                it.setData(0, NET_ROLE, url)
                it.setData(0, SERVER_ROLE, srv["id"])
                self._net_dummy(it)
            for g in groups.values():                     # Gruppen: beim Start eingeklappt, danach wie zuletzt
                g.setExpanded(("grp", g.text(0)) in expanded)
            if first and cfg["serversCollapsed"]:
                collapsed.add("Server")
            mg = self._sidebar_item(sroot, "Server-Manager …", None, "configure|settings-configure", "Server anlegen und bearbeiten")
            mg.setData(0, ACTION_ROLE, "servers")
            mg.setForeground(0, QColor(getattr(self, "pane_colors", DARK)["textDim"]))
        if cfg["showTrash"]:
            self._sidebar_spacer()
            self._trash_item = self._sidebar_item(sb, "Papierkorb", TRASH, "user-trash" if trash_is_empty()
                                                  else "user-trash-full|user-trash", "Papierkorb (alle Laufwerke)")
        for i in range(sb.topLevelItemCount()):
            it = sb.topLevelItem(i)
            if it.data(0, HEADER_ROLE):
                it.setExpanded(it.text(0) not in collapsed)
        self._restore_expanded(expanded)
        self._sync_sidebar()
        if keep_scroll:                         # Neuaufbau (z. B. nach Kopieren) – Bildlauf behalten
            sb.verticalScrollBar().setValue(keep_scroll)
            QTimer.singleShot(0, lambda: sb.verticalScrollBar().setValue(keep_scroll))

    def pinned(self):
        return [p for p in self.cfg.list("pinned") if os.path.isdir(p)]

    def network_places(self):
        out = []
        for entry in self.cfg.list("networkPlaces"):
            if "\t" in entry:
                name, url = entry.split("\t", 1)
                out.append((name, url))
        return out

    def _sidebar_clicked(self, item, _col):
        if item.data(0, Qt.UserRole) == THIS_PC or item.data(0, Qt.UserRole) in VIRTUAL:
            self.navigate(item.data(0, Qt.UserRole))
            return
        if item.data(0, HEADER_ROLE):
            item.setExpanded(not item.isExpanded())
            if item.text(0) == "Nicht eingehängt":      # Zustand über den Neustart hinaus merken
                self.cfg["unmountedCollapsed"] = not item.isExpanded()
            return
        if item.data(0, ACTION_ROLE) == "add-net":
            self.add_network_place()
            return
        if item.data(0, ACTION_ROLE) == "mount":
            self.mount_device(item.data(0, DEV_ROLE), False, expand=True)
            return
        if item.data(0, ACTION_ROLE) == "servers":
            self.show_servers()
            return
        if item.data(0, ACTION_ROLE) == "saved-search":
            entry = next((x for x in self.saved_searches() if x["name"] == item.data(0, SEARCH_ROLE)), None)
            if entry:
                self.run_saved_search(entry)
            return
        if item.data(0, ACTION_ROLE) == "group":
            item.setExpanded(not item.isExpanded())
            return
        sid = item.data(0, SERVER_ROLE)
        srv = next((x for x in self.servers() if x["id"] == sid), None) if sid else None
        if srv:
            self.connect_server(srv)
            return
        url = item.data(0, NET_ROLE)
        if url:
            self.connect_network(url)
            return
        path = item.data(0, Qt.UserRole)
        if path:
            if path == TRASH_FILES:
                os.makedirs(path, exist_ok=True)
            if os.path.isdir(path):
                self.navigate(path)

    def _sidebar_menu(self, pos):
        item = self.sidebar.itemAt(pos)
        if not item:
            return
        m = QMenu(self)
        url = item.data(0, NET_ROLE)
        path = item.data(0, Qt.UserRole)
        drive = item.data(0, DRIVE_ROLE)
        if drive:
            # Reihenfolge der Laufwerke direkt hier ändern (schaltet auf „eigene Reihenfolge“)
            sib = [item.parent().child(i) for i in range(item.parent().childCount())] if item.parent() else []
            roots = [x.data(0, DRIVE_ROLE) for x in sib if x.data(0, DRIVE_ROLE)]
            k = roots.index(drive) if drive in roots else -1
            mo = m.addMenu(theme_icon("view-sort", "transform-move"), "Laufwerk verschieben")
            a = mo.addAction(theme_icon("go-up"), "Nach oben", lambda: self._move_drive(roots, k, k - 1))
            a.setEnabled(k > 0)
            a = mo.addAction(theme_icon("go-down"), "Nach unten", lambda: self._move_drive(roots, k, k + 1))
            a.setEnabled(0 <= k < len(roots) - 1)
            a = mo.addAction("Ganz nach oben", lambda: self._move_drive(roots, k, 0))
            a.setEnabled(k > 0)
            a = mo.addAction("Ganz nach unten", lambda: self._move_drive(roots, k, len(roots) - 1))
            a.setEnabled(0 <= k < len(roots) - 1)
            m.addSeparator()
        if item.data(0, ACTION_ROLE) == "mount":
            dev = item.data(0, DEV_ROLE)
            m.addAction(theme_icon("media-mount", "drive-harddisk"), "Einhängen und öffnen",
                        lambda: self.mount_device(dev, False, expand=True))
            m.addAction(theme_icon("tab-new"), "Einhängen und in neuem Tab öffnen",
                        lambda: self.mount_device(dev, True, expand=True))
            m.addAction(theme_icon("media-mount", "drive-harddisk"), "Nur einhängen",
                        lambda: self.mount_device(dev, None))
            m.exec(self.sidebar.viewport().mapToGlobal(pos))
            return
        if item.data(0, ACTION_ROLE) == "saved-search":
            nm = item.data(0, SEARCH_ROLE)
            entry = next((x for x in self.saved_searches() if x["name"] == nm), None)
            if entry:
                m.addAction(theme_icon("edit-find"), "Suche starten", lambda: self.run_saved_search(entry))
                m.addSeparator()
                m.addAction(theme_icon("list-remove"), "Entfernen", lambda: self.remove_saved_search(nm))
                m.exec(self.sidebar.viewport().mapToGlobal(pos))
            return
        sid = item.data(0, SERVER_ROLE)
        srv = next((x for x in self.servers() if x["id"] == sid), None) if sid else None
        if srv:
            m.addAction(theme_icon("document-open"), "Verbinden", lambda: self.connect_server(srv))
            m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self.connect_server(srv, True))
            m.addSeparator()
            m.addAction(theme_icon("document-edit", "configure"), "Bearbeiten …", lambda: self.show_servers(sid))
            m.exec(self.sidebar.viewport().mapToGlobal(pos))
            return
        if url:
            m.addAction(theme_icon("document-open"), "Verbinden", lambda: self.connect_network(url))
            m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self.connect_network(url, new_tab=True))
            if item.data(0, OWN_NET_ROLE):
                m.addSeparator()
                m.addAction(theme_icon("list-remove"), "Entfernen", lambda: self.remove_network_place(url))
        elif path:
            m.addAction(theme_icon("document-open"), "Öffnen", lambda: self.navigate(path))
            m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self.add_tab(path))
            m.addAction(theme_icon("window-new"), "In neuem Fenster öffnen", lambda: self.new_window(path))
            if path.startswith(("/run/media/", "/media/")) and os.path.ismount(path):
                dev = bytes(QStorageInfo(path).device()).decode(errors="replace")
                if dev.startswith("/dev/"):
                    m.addAction(theme_icon("media-eject"), "Auswerfen", lambda d=dev, p=path: self.eject_device(d, p))
            if item.data(0, PIN_ROLE):
                m.addAction(theme_icon("window-unpin"), "Vom Schnellzugriff lösen", lambda: self.unpin(path))
            if path in (TRASH_FILES, TRASH):
                m.addAction(theme_icon("trash-empty"), "Papierkorb leeren", self.empty_trash)
            if path == RECENT:
                m.addAction(theme_icon("edit-clear-history", "edit-clear"), "Liste leeren …", self.clear_recent)
            real = isinstance(path, str) and path not in (THIS_PC, TRASH_FILES, TRASH) and path not in VIRTUAL \
                and os.path.isdir(path)
            if real:
                # Wie in der Dateiliste: Ausschneiden, Kopieren, Einfügen …
                is_root = path in ("/", HOME) or os.path.ismount(path) or path in self._personal_dirs()
                m.addSeparator()
                a = m.addAction(theme_icon("edit-cut"), "Ausschneiden", lambda: self._set_clipboard(True, [path]))
                a.setEnabled(not is_root)
                m.addAction(theme_icon("edit-copy"), "Kopieren", lambda: self._set_clipboard(False, [path]))
                md = QGuiApplication.clipboard().mimeData()
                a = m.addAction(theme_icon("edit-paste"), "Einfügen", lambda: self.paste(path))
                a.setEnabled(bool(md and md.hasUrls()) and os.access(path, os.W_OK))
                m.addAction(theme_icon("edit-copy-path", "edit-copy"), "Als Pfad kopieren",
                            lambda: QGuiApplication.clipboard().setText(path))
                if not is_root:
                    m.addAction(theme_icon("edit-rename"), "Umbenennen", lambda: self.rename_folder_dialog(path))
                    m.addAction(theme_icon("edit-delete"), "Löschen",
                                lambda: (self.trash([path]), QTimer.singleShot(400, self.refresh_tree)))
                if not item.data(0, PIN_ROLE) and path not in self.pinned():
                    m.addAction(theme_icon("window-pin", "pin"), "An Schnellzugriff anheften", lambda: self.pin(path))
            m.addSeparator()
            m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.properties([path]))
        elif item.data(0, HEADER_ROLE) and item.text(0) == "Netzwerk":
            m.addAction(theme_icon("list-add"), "Netzwerkadresse hinzufügen …", self.add_network_place)
        else:
            return
        m.exec(self.sidebar.viewport().mapToGlobal(pos))

    def _setup_view(self, v):
        v.setModel(self.proxy)
        v.setSelectionMode(QAbstractItemView.ExtendedSelection)
        v.setEditTriggers(QAbstractItemView.EditKeyPressed)
        v.setDragEnabled(True)
        v.setAcceptDrops(True)
        v.setDropIndicatorShown(True)
        v.setDragDropMode(QAbstractItemView.DragDrop)
        v.setDefaultDropAction(Qt.MoveAction)
        v.doubleClicked.connect(lambda idx: None if self.cfg["singleClick"] else self.activate(idx))
        v.clicked.connect(self._clicked)
        v.setContextMenuPolicy(Qt.CustomContextMenu)
        v.customContextMenuRequested.connect(lambda pos, view=v: self.context_menu(view, pos))
        v.selectionModel().selectionChanged.connect(self.selection_changed)
        if v.model() is self.proxy:
            self.proxy.views = getattr(self.proxy, "views", ()) + (v,)
        v.installEventFilter(self)
        v.viewport().installEventFilter(self)
        v._band = RubberBand(v)                   # sichtbarer Auswahlrahmen
        v._slow = SlowRename(self, v)             # Umbenennen per zweitem, langsamem Klick
        v.setItemDelegate(CheckDelegate(self, v))  # Kontrollkästchen (Option)
        v.setMouseTracking(True)

    def _clicked(self, idx):
        g = GhostPress._inst
        if g is not None and g.synthetic:           # nachgereichtes Loslassen nach dem Ziehen – kein Klick
            return
        if idx.isValid() and idx.column() == COL_RATING and self.view() is self.details \
                and QApplication.keyboardModifiers() == Qt.NoModifier:
            # Sterne direkt in der Spalte setzen (Klick auf den gesetzten Stern = Bewertung löschen)
            src = self.proxy.mapToSource(idx)
            path = self.fs.filePath(src)
            rect = self.details.visualRect(idx)
            x = self.details.viewport().mapFromGlobal(QCursor.pos()).x() - rect.x()
            fm = self.details.fontMetrics()
            star = max(1, min(5, int(x / max(1, fm.horizontalAdvance("★"))) + 1))
            if x <= fm.horizontalAdvance("★") * 5 + 4:
                cur = get_rating(path)
                self.set_rating([path], 0 if star == cur else star)
                self.proxy.dataChanged.emit(idx, idx, [Qt.DisplayRole])
            return
        if self.cfg["singleClick"] and QApplication.keyboardModifiers() == Qt.NoModifier:
            self.activate(idx)

    def _build_views(self):
        self.details = QTreeView()
        self.details.setObjectName("details")
        self._setup_view(self.details)
        self.details.setRootIsDecorated(False)
        self.details.setItemsExpandable(False)
        self.details.setUniformRowHeights(True)
        self.details.setSortingEnabled(True)
        self.details.setIconSize(QSize(20, 20))
        self.details.setAllColumnsShowFocus(True)
        hdr = self.details.header()
        hdr.setStretchLastSection(False)
        hdr.setSectionResizeMode(QHeaderView.Interactive)
        hdr.moveSection(hdr.visualIndex(COL_DATE), 1)
        hdr.moveSection(hdr.visualIndex(COL_TYPE), 2)
        state = self.settings.value("headerState")
        if not state or not hdr.restoreState(state) or hdr.count() != N_COLS:
            hdr.resizeSection(COL_NAME, 380)
            hdr.resizeSection(COL_DATE, 150)
            hdr.resizeSection(COL_TYPE, 180)
            hdr.resizeSection(COL_SIZE, 100)
            for c in EXTRA_COLS:
                hdr.resizeSection(c, 130)
        shown = {int(x) for x in self.cfg["extraCols"].split(",") if x.strip().isdigit()}
        for c in EXTRA_COLS:
            hdr.setSectionHidden(c, c not in shown)
        hdr.setContextMenuPolicy(Qt.CustomContextMenu)
        hdr.customContextMenuRequested.connect(self._header_menu)
        self._header_timer = QTimer(self)
        self._header_timer.setSingleShot(True)
        self._header_timer.setInterval(600)
        self._header_timer.timeout.connect(self.save_folder_state)
        hdr.sectionResized.connect(self._header_changed)
        hdr.sectionMoved.connect(self._header_changed)
        hdr.sortIndicatorChanged.connect(self._sort_changed)
        sort_col = self.settings.value("sortColumn", COL_NAME, int)
        sort_order = Qt.SortOrder(self.settings.value("sortOrder", 0, int))
        self.details.sortByColumn(sort_col, sort_order)
        self._sort_changed(sort_col, sort_order)

        self.icons = QListView()
        self.icons.setObjectName("icons")
        self._setup_view(self.icons)
        self.icons.setViewMode(QListView.IconMode)
        self.icons.setResizeMode(QListView.Adjust)
        self.icons.setMovement(QListView.Static)
        self.icons.setWordWrap(True)
        self.icons.setSpacing(4)
        self.icons.setTextElideMode(Qt.ElideRight)
        keep_drops(self.icons)
        self.views.addWidget(self.details)
        self.views.addWidget(self.icons)
        self._global_header = hdr.saveState()
        self.details_zoom = 0
        self._special = {}

    def _header_menu(self, pos):
        hdr = self.details.header()
        m = QMenu(self)
        def toggle(c, v):
            hdr.setSectionHidden(c, not v)
            self.cfg["extraCols"] = ",".join(str(x) for x in EXTRA_COLS if not hdr.isSectionHidden(x))
            self.save_folder_state()
        def add(menu, col):
            a = menu.addAction(COL_LABELS[col])
            a.setCheckable(True)
            a.setChecked(not hdr.isSectionHidden(col))
            a.toggled.connect(lambda v, c=col: toggle(c, v))
        for col in (COL_DATE, COL_TYPE, COL_SIZE):
            add(m, col)
        m.addSeparator()
        for title, cols in COL_MENU:
            sub = m.addMenu(title)
            n_on = sum(1 for c in cols if not hdr.isSectionHidden(c))
            if n_on:
                sub.setTitle(f"{title}  ({n_on})")
            for c in cols:
                add(sub, c)
            if title in ("Musik", "Video") and not HAS_FFPROBE:
                sub.addSeparator()
                sub.addAction("Braucht ffmpeg (ffprobe)").setEnabled(False)
            if title == "Dokumente" and not shutil.which("pdfinfo"):
                sub.addSeparator()
                sub.addAction("PDF: braucht poppler (pdfinfo)").setEnabled(False)
        m.addSeparator()
        m.addAction("Spaltenbreite anpassen", lambda: [self.details.resizeColumnToContents(c) for c in COL_LABELS])
        m.exec(hdr.mapToGlobal(pos))

    def _build_statusbar(self):
        self.statusw = QWidget()
        self.statusw.setObjectName("statusbar")
        self.statusw.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self.statusw)
        self.status_layout = lay
        lay.setContentsMargins(12, 2, 8, 4)
        self.status = QLabel()
        lay.addWidget(self.status)
        lay.addStretch(1)
        self.copy_badge = QPushButton()
        self.copy_badge.setObjectName("copybadge")
        self.copy_badge.setFlat(True)
        self.copy_badge.setToolTip("Fortschritt anzeigen")
        self.copy_badge.clicked.connect(lambda: (self.copy_window.show(), self.copy_window.raise_()))
        self.copy_badge.setVisible(False)
        lay.addWidget(self.copy_badge)
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setObjectName("zoom")
        self.zoom.setRange(32, 256)
        self.zoom.setSingleStep(8)
        self.zoom.setPageStep(32)
        self.zoom.setToolTip("Symbolgröße (auch Strg + Mausrad)")
        self.zoom.valueChanged.connect(self.set_icon_size)
        lay.addWidget(self.zoom)
        lay.addSpacing(8)
        self.btn_details = self._button("view-list-details", tip="Details", slot=lambda: self.set_view_mode("details"))
        self.btn_icons = self._button("view-list-icons", tip="Große Symbole", slot=lambda: self.set_view_mode("large"))
        for b in (self.btn_details, self.btn_icons):
            b.setCheckable(True)
            b.setIconSize(QSize(16, 16))
            lay.addWidget(b)
        return self.statusw

    def _build_shortcuts(self):
        def sc(keys, slot):
            for k in keys if isinstance(keys, (list, tuple)) else [keys]:
                s = QShortcut(QKeySequence(k), self)
                s.setContext(Qt.WindowShortcut)
                s.activated.connect(slot)
        sc("Alt+Left", self.go_back)
        sc("Alt+Right", self.go_forward)
        sc(["Alt+Up", "Backspace"], self.go_up)
        sc("F5", self.refresh)
        sc(["Ctrl+L", "Alt+D"], self.crumb.start_edit)
        sc(["Ctrl+F", "Ctrl+E"], lambda: (self.search.setFocus(), self.search.selectAll()))
        sc("Ctrl+C", self.copy)
        sc("Ctrl+X", self.cut)
        sc("Ctrl+V", self.paste)
        sc("F2", self.rename)
        sc("Ctrl+Z", self.undo)
        sc("Ctrl+Y", self.redo)
        sc("Ctrl+D", self.duplicate)
        sc("Ctrl+Shift+Z", self.redo)
        sc("Delete", self.trash)
        sc("Shift+Delete", self.delete_permanently)
        sc("Ctrl+A", self.select_all)
        sc("Ctrl+Shift+N", self.new_folder)
        sc("Ctrl+Alt+N", self.new_text_file)
        sc("Ctrl+Shift+C", lambda: QGuiApplication.clipboard().setText(
            "\n".join(f'"{p}"' if " " in p else p for p in self.selected_paths()) or self.current))
        sc("Ctrl+H", lambda: self.toggle_option("showHidden"))
        sc("Alt+P", lambda: self.toggle_option("previewPane"))
        sc("Alt+Return", self.properties)
        sc("Ctrl+N", lambda: self.new_window(self.current))
        sc("Ctrl+T", self.new_tab)
        sc("Ctrl+W", lambda: self.close_tab(self.tabbar.currentIndex()))
        sc("Ctrl+Shift+T", self.reopen_tab)
        sc("Ctrl+Tab", lambda: self.tabbar.setCurrentIndex((self.tabbar.currentIndex() + 1) % self.tabbar.count()))
        sc("Ctrl+Shift+Tab", lambda: self.tabbar.setCurrentIndex((self.tabbar.currentIndex() - 1) % self.tabbar.count()))
        sc("Ctrl+,", self.show_options)
        sc("F11", lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        sc("F4", self.crumb.start_edit)
        for n, mode in enumerate(VIEW_SHORTCUT_MODES, 1):
            sc(f"Ctrl+Shift+{n}", lambda m=mode: self.set_view_mode(m))
        for keys, mode in (("Ctrl+Shift+9", "gallery"), ("Ctrl+Shift+0", "columns"), ("Ctrl+Alt+T", "timeline")):
            sc(keys, lambda m=mode: self.set_view_mode(m))
        for n in range(1, 10):
            sc(f"Ctrl+{n}", lambda n=n: self.tabbar.setCurrentIndex(
                self.tabbar.count() - 1 if n == 9 else min(n, self.tabbar.count()) - 1))

    # ── Darstellung & Einstellungen ──
    def apply_settings(self, initial=False):
        cfg = self.cfg
        theme = cfg["theme"]
        if theme == "system":
            theme = "light" if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light else "dark"
        nn_acc, nn_bg = neonote_colors() if cfg["neonoteColors"] else (None, None)
        bg = nn_bg or cfg["bgColor"]
        if bg == "light":
            light, bg = True, ""
        elif bg and QColor(bg).isValid() and (nn_bg or theme != "light" or QColor(bg).lightness() > 150):
            light = QColor(bg).lightness() > 150     # dunkler Hintergrund gilt nur, solange Design nicht „Hell“ ist
        else:
            light, bg = theme == "light", ""
        self.colors = c = dict(LIGHT if light else DARK)
        if bg:
            self.colors = c = tinted_colors(c, QColor(bg).name(), light)
        _name, on_dark, on_light = ACCENTS.get(cfg["accent"], ACCENTS["silver"])
        silver = cfg["accent"] == "silver"
        own = nn_acc or (cfg["accentCustom"] if cfg["accent"] == "custom" else None)
        if own and QColor(own).isValid():
            on_dark = QColor(own).name()
            on_light = QColor(own).darker(130).name() if QColor(own).lightness() > 120 else on_dark
            silver = False
        self.accent_silver = silver
        accent = on_light if light else on_dark
        if silver:
            c.update(accent=accent, accentStrong="#8a8a8a" if light else "#6e6e6e",
                     sel="rgba(0,0,0,0.09)" if light else "rgba(255,255,255,0.13)")
        else:
            c.update(accent=accent, accentStrong=on_light, sel=hex_rgba(accent, 0.15 if light else 0.24))
        row, self.side_row = ROW_HEIGHTS.get(cfg["density"], ROW_HEIGHTS["normal"])
        if cfg["sidebarRow"]:
            self.side_row = cfg["sidebarRow"]
        c.update(row=row, font=cfg["fontSize"], ctxw=cfg["ctxWidth"])
        c.update(mainwin=c["window"], central=c["window"], statusbg=c["window"], tabsel=c["bar"],
                 topfield=c["field"], topborder=c["fieldBorder"],
                 divider=c["border"] if cfg["dividers"] else "transparent",
                 cborder="none")
        c.update(style_extras(cfg, light, c["font"]))
        fader = getattr(QApplication.instance(), "_fader", None)
        if fader is not None:
            fader.enabled = cfg["scrollAutoHide"]
        if hasattr(self, "views"):
            QTimer.singleShot(0, lambda: overlay_scrollbars(self))
            sync_autostart(bool(self.cfg["keepRunning"]) and bool(self.cfg["autostartBackground"]))
        if getattr(self, "_copy_window", None) is not None:
            try:
                self._copy_window.apply_look()
            except RuntimeError:
                pass
        if getattr(self, "frame_overlay", None):
            self.frame_overlay.color = QColor(c["border"])
            self.frame_overlay.update()
        ICON_PREFS["neoNav"] = cfg["neoNavIcons"]
        if ICON_PREFS.get("monoSmall") != cfg["monoSmallIcons"]:
            ICON_PREFS["monoSmall"] = cfg["monoSmallIcons"]
            THEME_FILES.cache.clear()
        if ICON_PREFS.get("neoMedia") != cfg["neoMediaIcons"] or ICON_PREFS.get("neoImage") != cfg["neoImageIcons"]:
            ICON_PREFS["neoMedia"] = cfg["neoMediaIcons"]
            ICON_PREFS["neoImage"] = cfg["neoImageIcons"]
            on = cfg["neoMediaIcons"] or cfg["neoImageIcons"]
            NEO_MEDIA.set_theme("Neo11-Silber" if on and icon_theme_installed("Neo11-Silber") else None)
            if hasattr(self, "icon_provider"):
                self.icon_provider.cache.clear()
                self.fs.setIconProvider(self.icon_provider)
        if self.glass:
            # Eine durchgehende, durchscheinende Fläche: nur das Fenster malt, alles andere ist durchsichtig
            a = max(0.3, min(1.0, cfg["glassOpacity"] / 100))
            c.update(mainwin="transparent", central=hex_rgba(c["window"], a), statusbg="transparent",
                     strip="transparent", side="transparent", base="transparent", bar="transparent",
                     tabsel="rgba(0,0,0,0.06)" if light else "rgba(255,255,255,0.07)",
                     # Adress- und Suchfeld gehören zur Fläche – erst beim Hineinklicken sichtbar
                     topfield="transparent", topborder="transparent",
                     fieldFocus="rgba(255,255,255,0.55)" if light else "rgba(255,255,255,0.08)")
            if cfg["glassMenus"]:
                c.update(menu=hex_rgba(c["menu"], min(1.0, a + 0.08)))
        c.update(field_styles(cfg, c))
        # Tabs „verschmolzen“: die Leiste malt NeoTabBar/der Tabstreifen selbst (mit Aussparung für den aktiven Tab)
        self._tab_merged = cfg["tabStyle"] == "merged"
        c["tabrad"] = max(0, min(16, cfg["tabRadius"]))
        if self._tab_merged:
            look = cfg["tabLook"]
            if look == "dark":
                if self.glass:
                    self._strip_fill = QColor(0, 0, 0, 22 if light else 70)   # Streifen dunkler als die Fläche
                    self._tab_fill = None                                       # aktiver Tab = die Glasfläche selbst
                else:
                    self._strip_fill = QColor(c["strip"])
                    self._tab_fill = QColor(c["bar"])
            elif look == "plain":
                # alles eine durchgehende Fläche – kein Kasten; der aktive Tab hebt sich nur durch helle Schrift
                # und einen kurzen, runden Strich in der Akzentfarbe unten ab
                self._strip_fill = None
                self._tab_fill = None
            elif look == "lift":
                # oben bleibt die Fläche; aktiver Tab und Adress-/Befehlsleiste gleich leicht aufgehellt –
                # der Tab wächst so aus der Leiste heraus
                self._strip_fill = None
                if self.glass:
                    lift = "rgba(255,255,255,0.30)" if light else "rgba(255,255,255,0.07)"
                    self._tab_fill = QColor(255, 255, 255, 77 if light else 18)
                else:
                    lift = c["bar"]
                    self._tab_fill = QColor(c["bar"])
                    if QColor(c["bar"]) == QColor(c["window"]):
                        lift = "rgba(0,0,0,0.035)" if light else "rgba(255,255,255,0.05)"
                        self._tab_fill = QColor(0, 0, 0, 9) if light else QColor(255, 255, 255, 13)
                c["bar"] = lift
            else:
                # eine durchgehende Fläche wie vorher – nur der aktive Tab weich hervorgehoben (mit Füßen)
                self._strip_fill = None
                if self.glass:
                    self._tab_fill = QColor(0, 0, 0, 15) if light else QColor(255, 255, 255, 18)
                else:
                    self._tab_fill = QColor(c["bar"])
                    if QColor(c["bar"]) == QColor(c["strip"]):
                        self._tab_fill = QColor(0, 0, 0, 15) if light else QColor(255, 255, 255, 18)
            c["stripbg"] = "transparent"
            c["tabsel"] = "transparent"
        else:
            c["stripbg"] = c["strip"]
        app = QApplication.instance()
        app.setPalette(make_palette(c, light))
        c["selDim"], c["selDimEdge"] = sel_dim(c["sel"]), "rgba(128,128,128,0.45)"
        app.setStyleSheet(STYLE % c + slider_qss(cfg, c) + checkbox_qss(cfg, c))

        # Option: dunkler Rahmen, aber helle Listen links und rechts
        lists_light = self.lists_light = cfg["listsLight"] and not light
        if lists_light:
            lc = dict(LIGHT)
            if silver:
                lc.update(accent=on_light, accentStrong="#8a8a8a", sel="rgba(0,0,0,0.09)")
            else:
                lc.update(accent=on_light, accentStrong=on_light, sel=hex_rgba(on_light, 0.15))
            lc.update(row=row, font=cfg["fontSize"], ctxw=cfg["ctxWidth"], mainwin=lc["window"], central=lc["window"],
                      statusbg=lc["window"], tabsel=lc["bar"], cborder="none",
                      topfield=lc["field"], topborder=lc["fieldBorder"],
                      divider=lc["border"] if cfg["dividers"] else "transparent")
            lc.update(style_extras(cfg, True, cfg["fontSize"]))
            lc.update(field_styles(cfg, lc))
            lc["selDim"], lc["selDimEdge"] = sel_dim(lc["sel"]), "rgba(128,128,128,0.45)"
        else:
            lc = c
        self.pane_colors = lc
        for w in (self.sidebar, self.details, self.icons, self.drives, self.preview):
            if lists_light:
                w.setStyleSheet(STYLE % lc + checkbox_qss(cfg, lc))
                w.setPalette(make_palette(lc, True))
            else:
                w.setStyleSheet("")
                w.setPalette(app.palette())
        f = app.font()
        f.setPointSize(cfg["fontSize"])
        app.setFont(f)

        win11 = find_win11_theme(light)
        neo11 = find_neo11_theme(light)
        wanted = {"system": self.base_icon_theme, "breeze": "breeze", "breeze-dark": "breeze-dark",
                  "win11": win11 or self.base_icon_theme, "neo11": neo11 or self.base_icon_theme,
                  "auto": neo11 or win11 or ("breeze" if light else self.base_icon_theme)}.get(cfg["iconTheme"], self.base_icon_theme)
        if wanted and wanted != QIcon.themeName():
            print(f"neoexplorer: Symbolpaket {wanted} (vorher {QIcon.themeName()})", file=sys.stderr)
            QIcon.setThemeName(wanted)
            THEME_FILES.set_theme(wanted if wanted != self.base_icon_theme else None)
            self.icon_provider.cache.clear()
            self.fs.setIconProvider(self.icon_provider)
            for obj, names in self._iconed:
                obj.setIcon(theme_icon(*names))
            for i in range(self.tabbar.count()):
                st = self.tab_states.get(self.tabbar.tabData(i))
                if st:
                    self.tabbar.setTabIcon(i, self._tab_icon(st["path"]))
            self.crumb.set_path(self.current)

        self.proxy.show_ext = cfg["showExtensions"]
        self.proxy.placeholder = cfg["thumbPlaceholder"]
        self.proxy.infotips = cfg["infoTips"]
        self.proxy.group = cfg["groupBy"] if cfg["groupBy"] in dict(GROUPS) else "none"
        if getattr(self, "current", None) and self.current != THIS_PC:
            self.proxy.folder_sizes = cfg["folderSizes"] and not is_network(self.current)
            self.proxy.meta_ok = cfg["netMedia"] or not is_network(self.current)
            self.proxy.tag_search = self.cfg["searchTags"]
            self.proxy.forget_hidden()
        self.details.setUniformRowHeights(self.proxy.group == "none")
        for k, a in getattr(self, "group_actions", {}).items():
            a.setChecked(k == self.proxy.group)
        self.proxy.folders_first = cfg["foldersFirst"]
        filt = QDir.AllEntries | QDir.NoDotAndDotDot | QDir.AllDirs | QDir.System
        if cfg["showHidden"]:
            filt |= QDir.Hidden
        if self.fs.filter() != filt:
            self.fs.setFilter(filt)
        if self.proxy.show_hidden != cfg["showHidden"]:
            self.proxy.show_hidden = cfg["showHidden"]
            refilter(self.proxy)
        self.statusw.setVisible(cfg["statusBar"])
        self.preview.setVisible(cfg["previewPane"])
        QTimer.singleShot(0, self.ensure_preview_width)
        self.btn_preview.setChecked(cfg["previewPane"])
        self.act_preview.setChecked(cfg["previewPane"])
        self.act_statusbar.setChecked(cfg["statusBar"])
        self.act_ext.setChecked(cfg["showExtensions"])
        self.act_hidden.setChecked(cfg["showHidden"])
        self.act_compact.setChecked(cfg["density"] == "compact")
        self.details.setIconSize(QSize(18, 18) if row < 26 else QSize(20, 20) if row < 32 else QSize(24, 24))
        if getattr(self, "current", None) and self.current != THIS_PC:
            self.apply_folder_view(self._state_path() if self._results_shown() else self.current)
        else:
            self.set_view_mode(cfg["viewMode"], save=False)
        self.fill_sidebar()
        self.sidebar.doItemsLayout()
        if hasattr(self, "tabbar"):
            for i in range(self.tabbar.count()):
                st = self.tab_states.get(self.tabbar.tabData(i))
                if st:
                    self.tabbar.setTabIcon(i, self._tab_icon(st["path"]))
            self.update_tab_close()
            self.tabbar.updateGeometry()
            self.tabbar.adjustSize()
        self.place_gear()
        self.update_search_icon()
        if not initial and getattr(self, "current", None) == THIS_PC:
            self.drives.fill()
        if not initial:
            self.proxy.invalidate()
            self.update_preview()
            self.update_status()

    def set_option(self, key, value):
        old = self.cfg[key]
        self.cfg[key] = value
        # einfache Schalter sofort umsetzen – ohne die ganze Oberfläche neu aufzubauen (das dauerte Sekunden)
        if key == "previewPane":
            sizes = self.splitter.sizes()
            if old and len(sizes) == 3 and sizes[2] >= 160:
                self.cfg["previewWidth"] = int(sizes[2])
            self.preview.setVisible(value)
            self.btn_preview.setChecked(value)
            if hasattr(self, "act_preview"):
                self.act_preview.setChecked(value)
            if value:
                self.ensure_preview_width()
                QTimer.singleShot(0, self.update_preview)
            return
        if key == "statusBar":
            self.statusw.setVisible(value)
            self.act_statusbar.setChecked(value)
            return
        self.apply_settings()

    def toggle_option(self, key):
        self.set_option(key, not self.cfg[key])

    def show_options(self, page_name=None):
        old = getattr(self, "_opts", None)
        try:
            if old is not None and old.isVisible():      # schon offen → nach vorn holen (ggf. aus der Taskleiste)
                old.showNormal()
                old.raise_()
                old.activateWindow()
                return
        except RuntimeError:
            pass
        self._opts = OptionsDialog(self, page_name if isinstance(page_name, str) else None)
        self._opts.show()

    # ── Tabs ──
    def _tab_icon(self, path):
        if not self.cfg["tabIcons"]:
            return QIcon()
        return self._tab_icon_raw(path)

    def _tab_icon_raw(self, path):
        if path == THIS_PC:
            return theme_icon("computer", "drive-harddisk")
        if path == START:
            return theme_icon("neo11-nav-home", "user-home", "go-home")
        if path == RECENT:
            return theme_icon("neo11-nav-recent", "document-open-recent", "folder-recent")
        if path == GALLERY:
            return theme_icon("neo11-nav-gallery", "folder-pictures", "image-x-generic")
        if path == HOME:
            return theme_icon("user-home", "folder")
        if path in (TRASH_FILES, TRASH):
            return theme_icon("user-trash", "folder")
        if is_network(path):
            return theme_icon("folder-network", "folder")
        return theme_icon(*SPECIAL_DIRS.get(path, "folder").split("|"))

    def add_tab(self, path, activate=True):
        tid = self.next_tab
        self.next_tab += 1
        self.tab_states[tid] = {"path": path, "history": [path], "hpos": 0}
        i = self.tabbar.addTab(self._tab_icon(path), title_for(path))
        self.tabbar.setTabData(i, tid)
        self.tabbar.setTabToolTip(i, remote_url(path) or path)
        close = QToolButton()
        close.setObjectName("tabclose")
        close.setText("✕")
        close.setAutoRaise(True)
        close.setToolTip("Tab schließen (Strg+W)")
        close.clicked.connect(lambda _=False, b=close: self._close_button(b))
        sp = close.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        close.setSizePolicy(sp)
        self.tabbar.setTabButton(i, QTabBar.RightSide, close)
        if activate:
            self.tabbar.setCurrentIndex(i)
        self.update_tab_close()
        return i

    def update_tab_close(self):
        mode = self.cfg["tabClose"]
        cur = self.tabbar.currentIndex()
        hov = getattr(self.tabbar, "hover", -1)
        for i in range(self.tabbar.count()):
            b = self.tabbar.tabButton(i, QTabBar.RightSide)
            if b is not None:
                b.setVisible(mode == "always" or (mode == "active" and i == cur) or (mode == "hover" and i in (hov, cur)))

    def _tab_index(self, tid):
        for i in range(self.tabbar.count()):
            if self.tabbar.tabData(i) == tid:
                return i
        return -1

    def _close_button(self, button):
        for i in range(self.tabbar.count()):
            if self.tabbar.tabButton(i, QTabBar.RightSide) is button:
                self.close_tab(i)
                return

    def close_tab(self, i):
        if i < 0:
            return
        if self.tabbar.count() == 1:
            self.close()
            return
        st = self.tab_states.pop(self.tabbar.tabData(i), None)
        if st:
            self.closed_tabs.append((i, {"path": st["path"], "history": list(st.get("history", [st["path"]])),
                                         "hpos": st.get("hpos", 0)}))
            del self.closed_tabs[:-25]
        self.tabbar.removeTab(i)
        self.save_tabs_soon()

    def tab_menu(self, pos):
        i = self.tabbar.tabAt(pos)
        m = QMenu(self)
        m.addAction("Neuer Tab\tStrg+T", self.new_tab)
        a = m.addAction("Geschlossenen Tab wieder öffnen\tStrg+Umschalt+T", self.reopen_tab)
        a.setEnabled(bool(self.closed_tabs))
        if i >= 0:
            m.addSeparator()
            m.addAction("Tab schließen\tStrg+W", lambda: self.close_tab(i))
            o = m.addAction("Andere Tabs schließen",
                            lambda: [self.close_tab(k) for k in range(self.tabbar.count() - 1, -1, -1) if k != i])
            o.setEnabled(self.tabbar.count() > 1)
        m.exec(self.tabbar.mapToGlobal(pos))

    def reopen_tab(self):
        """Zuletzt geschlossenen Tab wieder öffnen (Strg+Umschalt+T) – mit seinem Verlauf."""
        while self.closed_tabs:
            i, st = self.closed_tabs.pop()
            p = st["path"]
            if p == THIS_PC or p in VIRTUAL or os.path.isdir(p):
                break
        else:
            self.status.setText("Kein geschlossener Tab zum Wiederherstellen")
            return
        self.add_tab(p, activate=False)
        last = self.tabbar.count() - 1
        tid = self.tabbar.tabData(last)
        self.tab_states[tid].update(history=st["history"] or [p], hpos=min(st["hpos"], len(st["history"]) - 1))
        if 0 <= i < last:
            self.tabbar.moveTab(last, i)
            last = i
        self.tabbar.setCurrentIndex(last)

    def save_tabs_soon(self):
        """Offene Tabs laufend sichern – nach einem Absturz kommt beim nächsten Start alles wieder."""
        if getattr(self, "secondary", False) or not hasattr(self, "tabbar"):
            return
        if not hasattr(self, "_tabs_timer"):
            self._tabs_timer = QTimer(self)
            self._tabs_timer.setSingleShot(True)
            self._tabs_timer.setInterval(1500)
            self._tabs_timer.timeout.connect(self._save_tabs)
        self._tabs_timer.start()

    def _save_tabs(self):
        if self.isHidden() or not self.tabbar.count():
            return
        tabs = [self.tab_states[self.tabbar.tabData(i)]["path"] for i in range(self.tabbar.count())
                if self.tabbar.tabData(i) in self.tab_states]
        self.cfg["tabs"] = [p for p in tabs if p == THIS_PC or not is_network(p)] or [HOME]
        self.settings.setValue("currentTab", self.tabbar.currentIndex())
        self.cfg.s.sync()
        self.settings.sync()

    def state(self):
        return self.tab_states[self.tabbar.tabData(self.tabbar.currentIndex())]

    def load_tab(self, i):
        if i < 0:
            return
        self.update_tab_close()
        st = self.tab_states.get(self.tabbar.tabData(i))
        if not st:
            return
        if st["path"] != THIS_PC and st["path"] not in VIRTUAL and not os.path.isdir(st["path"]):
            st["path"] = HOME
        self.show_path(st["path"])

    def _update_tab(self):
        i = self.tabbar.currentIndex()
        path = self.current
        self.tabbar.setTabText(i, title_for(path))
        self.tabbar.setTabIcon(i, self._tab_icon(path))
        self.tabbar.setTabToolTip(i, remote_url(path) or path)
        self.save_tabs_soon()

    # ── Navigation ──
    def view(self):
        w = self.views.currentWidget()
        return getattr(w, "list_view", w)

    def special_view(self, mode):
        w = self._special.get(mode)
        if w is None:
            w = {"gallery": GalleryView, "columns": ColumnsView, "timeline": TimelineView}[mode](self)
            self._special[mode] = w
            self.views.addWidget(w)
        return w

    def navigate(self, path, add=True):
        if path != THIS_PC and path not in VIRTUAL:
            path = os.path.abspath(path)
        if path == THIS_PC or path in VIRTUAL:
            pass
        elif not os.path.isdir(path):
            neo_warning(self, APP_NAME, f"Der Ordner „{path}“ ist nicht erreichbar.")
            return
        elif not os.access(path, os.R_OK | os.X_OK):
            neo_warning(self, APP_NAME, f"Keine Berechtigung, „{path}“ zu öffnen.")
            return
        st = self.state()
        if add and path != st["path"]:
            st["history"] = st["history"][: st["hpos"] + 1] + [path]
            st["hpos"] = len(st["history"]) - 1
        st["path"] = path
        self.show_path(path)

    def show_path(self, path):
        self.current = path
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.proxy.set_pattern("")
        self.search_timer.stop()
        self.search_origin = None
        if path in VIRTUAL:
            self.results.start(path, self.gallery_roots() if path == GALLERY else None)
            self.views.setCurrentWidget(self.results)
            self.apply_folder_view(path)
            self.crumb.set_path(path)
            title = title_for(path)
            self.setWindowTitle(f"{title} – {APP_NAME}")
            self.search.setPlaceholderText(f"{title} durchsuchen")
            self._update_tab()
            self._sync_sidebar()
            self.update_nav()
            self.update_status()
            self.update_actions()
            self._update_zoom_visibility()
            return
        self.results.clear()
        if self.views.currentWidget() is self.results:
            self.views.setCurrentWidget(self.details)   # Ergebnisliste verlassen, sonst bliebe sie vorn
        if path == THIS_PC:
            self.drives.fill()
            self.views.setCurrentWidget(self.drives)
        else:
            self.apply_folder_view(path)   # gemerkte Ansicht dieses Ordners (oder die Standardansicht)
        self._update_zoom_visibility()
        if path == THIS_PC:
            self.crumb.set_path(path)
            self.setWindowTitle(f"Dieser PC – {APP_NAME}")
            self.search.setPlaceholderText("Dieser PC durchsuchen")
            self._update_tab()
            self._sync_sidebar()
            self.update_nav()
            self.update_status()
            self.update_actions()
            if self.cfg["previewPane"]:
                self.preview.show_paths([])
            return
        self.fs.setRootPath(path)
        src = self.fs.index(path)
        net = is_network(path)
        self.proxy.folder_sizes = self.cfg["folderSizes"] and not net
        self.proxy.meta_ok = self.cfg["netMedia"] or not net
        self.proxy.tag_search = self.cfg["searchTags"]
        self.meta.drop_queued()                    # Medien-Infos des alten Ordners nicht mehr abarbeiten
        self.proxy.set_root(src)
        idx = self.proxy.mapFromSource(src)
        self.details.setRootIndex(idx)
        self.icons.setRootIndex(idx)
        if self.view_mode in self.SPECIAL_VIEWS:
            self.views.currentWidget().load(self)
        self.crumb.set_path(path)
        title = title_for(path)
        self.setWindowTitle(f"{title} – {APP_NAME}")
        self.search.setPlaceholderText(f"{title} durchsuchen")
        self._update_tab()
        self._update_thumbnail_flag()
        self._sync_sidebar()
        self.update_nav()
        self.update_status()
        self.update_actions()
        self.update_preview()

    def _dim_views(self):
        out = [getattr(self, "details", None), getattr(self, "icons", None)]
        drives = getattr(self, "drives", None)
        if drives is not None:
            out += drives.all_lists()
        return [v for v in out if v is not None]

    def _focus_dim(self, _old, now):
        """Markierung blass, wenn die Liste den Fokus verliert (Navigation, Adressleiste, anderes Fenster)."""
        try:
            for v in self._dim_views():
                dim = not (now is not None and (now is v or v.isAncestorOf(now)))
                if v.property("dimsel") is not dim:
                    v.setProperty("dimsel", dim)
                    v.style().unpolish(v)
                    v.style().polish(v)
                    v.viewport().update()
        except RuntimeError:
            pass

    def _clipboard_changed(self):
        """Ausgeschnittene Elemente (Strg+X, auch aus Dolphin/anderen Fenstern) blass zeigen."""
        try:
            md = QApplication.clipboard().mimeData()
        except RuntimeError:
            return
        new = set()
        if md is not None and md.hasUrls() and bytes(md.data("application/x-kde-cutselection")).strip() == b"1":
            new = {os.path.abspath(u.toLocalFile()) for u in md.urls() if u.isLocalFile()}
        if new != self.cut_paths:
            self.cut_paths = new
            for v in self._dim_views() + [getattr(self, "sidebar", None)]:
                if v is not None:
                    v.viewport().update()
            res = getattr(self, "results", None)
            if res is not None:
                res.view().viewport().update()

    def cancel_cut(self):
        if self.cut_paths:
            QApplication.clipboard().clear()
            self.status.setText("Ausschneiden abgebrochen")
            return True
        return False

    def _sidebar_key(self, it):
        if it.data(0, ACTION_ROLE) == "group":
            return ("grp", it.text(0))
        v = it.data(0, NET_ROLE) or it.data(0, Qt.UserRole)
        return ("path", v) if isinstance(v, str) and v else None

    def _sidebar_expanded(self):
        """Aufgeklappte Ordner/Laufwerke/Server merken (für den Neuaufbau, z. B. mit F5)."""
        out = set()
        stack = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.isExpanded() and not it.data(0, HEADER_ROLE):
                k = self._sidebar_key(it)
                if k:
                    out.add(k)
            stack += [it.child(i) for i in range(it.childCount())]
        return out

    def _restore_expanded(self, keys):
        """Nach dem Neuaufbau wieder aufklappen – von außen nach innen (Unterordner kommen erst beim Aufklappen)."""
        if not keys:
            return
        todo = set(k for k in keys if k[0] == "path")
        net_waiting = False
        for _round in range(30):
            done_any = False
            stack = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
            while stack:
                it = stack.pop()
                k = self._sidebar_key(it)
                if k in todo and not it.isExpanded():
                    # auch Netzlaufwerke: sie sind schon verbunden, das Verbinden geht also schnell; ihre
                    # Unterordner kommen erst danach – dann geht es in _expand_network weiter
                    if it.data(0, NET_ROLE) is not None and not it.data(0, TREE_ROLE):
                        net_waiting = True
                    it.setExpanded(True)               # lädt die Unterordner
                    todo.discard(k)
                    done_any = True
                stack += [it.child(i) for i in range(it.childCount())]
            if not done_any:
                break
        self._pending_restore = todo if (todo and net_waiting) else None

    def _sync_sidebar(self, scroll=True):
        """Markierung in der Navigation an den offenen Ordner anpassen. scroll=False: Bildlauf bleibt, wo er ist
        (nach Ablegen/Aktualisieren – sonst sprang die Navigation zurück zum offenen Ordner)."""
        sb = self.sidebar.verticalScrollBar()
        keep = sb.value()
        node = self._reveal_in_tree(self.current) if scroll else None
        if node is not None and node.data(0, Qt.UserRole) == self.current:
            self.sidebar.blockSignals(True)
            self.sidebar.clearSelection()
            node.setSelected(True)
            self.sidebar.blockSignals(False)
            self.sidebar.scrollToItem(node)
            return
        if not scroll:
            self.sidebar.blockSignals(True)
            self.sidebar.setCurrentItem(None)
            self.sidebar.blockSignals(False)
        self.sidebar.blockSignals(True)
        self.sidebar.clearSelection()
        stack = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
        while stack:
            it = stack.pop()
            if it.data(0, Qt.UserRole) == self.current:
                it.setSelected(True)
                break
            stack += [it.child(i) for i in range(it.childCount())]
        self.sidebar.blockSignals(False)
        if not scroll:
            sb.setValue(keep)

    # Ziehen über die Navigation: sanft mitscrollen und Ordner nach kurzem Verweilen aufklappen
    def _sidebar_drag_track(self, pos, it):
        if not hasattr(self, "_sb_drag_timer"):
            self._sb_drag_timer = QTimer(self)
            self._sb_drag_timer.setInterval(16)
            self._sb_drag_timer.timeout.connect(self._sidebar_drag_tick)
            self._sb_expand_timer = QTimer(self)
            self._sb_expand_timer.setSingleShot(True)
            self._sb_expand_timer.timeout.connect(self._sidebar_drag_expand)
            self._sb_hover = None
        h = self.sidebar.viewport().height()
        edge = max(28, min(60, h // 6))
        y = pos.y()
        if y < edge:
            self._sb_speed = -max(1.0, (edge - y) / edge * 18)
        elif y > h - edge:
            self._sb_speed = max(1.0, (y - (h - edge)) / edge * 18)
        else:
            self._sb_speed = 0
        self._sb_acc = getattr(self, "_sb_acc", 0.0)
        if self._sb_speed and not self._sb_drag_timer.isActive():
            self._sb_drag_timer.start()
        elif not self._sb_speed:
            self._sb_drag_timer.stop()
        if it is not self._sb_hover:
            self._sb_hover = it
            self._sb_expand_timer.stop()
            if it is not None and not it.isExpanded() and (it.childCount() or it.data(0, TREE_ROLE)):
                self._sb_expand_timer.start(self.cfg["dragExpandDelay"])

    def _sidebar_drag_tick(self):
        sb = self.sidebar.verticalScrollBar()
        self._sb_acc += self._sb_speed
        step = int(self._sb_acc)
        if step:
            self._sb_acc -= step
            sb.setValue(sb.value() + step)
        if (self._sb_speed < 0 and sb.value() <= sb.minimum()) or (self._sb_speed > 0 and sb.value() >= sb.maximum()):
            self._sb_drag_timer.stop()

    def _sidebar_drag_expand(self):
        it = self._sb_hover
        if it is not None:
            try:
                it.setExpanded(True)
            except RuntimeError:
                pass

    def _sidebar_drag_stop(self):
        if hasattr(self, "_sb_drag_timer"):
            self._sb_drag_timer.stop()
            self._sb_expand_timer.stop()
            self._sb_hover = None

    def update_nav(self):
        st = self.state()
        self.btn_back.setEnabled(st["hpos"] > 0)
        self.btn_fwd.setEnabled(st["hpos"] < len(st["history"]) - 1)
        self.btn_up.setEnabled(self.current != THIS_PC and self.current not in VIRTUAL)

    def go_back(self):
        st = self.state()
        if st["hpos"] > 0:
            st["hpos"] -= 1
            self.navigate(st["history"][st["hpos"]], add=False)

    def go_forward(self):
        st = self.state()
        if st["hpos"] < len(st["history"]) - 1:
            st["hpos"] += 1
            self.navigate(st["history"][st["hpos"]], add=False)

    def go_up(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        if self.current == THIS_PC or self.current in VIRTUAL:
            return
        if self.current == "/" or self.current in {d["root"] for d in drive_list()}:
            self.navigate(THIS_PC)  # wie Windows: von C:\ geht es zu „Dieser PC“
            return
        m = kiofuse_match(self.current)
        if m and len([p for p in m.group(3).split("/") if p]) <= 1:
            return  # oberste Ebene einer Netzwerkadresse
        parent = os.path.dirname(self.current.rstrip("/"))
        if parent and parent != self.current:
            self.navigate(parent)

    def refresh(self):
        self.thumbs.clear()
        self.meta.clear()
        self.proxy.forget_hidden()
        self.fill_sidebar()
        if self.views.currentWidget() is self.results and self.current not in VIRTUAL:
            self._start_deep_search()
            return
        self.navigate(self.current, add=False)

    def on_search(self, text):
        if self.current == THIS_PC:
            self.drives.fill(text)                 # Kacheln sofort filtern …
            if self.cfg["searchSub"] and self.cfg["searchPC"]:
                if text.strip():
                    self.search_timer.start()      # … und kurz danach alle Laufwerke durchsuchen
                else:
                    self.search_timer.stop()
                    self._end_deep_search()
            self.update_status()
            return
        if self.current in VIRTUAL:
            self.results.filter.set_query(text)
            self.update_status()
            return
        if self.cfg["searchSub"] and (self.cfg["searchNetwork"] or not is_network(self.current)):
            if text.strip():
                self.proxy.set_pattern(text)       # sofort im Ordner filtern, gleich danach tiefer suchen
                self.search_timer.start()
            else:
                self.search_timer.stop()
                self._end_deep_search()
                self.proxy.set_pattern("")
            self.update_status()
            return
        self.proxy.set_pattern(text)
        self.update_status()

    def search_roots(self):
        """Dieser PC: persönlicher Ordner + alle eingehängten Laufwerke (je nur einmal), Netzlaufwerke zuletzt."""
        local, net = [HOME], []
        for d in drive_list():
            root = d.get("root") or ""
            if not root or not os.path.isdir(root):
                continue
            if root == "/":
                if self.cfg["searchSystem"]:
                    local.append("/")
                continue
            (net if d.get("net") else local).append(root)
        if self.cfg["searchNetwork"]:
            urls = [u for _n, u in self.network_places()] + [server_url(x) for x in self.servers() if x.get("host")]
            try:
                urls += [u for _n, u in kde_network_places()]
            except Exception:  # noqa: BLE001
                pass
            net += kiofuse_roots(urls)
        out = []
        for r in local + net:
            r = r.rstrip("/") or "/"
            if r in out:
                continue
            if r != "/" and any(r.startswith(o.rstrip("/") + "/") for o in out if o != "/"):
                continue                           # liegt schon in einer anderen Wurzel
            out.append(r)
        return out

    def _start_deep_search(self):
        text = self.search.text().strip()
        if not text:
            return
        if self.current == THIS_PC:
            roots = self.search_roots()
        elif os.path.isdir(self.current):
            roots = [self.current]
        else:
            return
        if self.search_origin is None:
            self.search_origin = self.views.currentWidget()
        self.results.start("search", roots, text)
        self.views.setCurrentWidget(self.results)
        self.apply_folder_view("search:")
        self._update_zoom_visibility()
        self.update_status()

    def saved_searches(self):
        try:
            data = json.loads(self.cfg["savedSearches"] or "[]")
            return [x for x in data if isinstance(x, dict) and x.get("name")]
        except ValueError:
            return []

    def save_search(self):
        from PySide6.QtWidgets import QInputDialog
        text = self.search.text().strip()
        if not text:
            return
        name, ok = QInputDialog.getText(self, "Suche speichern", "Name in der Navigation:",
                                        text=f"„{text}“ in {title_for(self.current)}")
        if not ok or not name.strip():
            return
        items = [x for x in self.saved_searches() if x["name"] != name.strip()]
        items.append(dict(name=name.strip(), root=self.current, text=text, filters=dict(self.search_filters)))
        self.cfg["savedSearches"] = json.dumps(items, ensure_ascii=False)
        self.fill_sidebar()
        self.status.setText(f"Suche „{name.strip()}“ gespeichert")

    def run_saved_search(self, entry):
        root = entry.get("root") or HOME
        if root != THIS_PC and not os.path.isdir(root):
            neo_warning(self, APP_NAME, f"Der Ordner „{root}“ ist nicht (mehr) vorhanden.")
            return
        if self.current != root:
            self.navigate(root)
        self.search_filters = dict(entry.get("filters") or {})
        self.search.setText(entry.get("text") or "*")
        self.search_timer.stop()
        self._start_deep_search()

    def remove_saved_search(self, name):
        self.cfg["savedSearches"] = json.dumps([x for x in self.saved_searches() if x["name"] != name], ensure_ascii=False)
        self.fill_sidebar()

    def _end_deep_search(self):
        self.results.clear()
        if self.search_origin is not None:
            self.views.setCurrentWidget(self.search_origin)
            self.search_origin = None
            if self.current not in VIRTUAL and self.current != THIS_PC:
                self.apply_folder_view(self.current)
            self._update_zoom_visibility()

    def gallery_roots(self):
        loc = QStandardPaths.writableLocation
        roots = [loc(QStandardPaths.PicturesLocation)]
        roots += [p for p in self.cfg["galleryFolders"].split("|") if p.strip()]
        out = []
        for r in roots:
            r = os.path.expanduser(r.strip())
            if r and r != HOME and os.path.isdir(r) and r not in out:
                out.append(r)
        return out

    def results_menu(self, view, pos):
        idx = view.indexAt(pos)
        if idx.isValid() and not view.selectionModel().isSelected(idx):
            view.selectionModel().select(idx, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        sel = self.results.selected_paths()
        m = QMenu(self)
        m.setObjectName("ctx")
        if self.current == TRASH:
            if sel:
                m.addAction(theme_icon("edit-undo", "view-refresh"), "Wiederherstellen", lambda: self.restore_trash(sel))
                m.addSeparator()
                m.addAction(theme_icon("edit-cut"), "Ausschneiden", self.cut)
                m.addAction(theme_icon("edit-delete"), "Endgültig löschen", lambda: self.delete_permanently(sel))
                m.addSeparator()
                m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.properties(sel))
            else:
                a = m.addAction(theme_icon("trash-empty"), "Papierkorb leeren", self.empty_trash)
                a.setEnabled(self.results.count() > 0)
                m.addAction(theme_icon("edit-undo", "view-refresh"), "Alle Elemente wiederherstellen",
                            lambda: self.restore_trash(list(self.results.items)))
                m.addSeparator()
                m.addAction(theme_icon("view-refresh"), "Aktualisieren", self.refresh)
            show_menu_shortcuts(m, self.cfg["menuShortcuts"])
            m.exec(view.viewport().mapToGlobal(pos))
            return
        if sel:
            first = sel[0]
            m.addAction(theme_icon("document-open"), "Öffnen", lambda: [self.open_path(p) for p in sel[:20]])
            if len(sel) == 1 and not os.path.isdir(first):
                m.addAction(theme_icon("document-open"), "Öffnen mit …", lambda: self.open_with(first))
            m.addAction(theme_icon("folder-open"), "Dateipfad öffnen", lambda: self.reveal_file(first))
            m.addSeparator()
            m.addAction(theme_icon("edit-cut"), "Ausschneiden", self.cut)
            m.addAction(theme_icon("edit-copy"), "Kopieren", self.copy)
            m.addAction(theme_icon("edit-copy-path", "edit-copy"), "Als Pfad kopieren",
                        lambda: QGuiApplication.clipboard().setText("\n".join(sel)))
            m.addSeparator()
            m.addAction(theme_icon("edit-delete"), "Löschen", lambda: (self.trash(sel), QTimer.singleShot(400, self.results.prune)))
            if self.current == RECENT:
                m.addAction(theme_icon("list-remove", "edit-clear-history"), "Aus Liste entfernen",
                            lambda: self.remove_from_recent(sel))
            m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.properties(sel))
        else:
            m.addAction(theme_icon("view-refresh"), "Aktualisieren", self.refresh)
            if self.current == RECENT:
                m.addAction(theme_icon("edit-clear-history", "edit-clear"), "Liste leeren …", self.clear_recent)
            if self.current == GALLERY:
                m.addAction(theme_icon("folder-add", "list-add"), "Ordner zum Katalog hinzufügen …", self.add_gallery_folder)
        show_menu_shortcuts(m, self.cfg["menuShortcuts"])
        m.exec(view.viewport().mapToGlobal(pos))

    def add_gallery_folder(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Ordner zum Katalog hinzufügen", HOME)
        if d:
            have = [p for p in self.cfg["galleryFolders"].split("|") if p]
            if d not in have:
                self.cfg["galleryFolders"] = "|".join(have + [d])
            self.navigate(GALLERY, add=False)

    def new_window(self, path):
        """Neues Fenster im laufenden Programm – kein zweiter Programmstart (das dauerte spürbar)."""
        if not self.cfg["windowInProcess"]:
            run_detached([sys.executable, os.path.abspath(__file__), path])
            return
        QApplication.setOverrideCursor(Qt.BusyCursor)
        try:
            w = open_window(path)
            w.secondary = True                   # merkt sich beim Schließen keine Tabs/Fenstergröße
            w.setAttribute(Qt.WA_DeleteOnClose)
            if not self.isMaximized():
                w.resize(self.size())
                w.move(self.pos() + QPoint(36, 36))
        finally:
            QApplication.restoreOverrideCursor()

    # ── Netzwerk ──
    def connect_network(self, url, new_tab=False, stage=0, login=None):
        """stage 0: ohne Zugangsdaten · 1: aus KWallet · 2: aus dem Anmeldefenster"""
        url = url.strip()
        self.status.setText(f"Verbinde mit {hide_password(url.split('://', 1)[-1])} …")
        QApplication.setOverrideCursor(Qt.BusyCursor)
        target = url_with_login(url, *login[:2]) if login else url
        job = NetMount(target, self)
        job.done.connect(lambda _u, p, e, u=url, nt=new_tab, st=stage, lg=login: self._network_ready(u, p, e, nt, st, lg))
        job.finished.connect(lambda: self.mounts.remove(job) if job in self.mounts else None)
        self.mounts.append(job)
        job.start()

    def _network_ready(self, url, path, error, new_tab, stage, login):
        QApplication.restoreOverrideCursor()
        if not error and path:
            if stage == 2 and login and login[2]:
                wallet_write(url, login[0], login[1])
            if new_tab:
                self.add_tab(path)
            else:
                self.navigate(path)
            return
        auth = any(a.lower() in (error or "").lower() for a in AUTH_ERRORS)
        if auth and stage == 0:
            saved = wallet_read(url)
            if saved:
                self.connect_network(url, new_tab, 1, (saved[0], saved[1], False))
                return
        if auth and stage < 3:
            dlg = LoginDialog(self, url, login[0] if login else "")
            if stage == 2:
                dlg.setWindowTitle("Anmeldung fehlgeschlagen – bitte erneut versuchen")
            if dlg.exec() == QDialog.Accepted and dlg.user.text().strip():
                self.connect_network(url, new_tab, 2,
                                     (dlg.user.text().strip(), dlg.password.text(), dlg.remember.isChecked()))
                return
            self.update_status()
            return
        self.update_status()
        neo_warning(self, APP_NAME, f"Verbindung zu „{hide_password(url)}“ fehlgeschlagen.\n\n"
                                            f"{hide_password((error or '').replace(url_with_login(url, *login[:2]) if login else url, url))}")

    # ── Laufwerke einhängen / auswerfen (udisksctl, ohne Root – ggf. fragt Polkit) ──
    def _udisks(self, args, done, busy):
        if not shutil.which("udisksctl"):
            neo_warning(self, APP_NAME, "udisksctl wurde nicht gefunden (Paket udisks2).")
            return
        self.status.setText(busy)
        QApplication.setOverrideCursor(Qt.BusyCursor)
        job = Runner(["env", "LC_ALL=C", "udisksctl", *args], self, 120)   # englische Meldungen → sicher auswertbar
        self.mounts.append(job)

        def fin(rc, out, err, job=job):
            QApplication.restoreOverrideCursor()
            if job in self.mounts:
                self.mounts.remove(job)
            done(rc, out, err)
        job.done.connect(fin)
        job.start()

    def mount_device(self, dev, new_tab=False, expand=False):
        """Partition einhängen; new_tab None = nur einhängen, sonst öffnen (im Tab oder hier).
        expand: danach in der Navigation aufgeklappt zeigen."""
        def done(rc, out, err):
            path = udisks_mountpoint(out)
            if not path and (rc == 0 or "alreadymounted" in (err or "").lower().replace(" ", "")):
                path = device_mountpoint(dev)
            if rc != 0 and not path:
                self.update_status()
                neo_warning(self, APP_NAME, f"„{dev}“ ließ sich nicht einhängen.\n\n{(err or out).strip()}")
                return
            self.status.setText(f"Eingehängt: {path or dev}")
            if expand and path:
                self._expand_after_mount = path
            self.refresh_drives()
            if path and new_tab is not None and os.path.isdir(path):
                (self.add_tab if new_tab else self.navigate)(path)
        self._udisks(["mount", "-b", dev], done, f"{dev} wird eingehängt …")

    def eject_device(self, dev, root=""):
        """Aushängen; USB-Geräte danach ausschalten, Abbilder (loop) wieder lösen."""
        if self.current and root and (self.current == root or self.current.startswith(root.rstrip("/") + "/")):
            self.navigate(THIS_PC)

        def unmounted(rc, out, err):
            if rc != 0:
                self.update_status()
                neo_warning(self, APP_NAME, f"Auswerfen nicht möglich – wird das Laufwerk noch benutzt?\n\n"
                                                    f"{(err or out).strip()}")
                return
            if dev.startswith("/dev/loop"):
                self._udisks(["loop-delete", "-b", dev], lambda *_: self._ejected(dev), "Abbild wird gelöst …")
                return
            parent = disk_of(dev)
            if parent and is_hotplug(parent):
                self._udisks(["power-off", "-b", parent], lambda *_: self._ejected(dev), "Gerät wird ausgeschaltet …")
                return
            self._ejected(dev)
        self._udisks(["unmount", "-b", dev], unmounted, f"{dev} wird ausgehängt …")

    def _ejected(self, dev):
        self.status.setText(f"{dev} kann jetzt entfernt werden")
        self.refresh_drives()

    def mount_image(self, path):
        """ISO/IMG als Laufwerk bereitstellen (udisksctl loop-setup), danach öffnen."""
        def setup(rc, out, err):
            m = re.search(r"(/dev/loop\d+)", out or "")
            if rc != 0 or not m:
                self.update_status()
                neo_warning(self, APP_NAME, f"Abbild konnte nicht bereitgestellt werden.\n\n{(err or out).strip()}")
                return
            loop = m.group(1)
            # udisks hängt manche Abbilder selbst ein – kurz warten, dann einhängen (oder vorhandenen Ort nehmen)
            QTimer.singleShot(700, lambda: self.mount_device(loop, True))
        self._udisks(["loop-setup", "-r", "-f", path], setup, f"„{os.path.basename(path)}“ wird bereitgestellt …")

    def _move_drive(self, roots, i, j):
        if not (0 <= i < len(roots)) or i == j:
            return
        roots = list(roots)
        known = [x for x in self.cfg.list("driveOrder") if x not in roots]   # gerade nicht eingehängte behalten
        roots.insert(j, roots.pop(i))
        self.cfg["driveOrder"] = roots + known
        self.cfg["driveSort"] = "custom"
        for w in explorers():
            w.fill_sidebar()
            if w.current == THIS_PC:
                w.drives.fill()

    def refresh_drives(self):
        QTimer.singleShot(300, lambda: (self.fill_sidebar(), self.drives.fill() if self.current == THIS_PC else None))

    def _drives_changed(self):
        """Laufwerk eingesteckt/abgezogen/ein- oder ausgehängt (DriveWatcher) – Ansichten nachziehen."""
        try:
            if not self.isVisible():
                self._drives_dirty = True
                return
            cur = self.current
            if (cur and cur not in VIRTUAL and cur != THIS_PC and cur.startswith("/")
                    and not os.path.isdir(cur)):
                # Laufwerk ist weg, während man darin war → zurück zu „Dieser PC“ (wie Windows)
                self.navigate(THIS_PC)
            self.fill_sidebar()
            if self.current == THIS_PC:
                self.drives.fill(self.search.text() if hasattr(self, "search") else "")
            self.update_status()
        except RuntimeError:
            pass

    def show_drive_toast(self, name, path, dev, error=""):
        old = getattr(self, "_toast", None)
        try:
            if old is not None:
                old.close()
        except RuntimeError:
            pass
        if path:
            btns = [("Öffnen", lambda: self.navigate(path)), ("Neuer Tab", lambda: self.add_tab(path))]
            sub = f"Eingehängt unter {path}"
        elif error:
            btns = [("Einhängen", lambda: self.mount_device(dev, False))]
            sub = f"Konnte nicht automatisch eingehängt werden: {error.splitlines()[-1][:80]}"
        else:
            btns = [("Einhängen und öffnen", lambda: self.mount_device(dev, False))]
            sub = "Nicht eingehängt"
        self._toast = DriveToast(self, f"„{name}“ eingesteckt", sub, btns)

    # ── Server (wie FileZilla-Servermanager) ──
    def servers(self):
        try:
            data = json.loads(self.cfg["servers"] or "[]")
            return [x for x in data if isinstance(x, dict)]
        except ValueError:
            return []

    def connect_server(self, srv, new_tab=False):
        url = server_url(srv)
        if srv.get("user") and srv.get("auth", "password") == "password":
            saved = wallet_read(url)
            if saved:
                self.connect_network(url, new_tab, 1, (saved[0], saved[1], False))
                return
        self.connect_network(url, new_tab)

    def show_servers(self, select=None):
        dlg = ServerManager(self, select)
        dlg.exec()
        self.fill_sidebar()

    def auto_update_check(self):
        """Höchstens einmal am Tag still prüfen; Fund erscheint unter Mehr ▸ „Update verfügbar“."""
        app = QApplication.instance()
        info = getattr(app, "_update_info", None)
        if info:
            self._mark_update(info)
            return
        if not self.cfg["updateAuto"] or getattr(app, "_update_checking", False):
            return
        if time.time() - int(self.cfg["updateLast"] or 0) < 20 * 3600:
            return
        app._update_checking = True
        job = UpdateCheck(self.cfg["updateChannel"], self)
        self._update_job = job

        def got(info):
            app._update_checking = False
            self.cfg["updateLast"] = int(time.time())
            app._update_info = info
            for w in explorers():
                w._mark_update(info)
        job.result.connect(got)
        job.failed.connect(lambda _e: setattr(app, "_update_checking", False))
        job.start()

    def _mark_update(self, info):
        t = info.get("target") if info else None
        new = bool(t) and version_tuple(t) > version_tuple(VERSION)
        if hasattr(self, "update_action"):
            self.update_action.setVisible(new)
            if new:
                self.update_action.setText(f"Update verfügbar: {t}")
        if new:
            self.status.setText(f"Neo Explorer {t} ist verfügbar – Mehr ▸ Update verfügbar")

    def autoconnect_servers(self):
        """Server mit „Beim Start verbinden“ still im Hintergrund einhängen (einmal je Programmstart)."""
        app = QApplication.instance()
        if getattr(app, "_servers_connected", False):
            return
        app._servers_connected = True
        for srv in self.servers():
            if srv.get("autoconnect"):
                url = server_url(srv)
                saved = wallet_read(url) if srv.get("user") else None
                job = NetMount(url_with_login(url, *saved) if saved else url, self)
                job.finished.connect(lambda j=job: self.mounts.remove(j) if j in self.mounts else None)
                self.mounts.append(job)
                job.start()

    def add_network_place(self):
        dlg = NetDialog(self)
        if dlg.exec() != QDialog.Accepted:
            return
        name, url = dlg.values()
        if "://" not in url:
            neo_warning(self, APP_NAME, "Bitte eine Adresse wie smb://server/freigabe eingeben.")
            return
        self.cfg["networkPlaces"] = self.cfg.list("networkPlaces") + [f"{name}\t{url}"]
        self.fill_sidebar()
        self.connect_network(url)

    def remove_network_place(self, url):
        self.cfg["networkPlaces"] = [e for e in self.cfg.list("networkPlaces") if e.split("\t", 1)[-1] != url]
        self.fill_sidebar()

    # ── Ansicht ──
    def _update_thumbnail_flag(self):
        on = (self.cfg["thumbnails"] and self.view_mode not in ("details", "small", "list") and self.current != THIS_PC
              and (self.cfg["netThumbnails"] or not is_network(self.current)))
        if on != self.proxy.thumbnails:
            self.proxy.thumbnails = on
            self.proxy.invalidate()

    ICON_PRESETS = {"xl": 192, "large": 112, "medium": 72}
    SPECIAL_VIEWS = ("gallery", "columns", "timeline")
    ALL_MODES = ("small", "list", "details", "custom", "tiles", "content", "xl", "large", "medium") + SPECIAL_VIEWS
    DETAILS_ZOOM = [(None, None), (24, 34), (32, 44), (48, 60)]      # (Symbolgröße, Zeilenhöhe) je Stufe

    # ── Ansicht je Ordner (wie im Windows-Explorer) ──
    def _folder_key(self, path):
        return "folderview/" + hashlib.md5(path.encode()).hexdigest()

    def _state_key(self, path):
        return "folderview2/" + hashlib.md5(path.encode()).hexdigest()

    def folder_state(self, path):
        """Gemerkter Zustand eines Ordners (Ansicht, Größe, Detail-Zoom, Sortierung, Gruppen, Spalten …) – sonst None."""
        if not self.cfg["folderViews"] or path == THIS_PC or not path:
            return None
        raw = self.cfg.s.value(self._state_key(path), "")
        if raw:
            try:
                st = json.loads(str(raw))
                if isinstance(st, dict) and st.get("mode"):
                    return st
            except ValueError:
                pass
        v = self.cfg.s.value(self._folder_key(path), "")          # alter Eintrag (bis 1.3.0): "Modus|Größe"
        try:
            mode, size = str(v).split("|")
            return {"mode": mode, "size": int(size)}
        except ValueError:
            return None

    def folder_view(self, path):
        st = self.folder_state(path)
        return (st["mode"], int(st.get("size") or self.cfg["iconSize"])) if st else None

    def _state_path(self):
        """Unter welchem Schlüssel die aktuelle Ansicht gemerkt wird (Ordner, virtueller Ort oder Suche)."""
        if self.views.currentWidget() is getattr(self, "results", None) and self.current not in VIRTUAL:
            return "search:"
        return self.current

    def _results_shown(self):
        return getattr(self, "results", None) is not None and self.views.currentWidget() is self.results

    def current_state(self):
        hdr = self.details.header()
        st = {"mode": self.view_mode, "size": int(self.icon_size), "dz": int(getattr(self, "details_zoom", 0)),
              "group": self.proxy.group, "sort": [int(hdr.sortIndicatorSection()),
                                                  0 if hdr.sortIndicatorOrder() == Qt.AscendingOrder else 1],
              "header": bytes(hdr.saveState().toBase64()).decode(), "nc": N_COLS}
        kind = getattr(self, "_folder_kind", None)
        if kind:
            st["kind"] = kind
        return st

    def save_folder_state(self, *_):
        """Aktuelle Ansicht merken – für den Ordner (Option „je Ordner“) oder als Standard für alle."""
        if getattr(self, "_restoring", False) or not getattr(self, "current", None) or self.current == THIS_PC:
            return
        key_path = self._state_path()
        if self.cfg["folderViews"] or key_path == "search:" or key_path in VIRTUAL:
            st = self.current_state()
            if self._results_shown():
                st = {"mode": self.view_mode, "size": int(self.icon_size)}
            self.cfg.s.setValue(self._state_key(key_path), json.dumps(st))
        else:
            self.cfg["viewMode"] = self.view_mode
            self.cfg["iconSize"] = int(self.icon_size)
            self.cfg["detailsZoomLevel"] = int(getattr(self, "details_zoom", 0))
            self.cfg["groupBy"] = self.proxy.group
            self._global_header = self.details.header().saveState()

    def _header_changed(self, *_):
        if not getattr(self, "_restoring", False):
            self._header_timer.start()

    # Ordnertypen wie bei Windows („Ordner optimieren für …“)
    FOLDER_KINDS = [("general", "Allgemeine Elemente"), ("documents", "Dokumente"), ("pictures", "Bilder"),
                    ("music", "Musik"), ("videos", "Videos")]
    KIND_TEMPLATES = {
        "general": {"mode": "details"},
        "documents": {"mode": "details"},
        "pictures": {"mode": "large", "size": 112},
        "videos": {"mode": "large", "size": 112},
        "music": {"mode": "details", "cols": [COL_ARTIST, COL_ALBUM, COL_TRACK, COL_LENGTH]},
    }

    def folder_kind(self, path):
        """Ordnertyp erkennen: persönliche Ordner direkt, sonst am Inhalt (Stichprobe)."""
        loc = QStandardPaths.writableLocation
        fixed = {loc(QStandardPaths.PicturesLocation): "pictures", loc(QStandardPaths.MoviesLocation): "videos",
                 loc(QStandardPaths.MusicLocation): "music", loc(QStandardPaths.DocumentsLocation): "documents"}
        if path in fixed:
            return fixed[path]
        if is_network(path):
            return "general"
        counts = {"pictures": 0, "videos": 0, "music": 0}
        n = 0
        try:
            with os.scandir(path) as it:
                for e in it:
                    if n >= 300:
                        break
                    if e.name.startswith(".") or e.is_dir(follow_symlinks=False):
                        continue
                    n += 1
                    ext = e.name.rsplit(".", 1)[-1].lower() if "." in e.name else ""
                    if ext in IMAGE_SUFFIXES:
                        counts["pictures"] += 1
                    elif ext in VIDEO_SUFFIXES:
                        counts["videos"] += 1
                    elif ext in MEDIA_SUFFIXES:
                        counts["music"] += 1
        except OSError:
            return "general"
        if n >= 3:
            kind, c = max(counts.items(), key=lambda kv: kv[1])
            if c >= n * 0.6:
                return kind
        return "general"

    def template_state(self, path, kind=None):
        if not self.cfg["folderTemplates"] and kind is None:
            return None
        kind = kind or self.folder_kind(path)
        if kind == "general":
            return None
        st = dict(self.KIND_TEMPLATES[kind])
        st["kind"] = kind
        return st

    def set_folder_kind(self, kind):
        """„Ordner optimieren für“: Vorlage anwenden und für diesen Ordner merken."""
        if self.current == THIS_PC or self.current in VIRTUAL:
            return
        st = self.template_state(self.current, kind) or {"mode": self.cfg["viewMode"], "kind": "general"}
        st["kind"] = kind
        self._apply_state(st)
        self._folder_kind = kind
        self.save_folder_state()

    def apply_to_subfolders(self):
        """Ansicht dieses Ordners auf alle Unterordner übertragen (wie Windows)."""
        if self.current == THIS_PC or self.current in VIRTUAL or not os.path.isdir(self.current):
            return
        st = json.dumps(self.current_state())
        QApplication.setOverrideCursor(Qt.BusyCursor)
        n = 0
        try:
            for root, dirs, _files in os.walk(self.current):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for d in dirs:
                    self.cfg.s.setValue(self._state_key(os.path.join(root, d)), st)
                    n += 1
                if n >= 5000:
                    break
        finally:
            QApplication.restoreOverrideCursor()
        self.status.setText(f"Ansicht auf {n} Unterordner übertragen")

    def reset_folder_view(self):
        p = self._state_path()
        self.cfg.s.remove(self._state_key(p))
        self.cfg.s.remove(self._folder_key(p))
        self._folder_kind = None
        self.apply_folder_view(self.current)

    def _apply_state(self, st):
        """Zustand anwenden, ohne ihn gleich wieder zu speichern."""
        self._restoring = True
        try:
            hdr = self.details.header()
            if st.get("header"):
                try:
                    hdr.restoreState(QByteArray.fromBase64(st["header"].encode()))
                except Exception:  # noqa: BLE001
                    pass
                # gespeichert vor 1.3.44 (8 Spalten): die neuen Spalten wären sonst alle sichtbar
                for c in range(int(st.get("nc", OLD_N_COLS)), N_COLS):
                    if not st.get("cols") or c not in st["cols"]:
                        hdr.setSectionHidden(c, True)
                        hdr.resizeSection(c, 130)
            elif getattr(self, "_global_header", None) is not None:
                hdr.restoreState(self._global_header)
            if st.get("cols"):
                for c in EXTRA_COLS:
                    hdr.setSectionHidden(c, c not in st["cols"])
            if st.get("sort"):
                col, order = st["sort"]
                self.details.sortByColumn(int(col), Qt.DescendingOrder if order else Qt.AscendingOrder)
            group = st.get("group", self.cfg["groupBy"])
            self._set_group(group if group in dict(GROUPS) else "none", save=False)
            self.details_zoom = int(st.get("dz", self.cfg["detailsZoomLevel"] if not self.cfg["folderViews"] else 0))
            self.set_view_mode(st.get("mode", "details"), save=False, size=st.get("size"))
        finally:
            self._restoring = False

    def apply_folder_view(self, path):
        st = self.folder_state(path)
        self._folder_kind = st.get("kind") if st else None
        if not st and self.current not in VIRTUAL and path != "search:":
            st = self.template_state(path)
            self._folder_kind = st.get("kind") if st else None
        if not st:
            st = {"mode": self.cfg["viewMode"], "size": self.cfg["iconSize"], "group": self.cfg["groupBy"],
                  "dz": self.cfg["detailsZoomLevel"]}
            if path == GALLERY:
                st = {"mode": "large", "size": 160}
            elif path in VIRTUAL or path == "search:":
                st = {"mode": "details"}
        self._apply_state(st)

    def view_for_all_folders(self):
        """Aktuelle Ansicht als Standard für alle Ordner übernehmen und die einzeln gemerkten löschen."""
        self.cfg["viewMode"] = self.view_mode if self.view_mode not in self.SPECIAL_VIEWS else "details"
        self.cfg["iconSize"] = int(self.icon_size)
        self.cfg["detailsZoomLevel"] = int(getattr(self, "details_zoom", 0))
        self.cfg["groupBy"] = self.proxy.group
        self._global_header = self.details.header().saveState()
        self.cfg.s.remove("folderview")
        self.cfg.s.remove("folderview2")
        self.update_status()

    def reset_all_folder_views(self):
        self.cfg.s.remove("folderview")
        self.cfg.s.remove("folderview2")
        if getattr(self, "current", None) and self.current != THIS_PC:
            self.apply_folder_view(self._state_path() if self._results_shown() else self.current)
        self.update_status()

    def _set_group(self, key, save=True):
        self.proxy.group = key
        self.details.setUniformRowHeights(key == "none")
        for k, a in getattr(self, "group_actions", {}).items():
            a.setChecked(k == key)
        self.proxy.invalidate()
        if save:
            self.save_folder_state()

    def set_group(self, key):
        self._set_group(key)

    def _apply_details_zoom(self):
        lvl = max(0, min(3, int(getattr(self, "details_zoom", 0))))
        icon, rowh = self.DETAILS_ZOOM[lvl]
        row = self.colors.get("row", 28)
        if icon is None:
            icon = 18 if row < 26 else 20 if row < 32 else 24
        self.details.setIconSize(QSize(icon, icon))
        base = (STYLE % self.pane_colors) if getattr(self, "lists_light", False) else ""
        extra = f"QTreeView#details::item {{ height: {rowh}px; }}" if rowh else ""
        want = base + extra
        if self.details.styleSheet() != want:
            self.details.setStyleSheet(want)

    def set_view_mode(self, mode, save=True, size=None):
        presets = self.ICON_PRESETS
        if mode not in self.ALL_MODES:
            mode = "details"
        if mode in self.SPECIAL_VIEWS and not self.cfg["view" + mode.capitalize()]:
            mode = "details"
        results = self._results_shown()
        if results and mode in self.SPECIAL_VIEWS:
            mode = "large"                      # Suchergebnisse: Galerie usw. noch nicht – große Symbole
        if mode in self.SPECIAL_VIEWS and (self.current == THIS_PC or self.current in VIRTUAL):
            mode = "details"
        self.view_mode = mode
        if mode in presets:
            self.icon_size = presets[mode]
        elif mode == "custom":
            self.icon_size = max(48, min(256, size if size else self.cfg["iconSize"]))
        on_pc = self.current == THIS_PC
        self.proxy.folder_preview = False
        if results:
            self.results.set_mode(mode, self.icon_size)
        elif mode == "details":
            self._apply_details_zoom()
            if not on_pc:
                self.views.setCurrentWidget(self.details)
        elif mode in self.SPECIAL_VIEWS:
            if not on_pc:
                w = self.special_view(mode)
                self.views.setCurrentWidget(w)
                w.load(self)
        else:
            row = self.colors.get("row", 28)
            if mode in ("small", "list"):
                # Kleine Symbole: Zeile für Zeile; Liste: Spalte für Spalte
                self.icons.setViewMode(QListView.ListMode)
                self.icons.setFlow(QListView.LeftToRight if mode == "small" else QListView.TopToBottom)
                self.icons.setWrapping(True)
                self.icons.setGridSize(QSize(240 if mode == "small" else 260, row + 2))
                self.icons.setIconSize(QSize(20, 20))
            elif mode == "tiles":
                self.icons.setViewMode(QListView.ListMode)
                self.icons.setFlow(QListView.LeftToRight)
                self.icons.setWrapping(True)
                self.icons.setIconSize(QSize(48, 48))
                self.icons.setGridSize(QSize(300, 72))
            elif mode == "content":
                self.icons.setViewMode(QListView.ListMode)
                self.icons.setFlow(QListView.TopToBottom)
                self.icons.setWrapping(False)
                self.icons.setIconSize(QSize(48, 48))
                self.icons.setGridSize(QSize(max(400, self.icons.viewport().width() - 4), 66))
            else:
                s = self.icon_size
                self.icons.setViewMode(QListView.IconMode)
                self.icons.setFlow(QListView.LeftToRight)
                self.icons.setWrapping(True)
                share = folder_video_share(self.current) if os.path.isdir(self.current) else 0.0
                isz, grid = icon_grid(self.cfg, s, share, self.icons.fontMetrics())
                self.icons.setIconSize(isz)
                self.icons.setGridSize(grid)
                self.proxy.tile_aspect = isz.height() / max(1, isz.width())
                self.proxy.image_fit = self.cfg["imageFit"]
                self.proxy.tile_px = isz.width()
                self.proxy.folder_preview = self.cfg["folderPreview"] and s >= 64
            if not on_pc:
                self.views.setCurrentWidget(self.icons)
        for k, a in self.view_actions.items():
            a.setChecked(k == mode)
        keep_drops(self.icons)
        QTimer.singleShot(0, lambda: overlay_scrollbars(self))
        self.btn_details.setChecked(mode == "details")
        self.btn_icons.setChecked(mode != "details")
        self._sync_zoom()
        self._update_thumbnail_flag()
        if save:
            self.save_folder_state()
            self.update_status()

    # ── Zoom: ein Regler und Strg+Mausrad durch alle Ansichten ──
    def zoom_stages(self):
        st = [("details", None, d) for d in (range(4) if self.cfg["detailsZoom"] else range(1))]
        st += [("list", None, 0), ("small", None, 0), ("medium", 72, 0), ("custom", 96, 0), ("large", 112, 0),
               ("custom", 144, 0), ("xl", 192, 0), ("custom", 224, 0), ("custom", 256, 0)]
        return st

    def zoom_index(self):
        stages = self.zoom_stages()
        mode = self.view_mode
        if mode == "details":
            dz = int(getattr(self, "details_zoom", 0)) if self.cfg["detailsZoom"] else 0
            return min(dz, 3)
        for i, (m, size, _d) in enumerate(stages):
            if m == mode and m in ("list", "small"):
                return i
        if mode in ("tiles", "content"):
            return next(i for i, s in enumerate(stages) if s[0] == "small")
        best, bd = 0, 10 ** 9
        for i, (m, size, _d) in enumerate(stages):
            if size and abs(size - self.icon_size) < bd:
                best, bd = i, abs(size - self.icon_size)
        return best

    def zoom_label(self, i):
        m, size, d = self.zoom_stages()[i]
        names = {"details": "Details", "list": "Liste", "small": "Kleine Symbole", "medium": "Mittelgroße Symbole",
                 "large": "Große Symbole", "xl": "Extra große Symbole"}
        if m == "details":
            return "Details" + (f" – Stufe {d + 1}" if self.cfg["detailsZoom"] else "")
        return names.get(m, f"Symbole {size} px")

    def apply_zoom_index(self, i):
        stages = self.zoom_stages()
        i = max(0, min(len(stages) - 1, int(i)))
        m, size, d = stages[i]
        if m == "details":
            self.details_zoom = d
        self.set_view_mode(m, size=size)
        if hasattr(self, "zoom"):
            self.zoom.setToolTip(self.zoom_label(i) + "  (auch Strg + Mausrad)")

    def _sync_zoom(self):
        if not hasattr(self, "zoom"):
            return
        n = len(self.zoom_stages())
        self.zoom.blockSignals(True)
        self.zoom.setRange(0, n - 1)
        self.zoom.setSingleStep(1)
        self.zoom.setPageStep(1)
        self.zoom.setValue(self.zoom_index())
        self.zoom.setToolTip(self.zoom_label(self.zoom_index()) + "  (auch Strg + Mausrad)")
        self.zoom.blockSignals(False)
        self._update_zoom_visibility()

    def _update_zoom_visibility(self):
        if hasattr(self, "zoom"):
            self.zoom.setVisible(self.current != THIS_PC and self.view_mode not in self.SPECIAL_VIEWS)

    def set_icon_size(self, size):
        """Für den Regler: Wert ist jetzt die Stufe in der Zoom-Kette."""
        self.apply_zoom_index(size)

    def zoom_step(self, up):
        """Strg + Mausrad wie im Windows-Explorer: Details (größer) → Liste → Symbole immer größer (und zurück)."""
        if self.view_mode in self.SPECIAL_VIEWS:
            w = self._special.get(self.view_mode)
            if w is not None and hasattr(w, "zoom"):
                w.zoom(up)
            return
        i = self.zoom_index()
        if self.view_mode in ("tiles", "content"):
            i = i if up else i
        self.apply_zoom_index(i + (1 if up else -1))

    def sort_by(self, col=None, order=None):
        hdr = self.details.header()
        col = hdr.sortIndicatorSection() if col is None else col
        order = hdr.sortIndicatorOrder() if order is None else order
        self.details.sortByColumn(col, order)

    def _sort_changed(self, col, order):
        for c, a in self.sort_actions.items():
            a.setChecked(c == col)
        self.act_asc.setChecked(order == Qt.AscendingOrder)
        self.act_desc.setChecked(order == Qt.DescendingOrder)
        self.settings.setValue("sortColumn", int(col))
        self.settings.setValue("sortOrder", 0 if order == Qt.AscendingOrder else 1)
        if hasattr(self, "_header_timer"):
            self.save_folder_state()

    # ── Auswahl ──
    def selected_paths(self):
        if self.view() is getattr(self, "results", None):
            return self.results.selected_paths()
        if self.current == THIS_PC or self.view() is getattr(self, "drives", None):
            return []
        own = getattr(self.views.currentWidget(), "selected_paths", None)
        if own is not None:
            return own()
        sm = self.view().selectionModel()
        rows = sm.selectedRows(0) if self.view() is self.details else sm.selectedIndexes()
        seen, out = set(), []
        for idx in rows:
            p = self.fs.filePath(self.proxy.mapToSource(idx))
            if p not in seen:
                seen.add(p)
                out.append(p)
        return out

    def select_all(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            (self.search if self.search.hasFocus() else self.crumb.edit).selectAll()
            return
        if self.current != THIS_PC:
            self.view().selectAll()

    def select_none(self):
        if self.current != THIS_PC:
            self.view().clearSelection()

    def invert_selection(self):
        if self.current == THIS_PC:
            return
        v = self.view()
        if v.model() is not self.proxy:
            return
        root = v.rootIndex()
        sm = v.selectionModel()
        flags = QItemSelectionModel.SelectionFlag.Toggle | QItemSelectionModel.SelectionFlag.Rows
        for r in range(self.proxy.rowCount(root)):
            sm.select(self.proxy.index(r, 0, root), flags)

    def update_status(self, *_):
        if self.view() is getattr(self, "results", None):
            if self.results.model.rowCount() < 3000:
                self.results.prune()
            count = self.results.count()
            text = f"{count} Element" + ("" if count == 1 else "e")
            if self.results.job is not None:
                text += "   · wird gesucht …"
            sel = self.results.selected_paths()
            if sel:
                text += f"     {len(sel)} Element{'' if len(sel) == 1 else 'e'} ausgewählt"
            self.status.setText(text)
            return
        if self.current == THIS_PC:
            n = sum(lst.count() for _h, lst in self.drives.lists.values())
            self.status.setText(f"{n} Laufwerk" + ("" if n == 1 else "e"))
            return
        root = self.details.rootIndex()
        count = self.proxy.rowCount(root)
        text = f"{count} Element" + ("" if count == 1 else "e")
        sel = self.selected_paths()
        if sel:
            size = sum(os.path.getsize(p) for p in sel if os.path.isfile(p))
            text += f"     {len(sel)} Element{'' if len(sel) == 1 else 'e'} ausgewählt"
            if size:
                text += f"   {human_size(size)}"
        self.status.setText(text)

    def update_actions(self, *_):
        sel = bool(self.selected_paths()) if hasattr(self, "details") else False
        writable = self.current != THIS_PC and os.access(self.current, os.W_OK)
        for b in (self.btn_cut, self.btn_copy, self.btn_rename, self.btn_delete):
            b.setEnabled(sel)
        md = QGuiApplication.clipboard().mimeData()
        self.btn_paste.setEnabled(bool(md and md.hasUrls()) and writable)
        if hasattr(self, "act_undo"):
            for act, st, word in ((self.act_undo, getattr(self, "undo_stack", []), "Rückgängig"),
                                  (self.act_redo, getattr(self, "redo_stack", []), "Wiederholen")):
                act.setEnabled(bool(st))
                act.setText(self.undo_label(word, st))

    def selection_changed(self, *_):
        """Auswahl geändert: Statusleiste und Knöpfe gebündelt, Vorschau erst wenn die Maus los ist –
        so bleibt das Aufziehen eines Rahmens flüssig, auch bei offenem Vorschaufenster."""
        if not hasattr(self, "_sel_timer"):
            self._sel_timer = QTimer(self)
            self._sel_timer.setSingleShot(True)
            self._sel_timer.setInterval(60)
            self._sel_timer.timeout.connect(lambda: (self.update_status(), self.update_actions()))
            self._prev_timer = QTimer(self)
            self._prev_timer.setSingleShot(True)
            self._prev_timer.setInterval(160)
            self._prev_timer.timeout.connect(self._preview_when_idle)
        self._sel_timer.start()
        if self.cfg["previewPane"]:
            self._prev_timer.start()

    def _preview_when_idle(self):
        if QApplication.mouseButtons() & Qt.LeftButton:
            self._prev_timer.start()               # noch am Ziehen – später
            return
        self.update_preview()

    def ensure_preview_width(self):
        """Vorschaufenster sichtbar machen: hat es im Splitter keine Breite (z. B. 0 gespeichert), Platz schaffen."""
        if not hasattr(self, "splitter") or not self.preview.isVisible():
            return
        sizes = self.splitter.sizes()
        if len(sizes) == 3 and sizes[2] < 160:
            want = max(240, min(600, self.cfg["previewWidth"]))
            take = min(want, max(0, sizes[1] - 300))
            if take >= 160:
                self.splitter.setSizes([sizes[0], sizes[1] - take, take])

    def update_preview(self, *_):
        if not hasattr(self, "preview") or not self.cfg["previewPane"] or self.current == THIS_PC:
            return
        paths = self.selected_paths()
        icon = None
        if len(paths) == 1:
            icon = (self.results.icons.icon(QFileInfo(paths[0])) if self.view() is self.results
                    else self.fs.fileIcon(self.fs.index(paths[0])))
        self.preview.show_paths(paths, icon)

    # ── Öffnen ──
    def activate(self, idx):
        self.open_path(self.fs.filePath(self.proxy.mapToSource(idx)))

    def open_path(self, path):
        if os.path.isdir(path):
            self.navigate(path)
        else:
            open_file(path)

    def open_selected(self):
        sel = self.selected_paths()
        if len(sel) == 1:
            self.open_path(sel[0])
        else:
            for p in sel:
                if not os.path.isdir(p):
                    open_file(p)

    def open_with(self, path):
        if not run_detached(kio("exec", QUrl.fromLocalFile(path).toString())):
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_terminal(self, path=None):
        path = path if isinstance(path, str) else self.current
        if path == THIS_PC:
            path = HOME
        for cmd in (["konsole", "--workdir", path], ["kgx", "--working-directory", path], ["xterm"]):
            try:
                subprocess.Popen(cmd, cwd=path, start_new_session=True)
                return
            except FileNotFoundError:
                continue

    def properties(self, paths=None):
        paths = paths if isinstance(paths, list) else (self.selected_paths() or [self.current])
        paths = [p for p in paths if p != THIS_PC]
        if not paths:
            return
        if self.cfg["ownProperties"] and all(os.path.lexists(p) for p in paths) and not any(p in VIRTUAL for p in paths):
            self._open_props(paths)
            return
        self._kde_properties(paths)

    def _kde_properties(self, paths):
        if not run_detached(kio("openProperties", *[QUrl.fromLocalFile(p).toString() for p in paths])):
            p = paths[0]
            st = os.stat(p)
            neo_information(self, "Eigenschaften",
                                    f"{p}\n\nGröße: {human_size(st.st_size)}\nGeändert: "
                                    f"{LOCALE.toString(QFileInfo(p).lastModified(), 'dd.MM.yyyy HH:mm')}")

    # ── Zwischenablage ──
    def sidebar_folder(self):
        """Ordner, der in der Navigation markiert ist – nur wenn die Navigation den Fokus hat."""
        if not hasattr(self, "sidebar") or not self.sidebar.hasFocus():
            return None
        it = self.sidebar.currentItem()
        p = it.data(0, Qt.UserRole) if it else None
        if isinstance(p, str) and p not in (THIS_PC, TRASH_FILES) and p not in VIRTUAL and os.path.isdir(p):
            return p
        return None

    def _set_clipboard(self, cut, paths=None):
        sp = self.sidebar_folder()
        paths = paths if isinstance(paths, list) else ([sp] if sp else self.selected_paths())
        if not paths:
            return
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(p) for p in paths])
        if cut:
            md.setData("application/x-kde-cutselection", b"1")
        gnome = ("cut" if cut else "copy") + "\n" + "\n".join(QUrl.fromLocalFile(p).toString() for p in paths)
        md.setData("x-special/gnome-copied-files", gnome.encode())
        QGuiApplication.clipboard().setMimeData(md)
        self.update_actions()

    def copy(self):
        if self.search.hasFocus():
            self.search.copy()
        elif self.crumb.edit.hasFocus():
            self.crumb.edit.copy()
        else:
            self._set_clipboard(False)

    def cut(self):
        if self.search.hasFocus():
            self.search.cut()
        elif self.crumb.edit.hasFocus():
            self.crumb.edit.cut()
        else:
            self._set_clipboard(True)

    def paste(self, target=None):
        if self.search.hasFocus():
            self.search.paste()
            return
        if self.crumb.edit.hasFocus():
            self.crumb.edit.paste()
            return
        if not isinstance(target, str):
            target = self.sidebar_folder()
        md = QGuiApplication.clipboard().mimeData()
        if not md or not md.hasUrls() or (not os.path.isdir(self.current) and not isinstance(target, str)):
            return
        cut = (md.data("application/x-kde-cutselection") == b"1"
               or bytes(md.data("x-special/gnome-copied-files")).startswith(b"cut"))
        sources = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and os.path.lexists(u.toLocalFile())]
        if self.transfer(sources, target if isinstance(target, str) else self.current, move=cut) and cut:
            QGuiApplication.clipboard().clear()

    def handle_drop(self, mime, target=None):
        """Abgelegte Dateien/Ordner wie im Windows-Explorer verschieben oder kopieren:
        gleiches Laufwerk → verschieben, anderes Laufwerk → kopieren; Umschalt erzwingt
        Verschieben, Strg erzwingt Kopieren."""
        target = target or self.current
        if not target or target == THIS_PC or not os.path.isdir(target):
            return False
        kind = drop_kind(mime)
        if kind == "ark":
            if not ark_extract_to(mime, target):
                neo_warning(self, APP_NAME, "Ark konnte nicht erreicht werden.")
                return False
            self.status.setText("Ark entpackt …")
            QTimer.singleShot(1500, self.refresh_tree)
            return True
        if kind == "portal":
            files = portal_files(mime)
            if files:
                QTimer.singleShot(0, lambda: self.transfer(files, target, False))
                return True
            return False
        if kind == "image":
            img = mime.imageData()
            path = unique_path(target, "Bild.png")
            QTimer.singleShot(0, lambda: (img.save(path, "PNG"), self.push_undo(("new", [path]))))
            return True
        if kind == "text":
            text = mime.text()
            path = unique_path(target, "Text.txt")
            def write(path=path, text=text):
                try:
                    Path(path).write_text(text)
                    self.push_undo(("new", [path]))
                except OSError as e:
                    neo_warning(self, APP_NAME, str(e))
            QTimer.singleShot(0, write)
            return True
        remote = [u for u in mime.urls() if not u.isLocalFile() and not u.isEmpty()]
        if remote and KIOCLIENT:
            # smb://, sftp://, mtp://, http(s):// … → KIO lädt herunter bzw. kopiert
            run_detached(kio("copy", *[u.toString() for u in remote], QUrl.fromLocalFile(target + "/").toString()))
            self.status.setText(f"{len(remote)} Element{'e' if len(remote) != 1 else ''} werden übertragen …")
            QTimer.singleShot(2500, self.refresh_tree)
        sources = [u.toLocalFile() for u in mime.urls() if u.isLocalFile() and os.path.lexists(u.toLocalFile())]
        sources = [p for p in sources if os.path.abspath(os.path.dirname(p.rstrip("/"))) != os.path.abspath(target)
                   or QGuiApplication.keyboardModifiers() & Qt.ControlModifier]
        if not sources:
            return bool(remote)
        mods = QGuiApplication.keyboardModifiers()
        if mods & Qt.AltModifier or (mods & Qt.ControlModifier and mods & Qt.ShiftModifier):
            made = []
            for src in sources:
                link = unique_path(target, os.path.basename(src.rstrip("/")) + " - Verknüpfung")
                try:
                    os.symlink(src, link)
                    made.append(link)
                except OSError as e:
                    neo_warning(self, APP_NAME, f"Verknüpfung konnte nicht erstellt werden:\n{e}")
            if made:
                self.push_undo(("new", made))
            return True
        if mods & Qt.ControlModifier:
            move = False
        elif mods & Qt.ShiftModifier:
            move = True
        else:
            try:
                move = os.stat(sources[0]).st_dev == os.stat(target).st_dev
            except OSError:
                move = False
        # erst nach dem Ablegen starten, damit der Ziehvorgang sauber endet
        QTimer.singleShot(0, lambda: self.transfer(sources, target, move))
        return True

    def transfer(self, sources, target, move):
        if self.engine.busy() and not self.cfg["copyQueue"] and self.cfg["copyDisplay"] != "system":
            neo_information(self, APP_NAME, "Es läuft bereits ein Kopiervorgang.")
            return False
        jobs, decision = [], None
        for src in sources:
            name = os.path.basename(src.rstrip("/"))
            dst = os.path.join(target, name)
            if os.path.abspath(src) == os.path.abspath(dst):
                if move:
                    continue
                p = Path(name)
                dst = unique_path(target, f"{p.stem} - Kopie{p.suffix}" if p.suffix else f"{name} - Kopie")
            elif os.path.isdir(src) and os.path.abspath(target).startswith(os.path.abspath(src) + os.sep):
                neo_warning(self, APP_NAME, f"„{name}“ kann nicht in einen eigenen Unterordner kopiert werden.")
                continue
            elif os.path.lexists(dst):
                choice = decision or self.ask_conflict(name)
                if choice is None:
                    return False
                if isinstance(choice, tuple):
                    choice, decision = choice[0], choice[0]
                if choice == "skip":
                    continue
                if choice == "keep":
                    dst = unique_path(target, name)
            jobs.append((src, dst))
        if not jobs:
            return False
        self.run_jobs(jobs, move)
        return True

    def ask_conflict(self, name):
        d = NeoMessage(self, "question", "Element ersetzen oder überspringen",
                       f"Am Ziel ist bereits ein Element mit dem Namen „{name}“ vorhanden.",
                       [("replace", "Ersetzen"), ("keep", "Beide behalten"), ("skip", "Überspringen"), (None, "Abbrechen")],
                       default="keep", icon="dialog-question", check="Für alle weiteren Konflikte übernehmen")
        d.exec()
        choice = d.choice
        if choice is None:
            return None
        return (choice,) if d.check.isChecked() else choice

    @property
    def copy_window(self):
        if self._copy_window is None:
            self._copy_window = CopyWindow(self, self.engine)
        return self._copy_window

    def run_jobs(self, jobs, move):
        target = os.path.dirname(jobs[0][1])
        if self.cfg["copyDisplay"] == "system" and KIOCLIENT:
            self._run_kio(jobs, move)
            return
        self.engine.kio_direct = self.cfg["kioCopy"]
        if self.cfg["copyParallelAuto"] and self.engine.busy() and self.engine.current:
            # andere Platten als der laufende Auftrag → gleich parallel statt warten
            try:
                d = lambda p: os.stat(p if os.path.isdir(p) else os.path.dirname(p)).st_dev
                cur = self.engine.current
                if not ({d(cur["jobs"][0][0]), d(cur["target"])} & {d(jobs[0][0]), d(target)}):
                    self.start_parallel(self.engine, -1, {"jobs": jobs, "move": move,
                                                          "verify": self.cfg["copyVerify"], "target": target})
                    return
            except OSError:
                pass
        self.engine.add(jobs, move, self.cfg["copyVerify"], target)
        if self.engine.pending():
            self.status.setText(f"In die Warteschlange gestellt ({len(self.engine.pending())} wartend)")
        QTimer.singleShot(350, lambda: self.copy_window.show() if self.engine.busy() else None)

    def _run_kio(self, jobs, move):
        """Über KIO kopieren – der Fortschritt erscheint in der Plasma-Benachrichtigung."""
        verb = "move" if move else "copy"
        groups = {}
        single = []
        for src, dst in jobs:
            if os.path.basename(src.rstrip("/")) == os.path.basename(dst):
                groups.setdefault(os.path.dirname(dst), []).append(src)
            else:
                single.append((src, dst))
        for target, srcs in groups.items():
            run_detached(kio("--noninteractive", verb, *[QUrl.fromLocalFile(p).toString() for p in srcs],
                             QUrl.fromLocalFile(target + "/").toString()))
        for src, dst in single:
            run_detached(kio("--noninteractive", verb, QUrl.fromLocalFile(src).toString(),
                             QUrl.fromLocalFile(dst).toString()))
        self.push_undo(("move" if move else "copy", list(jobs)))
        QTimer.singleShot(1500, self.refresh_tree)

    def _copy_status(self, s):
        # Anzeige unten rechts immer mitführen (vorher blieb sie bei offenem Kopierfenster stehen)
        bt = s["bytes_total"] + s["verify_total"]
        pct = int((s["bytes_done"] + s["verify_done"]) / bt * 100) if bt else 0
        self.copy_badge.setText(f"{'Verschieben' if s['move'] else 'Kopieren'} {pct} %")
        self.copy_badge.setVisible(True)

    def _task_done(self, r):
        failed = bool(r["verify_failed"] or r["errors"])
        if failed:
            self._after_errors = True
        if failed and self.cfg["taskbarProgress"]:
            # Fehler: Symbol bleibt rot stehen, bis die Fehlerliste geschlossen wird
            _TB_ERROR[0] = True
            taskbar_progress(1.0, 0, False, True)
        else:
            _TB_ERROR[0] = False                   # neuer Auftrag ohne Fehler löst ein altes Rot ab
            QTimer.singleShot(300, lambda: None if _TB_ERROR[0] else self._tb_aggregate())
        if r["done"]:
            self.push_undo(("move" if r["move"] else "copy", list(r["done"])))
            dsts = [d for _s, d in r["done"]]
            # neue Dateien sicher anzeigen (auch wo das Dateisystem nichts meldet) und Vorschaubilder neu erzeugen
            for d in dsts[:500]:
                self.fs.index(d)
            self.thumbs.forget(dsts)
            QTimer.singleShot(4500, lambda d=dsts: self.thumbs.forget(d))
            if self.views.currentWidget() is getattr(self, "results", None):
                self.results.prune()
            tl = getattr(self, "_special", {}).get("timeline")
            if tl is not None and self.view_mode == "timeline":
                tl.load(self)
            if dsts and os.path.dirname(dsts[0]) == self.current and len(dsts) == 1:
                self.reveal_file(dsts[0])          # wie Windows: die neue Kopie ist markiert
        QTimer.singleShot(200, self.refresh_tree)
        self.update_status()
        if r["verify_failed"] or r["errors"]:
            rep = CopyReport(self, r)
            rep.destroyed.connect(self._tb_error_done)
            rep.show()
        elif r.get("meta_warn"):
            self.status.setText(f"Fertig – bei {r['meta_warn']} Element{'' if r['meta_warn'] == 1 else 'en'} konnten "
                                "Rechte/Zusatzinfos auf dem Ziel nicht übernommen werden (Inhalt ist vollständig)")
        if r["verified"] and not r["verify_failed"]:
            self.status.setText(f"{r['verified']} Datei{'' if r['verified'] == 1 else 'en'} kopiert und geprüft – alles in Ordnung")

    def _tb_error_done(self, *_):
        _TB_ERROR[0] = False
        self._tb_aggregate()

    def _all_copy_windows(self):
        wins = [self._copy_window] if self._copy_window is not None else []
        return wins + [cw for _e, cw in getattr(self, "_par", [])]

    def _tb_aggregate(self):
        """Taskleisten-Fortschritt = alle laufenden Kopiervorgänge zusammen (Haupt + parallel)."""
        if not self.cfg["taskbarProgress"]:
            return
        snaps = []
        for cw in self._all_copy_windows():
            try:
                if cw.engine.busy() and getattr(cw, "_last", None):
                    snaps.append(cw._last)
            except RuntimeError:
                pass
        if not snaps:
            if not _TB_ERROR[0]:
                taskbar_progress(None)
            return
        tot = sum(max(1, x["bytes_total"] + x["verify_total"]) for x in snaps)
        done = sum(x["_frac"] * max(1, x["bytes_total"] + x["verify_total"]) for x in snaps)
        left = sum(max(0, x["files_total"] - x["files_done"]) for x in snaps)
        taskbar_progress(done / tot, left, all(x["paused"] for x in snaps),
                         any(x.get("errors", 0) > 0 for x in snaps))

    def start_parallel(self, engine, row, task=None):
        """Wartenden Auftrag sofort zusätzlich in einer eigenen Kopier-Maschine mit eigenem Fenster starten."""
        task = task or engine.take_pending(row)
        if not task:
            return False
        try:
            def dev(p):
                p = p if os.path.isdir(p) else os.path.dirname(p)
                return os.stat(p).st_dev
            cur = self.engine.current
            if cur and cur["jobs"] and task["jobs"]:
                a = {dev(cur["jobs"][0][0]), dev(cur["target"])}
                b = {dev(task["jobs"][0][0]), dev(task["target"])}
                if a & b:
                    self.status.setText("Hinweis: Beide Vorgänge nutzen dieselbe Platte – parallel ist das oft "
                                        "langsamer als nacheinander")
        except OSError:
            pass
        e = CopyEngine(self)
        e.kio_direct = self.cfg["kioCopy"]
        cw = CopyWindow(self, e)
        cw.after.hide()                       # „Wenn alles fertig ist“ steht nur im Hauptfenster
        cw.after_label.hide()
        self._par = getattr(self, "_par", []) + [(e, cw)]
        e.task_done.connect(self._task_done)

        def finished():
            def close():
                try:
                    cw.hide()
                    cw.deleteLater()
                except RuntimeError:
                    pass
                self._par = [(x, y) for x, y in self._par if x is not e]
                e.deleteLater()
                self._tb_aggregate()
                self._copy_idle()
            QTimer.singleShot(150, close)
        e.finished.connect(finished)
        e.add(task["jobs"], task["move"], task["verify"], task["target"])
        QTimer.singleShot(250, cw.show)
        return True

    def copy_busy(self):
        return self.engine.busy() or any(e.busy() for e, _cw in getattr(self, "_par", []))

    def _copy_idle(self):
        if not self.engine.busy() and self.copy_busy():
            self.copy_window.hide()                 # Hauptauftrag fertig, parallele laufen noch
            return
        if not self.copy_busy():
            cw = self._copy_window
            key = cw.after.currentData() if cw is not None else "none"
            self.copy_window.hide()
            self.copy_badge.setVisible(False)
            if key and key != "none":
                cw.after.setCurrentIndex(0)          # nicht merken – jedes Mal neu wählen
                if getattr(self, "_after_errors", False) and not self.cfg["afterOnError"]:
                    self.status.setText("Fehler beim Kopieren – PC wird nicht heruntergefahren")
                    return
                dlg = PowerCountdown(self, key, self.cfg["afterDelay"])
                dlg.show()
                dlg.raise_()
                if QGuiApplication.platformName() == "wayland":
                    QTimer.singleShot(300, lambda: kwin_keep_above("Kopieren fertig", True))
                else:
                    dlg.setWindowFlag(Qt.WindowStaysOnTopHint, True)
                    dlg.show()

    def reveal_file(self, path):
        """Datei im aktuellen Ordner markieren und hinscrollen (z. B. „In Ordner anzeigen“ aus dem Browser)."""
        def go():
            idx = self.proxy.mapFromSource(self.fs.index(path))
            if idx.isValid():
                v = self.view()
                if v.model() is not self.proxy:
                    return
                v.setCurrentIndex(idx)
                v.scrollTo(idx)
                v.setFocus()
            elif go.tries < 60:                  # Ordner wird noch eingelesen
                go.tries += 1
                QTimer.singleShot(50, go)
        go.tries = 0
        QTimer.singleShot(50, go)

    # ── Anlegen, Umbenennen, Löschen ──
    def _edit_new(self, path):
        def start():
            idx = self.proxy.mapFromSource(self.fs.index(path))
            if idx.isValid():
                v = self.view()
                if v.model() is not self.proxy:
                    return
                v.setCurrentIndex(idx)
                v.scrollTo(idx)
                v.edit(idx)
            elif start.tries < 20:
                start.tries += 1
                QTimer.singleShot(50, start)
        start.tries = 0
        QTimer.singleShot(50, start)

    def new_folder(self):
        if not os.path.isdir(self.current):
            return
        path = unique_path(self.current, "Neuer Ordner")
        try:
            os.mkdir(path)
        except OSError as e:
            neo_warning(self, APP_NAME, f"Ordner konnte nicht erstellt werden:\n{e}")
            return
        self.push_undo(("new", [path]))
        self._edit_new(path)

    def new_text_file(self):
        if not os.path.isdir(self.current):
            return
        path = unique_path(self.current, "Neues Textdokument.txt")
        try:
            open(path, "x").close()
        except OSError as e:
            neo_warning(self, APP_NAME, f"Datei konnte nicht erstellt werden:\n{e}")
            return
        self.push_undo(("new", [path]))
        self._edit_new(path)

    def new_from_template(self, tpl):
        if not os.path.isdir(self.current):
            return
        name = os.path.basename(tpl)
        if name.endswith(".desktop"):
            name = name[:-8]
        path = unique_path(self.current, name)
        try:
            if os.path.isdir(tpl):
                shutil.copytree(tpl, path)
            else:
                shutil.copy2(tpl, path)
        except OSError as e:
            neo_warning(self, APP_NAME, f"Element konnte nicht erstellt werden:\n{e}")
            return
        self.push_undo(("new", [path]))
        self._edit_new(path)

    def fill_new_menu(self, menu):
        """Inhalt von „Neu“: Ordner, Textdokument, Vorlagen aus ~/Vorlagen, Verknüpfung."""
        menu.clear()
        menu.addAction(theme_icon("folder-new"), "Ordner", self.new_folder)
        menu.addAction(theme_icon("text-plain", "text-x-generic"), "Textdokument", self.new_text_file)
        tdir = templates_dir()
        tpls = []
        if tdir:
            try:
                tpls = sorted((e for e in os.scandir(tdir) if not e.name.startswith(".")), key=lambda e: e.name.casefold())
            except OSError:
                tpls = []
        if tpls:
            menu.addSeparator()
            for e in tpls[:40]:
                label = e.name[:-8] if e.name.endswith(".desktop") else Path(e.name).stem or e.name
                menu.addAction(self.icon_provider.icon(QFileInfo(e.path)), label,
                               lambda t=e.path: self.new_from_template(t))
        menu.addSeparator()
        menu.addAction(theme_icon("insert-link", "emblem-symbolic-link"), "Verknüpfung …", self.new_link_dialog)
        if tdir:
            menu.addAction(theme_icon("folder-templates", "folder"), "Vorlagen-Ordner öffnen",
                           lambda: self.navigate(tdir))
        show_menu_shortcuts(menu, self.cfg["menuShortcuts"])

    # ── Ziehen & Ablegen: Aktion wie Windows, Hinweis neben dem Zeiger ──
    def drop_action_for(self, mime, target):
        """Gleiches Laufwerk = Verschieben, anderes = Kopieren; Strg = Kopieren, Umschalt = Verschieben,
        Alt bzw. Strg+Umschalt = Verknüpfung."""
        # Tastenzustand direkt abfragen: beim Ziehen kommen keine Tasten-Ereignisse an, keyboardModifiers()
        # blieb dann auf dem alten Stand („Kopieren“ hing nach dem Loslassen von Strg)
        mods = QGuiApplication.queryKeyboardModifiers()
        self._hint_ctx = (mime, target)
        if mods & Qt.AltModifier or (mods & Qt.ControlModifier and mods & Qt.ShiftModifier):
            return Qt.LinkAction
        if mods & Qt.ControlModifier:
            return Qt.CopyAction
        if mods & Qt.ShiftModifier:
            return Qt.MoveAction
        urls = [u for u in mime.urls() if u.isLocalFile()] if mime is not None and mime.hasUrls() else []
        if not urls or drop_kind(mime) != "files":
            return Qt.CopyAction
        try:
            return Qt.MoveAction if os.stat(urls[0].toLocalFile()).st_dev == os.stat(target).st_dev else Qt.CopyAction
        except OSError:
            return Qt.CopyAction

    def show_drag_hint(self, action, target, widget=None, pos=None):
        """widget/pos: wo der Zeiger gerade ist (Ziel-Liste und Position darin) – unter Wayland ist
        QCursor.pos() beim Ziehen veraltet, deshalb kommt die Position aus dem Ziehen-Ereignis."""
        if not self.cfg["dragHint"] or action not in DragHint.ICONS:
            self.hide_drag_hint()
            return
        hint = getattr(self, "_drag_hint", None)
        if hint is None:
            hint = self._drag_hint = DragHint(self)
        hint.set_hint(action, title_for(target) if target else "")
        if widget is not None and pos is not None:
            try:
                wp = widget.mapTo(self, pos)
            except (RuntimeError, TypeError):
                wp = self.mapFromGlobal(QCursor.pos())
        else:
            wp = self.mapFromGlobal(QCursor.pos())
        hint.place(wp)
        self._hint_action = action
        t = getattr(self, "_hint_timer", None)
        if t is None:
            t = self._hint_timer = QTimer(self)
            t.setInterval(120)
            t.timeout.connect(self._hint_poll)
        if not t.isActive():
            t.start()

    def _hint_poll(self):
        """Strg/Umschalt/Alt ohne Mausbewegung: Hinweis trotzdem umstellen."""
        hint = getattr(self, "_drag_hint", None)
        ctx = getattr(self, "_hint_ctx", None)
        if hint is None or not hint.isVisible() or ctx is None:
            self._hint_timer.stop()
            return
        mime, target = ctx
        try:
            action = self.drop_action_for(mime, target)
        except RuntimeError:                       # Ziehen vorbei, Daten schon weg
            self._hint_timer.stop()
            return
        if action != self._hint_action and action in DragHint.ICONS:
            self._hint_action = action
            hint.set_hint(action, title_for(target) if target else "")

    def hide_drag_hint(self):
        lab = getattr(self, "_drag_hint", None)
        if lab is not None and lab.isVisible():
            lab.hide()
        t = getattr(self, "_hint_timer", None)
        if t is not None:
            t.stop()

    def _file_views(self):
        out = [self.details, self.icons]
        g = getattr(self, "_special", {}).get("gallery")
        if g is not None:
            out.append(g.list_view)
        return out

    def _is_file_viewport(self, obj, own_drag=False):
        if not hasattr(self, "icons"):
            return False
        return any(obj is v.viewport() for v in self._file_views())

    def _view_of(self, viewport):
        return next((v for v in self._file_views() if v.viewport() is viewport), None)

    def _file_drag_move(self, vp, ev):
        v = self._view_of(vp)
        md = ev.mimeData()
        if v is None or not can_accept_drop(md) or self.current in VIRTUAL or self.current == THIS_PC:
            self.hide_drag_hint()
            return False
        idx = v.indexAt(ev.position().toPoint())
        target, hover = self.current, None
        if idx.isValid():
            p = self.fs.filePath(self.proxy.mapToSource(idx.siblingAtColumn(0)))
            if os.path.isdir(p):
                target, hover = p, QPersistentModelIndex(idx.siblingAtColumn(0))
        # nicht auf sich selbst ablegen
        if md.hasUrls() and any(u.isLocalFile() and os.path.abspath(u.toLocalFile()) == os.path.abspath(target)
                                for u in md.urls()):
            ev.ignore()
            self.hide_drag_hint()
            return True
        action = self.drop_action_for(md, target)
        if not (ev.possibleActions() & action):
            action = Qt.CopyAction if ev.possibleActions() & Qt.CopyAction else ev.proposedAction()
        if hover != getattr(self, "_drop_hover", None):
            self._drop_hover = hover
            vp.update()
        ev.setDropAction(action)
        ev.accept()
        self.show_drag_hint(action, target, vp, ev.position().toPoint())
        return True

    def _own_drag_mouse(self, vp, ev):
        """Ziehen aus der Liste selbst starten – mit Vorschaubild, Anzahl und eigenen Zeigern."""
        v = self._view_of(vp)
        if v is None:
            return False
        if ev.type() == QEvent.MouseButtonPress:
            idx = v.indexAt(ev.position().toPoint())
            self._drag_press = (v, ev.position().toPoint()) if ev.button() == Qt.LeftButton and idx.isValid() else None
            return False
        press = getattr(self, "_drag_press", None)
        if press is None or press[0] is not v or not (ev.buttons() & Qt.LeftButton):
            return False
        if (ev.position().toPoint() - press[1]).manhattanLength() < QApplication.startDragDistance():
            return False
        band = getattr(v, "_band", None)
        if band is not None and (band.active or band.start is not None):
            return False
        if v.state() == QAbstractItemView.EditingState:
            return False
        self._drag_press = None
        self.start_file_drag(v)
        return True

    def start_file_drag(self, v):
        sm = v.selectionModel()
        idxs = [i for i in sm.selectedIndexes() if i.column() == 0]
        if not idxs:
            return
        md = self.proxy.mimeData(idxs)
        if md is None:
            return
        drag = QDrag(v)
        drag.setMimeData(md)
        drag.setPixmap(self._drag_pixmap([self.fs.filePath(self.proxy.mapToSource(i)) for i in idxs]))
        drag.setHotSpot(QPoint(20, 20))
        if QGuiApplication.platformName() != "wayland":
            # unter X11/XWayland eigene Zeiger; unter Wayland zeichnet KWin den Zeiger selbst
            for act in (Qt.CopyAction, Qt.MoveAction, Qt.LinkAction):
                drag.setDragCursor(drag_cursor_pixmap(act), act)
        # „Kopieren“ als Vorgabe: andere Programme (z. B. Browser) nehmen Dateien nur so an. Innerhalb von
        # Neo Explorer entscheidet handle_drop selbst (gleiches Laufwerk = verschieben, Umschalt/Strg/Alt)
        band = getattr(v, "_band", None)
        if band is not None:
            band.reset()                 # ein Ziehen ist nie zugleich ein Rahmen
        if BAND_DEBUG:
            print("[rahmen] Datei-Ziehen beginnt", flush=True)
        res = drag.exec(Qt.CopyAction | Qt.MoveAction | Qt.LinkAction, Qt.CopyAction)
        if BAND_DEBUG:
            print(f"[rahmen] Datei-Ziehen beendet ({res}), Tasten jetzt={int(QGuiApplication.mouseButtons().value)}", flush=True)
        GhostPress.after_drag()
        if band is not None:
            band.reset()                 # sonst hängt nach dem Ablegen ein Auswahlrahmen am Zeiger
        self.hide_drag_hint()
        self._drop_hover = None
        v.viewport().update()

    def _drag_pixmap(self, paths):
        """Bis zu drei gestapelte Vorschaubilder/Symbole, dazu eine Plakette mit der Anzahl."""
        size = 64
        pm = QPixmap(size + 28, size + 28)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        for i, path in enumerate(reversed(paths[:3])):
            off = (len(paths[:3]) - 1 - i) * 7
            thumb = self.thumbs.peek(path)
            r = QRect(4 + off, 4 + off, size, size)
            if thumb:
                p.setPen(QPen(QColor(255, 255, 255, 200), 2))
                p.setBrush(QColor(0, 0, 0, 60))
                t = thumb.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                tr = QRect(r.left() + (size - t.width()) // 2, r.top() + (size - t.height()) // 2, t.width(), t.height())
                p.drawPixmap(tr, t)
                p.drawRoundedRect(QRectF(tr).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
            else:
                self.fs.fileIcon(self.fs.index(path)).paint(p, r)
        if len(paths) > 1:
            txt = str(len(paths))
            f = p.font()
            f.setBold(True)
            f.setPointSizeF(9)
            p.setFont(f)
            w = max(22, p.fontMetrics().horizontalAdvance(txt) + 12)
            badge = QRectF(pm.width() - w - 2, pm.height() - 24, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.colors["accent"]) if not getattr(self, "accent_silver", True) else QColor("#3b82e6"))
            p.drawRoundedRect(badge, 10, 10)
            p.setPen(QColor("#ffffff"))
            p.drawText(badge, Qt.AlignCenter, txt)
        p.end()
        return pm

    def create_links(self, paths):
        made = []
        for p in paths:
            name = os.path.basename(p.rstrip("/"))
            link = unique_path(os.path.dirname(p), f"{name} - Verknüpfung")
            try:
                os.symlink(p, link)
                made.append(link)
            except OSError as e:
                neo_warning(self, APP_NAME, f"Verknüpfung konnte nicht erstellt werden:\n{e}")
        if made:
            self.push_undo(("new", made))
            self.reveal_file(made[0])

    def new_link_dialog(self):
        from PySide6.QtWidgets import QFileDialog
        if self.current == THIS_PC:
            return
        if not os.path.isdir(self.current):
            return
        target = QFileDialog.getExistingDirectory(self, "Ziel der Verknüpfung wählen", HOME) or ""
        if not target:
            return
        link = unique_path(self.current, f"{os.path.basename(target.rstrip('/')) or target} - Verknüpfung")
        try:
            os.symlink(target, link)
        except OSError as e:
            neo_warning(self, APP_NAME, f"Verknüpfung konnte nicht erstellt werden:\n{e}")
            return
        self.push_undo(("new", [link]))
        self.reveal_file(link)

    # ── Archive ──
    def _run_task(self, fn, title, reveal=None):
        prog = QProgressDialog(title, None, 0, 0, self)
        prog.setWindowTitle(APP_NAME)
        prog.setMinimumDuration(300)
        prog.setWindowModality(Qt.NonModal)
        task = Task(fn, self)
        self._tasks = getattr(self, "_tasks", [])
        self._tasks.append(task)

        def finished(err):
            prog.close()
            self._tasks.remove(task)
            self.refresh_tree()
            if err:
                neo_warning(self, APP_NAME, f"{title} fehlgeschlagen:\n\n{err}")
            elif reveal:
                self.push_undo(("new", [reveal]))
                QTimer.singleShot(150, lambda: self.reveal_file(reveal))
        task.done.connect(finished)
        task.start()

    def extract_here(self, paths, own_folder=True):
        for p in paths:
            folder = os.path.dirname(p)
            if own_folder:
                dest = unique_path(folder, archive_stem(p))
                self._run_task(lambda p=p, d=dest: extract_archive(p, d), f"„{os.path.basename(p)}“ wird entpackt …", dest)
            else:
                self._run_task(lambda p=p, d=folder: extract_archive(p, d), f"„{os.path.basename(p)}“ wird entpackt …")

    def compress(self, paths, fmt):
        folder = os.path.dirname(paths[0])
        base = Path(paths[0]).stem if len(paths) == 1 and not os.path.isdir(paths[0]) else \
            (os.path.basename(paths[0].rstrip("/")) if len(paths) == 1 else os.path.basename(folder) or "Archiv")
        target = unique_path(folder, f"{base}.{fmt}")
        self._run_task(lambda: create_archive(paths, target, fmt), f"„{os.path.basename(target)}“ wird erstellt …", target)

    def favorites_menu(self, menu, sel):
        if not sel:
            return
        favs = self.cfg.list("favorites")
        if all(p in favs for p in sel):
            menu.addAction(theme_icon("starred-symbolic", "starred", "bookmark-remove"), "Aus Favoriten entfernen",
                           lambda: self.set_favorite(sel, False))
        else:
            menu.addAction(theme_icon("non-starred-symbolic", "starred", "bookmark-new"), "Zu Favoriten hinzufügen",
                           lambda: self.set_favorite(sel, True))

    def _open_props(self, paths, last_tab=False):
        d = PropertiesDialog(self, paths)
        if last_tab:
            tabs = d.findChild(QTabWidget)
            if tabs is not None:
                tabs.setCurrentIndex(tabs.count() - 1)
        d.finished.connect(lambda *_: self.update_status())
        self._prop_wins = [x for x in getattr(self, "_prop_wins", []) if not _deleted(x)] + [d]   # sonst räumt Python es weg
        d.destroyed.connect(lambda *_: setattr(self, "_prop_wins", [x for x in self._prop_wins if x is not d]))
        d.show()
        d.raise_()
        d.activateWindow()
        return d

    def show_versions(self, path):
        self._open_props([path], last_tab=True)

    def open_as_admin(self, path):
        """Ordner/Datei mit Administratorrechten – über KDEs kio-admin (Polkit fragt nach dem Passwort)."""
        if not has_kio_admin():
            neo_information(self, "Als Administrator öffnen",
                                    "Dafür wird das KDE-Paket kio-admin benötigt:\n\nsudo pacman -S kio-admin\n\n"
                                    "Danach Neo Explorer einmal beenden (Mehr ▸ Neo Explorer beenden).")
            return
        u = QUrl.fromLocalFile(path)
        u.setScheme("admin")
        url = u.toString()
        if os.path.isdir(path):
            self.connect_network(url, new_tab=True)
        elif not run_detached(kio("exec", url)):
            neo_warning(self, APP_NAME, "kioclient wurde nicht gefunden.")

    def set_favorite(self, paths, on):
        favs = [p for p in self.cfg.list("favorites") if p not in paths]
        if on:
            favs = list(paths) + favs
        self.cfg["favorites"] = favs[:200]
        self.status.setText("Zu Favoriten hinzugefügt" if on else "Aus Favoriten entfernt")
        if self.current == START:
            self.refresh()

    def archive_menu(self, menu, sel):
        self.favorites_menu(menu, sel)
        if len(sel) == 1 and not kiofuse_match(sel[0]):
            menu.addAction(theme_icon("document-open-recent", "view-history"), "Vorherige Versionen …",
                           lambda p=sel[0]: self.show_versions(p))
            menu.addAction(theme_icon("system-run", "dialog-password", "security-high"),
                           "Als Administrator öffnen" if os.path.isdir(sel[0]) else "Als Administrator bearbeiten",
                           lambda p=sel[0]: self.open_as_admin(p))
        if len(sel) == 1 and sel[0].lower().endswith((".iso", ".img")) and shutil.which("udisksctl"):
            menu.addAction(theme_icon("media-mount", "media-optical"), "Bereitstellen (als Laufwerk einhängen)",
                           lambda p=sel[0]: self.mount_image(p))
        if sel and all(is_archive(p) for p in sel):
            menu.addAction(theme_icon("archive-extract", "extract-archive"), "Alles extrahieren …",
                           lambda: self.extract_here(sel, True))
            menu.addAction(theme_icon("archive-extract", "extract-archive"), "Hier entpacken",
                           lambda: self.extract_here(sel, False))
        if sel:
            sub = menu.addMenu(theme_icon("archive-insert", "package-x-generic"), "Komprimieren in")
            sub.addAction("ZIP-Datei", lambda: self.compress(sel, "zip"))
            if HAS_7Z:
                sub.addAction("7z-Archiv", lambda: self.compress(sel, "7z"))
            sub.addAction("TAR.GZ-Archiv", lambda: self.compress(sel, "tar.gz"))
            sub.addAction("TAR.XZ-Archiv", lambda: self.compress(sel, "tar.xz"))
            if HAS_RAR:
                sub.addAction("RAR-Archiv", lambda: self.compress(sel, "rar"))

    # ── Bilder ──
    def rotate_images(self, paths, angle):
        from PySide6.QtGui import QTransform
        errors = []
        for p in paths:
            low = p.lower()
            lossless = shutil.which("exiftran") if low.endswith((".jpg", ".jpeg")) else None
            try:
                if lossless:
                    r = subprocess.run([lossless, "-i", "-9" if angle == 90 else "-2", p], capture_output=True, text=True)
                    if r.returncode != 0:
                        raise OSError(r.stderr.strip())
                else:
                    img = QImage(p)
                    if img.isNull():
                        raise OSError("Bild konnte nicht gelesen werden")
                    out = img.transformed(QTransform().rotate(angle), Qt.SmoothTransformation)
                    if not out.save(p, None, 95):
                        raise OSError("Bild konnte nicht gespeichert werden")
            except OSError as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        self.thumbs.clear()
        self.proxy.invalidate()
        if errors:
            neo_warning(self, APP_NAME, "\n".join(errors))

    def set_wallpaper(self, path):
        tool = shutil.which("plasma-apply-wallpaperimage")
        if not tool or not run_detached([tool, path]):
            neo_warning(self, APP_NAME, "plasma-apply-wallpaperimage wurde nicht gefunden.")

    def image_menu(self, menu, sel):
        imgs = [p for p in sel if Path(p).suffix[1:].lower() in IMAGE_SUFFIXES]
        if not imgs or len(imgs) != len(sel):
            return
        menu.addAction(theme_icon("object-rotate-right"), "Nach rechts drehen", lambda: self.rotate_images(imgs, 90))
        menu.addAction(theme_icon("object-rotate-left"), "Nach links drehen", lambda: self.rotate_images(imgs, -90))
        if len(imgs) == 1:
            menu.addAction(theme_icon("preferences-desktop-wallpaper", "image-x-generic"), "Als Hintergrundbild festlegen",
                           lambda: self.set_wallpaper(imgs[0]))

    def rename(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        sp = self.sidebar_folder()
        if sp:
            return self.rename_folder_dialog(sp)
        sel = self.selected_paths()
        if len(sel) > 1:
            return self.rename_many(sel)
        if len(sel) != 1:
            return
        v = self.view()
        if v.model() is not self.proxy or isinstance(v, QColumnView):
            return self.rename_folder_dialog(sel[0])
        idx = self.proxy.mapFromSource(self.fs.index(sel[0]))
        v.setCurrentIndex(idx)
        v.edit(idx)

    def rename_folder_dialog(self, path):
        """Ordner aus der Navigation umbenennen (kleines Eingabefenster)."""
        from PySide6.QtWidgets import QInputDialog
        old = os.path.basename(path.rstrip("/"))
        name, ok = QInputDialog.getText(self, "Umbenennen", "Neuer Name:", text=old)
        name = name.strip().replace("/", "_") if ok else ""
        if not name or name == old:
            return
        new = os.path.join(os.path.dirname(path.rstrip("/")), name)
        if os.path.lexists(new):
            neo_warning(self, APP_NAME, f"„{name}“ gibt es hier schon.")
            return
        try:
            os.rename(path, new)
        except OSError as e:
            neo_warning(self, APP_NAME, f"Umbenennen nicht möglich:\n\n{e}")
            return
        self.push_undo(("rename", [(path, new)]))
        if self.current == path or self.current.startswith(path.rstrip("/") + "/"):
            self.navigate(new + self.current[len(path):], add=False)
        self.refresh_tree()

    def rename_many(self, paths):
        """Mehrere Elemente auf einmal umbenennen: „Name (1).ext“, „Name (2).ext“ … wie Windows."""
        from PySide6.QtWidgets import QInputDialog
        first = Path(paths[0])
        stem = first.name if os.path.isdir(paths[0]) else first.stem
        name, ok = QInputDialog.getText(self, "Mehrere Elemente umbenennen",
                                        f"Neuer Name für {len(paths)} Elemente (es wird „(1)“, „(2)“ … angehängt):",
                                        text=stem)
        name = name.strip().replace("/", "_") if ok else ""
        if not name:
            return
        done, errors = [], []
        for i, p in enumerate(sorted(paths, key=lambda x: os.path.basename(x).casefold()), 1):
            ext = "" if os.path.isdir(p) else Path(p).suffix
            new = unique_path(os.path.dirname(p), f"{name} ({i}){ext}")
            try:
                os.rename(p, new)
                done.append((p, new))
            except OSError as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        if done:
            self.push_undo(("rename", done))
        if errors:
            neo_warning(self, APP_NAME, "\n".join(errors))

    # ── Rückgängig (Strg+Z) ──
    UNDO_WORDS = {"move": "Verschieben", "copy": "Kopieren", "rename": "Umbenennen", "new": "Erstellen",
                  "trash": "Löschen"}

    def undo_label(self, word, stack):
        if not stack:
            return word
        kind, items = stack[-1]
        return f"{word}: {self.UNDO_WORDS.get(kind, '')}" + (f" ({len(items)} Elemente)" if len(items) > 1 else "")

    def push_undo(self, entry):
        if getattr(self, "_undoing", False):
            return
        self.undo_stack.append(entry)
        del self.undo_stack[:-50]
        if not getattr(self, "_redoing", False):
            self.redo_stack = []           # neue Aktion → Wiederholen nicht mehr möglich
        self.update_actions()

    def _on_renamed(self, folder, old, new):
        if getattr(self, "_undoing", False) or old == new:
            return
        self.push_undo(("rename", [(os.path.join(folder, old), os.path.join(folder, new))]))

    def _history_step(self, redo):
        """Rückgängig bzw. Wiederholen. Fehler werden gemeldet, nie ein Absturz."""
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        src_stack = self.redo_stack if redo else self.undo_stack
        if not src_stack:
            return
        kind, items = src_stack.pop()
        errors = []
        self._undoing = True
        try:
            if kind in ("move", "rename"):
                pairs = items if redo else [(d, s) for s, d in reversed(items)]
                for frm, to in pairs:
                    try:
                        if not os.path.lexists(frm):
                            raise OSError("Element nicht mehr vorhanden")
                        if os.path.lexists(to):
                            raise OSError("Am Ziel existiert bereits ein Element")
                        shutil.move(frm, to)
                    except Exception as e:  # noqa: BLE001
                        errors.append(f"{os.path.basename(frm)}: {e}")
            elif kind == "copy":
                if redo:
                    for frm, to in items:
                        try:
                            if os.path.lexists(to):
                                raise OSError("Am Ziel existiert bereits ein Element")
                            if os.path.isdir(frm) and not os.path.islink(frm):
                                shutil.copytree(frm, to, symlinks=True)
                            else:
                                shutil.copy2(frm, to, follow_symlinks=False)
                        except Exception as e:  # noqa: BLE001
                            errors.append(f"{os.path.basename(frm)}: {e}")
                else:
                    paths = [d for _s, d in items if os.path.lexists(d)]
                    if paths:
                        self.trash(paths, record=False, confirm=False)
            elif kind == "new":
                if redo:
                    for p in items:
                        try:
                            if not restore_from_trash(p):
                                errors.append(f"{os.path.basename(p)}: im Papierkorb nicht gefunden")
                        except Exception as e:  # noqa: BLE001
                            errors.append(f"{os.path.basename(p)}: {e}")
                else:
                    paths = [p for p in items if os.path.lexists(p)]
                    if paths:
                        self.trash(paths, record=False, confirm=False)
            elif kind == "trash":
                if redo:
                    paths = [p for p in items if os.path.lexists(p)]
                    if paths:
                        self.trash(paths, record=False, confirm=False)
                else:
                    for orig in items:
                        try:
                            if not restore_from_trash(orig):
                                errors.append(f"{os.path.basename(orig)}: im Papierkorb nicht gefunden")
                        except Exception as e:  # noqa: BLE001
                            errors.append(f"{os.path.basename(orig)}: {e}")
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
        finally:
            self._undoing = False
        (self.undo_stack if redo else self.redo_stack).append((kind, items))
        try:
            self.refresh_tree()
            self.fs_refresh_current()
        except Exception:  # noqa: BLE001
            pass
        self.update_actions()
        self.update_status()
        if errors:
            neo_warning(self, APP_NAME, ("Wiederholen" if redo else "Rückgängig") +
                                " nicht vollständig möglich:\n\n" + "\n".join(errors[:15]))

    def undo(self):
        self._history_step(False)

    def redo(self):
        self._history_step(True)

    def fs_refresh_current(self):
        """Ansicht nach Rückgängig/Wiederholen sicher auffrischen."""
        if self.current in VIRTUAL:
            self.results.prune()

    def trash(self, paths=None, record=True, confirm=True):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        paths = paths if isinstance(paths, list) else self.selected_paths()
        if not paths:
            return
        if self.current == TRASH or os.path.abspath(self.current).startswith(os.path.abspath(TRASH_FILES)) \
                or any("/.Trash" in p and "/files/" in p for p in paths):
            return self.delete_permanently(paths)
        if is_network(paths[0]):
            return self.delete_permanently(paths, network=True)
        if self.cfg["confirmTrash"] and confirm:
            what = f"„{os.path.basename(paths[0])}“" if len(paths) == 1 else f"diese {len(paths)} Elemente"
            if neo_question(self, "In den Papierkorb", f"Möchten Sie {what} in den Papierkorb verschieben?",
                                    QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) != QMessageBox.Yes:
                return
        paths = [os.path.abspath(p) for p in paths]
        what = f"„{os.path.basename(paths[0])}“" if len(paths) == 1 else f"{len(paths)} Elemente"
        self.status.setText(f"{what} in den Papierkorb …")
        job = TrashJob(paths, parent=self)
        self.trash_jobs = [j for j in getattr(self, "trash_jobs", []) if j.isRunning()] + [job]

        def finished(ok, err, rec=record):
            if ok and rec:
                self.push_undo(("trash", ok))
            if err:
                neo_warning(self, APP_NAME, f"In den Papierkorb verschieben fehlgeschlagen:\n{err}")
            if self.views.currentWidget() is self.results:
                self.results.prune()
            self.update_status()
            self.update_trash_icon()
        job.done.connect(finished)
        job.start()

    def clear_recent(self):
        if neo_question(self, "Zuletzt verwendet", "Liste der zuletzt verwendeten Dateien leeren?\n\n"
                                "Die Dateien selbst bleiben erhalten.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        forget_recent(None)
        if self.current == RECENT:
            self.results.start(RECENT)
        self.update_status()

    def remove_from_recent(self, paths):
        forget_recent(paths)
        if self.current == RECENT:
            self.results.start(RECENT)

    def update_trash_icon_only(self):
        it = getattr(self, "_trash_item", None)
        try:
            if it is not None:
                it.setIcon(0, (light_icon if self.lists_light else theme_icon)(
                    *(("user-trash",) if trash_is_empty() else ("user-trash-full", "user-trash")), "folder"))
        except RuntimeError:
            pass

    def update_trash_icon(self):
        """Papierkorb-Symbol in der Navigation voll/leer – über alle Laufwerke."""
        self.update_trash_icon_only()
        if self.current == TRASH and self.views.currentWidget() is self.results:
            QTimer.singleShot(0, lambda: self.results.start(TRASH) if self.current == TRASH else None)

    def delete_permanently(self, paths=None, network=False):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        paths = paths if isinstance(paths, list) else self.selected_paths()
        if not paths:
            return
        what = f"„{os.path.basename(paths[0])}“" if len(paths) == 1 else f"diese {len(paths)} Elemente"
        extra = "\n\nAuf Netzlaufwerken gibt es keinen Papierkorb." if network else ""
        if neo_question(self, "Endgültig löschen",
                        f"Möchten Sie {what} wirklich endgültig löschen?{extra}\n\nDas lässt sich nicht rückgängig machen.",
                        QMessageBox.Yes | QMessageBox.No, QMessageBox.No, icon="edit-delete",
                        yes_text="Endgültig löschen") != QMessageBox.Yes:
            return
        errors = []
        for p in paths:
            try:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                info = Path(p).parent.parent / "info" / (Path(p).name + ".trashinfo")
                if Path(p).parent.name == "files" and info.exists():
                    info.unlink()
            except OSError as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        if errors:
            neo_warning(self, APP_NAME, "\n".join(errors))
        self.update_status()
        self.update_trash_icon()

    def empty_trash(self):
        if neo_question(self, "Papierkorb leeren", "Alle Elemente im Papierkorb endgültig löschen?\n\n"
                        "Das lässt sich nicht rückgängig machen.", QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
                        icon="trash-empty", yes_text="Papierkorb leeren") != QMessageBox.Yes:
            return
        self.status.setText("Papierkorb wird geleert …")
        job = TrashJob([], mode="empty", parent=self)
        self.trash_jobs = [j for j in getattr(self, "trash_jobs", []) if j.isRunning()] + [job]

        def finished(_ok, err):
            if err:
                neo_warning(self, APP_NAME, "Einige Elemente konnten nicht gelöscht werden:\n" + err)
            self.update_trash_icon()
            self.update_status()
        job.done.connect(finished)
        job.start()

    def restore_trash(self, paths=None):
        paths = paths if isinstance(paths, list) else self.selected_paths()
        entries = {e["path"]: e for e in trash_entries()}
        errors = []
        for p in paths:
            e = entries.get(p)
            if not e:
                continue
            try:
                restore_entry(e)
            except OSError as ex:
                errors.append(f"{e['name']}: {ex}")
        if errors:
            neo_warning(self, APP_NAME, "Wiederherstellen fehlgeschlagen:\n" + "\n".join(errors[:20]))
        self.update_trash_icon()

    # ── Schnellzugriff ──
    def _personal_dirs(self):
        loc = QStandardPaths.writableLocation
        return {loc(x) for x in (QStandardPaths.DesktopLocation, QStandardPaths.DownloadLocation,
                                 QStandardPaths.DocumentsLocation, QStandardPaths.PicturesLocation,
                                 QStandardPaths.MusicLocation, QStandardPaths.MoviesLocation)}

    def pin(self, path):
        pins = self.pinned()
        if path not in pins:
            self.cfg["pinned"] = pins + [path]
            self.fill_sidebar()

    def unpin(self, path):
        self.cfg["pinned"] = [p for p in self.pinned() if p != path]
        self.fill_sidebar()

    # ── Rechtsklickmenü ──
    def context_menu(self, view, pos, classic=False):
        idx = view.indexAt(pos)
        if idx.isValid():
            sm = view.selectionModel()
            if not sm.isSelected(idx):
                sm.select(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
                sm.setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)
        if self.cfg["ctxStyle"] == "win11" and not classic:
            return self.context_menu_win11(view, pos, idx.isValid())
        m = round_menu(QMenu(self))
        m.setObjectName("ctx")
        if idx.isValid():
            sm = view.selectionModel()
            if not sm.isSelected(idx):
                sm.select(idx, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows)
                sm.setCurrentIndex(idx, QItemSelectionModel.SelectionFlag.NoUpdate)
            sel = self.selected_paths()
            first = sel[0]
            a = m.addAction(theme_icon("document-open"), "Öffnen", self.open_selected)
            f = a.font()
            f.setBold(True)
            a.setFont(f)
            if len(sel) == 1 and not os.path.isdir(first):
                ow = m.addMenu(theme_icon("document-open"), "Öffnen mit")
                apps = desktop_apps_for(first)
                for name, icon, exe, _fid in apps[:15]:
                    ow.addAction(theme_icon(icon, "application-x-executable"), name,
                                 lambda e=exe, p=first: launch_desktop_exec(e, p))
                if not apps:
                    ow.addAction("Keine passenden Programme gefunden").setEnabled(False)
                ow.addSeparator()
                ow.addAction(theme_icon("document-open"), "Standardprogramm", lambda: self.open_with(first))
            add_extra_actions(self, m, sel)
            self.image_menu(m, sel)
            self.archive_menu(m, sel)
            if len(sel) == 1 and os.path.isdir(first):
                m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self.add_tab(first))
                m.addAction(theme_icon("window-new"), "In neuem Fenster öffnen", lambda: self.new_window(first))
                if first not in self.pinned():
                    m.addAction(theme_icon("window-pin"), "An Schnellzugriff anheften", lambda: self.pin(first))
                if "terminal" in self.cfg["ctxItems"].split(","):
                    m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", lambda: self.open_terminal(first))
            self.dolphin_menu(m, sel)
            m.addSeparator()
            m.addAction(theme_icon("edit-cut"), "Ausschneiden", self.cut)
            m.addAction(theme_icon("edit-copy"), "Kopieren", self.copy)
            if len(sel) == 1 and os.path.isdir(first):
                md = QGuiApplication.clipboard().mimeData()
                p = m.addAction(theme_icon("edit-paste"), "In diesen Ordner einfügen", lambda: self.paste(first))
                p.setEnabled(bool(md and md.hasUrls()))
            if len(sel) == 1:
                m.addAction(theme_icon("edit-copy-path", "edit-copy"), "Als Pfad kopieren",
                            lambda: QGuiApplication.clipboard().setText(remote_url(first) or first))
            m.addSeparator()
            m.addAction(theme_icon("insert-link", "emblem-symbolic-link"), "Verknüpfung erstellen", lambda: self.create_links(sel))
            m.addAction(theme_icon("edit-rename", "document-edit"), "Umbenennen", self.rename)
            m.addAction(theme_icon("edit-delete"), "Löschen", self.trash)
            m.addSeparator()
            m.addAction(theme_icon("document-properties"), "Eigenschaften", self.properties)
        else:
            view.clearSelection()
            new = m.addMenu(theme_icon("list-add"), "Neu")
            self.fill_new_menu(new)
            m.addSeparator()
            p = m.addAction(theme_icon("edit-paste"), "Einfügen", self.paste)
            md = QGuiApplication.clipboard().mimeData()
            p.setEnabled(bool(md and md.hasUrls()))
            m.addSeparator()
            view_m = m.addMenu(theme_icon("view-list-icons"), "Anzeigen")
            for a in self.view_actions.values():
                view_m.addAction(a)
            view_m.addSeparator()
            view_m.addAction(self.act_hidden)
            view_m.addAction(self.act_ext)
            view_m.addAction(self.act_preview)
            m.addMenu(self.group_menu)
            if self.undo_stack or self.redo_stack:
                m.addSeparator()
                if self.undo_stack:
                    m.addAction(theme_icon("edit-undo"), self.undo_label("Rückgängig", self.undo_stack), self.undo)
                if self.redo_stack:
                    m.addAction(theme_icon("edit-redo"), self.undo_label("Wiederholen", self.redo_stack), self.redo)
            m.addAction(theme_icon("view-refresh"), "Aktualisieren", self.refresh)
            m.addSeparator()
            if self.current not in self.pinned() and self.current != HOME:
                m.addAction(theme_icon("window-pin"), "An Schnellzugriff anheften", lambda: self.pin(self.current))
            if "terminal" in self.cfg["ctxItems"].split(","):
                m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", self.open_terminal)
            if "hide" in self.cfg["dolphinItems"].split(",") and os.path.exists(os.path.join(self.current, ".hidden")) \
                    and self.proxy.hidden_names(self.current):
                m.addAction(theme_icon("view-visible", "visibility"), "Ausgeblendete Elemente wieder einblenden …",
                            self.unhide_dialog)
            m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.properties([self.current]))
        show_menu_shortcuts(m, self.cfg["menuShortcuts"])
        m.exec(view.viewport().mapToGlobal(pos))

    def _ctx_button_row(self, menu, buttons):
        """Symbolleiste oben im Menü (Ausschneiden, Kopieren, Umbenennen, Löschen …) wie bei Windows 11."""
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(4, 2, 4, 2)
        lay.setSpacing(2)
        for icon, tip, fn, enabled in buttons:
            b = QToolButton()
            b.setObjectName("ctxbtn")
            b.setIcon(theme_icon(*icon.split("|")))
            b.setIconSize(QSize(18, 18))
            b.setToolTip(tip)
            b.setEnabled(enabled)
            b.clicked.connect(lambda _c=False, f=fn: (menu.close(), f()))
            lay.addWidget(b)
        lay.addStretch(1)
        wa = QWidgetAction(menu)
        wa.setDefaultWidget(row)
        menu.addAction(wa)
        menu.addSeparator()

    def context_menu_win11(self, view, pos, on_item):
        """Kompaktes Kontextmenü wie im Windows-11-Explorer – „Weitere Optionen anzeigen“ öffnet das volle Menü."""
        m = round_menu(QMenu(self))
        m.setObjectName("ctx")
        items = set(self.cfg["ctxItems"].split(","))
        md = QGuiApplication.clipboard().mimeData()
        can_paste = bool(md and md.hasUrls())
        gpos = view.viewport().mapToGlobal(pos)
        if on_item:
            sel = self.selected_paths()
            first = sel[0]
            one = len(sel) == 1
            self._ctx_button_row(m, [("edit-cut", "Ausschneiden (Strg+X)", self.cut, True),
                                     ("edit-copy", "Kopieren (Strg+C)", self.copy, True),
                                     ("edit-rename|document-edit", "Umbenennen (F2)", self.rename, True),
                                     ("edit-delete", "Löschen (Entf)", self.trash, True)])
            a = m.addAction(theme_icon("document-open"), "Öffnen", self.open_selected)
            f = a.font()
            f.setBold(True)
            a.setFont(f)
            if "openwith" in items and one and not os.path.isdir(first):
                ow = m.addMenu(theme_icon("document-open"), "Öffnen mit")
                for name, icon, exe, _fid in desktop_apps_for(first)[:15]:
                    ow.addAction(theme_icon(icon, "application-x-executable"), name,
                                 lambda e=exe, p=first: launch_desktop_exec(e, p))
                ow.addSeparator()
                ow.addAction(theme_icon("document-open"), "Anderes Programm …", lambda: self.open_with(first))
            for e in custom_actions_for(self.cfg, sel):
                m.addAction(theme_icon(e.get("icon", ""), program_of(e["cmd"]), "application-x-executable"), e["name"],
                            lambda c=e["cmd"], p=list(sel): run_exec(c, p))
            self.image_menu(m, sel)
            self.archive_menu(m, sel)
            if one and os.path.isdir(first):
                if "newtab" in items:
                    m.addAction(theme_icon("tab-new"), "In neuem Tab öffnen", lambda: self.add_tab(first))
                if "newwindow" in items:
                    m.addAction(theme_icon("window-new"), "In neuem Fenster öffnen", lambda: self.new_window(first))
                if "pin" in items and first not in self.pinned():
                    m.addAction(theme_icon("window-pin"), "An Schnellzugriff anheften", lambda: self.pin(first))
                if "terminal" in items:
                    m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", lambda: self.open_terminal(first))
                if can_paste:
                    m.addAction(theme_icon("edit-paste"), "In diesen Ordner einfügen", lambda: self.paste(first))
            if "copypath" in items and one:
                m.addAction(theme_icon("edit-copy-path", "edit-copy"), "Als Pfad kopieren",
                            lambda: QGuiApplication.clipboard().setText(remote_url(first) or first))
            self.dolphin_menu(m, sel)
            if "properties" in items:
                m.addAction(theme_icon("document-properties"), "Eigenschaften", self.properties)
        else:
            view.clearSelection()
            self._ctx_button_row(m, [("edit-paste", "Einfügen (Strg+V)", self.paste, can_paste)])
            new = m.addMenu(theme_icon("list-add"), "Neu")
            self.fill_new_menu(new)
            view_m = m.addMenu(theme_icon("view-list-icons"), "Anzeigen")
            for a in self.view_actions.values():
                view_m.addAction(a)
            sort_m = m.addMenu(theme_icon("view-sort", "view-sort-ascending"), "Sortieren nach")
            for a in self.sort_actions.values():
                sort_m.addAction(a)
            sort_m.addSeparator()
            sort_m.addAction(self.act_asc)
            sort_m.addAction(self.act_desc)
            m.addMenu(self.group_menu)
            if self.undo_stack or self.redo_stack:
                m.addSeparator()
                if self.undo_stack:
                    m.addAction(theme_icon("edit-undo"), self.undo_label("Rückgängig", self.undo_stack), self.undo)
                if self.redo_stack:
                    m.addAction(theme_icon("edit-redo"), self.undo_label("Wiederholen", self.redo_stack), self.redo)
            m.addAction(theme_icon("view-refresh"), "Aktualisieren", self.refresh)
            if "terminal" in items:
                m.addAction(theme_icon("utilities-terminal"), "Im Terminal öffnen", self.open_terminal)
            if "properties" in items:
                m.addAction(theme_icon("document-properties"), "Eigenschaften", lambda: self.properties([self.current]))
        m.addSeparator()
        m.addAction(theme_icon("view-more-horizontal-symbolic", "view-more-symbolic", "overflow-menu"),
                    "Weitere Optionen anzeigen", lambda: QTimer.singleShot(0, lambda: self._ctx_more(view, pos)))
        show_menu_shortcuts(m, self.cfg["menuShortcuts"])
        m.exec(gpos)

    # ── Funktionen aus Dolphins Kontextmenü ──
    def dolphin_menu(self, m, sel):
        items = set(self.cfg["dolphinItems"].split(","))
        if not sel or not items:
            return
        first = sel[0]
        one = len(sel) == 1
        files = [p for p in sel if os.path.isfile(p)]
        added = []

        def act(*a):
            added.append(1)
            return m.addAction(*a)
        m.addSeparator()
        if "duplicate" in items and os.access(os.path.dirname(first.rstrip("/")) or "/", os.W_OK):
            act(theme_icon("edit-duplicate", "edit-copy"), "Duplizieren", self.duplicate)
        for key, label, move in (("copyto", "Kopieren nach", False), ("moveto", "Verschieben nach", True)):
            if key in items:
                sub = m.addMenu(theme_icon("go-jump" if move else "edit-copy", "folder"), label)
                self._fill_target_menu(sub, sel, move)
                added.append(1)
        if "share" in items:
            sub = QMenu("Teilen", m)
            sub.setIcon(theme_icon("document-share", "emblem-shared-symbolic", "send-to"))
            self._fill_share_menu(sub, files)
            if sub.actions():
                m.addMenu(sub)
                added.append(1)
        if "hide" in items:
            folder = os.path.dirname(first.rstrip("/"))
            hidden = self.proxy.hidden_names(folder)
            names = [os.path.basename(p.rstrip("/")) for p in sel]
            if all(n in hidden for n in names):
                act(theme_icon("view-visible", "visibility"), "Einblenden", lambda: self.set_hidden(sel, False))
            elif not all(n.startswith(".") for n in names):
                act(theme_icon("view-hidden", "hint"), "Ausblenden", lambda: self.set_hidden(sel, True))
        if "tags" in items and xattr_supported(first):
            sub = m.addMenu(theme_icon("rating", "starred-symbolic", "tag"), "Bewertung und Schlagwörter")
            cur = get_rating(first) if one else -1
            for n in range(6):
                a = sub.addAction(("★" * n + "☆" * (5 - n)) if n else "Keine Bewertung",
                                  lambda n=n: self.set_rating(sel, n))
                a.setCheckable(True)
                a.setChecked(cur == n)
            sub.addSeparator()
            sub.addAction(theme_icon("tag", "bookmark-new"), "Schlagwörter …", lambda: self.edit_tags(sel))
            added.append(1)
        if "compare" in items and len(files) == 2:
            act(theme_icon("kompare", "document-compare", "edit-find-replace"), "Dateien vergleichen",
                lambda: self.compare_files(files[0], files[1]))
        if "checksum" in items and one and os.path.isfile(first):
            act(theme_icon("document-encrypted", "security-high", "dialog-password"), "Prüfsumme berechnen …",
                lambda: ChecksumDialog(self, first).show())
        if "places" in items and one and os.path.isdir(first):
            act(theme_icon("bookmark-new", "list-add"), "Zu Orten hinzufügen", lambda: self.add_to_places(first))

    def duplicate(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        sel = self.selected_paths()
        jobs = []
        for p in sel:
            folder = os.path.dirname(p.rstrip("/"))
            name = os.path.basename(p.rstrip("/"))
            stem, ext = (name, "") if os.path.isdir(p) else os.path.splitext(name)
            dst = unique_path(folder, f"{stem} (Kopie){ext}")
            jobs.append((p, dst))
        if jobs:
            self.run_jobs(jobs, False)

    def _recent_targets(self):
        return [p for p in self.cfg["recentTargets"].split("|") if p and os.path.isdir(p)]

    def _remember_target(self, path):
        lst = [path] + [p for p in self._recent_targets() if p != path]
        self.cfg["recentTargets"] = "|".join(lst[:8])

    def _fill_target_menu(self, sub, sel, move):
        def go(target):
            self._remember_target(target)
            self.transfer(list(sel), target, move)
        recent = self._recent_targets()
        for p in recent:
            sub.addAction(theme_icon("folder"), title_for(p) if p == HOME else p.replace(HOME, "~", 1),
                          lambda p=p: go(p))
        if recent:
            sub.addSeparator()
        loc = QStandardPaths.writableLocation
        std = [("Persönlicher Ordner", HOME, "user-home"), ("Desktop", loc(QStandardPaths.DesktopLocation), "user-desktop"),
               ("Dokumente", loc(QStandardPaths.DocumentsLocation), "folder-documents"),
               ("Downloads", loc(QStandardPaths.DownloadLocation), "folder-download"),
               ("Bilder", loc(QStandardPaths.PicturesLocation), "folder-pictures"),
               ("Musik", loc(QStandardPaths.MusicLocation), "folder-music"),
               ("Videos", loc(QStandardPaths.MoviesLocation), "folder-videos")]
        for label, p, icon in std:
            if p and os.path.isdir(p) and (p == HOME or p != HOME):
                sub.addAction(theme_icon(icon, "folder"), label, lambda p=p: go(p))
        drives = [st.rootPath() for st in QStorageInfo.mountedVolumes()
                  if st.isValid() and st.isReady() and st.rootPath().startswith(("/mnt/", "/run/media/", "/media/"))]
        if drives:
            sub.addSeparator()
            for p in sorted(drives):
                sub.addAction(theme_icon("drive-harddisk"), os.path.basename(p) or p, lambda p=p: go(p))
        sub.addSeparator()

        def choose():
            from PySide6.QtWidgets import QFileDialog
            d = QFileDialog.getExistingDirectory(self, "Ziel wählen", self.current if os.path.isdir(self.current) else HOME)
            if d:
                go(d)
        sub.addAction(theme_icon("folder-open"), "Ordner wählen …", choose)

    def _fill_share_menu(self, sub, files):
        if not files:
            return
        kc = shutil.which("kdeconnect-cli")
        if kc:
            try:
                r = subprocess.run([kc, "-a", "--id-name-only"], capture_output=True, text=True, timeout=4)
                devices = [l.split(" ", 1) for l in r.stdout.splitlines() if " " in l]
            except (OSError, subprocess.SubprocessError):
                devices = []
            for dev_id, name in devices:
                sub.addAction(theme_icon("kdeconnect", "smartphone", "phone"), f"An {name} senden",
                              lambda d=dev_id: [run_detached([kc, "-d", d, "--share", f]) for f in files])
            if not devices:
                a = sub.addAction(theme_icon("kdeconnect", "smartphone"), "KDE Connect: kein Gerät erreichbar")
                a.setEnabled(False)
        xe = shutil.which("xdg-email")
        if xe:
            args = [xe]
            for f in files:
                args += ["--attach", f]
            sub.addAction(theme_icon("mail-message-new", "mail-send"), "Per E-Mail senden", lambda: run_detached(args))

    def set_hidden(self, paths, hide):
        by_dir = {}
        for p in paths:
            by_dir.setdefault(os.path.dirname(p.rstrip("/")), []).append(os.path.basename(p.rstrip("/")))
        for folder, names in by_dir.items():
            f = os.path.join(folder, ".hidden")
            cur = []
            try:
                cur = [l.rstrip("\n") for l in open(f, errors="replace") if l.strip()]
            except OSError:
                pass
            new = (cur + [n for n in names if n not in cur]) if hide else [n for n in cur if n not in names]
            try:
                if new:
                    Path(f).write_text("\n".join(new) + "\n")
                elif os.path.exists(f):
                    os.remove(f)
            except OSError as e:
                neo_warning(self, APP_NAME, f"Ausblenden nicht möglich:\n\n{e}")
                return
        self.proxy._hidden_cache.clear()
        refilter(self.proxy)
        self.update_status()

    def unhide_dialog(self):
        names = sorted(self.proxy.hidden_names(self.current))
        from PySide6.QtWidgets import QInputDialog
        item, ok = QInputDialog.getItem(self, "Einblenden", "Welches Element wieder einblenden?",
                                        ["Alle"] + names, 0, False)
        if ok and item:
            targets = names if item == "Alle" else [item]
            self.set_hidden([os.path.join(self.current, n) for n in targets], False)

    def set_rating(self, paths, stars):
        for p in paths:
            try:
                if stars:
                    os.setxattr(p, "user.baloo.rating", str(stars * 2).encode())
                else:
                    os.removexattr(p, "user.baloo.rating")
            except OSError:
                pass
        self.update_preview()
        self._refresh_cols()

    def edit_tags(self, paths):
        from PySide6.QtWidgets import QInputDialog
        cur = get_tags(paths[0])
        text, ok = QInputDialog.getText(self, "Schlagwörter", "Schlagwörter (mit Komma trennen):", text=", ".join(cur))
        if not ok:
            return
        tags = [t.strip() for t in text.split(",") if t.strip()]
        for p in paths:
            try:
                if tags:
                    os.setxattr(p, "user.xdg.tags", ",".join(tags).encode())
                else:
                    os.removexattr(p, "user.xdg.tags")
            except OSError as e:
                if tags:
                    neo_warning(self, APP_NAME, f"Schlagwörter nicht möglich:\n\n{e}")
                    return
        self.update_preview()
        self._refresh_cols()

    def _refresh_cols(self):
        """Bewertung/Schlagwörter neu zeichnen (werden direkt gelesen, kein Zwischenspeicher)."""
        try:
            self.details.viewport().update()
            self.view().viewport().update()
        except (RuntimeError, AttributeError):
            pass

    def compare_files(self, a, b):
        for tool in ("kompare", "meld", "kdiff3"):
            exe = shutil.which(tool)
            if exe:
                run_detached([exe, a, b])
                return
        DiffDialog(self, a, b).show()

    def add_to_places(self, path):
        """Ordner in die KDE-Orte (user-places.xbel) aufnehmen – erscheint auch in Dolphin und Dateidialogen."""
        url = remote_url(path) or QUrl.fromLocalFile(path).toString()
        ok = add_kde_place(os.path.basename(path.rstrip("/")) or path, url)
        if not is_network(path):
            self.pin(path)
        self.status.setText("Zu den Orten hinzugefügt" if ok else "Zum Schnellzugriff hinzugefügt")

    def _ctx_more(self, view, pos):
        self.context_menu(view, pos, classic=True)

    def about(self):
        QMessageBox.about(self, f"Über {APP_NAME}",
                          f"<b>{APP_NAME} {VERSION}</b><br>Dateimanager im Stil des Windows-11-Explorers für KDE Plasma."
                          "<br><br>© 2026 RembrandtZ4 – GPL-3.0<br>"
                          "<a href='https://github.com/RembrandtZ4/Neo-Explorer'>github.com/RembrandtZ4/Neo-Explorer</a>")

    # ── Ereignisse ──
    def eventFilter(self, obj, ev):
        t = ev.type()
        if self.frameless and t in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) \
                and isinstance(obj, QWidget) and obj.window() is self:
            gpos = ev.globalPosition().toPoint()
            edges = self._resize_edges(gpos)
            if t == QEvent.MouseMove and not ev.buttons():
                shapes = {Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor,
                          Qt.TopEdge: Qt.SizeVerCursor, Qt.BottomEdge: Qt.SizeVerCursor,
                          Qt.LeftEdge | Qt.TopEdge: Qt.SizeFDiagCursor, Qt.RightEdge | Qt.BottomEdge: Qt.SizeFDiagCursor,
                          Qt.RightEdge | Qt.TopEdge: Qt.SizeBDiagCursor, Qt.LeftEdge | Qt.BottomEdge: Qt.SizeBDiagCursor}
                shape = shapes.get(edges)
                if shape is not None:
                    self.setCursor(shape)
                    self._edge_cursor = True
                elif getattr(self, "_edge_cursor", False):
                    self.unsetCursor()
                    self._edge_cursor = False
            elif t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and edges:
                self.windowHandle().startSystemResize(edges)
                return True
            elif obj is getattr(self, "tabstrip", None) and ev.button() == Qt.LeftButton:
                if t == QEvent.MouseButtonDblClick:
                    self.toggle_maximized()
                else:
                    self.windowHandle().startSystemMove()
                return True
        if hasattr(self, "tabbar") and obj is self.tabbar and self.cfg["tabDragOut"]:
            if t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton:
                self._tab_press = (self.tabbar.tabAt(ev.position().toPoint()), ev.position().toPoint())
            elif t == QEvent.MouseButtonRelease:
                self._tab_press = None
            elif t == QEvent.MouseMove and ev.buttons() & Qt.LeftButton and getattr(self, "_tab_press", None):
                i, _start = self._tab_press
                y = ev.position().toPoint().y()
                if i >= 0 and self.tabbar.count() > 1 and (y < -40 or y > self.tabbar.height() + 40):
                    self._tab_press = None
                    tid = self.tabbar.tabData(i)
                    st = self.tab_states.get(tid)
                    path = st["path"] if st else HOME
                    # Ziehen im Tab-Leisten-Code beenden, bevor der Tab verschwindet
                    from PySide6.QtGui import QMouseEvent
                    rel = QMouseEvent(QEvent.MouseButtonRelease, ev.position(), ev.globalPosition(),
                                      Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
                    QApplication.sendEvent(self.tabbar, rel)
                    QTimer.singleShot(0, lambda t=tid, p=path: (self.close_tab(self._tab_index(t)), self.new_window(p)))
                    return True
        if t == QEvent.Resize and getattr(self, "view_mode", "") == "content" and hasattr(self, "icons") \
                and obj is self.icons.viewport():
            QTimer.singleShot(0, lambda: self.icons.setGridSize(QSize(max(400, self.icons.viewport().width() - 4), 66)))
        if t == QEvent.Polish and isinstance(obj, QMenu):
            round_menu(obj)
            return False
        if t == QEvent.Show and isinstance(obj, QMenu) and self.glass and self.cfg["glassMenus"] and self.cfg["glassBlur"]:
            QTimer.singleShot(0, lambda o=obj: set_kde_blur(o, True, 8))
            return False
        if t == QEvent.Wheel and ev.modifiers() & Qt.ControlModifier and self.current != THIS_PC:
            dy = ev.angleDelta().y()
            res = getattr(self, "results", None)
            views = [getattr(self, "details", None), getattr(self, "icons", None)]
            if res is not None:
                views += [res.tree, res.grid]
            if any(v is not None and obj is v.viewport() for v in views):
                if dy:
                    self.zoom_step(dy > 0)
                return True
            for key in ("timeline", "gallery"):
                w = getattr(self, "_special", {}).get(key)
                if w is not None and obj is w.list_view.viewport():
                    if dy:
                        w.zoom(dy > 0)
                    return True
        if t in (QEvent.DragLeave, QEvent.Drop) and isinstance(obj, QWidget) and obj.window() is self:
            self.hide_drag_hint()
        if hasattr(self, "sidebar") and obj is self.sidebar.viewport() and t == QEvent.DragLeave:
            self._sidebar_drag_stop()
            self._sync_sidebar(scroll=False)
            return False
        if t in (QEvent.DragEnter, QEvent.DragMove) and self._is_file_viewport(obj):
            return self._file_drag_move(obj, ev)
        if t == QEvent.Drop and self._is_file_viewport(obj):
            # Ablegen selbst erledigen statt Qt zu überlassen: Kommt das Ziehen aus derselben Liste und ist die
            # Aktion „Verschieben“, versucht Qt sonst die Kacheln intern umzusetzen und legt gar nichts ab
            self._drop_hover = None
            obj.update()
            self.hide_drag_hint()
            v = self._view_of(obj)
            md = ev.mimeData()
            if v is None or not can_accept_drop(md) or self.current in VIRTUAL or self.current == THIS_PC:
                return False
            target = self.current
            idx = v.indexAt(ev.position().toPoint())
            if idx.isValid():
                p = self.fs.filePath(self.proxy.mapToSource(idx.siblingAtColumn(0)))
                if os.path.isdir(p):
                    target = p
            if md.hasUrls() and any(u.isLocalFile() and os.path.abspath(u.toLocalFile()) == os.path.abspath(target)
                                    for u in md.urls()):
                ev.ignore()
                return True
            action = self.drop_action_for(md, target)
            if BAND_DEBUG:
                print(f"[rahmen] Ablegen auf {target} ({action})", flush=True)
            ok = self.handle_drop(md, target)
            if ok is not False:
                ev.setDropAction(action if ev.possibleActions() & action else Qt.CopyAction)
                ev.accept()
            else:
                ev.ignore()
            return True
        if t in (QEvent.MouseButtonPress, QEvent.MouseMove) and self._is_file_viewport(obj, own_drag=True):
            if self._own_drag_mouse(obj, ev):
                return True
        if hasattr(self, "sidebar") and obj is self.sidebar.viewport() and t in (QEvent.DragEnter, QEvent.DragMove, QEvent.Drop):
            it = self.sidebar.itemAt(ev.position().toPoint())
            path = it.data(0, Qt.UserRole) if it is not None else None
            ok = can_accept_drop(ev.mimeData()) and isinstance(path, str) and path != THIS_PC and os.path.isdir(path)
            if t == QEvent.Drop:
                if ok:
                    self.handle_drop(ev.mimeData(), path)
                    ev.setDropAction(self.drop_action_for(ev.mimeData(), path) if ev.possibleActions()
                                     & self.drop_action_for(ev.mimeData(), path) else Qt.CopyAction)
                    ev.accept()
                else:
                    ev.ignore()
                self._sidebar_drag_stop()
                QTimer.singleShot(0, lambda: self._sync_sidebar(scroll=False))
                return True
            self._sidebar_drag_track(ev.position().toPoint(), it)
            if ok or (t == QEvent.DragEnter and can_accept_drop(ev.mimeData())):
                if ok and it is not None:
                    self.sidebar.blockSignals(True)
                    self.sidebar.clearSelection()
                    it.setSelected(True)              # Ziel hervorheben (ohne Bildlauf-Sprung)
                    self.sidebar.blockSignals(False)
                if ok:
                    action = self.drop_action_for(ev.mimeData(), path)
                    if not (ev.possibleActions() & action):
                        action = Qt.CopyAction if ev.possibleActions() & Qt.CopyAction else ev.proposedAction()
                    ev.setDropAction(action)
                    ev.accept()
                    self.show_drag_hint(action, path, self.sidebar.viewport(), ev.position().toPoint())
                else:
                    ev.acceptProposedAction()
                    self.hide_drag_hint()
            else:
                ev.ignore()
                self.hide_drag_hint()
            return True
        if (t in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick) and hasattr(self, "sidebar")
                and obj is self.sidebar.viewport()):
            pos = ev.position().toPoint()
            it = self.sidebar.itemAt(pos)
            if it is not None:                      # Klick in die Einrückung links vom Pfeil: nichts tun
                depth = item_depth(self.sidebar.indexFromItem(it))
                if depth and pos.x() < self.sidebar.visualItemRect(it).left() + 14 * depth - 2:
                    return True
        if (t == QEvent.MouseButtonPress and ev.button() == Qt.LeftButton and hasattr(self, "sidebar")
                and obj is self.sidebar.viewport()):
            pos = ev.position().toPoint()
            it = self.sidebar.itemAt(pos)
            if it is not None and (it.data(0, TREE_ROLE) or it.data(0, NET_ROLE)) and it.childCount() > 0:
                idx = self.sidebar.indexFromItem(it)
                r = chevron_rect(self.sidebar.visualItemRect(it), item_depth(idx))
                if r.adjusted(-3, 0, 3, 0).contains(pos):
                    it.setExpanded(not it.isExpanded())
                    return True
        if t == QEvent.MouseButtonPress and ev.button() in (Qt.BackButton, Qt.ForwardButton):
            w = obj if isinstance(obj, QWidget) else None
            if w is not None and w.window() is self:
                (self.go_back if ev.button() == Qt.BackButton else self.go_forward)()
                return True
        if t == QEvent.MouseButtonRelease and ev.button() in (Qt.BackButton, Qt.ForwardButton):
            w = obj if isinstance(obj, QWidget) else None
            if w is not None and w.window() is self:
                return True
        views = [v for v in (getattr(self, "details", None), getattr(self, "icons", None)) if v is not None]
        if t == QEvent.KeyPress and obj in views:
            if ev.key() == Qt.Key_Escape and obj.state() != QAbstractItemView.EditingState and self.cancel_cut():
                return True
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and obj.state() != QAbstractItemView.EditingState:
                self.open_selected()
                return True
        elif t == QEvent.MouseButtonRelease and ev.button() == Qt.MiddleButton:
            if obj is getattr(self, "tabbar", None):
                i = self.tabbar.tabAt(ev.position().toPoint())
                if i >= 0:
                    self.close_tab(i)
                    return True
            for v in views:
                if obj is v.viewport():
                    idx = v.indexAt(ev.position().toPoint())
                    if idx.isValid():
                        path = self.fs.filePath(self.proxy.mapToSource(idx))
                        if os.path.isdir(path):
                            self.add_tab(path, activate=False)
                            return True
            if hasattr(self, "sidebar") and obj is self.sidebar.viewport():
                it = self.sidebar.itemAt(ev.position().toPoint())
                if it is not None:
                    if it.data(0, NET_ROLE):
                        self.connect_network(it.data(0, NET_ROLE), new_tab=True)
                    elif it.data(0, Qt.UserRole) and os.path.isdir(it.data(0, Qt.UserRole)):
                        self.add_tab(it.data(0, Qt.UserRole), activate=False)
                    return True
        return super().eventFilter(obj, ev)

    def showEvent(self, e):
        super().showEvent(e)
        if self.glass and self.cfg["glassBlur"]:
            self._blur_key = None
            QTimer.singleShot(0, self._apply_blur_region)
        if getattr(self, "_drives_dirty", False):         # im Hintergrund geparkt, während sich Laufwerke änderten
            self._drives_dirty = False
            QTimer.singleShot(0, self._drives_changed)

    def _apply_blur_region(self):
        radius = 0 if (self.isMaximized() or self.isFullScreen()) else self.corner
        key = (self.width(), self.height(), radius)
        if key == getattr(self, "_blur_key", None):
            return
        self._blur_key = key
        set_kde_blur(self, True, radius)

    def resizeEvent(self, e):
        t = getattr(self, "_toast", None)
        try:
            if t is not None and t.isVisible():
                t.place()
        except RuntimeError:
            pass
        super().resizeEvent(e)
        if not (self.glass and self.cfg["glassBlur"]):
            return
        if QGuiApplication.platformName() == "wayland":
            # unter Wayland kostet das fast nichts – gleich mit der neuen Größe setzen, kein Nachlaufen
            self._apply_blur_region()
            return
        if getattr(self, "_blur_timer", None) is None:          # X11: Eigenschaft setzen, aber gebündelt
            self._blur_timer = QTimer(self)
            self._blur_timer.setSingleShot(True)
            self._blur_timer.setInterval(16)
            self._blur_timer.timeout.connect(self._apply_blur_region)
        self._blur_timer.start()

    def closeEvent(self, e):
        if self.engine.busy():
            r = neo_question(self, APP_NAME, "Es werden noch Dateien übertragen.\n\nAbbrechen und schließen?")
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.engine.cancel(everything=True)
            self.engine.wait(5000)
        self.results.shutdown()
        for j in getattr(self, "trash_jobs", []):
            j.wait(60000)                        # Löschen im Hintergrund noch zu Ende bringen
        if getattr(self, "secondary", False):
            # zusätzliches Fenster: Tabs, Größe usw. des Hauptfensters nicht überschreiben
            super().closeEvent(e)
            QTimer.singleShot(0, park_check)
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("headerState", self._global_header if self.cfg["folderViews"]
                               else self.details.header().saveState())
        sizes = self.splitter.sizes()
        if self.preview.isVisible() and len(sizes) == 3 and sizes[2] >= 160:
            self.cfg["previewWidth"] = int(sizes[2])
        elif len(sizes) == 3:
            sizes[2] = self.cfg["previewWidth"]          # ausgeblendet: zuletzt genutzte Breite merken, nicht 0
        self.settings.setValue("splitter", sizes)
        tabs = [self.tab_states[self.tabbar.tabData(i)]["path"] for i in range(self.tabbar.count())]
        self.cfg["tabs"] = [p for p in tabs if p == THIS_PC or not is_network(p)] or [HOME]
        self.settings.setValue("currentTab", self.tabbar.currentIndex())
        if self.cfg["keepRunning"] and not getattr(QApplication.instance(), "_quitting", False):
            # unsichtbar bereithalten statt beenden – das nächste Fenster ist dann sofort da
            e.ignore()
            self.hide()
            self._parked = True
            QTimer.singleShot(0, park_check)
            return
        super().closeEvent(e)
        QTimer.singleShot(0, park_check)


# ── Einstellungen sichern, übertragen, Profile ────────────────────────────────

STATE_KEYS = {"geometry", "headerState", "splitter", "currentTab", "tabs", "activeProfile"}
CONF_DIR = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "neoexplorer"
PROFILE_DIR = CONF_DIR / "profile"
BACKUP_DIR = CONF_DIR / "sicherungen"


def _enc(v):
    if isinstance(v, (QByteArray, bytes, bytearray)):
        return {"__bytes__": base64.b64encode(bytes(v)).decode()}
    if isinstance(v, (list, tuple)):
        return [_enc(x) for x in v]
    if isinstance(v, dict):
        return {k: _enc(x) for k, x in v.items()}
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    return str(v)


def _dec(v):
    if isinstance(v, dict) and "__bytes__" in v:
        return QByteArray(base64.b64decode(v["__bytes__"]))
    if isinstance(v, list):
        return [_dec(x) for x in v]
    return v


def settings_snapshot(cfg, views=True, extra=True):
    """Alle Einstellungen als lesbares Wörterbuch: Optionen, Ansicht je Ordner, weitere (Kontextmenü usw.)."""
    st = cfg.s
    st.sync()
    data = {"app": APP_NAME, "format": 1, "version": VERSION,
            "created": QDateTime.currentDateTime().toString(Qt.ISODate), "options": {}}
    for k in DEFAULTS:
        if k in STATE_KEYS:
            continue
        data["options"][k] = _enc(cfg[k])
    if views:
        st.beginGroup("folderview2")
        data["folderViews"] = {k: _enc(st.value(k)) for k in st.allKeys()}
        st.endGroup()
    if extra:
        data["extra"] = {k: _enc(st.value(k)) for k in st.allKeys()
                         if "/" not in k and k not in DEFAULTS and k not in STATE_KEYS}
        for k in st.allKeys():                       # weitere Gruppen (z. B. eigene Kontextmenü-Einträge)
            g = k.split("/", 1)[0]
            if "/" in k and g != "folderview2":
                data["extra"][k] = _enc(st.value(k))
    return data


def _fit_value(key, value):
    """Werte von einem anderen Rechner anpassen: fehlende Ordner überspringen, Typ wie in den Vorgaben."""
    d = DEFAULTS[key]
    v = _dec(value)
    try:
        if isinstance(d, bool):
            v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")
        elif isinstance(d, int):
            v = int(v)
        elif isinstance(d, float):
            v = float(v)
    except (TypeError, ValueError):
        return None
    if key == "startFolder" and v and not os.path.isdir(os.path.expanduser(str(v))):
        return None
    return v


def settings_apply(cfg, data, options=True, views=True, extra=True, replace_views=False):
    st = cfg.s
    n = 0
    if options:
        for k, v in (data.get("options") or {}).items():
            if k in DEFAULTS and k not in STATE_KEYS:
                v = _fit_value(k, v)
                if v is not None:
                    cfg[k] = v
                    n += 1
    if views and "folderViews" in data:
        if replace_views:
            st.remove("folderview2")
        for k, v in data["folderViews"].items():
            st.setValue("folderview2/" + k, _dec(v))
            n += 1
    if extra:
        for k, v in (data.get("extra") or {}).items():
            st.setValue(k, _dec(v))
            n += 1
    st.sync()
    return n


def read_settings_file(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "options" not in data:
        raise ValueError("Keine Neo-Explorer-Einstellungsdatei")
    return data


def write_settings_file(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def backup_settings(cfg, why="vor-import"):
    """Alten Stand sichern, bevor etwas überschrieben wird (es bleiben die letzten 15 Sicherungen)."""
    f = BACKUP_DIR / f"{why}-{QDateTime.currentDateTime().toString('yyyy-MM-dd_HH-mm-ss')}.neoexplorer.json"
    write_settings_file(f, settings_snapshot(cfg))
    old = sorted(BACKUP_DIR.glob("*.neoexplorer.json"), key=lambda p: p.stat().st_mtime)
    for p in old[:-15]:
        try:
            p.unlink()
        except OSError:
            pass
    return f


def _profile_file(name):
    safe = re.sub(r'[/\\:*?"<>|]+', "_", name).strip() or "Profil"
    return PROFILE_DIR / f"{safe}.json"


def list_profiles():
    out = []
    for f in sorted(PROFILE_DIR.glob("*.json"), key=lambda p: p.stem.lower()):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            out.append((d.get("profile") or f.stem, f, bool(d.get("withViews"))))
        except (OSError, ValueError):
            continue
    return out


def save_profile(cfg, name, with_views=False):
    data = settings_snapshot(cfg, views=with_views, extra=False)
    data.update(profile=name, withViews=with_views)
    write_settings_file(_profile_file(name), data)


def activate_profile(cfg, name):
    for pname, f, _v in list_profiles():
        if pname == name:
            data = read_settings_file(f)
            settings_apply(cfg, data, views=bool(data.get("withViews")), extra=False, replace_views=True)
            cfg["activeProfile"] = name
            cfg.s.sync()
            return True
    return False


def reload_all_windows():
    for w in explorers():
        try:
            w.apply_settings()
            if hasattr(w, "set_view_mode"):
                w.load_tab(w.tabbar.currentIndex())
        except Exception:  # noqa: BLE001
            pass


def settings_cli(argv):
    """neoexplorer --export DATEI | --import DATEI [--ohne-ansichten] | --profile | --profil NAME (ohne Fenster)."""
    cfg = Config()

    def arg_after(flag):
        for i, a in enumerate(argv):
            if a == flag and i + 1 < len(argv):
                return argv[i + 1]
            if a.startswith(flag + "="):
                return a.split("=", 1)[1]
        return None
    views = "--ohne-ansichten" not in argv
    if any(a == "--export" or a.startswith("--export=") for a in argv):
        target = arg_after("--export") or "neoexplorer-einstellungen.neoexplorer.json"
        write_settings_file(target, settings_snapshot(cfg, views=views))
        print(f"Einstellungen exportiert: {os.path.abspath(target)}")
        return 0
    if any(a == "--import" or a.startswith("--import=") for a in argv):
        src = arg_after("--import")
        try:
            data = read_settings_file(src)
        except (OSError, ValueError, TypeError) as e:
            print(f"Import fehlgeschlagen: {e}", file=sys.stderr)
            return 1
        b = backup_settings(cfg)
        settings_apply(cfg, data, views=views)
        print(f"Einstellungen übernommen (alter Stand gesichert: {b})")
        _notify_reload()
        return 0
    if "--profile" in argv:
        act = cfg["activeProfile"]
        for name, _f, _v in list_profiles():
            print(("* " if name == act else "  ") + name)
        return 0
    return None


def _notify_reload():
    busctl = shutil.which("busctl")
    if busctl:
        subprocess.run([busctl, "--user", "--timeout=3", "call", BUS_NAME, "/", BUS_NAME, "Reload"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=4)


def take_profile_arg(args):
    """--profil NAME bzw. --profil=NAME aus den Argumenten nehmen."""
    rest, name, skip = [], None, False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "--profil" and i + 1 < len(args):
            name, skip = args[i + 1], True
        elif a.startswith("--profil="):
            name = a.split("=", 1)[1]
        else:
            rest.append(a)
    return name, rest


def explorers():
    return [w for w in QApplication.topLevelWidgets() if isinstance(w, Explorer)]


def park_check():
    """Alle Fenster zu und Bereithalten aus → beenden; sonst Speicher etwas entlasten."""
    app = QApplication.instance()
    if any(w.isVisible() for w in explorers()):
        return
    if not Config()["keepRunning"] or getattr(app, "_quitting", False):
        app.quit()
        return
    for w in explorers():
        try:
            w.thumbs.entries.clear()            # Vorschaubilder geben wir frei, Symbole bleiben im Speicher
        except Exception:  # noqa: BLE001
            pass


def quit_all():
    app = QApplication.instance()
    app._quitting = True
    for w in explorers():
        w.close()
    app.quit()


def show_for_args(args):
    """Aufruf mit Kommandozeilen-Argumenten (auch über D-Bus von einem zweiten Start) – Fenster sofort zeigen.
    Ein unsichtbar bereitgehaltenes Fenster wird wiederverwendet."""
    prof, args = take_profile_arg(list(args))
    if prof:
        cfg = Config()
        if prof != cfg["activeProfile"] and any(n == prof for n, _f, _v in list_profiles()):
            backup_settings(cfg, "vor-profilwechsel")
        if activate_profile(cfg, prof):
            reload_all_windows()
    start, net, select = parse_args(args)
    w = show_location(start, select)
    if net:
        w.connect_network(net)
    return w


_SPARE_PENDING = [False]


def ensure_spare(delay=2500):
    """Ein unsichtbares Ersatzfenster im Leerlauf vorbauen, damit das nächste Fenster sofort da ist –
    auch wenn schon eines offen ist (sonst wurde dann jedes Mal neu gebaut)."""
    if _SPARE_PENDING[0]:
        return

    def build():
        _SPARE_PENDING[0] = False
        app = QApplication.instance()
        cfg = Config()
        if getattr(app, "_quitting", False) or not (cfg["keepRunning"] and cfg["spareWindow"]):
            return
        if any(getattr(w, "_parked", False) and not w.isVisible() for w in explorers()):
            return
        try:
            w = Explorer(None)
            WINDOWS.append(w)
            w.destroyed.connect(lambda *_: WINDOWS.remove(w) if w in WINDOWS else None)
            w._parked = True
            park_check()
        except Exception:  # noqa: BLE001
            pass
    _SPARE_PENDING[0] = True
    QTimer.singleShot(delay, build)


def show_location(start, select=None):
    """Ordner zeigen (select = darin markieren) – ein unsichtbar bereitgehaltenes Fenster wird wiederverwendet."""
    parked = next((w for w in explorers() if getattr(w, "_parked", False) and not w.isVisible()), None)
    ensure_spare()                               # Ersatz für das jetzt verbrauchte bzw. neu gebaute Fenster
    if parked is not None:
        w = parked
        w._parked = False
        try:
            while w.tabbar.count() > 1:
                w.close_tab(w.tabbar.count() - 1)
        except Exception:  # noqa: BLE001
            pass
        w.navigate(start or w.start_location())
        w.show()
        w.raise_()
        w.activateWindow()
        if select:
            w.reveal_file(select)
    else:
        w = open_window(start, select)
    return w


def parse_args(args):
    start, net, select = None, None, None
    for arg in args:
        if arg.startswith("-"):
            continue
        if arg.rstrip("/") in ("computer:", "computer:/") or arg == THIS_PC:
            start = THIS_PC
            break
        if arg in VIRTUAL or arg.rstrip("/") in ("trash:", "recent:"):
            start = TRASH if arg.startswith("trash:") else RECENT if arg.startswith("recent:") else arg
            break
        if arg.split(":", 1)[0] in NET_SCHEMES and "://" in arg:
            net = arg
            break
        p = QUrl(arg).toLocalFile() if arg.startswith("file://") else os.path.expanduser(arg)
        if os.path.isfile(p):
            select = os.path.abspath(p)
            p = os.path.dirname(p)
        if os.path.isdir(p):
            start = os.path.abspath(p)
            break
    return start, net, select


def register_instance():
    """Eigene D-Bus-Adresse, über die ein zweiter Start sein Fenster an dieses Programm abgibt."""
    try:
        from PySide6.QtCore import ClassInfo, Slot
        from PySide6.QtDBus import QDBusAbstractAdaptor, QDBusConnection
    except Exception:  # noqa: BLE001
        return False

    @ClassInfo({"D-Bus Interface": BUS_NAME})
    class Instance(QDBusAbstractAdaptor):
        @Slot("QStringList")
        def Open(self, args):
            QTimer.singleShot(0, lambda a=list(args): show_for_args(a))

        @Slot()
        def Quit(self):
            QTimer.singleShot(0, quit_all)

        @Slot()
        def Reload(self):
            QTimer.singleShot(0, reload_all_windows)

    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    holder = QObject(QApplication.instance())
    holder._inst = Instance(holder)
    if not bus.registerObject("/", holder):
        return False
    return bus.registerService(BUS_NAME)


AUTOSTART_FILE = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / "neoexplorer-hintergrund.desktop"


def sync_autostart(on):
    try:
        if on:
            AUTOSTART_FILE.parent.mkdir(parents=True, exist_ok=True)
            AUTOSTART_FILE.write_text("[Desktop Entry]\nType=Application\nName=Neo Explorer (Hintergrund)\n"
                                      "Exec=neoexplorer --hintergrund\nIcon=system-file-manager\nNoDisplay=true\n"
                                      "X-KDE-autostart-phase=2\n")
        elif AUTOSTART_FILE.exists():
            AUTOSTART_FILE.unlink()
    except OSError:
        pass


def qcolor(v):
    """QColor aus #rrggbb oder rgba(r,g,b,a) – QColor selbst versteht die CSS-Schreibweise nicht."""
    if isinstance(v, str) and v.startswith("rgba("):
        r, g, b, a = [x.strip() for x in v[5:-1].split(",")]
        c = QColor(int(r), int(g), int(b))
        c.setAlphaF(float(a))
        return c
    if v == "transparent":
        return QColor(0, 0, 0, 0)
    return QColor(v)


def make_palette(c, light):
    p = QPalette()
    col = qcolor
    p.setColor(QPalette.Window, col(c["window"]))
    p.setColor(QPalette.WindowText, col(c["text"]))
    p.setColor(QPalette.Base, col(c["base"]))
    p.setColor(QPalette.AlternateBase, col(c["bar"]))
    p.setColor(QPalette.Text, col(c["text"]))
    p.setColor(QPalette.Button, col(c["button"]))
    p.setColor(QPalette.ButtonText, col(c["text"]))
    p.setColor(QPalette.Highlight, col(c["accentStrong"]))
    p.setColor(QPalette.HighlightedText, col("#ffffff"))
    p.setColor(QPalette.ToolTipBase, col(c["menu"]))
    p.setColor(QPalette.ToolTipText, col(c["text"]))
    p.setColor(QPalette.PlaceholderText, col(c["textDim"]))
    p.setColor(QPalette.Mid, col(c["fieldBorder"]))
    p.setColor(QPalette.Link, col("#2f6fb0" if light else "#aac3e1"))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, col(c["textOff"]))
    return p


def _local(uri):
    return QUrl(uri).toLocalFile() if uri.startswith("file://") else os.path.expanduser(uri)


WINDOWS = []                                     # zusätzlich geöffnete Fenster (über D-Bus)


def open_window(folder=None, select=None):
    w = Explorer(folder)
    WINDOWS.append(w)
    w.destroyed.connect(lambda *_: WINDOWS.remove(w) if w in WINDOWS else None)
    w.show()
    w.raise_()
    w.activateWindow()
    if select:
        w.reveal_file(select)
    return w


def _fm1_show(targets):
    """(Ordner, Markieren) zeigen: das erste im bereitgehaltenen Fenster (falls da), weitere in eigenen Fenstern.
    Bei ShowItems wird immer der übergeordnete Ordner geöffnet und das Element markiert – auch wenn es selbst
    ein Ordner ist (sonst würde man hineinspringen statt ihn zu zeigen)."""
    for i, (folder, select) in enumerate(targets):
        try:
            vis = [w for w in explorers() if w.isVisible()]
            if i == 0 and Config()["fm1Target"] == "tab" and vis:
                # als neuer Tab im zuletzt benutzten Fenster – das ist ohnehin sofort da
                aw = QApplication.activeWindow()
                w = aw if aw in vis else vis[-1]
                w.add_tab(folder)
                w.raise_()
                w.activateWindow()
                if select:
                    w.reveal_file(select)
            elif i == 0:
                show_location(folder, select)
            else:
                open_window(folder, select)
        except Exception:  # noqa: BLE001
            pass


def register_file_manager():
    """Die Schnittstelle org.freedesktop.FileManager1 anbieten. Darüber öffnen Browser („In Ordner anzeigen“),
    Plasma und andere Programme den Dateimanager – sonst startet dafür immer Dolphin."""
    try:
        from PySide6.QtCore import ClassInfo, Slot
        from PySide6.QtDBus import QDBusAbstractAdaptor, QDBusConnection
    except Exception:
        return False

    @ClassInfo({"D-Bus Interface": "org.freedesktop.FileManager1"})
    class FileManager1(QDBusAbstractAdaptor):
        # Sofort antworten und das Fenster erst danach öffnen: Der Aufrufer (Browser, Player …) wartet sonst, bis
        # das ganze Fenster gebaut ist. Wie beim zweiten Start wird ein bereitgehaltenes Fenster wiederverwendet.
        @Slot("QStringList", str)
        def ShowFolders(self, uris, _startup_id):
            paths = [os.path.abspath(_local(u)) for u in uris]
            QTimer.singleShot(0, lambda: _fm1_show([(p, None) for p in paths if os.path.isdir(p)]))

        @Slot("QStringList", str)
        def ShowItems(self, uris, _startup_id):
            done, items = set(), []
            for u in uris:
                p = os.path.abspath(_local(u))
                parent = os.path.dirname(p)
                if parent in done or not os.path.isdir(parent):
                    continue
                done.add(parent)
                items.append((parent, p))
            QTimer.singleShot(0, lambda: _fm1_show(items))

        @Slot("QStringList", str)
        def ShowItemProperties(self, uris, startup_id):
            self.ShowItems(uris, startup_id)

    bus = QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    holder = QObject(QApplication.instance())
    holder._fm1 = FileManager1(holder)
    if not bus.registerObject("/org/freedesktop/FileManager1", holder):
        return False
    return bus.registerService("org.freedesktop.FileManager1")


def main():
    rc = settings_cli(sys.argv[1:])
    if rc is not None:
        sys.exit(rc)
    try:
        cfg = Config()
        wayland_blur = cfg["glassBackend"] == "wayland" and kwindoweffects() is not None
        if (cfg["glass"] and cfg["glassBlur"] and not wayland_blur and "QT_QPA_PLATFORM" not in os.environ
                and os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY")
                and ctypes.util.find_library("X11") and ctypes.util.find_library("xcb-cursor")):
            os.environ["QT_QPA_PLATFORM"] = "xcb"   # Unschärfe über XWayland (Rückfall)
            os.environ["NEO_SET_XCB"] = "1"
    except Exception:  # noqa: BLE001
        pass
    QApplication.setApplicationName(APP_ID)
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    if os.environ.pop("NEO_SET_XCB", None):
        # Qt hat die Plattform gelesen – gestartete Programme sollen wieder normal unter Wayland laufen
        os.environ.pop("QT_QPA_PLATFORM", None)
    app.setStyle("Fusion")
    app._fader = ScrollFader(app)
    fm1 = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "dbus-1/services/org.freedesktop.FileManager1.service"
    try:
        wanted = "neoexplorer" in fm1.read_text()       # nur, wenn Neo Explorer Standard-Dateimanager ist
    except OSError:
        wanted = False
    served = register_file_manager() if wanted or "--dbus" in sys.argv[1:] else False
    cfg = Config()
    keep = bool(cfg["keepRunning"])
    app.setQuitOnLastWindowClosed(False)          # Beenden regelt park_check / quit_all
    sync_autostart(keep and bool(cfg["autostartBackground"]))
    if keep:
        register_instance()
    if "--dbus" in sys.argv[1:]:                 # von D-Bus gestartet: Fenster öffnet erst der Aufruf
        if not served:
            sys.exit(1)
        QTimer.singleShot(15000, lambda: None if (keep or any(w.isVisible() for w in explorers())) else app.quit())
        sys.exit(app.exec())
    if "--hintergrund" in sys.argv[1:]:          # bei der Anmeldung: unsichtbar bereithalten
        w = Explorer(None)
        WINDOWS.append(w)
        w._parked = True
        sys.exit(app.exec())
    show_for_args(sys.argv[1:])
    if keep:
        ensure_spare(4000)                       # nach dem Start im Leerlauf ein Ersatzfenster vorbauen
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
