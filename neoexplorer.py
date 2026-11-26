#!/usr/bin/env python3
# Neo Explorer – Dateimanager im Stil des Windows-11-Explorers für KDE Plasma
# Copyright (C) 2026 RembrandtZ4 – GPL-3.0-or-later

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

from PySide6.QtCore import (QCollator, QDir, QEvent, QFileInfo, QLocale, QMimeData, QMimeDatabase, QModelIndex,
                            QObject, QRunnable, QSettings, QSize, QSortFilterProxyModel, QStandardPaths,
                            QStorageInfo, Qt, QThread, QThreadPool, QTimer, QUrl, Signal)
from PySide6.QtGui import (QAbstractFileIconProvider, QAction, QColor, QDesktopServices, QGuiApplication, QIcon, QImage, QImageReader,
                           QKeySequence, QPalette, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QFileSystemModel, QFrame, QHBoxLayout,
                               QHeaderView, QInputDialog, QLabel, QLineEdit, QListView, QMainWindow, QMenu,
                               QMessageBox, QProgressDialog, QPushButton, QSizePolicy, QSplitter, QStackedWidget,
                               QStyle, QToolButton, QTreeView, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

APP_NAME = "Neo Explorer"
APP_ID = "neoexplorer"
VERSION = "1.0.0"

LOCALE = QLocale(QLocale.German, QLocale.Germany)
MIME_DB = QMimeDatabase()
HOME = QDir.homePath()

STYLE = """
QMainWindow, QWidget#central { background: #1f1f1f; color: #e6e6e6; }
QWidget { color: #e6e6e6; font-size: 10pt; }
QWidget#topbar, QWidget#commandbar { background: #272727; }
QWidget#commandbar { border-bottom: 1px solid #333333; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 4px 7px; color: #e6e6e6; }
QToolButton:hover { background: rgba(255,255,255,0.07); }
QToolButton:pressed, QToolButton:checked { background: rgba(255,255,255,0.12); }
QToolButton:disabled { color: #6b6b6b; }
QToolButton::menu-indicator { image: none; width: 0; }
QLineEdit { background: #2f2f2f; border: 1px solid #3a3a3a; border-radius: 5px; padding: 5px 8px; selection-background-color: #6e6e6e; }
QLineEdit:focus { border: 1px solid #a8a8a8; background: #1c1c1c; }
QWidget#breadcrumb { background: #2f2f2f; border: 1px solid #3a3a3a; border-radius: 5px; }
QWidget#breadcrumb QToolButton { padding: 3px 5px; border-radius: 4px; }
QLabel#crumbsep { color: #8a8a8a; padding: 0 1px; }
QTreeWidget#sidebar { background: #1f1f1f; border: none; outline: 0; padding: 6px 4px; }
QTreeWidget#sidebar::item { height: 30px; border-radius: 5px; padding-left: 2px; }
QTreeWidget#sidebar::item:hover { background: rgba(255,255,255,0.06); }
QTreeWidget#sidebar::item:selected { background: rgba(255,255,255,0.11); color: #ffffff; }
QTreeView#details, QListView#icons { background: #1c1c1c; border: none; outline: 0; }
QTreeView#details::item { height: 28px; border: none; }
QTreeView#details::item:hover, QListView#icons::item:hover { background: rgba(255,255,255,0.06); }
QTreeView#details::item:selected, QListView#icons::item:selected { background: rgba(255,255,255,0.13); color: #ffffff; }
QListView#icons::item { border-radius: 6px; padding: 4px; }
QHeaderView { background: #1c1c1c; }
QHeaderView::section { background: #1c1c1c; color: #bdbdbd; border: none; border-right: 1px solid #2e2e2e; padding: 5px 8px; }
QHeaderView::section:hover { background: #262626; }
QSplitter::handle { background: #2a2a2a; }
QStatusBar, QWidget#statusbar { background: #1f1f1f; color: #b5b5b5; }
QMenu { background: #2b2b2b; border: 1px solid #3c3c3c; border-radius: 8px; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 10px; border-radius: 4px; }
QMenu::item:selected { background: rgba(255,255,255,0.10); }
QMenu::item:disabled { color: #6b6b6b; }
QMenu::separator { height: 1px; background: #3c3c3c; margin: 4px 6px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #4a4a4a; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #7a7a7a; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: #4a4a4a; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
QPushButton { background: #333333; border: 1px solid #444444; border-radius: 5px; padding: 6px 14px; }
QPushButton:hover { background: #3d3d3d; }
QPushButton:default { border: 1px solid #a8a8a8; }
QProgressBar { background: #2b2b2b; border: none; border-radius: 3px; height: 6px; text-align: center; }
QProgressBar::chunk { background: #bdbdbd; border-radius: 3px; }
"""

IMAGE_SUFFIXES = {bytes(f).decode().lower() for f in QImageReader.supportedImageFormats()} - {"pdf", "svg", "svgz"}


def human_size(n):
    return LOCALE.formattedDataSize(n, 1, QLocale.DataSizeTraditionalFormat)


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


def theme_icon(*names):
    for n in names:
        ic = QIcon.fromTheme(n)
        if not ic.isNull():
            return ic
    return QIcon()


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
            p = arg.absoluteFilePath()
            key = SPECIAL_DIRS.get(p, "folder")
        else:
            mt = MIME_DB.mimeTypeForFile(arg, QMimeDatabase.MatchExtension)
            key = mt.iconName() + "|" + mt.genericIconName()
        ic = self.cache.get(key)
        if ic is None:
            ic = theme_icon(*key.split("|"), "folder" if arg.isDir() else "text-x-generic")
            self.cache[key] = ic
        return ic


SPECIAL_DIRS = {}


def run_detached(cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except FileNotFoundError:
        return False


# ── Vorschaubilder ────────────────────────────────────────────────────────────

class ThumbSignals(QObject):
    ready = Signal(str, QImage)


class ThumbJob(QRunnable):
    def __init__(self, path, signals):
        super().__init__()
        self.path, self.signals = path, signals

    def run(self):
        path = self.path
        try:
            mtime = int(os.stat(path).st_mtime)
        except OSError:
            return
        uri = QUrl.fromLocalFile(path).toString(QUrl.FullyEncoded)
        md5 = hashlib.md5(uri.encode()).hexdigest()
        cache = Path(QStandardPaths.writableLocation(QStandardPaths.GenericCacheLocation)) / "thumbnails" / "large" / f"{md5}.png"
        if cache.exists():
            img = QImage(str(cache))
            if not img.isNull() and img.text("Thumb::MTime") == str(mtime):
                self.signals.ready.emit(path, img)
                return
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid() and (size.width() > 256 or size.height() > 256):
            reader.setScaledSize(size.scaled(256, 256, Qt.KeepAspectRatio))
        img = reader.read()
        if img.isNull():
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
    updated = Signal(str)

    def __init__(self):
        super().__init__()
        self.pixmaps, self.pending = {}, set()
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max(2, QThread.idealThreadCount() // 2))
        self.signals = ThumbSignals()
        self.signals.ready.connect(self._ready)

    def get(self, path):
        pm = self.pixmaps.get(path)
        if pm is None and path not in self.pending:
            self.pending.add(path)
            self.pool.start(ThumbJob(path, self.signals))
        return pm

    def _ready(self, path, img):
        self.pending.discard(path)
        self.pixmaps[path] = QPixmap.fromImage(img)
        self.updated.emit(path)

    def clear(self):
        self.pixmaps.clear()
        self.pending.clear()


# ── Datenmodell ───────────────────────────────────────────────────────────────

COL_NAME, COL_SIZE, COL_TYPE, COL_DATE = 0, 1, 2, 3


class FileProxy(QSortFilterProxyModel):
    def __init__(self, fsmodel, thumbs):
        super().__init__()
        self.fs = fsmodel
        self.thumbs = thumbs
        self.root_source = QModelIndex()
        self.pattern = ""
        self.thumbnails = False
        self.collator = QCollator(LOCALE)
        self.collator.setNumericMode(True)
        self.collator.setCaseSensitivity(Qt.CaseInsensitive)
        self.setSourceModel(fsmodel)
        self.setDynamicSortFilter(True)
        thumbs.updated.connect(self._thumb_updated)

    def set_root(self, src_index):
        self.root_source = src_index
        self.invalidateFilter()

    def set_pattern(self, text):
        self.pattern = text.casefold()
        self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        if self.pattern and parent == self.root_source:
            name = self.fs.fileName(self.fs.index(row, 0, parent))
            return self.pattern in name.casefold()
        return True

    def lessThan(self, left, right):
        fs = self.fs
        ldir, rdir = fs.isDir(left), fs.isDir(right)
        asc = self.sortOrder() == Qt.AscendingOrder
        if ldir != rdir:
            return ldir if asc else rdir
        col = left.column()
        if col == COL_SIZE and not ldir:
            a, b = fs.size(left), fs.size(right)
            if a != b:
                return a < b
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
            if col == COL_SIZE:
                return "" if self.fs.isDir(src) else human_size(self.fs.size(src))
            if col == COL_TYPE:
                return self._type(src)
            if col == COL_DATE:
                return LOCALE.toString(self.fs.lastModified(src), "dd.MM.yyyy HH:mm")
        elif role == Qt.TextAlignmentRole and col == COL_SIZE:
            return int(Qt.AlignRight | Qt.AlignVCenter)
        elif role == Qt.DecorationRole and col == COL_NAME and self.thumbnails:
            path = self.fs.filePath(src)
            if Path(path).suffix[1:].lower() in IMAGE_SUFFIXES and not self.fs.isDir(src):
                pm = self.thumbs.get(path)
                if pm is not None:
                    return QIcon(pm)
        return super().data(index, role)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            return ["Name", "Größe", "Typ", "Änderungsdatum"][section] if section < 4 else None
        return super().headerData(section, orientation, role)

    def _thumb_updated(self, path):
        src = self.fs.index(path)
        if src.isValid():
            idx = self.mapFromSource(src)
            if idx.isValid():
                self.dataChanged.emit(idx, idx, [Qt.DecorationRole])

    def flags(self, index):
        return super().flags(index) | Qt.ItemIsEditable if index.isValid() and index.column() == 0 else super().flags(index)


# ── Dateioperationen im Hintergrund ───────────────────────────────────────────

class FileWorker(QObject):
    progress = Signal(int, int, str)
    finished = Signal(list)

    def __init__(self, jobs, move):
        super().__init__()
        self.jobs, self.move, self.cancel = jobs, move, False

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
            except Exception as e:  # noqa: BLE001 – Fehler sammeln und am Ende anzeigen
                errors.append(f"{os.path.basename(src)}: {e}")
        self.progress.emit(total, total, "")
        self.finished.emit(errors)


# ── Adressleiste mit Pfadsegmenten ────────────────────────────────────────────

class Breadcrumb(QWidget):
    navigate = Signal(str)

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

    def set_path(self, path):
        self.path = path
        while self.crumb_layout.count():
            w = self.crumb_layout.takeAt(0).widget()
            if w:
                w.deleteLater()
        parts = []
        p = Path(path)
        if str(p).startswith(HOME):
            base = Path(HOME)
            parts.append(("Persönlicher Ordner", HOME))
            for part in p.relative_to(base).parts:
                base = base / part
                parts.append((part, str(base)))
        else:
            parts.append(("System", "/"))
            acc = Path("/")
            for part in p.parts[1:]:
                acc = acc / part
                parts.append((part, str(acc)))
        icon = QToolButton()
        icon.setIcon(QIcon.fromTheme("folder"))
        icon.setAutoRaise(True)
        icon.clicked.connect(self.start_edit)
        self.crumb_layout.addWidget(icon)
        for i, (label, target) in enumerate(parts):
            sep = QLabel("›")
            sep.setObjectName("crumbsep")
            self.crumb_layout.addWidget(sep)
            b = QToolButton()
            b.setText(label)
            b.setAutoRaise(True)
            b.clicked.connect(lambda _=False, t=target: self.navigate.emit(t))
            self.crumb_layout.addWidget(b)
        self.crumb_layout.addStretch(1)
        self.stack.setCurrentWidget(self.crumbs)

    def mousePressEvent(self, e):
        self.start_edit()

    def start_edit(self):
        self.edit.setText(self.path)
        self.stack.setCurrentWidget(self.edit)
        self.edit.setFocus()
        self.edit.selectAll()

    def _commit(self):
        text = os.path.expanduser(self.edit.text().strip())
        if text.startswith("file://"):
            text = QUrl(text).toLocalFile()
        if os.path.isdir(text):
            self.navigate.emit(os.path.abspath(text))
        else:
            QMessageBox.warning(self, APP_NAME, f"„{self.edit.text()}“ wurde nicht gefunden.")
        self.stack.setCurrentWidget(self.crumbs)

    def eventFilter(self, obj, ev):
        if obj is self.edit:
            if ev.type() == QEvent.FocusOut:
                self.stack.setCurrentWidget(self.crumbs)
            elif ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
                self.stack.setCurrentWidget(self.crumbs)
                return True
        return super().eventFilter(obj, ev)


# ── Hauptfenster ──────────────────────────────────────────────────────────────

class Explorer(QMainWindow):
    def __init__(self, start_path=None):
        super().__init__()
        self.settings = QSettings(APP_ID, APP_ID)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(QIcon.fromTheme(APP_ID, QIcon.fromTheme("system-file-manager")))
        self.history, self.hpos = [], -1
        self.current = HOME
        self.thread = None

        loc = QStandardPaths.writableLocation
        for loc_id, icon in ((QStandardPaths.DesktopLocation, "user-desktop"), (QStandardPaths.DownloadLocation, "folder-download"),
                             (QStandardPaths.DocumentsLocation, "folder-documents"), (QStandardPaths.PicturesLocation, "folder-pictures"),
                             (QStandardPaths.MusicLocation, "folder-music"), (QStandardPaths.MoviesLocation, "folder-videos")):
            if loc(loc_id) and loc(loc_id) != HOME:
                SPECIAL_DIRS[loc(loc_id)] = icon + "|folder"
        self.fs = QFileSystemModel()
        self.icon_provider = IconProvider()
        self.fs.setIconProvider(self.icon_provider)
        self.fs.setReadOnly(False)
        self.fs.setRootPath("")
        self.thumbs = ThumbCache()
        self.proxy = FileProxy(self.fs, self.thumbs)
        self.show_hidden = self.settings.value("showHidden", False, bool)
        self.apply_filter()
        self.fs.directoryLoaded.connect(lambda p: self.update_status() if p == self.current else None)

        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_topbar())
        root.addWidget(self._build_commandbar())

        self.splitter = QSplitter()
        self.splitter.setHandleWidth(1)
        self.splitter.addWidget(self._build_sidebar())
        self.views = QStackedWidget()
        self._build_views()
        self.splitter.addWidget(self.views)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([230, 900])
        root.addWidget(self.splitter, 1)
        root.addWidget(self._build_statusbar())

        self._build_shortcuts()
        self.set_view_mode(self.settings.value("viewMode", "details"), save=False)
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1180, 720)
        QGuiApplication.clipboard().dataChanged.connect(self.update_actions)
        self.navigate(start_path or HOME)

    # ── Aufbau ──
    def _button(self, icon, text=None, tip=None, slot=None, menu=None, text_beside=False):
        b = QToolButton()
        b.setIcon(theme_icon(*icon.split("|")))
        b.setIconSize(QSize(18, 18))
        if text:
            b.setText(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text_beside else Qt.ToolButtonIconOnly)
        b.setToolTip(tip or text or "")
        if slot:
            b.clicked.connect(slot)
        if menu:
            b.setMenu(menu)
            b.setPopupMode(QToolButton.InstantPopup)
        return b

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
        lay.addWidget(self.crumb, 1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Durchsuchen")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QIcon.fromTheme("edit-find"), QLineEdit.LeadingPosition)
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
        new_menu.addAction(QIcon.fromTheme("folder-new"), "Ordner", self.new_folder)
        new_menu.addAction(QIcon.fromTheme("text-plain"), "Textdokument", self.new_text_file)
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
        for col, label in ((COL_NAME, "Name"), (COL_DATE, "Änderungsdatum"), (COL_TYPE, "Typ"), (COL_SIZE, "Größe")):
            a = sort_menu.addAction(label, lambda c=col: self.sort_by(c))
            a.setCheckable(True)
            self.sort_actions[col] = a
        sort_menu.addSeparator()
        self.act_asc = sort_menu.addAction("Aufsteigend", lambda: self.sort_by(None, Qt.AscendingOrder))
        self.act_desc = sort_menu.addAction("Absteigend", lambda: self.sort_by(None, Qt.DescendingOrder))
        self.act_asc.setCheckable(True)
        self.act_desc.setCheckable(True)
        lay.addWidget(self._button("view-sort", "Sortieren", "Sortieren", menu=sort_menu, text_beside=True))
        view_menu = QMenu(self)
        self.view_actions = {}
        for key, label, icon in (("xl", "Extra große Symbole", "view-preview"), ("large", "Große Symbole", "view-list-icons"),
                                 ("medium", "Mittelgroße Symbole", "view-list-icons"), ("small", "Kleine Symbole", "view-list-icons"),
                                 ("details", "Details", "view-list-details")):
            a = view_menu.addAction(QIcon.fromTheme(icon), label, lambda k=key: self.set_view_mode(k))
            a.setCheckable(True)
            self.view_actions[key] = a
        view_menu.addSeparator()
        self.act_hidden = view_menu.addAction("Ausgeblendete Elemente", self.toggle_hidden)
        self.act_hidden.setCheckable(True)
        self.act_hidden.setChecked(self.show_hidden)
        self.act_hidden.setShortcut("Ctrl+H")
        lay.addWidget(self._button("view-list-details", "Anzeigen", "Ansicht wählen", menu=view_menu, text_beside=True))
        lay.addStretch(1)
        more = QMenu(self)
        more.addAction(QIcon.fromTheme("edit-select-all"), "Alles auswählen", self.select_all)
        more.addAction(QIcon.fromTheme("edit-select-none"), "Auswahl aufheben", self.select_none)
        more.addSeparator()
        more.addAction(QIcon.fromTheme("utilities-terminal"), "Im Terminal öffnen", self.open_terminal)
        more.addAction(QIcon.fromTheme("document-properties"), "Eigenschaften", self.properties)
        more.addSeparator()
        more.addAction(QIcon.fromTheme("help-about"), f"Über {APP_NAME}", self.about)
        lay.addWidget(self._button("view-more-horizontal-symbolic|overflow-menu|application-menu", "Mehr", "Weitere Optionen", menu=more))
        self.btn_details = self._button("view-list-details", tip="Details", slot=lambda: self.set_view_mode("details"))
        self.btn_icons = self._button("view-list-icons", tip="Große Symbole", slot=lambda: self.set_view_mode("large"))
        self.btn_details.setCheckable(True)
        self.btn_icons.setCheckable(True)
        lay.addWidget(self.btn_details)
        lay.addWidget(self.btn_icons)
        return w

    def _sep(self):
        f = QFrame()
        f.setFrameShape(QFrame.VLine)
        f.setStyleSheet("color:#3a3a3a;")
        f.setFixedHeight(22)
        return f

    def _build_sidebar(self):
        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setIndentation(14)
        self.sidebar.setIconSize(QSize(20, 20))
        self.sidebar.setRootIsDecorated(False)
        self.sidebar.itemClicked.connect(self._sidebar_clicked)
        self.sidebar.setContextMenuPolicy(Qt.CustomContextMenu)
        self.sidebar.customContextMenuRequested.connect(self._sidebar_menu)
        self.sidebar.setMinimumWidth(170)
        self.fill_sidebar()
        return self.sidebar

    def _sidebar_item(self, parent, label, path, icon):
        it = QTreeWidgetItem(parent, [label])
        it.setIcon(0, QIcon.fromTheme(icon, QIcon.fromTheme("folder")))
        it.setData(0, Qt.UserRole, path)
        it.setToolTip(0, path)
        return it

    def fill_sidebar(self):
        sb = self.sidebar
        sb.clear()
        self._sidebar_item(sb, "Start", HOME, "user-home")
        quick = QTreeWidgetItem(sb, ["Schnellzugriff"])
        quick.setIcon(0, QIcon.fromTheme("starred-symbolic", QIcon.fromTheme("bookmarks")))
        quick.setFlags(Qt.ItemIsEnabled)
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
            it = self._sidebar_item(quick, os.path.basename(path) or path, path, "folder")
            it.setData(0, Qt.UserRole + 1, True)
        pc = QTreeWidgetItem(sb, ["Dieser PC"])
        pc.setIcon(0, QIcon.fromTheme("computer"))
        pc.setFlags(Qt.ItemIsEnabled)
        for st in QStorageInfo.mountedVolumes():
            rp = st.rootPath()
            if not (st.isValid() and st.isReady()):
                continue
            if rp != "/" and not rp.startswith(("/mnt/", "/run/media/", "/media/")):
                continue
            name = "System" if rp == "/" else (st.displayName() if st.displayName() != rp else os.path.basename(rp))
            icon = "drive-harddisk-root" if rp == "/" else ("drive-removable-media" if rp.startswith(("/run/media", "/media")) else "drive-harddisk")
            it = self._sidebar_item(pc, name, rp, icon)
            it.setToolTip(0, f"{rp}\n{human_size(st.bytesFree())} frei von {human_size(st.bytesTotal())}")
        trash = os.path.join(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation), "Trash", "files")
        self._sidebar_item(sb, "Papierkorb", trash, "user-trash")
        sb.expandAll()

    def pinned(self):
        v = self.settings.value("pinned", [])
        if isinstance(v, str):
            v = [v]
        return [p for p in (v or []) if os.path.isdir(p)]

    def _sidebar_clicked(self, item, _col):
        path = item.data(0, Qt.UserRole)
        if path:
            if os.path.isdir(path):
                self.navigate(path)
            elif "Trash" in path:
                os.makedirs(path, exist_ok=True)
                self.navigate(path)

    def _sidebar_menu(self, pos):
        item = self.sidebar.itemAt(pos)
        if not item or not item.data(0, Qt.UserRole):
            return
        path = item.data(0, Qt.UserRole)
        m = QMenu(self)
        m.addAction(QIcon.fromTheme("document-open"), "Öffnen", lambda: self.navigate(path))
        if item.data(0, Qt.UserRole + 1):
            m.addAction(QIcon.fromTheme("window-unpin"), "Vom Schnellzugriff lösen", lambda: self.unpin(path))
        if "Trash" in path:
            m.addAction(QIcon.fromTheme("trash-empty"), "Papierkorb leeren", self.empty_trash)
        m.addAction(QIcon.fromTheme("document-properties"), "Eigenschaften", lambda: self.properties([path]))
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
        v.doubleClicked.connect(self.activate)
        v.setContextMenuPolicy(Qt.CustomContextMenu)
        v.customContextMenuRequested.connect(lambda pos, view=v: self.context_menu(view, pos))
        v.selectionModel().selectionChanged.connect(self.update_status)
        v.selectionModel().selectionChanged.connect(self.update_actions)
        v.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress and obj in (getattr(self, "details", None), getattr(self, "icons", None)):
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and obj.state() != QAbstractItemView.EditingState:
                self.open_selected()
                return True
        return super().eventFilter(obj, ev)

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
        if state:
            hdr.restoreState(state)
        else:
            hdr.resizeSection(COL_NAME, 380)
            hdr.resizeSection(COL_DATE, 150)
            hdr.resizeSection(COL_TYPE, 180)
            hdr.resizeSection(COL_SIZE, 100)
        hdr.sortIndicatorChanged.connect(lambda c, o: self._sort_changed(c, o))
        sort_col = self.settings.value("sortColumn", COL_NAME, int)
        sort_order = Qt.SortOrder(self.settings.value("sortOrder", 0, int))
        self.details.sortByColumn(sort_col, sort_order)

        self.icons = QListView()
        self.icons.setObjectName("icons")
        self._setup_view(self.icons)
        self.icons.setViewMode(QListView.IconMode)
        self.icons.setResizeMode(QListView.Adjust)
        self.icons.setMovement(QListView.Static)
        self.icons.setWordWrap(True)
        self.icons.setSpacing(4)
        self.icons.setTextElideMode(Qt.ElideRight)
        self.views.addWidget(self.details)
        self.views.addWidget(self.icons)

    def _build_statusbar(self):
        w = QWidget()
        w.setObjectName("statusbar")
        w.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 4, 12, 6)
        self.status = QLabel()
        lay.addWidget(self.status)
        lay.addStretch(1)
        return w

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
        sc("Delete", self.trash)
        sc("Shift+Delete", self.delete_permanently)
        sc("Ctrl+A", self.select_all)
        sc("Ctrl+Shift+N", self.new_folder)
        sc("Ctrl+H", self.toggle_hidden)
        sc("Alt+Return", self.properties)
        sc("Ctrl+N", lambda: run_detached([sys.executable, os.path.abspath(__file__), self.current]))

    # ── Navigation ──
    def view(self):
        return self.views.currentWidget()

    def navigate(self, path, add=True):
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            QMessageBox.warning(self, APP_NAME, f"Der Ordner „{path}“ ist nicht erreichbar.")
            return
        if not os.access(path, os.R_OK | os.X_OK):
            QMessageBox.warning(self, APP_NAME, f"Keine Berechtigung, „{path}“ zu öffnen.")
            return
        self.current = path
        if add:
            self.history = self.history[: self.hpos + 1] + [path]
            self.hpos = len(self.history) - 1
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.proxy.set_pattern("")
        src = self.fs.setRootPath(path)
        src = self.fs.index(path)
        self.proxy.set_root(src)
        idx = self.proxy.mapFromSource(src)
        self.details.setRootIndex(idx)
        self.icons.setRootIndex(idx)
        self.crumb.set_path(path)
        title = "Persönlicher Ordner" if path == HOME else (os.path.basename(path) or "System")
        self.setWindowTitle(f"{title} – {APP_NAME}")
        self.search.setPlaceholderText(f"{title} durchsuchen")
        self._sync_sidebar()
        self.update_nav()
        self.update_status()
        self.update_actions()

    def _sync_sidebar(self):
        self.sidebar.blockSignals(True)
        self.sidebar.clearSelection()
        it_iter = [self.sidebar.topLevelItem(i) for i in range(self.sidebar.topLevelItemCount())]
        while it_iter:
            it = it_iter.pop()
            if it.data(0, Qt.UserRole) == self.current:
                it.setSelected(True)
                break
            it_iter += [it.child(i) for i in range(it.childCount())]
        self.sidebar.blockSignals(False)

    def update_nav(self):
        self.btn_back.setEnabled(self.hpos > 0)
        self.btn_fwd.setEnabled(self.hpos < len(self.history) - 1)
        self.btn_up.setEnabled(self.current != "/")

    def go_back(self):
        if self.hpos > 0:
            self.hpos -= 1
            self.navigate(self.history[self.hpos], add=False)

    def go_forward(self):
        if self.hpos < len(self.history) - 1:
            self.hpos += 1
            self.navigate(self.history[self.hpos], add=False)

    def go_up(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        parent = os.path.dirname(self.current)
        if parent and parent != self.current:
            self.navigate(parent)

    def refresh(self):
        self.thumbs.clear()
        self.fill_sidebar()
        self.navigate(self.current, add=False)

    def on_search(self, text):
        self.proxy.set_pattern(text)
        self.update_status()

    # ── Ansicht ──
    def set_view_mode(self, mode, save=True):
        sizes = {"xl": 192, "large": 112, "medium": 72, "small": 32}
        if mode not in sizes and mode != "details":
            mode = "details"
        self.view_mode = mode
        if mode == "details":
            self.views.setCurrentWidget(self.details)
            self.proxy.thumbnails = False
        else:
            s = sizes[mode]
            self.icons.setIconSize(QSize(s, s))
            if mode == "small":
                self.icons.setViewMode(QListView.ListMode)
                self.icons.setFlow(QListView.TopToBottom)
                self.icons.setWrapping(True)
                self.icons.setGridSize(QSize(260, 30))
                self.icons.setIconSize(QSize(20, 20))
            else:
                self.icons.setViewMode(QListView.IconMode)
                self.icons.setFlow(QListView.LeftToRight)
                self.icons.setWrapping(True)
                self.icons.setGridSize(QSize(s + 48, s + 52))
            self.views.setCurrentWidget(self.icons)
            self.proxy.thumbnails = mode != "small"
        for k, a in self.view_actions.items():
            a.setChecked(k == mode)
        self.btn_details.setChecked(mode == "details")
        self.btn_icons.setChecked(mode != "details")
        self.proxy.invalidate()
        if save:
            self.settings.setValue("viewMode", mode)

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
        self.settings.setValue("sortColumn", col)
        self.settings.setValue("sortOrder", int(order.value) if hasattr(order, "value") else int(order))

    def apply_filter(self):
        f = QDir.AllEntries | QDir.NoDotAndDotDot | QDir.AllDirs | QDir.System
        if self.show_hidden:
            f |= QDir.Hidden
        self.fs.setFilter(f)

    def toggle_hidden(self):
        self.show_hidden = not self.show_hidden
        self.act_hidden.setChecked(self.show_hidden)
        self.settings.setValue("showHidden", self.show_hidden)
        self.apply_filter()
        self.update_status()

    # ── Auswahl ──
    def selected_paths(self):
        rows = self.view().selectionModel().selectedRows(0) if self.view() is self.details else self.view().selectionModel().selectedIndexes()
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
        self.view().selectAll()

    def select_none(self):
        self.view().clearSelection()

    def update_status(self, *_):
        root = self.view().rootIndex()
        count = self.proxy.rowCount(root)
        text = f"{count} Element" + ("" if count == 1 else "e")
        sel = self.selected_paths()
        if sel:
            size = sum(os.path.getsize(p) for p in sel if os.path.isfile(p))
            text += f"   |   {len(sel)} Element{'' if len(sel) == 1 else 'e'} ausgewählt"
            if size:
                text += f"   {human_size(size)}"
        self.status.setText(text)

    def update_actions(self, *_):
        sel = bool(self.selected_paths()) if hasattr(self, "details") else False
        writable = os.access(self.current, os.W_OK)
        for b in (self.btn_cut, self.btn_copy, self.btn_rename, self.btn_delete):
            b.setEnabled(sel)
        md = QGuiApplication.clipboard().mimeData()
        self.btn_paste.setEnabled(bool(md and md.hasUrls()) and writable)

    # ── Öffnen ──
    def activate(self, idx):
        path = self.fs.filePath(self.proxy.mapToSource(idx))
        self.open_path(path)

    def open_path(self, path):
        if os.path.isdir(path):
            self.navigate(path)
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_selected(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus() or self.view().state() == QAbstractItemView.EditingState:
            return
        sel = self.selected_paths()
        if len(sel) == 1:
            self.open_path(sel[0])
        else:
            for p in sel:
                if not os.path.isdir(p):
                    QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    def open_with(self, path):
        if not run_detached(["kioclient6", "openwith", QUrl.fromLocalFile(path).toString()]):
            QMessageBox.information(self, APP_NAME, "„Öffnen mit“ braucht kioclient6 (Paket kde-cli-tools).")

    def open_terminal(self, path=None):
        path = path if isinstance(path, str) else self.current
        for cmd in (["konsole", "--workdir", path], ["kgx", "--working-directory", path], ["xterm"]):
            try:
                subprocess.Popen(cmd, cwd=path, start_new_session=True)
                return
            except FileNotFoundError:
                continue

    def properties(self, paths=None):
        paths = paths if isinstance(paths, list) else (self.selected_paths() or [self.current])
        if not run_detached(["kioclient6", "openProperties", *[QUrl.fromLocalFile(p).toString() for p in paths]]):
            p = paths[0]
            st = os.stat(p)
            QMessageBox.information(self, "Eigenschaften",
                                    f"{p}\n\nGröße: {human_size(st.st_size)}\nGeändert: {LOCALE.toString(QFileInfo(p).lastModified(), 'dd.MM.yyyy HH:mm')}")

    # ── Zwischenablage ──
    def _set_clipboard(self, cut):
        paths = self.selected_paths()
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

    def paste(self):
        if self.search.hasFocus():
            self.search.paste()
            return
        if self.crumb.edit.hasFocus():
            self.crumb.edit.paste()
            return
        md = QGuiApplication.clipboard().mimeData()
        if not md or not md.hasUrls():
            return
        cut = md.data("application/x-kde-cutselection") == b"1" or bytes(md.data("x-special/gnome-copied-files")).startswith(b"cut")
        sources = [u.toLocalFile() for u in md.urls() if u.isLocalFile() and os.path.lexists(u.toLocalFile())]
        if self.transfer(sources, self.current, move=cut) and cut:
            QGuiApplication.clipboard().clear()

    def transfer(self, sources, target, move):
        if self.thread is not None:
            QMessageBox.information(self, APP_NAME, "Es läuft bereits ein Kopiervorgang.")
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
                QMessageBox.warning(self, APP_NAME, f"„{name}“ kann nicht in einen eigenen Unterordner kopiert werden.")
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
        box = QMessageBox(self)
        box.setWindowTitle("Element ersetzen oder überspringen")
        box.setIcon(QMessageBox.Question)
        box.setText(f"Am Ziel ist bereits ein Element mit dem Namen „{name}“ vorhanden.")
        replace = box.addButton("Ersetzen", QMessageBox.AcceptRole)
        keep = box.addButton("Beide behalten", QMessageBox.AcceptRole)
        skip = box.addButton("Überspringen", QMessageBox.RejectRole)
        box.addButton("Abbrechen", QMessageBox.DestructiveRole)
        apply_all = QCheckBox("Für alle weiteren Konflikte übernehmen")
        box.setCheckBox(apply_all)
        box.setDefaultButton(keep)
        box.exec()
        b = box.clickedButton()
        choice = {replace: "replace", keep: "keep", skip: "skip"}.get(b)
        if choice is None:
            return None
        return (choice,) if apply_all.isChecked() else choice

    def run_jobs(self, jobs, move):
        self.progress = QProgressDialog("Wird vorbereitet …", "Abbrechen", 0, len(jobs), self)
        self.progress.setWindowTitle("Verschieben" if move else "Kopieren")
        self.progress.setMinimumDuration(400)
        self.progress.setWindowModality(Qt.NonModal)
        self.thread = QThread(self)
        self.worker = FileWorker(jobs, move)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progress.connect(self._job_progress)
        self.worker.finished.connect(self._job_finished)
        self.progress.canceled.connect(lambda: setattr(self.worker, "cancel", True))
        self.thread.start()

    def _job_progress(self, done, total, name):
        self.progress.setMaximum(total)
        self.progress.setValue(done)
        if name:
            self.progress.setLabelText(f"{done + 1} von {total}: {name}")

    def _job_finished(self, errors):
        self.thread.quit()
        self.thread.wait()
        self.thread = None
        self.progress.close()
        if errors:
            QMessageBox.warning(self, APP_NAME, "Einige Elemente konnten nicht übertragen werden:\n\n" + "\n".join(errors[:15]))
        self.update_status()

    # ── Anlegen, Umbenennen, Löschen ──
    def _edit_new(self, path):
        def start():
            src = self.fs.index(path)
            idx = self.proxy.mapFromSource(src)
            if idx.isValid():
                v = self.view()
                v.setCurrentIndex(idx)
                v.scrollTo(idx)
                v.edit(idx)
            elif start.tries < 20:
                start.tries += 1
                QTimer.singleShot(50, start)
        start.tries = 0
        QTimer.singleShot(50, start)

    def new_folder(self):
        path = unique_path(self.current, "Neuer Ordner")
        try:
            os.mkdir(path)
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Ordner konnte nicht erstellt werden:\n{e}")
            return
        self._edit_new(path)

    def new_text_file(self):
        path = unique_path(self.current, "Neues Textdokument.txt")
        try:
            open(path, "x").close()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Datei konnte nicht erstellt werden:\n{e}")
            return
        self._edit_new(path)

    def rename(self):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        sel = self.selected_paths()
        if len(sel) != 1:
            return
        idx = self.proxy.mapFromSource(self.fs.index(sel[0]))
        v = self.view()
        v.setCurrentIndex(idx)
        v.edit(idx)

    def trash(self, paths=None):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        paths = paths if isinstance(paths, list) else self.selected_paths()
        if not paths:
            return
        in_trash = os.path.join("Trash", "files") in self.current
        if in_trash:
            return self.delete_permanently(paths)
        urls = [QUrl.fromLocalFile(p).toString() for p in paths]
        for cmd in (["kioclient6", "move", *urls, "trash:/"], ["gio", "trash", *paths]):
            try:
                r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            except FileNotFoundError:
                continue
            if r.returncode == 0:
                self.update_status()
                return
            QMessageBox.warning(self, APP_NAME, f"In den Papierkorb verschieben fehlgeschlagen:\n{(r.stderr or r.stdout).strip()}")
            return
        QMessageBox.warning(self, APP_NAME, "Kein Papierkorb-Werkzeug gefunden (kioclient6 oder gio).")

    def delete_permanently(self, paths=None):
        if self.search.hasFocus() or self.crumb.edit.hasFocus():
            return
        paths = paths if isinstance(paths, list) else self.selected_paths()
        if not paths:
            return
        what = f"„{os.path.basename(paths[0])}“" if len(paths) == 1 else f"diese {len(paths)} Elemente"
        if QMessageBox.question(self, "Endgültig löschen", f"Möchten Sie {what} wirklich endgültig löschen?\n\nDas lässt sich nicht rückgängig machen.",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        errors = []
        for p in paths:
            try:
                if os.path.isdir(p) and not os.path.islink(p):
                    shutil.rmtree(p)
                else:
                    os.remove(p)
                info = Path(p).parent.parent / "info" / (Path(p).name + ".trashinfo")
                if info.exists() and Path(p).parent.name == "files":
                    info.unlink()
            except OSError as e:
                errors.append(f"{os.path.basename(p)}: {e}")
        if errors:
            QMessageBox.warning(self, APP_NAME, "\n".join(errors))
        self.update_status()

    def empty_trash(self):
        if QMessageBox.question(self, "Papierkorb leeren", "Alle Elemente im Papierkorb endgültig löschen?",
                                QMessageBox.Yes | QMessageBox.No, QMessageBox.No) != QMessageBox.Yes:
            return
        if not run_detached(["kioclient6", "emptytrash"]):
            subprocess.run(["gio", "trash", "--empty"])

    # ── Schnellzugriff ──
    def pin(self, path):
        pins = self.pinned()
        if path not in pins:
            pins.append(path)
            self.settings.setValue("pinned", pins)
            self.fill_sidebar()

    def unpin(self, path):
        pins = [p for p in self.pinned() if p != path]
        self.settings.setValue("pinned", pins)
        self.fill_sidebar()

    # ── Rechtsklickmenü ──
    def context_menu(self, view, pos):
        idx = view.indexAt(pos)
        m = QMenu(self)
        if idx.isValid():
            if not view.selectionModel().isSelected(idx):
                view.selectionModel().select(idx, view.selectionModel().ClearAndSelect | view.selectionModel().Rows)
            sel = self.selected_paths()
            first = sel[0]
            m.addAction(QIcon.fromTheme("document-open"), "Öffnen", self.open_selected).setFont(self._bold())
            if len(sel) == 1 and not os.path.isdir(first):
                m.addAction(QIcon.fromTheme("document-open"), "Öffnen mit …", lambda: self.open_with(first))
            if len(sel) == 1 and os.path.isdir(first):
                m.addAction(QIcon.fromTheme("window-new"), "In neuem Fenster öffnen",
                            lambda: run_detached([sys.executable, os.path.abspath(__file__), first]))
                if first not in self.pinned():
                    m.addAction(QIcon.fromTheme("window-pin"), "An Schnellzugriff anheften", lambda: self.pin(first))
                m.addAction(QIcon.fromTheme("utilities-terminal"), "Im Terminal öffnen", lambda: self.open_terminal(first))
            m.addSeparator()
            m.addAction(QIcon.fromTheme("edit-cut"), "Ausschneiden", self.cut)
            m.addAction(QIcon.fromTheme("edit-copy"), "Kopieren", self.copy)
            if len(sel) == 1:
                m.addAction(QIcon.fromTheme("edit-copy-path"), "Als Pfad kopieren",
                            lambda: QGuiApplication.clipboard().setText(first))
            m.addSeparator()
            m.addAction(QIcon.fromTheme("edit-rename"), "Umbenennen", self.rename).setEnabled(len(sel) == 1)
            m.addAction(QIcon.fromTheme("edit-delete"), "Löschen", self.trash)
            m.addSeparator()
            m.addAction(QIcon.fromTheme("document-properties"), "Eigenschaften", self.properties)
        else:
            view.clearSelection()
            new = m.addMenu(QIcon.fromTheme("list-add"), "Neu")
            new.addAction(QIcon.fromTheme("folder-new"), "Ordner", self.new_folder)
            new.addAction(QIcon.fromTheme("text-plain"), "Textdokument", self.new_text_file)
            m.addSeparator()
            p = m.addAction(QIcon.fromTheme("edit-paste"), "Einfügen", self.paste)
            md = QGuiApplication.clipboard().mimeData()
            p.setEnabled(bool(md and md.hasUrls()))
            m.addSeparator()
            view_m = m.addMenu(QIcon.fromTheme("view-list-icons"), "Anzeigen")
            for k, a in self.view_actions.items():
                view_m.addAction(a)
            view_m.addSeparator()
            view_m.addAction(self.act_hidden)
            m.addAction(QIcon.fromTheme("view-refresh"), "Aktualisieren", self.refresh)
            m.addSeparator()
            m.addAction(QIcon.fromTheme("utilities-terminal"), "Im Terminal öffnen", self.open_terminal)
            m.addAction(QIcon.fromTheme("document-properties"), "Eigenschaften", lambda: self.properties([self.current]))
        m.exec(view.viewport().mapToGlobal(pos))

    def _bold(self):
        f = self.font()
        f.setBold(True)
        return f

    def about(self):
        QMessageBox.about(self, f"Über {APP_NAME}",
                          f"<b>{APP_NAME} {VERSION}</b><br>Dateimanager im Stil des Windows-11-Explorers für KDE Plasma."
                          "<br><br>© 2026 RembrandtZ4 – GPL-3.0<br>Entwickelt mit Claude.")

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("headerState", self.details.header().saveState())
        super().closeEvent(e)


def dark_palette(app):
    p = QPalette()
    p.setColor(QPalette.Window, QColor(31, 31, 31))
    p.setColor(QPalette.WindowText, QColor(230, 230, 230))
    p.setColor(QPalette.Base, QColor(28, 28, 28))
    p.setColor(QPalette.AlternateBase, QColor(36, 36, 36))
    p.setColor(QPalette.Text, QColor(230, 230, 230))
    p.setColor(QPalette.Button, QColor(45, 45, 45))
    p.setColor(QPalette.ButtonText, QColor(230, 230, 230))
    p.setColor(QPalette.Highlight, QColor(110, 110, 110))
    p.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    p.setColor(QPalette.ToolTipBase, QColor(43, 43, 43))
    p.setColor(QPalette.ToolTipText, QColor(230, 230, 230))
    p.setColor(QPalette.PlaceholderText, QColor(140, 140, 140))
    p.setColor(QPalette.Link, QColor(170, 195, 225))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(110, 110, 110))
    app.setPalette(p)


def main():
    QApplication.setApplicationName(APP_ID)
    QApplication.setApplicationDisplayName(APP_NAME)
    QApplication.setDesktopFileName(APP_ID)
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    dark_palette(app)
    app.setStyleSheet(STYLE)
    start = None
    for arg in sys.argv[1:]:
        if arg.startswith("-"):
            continue
        p = QUrl(arg).toLocalFile() if arg.startswith("file://") else os.path.expanduser(arg)
        if os.path.isfile(p):
            p = os.path.dirname(p)
        if os.path.isdir(p):
            start = os.path.abspath(p)
            break
    w = Explorer(start)
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
