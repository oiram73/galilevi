"""
Finestra principale dell'applicazione GNU LilyPond Editor
"""
import re
import sys
from PyQt6.QtWidgets import (
    QGroupBox, QHBoxLayout, QLabel, QSpinBox, QPushButton, QToolBar,
    QToolButton, QComboBox, QLineEdit, QVBoxLayout, QDialog, QWidget,
    QApplication,
)
from PyQt6.QtCore import QSize, QTimer, QSettings, QObject, QEvent, QFileSystemWatcher
from PyQt6.QtGui import (
    QAction, QIcon, QKeySequence, QTextCursor, 
    QSyntaxHighlighter, QTextCharFormat, QColor, QTextDocument, QShortcut
)

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QSplitter, QStatusBar, QMenuBar, QToolBar,
    QFileDialog, QMessageBox, QStyle, QDockWidget, QPlainTextEdit,
    QSizePolicy, QLabel, QToolButton, QTabWidget, QFontDialog, QMenu,
    QLineEdit, QListView, QSlider
)
from PyQt6.QtPrintSupport import QPrinter, QPrintDialog
from PyQt6.QtCore import Qt, QSize, QSettings, pyqtSignal, QTimer, QUrl
import os, pathlib
import getpass
import tempfile
from pathlib import Path

from .editor import LilyPondEditor
from .pdf_viewer_gv import PDFViewer
from .midi_player import MIDIViewer
from .pdf_diff_dialog import PDFDiffDialog
from .convert_ly_dialog import ConvertLyDialog
from .compiler import LilyPondCompiler
from .page_indexer import parse_includes, PageIndexBuilder
from .midi_panel import MidiPlayerPanel
from .wizard import ScoreWizardDialog
from PyQt6.QtGui import QKeySequence
from PyQt6.QtGui import QShortcut

# --- CLASSE: Evidenziatore automatico per gli errori ---
from .widgets.log_console import LogHighlighter, LogConsole
from . import pitch
from .widgets.panel_wrapper import PanelWrapper
from .widgets.find_bar import FindBar
from .dialogs.ui_color_dialog import UIColorDialog

# --- HELPER: icona tema con fallback emoji/simbolo ---
# Mapping emoji -> simbolo Unicode monocromatico, usato quando Qt
# non renderizza emoji color (es. Mint 22 / Ubuntu 24.04).
_EMOJI_TO_SYMBOL = {
    "\U0001F4C4": "\u2398",   # 📄 -> ⎘
    "\U0001FA84": "\u2727",   # 🪄 -> ✧
    "\U0001F4C2": "\u2397",   # 📂 -> ⎗
    "\U0001F4BE": "\u2B07",   # 💾 -> ⬇
    "\U0001F524": "\u2328",   # 🔤 -> ⌨
    "\u26A1":     "\u2301",   # ⚡ -> ⌁
    "\U0001F4CA": "\u25A5",   # 📊 -> ▥
    "\U0001F9F9": "\u232B",   # 🧹 -> ⌫
    "\U0001F504": "\u21BB",   # 🔄 -> ↻
    "\U0001F3AF": "\u29BF",   # 🎯 -> ⦿
    "\U0001F5A8": "\u2399",   # 🖨 -> ⎙
    "\U0001F4E4": "\u2B06",   # 📤 -> ⬆
    "\U0001F4D6": "\u25A4",   # 📖 -> ▤
    "\u2796":     "\u229F",   # ➖ -> ⊟
    "\u2795":     "\u229E",   # ➕ -> ⊞
    "\U0001F6AB": "\u2298",   # 🚫 -> ⊘
    "\U0001F319": "\u263E",   # 🌙 -> ☾
}

_EMOJI_FG = "#ffffff"
_EMOJI_PIX_CACHE = {}
_EMOJI_ICON_KEY = {}
_EMOJI_PIX_HASH = {}


# Variabile globale: True se Qt renderizza emoji color correttamente
# su questa piattaforma. None = non ancora testato.
_EMOJI_WORKS = None


def _resolve_emoji_fg(widget=None):
    from PyQt6.QtGui import QColor, QPalette
    if widget is not None:
        try:
            pm = widget.grab()
            img = pm.toImage()
            w, h = img.width(), img.height()
            if w > 10 and h > 10:
                c = img.pixelColor(w - 5, h // 2)
                if c.alpha() > 200:
                    lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
                    return "#000000" if lum > 128 else "#ffffff"
        except Exception:
            pass
        try:
            pal = widget.palette()
            c = pal.color(QPalette.ColorRole.Window)
            if c.isValid() and c.alpha() > 200:
                lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
                return "#000000" if lum > 128 else "#ffffff"
        except Exception:
            pass
    try:
        s = QSettings("LilyEditor", "LilyPondEditor")
        theme = s.value("app_theme", "")
        if not theme:
            theme = s.value("editor_theme", "Scuro")
        if theme in ("Chiaro", "Solarized"):
            return "#000000"
    except Exception:
        pass
    return "#ffffff"

def _pix_key(pm):
    try:
        img = pm.toImage()
        return hash(bytes(img.constBits()))
    except Exception:
        return None


_EMOJI_FONTS_CACHE = None

_EMOJI_FONT_KEYWORDS = (
    "emoji", "symbola", "openmoji", "twemoji", "joypixels",
    "noto emoji", "noto color emoji", "seg ui emoji", "apple color",
)


def _compute_emoji_fonts():
    global _EMOJI_FONTS_CACHE
    if _EMOJI_FONTS_CACHE is not None:
        return _EMOJI_FONTS_CACHE
    try:
        from PyQt6.QtGui import QFontDatabase, QFontMetrics
        fams = QFontDatabase.families()
    except Exception:
        _EMOJI_FONTS_CACHE = ["Noto Emoji"]
        return _EMOJI_FONTS_CACHE
    result = []
    for fam in fams:
        low = fam.lower()
        if any(kw in low for kw in _EMOJI_FONT_KEYWORDS):
            result.append(fam)
            continue
        try:
            f = QFont()
            f.setFamily(fam)
            f.setPixelSize(14)
            f.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
            fm = QFontMetrics(f)
            if fm.inFontUcs4(0x1F3AF):
                result.append(fam)
        except Exception:
            pass
    if not result:
        result = [f for f in ("Noto Emoji", "Noto Color Emoji", "Symbola")
                  if f in fams] or ["Noto Emoji"]
    # Deduplica varianti della stessa famiglia (es. Noto Emoji Light/Medium)
    seen_base = set()
    deduped = []
    for name in sorted(result):
        base = name.split(",")[0].split(" ")[0:2]
        base_key = " ".join(base).lower()
        if base_key in seen_base:
            continue
        seen_base.add(base_key)
        deduped.append(name)
    _EMOJI_FONTS_CACHE = deduped
    return _EMOJI_FONTS_CACHE


def _probe_emoji_support():
    """Testa se Qt renderizza emoji color su questa piattaforma.
    Su Mint/Ubuntu Qt6 disegna le emoji come glifi fallback (~96 px
    visibili); su Manjaro/KDE centinaia. Soglia: 150 px."""
    global _EMOJI_WORKS
    if _EMOJI_WORKS is not None:
        return _EMOJI_WORKS
    try:
        from PyQt6.QtGui import QPixmap, QPainter, QFont
        from PyQt6.QtCore import Qt
        pm = QPixmap(32, 32)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        f = QFont()
        f.setPointSize(18)
        painter.setFont(f)
        painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter,
                         "\U0001F3AF")  # 🎯
        painter.end()
        img = pm.toImage()
        count = 0
        for y in range(img.height()):
            for x in range(img.width()):
                if img.pixelColor(x, y).alpha() > 0:
                    count += 1
        _EMOJI_WORKS = count > 150
        print(f"[icon-probe] emoji color test: {count} px visibili "
              f"-> {'EMOJI' if _EMOJI_WORKS else 'SIMBOLI'}")
    except Exception as e:
        print(f"[icon-probe] errore: {e}")
        _EMOJI_WORKS = False
    return _EMOJI_WORKS


def _render_emoji(emoji: str, color: str, size: int = 32):
    from PyQt6.QtGui import (
        QPixmap, QPainter, QFont, QIcon, QFontDatabase, QColor, QFontMetrics,
    )
    from PyQt6.QtCore import Qt
    size = max(8, int(size))
    fams = set(QFontDatabase.families())
    try:
        _s = QSettings("LilyEditor", "LilyPondEditor")
        _custom = _s.value("emoji_font_family", "", type=str)
    except Exception:
        _custom = ""
    chosen = None
    def _has_emoji_glyph(family):
        try:
            _f = QFont()
            _f.setFamily(family)
            _f.setPixelSize(18)
            _fm = QFontMetrics(_f)
            return _fm.inFontUcs4(0x1F3AF)
        except Exception:
            return False

    if _custom and _custom in fams and _has_emoji_glyph(_custom):
        chosen = _custom
    else:
        for cand in ("Noto Emoji", "Segoe UI Emoji", "Apple Color Emoji", "Symbola", "DejaVu Sans"):
            if cand in fams:
                chosen = cand
                break
    if chosen is None:
        chosen = "sans-serif"
    key = (emoji, color, size, chosen)
    cached = _EMOJI_PIX_CACHE.get(key)
    if cached is not None:
        return cached
    f = QFont()
    f.setFamily(chosen)
    f.setPixelSize(max(8, int(size * 0.75)))
    try:
        f.setStyleStrategy(QFont.StyleStrategy.NoFontMerging)
    except Exception:
        pass
    fm = QFontMetrics(f)
    text = emoji
    try:
        import json
        _ovr = QSettings("LilyEditor", "LilyPondEditor").value("emoji_overrides", "{}")
        if _ovr and _ovr != "{}":
            _d = json.loads(_ovr)
            if emoji in _d:
                text = _d[emoji]
    except Exception:
        pass
    if text and not fm.inFontUcs4(ord(text[0])):
        text = _EMOJI_TO_SYMBOL.get(emoji, "?")
        if text and not fm.inFontUcs4(ord(text[0])):
            for cand in ("DejaVu Sans", "Noto Sans Symbols 2", "Noto Sans Symbols", "Symbola", "Noto Sans"):
                if cand in fams:
                    _f2 = QFont()
                    _f2.setFamily(cand)
                    _f2.setPixelSize(max(8, int(size * 0.75)))
                    if QFontMetrics(_f2).inFontUcs4(ord(text[0])):
                        f = _f2
                        break
            else:
                text = "?"
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    painter.setFont(f)
    painter.setPen(QColor(color))
    painter.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, text)
    painter.end()
    icon = QIcon(pm)
    _EMOJI_PIX_CACHE[key] = icon
    _EMOJI_ICON_KEY[icon.cacheKey()] = emoji
    return icon

def _emoji_icon(emoji, color=None, size=32):
    if color is None:
        color = _EMOJI_FG or "#ffffff"
    return _render_emoji(emoji, color, size)

def _icon(theme_name, fallback=""):
    if theme_name:
        fb = _emoji_icon(fallback) if fallback else QIcon()
        return QIcon.fromTheme(theme_name, fb)
    if fallback:
        return _emoji_icon(fallback)
    return QIcon()

def translate_notes(code, lang):
    """Traduce \\key <nota> e \\relative <nota> nella lingua scelta."""
    import re as _re
    if lang == "english" or lang not in LANG_NOTES:
        return code
    m = LANG_NOTES[lang]
    def _sub_key(mo):
        return "\\key " + m.get(mo.group(1), mo.group(1))
    def _sub_rel(mo):
        return "\\relative " + m.get(mo.group(1), mo.group(1))
    code = _re.sub(r"\\key\s+([a-g])\b", _sub_key, code)
    code = _re.sub(r"\\relative\s+([a-g])\b", _sub_rel, code)
    return code


class _GVToolbarBtnSizeFilter(QObject):
    def __init__(self, host):
        super().__init__(host)
        self.host = host

    def eventFilter(self, obj, event):
        try:
            if event.type() == QEvent.Type.Show:
                is_candidate = False
                if isinstance(obj, QDialog):
                    is_candidate = True
                elif isinstance(obj, QWidget) and obj.isWindow():
                    is_candidate = True

                if is_candidate:
                    title = (obj.windowTitle() or "").lower()
                    cname = obj.metaObject().className().lower()
                    markers = ("impostazioni", "settings", "preferences", "preferenze", "option")
                    if any(mk in title for mk in markers) or "settings" in cname or "preferences" in cname:
                        if not obj.property("gv_btnsize_scheduled"):
                            obj.setProperty("gv_btnsize_scheduled", True)
                            QTimer.singleShot(0, lambda d=obj: self.host._inject_toolbar_btn_size_dialog(d))
        except Exception as exc:
            print("WARN filtro dimensione pulsanti:", exc)
        return False

def _refresh_emoji_icons(host=None):
    app = QApplication.instance()
    if app is None:
        return
    for top in app.topLevelWidgets():
        try:
            bars = top.findChildren(QToolBar)
        except Exception:
            continue
        for bar in bars:
            fg = _resolve_emoji_fg(bar)
            side = bar.iconSize().width() if bar.iconSize().width() > 0 else 24
            for act in bar.actions():
                if act.isSeparator():
                    continue
                emoji = act.property("gv_emoji")
                theme_name = act.property("gv_theme")
                if not emoji and not theme_name:
                    continue
                try:
                    if theme_name:
                        fb = _render_emoji(emoji, fg, side) if emoji else QIcon()
                        act.setIcon(QIcon.fromTheme(theme_name, fb))
                    else:
                        act.setIcon(_render_emoji(emoji, fg, side))
                except Exception:
                    pass

def _emoji_action(emoji, *args, **kwargs):
    act = QAction(_emoji_icon(emoji), *args, **kwargs)
    act.setProperty("gv_emoji", emoji)
    return act


class _ThemedFileDialog(QFileDialog):
    """QFileDialog che mostra una sidebar pulita con 'USB' e 'Home'."""

    def __init__(self, parent, title, directory, filt):
        super().__init__(parent, title, directory, filt)
        self.setOption(QFileDialog.Option.DontUseNativeDialog, True)
        # Aggiungi la voce USB alla sidebar una volta sola
        user = getpass.getuser()
        usb_path = f"/run/media/{user}"
        if os.path.isdir(usb_path):
            urls = list(self.sidebarUrls())
            usb_url = QUrl.fromLocalFile(usb_path)
            if usb_url not in urls:
                urls.append(usb_url)
                self.setSidebarUrls(urls)
        # Watcher che riscrive i testi degli item (Qt ricrea la sidebar spesso)
        self._sidebar_watcher = QTimer(self)
        self._sidebar_watcher.setInterval(200)
        self._sidebar_watcher.timeout.connect(self._watch_sidebar)
        self._sidebar_watcher.start()

    def _watch_sidebar(self):
        """Riscrive i testi degli item della sidebar direttamente nel model."""
        sidebar = self._find_sidebar_view()
        if sidebar is None:
            return
        model = sidebar.model()
        # Naviga fino al QStandardItemModel sottostante
        while hasattr(model, "sourceModel") and model.sourceModel() is not None:
            model = model.sourceModel()
        if not hasattr(model, "item"):
            return
        user = getpass.getuser()
        home = os.path.expanduser("~")
        usb_path = f"/run/media/{user}"
        for i in range(model.rowCount()):
            item = model.item(i, 0)
            if item is None:
                continue
            url = item.data(Qt.ItemDataRole.UserRole + 1)
            path = url.toLocalFile() if isinstance(url, QUrl) else ""
            if path == usb_path:
                if item.text() != "USB":
                    item.setText("USB")
            elif path == home:
                if item.text() != "Home":
                    item.setText("Home")

    def _find_sidebar_view(self):
        v = self.findChild(QListView, "sidebar")
        if v is not None:
            return v
        for v in self.findChildren(QListView):
            m = v.model()
            if m is not None and 0 < m.rowCount() <= 12:
                return v
        return None

class MainWindow(QMainWindow):
    def _inject_toolbar_btn_size_dialog(self, dialog):
        try:
            if dialog.property("gv_btnsize_injected"):
                return

            existing = dialog.findChildren(QSpinBox, "btnSizeSpin")
            if any(w.isVisible() for w in existing):
                dialog.setProperty("gv_btnsize_injected", True)
                return

            lay = dialog.layout()
            if lay is None:
                print("WARN: dialog impostazioni trovato, ma layout None.")
                return

            grp = QGroupBox("Toolbar")
            hb = QHBoxLayout(grp)
            hb.addWidget(QLabel("Dimensione pulsanti:"))

            spin = QSpinBox()
            spin.setObjectName("btnSizeSpin")
            spin.setRange(16, 48)
            spin.setSingleStep(2)
            spin.setSuffix(" px")
            spin.setToolTip("Dimensione pulsanti toolbar (16-48 px). Live e salvata.")
            spin.setValue(self._get_toolbar_btn_size())
            spin.valueChanged.connect(self._apply_toolbar_btn_size)
            hb.addWidget(spin)

            for lbl, val in (("Piccola", 20), ("Normale", 24), ("Grande", 32), ("Extra", 40)):
                b = QPushButton(lbl)
                b.clicked.connect(lambda _=False, v=val, s=spin: s.setValue(v))
                hb.addWidget(b)

            hb.addStretch(1)

            cls = lay.metaObject().className()
            if cls in ("QVBoxLayout", "QHBoxLayout", "QBoxLayout"):
                lay.insertWidget(0, grp)
            elif cls == "QFormLayout":
                lay.insertRow(0, "", grp)
            elif cls == "QGridLayout":
                lay.insertWidget(0, 0, grp)
            elif hasattr(lay, "addWidget"):
                lay.addWidget(grp)
            elif hasattr(lay, "addRow"):
                lay.addRow("", grp)
            else:
                print("WARN: layout impostazioni non riconosciuto:", cls)
                return

            dialog.setProperty("gv_btnsize_injected", True)
            try:
                lay.invalidate()
                dialog.updateGeometry()
            except Exception:
                pass
        except Exception as exc:
            print("WARN inject toolbar btn size:", exc)

    def _install_toolbar_btn_size_filter(self):
        if getattr(self, "_gv_btnsize_filter_installed", False):
            return
        app = QApplication.instance()
        if app is None:
            return
        filt = _GVToolbarBtnSizeFilter(self)
        # disabilitato: usiamo dialogo a schede
        # app.installEventFilter(filt)
        self._gv_btnsize_filter = filt
        self._gv_btnsize_filter_installed = True

    def showEvent(self, event):
        """Al primo show, installa il filtro per iniettare la sezione
        dimensione pulsanti nel dialog Impostazioni, poi applica la
        dimensione corrente a tutte le toolbar."""
        super().showEvent(event)
        pass  # iniezione disabilitata: dialogo a schede
        self._apply_toolbar_btn_size()
        QTimer.singleShot(0, lambda: _refresh_emoji_icons(self))

    def __init__(self):
        super().__init__()
        self.current_file = None
        self.settings = QSettings("LilyEditor", "LilyPondEditor")
        self._is_restoring = False
        # Flag: True quando una sessione e' "attivamente" tracciata.
        # False se l'utente ha caricato una sessione con "No": in tal
        # caso la sessione resta intatta (non si sporca con tab extra).
        self._session_tracking_active = False
        # Cartella di lavoro della sessione attiva (usata come punto di
        # partenza nei dialoghi Apri/Salva). None = nessuna cartella.
        self.current_session_root = None
        # Flag: quando e' True, on_tab_changed NON ricarica i file associati
        # (PDF/MIDI) per la nuova scheda.
        self._suppress_pdf_reload = False
        # Percorso del PDF-libro (il master compilato con \include). Se
        # siamo su una tab figlia, il PDF viewer carica il pdf-brano se
        # esiste e scrolla SEMPRE dall'inizio (non dalla posizione salvata).
        self._book_pdf_path = None

        # --- RICARICA AUTOMATICA DA MODIFICHE ESTERNE ---
        self._fs_watcher = QFileSystemWatcher(self)
        self._fs_watcher.fileChanged.connect(self._on_external_file_changed)
        self._external_change_timer = QTimer(self)
        self._external_change_timer.setSingleShot(True)
        self._external_change_timer.setInterval(400)
        self._external_change_timer.timeout.connect(self._process_external_change)
        self._external_pending_paths = set()
        # path -> (mtime, size) dell'ultimo contenuto caricato/salvato
        self._last_known_stat = {}
        # path -> timestamp dell'ultimo "carico volontario" (evita
        # di ricaricare per la nostra stessa scrittura)
        self._self_written_paths = set()

        # --- IDLE TIMER: rigenerazione indice + auto-compilazione ---
        self._pending_index_regen = None
        self._auto_compile_queue = []
        self._auto_compile_active = False
        # Flag: True dal momento in cui chiediamo di avviare l'indicizzazione
        # fino a quando il thread ci avvisa di aver finito. Evita che un
        # click sul pulsante durante la fase di "start in corso" venga
        # interpretato come "avvia una nuova indicizzazione".
        self._index_starting = False

        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        # Intervallo configurabile (default 30 sec). Vale sia per la
        # rigenerazione dell'indice sia per l'autocompilazione.
        _auto_to = self.settings.value("autocompile_interval_sec", 30, type=int)
        if _auto_to < 5:
            _auto_to = 5
        self._idle_timer.setInterval(_auto_to * 1000)
        self._idle_timer.timeout.connect(self._on_idle_timeout)
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)

        # --- FLAG FINGERING ---
        # True quando l'utente sta inserendo diteggiature dal pannello
        # "Inserimento Veloce". Si spegne dopo 5s di inattivita'.
        # Serve a limitare il "dirty check" del PDF (cerca prossima nota
        # dopo il cursore) ai soli casi in cui stai diteggiando in serie.
        self._fingering_active = False
        self._fingering_timer = QTimer(self)
        self._fingering_timer.setSingleShot(True)
        # Timeout configurabile (default 5 sec)
        _fingering_to = self.settings.value("fingering_timeout_sec", 5, type=int)
        if _fingering_to < 3:
            _fingering_to = 3
        self._fingering_timer.setInterval(_fingering_to * 1000)
        self._fingering_timer.timeout.connect(self._reset_fingering_flag)

        # --- AUTOSAVE ---
        # Salva periodicamente i file modificati senza bisogno di Ctrl+S.
        # Configurabile da Impostazioni (attivo/disattivo + intervallo).
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)  # si spegne dopo lo scatto
        self._autosave_timer.timeout.connect(self._autosave_tick)
        self._apply_autosave_settings()

        # Registro delle QAction della toolbar con icone temabili:
        # al cambio tema vengono reimpostate con l'icona giusta.
        self._themed_actions = []
        self._force_emoji_actions = set()
        # Set di QAction che devono SEMPRE usare l'emoji (mai l'icona
        # di sistema), perche' il loro aspetto dipende dallo stato
        # (es. Point & Click: 🎯 attivo / 🚫 disattivo).

        self.init_ui()
        self.shortcut_close_tab = QShortcut(QKeySequence("Ctrl+W"), self)
        self.shortcut_close_tab.setObjectName("Chiudi scheda")
        self.shortcut_close_tab.activated.connect(self.close_current_tab)
        self.shortcut_play_cursor = QShortcut(QKeySequence("Ctrl+Shift+Space"), self)
        self.shortcut_play_cursor.setObjectName("Play dal cursore")
        self.shortcut_temp_lily = QShortcut(QKeySequence("Ctrl+Alt+V"), self)
        self.shortcut_temp_lily.setObjectName("Scegli GNU LilyPond temporaneo")
        self.shortcut_temp_lily.activated.connect(self._choose_temp_lilypond)
        self.shortcut_play_cursor.activated.connect(self._play_from_cursor)

        # Applica geometria e stato dei dock PRIMA di show() (in main.py)
        # per evitare il "salto a sinistra" del primo disegno.
        # Il restoreGeometry e' normalmente applicato in load_last_file()
        # ma quello gira 50ms dopo show() -> finestra visibile che salta.
        if sys.platform != "win32":
            self._early_restore_geometry_state()

        QTimer.singleShot(50, self.delayed_startup)
        
    def _early_restore_geometry_state(self):
        """Applica geometria e stato dei dock dalla configurazione PRIMA
        di show(), cosi' la finestra non salta dopo il primo disegno."""
        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
            state = self.settings.value("windowState_v9")
            if state:
                self.restoreState(state)
        except Exception as e:
            print(f"[GV-STARTUP] early restore geometry: {e}")

    def delayed_startup(self):
        self.load_last_file()
        if self.tabs.count() == 0:
            self.new_file()
            
        # RIATTIVA LA CALAMITA ALL'AVVIO
        self.assorbi_spazio_vuoto()
        
    def init_ui(self):
        self.setWindowTitle("GalileVi - GNU LilyPond Editor")
        self.setGeometry(100, 100, 1200, 800)
        
        # --- IMPOSTA LA NUOVA ICONA DELL'APP ---
        current_dir = os.path.dirname(os.path.abspath(__file__))
        app_icon_path = os.path.join(current_dir, "..", "galilevi_icon.png")
        self.setWindowIcon(QIcon(app_icon_path))
        self.setDockOptions(QMainWindow.DockOption.AllowNestedDocks)
        # Margini finestra a zero (i separatori tra dock sono gestiti
        # dallo stile QMainWindow::separator nel tema globale).
        self.setContentsMargins(0, 0, 0, 0)
        
        # --- FORZA LE ICONE GRAFICHE ALLA STESSA GRANDEZZA ---
        self.setIconSize(QSize(24, 24))
        # ------------------------------------------------------
        
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        # --- Scorciatoie per navigare tra i tab ---
        from PyQt6.QtGui import QShortcut, QKeySequence
        self.shortcut_next_tab = QShortcut(QKeySequence("Ctrl+Tab"), self)
        self.shortcut_next_tab.setObjectName("Scheda successiva")
        self.shortcut_next_tab.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_next_tab.activated.connect(self._next_tab)
        self.shortcut_prev_tab = QShortcut(QKeySequence("Ctrl+Shift+Tab"), self)
        self.shortcut_prev_tab.setObjectName("Scheda precedente")
        self.shortcut_prev_tab.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.shortcut_prev_tab.activated.connect(self._prev_tab)
        # ------------------------------------------
        # Timer per debounce del caricamento file al cambio tab
        from PyQt6.QtCore import QTimer
        self._tab_load_timer = QTimer(self)
        self._tab_load_timer.setSingleShot(True)
        self._tab_load_timer.setInterval(0)  # immediato: load_pdf e' gia' veloce
        self._tab_load_timer.timeout.connect(self._do_deferred_tab_load)
        self._tab_load_pending = None
        self.tabs.setMovable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.tabs.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.tabs.setStyleSheet("""
            QTabBar::tab { background: #2b2b2b; color: #999999; padding: 8px 15px; border: 1px solid #1e1e1e; border-bottom: none; }
            QTabBar::tab:selected { background: #3c3c3c; color: #ffffff; font-weight: bold; }
            QTabWidget::pane { border: 1px solid #3c3c3c; padding: 0px; margin: 0px; }
        """)
        
        # --- CONTENITORE EDITOR + BARRA DI RICERCA ---
        self.editor_container = QWidget()
        editor_layout = QVBoxLayout(self.editor_container)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(0)
        
        self.find_bar = FindBar(self)
        self.find_bar.find_requested.connect(self.find_text)
        self.find_bar.replace_requested.connect(self.replace_text)
        self.find_bar.replace_all_requested.connect(self.replace_all_text)
        self.find_bar.close_requested.connect(self.find_bar.hide)
        self.find_bar.hide()
        
        editor_layout.addWidget(self.find_bar)
        editor_layout.addWidget(self.tabs)
        editor_size = self.settings.value("editor_font_size", 12, type=int)
        editor_percent = max(50, min(200, round(editor_size * 100 / 12)))
        self.editor_zoom_bar, self.editor_zoom_slider, self.editor_zoom_label = self._make_text_zoom_bar(
            "Editor", editor_percent, self._on_editor_zoom_changed)
        editor_layout.addWidget(self.editor_zoom_bar)
        # ---------------------------------------------
        
        self.pdf_viewer = PDFViewer()
        try:
            self.pdf_viewer.pdf_loaded.connect(self._refresh_bartoggle_tooltips)
        except Exception:
            pass
        self._pdf_diff_dialog = None
        self.pdf_viewer.word_clicked.connect(self.search_text_in_all_tabs)
        self.pdf_viewer.word_right_clicked.connect(self._on_pdf_word_right_clicked)
        
        from PyQt6.QtWidgets import QSplitter
        self.central_splitter = QSplitter(Qt.Orientation.Vertical)
        self.central_splitter.addWidget(self.pdf_viewer)
        
        from .dialogs.inline_dock import InlineNoteDock
        self.inline_note_dock = InlineNoteDock(self)
        self.inline_note_dock.apply_requested.connect(self._apply_inline_note)
        self.inline_note_dock.open_master_requested.connect(self._open_inline_note_in_master)
        self.inline_note_dock.close_requested.connect(self._hide_inline_note_dock)
        self.inline_note_dock.hide()
        self.central_splitter.addWidget(self.inline_note_dock)
        
        self.central_splitter.setCollapsible(0, False)
        self.central_splitter.setCollapsible(1, False)
        self.setCentralWidget(self.central_splitter)
        
        self.midi_viewer = MIDIViewer()

        from PyQt6.QtCore import QTimer
        self._midi_time_timer = QTimer(self)
        self._midi_time_timer.setInterval(33)  # 30 fps
        self._midi_time_timer.timeout.connect(self._on_midi_time_tick)
        self._elapsed_history = []  # filtro media mobile per stabilizzare
        self.midi_viewer.set_pdf_viewer(self.pdf_viewer)
        
        self.midi_panel = MidiPlayerPanel()
        # Stato iniziale: nessun MIDI ancora caricato
        self.midi_panel.set_playback_state("empty")
        
        self.log_text = LogConsole()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("background-color: #1e1e1e; color: #a8d1ff; font-family: monospace; border: none;")
        
        # --- NUOVO CONTENITORE TERMINALE CON BARRA INFERIORE ---
        self.log_container = QWidget()
        self.log_container.setMinimumWidth(0)
        self.log_container.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.log_text.setMinimumWidth(0)
        self.log_text.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        log_layout = QVBoxLayout(self.log_container)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(0)
        
        self.log_bottom_bar = QWidget()
        self.log_bottom_bar.setMinimumWidth(0)
        self.log_bottom_bar.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.log_bottom_bar.setStyleSheet("background-color: #323232; border-top: 1px solid #1e1e1e;")
        log_bottom_layout = QHBoxLayout(self.log_bottom_bar)
        log_bottom_layout.setContentsMargins(8, 4, 8, 4)
        
        self.log_status_label = QLabel("")
        self.log_status_label.setMinimumWidth(0)
        self.log_status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.log_status_label.setStyleSheet("color: #a8d1ff; font-size: 10pt; font-weight: bold;")
        
        from PyQt6.QtWidgets import QProgressBar
        self.compile_progress = QProgressBar()
        self.compile_progress.setMaximumWidth(140)
        self.compile_progress.setMinimumWidth(0)
        self.compile_progress.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.compile_progress.setFixedHeight(18)  # <-- Altezza aumentata per far respirare il testo
        self.compile_progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #555555;
                border-radius: 4px;
                text-align: center;
                color: #ffffff;          /* <-- Testo bianco e ben visibile */
                font-weight: bold;
                font-size: 11px;
                background-color: #1e1e1e;
            }
            QProgressBar::chunk {
                background-color: #ff7800; /* <-- Colore della barra in armonia con il tuo tema */
                border-radius: 3px;
            }
        """)
        self.compile_progress.hide()
        
        # Allinea tutto a destra
        terminal_size = self.settings.value("terminal_font_size", 11, type=int)
        terminal_percent = max(50, min(200, round(terminal_size * 100 / 11)))
        self.terminal_zoom_bar, self.terminal_zoom_slider, self.terminal_zoom_label = self._make_text_zoom_bar(
            "Terminale", terminal_percent, self._on_terminal_zoom_changed)
        log_bottom_layout.addWidget(self.terminal_zoom_bar)
        self._apply_terminal_font_size(terminal_size)
        log_bottom_layout.addStretch()
        log_bottom_layout.addWidget(self.log_status_label)
        log_bottom_layout.addSpacing(10)
        log_bottom_layout.addWidget(self.compile_progress)
        
        log_layout.addWidget(self.log_text)
        log_layout.addWidget(self.log_bottom_bar)
        # -------------------------------------------------------
        
        self.midi_viewer.midi_progress.connect(self.pdf_viewer.update_midi_progress)
        # DISATTIVATA: sostituita da note_played_timed (sync per misura)
        # self.midi_viewer.note_played.connect(self.pdf_viewer.update_note_position)
        self.midi_viewer.note_played_timed.connect(self.pdf_viewer.update_note_position_timed)
        
        self.midi_viewer.note_played.connect(self.proxy_highlight_midi_note)
        self.midi_viewer.playback_finished_signal.connect(self.proxy_clear_midi_highlight)
        
        self.pdf_viewer.note_clicked.connect(self.proxy_goto_line_column)
        self.pdf_viewer.note_shift_clicked.connect(
            self._on_note_shift_clicked)
        self.pdf_viewer.note_right_clicked.connect(
            self._on_note_right_clicked)
        self.pdf_viewer.note_long_pressed.connect(
            self._on_note_long_pressed)
        self.pdf_viewer.note_blank_clicked.connect(
            self._on_pdf_blank_clicked)
        self.pdf_viewer.note_hovered.connect(self.proxy_highlight_hover)
        self.pdf_viewer.note_unhovered.connect(self.proxy_clear_hover)
        # NOTA: word_clicked e' gia' collegato a search_text_in_all_tabs (sopra),
        # che e' file-aware (usa target_file per aprire/selezionare la scheda
        # corretta prima di cercare). Un secondo collegamento a
        # proxy_search_and_highlight_word girava DOPO su ogni click, ignorando
        # target_file e riposizionando il cursore con un criterio cieco
        # (piu' vicino al cursore attuale) -- vanificando lo switch di scheda
        # appena fatto. Rimosso: search_text_in_all_tabs basta da sola.
        self.log_text.error_clicked.connect(self._on_log_error_clicked)
        
        self.midi_panel.btn_play.clicked.connect(self.play_midi)
        self.midi_panel.btn_pause.clicked.connect(self._pause_midi)
        self.midi_panel.btn_stop.clicked.connect(self._stop_midi)
        self.midi_viewer.midi_progress.connect(self.midi_panel.progress_slider.setValue)
        self.midi_viewer.state_changed.connect(self.midi_panel.set_playback_state)
        self.midi_panel.seek_requested.connect(self.midi_viewer.seek_midi)
        self.midi_panel.play_from_cursor_requested.connect(self._play_from_cursor)
        self.midi_viewer.time_changed.connect(self._on_seek_display_update)
        self.midi_panel.vol_slider.valueChanged.connect(lambda v: self.midi_viewer.set_volume(v) if hasattr(self.midi_viewer, 'set_volume') else None)
        self.midi_panel.speed_changed.connect(lambda s: self.midi_viewer.set_speed(s) if hasattr(self.midi_viewer, 'set_speed') else None)
        self.midi_panel.apply_tempo_requested.connect(self._apply_tempo_to_file)
        self.midi_panel.count_in_changed.connect(lambda b: self.midi_viewer.set_count_in(b) if hasattr(self.midi_viewer, 'set_count_in') else None)
        
        allowed_areas = Qt.DockWidgetArea.AllDockWidgetAreas
        
        self.midi_dock = QDockWidget("MIDI", self)
        self.midi_dock.setObjectName("MidiDockWidget")
        self.midi_dock.setWidget(self.midi_panel)
        self.midi_dock.setAllowedAreas(allowed_areas)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.midi_dock)
        
        self.editor_dock = QDockWidget("Editor", self)
        self.editor_dock.setObjectName("EditorDockWidget")
        self.editor_dock.setWidget(self.editor_container) 
        self.editor_dock.setAllowedAreas(allowed_areas)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.editor_dock)
        
        self.log_dock = QDockWidget("Messaggi GNU LilyPond", self)
        self.log_dock.setObjectName("LogDockWidget")
        self.log_dock.setWidget(self.log_container) # <-- Modificato per usare il contenitore!
        self.log_dock.setAllowedAreas(allowed_areas)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.log_dock)

        from .structure_tree import StructureTreeDock
        self.structure_dock = StructureTreeDock(self)
        self.structure_dock.setAllowedAreas(allowed_areas)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.structure_dock)
        
        self.splitDockWidget(self.midi_dock, self.editor_dock, Qt.Orientation.Vertical)
        self.splitDockWidget(self.editor_dock, self.log_dock, Qt.Orientation.Vertical)
        self.splitDockWidget(self.editor_dock, self.structure_dock, Qt.Orientation.Horizontal)
        
        # La calamita reagisce al pannello dei messaggi
        self.log_dock.visibilityChanged.connect(self.assorbi_spazio_vuoto)
        self.log_dock.topLevelChanged.connect(self.assorbi_spazio_vuoto)
        if hasattr(self, 'structure_dock'):
            self.structure_dock.visibilityChanged.connect(self.assorbi_spazio_vuoto)
            self.structure_dock.topLevelChanged.connect(self.assorbi_spazio_vuoto)
        
        # La calamita reagisce anche al pannello MIDI
        self.midi_dock.visibilityChanged.connect(self.assorbi_spazio_vuoto)
        self.midi_dock.topLevelChanged.connect(self.assorbi_spazio_vuoto)
        
        self.compiler = LilyPondCompiler()
        self._temp_lilypond_cmd = None
        self.create_quick_insert_dock()
        self.create_menu_bar()
        self.create_toolbar()
        
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("Pronto")
        
        self.apply_app_theme()
        from .i18n import translate_widget
        translate_widget(self)

    def _make_text_zoom_bar(self, title, percent, callback):
        bar = QWidget()
        bar.setStyleSheet("background-color: palette(window); border-top: 1px solid palette(mid);")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 1, 8, 1)
        layout.setSpacing(4)
        bar.setFixedHeight(22)
        title_label = QLabel(title)
        title_label.setStyleSheet("color: palette(window-text); font-size: 9pt;")
        minus_button = QPushButton("−")
        minus_button.setFixedSize(22, 18)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(50, 200)
        slider.setSingleStep(5)
        slider.setPageStep(10)
        slider.setValue(percent)
        slider.setFixedSize(120, 18)
        slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 3px; background: rgb(90, 90, 90); border-radius: 1px; } "
            "QSlider::sub-page:horizontal { height: 3px; background: rgb(255, 120, 0); border-radius: 1px; } "
            "QSlider::handle:horizontal { width: 10px; height: 12px; margin: -5px 0; "
            "background: rgb(230, 230, 230); border-radius: 5px; }")
        plus_button = QPushButton("+")
        plus_button.setFixedSize(22, 18)
        value_label = QLabel(str(percent) + "%")
        value_label.setStyleSheet("color: palette(window-text); font-size: 9pt;")
        value_label.setMinimumWidth(38)
        minus_button.clicked.connect(
            lambda checked=False, s=slider: s.setValue(s.value() - 5))
        plus_button.clicked.connect(
            lambda checked=False, s=slider: s.setValue(s.value() + 5))
        slider.valueChanged.connect(callback)
        layout.addWidget(title_label)
        layout.addWidget(minus_button)
        layout.addWidget(slider)
        layout.addWidget(plus_button)
        layout.addWidget(value_label)
        layout.addStretch()
        return bar, slider, value_label

    def _on_editor_zoom_changed(self, percent):
        size = max(6, min(24, round(12 * percent / 100)))
        self._on_editor_font_size_changed(size)

    def _apply_terminal_font_size(self, size):
        from PyQt6.QtGui import QFont
        font = QFont("monospace", size)
        self.log_text.setFont(font)
        self.log_text.document().setDefaultFont(font)

    def _on_terminal_zoom_changed(self, percent):
        size = max(6, min(22, round(11 * percent / 100)))
        actual_percent = round(size * 100 / 11)
        self.settings.setValue("terminal_font_size", size)
        self._apply_terminal_font_size(size)
        self.terminal_zoom_slider.blockSignals(True)
        self.terminal_zoom_slider.setValue(actual_percent)
        self.terminal_zoom_slider.blockSignals(False)
        self.terminal_zoom_label.setText(str(actual_percent) + "%")

    def assorbi_spazio_vuoto(self, state=None):
        quick_w = self.quick_dock.width() if hasattr(self, 'quick_dock') and self.quick_dock.isVisible() else 0
        log_h = self.log_dock.height() if hasattr(self, 'log_dock') and self.log_dock.isVisible() else 0
        if log_h > 40:
            self.settings.setValue("log_dock_height", log_h)
        self.resizeDocks([self.editor_dock], [3000], Qt.Orientation.Vertical)
        def ripristina():
            if quick_w > 40 and self.quick_dock.isVisible() and abs(self.quick_dock.width() - quick_w) > 2:
                self.resizeDocks([self.quick_dock], [quick_w], Qt.Orientation.Horizontal)
            altezza = log_h or self.settings.value("log_dock_height", 0, type=int)
            if altezza > 40 and self.log_dock.isVisible() and abs(self.log_dock.height() - altezza) > 2:
                self.resizeDocks([self.log_dock], [altezza], Qt.Orientation.Vertical)
        QTimer.singleShot(0, ripristina)
        QTimer.singleShot(120, ripristina)

    def _hide_inline_note_dock(self):
        if getattr(self, 'inline_note_dock', None):
            self.inline_note_dock.hide()
            h = self.central_splitter.height()
            self.central_splitter.setSizes([h, 0])

    def get_current_editor(self):
        if (getattr(self, 'inline_note_dock', None) is not None
                and self.inline_note_dock.isVisible()
                and getattr(self, '_inline_note_ed', None) is not None):
            return self._inline_note_ed
        return self.tabs.currentWidget()

    def show_find_bar(self):
        self.find_bar.show()
        self.find_bar.search_input.setFocus()
        self.find_bar.search_input.selectAll()

    def proxy_highlight_midi_note(self, current_note, total_notes):
        ed = self.get_current_editor()
        if ed: ed.highlight_midi_note(current_note, total_notes)

    def proxy_clear_midi_highlight(self):
        ed = self.get_current_editor()
        if ed: ed.clear_midi_highlight()

    def _on_log_error_clicked(self, file_path, line, col, token=""):
        """Click su una riga di errore nel log: apre (o seleziona) il
        file e salta a (line, col). Se file_path e' vuoto, fallback
        al tab corrente."""
        import os
        if not file_path:
            # Fallback: salta sul tab corrente
            ed = self.get_current_editor()
            if ed:
                ed.goto_line_column(line, col, token)
                ed.setFocus()
            return
        # Prova: path assoluto? se non esiste, prova a risolverlo
        # relativo alla cartella della sessione corrente.
        target = file_path
        if not os.path.exists(target):
            root = getattr(self, "current_session_root", None)
            if root:
                candidate = os.path.join(root, file_path)
                if os.path.exists(candidate):
                    target = candidate
        if not os.path.exists(target):
            self.status_bar.showMessage(
                "File non trovato: %s" % file_path, 4000)
            return
        # Il file e' gia' aperto in un tab?
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            fp = getattr(ed, "filepath", None)
            if not fp:
                continue
            if (os.path.abspath(fp) == os.path.abspath(target)
                    or fp == target):
                self.tabs.setCurrentIndex(i)
                ed.goto_line_column(line, col, token)
                ed.setFocus()
                return
        # Non e' aperto: apri in un nuovo tab (o seleziona se gia' c'e')
        self.open_specific_file(target)
        # Dopo l'apertura, salta alla riga dell'errore
        ed = self.get_current_editor()
        if ed and getattr(ed, 'filepath', None):
            if os.path.abspath(ed.filepath) == os.path.abspath(target):
                ed.goto_line_column(line, col, token)
                ed.setFocus()
        # Dopo l'apertura, salta alla posizione
        ed = self.get_current_editor()
        if ed and getattr(ed, "filepath", None):
            if os.path.abspath(ed.filepath) == os.path.abspath(target):
                ed.goto_line_column(line, col, token)
                ed.setFocus()

    def proxy_goto_line_column(self, arg1, arg2, arg3=None):
        self._suppress_pdf_reload = True
        try:
            is_from_pdf = False
            file_path = None
            if isinstance(arg1, str):
                is_from_pdf = True
                file_path = arg1
                line = arg2
                col = arg3
                # Cerca se il file e' gia' aperto in una scheda di GalileVi
                import os
                file_name = os.path.basename(file_path)
                found_tab = False
                for i in range(self.tabs.count()):
                    ed = self.tabs.widget(i)
                    if (getattr(ed, 'filepath', None) == file_path
                            or self.tabs.tabText(i).replace("*", "") == file_name):
                        self.tabs.setCurrentIndex(i)
                        found_tab = True
                        break
                # Se il file non e' aperto (es. click su una parte
                # dall'ensemble scomposto), aprilo automaticamente.
                if not found_tab and os.path.isfile(file_path):
                    self.open_specific_file(file_path)
            else:
                line = arg1
                col = arg2

            ed = self.get_current_editor()
            if not ed:
                return

            # Se il click arriva dal PDF e il PDF e' "sporco" (uno dei .ly
            # e' piu' recente del PDF del master), la posizione line:col
            # del link textedit e' stale: invece di posizionare il cursore
            # su una colonna sbagliata, cerchiamo la prossima nota dopo
            # la posizione attuale del cursore.
            # Il "dirty check" (che cerca la prossima nota dopo il cursore
            # invece di usare la posizione stale del link textedit) si
            # attiva SOLO se l'utente sta diteggiando in serie (flag
            # "fingering" attivo). Altrimenti si usa sempre la posizione
            # del link, anche se stale.
            if (is_from_pdf and self._fingering_active
                    and self._is_pdf_dirty_for_file(file_path)):
                if self._goto_next_note_from_cursor(ed):
                    return

            ed.goto_line_column(line, col)
        finally:
            self._suppress_pdf_reload = False

        # Salva la posizione per un eventuale Shift+Click successivo.
        # Solo se il click arriva dal PDF (is_from_pdf), altrimenti i
        # nomi file_path/line/col potrebbero non esistere.
        if is_from_pdf:
            self._pdf_last_click = (file_path, line, col)
            # Un click normale invalida la selezione pendente:
            # l'utente sta ricominciando da capo.
            self._wrap_pending = None


    def _find_master_pdf(self):
        """Cerca tra i tab aperti un file "master" (con \\include) e
        ritorna il percorso del suo PDF, oppure None."""
        import os
        try:
            from .page_indexer import parse_includes
        except Exception:
            return None
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            fp = getattr(ed, 'filepath', None)
            if fp and os.path.exists(fp):
                try:
                    if parse_includes(fp):
                        pdf_path = os.path.splitext(fp)[0] + '.pdf'
                        if os.path.exists(pdf_path):
                            return pdf_path
                except Exception:
                    pass
        return None

    def _is_pdf_dirty_for_file(self, ly_path):
        """True se il file .ly e' piu' recente del PDF di riferimento.

        Il PDF di riferimento e':
          1. il PDF del master (file con \\include tra le tab aperte), se esiste
          2. altrimenti il PDF dello stesso file .ly (caso file singolo)
        """
        import os
        if not ly_path or not os.path.exists(ly_path):
            return False

        master_pdf = self._find_master_pdf()
        if not master_pdf or not os.path.exists(master_pdf):
            candidate = os.path.splitext(ly_path)[0] + '.pdf'
            if os.path.exists(candidate):
                master_pdf = candidate
            else:
                return False

        try:
            return os.path.getmtime(ly_path) > os.path.getmtime(master_pdf) + 0.5
        except Exception:
            return False

    def _goto_next_note_from_cursor(self, ed):
        """Cerca la prossima nota (lettera a-g in contesto musicale)
        dopo il cursore nell'editor e la seleziona. Ritorna True se
        trovata."""
        import re
        from PyQt6.QtGui import QTextCursor
        cursor = ed.textCursor()
        text = ed.toPlainText()
        start = cursor.selectionEnd() if cursor.hasSelection() else cursor.position()
        note_re = re.compile(
            r"(?:^|[\s{(|<])([a-g](?:is|es|as|eses|isis)*(?:[',]+)?(?:[!?]+)?)(\d*\.*)"
        )
        m = note_re.search(text, start)
        if not m:
            return False
        note_start = m.start(1)
        note_end = m.end(2) if m.group(2) else m.end(1)
        cur = ed.textCursor()
        cur.setPosition(note_start)
        cur.setPosition(note_end, QTextCursor.MoveMode.KeepAnchor)
        ed.setTextCursor(cur)
        ed.ensureCursorVisible()
        return True


    def proxy_highlight_hover(self, arg1, arg2=None, arg3=None):
        if isinstance(arg1, str):
            # Se siamo in hover in un multi-file, l'editor attivo potrebbe non essere
            # quello della nota evidenziata. Non saltiamo scheda per un hover, 
            # ma aggiorniamo solo se il nome file coincide.
            import os
            file_path = arg1
            line = arg2
            col = arg3
            
            ed = self.get_current_editor()
            if not ed: return
            
            # Se l'editor attivo non corrisponde al file di destinazione, ignoriamo l'hover visivo.
            current_path = getattr(ed, 'filepath', "")
            if current_path and current_path != file_path:
                return
        else:
            line = arg1
            col = arg2
            ed = self.get_current_editor()

        if ed: ed.highlight_hover(line, col)

    def _toggle_side_by_side(self, checked):
        """Attiva/disattiva la vista affiancata del PDF.
        Sincronizza menu e pulsante toolbar (evitando loop)."""
        if hasattr(self, 'pdf_viewer') and hasattr(self.pdf_viewer, 'set_side_by_side'):
            self.pdf_viewer.set_side_by_side(checked)
            stato = "attivata" if checked else "disattivata"
            self.status_bar.showMessage(f"Vista affiancata {stato}", 3000)

        # Sincronizza menu (senza scatenare di nuovo il segnale)
        try:
            if hasattr(self, 'side_by_side_action'):
                self.side_by_side_action.blockSignals(True)
                self.side_by_side_action.setChecked(checked)
                self.side_by_side_action.blockSignals(False)
        except Exception:
            pass

        # Sincronizza pulsante toolbar
        try:
            if hasattr(self, 'side_by_side_toolbar_action'):
                self.side_by_side_toolbar_action.blockSignals(True)
                self.side_by_side_toolbar_action.setChecked(checked)
                self.side_by_side_toolbar_action.blockSignals(False)
        except Exception:
            pass

    def _fit_quick_dock_width(self):
        """Ridimensiona il QuickDock alla larghezza ottimale del contenuto."""
        try:
            from PyQt6.QtWidgets import QToolButton
            from PyQt6.QtGui import QFontMetrics

            container = getattr(self, '_quick_container', None)
            if container is None:
                return
            container.adjustSize()

            w_container = container.sizeHint().width()

            max_header_w = 0
            for btn in container.findChildren(QToolButton):
                text = btn.text()
                if not text:
                    continue
                if not (text.startswith("\u25bc") or text.startswith("\u25b6")):
                    continue
                fm = QFontMetrics(btn.font())
                tw = fm.horizontalAdvance(text)
                if tw > max_header_w:
                    max_header_w = tw

            w_opt = max(w_container, max_header_w + 16)
            w_opt += 6
            w_opt = max(150, min(w_opt, 350))
            print(f"[QuickDock] container={w_container}px "
                  f"header={max_header_w}px -> {w_opt}px")
            self.resizeDocks([self.quick_dock], [w_opt],
                             Qt.Orientation.Horizontal)
        except Exception as e:
            print(f"[QuickDock] resizeDocks: {e}")

    def _toggle_quick_dock(self):
        """Mostra/nasconde il dock Inserimento Veloce."""
        visible = not self.quick_dock.isVisible()
        self.quick_dock.setVisible(visible)
        if visible:
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._fit_quick_dock_width)


    def _idle_start_on_user_input(self, event):
        from PyQt6.QtCore import QEvent
        et = event.type()
        if et in (
            QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease,
            QEvent.Type.MouseMove, QEvent.Type.KeyPress,
            QEvent.Type.Wheel, QEvent.Type.FocusIn,
        ):
            if getattr(self, '_idle_timer', None) is not None:
                self._idle_timer.start()

    def _is_midi_playing(self):
        """True se il player MIDI sta suonando in questo momento.
        Serve a sospendere autocompilazione e ricaricamento PDF
        mentre la barra di progresso sta seguendo la musica."""
        try:
            p = getattr(self, 'midi_viewer', None)
            if p is None:
                return False
            player = getattr(p, 'player', None)
            if player is None:
                return False
            if not player.isRunning():
                return False
            return bool(getattr(player, 'is_playing', False))
        except Exception:
            return False

    def _on_idle_timeout(self):
        # Se il MIDI sta suonando, rimanda: qualsiasi ricarica del PDF
        # in questo momento romperebbe la barra di progresso.
        if self._is_midi_playing():
            if getattr(self, '_idle_timer', None) is not None:
                self._idle_timer.start()
            return

        if getattr(self, '_pending_index_regen', None) is not None:
            if getattr(self, '_page_index_builder', None) is not None and self._page_index_builder.isRunning():
                return
            source, pdf = self._pending_index_regen
            self._pending_index_regen = None
            self.log_text.appendPlainText(
                "Il PC e' inattivo: avvio la rigenerazione dell'indice pagine "
                "in background (priorita' bassa)...")
            self._refresh_page_index(source, pdf, force=True)
            return

        # Autosave PRIMA di autocompilare: l'autocompilazione legge dal
        # disco, quindi le ultime modifiche non salvate devono essere
        # scritte sul file .ly.
        try:
            self._autosave_tick()
        except Exception:
            pass

        if getattr(self, 'is_compiling', False):
            return
        if getattr(self, '_auto_compile_active', False):
            return
        if self._auto_compile_queue:
            return
        dirty = self._collect_dirty_files()
        if not dirty:
            return
        self._auto_compile_queue = dirty
        self._auto_compile_next()

    def _collect_dirty_files(self):
        import os
        if not self.tabs.count():
            return []
        master_path = None
        try:
            from .page_indexer import parse_includes
            for i in range(self.tabs.count()):
                ed = self.tabs.widget(i)
                fp = getattr(ed, 'filepath', None)
                if fp and os.path.exists(fp):
                    try:
                        if parse_includes(fp):
                            master_path = fp
                            break
                    except Exception:
                        pass
        except Exception:
            pass
        candidates = []
        seen = set()

        def _is_dirty_simple(ly_path):
            if not ly_path or not os.path.exists(ly_path):
                return False
            pdf_path = os.path.splitext(ly_path)[0] + '.pdf'
            if not os.path.exists(pdf_path):
                return False
            try:
                return os.path.getmtime(ly_path) > os.path.getmtime(pdf_path) + 1.0
            except Exception:
                return False

        def _is_dirty_master(ly_path):
            if not ly_path or not os.path.exists(ly_path):
                return False
            pdf_path = os.path.splitext(ly_path)[0] + '.pdf'
            if not os.path.exists(pdf_path):
                return False
            try:
                pdf_mtime = os.path.getmtime(pdf_path)
                if os.path.getmtime(ly_path) > pdf_mtime + 1.0:
                    return True
            except Exception:
                return False
            try:
                from .page_indexer import _all_included_files
                for inc in _all_included_files(ly_path):
                    try:
                        if os.path.exists(inc) and os.path.getmtime(inc) > pdf_mtime + 1.0:
                            return True
                    except Exception:
                        continue
            except Exception:
                pass
            return False

        if master_path and _is_dirty_master(master_path):
            candidates.append((master_path, True))
            seen.add(os.path.abspath(master_path))

        ed = self.get_current_editor()
        if ed:
            fp = getattr(ed, 'filepath', None)
            if fp:
                fabs = os.path.abspath(fp)
                if fabs not in seen and _is_dirty_simple(fp):
                    if not (master_path and fabs == os.path.abspath(master_path)):
                        candidates.append((fp, False))
                        seen.add(fabs)
        return candidates

    def _auto_compile_next(self):
        if not self._auto_compile_queue:
            self._auto_compile_active = False
            return
        filepath, is_master = self._auto_compile_queue.pop(0)
        import os
        if not os.path.exists(filepath):
            self._auto_compile_next()
            return
        self._auto_compile_active = True
        kind = "master" if is_master else "brano"
        self.log_text.appendPlainText(
            f"Auto-compilazione ({kind}): {os.path.basename(filepath)} "
            f"(priorita' bassa)...")
        self.status_bar.showMessage(
            f"Auto-compilazione in background: {os.path.basename(filepath)}", 5000)
        self.compiler.compile(
            filepath,
            lambda ok, out, pdf, midi: self._on_auto_compile_complete(
                ok, out, pdf, midi, filepath, is_master),
            None, nice=True)

    def _on_auto_compile_complete(self, success, output, pdf_path, midi_path,
                                   source_file, is_master):
        import os
        if success:
            self.log_text.appendPlainText(
                f"Auto-compilazione completata: {os.path.basename(source_file)}")
            current_ed = self.get_current_editor()
            current_fp = getattr(current_ed, 'filepath', None) if current_ed else None
            try:
                is_current = (current_fp and
                    os.path.abspath(current_fp) == os.path.abspath(source_file))
            except Exception:
                is_current = False
            # IMPORTANTE: ricarica PDF/MIDI nel viewer SOLO se la scheda
            # attiva e' il file appena compilato. Se l'auto-compilazione
            # riguarda un file diverso (es. il master mentre l'utente lavora
            # su un figlio), NON toccare il viewer: l'utente deve rimanere
            # sul file su cui sta lavorando. Il PDF su disco e' aggiornato
            # comunque; quando l'utente tornera' sul file compilato, il
            # viewer carichera' la versione fresca.
            if not is_current and not is_master:
                # Nessun match: non ricaricare niente
                self._auto_compile_next()
                return

            # Se il MIDI sta suonando, NON ricaricare il PDF: la barra
            # di progresso verrebbe ricostruita da zero e "salterebbe".
            # Il PDF su disco e' comunque aggiornato; al termine della
            # riproduzione (o al prossimo cambio scheda) verra' caricato.
            if self._is_midi_playing():
                self.log_text.appendPlainText(
                    "Auto-compilazione completata (PDF non ricaricato: MIDI in riproduzione).")
                self._auto_compile_next()
                return

            if is_current:
                if pdf_path and os.path.exists(pdf_path):
                    # Invalida cache: il contenuto del PDF e' cambiato
                    try:
                        self.pdf_viewer.invalidate_cache()
                    except Exception:
                        pass
                    # Salva posizione corrente del viewer (per il restore)
                    try:
                        if hasattr(self.pdf_viewer, '_page_items') and self.pdf_viewer._page_items:
                            v_cur = self.pdf_viewer._view.verticalScrollBar().value()
                            h_cur = self.pdf_viewer._view.horizontalScrollBar().value()
                            if not hasattr(self, 'pdf_positions'):
                                self.pdf_positions = {}
                            self.pdf_positions[pdf_path] = (v_cur, h_cur)
                    except Exception:
                        pass
                    # Congela il repaint della viewport durante il load
                    # (come fa on_compile_complete manuale): evita flash
                    # e movimento visibile. Riattivato in _finalize_load.
                    try:
                        if hasattr(self.pdf_viewer, '_view'):
                            self.pdf_viewer._view.setUpdatesEnabled(False)
                    except Exception:
                        pass
                    restore_cur = getattr(self, 'pdf_positions', {}).get(pdf_path, (0, 0))
                    self.current_loaded_pdf = pdf_path
                    self.pdf_viewer.load_pdf(pdf_path, restore_from=restore_cur)
                    self.update_pdf_ui(pdf_path)
                if midi_path and os.path.exists(midi_path):
                    self.midi_viewer.load_midi(midi_path)
                    self.midi_panel.file_combo.clear()
                    self.midi_panel.file_combo.addItem(os.path.basename(midi_path))
                    self._sync_tempo_from_editor()
        else:
            self.log_text.appendPlainText(
                f"Auto-compilazione fallita: {os.path.basename(source_file)}.")
        self._auto_compile_next()

    def rigenera_page_index(self):
        """Pulsante toggle: se non in corso, avvia (con conferma) la
        ricostruzione dell'indice; se in corso, interrompe subito."""
        import os
        from PyQt6.QtWidgets import QMessageBox

        # Se e' in corso (o sta partendo), ferma
        in_corso = (
            getattr(self, '_index_starting', False)
            or (getattr(self, '_page_index_builder', None) is not None
                and self._page_index_builder.isRunning())
        )
        if in_corso:
            self.log_text.appendPlainText("Richiesta interruzione indicizzazione...")
            self.status_bar.showMessage("Interruzione indicizzazione in corso...")
            self._index_starting = False
            try:
                if getattr(self, '_page_index_builder', None) is not None:
                    self._page_index_builder.stop()
            except Exception as e:
                self.log_text.appendPlainText(f"Errore stop: {e}")
            self._set_index_button_state(False)
            return

        ed = self.get_current_editor()
        if not ed:
            return
        filepath = getattr(ed, 'filepath', None)
        if not filepath or not os.path.exists(filepath):
            QMessageBox.warning(self, "Attenzione",
                "Apri e salva un file GNU LilyPond prima di rigenerare l'indice.")
            return

        try:
            from .page_indexer import parse_includes
            if not parse_includes(filepath):
                QMessageBox.information(self, "Info",
                    "Questo file non contiene \\include: non e' un file-libro.\n\n"
                    "L'indice pagine serve solo per i file che includono altri file.")
                return
        except Exception:
            pass

        index_file = os.path.splitext(os.path.abspath(filepath))[0] + '.pageindex.json'
        try:
            if os.path.exists(index_file):
                os.remove(index_file)
                self.log_text.appendPlainText("Cache indice rimossa.")
        except Exception as e:
            self.log_text.appendPlainText(f"Errore rimozione cache: {e}")

        self._pending_index_regen = None
        if getattr(self, '_idle_timer', None) is not None:
            self._idle_timer.stop()

        self.log_text.appendPlainText(
            "Rigenerazione indice pagine in corso (compilazione wrapper temporaneo)..."
        )
        self.status_bar.showMessage("Rigenerazione indice pagine in corso...")

        pdf_path = os.path.splitext(filepath)[0] + '.pdf'
        self._refresh_page_index(filepath, pdf_path, force=True)

    def _clean_individual_pdfs(self):
        """Rimuove i pdf individuali dei singoli brani (tutti i .pdf accanto
        ai .ly inclusi, TRANNE il pdf-libro principale). Chiede conferma
        prima di cancellare."""
        import os
        from PyQt6.QtWidgets import QMessageBox

        current = getattr(self, 'current_file', None)
        if not current:
            QMessageBox.information(self, "Info", "Nessun file aperto.")
            return

        master_dir = os.path.dirname(current)
        master_pdf = os.path.splitext(current)[0] + ".pdf"

        pdf_to_delete = []
        for root, _dirs, files in os.walk(master_dir):
            for fname in files:
                if not fname.lower().endswith(".pdf"):
                    continue
                full_pdf = os.path.join(root, fname)
                if os.path.abspath(full_pdf) == os.path.abspath(master_pdf):
                    continue  # non toccare il pdf-libro
                # Solo se accanto c'è un .ly corrispondente
                base = os.path.splitext(full_pdf)[0]
                if os.path.exists(base + ".ly"):
                    pdf_to_delete.append(full_pdf)

        if not pdf_to_delete:
            QMessageBox.information(self, "Pulizia", "Nessun pdf-brano individuale da rimuovere.")
            return

        reply = QMessageBox.question(
            self, "Conferma pulizia",
            f"Verranno rimossi {len(pdf_to_delete)} pdf-brani individuali.\n\n"
            f"Il pdf-libro principale NON verra' toccato.\n\nProcedere?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        count = 0
        errors = []
        for pdf in pdf_to_delete:
            try:
                os.remove(pdf)
                count += 1
            except Exception as e:
                errors.append(f"{pdf}: {e}")

        msg = f"Rimossi {count} pdf-brani."
        if errors:
            msg += f"\n\n{len(errors)} errori:\n" + "\n".join(errors[:5])
        QMessageBox.information(self, "Pulizia completata", msg)
        self.status_bar.showMessage(f"Pulizia: rimossi {count} pdf-brani.", 5000)

    def close_current_tab(self):
        current_idx = self.tabs.currentIndex()
        if current_idx >= 0:
            # Se in passato avevi già creato una funzione "close_tab" per la 'X' delle schede, 
            # la richiamiamo per fare un salvataggio sicuro. Altrimenti chiudiamo e basta.
            if hasattr(self, 'close_tab'):
                self.close_tab(current_idx)
            else:
                self.tabs.removeTab(current_idx)

    def proxy_clear_hover(self):
        ed = self.get_current_editor()
        if ed: ed.clear_hover()

    def proxy_search_and_highlight_word(self, word):
        ed = self.get_current_editor()
        if ed: ed.search_and_highlight_word(word)

    # --- FUNZIONE DEFINITIVA: Finestra di Ricerca Font Personalizzata ---
    def insert_font_markup(self):
        ed = self.get_current_editor()
        if not ed:
            return
        from .dialogs.font_dialog import run_font_dialog
        run_font_dialog(ed, self, self.status_bar)

    def add_new_tab(self, filename="Senza nome", content="", filepath=None):
        new_editor = LilyPondEditor()
        new_editor.font_size_changed.connect(
            self._on_editor_font_size_changed)
        new_editor.setPlainText(content)
        new_editor.filepath = filepath
        # Parte come "non modificato" dopo il setPlainText
        try:
            new_editor.document().setModified(False)
        except Exception:
            pass

        index = self.tabs.addTab(new_editor, filename)
        # Connessioni per asterisco e autosave:
        # - modificationChanged: gestisce l'asterisco '*' sul titolo
        # - contentsChanged: ad OGNI modifica, resetta il timer autosave
        try:
            new_editor.document().modificationChanged.connect(
                lambda modified, ed=new_editor: self._update_tab_modified(ed, modified)
            )
            new_editor.document().contentsChanged.connect(self._on_contents_changed)
            new_editor.selectionChanged.connect(
                self._on_editor_selection_changed)
            new_editor.cursorPositionChanged.connect(
                self._on_editor_selection_changed)
        except Exception:
            pass
        self.tabs.setCurrentIndex(index)
        # Auto-aggiorna la sessione attiva (se c'e')
        self._update_current_session()
        return new_editor

    def _update_tab_modified(self, editor, modified):
        """Aggiunge/rimuove l'asterisco '*' dal titolo della tab quando
        l'editor passa da modificato a non modificato (e viceversa)."""
        try:
            idx = self.tabs.indexOf(editor)
            if idx < 0:
                return
            current = self.tabs.tabText(idx)
            base = current.rstrip("*")
            if modified:
                self.tabs.setTabText(idx, base + "*")
            else:
                self.tabs.setTabText(idx, base)
        except Exception:
            pass

    def _on_contents_changed(self):
        """Chiamato ad OGNI modifica di qualsiasi editor: riavvia il timer
        di autosave cosi' il salvataggio avviene N secondi dopo l'ultima
        modifica (non dopo la prima)."""
        if not hasattr(self, '_autosave_timer'):
            return
        enabled = self.settings.value("autosave_enabled", True, type=bool)
        if not enabled:
            return
        # start() su un timer gia' attivo lo resetta (parte da capo)
        self._autosave_timer.start()

    # --- SUPPORTO FILE NON SALVATI (/tmp) ---
    def _get_unsaved_tmp_path(self, ed):
        """Ritorna (creandolo se serve) il path in /tmp per un editor
        'Senza nome'. Il file viene creato una volta sola per editor."""
        tmp = getattr(ed, '_unsaved_tmp_path', None)
        if tmp and os.path.isdir(os.path.dirname(tmp)):
            return tmp
        try:
            fd, path = tempfile.mkstemp(
                prefix="galilevi_unsaved_", suffix=".ly")
            os.close(fd)
        except Exception:
            return None
        ed._unsaved_tmp_path = path
        return path

    def _cleanup_unsaved_tmp(self, ed):
        """Cancella il file temporaneo dell'editor se esiste."""
        tmp = getattr(ed, '_unsaved_tmp_path', None)
        if not tmp:
            return
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except Exception:
            pass
        ed._unsaved_tmp_path = None

    def _has_unsaved_changes(self, ed):
        """True se l'editor ha modifiche mai salvate dall'utente."""
        try:
            return ed.document().isModified()
        except Exception:
            return False

    def _is_unsaved_file(self, ed):
        """True se l'editor non ha mai avuto un filepath reale
        (mai fatto Salva/Salva come)."""
        fp = getattr(ed, 'filepath', None)
        return not fp

    def _clear_tab_asterisk(self, editor):
        """Rimuove l'asterisco dal titolo (chiamato dopo un salvataggio)."""
        try:
            idx = self.tabs.indexOf(editor)
            if idx >= 0:
                current = self.tabs.tabText(idx)
                if current.endswith("*"):
                    self.tabs.setTabText(idx, current.rstrip("*"))
        except Exception:
            pass

    def close_tab(self, index):
        ed = self.tabs.widget(index)
        # Dialog se ci sono modifiche mai salvate su un file "Senza nome"
        if ed and self._has_unsaved_changes(ed) and self._is_unsaved_file(ed):
            name = self.tabs.tabText(index).rstrip("*").strip() or "Senza nome"
            reply = QMessageBox.question(
                self, "File non salvato",
                f"Il file \"{name}\" non e' mai stato salvato.\n"
                "Vuoi salvarlo adesso?",
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                return
            if reply == QMessageBox.StandardButton.Save:
                self.tabs.setCurrentIndex(index)
                self.save_file_as()
                # Se ancora modificato -> l'utente ha annullato Salva come
                if self._has_unsaved_changes(ed):
                    return
        # Pulisci eventuale temp prima di chiudere
        if ed:
            fp = getattr(ed, 'filepath', None)
            self._cleanup_unsaved_tmp(ed)
            if fp:
                remaining = False
                for i in range(self.tabs.count()):
                    if i == index:
                        continue
                    e2 = self.tabs.widget(i)
                    if getattr(e2, 'filepath', None) == fp:
                        remaining = True
                        break
                if not remaining:
                    try:
                        if fp in self._fs_watcher.files():
                            self._fs_watcher.removePath(fp)
                    except Exception:
                        pass
                    self._last_known_stat.pop(fp, None)

        # Flag per differire il caricamento del PDF della nuova tab.
        # Senza questo, removeTab() innesca on_tab_changed() ->
        # load_associated_files() -> load_pdf() in modo SINCRONO,
        # bloccando la UI per 1-2 secondi.
        self._defer_pdf_load = True
        self.tabs.removeTab(index)

        # Auto-aggiorna la sessione caricata (se c'e')
        self._update_current_session()
        if self.tabs.count() == 0:
            self.pdf_viewer.clear()
            self.current_file = None
            self.current_loaded_pdf = None
            self.update_pdf_ui(None)
            self.update_window_title()
            self.status_bar.showMessage("Tutte le schede chiuse")

    def _next_tab(self):
        """Passa al tab successivo (ciclico)."""
        if self.tabs.count() <= 1:
            return
        idx = (self.tabs.currentIndex() + 1) % self.tabs.count()
        self.tabs.setCurrentIndex(idx)

    def _prev_tab(self):
        """Passa al tab precedente (ciclico)."""
        if self.tabs.count() <= 1:
            return
        idx = (self.tabs.currentIndex() - 1) % self.tabs.count()
        self.tabs.setCurrentIndex(idx)

    def on_tab_changed(self, index):
        import time as _t
        _t_tab = _t.time()
        if index == -1: return

        if getattr(self, '_is_restoring', False): return

        # Se il MIDI sta suonando (o e' in pausa), fermalo in modo pulito
        # prima di cambiare scheda: il file MIDI sta per cambiare e il
        # player rimarrebbe disallineato (Stop/Pausa non funzionerebbero
        # piu', Play farebbe rewind).
        try:
            if (hasattr(self, 'midi_viewer') and self.midi_viewer
                    and self.midi_viewer.player
                    and self.midi_viewer.player.isRunning()):
                self.midi_viewer.stop_midi()
        except Exception:
            pass

        ed = self.tabs.widget(index)
        filepath = getattr(ed, 'filepath', None)
        
        self.current_file = filepath
        self.update_window_title()
        
        # --- AGGIORNAMENTO ICONA POINT & CLICK ---
        if hasattr(self, 'update_pnc_icon'):
            self.update_pnc_icon()
        # -----------------------------------------
        
        if filepath:
            # Debounce: se l'utente cambia tab velocemente (Ctrl+Tab),
            # aspettiamo 150ms per caricare solo l'ultimo file.
            print(f"[TAB] pending={filepath}")
            self._tab_load_pending = filepath
            self._do_deferred_tab_load()
        else:
            tmp = getattr(ed, '_unsaved_tmp_path', None)
            tmp_pdf = tmp.rsplit('.', 1)[0] + '.pdf' if tmp else None
            if tmp and tmp_pdf and os.path.exists(tmp_pdf):
                self._tab_load_pending = tmp
                self._do_deferred_tab_load()
            else:
                self.current_loaded_pdf = None
                self.pdf_viewer.clear()
                self.update_pdf_ui(None)
            self.update_documents_menu()

    def _do_deferred_tab_load(self):
        """Carica il file associato al tab corrente (chiamato dal timer
        di debounce, 150ms dopo l'ultimo cambio tab)."""
        filepath = self._tab_load_pending
        self._tab_load_pending = None
        if not filepath:
            return
        import time as _t3; _t3a = _t3.time()
        # Verifica che il filepath corrisponda ancora al tab corrente
        ed = self.get_current_editor()
        if not ed or (getattr(ed, 'filepath', None) != filepath and getattr(ed, '_unsaved_tmp_path', None) != filepath):
            print(f"[TAB] skip (tab cambiato)")
            return
        try:
            self.load_associated_files(filepath)
        except Exception as e:
            print(f"[TAB] Errore load_associated_files: {e}")

    def new_from_wizard(self):
        dialog = ScoreWizardDialog(self)
        if dialog.exec():
            # Genera il codice in base alle scelte dell'utente
            generated_code = dialog.generate_lilypond_code()
            
            # Crea un nuovo tab nominandolo con il titolo scelto (se presente)
            tab_name = dialog.in_title.text().strip() if dialog.in_title.text() else "Senza nome"
            self.add_new_tab(tab_name, generated_code)
            self.status_bar.showMessage("Spartito generato tramite Wizard")

    def new_file(self):
        default_content = r"""\version "2.24.0"
\language "english"

\include "gui.ly"

dita = {
  \override StringNumber.add-stem-support = ##t
  \override StrokeFinger.avoid-slur = #'outside
  \override StrokeFinger.add-stem-support = ##t
  \override StrokeFinger.font-size = #-5
  \override StringNumber.staff-padding = #'1.5
  \override Staff.OttavaBracket.dash-period = #0.2
  \override StringNumber.bound-details.down.padding = #2
  \override Accidental.extra-offset = #'(0.25 . 0)
  \override Fingering.extra-offset = #'(0.25 . 0)
  \override Glissando.extra-offset = #'(-0.25 . 0)
  \override Glissando.bound-details.right.padding = #1.5
  \override Glissando.minimum-length = #5
  \override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
  \override Glissando.thickness = #2
  \override Score.Arpeggio.X-offset = #'-1.5
  %  \override NoteColumn.ignore-collision = ##t
}

\paper {
  #(set-paper-size "a4")
  % Aggiunge spazio per i nomi degli strumenti
  indent = 28\mm
}

global = {
  \key c \major
  \time 4/4
  \tempo 4=100
}

scoreAGuitarVoiceOne = \relative c' {
  \global \dita
  % Qui segue la musica.
  
  
}

\score {
  \new Staff \with {
    midiInstrument = "acoustic guitar (nylon)"
  } { 
    \clef "treble_8"
    \scoreAGuitarVoiceOne
  }
  
  \layout { }
  
  \header {
    title = "TITOLO"
    subtitle = "SOTTOTITOLO"
    meter = "STRUMENTO"
    composer = "COMPOSITORE"
    poet = "REVISORE"
    tagline = ##f
  }
}

% Il blocco \midi con \unfoldRepeats serve per far
% suonare i \repeat volta nel file MIDI generato.
\score {
  \new Voice {
    \unfoldRepeats \new StaffGroup
    <<
      \new Staff \with {
        midiInstrument = "acoustic guitar (nylon)"
      } {
        \clef "treble_8"
        \scoreAGuitarVoiceOne
      }
    >>
  }
  \midi {
    \tempo 8 = 120
  }
}
"""

        # Applica la lingua di default (QSettings) al contenuto base
        _lang = self.settings.value("default_language", "english")
        default_content = translate_notes(default_content, _lang)
        self.add_new_tab("Senza nome", default_content)
        self.status_bar.showMessage("Nuovo file creato con template di base")
        
    def open_file(self, start_dir=None):
        if not isinstance(start_dir, str) or not start_dir:
            start_dir = getattr(self, 'current_session_root', None) or ""
        dlg = _ThemedFileDialog(self, "Apri file GNU LilyPond", start_dir,
                                "GNU LilyPond Files (*.ly *.ily);;Tutti i file (*.*)")
        dlg.setFileMode(QFileDialog.FileMode.ExistingFile)
        file_path = ""
        if dlg.exec():
            selected = dlg.selectedFiles()
            if selected:
                file_path = selected[0]
        
        if file_path:
            self.open_specific_file(file_path)

    def open_file_from_current_folder(self):
        ed = self.tabs.currentWidget()
        filepath = getattr(ed, 'filepath', None) if ed else None
        start_dir = os.path.dirname(filepath) if filepath else ""
        if start_dir and os.path.isdir(start_dir):
            self.open_file(start_dir)
        else:
            self.status_bar.showMessage("Nessun file attuale salvato: uso la cartella di lavoro")
            self.open_file()

    def save_file_as(self):
        ed = self.tabs.currentWidget()
        if not ed: return
        
        start_dir = getattr(self, 'current_session_root', None) or ""
        dlg = _ThemedFileDialog(self, "Salva file GNU LilyPond come", start_dir,
                                "GNU LilyPond Files (*.ly);;Tutti i file (*.*)")
        dlg.setFileMode(QFileDialog.FileMode.AnyFile)
        dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        file_path = ""
        if dlg.exec():
            selected = dlg.selectedFiles()
            if selected:
                file_path = selected[0]
        
        if file_path:
            self.save_to_file(file_path)

    def open_specific_file(self, file_path):
        if os.path.exists(file_path):
            for i in range(self.tabs.count()):
                ed = self.tabs.widget(i)
                if getattr(ed, 'filepath', None) == file_path:
                    self.tabs.setCurrentIndex(i)
                    self.status_bar.showMessage(f"Selezionata scheda: {os.path.basename(file_path)}")
                    return

            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                self.add_new_tab(os.path.basename(file_path), content, file_path)
                self._register_watch_for_path(file_path)
                self._remember_stat(file_path)
                
                if not getattr(self, '_is_restoring', False):
                    self.load_associated_files(file_path)
                    self.save_last_file()
                    self.add_recent_file(file_path)
                    
                self.status_bar.showMessage(f"File aperto in nuova scheda: {file_path}")
            except Exception as e:
                if not getattr(self, '_is_restoring', False):
                    QMessageBox.critical(self, "Errore", f"Impossibile aprire il file: {e}")
        else:
            if not getattr(self, '_is_restoring', False):
                QMessageBox.warning(self, "Attenzione", f"Il file non esiste più:\n{file_path}")
                self.add_recent_file(file_path) 
                recent = self.settings.value("recent_files", [])
                if file_path in recent:
                    recent.remove(file_path)
                    self.settings.setValue("recent_files", recent)
                    self.update_recent_files_menu()

    def _register_watch_for_path(self, path):
        """Aggiunge il path al watcher se non gia' presente."""
        if not path:
            return
        try:
            if path in self._fs_watcher.files():
                return
            if os.path.isfile(path):
                self._fs_watcher.addPath(path)
        except Exception:
            pass

    def _remember_stat(self, path):
        if not path:
            return
        try:
            st = os.stat(path)
            self._last_known_stat[path] = (st.st_mtime, st.st_size)
        except OSError:
            pass

    def _on_external_file_changed(self, path):
        """Slot QFileSystemWatcher.fileChanged."""
        if not self.auto_reload_action.isChecked():
            return
        self._external_pending_paths.add(path)
        self._external_change_timer.start()

    def _show_external_diff_dialog(self, path, old_text, new_text):
        import difflib
        import html
        from PyQt6.QtGui import QFont
        from PyQt6.QtWidgets import (
            QDialog, QHBoxLayout, QLabel, QPushButton, QTextEdit,
            QVBoxLayout,
        )

        diff = list(difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile="Versione in GalileVi",
            tofile="Versione su disco",
            lineterm="",
            n=3,
        ))
        added = sum(
            1 for line in diff
            if line.startswith("+") and not line.startswith("+++")
        )
        removed = sum(
            1 for line in diff
            if line.startswith("-") and not line.startswith("---")
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("File modificato esternamente")
        dialog.resize(920, 660)

        layout = QVBoxLayout(dialog)
        summary = QLabel(
            f"Il file {os.path.basename(path)} e' stato modificato "
            f"da un altro programma.\n"
            f"Righe aggiunte: {added}    Righe rimosse: {removed}\n"
            "Vuoi ricaricare la versione su disco?"
        )
        summary.setWordWrap(True)
        layout.addWidget(summary)

        view = QTextEdit()
        view.setReadOnly(True)
        view.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        font = QFont("Monospace")
        font.setStyleHint(QFont.StyleHint.TypeWriter)
        view.setFont(font)

        rendered = []
        for line in diff[:2000]:
            if line.startswith("@@"):
                style = "color: darkblue; font-weight: bold;"
            elif line.startswith("+"):
                style = "color: darkgreen; background-color: honeydew;"
            elif line.startswith("-"):
                style = "color: darkred; background-color: mistyrose;"
            else:
                style = ""
            rendered.append(
                f'<span style="{style}">{html.escape(line) or " "}</span>'
            )
        if len(diff) > 2000:
            rendered.append(
                "<span>Diff troncato dopo 2000 righe.</span>"
            )
        view.setHtml("<pre>" + "<br>".join(rendered) + "</pre>")
        layout.addWidget(view)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        keep_button = QPushButton("Mantieni versione attuale")
        reload_button = QPushButton("Ricarica file")
        reload_button.setDefault(True)
        keep_button.clicked.connect(dialog.reject)
        reload_button.clicked.connect(dialog.accept)
        buttons.addWidget(keep_button)
        buttons.addWidget(reload_button)
        layout.addLayout(buttons)

        return dialog.exec() == QDialog.DialogCode.Accepted

    def _process_external_change(self):
        """Elabora le modifiche esterne in batch (dopo 400ms di quiete)."""
        paths = list(self._external_pending_paths)
        self._external_pending_paths.clear()
        for path in paths:
            try:
                st = os.stat(path)
                new_stat = (st.st_mtime, st.st_size)
            except OSError:
                continue
            old = self._last_known_stat.get(path)
            # Scrittura nostra: ignora e aggiorna la stat
            if path in self._self_written_paths:
                self._self_written_paths.discard(path)
                self._last_known_stat[path] = new_stat
                continue
            # Riavviamo il watcher: alcuni editor rimpiazzano il file
            # (rename) e QFileSystemWatcher perde il path.
            try:
                if path in self._fs_watcher.files():
                    self._fs_watcher.removePath(path)
                if os.path.isfile(path):
                    self._fs_watcher.addPath(path)
            except Exception:
                pass
            if old == new_stat:
                continue
            # Verifica se almeno una tab ha contenuto diverso dal disco
            different_tab = None
            for i in range(self.tabs.count()):
                ed = self.tabs.widget(i)
                if getattr(ed, 'filepath', None) != path:
                    continue
                try:
                    with open(path, 'r', encoding='utf-8') as f:
                        content = f.read()
                except Exception:
                    continue
                if ed.toPlainText() != content:
                    different_tab = (i, ed, content)
                    break
            if not different_tab:
                self._last_known_stat[path] = new_stat
                continue
            i_tab, ed, content = different_tab
            self.tabs.setCurrentIndex(i_tab)
            self._last_known_stat[path] = new_stat
            if not self._show_external_diff_dialog(
                    path, ed.toPlainText(), content):
                continue
            cur = ed.textCursor()
            pos = cur.position()
            ed.blockSignals(True)
            try:
                ed.setPlainText(content)
                cur2 = ed.textCursor()
                cur2.setPosition(min(pos, len(content)))
                ed.setTextCursor(cur2)
                ed.document().setModified(False)
            finally:
                ed.blockSignals(False)
            self.status_bar.showMessage(
                f"Documento ricaricato: {os.path.basename(path)}", 3000)

    def _toggle_auto_reload(self, checked):
        self.settings.setValue("auto_reload_external", bool(checked))
        self.status_bar.showMessage(
            "Ricarica automatica " + ("attiva" if checked else "disattivata"), 2000)

    def reload_current_document(self):
        """Ricarica il file corrente dal disco (F5)."""
        ed = self.get_current_editor()
        if not ed:
            return
        fp = getattr(ed, 'filepath', None)
        if not fp or not os.path.isfile(fp):
            self.status_bar.showMessage(
                "Il file corrente non e' salvato su disco.", 3000)
            return
        if ed.document().isModified():
            reply = QMessageBox.question(
                self, "Ricarica documento",
                "Il documento ha modifiche non salvate. "
                "Ricaricarlo dal disco?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                content = f.read()
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile leggere il file:\n{e}")
            return
        cur = ed.textCursor()
        pos = cur.position()
        ed.blockSignals(True)
        try:
            ed.setPlainText(content)
            cur2 = ed.textCursor()
            cur2.setPosition(min(pos, len(content)))
            ed.setTextCursor(cur2)
            ed.document().setModified(False)
        finally:
            ed.blockSignals(False)
        self._remember_stat(fp)
        self.status_bar.showMessage(
            f"Documento ricaricato: {os.path.basename(fp)}", 3000)


    def save_file(self):
        ed = self.tabs.currentWidget()
        if not ed: return
        filepath = getattr(ed, 'filepath', None)
        
        if filepath:
            self.save_to_file(filepath)
        else:
            self.save_file_as()
            
    def save_to_file(self, file_path):
        ed = self.get_current_editor()
        if not ed: return
        
        # Forza l'estensione .ly se manca (bug "Example 4" del wizard)
        if file_path and not file_path.lower().endswith('.ly'):
            file_path += '.ly'
        
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(ed.toPlainText())
            
            ed.filepath = file_path
            self.current_file = file_path
            self._self_written_paths.add(file_path)
            self._register_watch_for_path(file_path)
            self._remember_stat(file_path)

            # Se stiamo salvando un file che era "Senza nome" in /tmp,
            # cancella il temp (non serve piu').
            self._cleanup_unsaved_tmp(ed)

            # Rimuovi l'asterisco + setModified(False) per l'autosave
            try:
                ed.document().setModified(False)
            except Exception:
                pass
            index = self.tabs.currentIndex()
            self.tabs.setTabText(index, os.path.basename(file_path))

            self.update_window_title()
            self.status_bar.showMessage(f"File salvato: {file_path}")
            self.add_recent_file(file_path)
            self.save_last_file()
            # Auto-aggiorna la sessione attiva: se il file era "Senza nome",
            # ora ha un filepath valido e deve entrare nella sessione
            self._update_current_session()
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile salvare il file: {e}")


    def _line_start(self, text, pos):
        return text.rfind("\n", 0, pos) + 1

    def _line_start(self, text, pos):
        """Ritorna la posizione di inizio riga per la posizione data."""
        return text.rfind("\n", 0, pos) + 1


    def _find_closing_brace_by_indent(self, text, start_pos, indent):
        """Trova la prima '}' dopo start_pos con indentazione <= indent."""
        pos = start_pos
        while pos < len(text):
            eol = text.find("\n", pos)
            if eol == -1:
                eol = len(text)
            line_start = text.rfind("\n", 0, pos) + 1
            if line_start <= start_pos:
                line_start = eol + 1
            line = text[line_start:eol]
            stripped = line.lstrip()
            line_indent = len(line) - len(stripped)
            if stripped.startswith("}") and line_indent <= indent:
                return line_start + line_indent
            if eol >= len(text):
                break
            pos = eol + 1
        return -1

    def _find_matching_brace_skip_markup(self, text, open_pos):
        """Trova la '}' corrispondente a '{' saltando stringhe e markup."""
        depth = 0
        pos = open_pos
        while pos < len(text):
            c = text[pos]
            if c == "%":
                e = text.find("\n", pos)
                if e == -1:
                    return -1
                pos = e + 1
                continue
            if c == '"':
                pos += 1
                while pos < len(text) and text[pos] != '"':
                    if text[pos] == "\\":
                        pos += 1
                    pos += 1
                pos += 1
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return pos
            pos += 1
        return -1





    def _find_close_line(self, text, start_pos, indent):
        """Trova la riga della } di chiusura (anche se commentata).
        Cerca la prima riga dopo start_pos che inizia con '}'
        (dopo eventuale '%' e spazi) con indentazione <= indent."""
        pos = start_pos
        while pos < len(text):
            eol = text.find("\n", pos)
            if eol == -1:
                eol = len(text)
            line = text[pos:eol]
            stripped = line.lstrip()
            line_indent = len(line) - len(stripped)
            content = stripped
            if content.startswith("%"):
                content = content[1:].lstrip()
            if content.startswith("}") and line_indent <= indent:
                return pos
            if eol >= len(text):
                break
            pos = eol + 1
        return -1















    def toggle_repeat(self):
        r"""Commenta/decommenta \repeat volta N e \alternative.

        Strategia: commenta SOLO le righe di comando, NON le graffe.
        Il blocco { ... } diventa una sequenza anonima (eseguita in
        lineare da GNU LilyPond). Marker %[R] per il decommento.
        """
        ed = self.get_current_editor()
        if ed is None:
            return

        text = ed.toPlainText()
        if "%[R]" in text:
            new_text = self._uncomment_repeat_lines(text)
            action = "decommentati"
        else:
            new_text, n = self._comment_repeat_lines(text)
            if n == 0:
                self.statusBar().showMessage(
                    "Nessun \\repeat volta / \\alternative trovato.", 3000)
                return
            action = f"commentati ({n} blocchi)"

        if new_text == text:
            self.statusBar().showMessage("Nessuna modifica necessaria.", 3000)
            return

        cur = ed.textCursor()
        cur.beginEditBlock()
        try:
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(new_text)
        finally:
            cur.endEditBlock()
        self.statusBar().showMessage(f"Repeat/alternative {action}.", 3000)

    def _comment_repeat_lines(self, text):
        lines = text.split('\n')
        out = []
        n = 0
        for ln in lines:
            stripped = ln.strip()
            # Salta righe gia' commentate (% qualcosa)
            if stripped.startswith('%'):
                out.append(ln)
                continue
            ind = ln[:len(ln) - len(ln.lstrip())]
            # \repeat volta N [eventuale resto sulla stessa riga]
            m = re.match(r'^(\\repeat\s+volta\s+\d+)\s*(.*)$', stripped)
            if m:
                cmd = m.group(1)
                rest = m.group(2).strip()
                out.append(f"{ind}% {cmd} %[R]")
                if rest:
                    out.append(f"{ind}{rest}")
                n += 1
                continue
            # \alternative [eventuale resto sulla stessa riga]
            m = re.match(r'^(\\alternative)\s*(.*)$', stripped)
            if m:
                cmd = m.group(1)
                rest = m.group(2).strip()
                out.append(f"{ind}% {cmd} %[R]")
                if rest:
                    out.append(f"{ind}{rest}")
                n += 1
                continue
            # \unfoldRepeats (solo se isolato e senza %[U])
            if stripped == '\\unfoldRepeats' and '%[U]' not in ln:
                out.append(f"{ind}% {stripped} %[R]")
                n += 1
                continue
            out.append(ln)
        return '\n'.join(out), n

    def _uncomment_repeat_lines(self, text):
        lines = text.split('\n')
        out = []
        for ln in lines:
            m = re.match(r'^(\s*)%\s*(\\repeat\s+volta\s+\d+|\\alternative|\\unfoldRepeats)\s*%\[R\]\s*$', ln)
            if m:
                out.append(f"{m.group(1)}{m.group(2)}")
            else:
                out.append(ln)
        return '\n'.join(out)

    def _find_layout_scores_insert_points(self, text):
        edits, i = [], 0
        while True:
            idx = text.find("\\score", i)
            if idx == -1: break
            ls = text.rfind("\n", 0, idx) + 1
            if "%" in text[ls:idx]:
                i = idx + 6; continue
            brace = text.find("{", idx)
            if brace == -1: break
            depth, j = 1, brace + 1
            while j < len(text) and depth > 0:
                c = text[j]
                if c == "{": depth += 1
                elif c == "}": depth -= 1
                j += 1
            if depth != 0: break
            if "\\layout" in text[brace:j]:
                ind = " " * (brace - ls)
                edits.append((brace+1, brace+1, "\n"+ind+"  \\unfoldRepeats %[L]"))
            i = j
        return edits

    def cleanup_old_repeat_markers(self):
        ed = self.get_current_editor()
        if ed is None: return
        text = ed.toPlainText()
        new_text, n = re.subn(r'\s*%\[[RA]\]', '', text)
        if n == 0:
            self.statusBar().showMessage("Nessun marker vecchio.", 3000); return
        ed.beginEditBlock()
        try:
            cur = ed.textCursor()
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(new_text)
        finally:
            ed.endEditBlock()
        self.statusBar().showMessage(f"Rimossi {n} marker vecchi.", 3000)

    def toggle_repeat_midi(self):
        r"""Commenta/scommenta \unfoldRepeats (MIDI)."""
        ed = self.get_current_editor()
        if not ed:
            return
        text = ed.toPlainText()
        import re
        text = re.sub(r"%\[REPEAT-(PDF|MIDI)-OFF\]\s*", "", text)
        
        lines = text.split("\n")
        new_lines = []
        for line in lines:
            stripped = line.lstrip()
            if stripped.startswith("%"):
                inner = stripped[1:].lstrip()
                if inner == "\\unfoldRepeats":
                    indent = line[:len(line) - len(stripped)]
                    new_lines.append(indent + "\\unfoldRepeats")
                    continue
                new_lines.append(line)
            else:
                if stripped == "\\unfoldRepeats":
                    indent = line[:len(line) - len(stripped)]
                    new_lines.append(indent + "% \\unfoldRepeats")
                    continue
                new_lines.append(line)
        
        new_text = "\n".join(new_lines)
        action = "attivato"
        for line in new_lines:
            if line.lstrip().startswith("% \\unfoldRepeats"):
                action = "disattivato"
                break
        
        cursor = ed.textCursor()
        cursor.beginEditBlock()
        try:
            cursor.select(cursor.SelectionType.Document)
            cursor.insertText(new_text)
        finally:
            cursor.endEditBlock()
        self.status_bar.showMessage(f"MIDI repeat {action}.", 3000)

    def toggle_repeat_all(self):
        """Toggle unico: MIDI + PDF."""
        self.toggle_repeat_midi()
        self.toggle_repeat()

    def compile_lilypond(self):
        from PyQt6.QtCore import Qt
        import os
        _ed = self.get_current_editor()
        if _ed and getattr(_ed, 'filepath', None) and _ed.filepath.endswith('-parts.ly'):
            _master = _ed.filepath[:-9] + '.ly'
            if os.path.exists(_master):
                from .extract_parts import update_stripped_ily
                update_stripped_ily(_master, _ed.filepath)
                self.status_bar.showMessage("Aggiornato -parts-src.ily dal master...", 2000)  # Aggiunto per gestire gli stili

        # --- LOGICA: INTERRUZIONE ---
        if getattr(self, 'is_compiling', False):
            self.status_bar.showMessage("Interruzione compilazione richiesta...")
            self.log_text.appendPlainText("\n⚠️ Richiesta interruzione della compilazione in corso...")
            
            if hasattr(self.compiler, 'stop'): self.compiler.stop()
            elif hasattr(self.compiler, 'kill'): self.compiler.kill()
            elif hasattr(self.compiler, 'terminate'): self.compiler.terminate()
            
            # Ferma anche il worker spacetime se attivo
            if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
                try:
                    self.pdf_viewer.set_compilation_state(False)
                    self.pdf_viewer.kill_spacetime_worker()
                except Exception:
                    pass
            
            # Sblocca subito il bottone
            self.is_compiling = False
            if hasattr(self, 'compile_action'):
                self.compile_action.setIcon(self.compile_icon_normal)
                self.compile_action.setText("")
                self.compile_action.setToolTip("Compila GNU LilyPond (Ctrl+M)")
                if hasattr(self, 'compile_button') and self.compile_button:
                    self.compile_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            return
        # ----------------------------------

        ed = self.tabs.currentWidget()
        if not ed: return
        filepath = getattr(ed, 'filepath', None)

        # File "Senza nome" (mai salvato): compila dal temp in /tmp,
        # senza chiedere all'utente di salvarlo. Il temp viene creato
        # al primo salvataggio automatico e viene aggiornato qui.
        is_unsaved = not filepath
        if is_unsaved:
            tmp = self._get_unsaved_tmp_path(ed)
            if not tmp:
                QMessageBox.warning(
                    self, "Attenzione",
                    "Impossibile creare il file temporaneo per la compilazione.")
                return
            try:
                with open(tmp, 'w', encoding='utf-8') as f:
                    f.write(ed.toPlainText())
            except Exception as e:
                QMessageBox.warning(
                    self, "Attenzione",
                    f"Impossibile scrivere nel file temporaneo: {e}")
                return
            filepath = tmp

        try:
            local_gui = os.path.join(os.path.dirname(os.path.abspath(filepath)), "gui.ly")
            ref_gui = os.path.join(self.settings.value("lilypond_include_path", "", type=str) or str(pathlib.Path.home() / "GalileVi"), "gui.ly")
            if os.path.isfile(local_gui) and os.path.isfile(ref_gui) and os.path.abspath(local_gui) != os.path.abspath(ref_gui):
                if pathlib.Path(local_gui).read_bytes() != pathlib.Path(ref_gui).read_bytes():
                    if getattr(self, "_warned_local_gui", None) != local_gui:
                        self._warned_local_gui = local_gui
                        QMessageBox.warning(self, "gui.ly locale", "Accanto al file c'e' un gui.ly locale diverso da quello GalileVi. GNU LilyPond usera' quello locale, con possibili differenze di diteggiatura. Soluzione: rinomina il gui.ly locale oppure aggiornalo con quello GalileVi.")
        except Exception:
            pass

        if getattr(self, '_auto_compile_active', False) or getattr(self, '_auto_compile_queue', None):
            self.log_text.appendPlainText(
                "Auto-compilazione interrotta: compilazione manuale richiesta.")
            self._auto_compile_queue = []
            self._auto_compile_active = False

        # --- CAMBIO STATO PULSANTE DURANTE LA COMPILAZIONE ---
        self.is_compiling = True
        if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
            try:
                self.pdf_viewer.set_compilation_state(True)
            except Exception:
                pass
        if hasattr(self, 'compile_action'):
            from PyQt6.QtGui import QIcon
            self.compile_action.setEnabled(True) 
            self.compile_action.setIcon(QIcon()) 
            self.compile_action.setText("⏳")     
            self.compile_action.setToolTip("Compilazione in corso... Clicca per INTERROMPERE")
            
            # Forza questo specifico bottone a mostrare il testo (la clessidra)!
            if hasattr(self, 'compile_button') and self.compile_button:
                self.compile_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        # -----------------------------------------------------

        if not is_unsaved:
            self.save_file()
        quick_w = self.quick_dock.width() if hasattr(self, 'quick_dock') and self.quick_dock.isVisible() else 0
        log_h = self.settings.value("log_dock_height", 0, type=int)
        self.log_dock.show()
        def ripristina_dock_compilazione():
            if quick_w > 40 and self.quick_dock.isVisible() and abs(self.quick_dock.width() - quick_w) > 2:
                self.resizeDocks([self.quick_dock], [quick_w], Qt.Orientation.Horizontal)
            if log_h > 40 and self.log_dock.isVisible() and abs(self.log_dock.height() - log_h) > 2:
                self.resizeDocks([self.log_dock], [log_h], Qt.Orientation.Vertical)
        QTimer.singleShot(0, ripristina_dock_compilazione)
        QTimer.singleShot(150, ripristina_dock_compilazione)
            
        self.status_bar.showMessage("Compilazione in corso...")
        self.log_text.clear()
        self.log_text.appendPlainText(f"Avvio compilazione di: {os.path.basename(filepath)}...\n")
        
        # Azzera e mostra la barra di progresso nel terminale
        if hasattr(self, 'compile_progress'):
            self.compile_progress.setValue(0)
            self.compile_progress.show()
            self.log_status_label.setText("Compilazione in corso...")
        
        self._last_compiled_source = filepath
        # Manda l'output alla nostra nuova funzione "intelligente"
        self.compiler.compile(filepath, self.on_compile_complete, self.handle_compiler_output)

    def _choose_temp_lilypond(self):
        """Scelta temporanea (non persistente) dell'eseguibile GNU LilyPond.
        Ctrl+Alt+V. Override valido per la sessione corrente; le
        Impostazioni salvate non vengono toccate."""
        import os as _os, glob as _glob
        from shutil import which as _which
        from PyQt6.QtWidgets import QInputDialog
        from .compiler import _get_lilypond_cmd
        candidates = []
        # 1) Override attuale
        if getattr(self, "_temp_lilypond_cmd", None):
            candidates.append(self._temp_lilypond_cmd)
        # 2) Configurato nelle impostazioni
        try:
            _cfg = _get_lilypond_cmd()
            if _cfg and _cfg not in candidates:
                candidates.append(_cfg)
        except Exception:
            pass
        # 3) PATH e percorsi comuni
        w = _which("lilypond")
        if w and w not in candidates:
            candidates.append(w)
        for p_ in ("/usr/bin/lilypond", "/usr/local/bin/lilypond"):
            if _os.path.exists(p_) and p_ not in candidates:
                candidates.append(p_)
        for p_ in _glob.glob(_os.path.expanduser(
                "~/bin/lilypond-*/bin/lilypond")):
            if p_ not in candidates:
                candidates.append(p_)
        for p_ in _glob.glob("/opt/lilypond-*/bin/lilypond"):
            if p_ not in candidates:
                candidates.append(p_)
        labels = ["(usa impostazioni)"] + candidates
        cur_idx = 0
        if getattr(self, "_temp_lilypond_cmd", None) in candidates:
            cur_idx = 1 + candidates.index(self._temp_lilypond_cmd)
        choice, ok = QInputDialog.getItem(
            self, "Versione GNU LilyPond temporanea",
            "Eseguibile per la prossima compilazione\n"
            "(NON modifica le impostazioni salvate):",
            labels, cur_idx, False)
        if not ok:
            return
        if choice == "(usa impostazioni)":
            self._temp_lilypond_cmd = None
            self.compiler.lilypond_cmd_override = None
            self.status_bar.showMessage(
                "GNU LilyPond: uso impostazioni salvate.", 4000)
            return
        self._temp_lilypond_cmd = choice
        self.compiler.lilypond_cmd_override = choice
        self.status_bar.showMessage(
            f"GNU LilyPond temporaneo: {choice}", 6000)

    def _make_icon_action(self, theme_name, fallback, force_emoji=False):
        # Forza sempre breeze-dark se non specificato (Strada A)
        from PyQt6.QtGui import QIcon
        if not QIcon.themeName() or QIcon.themeName() not in ("breeze-dark", "breeze"):
            QIcon.setThemeName("breeze-dark")

        if force_emoji:
            act = QAction(_emoji_icon(fallback) if fallback else QIcon(), "", self)
            if fallback:
                act.setProperty("gv_emoji", fallback)
            self._themed_actions.append((act, "", fallback))
            return act
        
        if theme_name:
            fb = _emoji_icon(fallback) if fallback else QIcon()
            act = QAction(QIcon.fromTheme(theme_name, fb), "", self)
            act.setProperty("gv_theme", theme_name)
            if fallback:
                act.setProperty("gv_emoji", fallback)
            self._themed_actions.append((act, theme_name, fallback))
            return act
            
        if fallback:
            act = QAction(_emoji_icon(fallback), "", self)
            act.setProperty("gv_emoji", fallback)
            self._themed_actions.append((act, "", fallback))
            return act
            
        return QAction("", self)

    def _set_themed_emoji(self, action, new_emoji):
        """Cambia l'emoji associata a una QAction temabile registrata
        in _themed_actions, e ne ricalcola subito l'icona.
        Usato dal pulsante Point & Click per cambiare stato."""
        for i, (a, tn, _em) in enumerate(getattr(self, '_themed_actions', [])):
            if a is action:
                self._themed_actions[i] = (a, tn, new_emoji)
                try:
                    if a in getattr(self, '_force_emoji_actions', set()):
                        action.setIcon(_emoji_icon(new_emoji))
                        action.setProperty("gv_emoji", new_emoji)
                    else:
                        action.setIcon(_icon(tn, new_emoji))
                except Exception:
                    pass
                return

    def _refresh_themed_icons(self):
        """Riapplica l'icona corretta a tutte le QAction della toolbar.
        Da chiamare quando cambia il tema dell'app."""
        for act, theme_name, emoji in getattr(self, '_themed_actions', []):
            try:
                if act in getattr(self, '_force_emoji_actions', set()):
                    act.setIcon(_emoji_icon(emoji))
                    act.setProperty("gv_emoji", emoji)
                else:
                    act.setIcon(_icon(theme_name, emoji))
            except Exception:
                pass

    def _on_editor_font_size_changed(self, new_size):
        """Chiamato quando l'utente cambia il font con Ctrl+rotellina.
        Applica il nuovo font a TUTTI gli editor aperti (veloce, senza
        ricostruire lo stylesheet globale)."""
        from PyQt6.QtGui import QFont
        self.settings.setValue("editor_font_size", new_size)
        if hasattr(self, "editor_zoom_slider"):
            actual_percent = max(50, min(200, round(new_size * 100 / 12)))
            self.editor_zoom_slider.blockSignals(True)
            self.editor_zoom_slider.setValue(actual_percent)
            self.editor_zoom_slider.blockSignals(False)
            self.editor_zoom_label.setText(str(actual_percent) + "%")
        family = self.settings.value(
            "editor_font_family", "Courier New", type=str)
        # Itera su tutti gli editor aperti (escluso quello che ha
        # già applicato il font localmente, ma riapplicare è veloce)
        for i in range(self.tabs.count()):
            w = self.tabs.widget(i)
            editor = getattr(w, "editor", w)
            if hasattr(editor, "setFont"):
                font = editor.font()
                font.setFamily(family)
                font.setPointSize(new_size)
                editor.setFont(font)
                try:
                    editor.document().setDefaultFont(font)
                except Exception:
                    pass
                try:
                    editor._update_line_number_area_width(0)
                    editor.line_number_area.update()
                except Exception:
                    pass

    def _get_toolbar_btn_size(self):
        """Legge la dimensione pulsanti toolbar da QSettings (16-48 px, default 24)."""
        s = QSettings("LilyEditor", "LilyPondEditor")
        try:
            v = int(s.value("toolbar_btn_size", 24))
        except (TypeError, ValueError):
            v = 24
        return max(16, min(48, v))

    def _toolbar_stylesheet(self):
        return (
            "QToolBar { spacing: 0px; padding: 0px; margin: 0px; border: 0px; background: transparent; } "
            "QToolBar::separator { width: 1px; margin: 0px 2px; } "
            "QToolButton { padding: 0px; margin: 0px; border: none; background: transparent; } "
            "QToolButton:hover { background-color: rgba(128,128,128,0.25); } "
            "QToolButton:pressed { background-color: rgba(128,128,128,0.35); } "
        )

    def _apply_toolbar_btn_size(self, size=None):
        """Applica la dimensione pulsanti (16-48 px) a tutte le toolbar.
        Se `size` e' None, legge da QSettings. Salva sempre in QSettings.
        Ricalcola anche i widget speciali (PageNav, combo, lineedit)."""
        if size is None:
            size = self._get_toolbar_btn_size()
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = 24
        size = max(16, min(48, size))
        QSettings("LilyEditor", "LilyPondEditor").setValue("toolbar_btn_size", size)
        icon = max(12, size - 4)
        for tb in self.findChildren(QToolBar):
            try:
                tb.setIconSize(QSize(icon, icon))
            except Exception:
                pass
            for btn in tb.findChildren(QToolButton):
                if btn.parent() is tb:
                    btn.setFixedSize(size, size)
            for combo in tb.findChildren(QComboBox):
                combo.setMinimumHeight(max(20, size - 2))
            for le in tb.findChildren(QLineEdit):
                container = le.parentWidget()
                if container is None or container is tb:
                    continue
                arrows = container.findChildren(QToolButton)
                if not arrows:
                    continue
                container.setFixedHeight(max(21, size - 1))
                le.setFixedSize(max(26, int(size * 1.25)), max(18, size - 4))
                aw = max(16, int(size * 0.75))
                ah = max(9, (size - 2) // 2)
                for b in arrows:
                    b.setFixedSize(aw, ah)
                    bf = b.font()
                    bf.setPointSize(max(8, int(size * 0.42)))
                    b.setFont(bf)
                for lbl in container.findChildren(QLabel):
                    lf = lbl.font()
                    lf.setPointSize(max(8, int(size * 0.40)))
                    lbl.setFont(lf)
        QTimer.singleShot(0, lambda: _refresh_emoji_icons(self))

    def apply_app_theme(self, name=None):
        """Applica il tema globale (app + editor).
        global _EMOJI_FG
        try:
            if name is None:
                name = self.settings.value("app_theme", "Scuro", type=str)
        except Exception:
            name = "Scuro" if not name else name
        _EMOJI_FG = "#000000" if name in ("Chiaro", "Solarized") else "#ffffff"
        Se `name` e' None, legge da QSettings.
        Un solo setting (`editor_theme`) controlla entrambi."""
        from .theme import (
            list_themes, get_ui_theme,
            build_global_stylesheet, build_tabs_stylesheet,
            build_quickdock_button_stylesheet,
        )
        if name is None:
            name = self.settings.value("editor_theme", "Scuro", type=str)
        if name not in list_themes():
            name = "Scuro"
        self._current_theme_name = name

        ui = get_ui_theme(name)

        # Applica override utente (ui_color_* salvati dal dialog
        # "Personalizza interfaccia...")
        for k in list(ui.keys()):
            v = self.settings.value(f"ui_color_{k}", "", type=str)
            if v:
                ui[k] = v

        # Disattiva la menubar nativa (KDE) per applicare il tema Qt
        try:
            self.menuBar().setNativeMenuBar(False)
        except Exception:
            pass

        gui_size = self.settings.value("gui_font_size", 11, type=int)
        editor_size = self.settings.value("editor_font_size", 12, type=int)
        editor_font = self.settings.value("editor_font_family", "monospace", type=str)

        # 1) Foglio di stile globale della finestra
        _qss = build_global_stylesheet(ui, gui_size, editor_size, editor_font)
        self.setStyleSheet(_qss)
        try:
            from PyQt6.QtWidgets import QApplication as _QApp
            _app0 = _QApp.instance()
            if _app0:
                _app0.setStyleSheet(_qss)
            self.menuBar().setStyleSheet(_qss)
        except Exception:
            pass
        
        # 1b) Font globale Qt (per widget senza font-size nel QSS)
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtGui import QFont
        app = QApplication.instance()
        if app:
            app.setFont(QFont(editor_font, gui_size))
            try:
                from PyQt6.QtGui import QPalette, QColor
                pal = QPalette()
                pal.setColor(QPalette.ColorRole.Window, QColor(ui["window_bg"]))
                pal.setColor(QPalette.ColorRole.WindowText, QColor(ui["window_fg"]))
                pal.setColor(QPalette.ColorRole.Base, QColor(ui["window_bg"]))
                pal.setColor(QPalette.ColorRole.Text, QColor(ui["window_fg"]))
                pal.setColor(QPalette.ColorRole.Button, QColor(ui["button_bg"]))
                pal.setColor(QPalette.ColorRole.ButtonText, QColor(ui["button_fg"]))
                pal.setColor(QPalette.ColorRole.Highlight, QColor(ui["menu_hl_bg"]))
                pal.setColor(QPalette.ColorRole.HighlightedText, QColor(ui["menu_fg"]))
                app.setPalette(pal)
            except Exception:
                pass
            try:
                from PyQt6.QtGui import QPalette, QColor
                pal = QPalette()
                pal.setColor(QPalette.ColorRole.Window, QColor(ui["window_bg"]))
                pal.setColor(QPalette.ColorRole.WindowText, QColor(ui["window_fg"]))
                pal.setColor(QPalette.ColorRole.Base, QColor(ui["window_bg"]))
                pal.setColor(QPalette.ColorRole.Text, QColor(ui["window_fg"]))
                pal.setColor(QPalette.ColorRole.Button, QColor(ui["button_bg"]))
                pal.setColor(QPalette.ColorRole.ButtonText, QColor(ui["button_fg"]))
                pal.setColor(QPalette.ColorRole.Highlight, QColor(ui["menu_hl_bg"]))
                pal.setColor(QPalette.ColorRole.HighlightedText, QColor(ui["menu_fg"]))
                app.setPalette(pal)
            except Exception:
                pass

        # 1c) Tema icone dinamico in base alla luminosità dello sfondo
        from PyQt6.QtGui import QIcon
        bg_hex = ui.get("window_bg", "#000000").lstrip("#")
        try:
            r = int(bg_hex[0:2], 16); g = int(bg_hex[2:4], 16); b = int(bg_hex[4:6], 16)
            lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
        except Exception:
            lum = 0
        icon_theme = "breeze-dark" if lum < 128 else "breeze"
        try:
            QIcon.setThemeName(icon_theme)
        except Exception:
            pass
        self._refresh_themed_icons()

        # 2) Stili dei widget specifici (tab, log, page_label, progress, ecc.)
        self._apply_widget_styles(ui)

        # 3) Editor (colori QPlainTextEdit + syntax highlighting)
        try:
            self._apply_editor_theme_to_all()
        except Exception as e:
            print(f"[THEME] _apply_editor_theme_to_all: {e}")

        # 4) Aggiorna icona del pulsante toggle tema
        try:
            if hasattr(self, 'theme_toggle_action'):
                # Mostra il prossimo tema: se sono in Scuro mostro ☀ (vai a Chiaro)
                _em = "☀" if name == "Scuro" else "🌙"
                self.theme_toggle_action.setText(_em)
                self.theme_toggle_action.setProperty("gv_emoji", _em)
        except Exception:
            pass

        # 5) Rinfresca le icone delle action (icone native vs emoji)
        try:
            self._refresh_themed_icons()
        except Exception as e:
            print(f"[THEME] _refresh_themed_icons: {e}")
        QTimer.singleShot(0, lambda: _refresh_emoji_icons(self))

    def _insert_gui_include(self):
        ed = self.get_current_editor()
        if not ed:
            return
        
        doc_text = ed.toPlainText()
        import re
        
        # 1. Inserisci \include "gui.ly"
        if '\\include "gui.ly"' not in doc_text:
            m_ver = re.search(r'(\\version\s+"[^"]+")', doc_text)
            if m_ver:
                doc_text = doc_text[:m_ver.end()] + '\n\\include "gui.ly"' + doc_text[m_ver.end():]
            else:
                doc_text = '\\include "gui.ly"\n' + doc_text

        # 2. Inserisci blocco dita
        if 'dita = {' not in doc_text:
            dita_block = r"""dita = {
  \override StringNumber.add-stem-support = ##t
  \override StrokeFinger.avoid-slur = #'outside
  \override StrokeFinger.add-stem-support = ##t
  \override StrokeFinger.font-size = #-5
  \override StringNumber.staff-padding = #'1.5
  \override Staff.OttavaBracket.dash-period = #0.2
  \override StringNumber.bound-details.down.padding = #2
  \override Accidental.extra-offset = #'(0.25 . 0)
  \override Fingering.extra-offset = #'(0.25 . 0)
  \override Glissando.extra-offset = #'(-0.25 . 0)
  \override Glissando.bound-details.right.padding = #1.5
  \override Glissando.minimum-length = #5
  \override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
  \override Glissando.thickness = #2
  \override Score.Arpeggio.X-offset = #'-1.5
}"""
            lines_list = doc_text.split('\n')
            insert_idx = -1
            depth = 0
            for i, line in enumerate(lines_list):
                clean = re.sub(r'%.*$', '', line)
                clean = re.sub(r'"(?:\\.|[^"\\])*"', '', clean)
                if depth == 0 and re.match(r'^[a-zA-Z_]\w*\s*=\s*(?:\\[a-zA-Z]+|\{|<<)', clean.strip()):
                    insert_idx = i
                    break
                depth += clean.count('{') + clean.count('<<')
                depth -= clean.count('}') + clean.count('>>')
            
            if insert_idx != -1:
                lines_list.insert(insert_idx, dita_block + '\n')
                doc_text = '\n'.join(lines_list)
            else:
                doc_text += '\n' + dita_block + '\n'

        # 3. Aggiungi \dita alle voci
        def add_dita(match):
            return match.group(1) + ' \\dita' if '\\dita' not in match.group(0) else match.group(0)
            
        doc_text = re.sub(r'(\\relative[^\{]*\{)(?!\s*\\dita)', r'\1 \\dita', doc_text)
        doc_text = re.sub(r'(\\absolute[^\{]*\{)(?!\s*\\dita)', r'\1 \\dita', doc_text)
        doc_text = re.sub(r'(\\fixed[^\{]*\{)(?!\s*\\dita)', r'\1 \\dita', doc_text)

        if doc_text != ed.toPlainText():
            from PyQt6.QtGui import QTextCursor
            cursor = ed.textCursor()
            cursor.beginEditBlock()
            ed.setPlainText(doc_text)
            ed.document().setModified(True)
            cursor.endEditBlock()
            self.status_bar.showMessage('Inserito include, blocco dita e comando \\dita nelle voci.', 4000)
        else:
            self.status_bar.showMessage('Nessuna modifica necessaria.', 3000)


    def toggle_app_theme(self):
        """Alterna tra i temi Scuro e Chiaro."""
        from .theme import list_themes
        cur = getattr(self, '_current_theme_name', 'Scuro')
        new = "Chiaro" if cur == "Scuro" else "Scuro"
        if new not in list_themes():
            return
        self.settings.setValue("editor_theme", new)
        # Cancella eventuali override colori editor (altrimenti il nuovo
        # tema viene sovrascritto da colori custom vecchi)
        for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
            self.settings.remove(f"editor_color_{k}")
        from .theme import get_ui_theme
        base = get_ui_theme(new)
        for k in base.keys():
            self.settings.remove(f"ui_color_{k}")
        self.apply_app_theme(new)

    def eventFilter(self, source, event):
        """Gestisce long-press sul pulsante tema (QToolButton)."""
        self._idle_start_on_user_input(event)
        if (getattr(self, '_theme_toggle_btn', None) is not None
                and source is self._theme_toggle_btn):
            et = event.type()
            if et == event.Type.MouseButtonPress:
                if event.button() == Qt.MouseButton.LeftButton:
                    self._theme_long_press_active = True
                    self._theme_long_press_timer.start()
            elif et == event.Type.MouseButtonRelease:
                if self._theme_long_press_active:
                    self._theme_long_press_timer.stop()
                    if self._theme_long_press_ignore_next_click:
                        self._theme_long_press_ignore_next_click = False
                        self._theme_long_press_active = False
                        return True  # blocca il click normale (già gestito)
                    self._theme_long_press_active = False
        return super().eventFilter(source, event)

    def _show_theme_menu(self):
        """Mostra il menu di scelta rapida dei temi (long-press)."""
        self._theme_long_press_ignore_next_click = True
        self._theme_long_press_active = False
        from .theme import list_themes
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        current = getattr(self, '_current_theme_name', 'Scuro')
        for name in list_themes():
            act = menu.addAction(name)
            act.setCheckable(True)
            act.setChecked(name == current)
            act.triggered.connect(
                lambda _checked=False, n=name: self._set_theme_from_menu(n))
        btn = getattr(self, '_theme_toggle_btn', None)
        if btn is not None:
            pos = btn.mapToGlobal(btn.rect().bottomLeft())
        else:
            from PyQt6.QtGui import QCursor
            pos = QCursor.pos()
        menu.exec(pos)

    def _set_theme_from_menu(self, name):
        """Applica un tema scelto dal menu long-press."""
        from .theme import get_ui_theme, list_themes
        if name not in list_themes():
            return
        self.settings.setValue("editor_theme", name)
        # Azzera override colori (come toggle_app_theme)
        for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
            self.settings.remove(f"editor_color_{k}")
        base = get_ui_theme(name)
        for k in base.keys():
            self.settings.remove(f"ui_color_{k}")
        self.apply_app_theme(name)

    def _reapply_pdf_viewer_theme(self, loaded=False):
        """Riapplica il tema al pdf_viewer (utile dopo reload PDF:
        i pdf_labels vengono ricreati con bg bianco hardcoded)."""
        if not getattr(self, 'pdf_viewer', None):
            return
        from .theme import get_ui_theme
        name = getattr(self, '_current_theme_name', 'Scuro')
        try:
            ui = get_ui_theme(name)
            self.pdf_viewer.apply_theme(ui)
        except Exception as e:
            print(f"[THEME] _reapply_pdf_viewer_theme: {e}")

    def _on_page_input_enter(self):
        """L'utente ha confermato un numero di pagina (Enter o focus out).
        Va alla pagina se diversa da quella corrente."""
        if getattr(self, '_page_input_updating', False):
            return
        try:
            n = int(self.page_input.text())
        except (ValueError, TypeError):
            return
        try:
            self.pdf_viewer._goto_page(n - 1)
        except Exception as e:
            print(f"[PAGE-INPUT] errore goto_page({n}): {e}")

    def _on_page_btn_up(self):
        try:
            self.pdf_viewer.prev_page()
        except Exception:
            pass

    def _on_page_btn_down(self):
        try:
            self.pdf_viewer.next_page()
        except Exception:
            pass

    def _on_page_info(self, current, total):
        """Aggiorna QLineEdit e label 'di N' dal PDFViewer."""
        self._page_input_updating = True
        try:
            self.page_input.setText(str(int(current)))
            self.page_label_widget.setText(f"di {int(total)}")
        finally:
            self._page_input_updating = False

    def _write_spinbox_arrows(self, ui):
        """Genera due PNG (freccia su / giu') colorati col colore del
        tema, e ritorna (path_up, path_down). Riusa la cache finche'
        il colore non cambia."""
        import os, hashlib
        from PyQt6.QtGui import QPixmap, QPainter, QPolygonF, QColor, QBrush
        from PyQt6.QtCore import QPointF, Qt

        fg = ui['button_fg']
        cache_dir = "/tmp/galilevi_pagearrows"
        os.makedirs(cache_dir, exist_ok=True)
        key = hashlib.md5(f"{fg}-v2".encode()).hexdigest()[:8]
        up_path = os.path.join(cache_dir, f"up_{key}.png")
        dn_path = os.path.join(cache_dir, f"down_{key}.png")

        if os.path.exists(up_path) and os.path.exists(dn_path):
            return up_path, dn_path

        def _mk(direction):
            size = 16
            pm = QPixmap(size, size)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(QBrush(QColor(fg)))
            p.setPen(Qt.PenStyle.NoPen)
            poly = QPolygonF()
            if direction == 'up':
                poly.append(QPointF(size/2, 2))
                poly.append(QPointF(size-2, size-2))
                poly.append(QPointF(2, size-2))
            else:
                poly.append(QPointF(2, 2))
                poly.append(QPointF(size-2, 2))
                poly.append(QPointF(size/2, size-2))
            p.drawPolygon(poly)
            p.end()
            return pm

        _mk('up').save(up_path, "PNG")
        _mk('down').save(dn_path, "PNG")
        return up_path, dn_path

    def _apply_widget_styles(self, ui):
        """Riapplica gli stili specifici dei widget che non stanno bene
        nel foglio di stile globale."""
        from PyQt6.QtWidgets import QToolButton, QScrollArea, QLabel
        from .theme import build_tabs_stylesheet, build_quickdock_button_stylesheet

        for bar_name in ('editor_zoom_bar', 'terminal_zoom_bar'):
            bar = getattr(self, bar_name, None)
            if bar is not None:
                bar.setStyleSheet(
                    f"background-color: {ui['window_bg']}; "
                    f"color: {ui['window_fg']}; "
                    f"border-top: 1px solid {ui['menu_border']};")
                for lab in bar.findChildren(QLabel):
                    lab.setStyleSheet(f"color: {ui['window_fg']}; font-size: 9pt;")

        # Tab
        if hasattr(self, 'tabs') and self.tabs is not None:
            self.tabs.setStyleSheet(build_tabs_stylesheet(ui))

        # Log console
        if hasattr(self, 'log_text') and self.log_text is not None:
            self.log_text.setStyleSheet(
                f"background-color: {ui['log_bg']}; "
                f"color: {ui['log_fg']}; "
                f"font-family: monospace; border: none;"
            )
        if hasattr(self, 'log_bottom_bar') and self.log_bottom_bar is not None:
            self.log_bottom_bar.setStyleSheet(
                f"background-color: {ui['log_bar_bg']}; "
                f"border-top: 1px solid {ui['menu_border']};"
            )
        if hasattr(self, 'log_status_label') and self.log_status_label is not None:
            self.log_status_label.setStyleSheet(
                f"color: {ui['log_fg']}; font-size: 10pt; font-weight: bold;"
            )

        # Progress bar
        if hasattr(self, 'compile_progress') and self.compile_progress is not None:
            self.compile_progress.setStyleSheet(f"""
                QProgressBar {{
                    border: 1px solid {ui['button_border']};
                    border-radius: 4px;
                    text-align: center;
                    color: {ui['button_fg']};
                    font-weight: bold;
                    font-size: 11px;
                    background-color: {ui['window_bg']};
                }}
                QProgressBar::chunk {{
                    background-color: {ui['accent']};
                    border-radius: 3px;
                }}
            """)

        # Page label + spinbox
        if hasattr(self, 'page_label_widget') and self.page_label_widget is not None:
            self.page_label_widget.setStyleSheet(
                f"color: {ui['window_fg']}; "
                f"background: transparent; "
                f"border: none; "
                f"padding: 0 4px;"
            )
        # Page nav: bordo unico sul container, campi interni senza bordo
        if hasattr(self, 'page_nav_widget') and self.page_nav_widget is not None:
            self.page_nav_widget.setStyleSheet(
                f"QWidget#PageNavWidget {{ "
                f"  background-color: {ui['button_bg']}; "
                f"  border: 1px solid {ui['button_border']}; "
                f"  border-radius: 3px; "
                f"}}"
            )
        if hasattr(self, 'page_input') and self.page_input is not None:
            self.page_input.setStyleSheet(
                f"QLineEdit {{ "
                f"  background: transparent; "
                f"  color: {ui['button_fg']}; "
                f"  border: none; "
                f"  padding: 0px; "
                f"  font-size: 14px; font-weight: bold; "
                f"  min-width: 44px; max-width: 44px; "
                f"  min-height: 26px; max-height: 28px; "
                f"}}"
            )
        if hasattr(self, 'page_btn_up') and self.page_btn_up is not None:
            # QSS minimalissimo: solo colore testo, niente min/max/padding
            # (era quello che nascondeva le frecce Unicode)
            btn_qss = (
                f"QToolButton {{ "
                f"  color: {ui['button_fg']}; "
                f"  border: none; "
                f"  border-left: 1px solid {ui['button_border']}; "
                f"}}"
                f"QToolButton:hover {{ background-color: {ui['button_hover_bg']}; }}"
                f"QToolButton:pressed {{ background-color: {ui['button_pressed_bg']}; }}"
                f"QToolButton:disabled {{ color: {ui['button_disabled_fg']}; }}"
            )
            self.page_btn_up.setStyleSheet(btn_qss)
            self.page_btn_down.setStyleSheet(btn_qss)

        # PDF viewer (scroll area + page container + label)
        if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
            try:
                if hasattr(self.pdf_viewer, 'apply_theme'):
                    self.pdf_viewer.apply_theme(ui)
            except Exception as e:
                print(f"[THEME] pdf_viewer: {e}")

        # FindBar (barra ricerca)
        if hasattr(self, 'find_bar') and self.find_bar is not None:
            try:
                if hasattr(self.find_bar, 'apply_theme'):
                    self.find_bar.apply_theme(ui)
            except Exception as e:
                print(f"[THEME] find_bar: {e}")

        # MIDI panel (pulsanti + combo + slider + label): tutto il pannello
        if hasattr(self, 'midi_panel') and self.midi_panel is not None:
            try:
                if hasattr(self.midi_panel, 'apply_theme'):
                    self.midi_panel.apply_theme(ui)
                else:
                    # Fallback: almeno i pulsanti
                    mp = self.midi_panel
                    btn_qss = (
                        f"QPushButton {{"
                        f"  background-color: {ui['button_bg']};"
                        f"  color: {ui['button_fg']};"
                        f"  border: 1px solid {ui['button_border']};"
                        f"  border-radius: 4px;"
                        f"  padding: 4px 8px;"
                        f"}}"
                        f"QPushButton:hover {{ background-color: {ui['button_hover_bg']}; }}"
                        f"QPushButton:pressed {{ background-color: {ui['button_pressed_bg']}; }}"
                    )
                    for attr in ('btn_stop', 'btn_play', 'btn_play_cursor', 'btn_pause'):
                        b = getattr(mp, attr, None)
                        if b is not None:
                            b.setStyleSheet(btn_qss)
            except Exception as e:
                print(f"[THEME] midi_panel: {e}")

        # Bar sequencer button (checked)
        if hasattr(self, 'bar_sequencer_tb_action') and self.bar_sequencer_tb_action is not None:
            for btn in self.findChildren(QToolButton):
                if btn.defaultAction() is self.bar_sequencer_tb_action:
                    btn.setObjectName("bar_sequencer_btn")
                    btn.setStyleSheet(f"""
                        QToolButton#bar_sequencer_btn:checked {{
                            background-color: {ui['separator_hover']};
                            border: 1px solid {ui['separator_hover']};
                            color: {ui['toolbar_btn_fg']};
                        }}
                    """)
                    break

        # QuickDock: container + scroll + pulsanti + header collassabili
        if hasattr(self, 'quick_dock') and self.quick_dock is not None:
            try:
                from .theme import (
                    build_collapsible_header_stylesheet,
                    build_collapsible_content_stylesheet,
                )
                header_qss = build_collapsible_header_stylesheet(ui)
                content_qss = build_collapsible_content_stylesheet(ui)

                # Container principale + content delle sezioni
                for w in self.quick_dock.findChildren(QWidget):
                    if w.objectName() == "QuickDockContainer":
                        w.setStyleSheet(
                            f"QWidget#QuickDockContainer {{ "
                            f"  background-color: {ui['window_bg']}; "
                            f"}}"
                        )
                    elif w.objectName() == "CollapsibleContent":
                        w.setStyleSheet(content_qss)

                # Scroll area
                for sa in self.quick_dock.findChildren(QScrollArea):
                    sa.setStyleSheet(
                        f"QScrollArea {{ border: none; "
                        f"background-color: {ui['quick_scroll_bg']}; }}"
                    )

                # Pulsanti + header
                btn_qss = build_quickdock_button_stylesheet(ui)
                for b in self.quick_dock.findChildren(QToolButton):
                    if b.objectName() == "CollapsibleHeader":
                        b.setStyleSheet(header_qss)
                        continue
                    if b.property('music_font'):
                        continue
                    b.setStyleSheet(btn_qss)
            except Exception as e:
                print(f"[THEME] quickdock: {e}")


    def smart_exec(self, action_name):
        from PyQt6.QtWidgets import QApplication
        
        focus_widget = QApplication.focusWidget()
        
        if hasattr(focus_widget, action_name):
            getattr(focus_widget, action_name)()
        else:
            ed = self.get_current_editor()
            if ed and hasattr(ed, action_name):
                getattr(ed, action_name)()

    def _group_multi_rests(self):
        ed = self.get_current_editor()
        if not ed:
            return
        import re
        text = ed.toPlainText()
        
        def repl(m):
            content = m.group(0)
            rest_type = m.group(1)
            count = len(re.findall(r'\b' + re.escape(rest_type) + r'\b', content))
            if count > 1:
                return f"{rest_type}*{count}"
            return content

        new_text = text
        has_multirest = False
        for dur in ['1', '2', '4', '8', '16', '2.', '4.', '8.']:
            pat = re.compile(r'\b([Rr]' + re.escape(dur) + r')(?:\s*\|?\s*\1)+\b')
            if pat.search(new_text):
                has_multirest = True
            new_text = pat.sub(repl, new_text)
            
        # Controlla se ci sono gia' multi-pause nel testo
        if re.search(r'[Rr]1\*\d+', new_text):
            has_multirest = True

        if has_multirest or new_text != text:
            if '\\compressMMRests' not in new_text:
                new_text = re.sub(r'(=\s*\\relative)', r'= \\compressMMRests \1', new_text)
                new_text = re.sub(r'(=\s*\\absolute)', r'= \\compressMMRests \1', new_text)
                new_text = re.sub(r'(=\s*\\fixed)', r'= \\compressMMRests \1', new_text)
            
            if new_text != text:
                from PyQt6.QtGui import QTextCursor
                cursor = ed.textCursor()
                cursor.beginEditBlock()
                ed.setPlainText(new_text)
                ed.document().setModified(True)
                cursor.endEditBlock()
                self.status_bar.showMessage("Multi-pause raggruppate e/o \\compressMMRests aggiunto.", 3000)
            else:
                self.status_bar.showMessage("\\compressMMRests aggiunto.", 3000)
        else:
            self.status_bar.showMessage("Nessuna multi-pausa da raggruppare.", 3000)

    def _edit_dita_block(self):
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QLabel,
            QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox)
        import re

        ed = self.get_current_editor()
        if not ed:
            return
        text = ed.toPlainText()

        expand_limit = 1
        staff_position = 0
        m_exp = re.search(r'MultiMeasureRest\.expand-limit\s*=\s*#(-?\d+)', text)
        if m_exp:
            expand_limit = int(m_exp.group(1))
        m_pos = re.search(r'MultiMeasureRest\.staff-position\s*=\s*#(-?\d+)', text)
        if m_pos:
            staff_position = int(m_pos.group(1))

        dlg = QDialog(self)
        dlg.setWindowTitle("Modifica blocco dita")
        layout = QVBoxLayout(dlg)
        
        grp = QGroupBox("MultiMeasureRest")
        form = QFormLayout(grp)
        
        sp_limit = QDoubleSpinBox()
        sp_limit.setRange(1, 100)
        sp_limit.setDecimals(0)
        sp_limit.setValue(expand_limit)
        form.addRow("expand-limit:", sp_limit)
        
        sp_pos = QDoubleSpinBox()
        sp_pos.setRange(-20, 20)
        sp_pos.setDecimals(0)
        sp_pos.setValue(staff_position)
        form.addRow("staff-position:", sp_pos)
        
        layout.addWidget(grp)
        
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        layout.addWidget(btns)
        
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
            
        val_limit = int(sp_limit.value())
        val_pos = int(sp_pos.value())
        
        lines = text.split('\n')
        new_lines = []
        in_dita = False
        depth = 0
        
        for line in lines:
            clean = re.sub(r'%.*$', '', line)
            clean = re.sub(r'"(?:\\.|[^"\\])*"', '', clean)
            
            if not in_dita:
                if re.search(r'dita\s*=\s*\{', clean) or re.search(r'\\dita\s*\{', clean):
                    in_dita = True
                    depth = clean.count('{') - clean.count('}')
                    if depth <= 0:
                        in_dita = False
                    continue
                
                if clean.strip().startswith('\\override'):
                    continue
                    
                new_lines.append(line)
            else:
                depth += clean.count('{') - clean.count('}')
                if depth <= 0:
                    in_dita = False
                continue
                
        clean_text = '\n'.join(new_lines)

        dita_lines = [
            "dita = {",
            "  \\override StringNumber.add-stem-support = ##t",
            "  \\override StrokeFinger.avoid-slur = #'outside",
            "  \\override StrokeFinger.add-stem-support = ##t",
            "  \\override StrokeFinger.font-size = #-5",
            "  \\override StringNumber.staff-padding = #'1.5",
            "  \\override Staff.OttavaBracket.dash-period = #0.2",
            "  \\override StringNumber.bound-details.down.padding = #2",
            "  \\override Accidental.extra-offset = #'(0.25 . 0)",
            "  \\override Fingering.extra-offset = #'(0.25 . 0)",
            "  \\override Glissando.extra-offset = #'(-0.25 . 0)",
            "  \\override Glissando.bound-details.right.padding = #1.5",
            "  \\override Glissando.minimum-length = #5",
            "  \\override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods",
            "  \\override Glissando.thickness = #2",
            "  \\override Score.Arpeggio.X-offset = #'-1.5",
            f"  \\override MultiMeasureRest.expand-limit = #{val_limit}",
            f"  \\override MultiMeasureRest.staff-position = #{val_pos}",
            "}"
        ]
        new_block = '\n'.join(dita_lines)

        insert_idx = 0
        m_var = re.search(r'(?m)^[a-zA-Z_]\w*\s*=', clean_text)
        if m_var:
            insert_idx = m_var.start()
            
        # Normalizza i newline per evitare scivolamenti
        before = clean_text[:insert_idx].rstrip('\n')
        after = clean_text[insert_idx:].lstrip('\n')
        
        if before:
            final_text = before + "\n\n" + new_block + "\n\n" + after
        else:
            final_text = new_block + "\n\n" + after

        from PyQt6.QtGui import QTextCursor
        cursor = ed.textCursor()
        cursor.beginEditBlock()
        ed.setPlainText(final_text)
        ed.document().setModified(True)
        cursor.endEditBlock()
        
        self.status_bar.showMessage("Blocco dita aggiornato e file pulito.", 3000)
    def _group_multi_rests(self):
        ed = self.get_current_editor()
        if not ed:
            return
        import re
        text = ed.toPlainText()
        
        def repl(m):
            content = m.group(0)
            rest_type = m.group(1)
            count = len(re.findall(r'\b' + re.escape(rest_type) + r'\b', content))
            if count > 1:
                return rest_type + "*" + str(count)
            return content

        new_text = text
        for dur in ['1', '2', '4', '8', '16', '2.', '4.', '8.']:
            pat = re.compile(r'\b([Rr]' + re.escape(dur) + r')(?:\s*\|?\s*\1)+\b')
            new_text = pat.sub(repl, new_text)

        has_multirest = bool(re.search(r'[Rr]\d+\*\d+', new_text))

        if has_multirest or new_text != text:
            if '\\compressMMRests' not in new_text:
                new_text = re.sub(r'(=\s*\\relative)', r'= \\compressMMRests \1', new_text)
                new_text = re.sub(r'(=\s*\\absolute)', r'= \\compressMMRests \1', new_text)
                new_text = re.sub(r'(=\s*\\fixed)', r'= \\compressMMRests \1', new_text)
            
            if new_text != text:
                from PyQt6.QtGui import QTextCursor
                cursor = ed.textCursor()
                cursor.beginEditBlock()
                ed.setPlainText(new_text)
                ed.document().setModified(True)
                cursor.endEditBlock()
                self.status_bar.showMessage("Multi-pause raggruppate e/o \\compressMMRests aggiunto.", 3000)
            else:
                self.status_bar.showMessage("\\compressMMRests aggiunto.", 3000)
        else:
            self.status_bar.showMessage("Nessuna multi-pausa da raggruppare.", 3000)

    def create_menu_bar(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("&File")
        
        
        new_action = QAction("&Nuovo", self)
        new_action.setShortcut(QKeySequence.StandardKey.New)
        new_action.triggered.connect(self.new_file)
        file_menu.addAction(new_action)
        
        # --- NUOVA AZIONE: WIZARD ---
        wizard_action = QAction("Nuovo da &Wizard...", self)
        wizard_action.setShortcut(QKeySequence("Ctrl+Shift+N"))
        wizard_action.triggered.connect(self.new_from_wizard)
        file_menu.addAction(wizard_action)
        # -----------------------------
        
        open_action = QAction("&Apri", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.open_file)
        file_menu.addAction(open_action)

        open_current_folder_action = QAction("Apri dalla cartella del file attuale...", self)
        open_current_folder_action.setShortcut(QKeySequence("Ctrl+Shift+O"))
        open_current_folder_action.triggered.connect(self.open_file_from_current_folder)
        file_menu.addAction(open_current_folder_action)
        
        self.recent_files_menu = file_menu.addMenu("File r&ecenti")
        self.update_recent_files_menu()
        
        save_action = QAction("&Salva", self)
        save_action.setShortcut(QKeySequence.StandardKey.Save)
        save_action.triggered.connect(self.save_file)
        file_menu.addAction(save_action)
        
        save_as_action = QAction("Salva &come...", self)
        save_as_action.setShortcut(QKeySequence.StandardKey.SaveAs)
        save_as_action.triggered.connect(self.save_file_as)
        file_menu.addAction(save_as_action)

        reload_action = QAction("&Ricarica documento", self)
        reload_action.setShortcut(QKeySequence("F5"))
        reload_action.setStatusTip("Ricarica il file corrente dal disco")
        reload_action.triggered.connect(self.reload_current_document)
        file_menu.addAction(reload_action)

        self.auto_reload_action = QAction(
            "Ricarica &automatica (modifiche esterne)", self, checkable=True)
        auto_reload_val = self.settings.value(
            "auto_reload_external", True, type=bool)
        self.auto_reload_action.setChecked(auto_reload_val)
        self.auto_reload_action.setStatusTip(
            "Ricarica automaticamente il file quando viene modificato "
            "da un altro programma")
        self.auto_reload_action.triggered.connect(self._toggle_auto_reload)
        file_menu.addAction(self.auto_reload_action)
        
        # --- Esporta MusicXML (via lytk) ---
        export_musicxml_action = QAction("Esporta &MusicXML...", self)
        export_musicxml_action.setStatusTip("Esporta il file corrente in MusicXML (via lytk)")
        export_musicxml_action.triggered.connect(self.export_musicxml)
        file_menu.addAction(export_musicxml_action)
        
        import_musicxml_action = QAction("&Importa MusicXML...", self)
        import_musicxml_action.setStatusTip(
            "Importa un file MusicXML in GNU LilyPond (via musicxml2ly)")
        import_musicxml_action.triggered.connect(self.import_musicxml)
        file_menu.addAction(import_musicxml_action)

        import_midi_action = QAction("Importa &MIDI...", self)
        import_midi_action.setStatusTip(
            "Importa un file MIDI in GNU LilyPond (via midi2ly)")
        import_midi_action.triggered.connect(self.import_midi)
        file_menu.addAction(import_midi_action)
        
        export_audio_action = QAction("Esporta &Audio (OGG/MP3/WAV)...", self)
        export_audio_action.setStatusTip(
            "Esporta il file corrente come audio (via GNU LilyPond + FluidSynth)")
        export_audio_action.triggered.connect(self.export_audio)
        file_menu.addAction(export_audio_action)
        
        export_video_action = QAction("Esporta &Video (MP4)...", self)
        export_video_action.setStatusTip(
            "Esporta il file corrente come video con barra-sequencer (via GNU LilyPond + FluidSynth + ffmpeg)")
        export_video_action.triggered.connect(self.export_video)
        file_menu.addAction(export_video_action)
        
        file_menu.addSeparator()

        extract_parts_action = QAction("&Estrai parti strumentali...", self)
        extract_parts_action.setStatusTip(
            "Crea un companion .ly con \\book per ogni parte")
        extract_parts_action.triggered.connect(self.extract_parts)
        file_menu.addAction(extract_parts_action)

        split_parts_action = QAction("&Scomponi in file per parte...", self)
        split_parts_action.setStatusTip(
            "Divide il master in file separati: common + parti + ensemble")
        split_parts_action.triggered.connect(self.split_parts)
        file_menu.addAction(split_parts_action)
        file_menu.addSeparator()

        self.restore_action = QAction("Ripristina sessione all'avvio", self, checkable=True)
        restore_val = self.settings.value("restore_session", True, type=bool)
        self.restore_action.setChecked(restore_val)
        self.restore_action.triggered.connect(self.toggle_restore_session)
        file_menu.addAction(self.restore_action)

        file_menu.addSeparator()
        
        exit_action = QAction("&Esci", self)
        exit_action.setShortcut(QKeySequence.StandardKey.Quit)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        edit_menu = menubar.addMenu("&Modifica")
        
        
        undo_action = QAction("&Annulla", self)
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        undo_action.triggered.connect(lambda: self.smart_exec('undo'))
        edit_menu.addAction("Inserisci \\include \"gui.ly\" (dita)", self._insert_gui_include)
        fingering_action = QAction("Personalizza diteggiatura...", self)
        fingering_action.setShortcut(QKeySequence("Ctrl+Alt+D"))
        fingering_action.triggered.connect(self.show_fingering_settings_dialog)
        edit_menu.addAction(fingering_action)
        edit_menu.addSeparator()
        edit_menu.addAction(undo_action)
        
        redo_action = QAction("&Ripeti", self)
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        redo_action.triggered.connect(lambda: self.smart_exec('redo'))
        edit_menu.addAction(redo_action)
        
        edit_menu.addSeparator()
        
        cut_action = QAction("&Taglia", self)
        cut_action.setShortcut(QKeySequence.StandardKey.Cut)
        cut_action.triggered.connect(lambda: self.smart_exec('cut'))
        edit_menu.addAction(cut_action)
        
        copy_action = QAction("&Copia", self)
        copy_action.setShortcut(QKeySequence.StandardKey.Copy)
        copy_action.triggered.connect(lambda: self.smart_exec('copy'))
        edit_menu.addAction(copy_action)
        
        paste_action = QAction("&Incolla", self)
        paste_action.setShortcut(QKeySequence.StandardKey.Paste)
        paste_action.triggered.connect(lambda: self.smart_exec('paste'))
        edit_menu.addAction(paste_action)
        edit_menu.addSeparator()

        duplicate_action = QAction("&Duplica nota/selezione", self)
        duplicate_action.setShortcut(QKeySequence("Ctrl+D"))
        duplicate_action.setStatusTip("Duplica la selezione o la nota/parola precedente")
        duplicate_action.triggered.connect(self._duplicate_in_editor)
        edit_menu.addAction(duplicate_action)

        transpose_action = QAction("&Trasponi...", self)
        transpose_action.setShortcut(QKeySequence("Ctrl+Shift+Y"))
        transpose_action.setStatusTip(
            "Trasponi la selezione o la voce corrente (Ctrl+Shift+Y)")
        transpose_action.triggered.connect(self.transpose_dialog)
        edit_menu.addAction(transpose_action)

        # --- DUPLICA BATTUTA (Ctrl+Shift+B) ---
        dup_measure_action = QAction("Duplica &battuta...", self)
        dup_measure_action.setShortcut(QKeySequence("Ctrl+Shift+B"))
        dup_measure_action.setStatusTip(
            "Duplica la battuta corrente in tutte le voci attive")
        dup_measure_action.triggered.connect(self.duplicate_measure)
        edit_menu.addAction(dup_measure_action)

        one_measure_action = QAction("Una riga, una battuta", self)
        one_measure_action.setStatusTip(
            "Va a capo dopo ogni bar check nella selezione o nel documento")
        one_measure_action.triggered.connect(
            self.format_one_measure_per_line)
        edit_menu.addAction(one_measure_action)

        toggle_barnum_action = QAction("Mostra/nascondi numeri di battuta", self)
        toggle_barnum_action.setShortcut("Ctrl+Alt+B")
        toggle_barnum_action.triggered.connect(self.toggle_bar_numbers)
        edit_menu.addAction(toggle_barnum_action)

        
       # --- NUOVA AZIONE: COMMENTO ---
        edit_menu.addSeparator()
        
        comment_action = QAction("C&ommenta/Decommenta", self)
        comment_action.setShortcut(QKeySequence("Ctrl+K"))
        comment_action.setToolTip("Aggiunge o rimuove il % dalla selezione")
        comment_action.triggered.connect(lambda: self.get_current_editor().toggle_comment() if self.get_current_editor() else None)
        group_rests_action = QAction("Raggruppa multi-pause (R1*N)", self)
        group_rests_action.triggered.connect(self._group_multi_rests)
        edit_menu.addAction(group_rests_action)
        
        edit_menu.addAction(comment_action)
        merge_markup_action = QAction("Unisci markup in colonna", self)
        merge_markup_action.setToolTip(
            "Unisce due markup adiacenti selezionati in una left-column")
        merge_markup_action.triggered.connect(
            lambda: self.get_current_editor().merge_markup_column()
            if self.get_current_editor() else None)
        edit_menu.addAction(merge_markup_action)
        invert_markup_action = QAction("Inverti markup adiacenti", self)
        invert_markup_action.setToolTip(
            "Inverte due markup adiacenti selezionati")
        invert_markup_action.triggered.connect(
            lambda: self.get_current_editor().invert_markup_events()
            if self.get_current_editor() else None)
        edit_menu.addAction(invert_markup_action)
        
        # --- RACCHIUDI IN... (Ctrl+Shift+R) ---
        # Menu popup con le parentesi disponibili. Default: repeat volta.
        repeat_action = QAction("&Racchiudi in...", self)
        repeat_action.setShortcut(QKeySequence("Ctrl+Shift+R"))
        repeat_action.setToolTip(
            "Racchiude il testo selezionato in \repeat volta, ( ), "
            "{ } o [ ]. Con cursore singolo inserisce la coppia vuota.")
        repeat_action.triggered.connect(self.show_wrap_menu)
        edit_menu.addAction(repeat_action)
        
        # --- TOGGLE REPEAT (MIDI / PDF) ---
        toggle_repeat_action = QAction("Toggle repeat (MIDI + PDF)", self)
        toggle_repeat_action.setShortcut(QKeySequence("Ctrl+Alt+R"))
        toggle_repeat_action.setToolTip(
            "Commenta/scommenta repeat e alternative (PDF) e unfoldRepeats (MIDI). "
            "Attivato = PDF lineare e MIDI senza ripetizioni.")
        toggle_repeat_action.triggered.connect(self.toggle_repeat_all)
        edit_menu.addAction(toggle_repeat_action)

        # --- TERZINA / GRUPPO IRREGOLARE ---
        tuplet_action = QAction("&Terzina (\\tuplet 3/2)", self)
        tuplet_action.setShortcut(QKeySequence("Ctrl+3"))
        tuplet_action.setToolTip(
            "Racchiude la selezione in \\tuplet 3/2 { } (terzina)")
        tuplet_action.triggered.connect(
            lambda: self.wrap_with_tuplet(3, 2))
        edit_menu.addAction(tuplet_action)

        tuplet_custom_action = QAction("&Gruppo irregolare...", self)
        tuplet_custom_action.setShortcut(QKeySequence("Ctrl+Shift+T"))
        tuplet_custom_action.setToolTip(
            "Racchiude la selezione in un gruppo irregolare "
            "con rapporto personalizzato (es. 5/4, 7/8)")
        tuplet_custom_action.triggered.connect(
            self.wrap_with_tuplet_custom)
        edit_menu.addAction(tuplet_custom_action)

        # --- REINDENTA TUTTO IL FILE (Ctrl+Shift+I) ---
        reindent_action = QAction("&Reindenta tutto il file", self)
        reindent_action.setShortcut(QKeySequence("Ctrl+Shift+I"))
        reindent_action.setToolTip(
            "Riformatta l'indentazione di tutto il file GNU LilyPond "
            "(stesso motore di Frescobaldi).")
        reindent_action.triggered.connect(self.reindent_current_file)
        edit_menu.addAction(reindent_action)

        cleanup_durations_action = QAction("&Pulisci durate ridondanti", self)
        cleanup_durations_action.setStatusTip(
            "Rimuove i numeri di durata uguali alla nota precedente")
        cleanup_durations_action.triggered.connect(self.cleanup_durations)
        edit_menu.addAction(cleanup_durations_action)

        relabs_action = QAction("&Converti voce: relative/assoluto...", self)
        relabs_action.setStatusTip(
            "Converte la voce corrente tra \\relative e \\absolute")
        relabs_action.triggered.connect(self.convert_relative_abs)
        edit_menu.addAction(relabs_action)

        # --- VAI A PARENTESI CORRISPONDENTE (Ctrl+Shift+M) ---
        goto_bracket_action = QAction("Vai a &parentesi corrispondente", self)
        goto_bracket_action.setShortcut(QKeySequence("Ctrl+Shift+M"))
        goto_bracket_action.setStatusTip(
            "Sposta il cursore sulla parentesi corrispondente "
            "( {, (, [, < )")
        goto_bracket_action.triggered.connect(self.goto_matching_bracket)
        edit_menu.addAction(goto_bracket_action)
        # -----------------------------------------------

        edit_menu.addSeparator()

        # --- AZIONE PER LA BARRA DI RICERCA ---
        find_action = QAction("🔎 &Cerca...", self)
        find_action.setShortcut(QKeySequence("Ctrl+F"))
        find_action.triggered.connect(self.show_find_bar)
        edit_menu.addAction(find_action)
        
        # --- NUOVE AZIONI: F3 e Shift+F3 ---
        find_next_action = QAction("Cerca successi&vo", self)
        find_next_action.setShortcut(QKeySequence("F3"))
        find_next_action.triggered.connect(self.find_bar.find_next)
        edit_menu.addAction(find_next_action)
        
        find_prev_action = QAction("Cerca &precedente", self)
        find_prev_action.setShortcut(QKeySequence("Shift+F3"))
        find_prev_action.triggered.connect(self.find_bar.find_prev)
        edit_menu.addAction(find_prev_action)
        # -----------------------------------
        
        # --- MENU PER IL PERCORSO DI INCLUSIONE E IMPOSTAZIONI ---
        edit_menu.addSeparator()
        # (L'azione "Imposta cartella inclusioni (gui.ly)..." e' stata
        # spostata in Modifica -> Impostazioni -> sezione GNU LilyPond.)
        
        settings_action = QAction("⚙️ &Impostazioni...", self)
        settings_action.setShortcut(QKeySequence("Ctrl+Alt+S"))
        settings_action.triggered.connect(self.open_settings_dialog)
        edit_menu.addAction(settings_action)
        # ------------------------------------------
        
        build_menu = menubar.addMenu("&Compila")
        compile_action = QAction("&Compila GNU LilyPond", self)
        compile_action.setShortcut(QKeySequence("ctrl+m"))
        compile_action.triggered.connect(self.compile_lilypond)
        build_menu.addAction(compile_action)

        # --- AGGIUNTA VOCE CONVERT-LY ---
        convert_action = QAction("Aggiorna con &convert-ly", self)
        convert_action.setToolTip("Aggiorna la sintassi del file alla versione corrente di GNU LilyPond")
        convert_action.setShortcut("Ctrl+Shift+C")
        convert_action.triggered.connect(self.open_convert_ly_dialog)
        build_menu.addAction(convert_action)
        # --------------------------------

        # --- RIGENERA INDICE PAGINE ---
        rigenera_index_action = QAction("\U0001F504 &Rigenera indice pagine", self)
        rigenera_index_action.setToolTip(
            "Forza la ricostruzione dell'indice pagina\u2192file (1-3 min). "
            "Serve quando aggiungi o rimuovi file inclusi dal progetto."
        )
        rigenera_index_action.triggered.connect(self.rigenera_page_index)
        build_menu.addAction(rigenera_index_action)
        # ------------------------------
        
        view_menu = menubar.addMenu("&Visualizza")
        view_menu.addAction(self.midi_dock.toggleViewAction())
        view_menu.addAction(self.editor_dock.toggleViewAction())
        view_menu.addAction(self.log_dock.toggleViewAction())
        view_menu.addAction(self.quick_dock.toggleViewAction())
        if hasattr(self, 'structure_dock'):
            view_menu.addAction(self.structure_dock.toggleViewAction())

        # --- Toggle barra-sequencer ---
        view_menu.addSeparator()
        self.bar_sequencer_action = QAction("📊 &Barra-sequencer", self)
        self.bar_sequencer_action.setCheckable(True)
        self.bar_sequencer_action.setShortcut(QKeySequence("Ctrl+B"))
        self.bar_sequencer_action.setToolTip(
            "Attiva/disattiva la barra-sequencer che segue il MIDI nel PDF\n"
            "Utile durante lo sviluppo per disattivare temporaneamente\n"
            "l'evidenziazione senza chiudere il PDF."
        )
        self.bar_sequencer_action.setChecked(
            self.settings.value("bar_sequencer_enabled", True, type=bool))
        self.bar_sequencer_action.toggled.connect(self._on_bar_sequencer_toggled)
        view_menu.addAction(self.bar_sequencer_action)

        # --- Lente d'ingrandimento PDF (Ctrl+H) ---
        self.loupe_action = QAction("🔍 &Lente d'ingrandimento PDF", self)
        self.loupe_action.setShortcut(QKeySequence("Ctrl+L"))
        self.loupe_action.setToolTip(
            "Attiva/disattiva la lente d'ingrandimento sul PDF.\n"
            "Premere Esc per chiudere.")
        self.loupe_action.triggered.connect(self._toggle_pdf_loupe)
        view_menu.addAction(self.loupe_action)

        # --- SOTTOMENU PDF ---
        view_menu.addSeparator()
        pdf_menu = view_menu.addMenu("📄 &PDF")

        self.side_by_side_action = QAction("📖 Pagine affiancate", self)
        self.side_by_side_action.setCheckable(True)
        self.side_by_side_action.setChecked(
            self.settings.value("pdf_side_by_side", False, type=bool)
        )
        self.side_by_side_action.setToolTip(
            "Visualizza due pagine per riga (Ctrl+Shift+A)"
        )
        # Scorciatoia lasciata solo sul pulsante toolbar per evitare
        # il conflitto "Ambiguous shortcut overload"
        self.side_by_side_action.toggled.connect(self._toggle_side_by_side)
        pdf_menu.addAction(self.side_by_side_action)

        self.compare_pdf_action = QAction("Confronta con PDF...", self)
        self.compare_pdf_action.setToolTip("Confronta il PDF corrente con un altro PDF (diff colorato)")
        self.compare_pdf_action.triggered.connect(self._open_pdf_diff_dialog)
        pdf_menu.addAction(self.compare_pdf_action)
        # ---------------------

        # --- NUOVO MENU DOCUMENTI ---
        self.documents_menu = menubar.addMenu("&Documenti")
        self.documents_menu.aboutToShow.connect(lambda: (self.update_documents_menu(), __import__('lilyeditor.i18n', fromlist=['translate_widget']).translate_widget(self)))
        
        # --- NUOVO MENU SESSIONI ---
        self.sessions_menu = menubar.addMenu("&Sessioni")
        self.sessions_menu.aboutToShow.connect(lambda: (self.update_sessions_menu(), __import__('lilyeditor.i18n', fromlist=['translate_widget']).translate_widget(self)))
        # ---------------------------

        # --- NUOVO MENU AIUTO ---
        help_menu = menubar.addMenu("A&iuto")
        
        # Manuale utente GalileVi (F1)
        manuale_action = QAction("📕 &Manuale GalileVi", self)
        manuale_action.setShortcut(QKeySequence("F1"))
        manuale_action.triggered.connect(self.show_manuale_dialog)
        help_menu.addAction(manuale_action)

        shortcuts_action = QAction("⌨ &Comandi da tastiera", self)
        shortcuts_action.setShortcut(QKeySequence("Ctrl+/"))
        shortcuts_action.triggered.connect(self.show_shortcuts_dialog)
        help_menu.addAction(shortcuts_action)

        help_menu.addSeparator()

        # Documentazione GNU LilyPond (F9)
        lily_docs_action = QAction("📖 &Documentazione GNU LilyPond", self)
        lily_docs_action.setShortcut(QKeySequence("F9"))
        lily_docs_action.triggered.connect(self.open_lilypond_docs)
        help_menu.addAction(lily_docs_action)
        
        help_menu.addSeparator()
        
        # Informazioni su GalileVi
        about_action = QAction("ℹ️ &Informazioni su GalileVi", self)
        about_action.triggered.connect(self.show_about_dialog)
        help_menu.addAction(about_action)

        support_menu = help_menu.addMenu("☕ &Sostieni GalileVi")
        kofi_action = QAction("Offerta su Ko-fi", self)
        kofi_action.triggered.connect(lambda: self._open_external_url("https://ko-fi.com/galilevi"))
        support_menu.addAction(kofi_action)
        sponsors_action = QAction("GitHub Sponsors", self)
        sponsors_action.triggered.connect(lambda: self._open_external_url("https://github.com/sponsors/oiram73"))
        support_menu.addAction(sponsors_action)

        # --- TEST CRASH LOG (rimuovere in produzione) ---
        help_menu.addSeparator()
        test_py_crash = QAction("Test crash (Python)", self)
        test_py_crash.triggered.connect(self._test_crash_python)
        help_menu.addAction(test_py_crash)
        test_segv = QAction("Test crash (SIGSEGV)", self)
        test_segv.triggered.connect(self._test_crash_segv)
        help_menu.addAction(test_segv)
        # ---------------------------

    def toggle_restore_session(self, checked):
        self.settings.setValue("restore_session", checked)

    def _toggle_split_toolbar(self, checked):
        QTimer.singleShot(0, self._apply_toolbar_btn_size)
        """Sposta le azioni di export tra la barra principale e la secondaria."""
        from PyQt6.QtCore import QSettings
        if checked:
            for act in self._export_actions:
                self.main_toolbar.removeAction(act)
                self.export_toolbar.addAction(act)
            self.export_toolbar.setVisible(True)
        else:
            for act in self._export_actions:
                self.export_toolbar.removeAction(act)
                self.main_toolbar.addAction(act)
            self.export_toolbar.setVisible(False)
        QSettings("LilyEditor", "LilyPondEditor").setValue("toolbar_split", checked)
    
    def create_toolbar(self):
        toolbar = QToolBar("Strumenti Principali")
        toolbar.setObjectName("MainToolBar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(20, 20))
        toolbar.setStyleSheet("QToolBar { spacing: 0px; padding: 0px; margin: 0px; border: 0px; } QToolBar::separator { width: 1px; margin: 0px 2px; } QToolButton { padding: 0px; margin: 0px; border: none; background: transparent; }")
        self.main_toolbar = toolbar
        # 1. Impostiamo lo stile "Solo Icona"
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(toolbar)
        
        # Icona emoji: il tema Breeze su KDE fornisce SVG symbolic che
        # Qt non rende in pixmap -> pulsante vuoto. Emoji funziona sempre.
        new_action = self._make_icon_action("document-new", "📄")
        new_action.setToolTip("Nuovo file vuoto")
        new_action.triggered.connect(self.new_file)
        toolbar.addAction(new_action)
        
        wizard_action = self._make_icon_action("tools-wizard", "🪄")
        wizard_action.setToolTip("Nuovo da Wizard (Ctrl+Shift+N)")
        wizard_action.triggered.connect(self.new_from_wizard)
        toolbar.addAction(wizard_action)
        
        open_action = self._make_icon_action("document-open", "📂")
        open_action.setToolTip("Apri file esistente")
        open_action.triggered.connect(self.open_file)
        toolbar.addAction(open_action)
        
        save_action = self._make_icon_action("document-save", "💾")
        save_action.setToolTip("Salva (Ctrl+S)")
        save_action.triggered.connect(self.save_file)
        toolbar.addAction(save_action)
        
        save_as_action = self._make_icon_action("document-save-as", "📋")
        save_as_action.setToolTip("Salva con nome (Ctrl+Shift+S)")
        save_as_action.triggered.connect(self.save_file_as)
        toolbar.addAction(save_as_action)
        
        undo_action = self._make_icon_action("edit-undo", "↩️")
        undo_action.setToolTip("Annulla (Ctrl+Z)")
        undo_action.triggered.connect(lambda: self.smart_exec('undo'))
        toolbar.addAction(undo_action)
        
        redo_action = self._make_icon_action("edit-redo", "↪️")
        redo_action.setToolTip("Ripeti (Ctrl+Y)")
        redo_action.triggered.connect(lambda: self.smart_exec('redo'))
        toolbar.addAction(redo_action)
        
        toolbar.addSeparator()
        
        find_action = self._make_icon_action("edit-find", "🔍")
        find_action.setToolTip("Cerca (Ctrl+F)")
        find_action.triggered.connect(self.show_find_bar)
        toolbar.addAction(find_action)
        
        replace_action = self._make_icon_action("edit-find-replace", "🔄")
        replace_action.setToolTip("Sostituisci (apre la barra di ricerca)")
        replace_action.triggered.connect(self.show_find_bar)
        toolbar.addAction(replace_action)
        
        reindent_action = self._make_icon_action("format-indent-more", "📝")
        reindent_action.setToolTip("Reindenta tutto il file (Ctrl+Shift+I)")
        reindent_action.triggered.connect(self.reindent_current_file)
        toolbar.addAction(reindent_action)
        
        toolbar.addSeparator()
        
        export_audio_action = self._make_icon_action("audio-x-generic", "🎵")
        export_audio_action.setToolTip("Esporta Audio (OGG/MP3/WAV)")
        export_audio_action.triggered.connect(self.export_audio)
        
        export_video_action = self._make_icon_action("video-x-generic", "🎬")
        export_video_action.setToolTip("Esporta Video")
        export_video_action.triggered.connect(self.export_video)
        
        export_musicxml_action = self._make_icon_action("document-export", "📤")
        export_musicxml_action.setToolTip("Esporta MusicXML")
        export_musicxml_action.triggered.connect(self.export_musicxml)
        
        import_musicxml_action = self._make_icon_action("document-import", "📥")
        import_musicxml_action.setToolTip("Importa MusicXML")
        import_musicxml_action.triggered.connect(self.import_musicxml)

        import_midi_action = self._make_icon_action("input-keyboard", "🎹")
        import_midi_action.setToolTip("Importa MIDI")
        import_midi_action.triggered.connect(self.import_midi)
        
        self._export_actions = [export_audio_action, export_video_action, export_musicxml_action, import_musicxml_action, import_midi_action]
        for act in self._export_actions:
            toolbar.addAction(act)
        
        self.export_toolbar = QToolBar("Esportazioni")
        self.export_toolbar.setObjectName("ExportToolBar")
        self.export_toolbar.setMovable(False)
        self.export_toolbar.setFloatable(False)
        self.export_toolbar.setIconSize(QSize(20, 20))
        self.export_toolbar.setStyleSheet("QToolBar { spacing: 0px; padding: 0px; margin: 0px; border: 0px; } QToolBar::separator { width: 1px; margin: 0px 2px; } QToolButton { padding: 0px; margin: 0px; border: none; background: transparent; }")
        self.export_toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self.addToolBar(self.export_toolbar)
        self.export_toolbar.setVisible(False)
        
        # Riduco al solo emoji, descritto nel ToolTip
        font_action = self._make_icon_action("preferences-desktop-font", "🔤")
        font_action.setToolTip("Font Testo (Applica font personalizzato)")
        font_action.triggered.connect(self.insert_font_markup)
        toolbar.addAction(font_action)
        
        toolbar.addSeparator()
        
        barnum_action = self._make_icon_action("format-text-symbol", "🔢")
        barnum_action.setToolTip("Mostra/nascondi numeri di battuta")
        barnum_action.triggered.connect(self.toggle_bar_numbers)
        toolbar.addAction(barnum_action)
        
        duplicate_action = self._make_icon_action("edit-copy", "📑")
        duplicate_action.setToolTip("Duplica nota/selezione (Ctrl+D)")
        duplicate_action.triggered.connect(self._duplicate_in_editor)
        toolbar.addAction(duplicate_action)
        
        transpose_action = self._make_icon_action("transform-move", "🎼")
        transpose_action.setToolTip("Trasponi... (Ctrl+Shift+Y)")
        transpose_action.triggered.connect(self.transpose_dialog)
        toolbar.addAction(transpose_action)
        
        toolbar.addSeparator()
        
        include_gui_action = self._make_icon_action("insert-link", "🔗")
        include_gui_action.setToolTip("Inserisci \\include \"gui.ly\" (dita)")
        include_gui_action.triggered.connect(self._insert_gui_include)
        toolbar.addAction(include_gui_action)
        
        split_parts_action = self._make_icon_action("document-multiple", "🗂")
        split_parts_action.setToolTip("Scomponi in file per parte...")
        split_parts_action.triggered.connect(self.split_parts)
        toolbar.addAction(split_parts_action)

        # --- TOGGLE INSERIMENTO VELOCE ---
        quick_toggle = self._make_icon_action("flash", "⚡")
        quick_toggle.setToolTip("Apri/chiudi Inserimento Veloce (Ctrl+I)")
        quick_toggle.setShortcut(QKeySequence("Ctrl+I"))
        quick_toggle.triggered.connect(self._toggle_quick_dock)
        toolbar.addAction(quick_toggle)
        self.repeat_tb_action = self._make_icon_action("media-playlist-repeat", "🔁")
        self.repeat_tb_action.setToolTip("Attiva/disattiva \\repeat (MIDI + PDF) [Ctrl+Alt+R]")
        self.repeat_tb_action.triggered.connect(self.toggle_repeat_all)
        toolbar.addAction(self.repeat_tb_action)

        # Toggle barra-sequencer in toolbar (con feedback visivo chiaro)
        self.bar_sequencer_tb_action = self._make_icon_action("view-statistics", "📊")
        self.bar_sequencer_tb_action.setCheckable(True)
        self.bar_sequencer_tb_action.setChecked(
            self.settings.value("bar_sequencer_enabled", True, type=bool))
        self.bar_sequencer_tb_action.toggled.connect(self._on_bar_sequencer_toggled)
        toolbar.addAction(self.bar_sequencer_tb_action)

        # Stile dedicato per il pulsante toolbar: distinguere checked/unchecked
        self.bar_sequencer_tb_action.setToolTip(self._bartoggle_tooltip(
            self.bar_sequencer_tb_action.isChecked()))
        # Applica lo stile al QToolButton corrispondente (trovato dopo l'add)
        self._apply_bartoggle_toolbar_style()
        # ---------------------------------

        # --- PULISCI PDF-BRANI INDIVIDUALI ---
        clean_action = self._make_icon_action("edit-clear", "🧹")
        clean_action.setToolTip("Rimuovi i pdf individuali dei singoli brani")
        clean_action.triggered.connect(self._clean_individual_pdfs)
        toolbar.addAction(clean_action)
        # --------------------------------------

        # --- RIGENERA INDICE PAGINE (toggle) ---
        self.rebuild_index_action = self._make_icon_action("view-refresh", "\U0001F504")
        self.rebuild_index_action.setToolTip("Rigenera indice pagine (1-3 min)")
        self.rebuild_index_action.triggered.connect(self.rigenera_page_index)
        toolbar.addAction(self.rebuild_index_action)
        # ------------------------------
        
        # --- NUOVO PULSANTE POINT & CLICK ---
        self.pnc_action = self._make_icon_action("input-mouse", "🎯")
        self.pnc_action.setToolTip("Attiva/Disattiva Point & Click")
        self.pnc_action.triggered.connect(self.toggle_point_and_click)
        toolbar.addAction(self.pnc_action)
        # ------------------------------------
        
        current_dir = os.path.dirname(os.path.abspath(__file__))
        icon_path = os.path.join(current_dir, "..", "galilevi_icon.png")

        from PyQt6.QtGui import QIcon
        icon = QIcon(icon_path)
        if icon.isNull():
            # Fallback: prova nella cartella installata /opt/GalileVi/
            alt = "/opt/GalileVi/galilevi_icon.png"
            icon = QIcon(alt)
        if icon.isNull():
            # Fallback finale: icona di sistema "run"
            icon = QIcon.fromTheme("system-run")
        if icon.isNull():
            # Ultimo tentativo: icona standard Qt (QStyle gia' importato)
            icon = self.style().standardIcon(
                _QStyle.StandardPixmap.SP_MediaPlay)
        self.compile_icon_normal = icon

        self.compile_action = QAction(self.compile_icon_normal, "", self)
        self.compile_action.setToolTip("Compila GNU LilyPond (Ctrl+M)")
        self.compile_action.triggered.connect(self.compile_lilypond)
        toolbar.addAction(self.compile_action)
        
        # Cattura il pulsante fisico per cambiargli stile durante la compilazione
        self.compile_button = toolbar.widgetForAction(self.compile_action)
        
        toolbar.addSeparator()

        from PyQt6.QtWidgets import QLabel, QComboBox
        from .widgets.marquee_combo import MarqueeComboBox

        self.pdf_file_combo = MarqueeComboBox()
        self.pdf_file_combo.setMinimumWidth(180)
        # Evita che il combo si espanda a dismisura nella toolbar:
        # la sizePolicy Expanding lo faceva allargare fino a spingere
        # gli altri controlli fuori schermo.
        self.pdf_file_combo.setMaximumWidth(400)
        self.pdf_file_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.pdf_file_combo.setMinimumContentsLength(8)
        self.pdf_file_combo.setEnabled(False)
        self.pdf_file_combo.currentIndexChanged.connect(
            self._on_pdf_book_changed)
        toolbar.addWidget(self.pdf_file_combo)
        
        self.paper_action = self._make_icon_action("document-page-setup", "📐")
        self.paper_action.setToolTip("Inserisci/Vai al blocco \\paper")
        self.paper_action.triggered.connect(self._edit_paper_block)
        toolbar.addAction(self.paper_action)
        
        self.dita_action = self._make_icon_action("document-properties", "🎸")
        self.dita_action.setToolTip("Modifica blocco \\dita (MultiMeasureRest)")
        self.dita_action.triggered.connect(self._edit_dita_block)
        toolbar.addAction(self.dita_action)
        
        self.print_action = self._make_icon_action("document-print", "🖨")
        self.print_action.setToolTip("Stampa PDF")
        self.print_action.setEnabled(False)
        self.print_action.triggered.connect(self.print_pdf)
        toolbar.addAction(self.print_action)

        # --- ESPORTA PDF IN... ---
        self.export_pdf_action = self._make_icon_action("document-send", "📤")
        self.export_pdf_action.setToolTip(
            "Esporta il PDF corrente in un'altra cartella (es. USB)")
        self.export_pdf_action.setEnabled(False)
        self.export_pdf_action.triggered.connect(self.export_pdf_to)
        toolbar.addAction(self.export_pdf_action)
        # -------------------------
        
        toolbar.addSeparator()
        

        # --- CONTROLLO PAGINA (QLineEdit + 2 QToolButton) ---
        from PyQt6.QtWidgets import (
            QWidget as _QW, QHBoxLayout as _QH, QVBoxLayout as _QV,
            QLineEdit as _QLE, QToolButton as _QTB,
        )
        from PyQt6.QtGui import QIntValidator
        self.page_nav_widget = _QW()
        self.page_nav_widget.setObjectName("PageNavWidget")
        self.page_nav_widget.setFixedHeight(31)
        self.page_nav_widget.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        nav_lay = _QH(self.page_nav_widget)
        nav_lay.setContentsMargins(0, 0, 0, 0)
        nav_lay.setSpacing(0)

        # Campo numerico
        self.page_input = _QLE()
        self.page_input.setFixedSize(44, 28)
        self.page_input.setFrame(False)
        self.page_input.setAlignment(Qt.AlignmentFlag.AlignCenter)
        _f = self.page_input.font(); _f.setPointSize(13); _f.setBold(True); self.page_input.setFont(_f)
        self.page_input.setValidator(QIntValidator(1, 9999))
        self.page_input.setText("1")
        self.page_input.setEnabled(False)
        self.page_input.setToolTip("Vai alla pagina (Invio per confermare)")
        self.page_input.returnPressed.connect(self._on_page_input_enter)
        self.page_input.editingFinished.connect(self._on_page_input_enter)
        nav_lay.addWidget(self.page_input)

        # Colonna dei due pulsanti (su/giu)
        btn_col_w = _QW()
        btn_col_w.setFixedWidth(24)
        btn_col = _QV(btn_col_w)
        btn_col.setContentsMargins(0, 0, 0, 0)
        btn_col.setSpacing(0)

        self.page_btn_up = _QTB()
        self.page_btn_up.setText("\u25B2")
        self.page_btn_up.setAutoRaise(True)
        self.page_btn_up.setFixedSize(24, 15)
        _f = self.page_btn_up.font(); _f.setPointSize(10); self.page_btn_up.setFont(_f)
        self.page_btn_up.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.page_btn_up.setToolTip("Pagina precedente")
        self.page_btn_up.clicked.connect(self._on_page_btn_up)

        self.page_btn_down = _QTB()
        self.page_btn_down.setText("\u25BC")
        self.page_btn_down.setAutoRaise(True)
        self.page_btn_down.setFixedSize(24, 15)
        _f = self.page_btn_down.font(); _f.setPointSize(10); self.page_btn_down.setFont(_f)
        self.page_btn_down.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.page_btn_down.setToolTip("Pagina successiva")
        self.page_btn_down.clicked.connect(self._on_page_btn_down)

        btn_col.addWidget(self.page_btn_up)
        btn_col.addWidget(self.page_btn_down)
        nav_lay.addWidget(btn_col_w)

        # Label "di N"
        self.page_label_widget = QLabel("di 0")
        self.page_label_widget.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.page_label_widget.setStyleSheet("font-size: 14px; font-weight: bold; padding: 0 4px;")
        self.page_label_widget.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        nav_lay.addWidget(self.page_label_widget)

        toolbar.addWidget(self.page_nav_widget)
        # ---------------------------------------------------
        


        # --- PULSANTE PAGINE AFFIANCATE ---
        self.side_by_side_toolbar_action = self._make_icon_action("view-pages-facing", "📖")
        self.side_by_side_toolbar_action.setCheckable(True)
        self.side_by_side_toolbar_action.setChecked(
            self.settings.value("pdf_side_by_side", False, type=bool)
        )
        self.side_by_side_toolbar_action.setToolTip(
            "Pagine affiancate (Ctrl+Shift+A)"
        )
        self.side_by_side_toolbar_action.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.side_by_side_toolbar_action.toggled.connect(self._toggle_side_by_side)
        toolbar.addAction(self.side_by_side_toolbar_action)
        # ---------------------------------
        
        toolbar.addSeparator()
        
        self.zoom_out_action = self._make_icon_action("zoom-out", "➖")
        self.zoom_out_action.setToolTip("Rimpicciolisci")
        self.zoom_out_action.setShortcut(QKeySequence.StandardKey.ZoomOut)
        self.zoom_out_action.triggered.connect(self.pdf_viewer.zoom_out)
        self.zoom_out_action.setEnabled(False)
        toolbar.addAction(self.zoom_out_action)
        
        self.zoom_combo = QComboBox()
        self.zoom_combo.addItems(["Pagina", "Larghezza", "Altezza", "50%", "75%", "100%", "125%", "150%", "200%", "300%"])
        self.zoom_combo.setCurrentText("100%")
        self.zoom_combo.setMinimumWidth(118)
        self.zoom_combo.setEnabled(False)
        self.zoom_combo.setEditable(True)
        self.zoom_combo.lineEdit().setReadOnly(True) 
        self.zoom_combo.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        toolbar.addWidget(self.zoom_combo)
        
        self.zoom_in_action = self._make_icon_action("zoom-in", "➕")
        self.zoom_in_action.setToolTip("Ingrandisci")
        self.zoom_in_action.setShortcut(QKeySequence.StandardKey.ZoomIn)
        self.zoom_in_action.triggered.connect(self.pdf_viewer.zoom_in)
        self.zoom_in_action.setEnabled(False)
        toolbar.addAction(self.zoom_in_action)

        toolbar.addSeparator()

        self.extern_action = self._make_icon_action("external-link", "↗")
        self.extern_action.setToolTip("Apri con visualizzatore esterno")
        self.extern_action.triggered.connect(self.pdf_viewer.open_externally)
        self.extern_action.setEnabled(False)
        toolbar.addAction(self.extern_action)

        # --- TOGGLE TEMA RAPIDO (Scuro <-> Chiaro) in fondo alla toolbar ---
        toolbar.addSeparator()
        self.theme_toggle_action = QAction(_emoji_icon("☀"), "", self)
        self.theme_toggle_action.setProperty("gv_emoji", "☀")
        self.theme_toggle_action.setToolTip("Cambia tema (Scuro / Chiaro)")
        self.theme_toggle_action.triggered.connect(self.toggle_app_theme)
        toolbar.addAction(self.theme_toggle_action)
        
        self.split_toggle_action = self._make_icon_action("view-split-top-bottom", "⇕")
        self.split_toggle_action.setToolTip("Toolbar: barra unica / due barre (esportazioni)")
        self.split_toggle_action.setCheckable(True)
        self.split_toggle_action.triggered.connect(self._toggle_split_toolbar)
        toolbar.addAction(self.split_toggle_action)
        
        from PyQt6.QtCore import QSettings
        if QSettings("LilyEditor", "LilyPondEditor").value("toolbar_split", True, type=bool):
            self.split_toggle_action.setChecked(True)
            self._toggle_split_toolbar(True)

        # Forza 24x24 sui widget-azione della toolbar principale
        try:
            from PyQt6.QtWidgets import QToolButton as _QTB_FORCE
            for _act in toolbar.actions():
                _w = toolbar.widgetForAction(_act)
                if _w is not None and isinstance(_w, _QTB_FORCE):
                    _w.setFixedSize(24, 24)
        except Exception:
            pass
        
        # Long-press sul pulsante tema: mostra il menu di tutti i temi.
        # Click normale -> toggle Scuro/Chiaro. Click lungo >500ms -> menu.
        from PyQt6.QtCore import QTimer as _QTimer
        self._theme_long_press_timer = _QTimer(self)
        self._theme_long_press_timer.setSingleShot(True)
        self._theme_long_press_timer.setInterval(500)
        self._theme_long_press_timer.timeout.connect(self._show_theme_menu)
        self._theme_long_press_active = False
        self._theme_long_press_ignore_next_click = False
        _theme_btn = toolbar.widgetForAction(self.theme_toggle_action)
        if _theme_btn is not None:
            _theme_btn.installEventFilter(self)
            self._theme_toggle_btn = _theme_btn
        # -------------------------------------------------------------------

        self.pdf_viewer.zoom_updated.connect(self.zoom_combo.setCurrentText)
        self.zoom_combo.textActivated.connect(self.pdf_viewer.set_zoom_mode)
        # La vecchia connessione a page_updated (QLabel.setText) e'
        # stata rimossa: usiamo page_info(int, int) per aggiornare
        # spinbox + label "di N".
        self.pdf_viewer.page_info.connect(self._on_page_info)
        self.pdf_viewer.pdf_loaded_signal.connect(self.zoom_combo.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.zoom_out_action.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.zoom_in_action.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.extern_action.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.export_pdf_action.setEnabled)
        # Riapplica il tema al pdf viewer dopo ogni reload (i label
        # delle pagine vengono ricreati con bg bianco hardcoded)
        self.pdf_viewer.pdf_loaded_signal.connect(
            self._reapply_pdf_viewer_theme)
        self.pdf_viewer.pdf_loaded_signal.connect(self.page_input.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.page_btn_up.setEnabled)
        self.pdf_viewer.pdf_loaded_signal.connect(self.page_btn_down.setEnabled)
        
        # I segnali nav_*_enabled ora controllano i pulsanti ▲▼ del
        # nuovo controllo pagina (i vecchi ← → sono stati rimossi)
        self.pdf_viewer.nav_prev_enabled.connect(self.page_btn_up.setEnabled)
        self.pdf_viewer.nav_next_enabled.connect(self.page_btn_down.setEnabled)

        
    def update_documents_menu(self):
        self.documents_menu.clear()
        
        count = self.tabs.count()
        if count == 0:
            empty_action = QAction("Nessun documento aperto", self)
            empty_action.setEnabled(False)
            self.documents_menu.addAction(empty_action)
            return
            
        for i in range(count):
            tab_title = self.tabs.tabText(i)
            editor = self.tabs.widget(i)
            filepath = getattr(editor, 'filepath', None)
            
            label_text = f"{i + 1}. {tab_title}"
            action = QAction(label_text, self)
            if filepath:
                action.setToolTip(filepath)
                
            if i == self.tabs.currentIndex():
                action.setCheckable(True)
                action.setChecked(True)
                
            # Assegna l'indice fisso per il salto alla scheda corretta
            action.triggered.connect(lambda checked, index=i: self.tabs.setCurrentIndex(index))
            self.documents_menu.addAction(action)

    def load_associated_files(self, file_path):
        import time as _t4; _t4a = _t4.time()
        import os
        from PyQt6.QtCore import QTimer
        
        # --- RISOLUZIONE INFALLIBILE NOMI FILE (Niente più pathlib) ---
        # Tagliamo la stringa esattamente all'ULTIMO punto per rimuovere solo .ly o .ily
        base_no_ext = file_path.rsplit('.', 1)[0]
        
        pdf_path = base_no_ext + '.pdf'
        midi_path = base_no_ext + '.midi'
        mid_path = base_no_ext + '.mid'
        
        # Rete di sicurezza: se GNU LilyPond o il compilatore hanno alterato il nome per via dei punti
        # GalileVi prova a indovinare tutte le varianti generate!
        if not os.path.exists(pdf_path):
            cartella = os.path.dirname(file_path)
            nome_base = os.path.basename(base_no_ext)
            
            varianti = [
                os.path.join(cartella, nome_base.replace('.', '_') + '.pdf'), # es: 02Corrente-t_4_0.pdf
                os.path.join(cartella, nome_base.replace('.', '-') + '.pdf'), # es: 02Corrente-t-4-0.pdf
                os.path.join(cartella, nome_base.split('.')[0] + '.pdf')      # es: 02Corrente-t.pdf
            ]
            for variante in varianti:
                if os.path.exists(variante):
                    pdf_path = variante
                    break
        # --------------------------------------------------------------
        
        # 1. Inizializza memoria (persistente via QSettings JSON)
        if not hasattr(self, 'pdf_positions'):
            self.pdf_positions = {}
            try:
                import json
                raw = self.settings.value("pdf_positions_json", "", type=str)
                if raw:
                    loaded = json.loads(raw)
                    self.pdf_positions = {k: tuple(v) for k, v in loaded.items()}
                    print(f"[PDF-POS] caricate {len(self.pdf_positions)} posizioni da settings")
            except Exception as e:
                print(f"[PDF-POS] errore caricamento: {e}")
            self.current_loaded_pdf = None
            if hasattr(self.pdf_viewer, 'pdf_loaded_signal'):
                self.pdf_viewer.pdf_loaded_signal.connect(self.restore_pdf_scroll)
            
        # 2. Salva posizione attuale PRIMA di cambiare PDF
        #    Solo se il viewer ha contenuto valido (evita di salvare 0
        #    quando il viewer e' vuoto durante un load in corso).
        if (getattr(self, 'current_loaded_pdf', None)
                and hasattr(self.pdf_viewer, 'scroll_area')
                and getattr(self.pdf_viewer, '_page_items', None)):
            v_val = self.pdf_viewer.scroll_area.verticalScrollBar().value()
            h_val = self.pdf_viewer.scroll_area.horizontalScrollBar().value()
            self.pdf_positions[self.current_loaded_pdf] = (v_val, h_val)
            print(f"[PDF-POS] save {self.current_loaded_pdf.rsplit('/',1)[-1]}: v={v_val} h={h_val}")
            
        # 3. GESTIONE PDF
        if os.path.exists(pdf_path):
            import time as _t2b; _t2b = _t2b if False else __import__('time').time()
            self.update_pdf_ui(pdf_path)
            # Se questo file ha \include, il suo pdf E' il pdf-libro.
            # Lo registriamo per distinguerlo dai pdf-brani individuali.
            import time as _t2; _t2a = _t2.time()
            try:
                from .page_indexer import parse_includes
                if parse_includes(file_path):
                    self._book_pdf_path = pdf_path
            except Exception:
                pass
            _t2a = _t2.time()
            # Carica SUBITO l'indice da cache (istantaneo): senza questo,
            # cliccando sul PDF prima che la compilazione in background
            # finisca, page_file_map e' vuoto e la ricerca va a caso.
            self._try_load_cached_page_index(file_path, pdf_path)
            _t2a = _t2.time()
            _skip_reload = False
            if file_path.endswith('-parts.ly'):
                if hasattr(self, '_last_companion_pdf'):
                    _saved = self._last_companion_pdf.get(file_path)
                    if _saved and os.path.exists(_saved) and getattr(self, 'current_loaded_pdf', None) == _saved:
                        _skip_reload = True
            
            if getattr(self, 'current_loaded_pdf', None) != pdf_path and not _skip_reload:
                try:
                    if hasattr(self.pdf_viewer, 'invalidate_cache'):
                        self.pdf_viewer.invalidate_cache()
                except Exception:
                    pass
                
                # --- TRUCCO VELOCITA': Spegne la grafica per non sprecare CPU ---
                if hasattr(self.pdf_viewer, 'scroll_area'):
                    self.pdf_viewer.scroll_area.setUpdatesEnabled(False)
                # ----------------------------------------------------------------
                
                # Recupera posizione salvata per QUESTO pdf (se esiste).
                # Se il PDF e' nuovo (mai visto), usa (0, 0) invece di
                # None: altrimenti load_pdf eredita _pending_async_state
                # del PDF precedente e il nuovo parte a meta' pagina.
                restore = getattr(self, 'pdf_positions', {}).get(pdf_path)
                if restore is None:
                    restore = (0, 0)
                self.current_loaded_pdf = pdf_path
                self.pdf_viewer.load_pdf(pdf_path, restore_from=restore)
        else:
            # File senza PDF "main" (es. companion "-parts.ly": i suoi
            # PDF sono "<base>-parts-Parte.pdf"). Chiama comunque
            # update_pdf_ui(None): ha un fallback che popola il combo
            # via _scan_pdf_books, cosi' l'utente vede le parti gia'
            # compilate senza dover ricompilare ad ogni apertura.
            self.update_pdf_ui(None)
            
        # --- GESTIONE MIDI ---
        # Stessa rete di sicurezza per scovare i file MIDI rinominati
        if not os.path.exists(midi_path) and not os.path.exists(mid_path):
            cartella = os.path.dirname(file_path)
            nome_base = os.path.basename(base_no_ext)
            for est in ['.midi', '.mid']:
                for var in [nome_base.replace('.', '_'), nome_base.replace('.', '-'), nome_base.split('.')[0]]:
                    test_midi = os.path.join(cartella, var + est)
                    if os.path.exists(test_midi):
                        if est == '.midi': midi_path = test_midi
                        else: mid_path = test_midi
                        break

        if os.path.exists(midi_path):
            self.midi_viewer.load_midi(midi_path)
            self.midi_panel.file_combo.clear()
            self.midi_panel.file_combo.addItem(os.path.basename(midi_path))
            self._sync_tempo_from_editor()
        elif os.path.exists(mid_path):
            self.midi_viewer.load_midi(mid_path)
            self.midi_panel.file_combo.clear()
            self.midi_panel.file_combo.addItem(os.path.basename(mid_path))
            self._sync_tempo_from_editor()
        else:
            self.midi_viewer.current_midi = None
            self.midi_panel.file_combo.clear()
            self.midi_panel.lbl_time.setText("0:00 / 0:00")

    def restore_pdf_scroll(self):
        from PyQt6.QtCore import QTimer
        
        # Funzione di sicurezza che riaccende la grafica
        def unfreeze():
            if hasattr(self, 'pdf_viewer') and hasattr(self.pdf_viewer, 'scroll_area'):
                self.pdf_viewer.scroll_area.setUpdatesEnabled(True)

        # Lo scroll e' gia' gestito da load_pdf(restore_from=...) al
        # momento del load. Qui dobbiamo solo riaccendere la grafica.
        def apply_final():
            unfreeze()
            if hasattr(self, 'pdf_viewer') and hasattr(self.pdf_viewer, 'scroll_area'):
                self.pdf_viewer.scroll_area.viewport().update()

        QTimer.singleShot(0, apply_final)

    def load_last_file(self):
        self.tabs.blockSignals(True) 
        try:
            self._is_restoring = True 
            
            saved_volume = self.settings.value("midi_volume")
            if saved_volume is not None:
                self.midi_panel.vol_slider.setValue(int(saved_volume))
                saved_count_in = int(self.settings.value("midi_count_in", 0))
                idx = self.midi_panel.combo_count_in.findData(saved_count_in)
                if idx >= 0:
                    self.midi_panel.combo_count_in.setCurrentIndex(idx)
                if hasattr(self.midi_viewer, "set_count_in"):
                    self.midi_viewer.set_count_in(saved_count_in)
            
            # NOTA: geometry e windowState sono applicati in
            # _early_restore_geometry_state() (chiamato in __init__
            # prima di show()) per evitare salti visivi all'avvio.

            restore_session = self.settings.value("restore_session", True, type=bool)
            if restore_session:
                open_files = self.settings.value("open_files", [])
                if isinstance(open_files, str):
                    open_files = [open_files]
                    
                for file_path in open_files:
                    if file_path and os.path.exists(file_path):
                        self.open_specific_file(file_path)

                last_file = self.settings.value("last_file", "")
                if last_file and os.path.exists(last_file):
                    for i in range(self.tabs.count()):
                        ed = self.tabs.widget(i)
                        if getattr(ed, 'filepath', None) == last_file:
                            self.tabs.setCurrentIndex(i)
                            break

                # Ripristina il nome della sessione attiva (se salvato) e la
                # sua cartella di lavoro
                last_session = self.settings.value("last_session_name", "", type=str)
                if last_session:
                    self.current_session_name = last_session
                    self.current_session_root = self._load_session_root_from_settings(last_session)
                    self._session_tracking_active = True

            self._is_restoring = False
            self.tabs.blockSignals(False)

            self.update_window_title()
            self.on_tab_changed(self.tabs.currentIndex())
            
        except Exception as e:
            print(f"Error loading last session: {e}")
            self._is_restoring = False
            self.tabs.blockSignals(False)

    def on_compile_complete(self, success, output, pdf_path, midi_path):
        import os
        from PyQt6.QtCore import Qt  # Aggiunto per gestire gli stili
        self.is_compiling = False 
        if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
            try:
                self.pdf_viewer.set_compilation_state(False)
            except Exception:
                pass
        # Invalida la cache del PDF: il contenuto è cambiato
        try:
            if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
                self.pdf_viewer.invalidate_cache()
        except Exception:
            pass
        
        # --- RIPRISTINA IL PULSANTE COMPILA ---
        if hasattr(self, 'compile_action'):
            self.compile_action.setEnabled(True)
            self.compile_action.setIcon(self.compile_icon_normal)
            self.compile_action.setText("")
            self.compile_action.setToolTip("Compila GNU LilyPond (Ctrl+M)")
            
            # Nasconde di nuovo il testo e mostra la faccia di Galileo
            if hasattr(self, 'compile_button') and self.compile_button:
                self.compile_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        # --------------------------------------

        if output:
            self.log_text.appendPlainText(output)
            
        if False and success and pdf_path:
            ed = self.get_current_editor()
            if ed and getattr(ed, 'filepath', None):
                fpath = ed.filepath
                if fpath.endswith('.ly') and not fpath.endswith('-ensemble.ly') and not fpath.endswith('-parts.ly'):
                    import os, glob, subprocess
                    dirname = os.path.dirname(fpath)
                    ens_files = glob.glob(os.path.join(dirname, "*-ensemble.ly"))
                    if ens_files:
                        ens_path = ens_files[0]
                        if os.path.abspath(ens_path) != os.path.abspath(fpath):
                            self.status_bar.showMessage("Aggiornamento ensemble in background...", 3000)
                            from .compiler import _get_lilypond_cmd
                            ly_cmd = _get_lilypond_cmd()
                            if ly_cmd:
                                try:
                                    subprocess.Popen([ly_cmd, "--silent", "-o", os.path.splitext(ens_path)[0], ens_path],
                                                     cwd=dirname, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                                except Exception as e:
                                    print(f"[AUTO-ENSEMBLE] Errore avvio: {e}")

        if success:
            self.log_text.appendPlainText("\n✅ Compilazione completata con successo!")
            self.status_bar.showMessage("Compilazione completata con successo")
            if pdf_path:
                # Fallback: se <base>.pdf non esiste (es. -parts.ly con
                # _strip_top_level_score: solo <base>-<parte>.pdf),
                # usa il primo PDF <base>-*.pdf come main.
                if not os.path.exists(pdf_path):
                    import glob as _glob
                    _stem = os.path.splitext(pdf_path)[0]
                    _cands = sorted(_glob.glob(_stem + "-*.pdf"))
                    if _cands:
                        print(f"[COMPILE] main non trovato, uso fallback: "
                              f"{os.path.basename(_cands[0])}")
                        pdf_path = _cands[0]
                # Salva la posizione PRIMA che il viewer venga svuotato
                if getattr(self, 'current_loaded_pdf', None) == pdf_path and hasattr(self.pdf_viewer, 'scroll_area'):
                    v = self.pdf_viewer.scroll_area.verticalScrollBar().value()
                    h = self.pdf_viewer.scroll_area.horizontalScrollBar().value()
                    if not hasattr(self, 'pdf_positions'): self.pdf_positions = {}
                    self.pdf_positions[pdf_path] = (v, h)
                
                # --- TRUCCO VELOCITA' PER LA COMPILAZIONE ---
                if hasattr(self.pdf_viewer, 'scroll_area'):
                    self.pdf_viewer.scroll_area.setUpdatesEnabled(False)
                    
                restore_cur = getattr(self, 'pdf_positions', {}).get(pdf_path, (0, 0))
                try:
                    v_before = self.pdf_viewer._view.verticalScrollBar().value()
                    print(f"[SCROLL-DBG] PRIMA load: v={v_before}, restore_from={restore_cur}", flush=True)
                except Exception:
                    pass
                self.current_loaded_pdf = pdf_path
                self.pdf_viewer.load_pdf(pdf_path, restore_from=restore_cur)
                self.update_pdf_ui(pdf_path)
                try:
                    from PyQt6.QtCore import QTimer
                    def _check_scroll():
                        v_after = self.pdf_viewer._view.verticalScrollBar().value()
                        max_after = self.pdf_viewer._view.verticalScrollBar().maximum()
                        print(f"[SCROLL-DBG] DOPO 500ms: v={v_after}, max={max_after}", flush=True)
                    QTimer.singleShot(500, _check_scroll)
                except Exception:
                    pass
                source = getattr(self, '_last_compiled_source', None)
                # Prima prova la cache istantaneamente; se non c'e'/e' stale
                # avvia il builder in background.
                if not self._try_load_cached_page_index(source, pdf_path):
                    self._refresh_page_index(source, pdf_path)
            if midi_path and os.path.exists(midi_path):
                self.midi_viewer.load_midi(midi_path)
                self.midi_panel.file_combo.clear()
                self.midi_panel.file_combo.addItem(os.path.basename(midi_path))
                self._sync_tempo_from_editor()
        else:
            self.log_text.appendPlainText("\n❌ Compilazione fallita. Controlla gli errori sopra.")
            self.status_bar.showMessage("Compilazione fallita")

            # --- COMPLETAMENTO BARRA PROGRESSO ---
        if hasattr(self, 'compile_progress'):
            self.compile_progress.setValue(100)
            from PyQt6.QtCore import QTimer

            def reset_progress_bar():
                self.compile_progress.hide()
                self.log_status_label.setText("")

            # Nasconde tutto dopo 1.5 secondi
            QTimer.singleShot(1500, reset_progress_bar)
        # -------------------------------------

    def _try_load_cached_page_index(self, source_path, pdf_path):
        """Legge il .pageindex.json gia' salvato accanto al master (se esiste
        e non e' stale) e popola immediatamente pdf_viewer.page_file_map.
        Istantaneo: NON compila nulla. Se la cache non c'e' o e' stale,
        ritorna False e sara' _refresh_page_index a ricostruirla."""
        import os
        import json

        if not source_path or not os.path.exists(source_path):
            return False

        # Se stiamo caricando un PDF che NON e' il pdf-libro (es. un pdf-brano
        # individuale di una scheda figlia), NON tocchiamo page_file_map:
        # la mappa del libro deve restare intatta per continuare a funzionare
        # anche mentre siamo su una scheda figlia.
        book_path = getattr(self, '_book_pdf_path', None)
        if book_path and os.path.abspath(pdf_path) != os.path.abspath(book_path):
            return False

        # Se questo file non ha \include, tutte le pagine del suo pdf
        # appartengono al file stesso: mappa banale, niente cache.
        try:
            from .page_indexer import parse_includes
            if not parse_includes(source_path):
                try:
                    import pymupdf as fitz
                    doc = fitz.open(pdf_path)
                    n = len(doc)
                    doc.close()
                except Exception:
                    n = 1
                # Mappa banale in formato v3: ogni pagina -> stesso file
                self.pdf_viewer.page_file_map = {
                    i: [(0.0, os.path.abspath(source_path))]
                    for i in range(1, max(n, 1) + 1)
                }
                return True
        except Exception:
            return False

        index_file = os.path.splitext(os.path.abspath(source_path))[0] + '.pageindex.json'
        if not os.path.exists(index_file):
            return False

        try:
            with open(index_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception:
            return False

        if data.get('version') != 3:
            return False

        cached_pages = data.get('pages', {})
        if not cached_pages:
            return False

        stale_reason = None
        try:
            import pymupdf as fitz
            doc = fitz.open(pdf_path)
            current_page_count = len(doc)
            doc.close()
        except Exception:
            current_page_count = None
        cached_page_count = 0
        try:
            cached_page_count = max(int(k) for k in cached_pages.keys())
        except Exception:
            pass
        if current_page_count is not None and cached_page_count and \
                current_page_count != cached_page_count:
            stale_reason = f"PDF {current_page_count} pagine, indice {cached_page_count}"
            self._pending_index_regen = (source_path, pdf_path)
            if getattr(self, '_idle_timer', None) is not None:
                self._idle_timer.start()

        master_dir = os.path.dirname(os.path.abspath(source_path))
        result = {}
        for k, entries in cached_pages.items():
            try:
                page_num = int(k)
                result[page_num] = [
                    (float(y), os.path.normpath(os.path.join(master_dir, rel)))
                    for y, rel in entries
                ]
            except Exception:
                continue
        if result:
            self.pdf_viewer.page_file_map = result
            if stale_reason:
                self.log_text.appendPlainText(
                    f"Indice in uso ma OBSOLETO ({stale_reason}). "
                    f"Rigenerazione automatica tra 30s di inattivita'.")
            else:
                self.log_text.appendPlainText(
                    f"Indice pagine caricato da cache: {len(result)} pagine.")
            return True
        return False

    def _refresh_page_index(self, source_path, pdf_path, force=False):
        """Aggiorna la mappa pagina->file usata dal click sul PDF quando il
        point-and-click e' spento. Se il file compilato non ha \\include
        (un pezzo singolo), la mappa e' banale e immediata: tutte le pagine
        del PDF appartengono a quel file, nessuna indicizzazione necessaria.
        Se invece ha \\include (un file "collettore" come Programma.ly), parte
        in background un'indicizzazione che ricompila solo i file nuovi o
        cambiati dall'ultima volta (vedi page_indexer.py)."""
        # Questo e' il PDF-libro: lo memorizziamo per distinguerlo dai
        # pdf-brani individuali delle schede figlie.
        self._book_pdf_path = pdf_path

        if not source_path or not os.path.exists(source_path):
            return

        includes = parse_includes(source_path)
        if not includes:
            try:
                import pymupdf as fitz
                doc = fitz.open(pdf_path)
                n = len(doc)
                doc.close()
            except Exception:
                n = 1
            self.pdf_viewer.page_file_map = {
                i: [(0.0, os.path.abspath(source_path))]
                for i in range(1, max(n, 1) + 1)
            }
            return

        if getattr(self, '_page_index_builder', None) is not None and self._page_index_builder.isRunning():
            self.log_text.appendPlainText("Indicizzazione gia' in corso, attendere...")
            return

        include_path = self.settings.value("lilypond_include_path", "")
        self._page_index_builder = PageIndexBuilder(
            source_path, include_path=include_path, force=force
        )
        self._page_index_builder.progress.connect(self.log_text.appendPlainText)
        self._page_index_builder.finished_ok.connect(self._on_page_index_ready)
        self._page_index_builder.start()

        # Stato del pulsante: indicizzazione in corso
        self._index_starting = True
        self._set_index_button_state(True)

    def _reset_fingering_flag(self):
        """Spegne il flag fingering dopo il timeout."""
        self._fingering_active = False

    def reload_fingering_timeout(self):
        """Rilegge il timeout del flag fingering dalle impostazioni."""
        if not hasattr(self, '_fingering_timer'):
            return
        to = self.settings.value("fingering_timeout_sec", 5, type=int)
        if to < 3:
            to = 3
        self._fingering_timer.setInterval(to * 1000)

    def reload_autocompile_timeout(self):
        """Rilegge l'intervallo di inattivita' per l'autocompilazione
        e la rigenerazione indice."""
        if not hasattr(self, '_idle_timer'):
            return
        to = self.settings.value("autocompile_interval_sec", 30, type=int)
        if to < 5:
            to = 5
        self._idle_timer.setInterval(to * 1000)

    def _trigger_fingering_flag(self):
        """Attiva il flag fingering e riavvia il timer di reset.
        Chiamato quando l'utente clicca un pulsante di Inserimento Veloce."""
        self._fingering_active = True
        if hasattr(self, '_fingering_timer'):
            self._fingering_timer.start()

    def _apply_autosave_settings(self):
        """Legge autosave_enabled e autosave_interval_sec dalle impostazioni
        e configura il timer di conseguenza."""
        if not hasattr(self, '_autosave_timer'):
            return
        enabled = self.settings.value("autosave_enabled", True, type=bool)
        interval_sec = self.settings.value("autosave_interval_sec", 10, type=int)
        if interval_sec < 5:
            interval_sec = 5
        self._autosave_timer.setInterval(interval_sec * 1000)
        # NON fare start() qui: il timer parte solo quando arriva una
        # modifica (vedi _update_tab_modified).
        if not enabled:
            self._autosave_timer.stop()

    def _autosave_tick(self):
        """Chiamata dal timer: salva silenziosamente i file modificati."""
        if not self.tabs.count():
            return
        # Se il MIDI sta suonando, non salvare: modifiche in corso + reload
        # del PDF per autocompilazione = barra che salta.
        if self._is_midi_playing():
            # Riprova tra 5s
            if hasattr(self, '_autosave_timer'):
                self._autosave_timer.start(5000)
            return
        saved_count = 0
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            if ed is None:
                continue
            # Salva solo se ci sono modifiche non ancora salvate
            try:
                if not ed.document().isModified():
                    continue
            except Exception:
                continue
            filepath = getattr(ed, 'filepath', None)
            if not filepath:
                # File "Senza nome": salva in /tmp (mai perso)
                tmp = self._get_unsaved_tmp_path(ed)
                if not tmp:
                    continue
                try:
                    with open(tmp, 'w', encoding='utf-8') as f:
                        f.write(ed.toPlainText())
                    # NON chiamare setModified(False): il file non e'
                    # "salvato" per l'utente, l'asterisco resta.
                    saved_count += 1
                except Exception:
                    pass
                continue
            # File con filepath reale: salva normalmente
            try:
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(ed.toPlainText())
                # Questo scatena il segnale modificationChanged che
                # rimuove l'asterisco dal titolo
                ed.document().setModified(False)
                saved_count += 1
            except Exception:
                pass
        if saved_count:
            self.status_bar.showMessage(
                f"Autosave: {saved_count} file salvato/i", 2000
            )

    def autosave_now(self):
        """Forza un autosave immediato (usato prima di chiudere)."""
        try:
            self._autosave_tick()
        except Exception:
            pass

    def _set_index_button_state(self, running):
        """Aggiorna testo/tooltip del pulsante 🔄 quando l'indicizzazione
        e' in corso (⏹) o ferma (🔄)."""
        if not hasattr(self, 'rebuild_index_action'):
            return
        if running:
            self.rebuild_index_action.setText("\u23F9")  # ⏹
            self.rebuild_index_action.setToolTip(
                "Indicizzazione in corso... Clicca per INTERROMPERE"
            )
        else:
            self.rebuild_index_action.setText("\U0001F504")  # 🔄
            self.rebuild_index_action.setToolTip("Rigenera indice pagine (1-3 min)")

    def _on_page_index_ready(self, page_map):
        self.pdf_viewer.page_file_map = page_map
        self._index_starting = False
        self._set_index_button_state(False)
        if page_map:
            self.log_text.appendPlainText(
                f"Indice pagine aggiornato: {len(page_map)} pagine mappate."
            )
            
    def play_midi(self):
        if self.midi_viewer.current_midi:
            self.midi_viewer.play_midi()
            if hasattr(self, '_midi_time_timer'):
                self._midi_time_timer.start()
        else:
            QMessageBox.information(self, "Info", "Nessun MIDI caricato. Compila prima il file GNU LilyPond.")
    
    def _on_seek_display_update(self, current_sec, total_sec):
        player = getattr(self.midi_viewer, 'player', None)
        is_playing = bool(getattr(player, 'is_playing', False))
        is_paused = bool(getattr(player, 'is_paused', False))
        if player and is_playing and not is_paused:
            return
        self.update_midi_time_display(current_sec, total_sec)

    def update_midi_time_display(self, current_sec, total_sec):
        # current_sec e total_sec possono essere float (da 30fps) o int (da time_changed)
        curr_m = int(current_sec // 60)
        curr_s = int(current_sec % 60)
        tot_m = int(total_sec // 60)
        tot_s = int(total_sec % 60)
        time_text = f"{curr_m}:{curr_s:02d} / {tot_m}:{tot_s:02d}"

        tempo_info = getattr(self.pdf_viewer, "_tempo_info", None)
        if getattr(self.pdf_viewer, "_spacetime_data", None) is None:
            if hasattr(self.pdf_viewer, "_ensure_spacetime_loaded"):
                self.pdf_viewer._ensure_spacetime_loaded()
        sp_data = getattr(self.pdf_viewer, "_spacetime_data", None)
    
        if tempo_info:
            bpm = tempo_info.get("bpm", 120.0)
            n_beats = tempo_info.get("n_beats", 4)
            beat_unit_den = tempo_info.get("beat_unit_den", 4)
            duration_per_measure = tempo_info.get("duration_per_measure", 0.0)
            if duration_per_measure > 0 and bpm > 0:
                # Calcola la misura audio (lineare di default)
                audio_measure = int(current_sec / duration_per_measure)
                sec_in_measure = current_sec - audio_measure * duration_per_measure

                # FIX Anacrusi + Battiti interni: se abbiamo i tick reali,
                # calcoliamo il battito come frazione della misura REALE.
                frac_in_measure = None
                tick_max = sp_data.get('tick_max', 0) if sp_data else 0
                if tick_max > 0 and hasattr(self.pdf_viewer, '_audio_measure_starts'):
                    starts = getattr(self.pdf_viewer, '_audio_measure_starts', [])
                    durs = getattr(self.pdf_viewer, '_audio_measure_durations', [])
                    if starts and durs and total_sec > 0:
                        current_tick = (current_sec / total_sec) * tick_max
                        for i in range(len(starts)):
                            if starts[i] <= current_tick < starts[i] + durs[i]:
                                audio_measure = i
                                frac_in_measure = (current_tick - starts[i]) / durs[i] if durs[i] > 0 else 0
                                dur_sec = (durs[i] / tick_max) * total_sec
                                sec_in_measure = frac_in_measure * dur_sec
                                break
                        if frac_in_measure is None and current_tick >= starts[-1]:
                            audio_measure = len(starts) - 1
                            frac_in_measure = 1.0
                            dur_sec = (durs[-1] / tick_max) * total_sec if tick_max > 0 else 0
                            sec_in_measure = dur_sec

                # Se c'e' la mappa dei repeat, traduci in misura visuale
                visual_measure = audio_measure
                if sp_data:
                    pm = sp_data.get("playback_map", [])
                    if pm:
                        idx = min(audio_measure, len(pm) - 1)
                        visual_measure = pm[idx]

                measure = visual_measure + 1
                # Durata di un battito: quarto * (4/beat_unit_den)
                quarter_duration = 60.0 / bpm
                beat_duration = quarter_duration * (4.0 / beat_unit_den) if beat_unit_den else quarter_duration
                if n_beats > 0:
                    if frac_in_measure is not None:
                        # FIX definitivo: battito calcolato sulla frazione
                        # REALE della misura (distribuzione uniforme)
                        raw = frac_in_measure * n_beats
                        # Fix anticipo: il battito avanza ESATTAMENTE
                        # quando raw raggiunge l'intero successivo.
                        # (prima c'era +0.5 che anticipava di 1/2 battito)
                        beat = int(raw) + 1
                        beat = max(1, min(int(n_beats), beat))
                    elif beat_duration > 0:
                        player = getattr(self.midi_viewer, 'player', None)
                        tempo_mult = getattr(player, 'tempo_multiplier', 1.0) if player else 1.0
                        if player and hasattr(player, 'get_stable_beat'):
                            beat = player.get_stable_beat(current_sec, measure, sec_in_measure, beat_duration, n_beats, tempo_mult)
                        else:
                            raw = sec_in_measure / beat_duration
                            beat = int(raw + 0.5) + 1
                            beat = max(1, min(int(n_beats), beat))
                    else:
                        beat = 1
                    time_text += f"  ·  Bat. {measure}, B. {beat}/{int(n_beats)}"
        self.midi_panel.lbl_time.setText(time_text)

    def _on_midi_time_tick(self):
        try:
            player = getattr(self.midi_viewer, 'player', None)
            if player and getattr(player, 'is_playing', False):
                # Usa il tempo ASSOLUTO dell'ultimo messaggio MIDI
                # (preciso al ms, non anticipa). Salta durante le pause,
                # ma e' il miglior compromesso senza meta-eventi LYS/LYE.
                elapsed = getattr(player, 'elapsed_time', 0.0)
                # Compensazione: ritarda la UI per allinearla all'orecchio
                elapsed = max(0.0, elapsed - 0.05)
                total = getattr(self.midi_viewer, '_total_time', 0.0)
                self.update_midi_time_display(elapsed, total)
            else:
                self._midi_time_timer.stop()
        except Exception:
            pass

    def _pause_midi(self):
        if hasattr(self.midi_viewer, 'pause_midi'):
            self.midi_viewer.pause_midi()
        player = getattr(self.midi_viewer, 'player', None)
        is_paused = bool(getattr(player, 'is_paused', False))
        if hasattr(self, '_midi_time_timer'):
            if is_paused:
                self._midi_time_timer.stop()
            else:
                self._midi_time_timer.start()

    def _stop_midi(self):
        if hasattr(self.midi_viewer, 'stop_midi'):
            self.midi_viewer.stop_midi()
        if hasattr(self, '_midi_time_timer'):
            self._midi_time_timer.stop()
        self.update_midi_time_display(0, 0)


    def _play_from_cursor(self):
        """Play dal cursore: prende la misura in cui si trova il cursore
        nell'editor GNU LilyPond attivo e fa partire il MIDI da quel punto."""
        ed = self.get_current_editor()
        if ed is None:
            return
        filepath = getattr(ed, 'filepath', None)
        if not filepath:
            QMessageBox.information(self, "Info",
                "Salva prima il file per usare il play dal cursore.")
            return
        if not self.midi_viewer.current_midi:
            QMessageBox.information(self, "Info",
                "Nessun MIDI caricato. Compila prima il file GNU LilyPond.")
            return

        pdf_path = getattr(self.pdf_viewer, 'pdf_path', None) or getattr(self.pdf_viewer, 'current_pdf', None)
        if not pdf_path:
            QMessageBox.information(self, "Info",
                "Nessun PDF compilato. Compila prima il file.")
            return
        ly_path = pdf_path.rsplit(".", 1)[0] + ".ly"
        if os.path.realpath(filepath) != os.path.realpath(ly_path):
            QMessageBox.information(self, "Info",
                "Il cursore non e' nel file master compilato.\n\n"
                f"Cursore: {filepath}\n"
                f"Master: {ly_path}")
            return

        try:
            text = ed.toPlainText()
            tc = ed.textCursor()
            cursor_pos = tc.position()
            line = tc.blockNumber() + 1
        except Exception as e:
            QMessageBox.warning(self, "Errore", f"Lettura cursore: {e}")
            return

        import re

        def _count_bars(s):
            n = 0
            in_str = False
            in_comment = False
            i = 0
            L = len(s)
            while i < L:
                if in_comment:
                    if s[i] == "\n":
                        in_comment = False
                    i += 1
                    continue
                if in_str:
                    if s[i] == "\\":
                        i += 2
                        continue
                    if s[i] == '"':
                        in_str = False
                    i += 1
                    continue
                if s[i] == "%":
                    in_comment = True
                    i += 1
                    continue
                if s[i] == '"':
                    in_str = True
                    i += 1
                    continue
                if s[i] == "|":
                    n += 1
                i += 1
            return n

        voice_pat = re.compile(r'^\s*\w+\s*=\s*\\(relative|fixed|new)\b')
        lines = text.split("\n")
        voice_start_line = None
        for i in range(line - 1, -1, -1):
            if i < len(lines) and voice_pat.search(lines[i]):
                voice_start_line = i
                break

        if voice_start_line is not None:
            voice_offset = sum(len(lines[k]) + 1 for k in range(voice_start_line))
            sub = text[voice_offset:cursor_pos]
        else:
            sub = text[:cursor_pos]
        n_bars = _count_bars(sub)
        best_measure = n_bars + 1

        mst_len = 0
        if getattr(self.pdf_viewer, '_spacetime_data', None):
            mst_len = len(self.pdf_viewer._spacetime_data.get("measure_start_ticks", []))
        if mst_len and best_measure > mst_len:
            best_measure = mst_len

        mid_total = getattr(self.midi_viewer, '_total_time', 0)
        pct = self.pdf_viewer.measure_to_seek_percent(best_measure, mid_total)
        if pct is None:
            QMessageBox.information(self, "Info",
                "Mappa tempo/misura non disponibile. Attendere il "
                "caricamento del dump spacetime e riprovare.")
            return

        player = getattr(self.midi_viewer, 'player', None)
        if player and player.isRunning():
            self.midi_viewer.stop_midi()

        self.midi_viewer.seek_midi(pct)
        self.midi_viewer.play_midi()
        if hasattr(self, '_midi_time_timer'):
            self._midi_time_timer.start()

    def save_last_file(self):
        if hasattr(self, 'log_dock') and self.log_dock.isVisible() and self.log_dock.height() > 40:
            self.settings.setValue("log_dock_height", self.log_dock.height())
        self.settings.setValue("geometry", self.saveGeometry())
        self.settings.setValue("windowState_v9", self.saveState())
        self.settings.setValue("midi_volume", self.midi_panel.vol_slider.value())
        cur_idx = self.midi_panel.combo_count_in.currentIndex()
        cur_count_in = self.midi_panel.combo_count_in.itemData(cur_idx) or 0
        self.settings.setValue("midi_count_in", int(cur_count_in))
        
        open_files = []
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            filepath = getattr(ed, 'filepath', None)
            if filepath and os.path.exists(filepath):
                open_files.append(filepath)
                
        self.settings.setValue("open_files", open_files)
        
        if self.current_file:
            self.settings.setValue("last_file", self.current_file)

        # Salva il nome della sessione attiva (per ripristinarla al riavvio)
        session_name = getattr(self, 'current_session_name', None)
        if session_name:
            self.settings.setValue("last_session_name", session_name)
        else:
            self.settings.remove("last_session_name")
            
    def add_recent_file(self, file_path):
        recent_files = self.settings.value("recent_files", [])
        if isinstance(recent_files, str):
            recent_files = [recent_files]
            
        if file_path in recent_files:
            recent_files.remove(file_path)
            
        recent_files.insert(0, file_path)
        recent_files = recent_files[:10]
        
        self.settings.setValue("recent_files", recent_files)
        self.update_recent_files_menu()

    def update_recent_files_menu(self):
        self.recent_files_menu.clear()
        recent_files = self.settings.value("recent_files", [])
        if isinstance(recent_files, str):
            recent_files = [recent_files]
            
        if not recent_files:
            empty_action = QAction("Nessun file recente", self)
            empty_action.setEnabled(False)
            self.recent_files_menu.addAction(empty_action)
            return
            
        for file_path in recent_files:
            if os.path.exists(file_path):
                action = QAction(os.path.basename(file_path), self)
                action.setToolTip(file_path)
                action.triggered.connect(lambda checked=False, path=file_path: self.open_specific_file(path))
                self.recent_files_menu.addAction(action)




    def find_text(self, find_str, backward=False):
        editor = self.tabs.currentWidget()
        if not editor or not find_str:
            return
        flags = editor.document().FindFlag.FindBackward if backward else editor.document().FindFlag(0)
        if not editor.find(find_str, flags):
            # Wrap-around
            cursor = editor.textCursor()
            if backward:
                cursor.movePosition(editor.textCursor().MoveOperation.End)
            else:
                cursor.movePosition(editor.textCursor().MoveOperation.Start)
            editor.setTextCursor(cursor)
            if not editor.find(find_str, flags):
                self.statusBar().showMessage(f"Testo non trovato: {find_str}", 2000)




    def replace_text(self, find_str, replace_str):
        editor = self.tabs.currentWidget()
        if not editor:
            return
        cursor = editor.textCursor()
        if cursor.hasSelection() and cursor.selectedText() == find_str:
            if replace_str:
                cursor.insertText(replace_str)
            else:
                cursor.removeSelectedText()
            editor.setTextCursor(cursor)
        self.find_text(find_str, False)

    def replace_all_text(self, find_str, replace_str):
        editor = self.tabs.currentWidget()
        if not editor:
            return
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        cursor.movePosition(cursor.MoveOperation.Start)
        editor.setTextCursor(cursor)
        count = 0
        while True:
            cur = editor.document().find(find_str, editor.textCursor())
            if cur.isNull():
                break
            editor.setTextCursor(cur)
            if replace_str:
                cur.insertText(replace_str)
            else:
                cur.removeSelectedText()
            editor.setTextCursor(cur)
            count += 1
        cursor.endEditBlock()
        self.statusBar().showMessage(f"Sostituite {count} occorrenze.", 3000)


    def toggle_bar_numbers(self):
        """Alterna la visibilità dei numeri di battuta (inizio/fine rigo)."""
        ed = self.get_current_editor()
        if not ed:
            return
        text = ed.toPlainText()

        # Cerca i due pattern (con eventuali spazi flessibili)
        pat1 = re.compile(r"(\\override\s+Score\.BarNumber\.break-visibility\s*=\s*)#'#\(\s*#f\s+#f\s+#t\s*\)")
        pat2 = re.compile(r"(\\override\s+Score\.BarNumber\.break-visibility\s*=\s*)#'#\(\s*#f\s+#t\s+#t\s*\)")

        m1 = pat1.search(text)
        m2 = pat2.search(text)

        if m1:
            new_text = pat1.sub(r"\g<1>#'#(#f #t #t)", text, count=1)
            msg = "Numeri di battuta: visibili a inizio e fine rigo."
        elif m2:
            new_text = pat2.sub(r"\g<1>#'#(#f #f #t)", text, count=1)
            msg = "Numeri di battuta: visibili solo a fine rigo."
        else:
            # Fallback: cerca la stringa base e forza il default
            base_pat = re.compile(r"\\override\s+Score\.BarNumber\.break-visibility\s*=\s*#[^ \n]+")
            if base_pat.search(text):
                new_text = base_pat.sub(r"\\override Score.BarNumber.break-visibility = #'#(#f #f #t)", text, count=1)
                msg = "Impostato a visibile solo a fine rigo (default)."
            else:
                self.statusBar().showMessage("Comando break-visibility non trovato.", 3000)
                return

        cur = ed.textCursor()
        cur.beginEditBlock()
        try:
            cur.select(QTextCursor.SelectionType.Document)
            cur.insertText(new_text)
        finally:
            cur.endEditBlock()
        self.statusBar().showMessage(msg, 4000)

    def _open_pdf_diff_dialog(self):
        """Apre il dialog di confronto PDF (A=PDF corrente, B=scelto utente)."""
        pdf_path = getattr(self.pdf_viewer, "current_pdf", None)
        if pdf_path and not os.path.isfile(pdf_path):
            pdf_path = None

        if self._pdf_diff_dialog is None:
            self._pdf_diff_dialog = PDFDiffDialog(pdf_path, self)
        elif pdf_path:
            try:
                self._pdf_diff_dialog._load_doc_a(pdf_path)
                self._pdf_diff_dialog._refresh_toolbar()
                self._pdf_diff_dialog._render_both()
            except Exception:
                pass

        self._pdf_diff_dialog.show()
        self._pdf_diff_dialog.raise_()
        self._pdf_diff_dialog.activateWindow()

    def _sync_tempo_from_editor(self):
        """Legge il \\tempo dall'editor attivo e aggiorna il tempo base del pannello."""
        ed = self.get_current_editor()
        if not ed:
            return
        txt = ed.toPlainText()
        m = re.search(r"\\tempo\s+(\d+)\s*=\s*(\d+)", txt)
        if m:
            self.midi_panel.set_base_tempo(int(m.group(2)), int(m.group(1)))
        else:
            self.midi_panel.set_base_tempo(60, 4)

    def _apply_tempo_to_file(self, denominator, new_tempo):
        ed = self.get_current_editor()
        if not ed:
            return
        txt = ed.toPlainText()
        # Trova il primo \tempo N = X
        m = re.search(r"(\\tempo\s+\d+\s*=\s*)(\d+)", txt)
        if m:
            start, end = m.span(2)
            # Usa il cursore per sostituire in modo che l'undo funzioni
            cursor = ed.textCursor()
            cursor.beginEditBlock()
            cursor.setPosition(start)
            cursor.setPosition(end, cursor.MoveMode.KeepAnchor)
            cursor.insertText(str(new_tempo))
            cursor.endEditBlock()
            self.status_bar.showMessage(f"Tempo aggiornato a \\tempo {denominator} = {new_tempo}", 3000)
            
            # Aggiorna il tempo base e riporta lo slider al centro (1.0x)
            if hasattr(self, 'midi_panel'):
                self.midi_panel.set_base_tempo(new_tempo, denominator)
                if hasattr(self.midi_panel, 'speed_slider'):
                    self.midi_panel.speed_slider.setValue(500)
                if hasattr(self.midi_panel, 'btn_apply_tempo'):
                    self.midi_panel.btn_apply_tempo.setVisible(False)
        else:
            self.status_bar.showMessage("Nessun comando \\tempo trovato nel file.", 3000)

    def closeEvent(self, event):
        # 1) Chiedi per ogni tab "Senza nome" con modifiche non salvate
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            if not ed:
                continue
            if self._has_unsaved_changes(ed) and self._is_unsaved_file(ed):
                self.tabs.setCurrentIndex(i)
                name = self.tabs.tabText(i).rstrip("*").strip() or "Senza nome"
                reply = QMessageBox.question(
                    self, "File non salvato",
                    f"Il file \"{name}\" non e' mai stato salvato.\n"
                    "Vuoi salvarlo prima di uscire?",
                    QMessageBox.StandardButton.Save
                    | QMessageBox.StandardButton.Discard
                    | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Save,
                )
                if reply == QMessageBox.StandardButton.Cancel:
                    event.ignore()
                    return
                if reply == QMessageBox.StandardButton.Save:
                    self.save_file_as()
                    if self._has_unsaved_changes(ed):
                        event.ignore()
                        return
        # 2) Pulisci i temp di TUTTI gli editor
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            if ed:
                self._cleanup_unsaved_tmp(ed)
        # 3) Autosave finale (per i file con filepath reale)
        try:
            self.autosave_now()
        except Exception:
            pass
        # Ferma il player MIDI e zittisce eventuali note appese prima di
        # uscire (altrimenti FluidSynth continua a suonare la nota corrente
        # anche dopo la chiusura dell'app).
        try:
            if hasattr(self, 'midi_viewer') and self.midi_viewer:
                if self.midi_viewer.player:
                    try:
                        self.midi_viewer.player.panic()
                        self.midi_viewer.player.is_playing = False
                    except Exception:
                        pass
        except Exception:
            pass
        # Salva posizioni PDF in QSettings (persistenza al riavvio)
        try:
            import json
            positions = getattr(self, 'pdf_positions', {})
            if positions:
                data = {k: list(v) for k, v in positions.items()}
                self.settings.setValue("pdf_positions_json", json.dumps(data))
                print(f"[PDF-POS] salvate {len(positions)} posizioni")
        except Exception as e:
            print(f"[PDF-POS] errore salvataggio: {e}")
        self.save_last_file()
        # Cleanup worker QThread prima di uscire (evita
        # "QThread: Destroyed while thread is still running" + crash).
        try:
            pv = getattr(self, 'pdf_viewer', None)
            if pv is not None:
                # Ferma il timer del geo-worker delayed: se scatta DOPO
                # il cleanup (o durante event.accept()), crea un
                # _geo_worker orfano -> QThread Destroyed while running
                # -> SIGABRT. Fix per il crash con rotellina veloce
                # sul combo book.
                if getattr(pv, '_geo_timer', None) is not None:
                    try:
                        pv._geo_timer.stop()
                    except Exception:
                        pass
                    try:
                        pv._geo_timer = None
                    except Exception:
                        pass
                for attr in ('_render_worker', '_geo_worker',
                             '_spacetime_worker', '_zoom_worker'):
                    w = getattr(pv, attr, None)
                    if w is not None:
                        try:
                            if hasattr(w, 'cancel'):
                                w.cancel()
                        except Exception:
                            pass
                        try:
                            if w.isRunning():
                                w.quit()
                                if not w.wait(800):
                                    # Thread bloccato (es. subprocess
                                    # dentro _SpacetimeWorker): termina
                                    # brutalmente per evitare crash.
                                    w.terminate()
                                    w.wait(500)
                        except Exception:
                            pass
                        try:
                            w.deleteLater()
                        except Exception:
                            pass
                # Azzera i riferimenti (evita che l'oggetto Python
                # venga distrutto con QThread ancora vivo).
                for attr in ('_render_worker', '_geo_worker',
                             '_spacetime_worker', '_zoom_worker'):
                    try:
                        setattr(pv, attr, None)
                    except Exception:
                        pass
        except Exception as e:
            print(f"[CLOSE] errore cleanup worker: {e}")
        event.accept()

    def _scan_pdf_books(self, source_ly_path):
        """Trova i PDF/MIDI generati dal .ly corrente.

        Gestisce tre casi:
        1. \\bookOutputName "X" -> il file e' X.pdf (nome completo,
           non un prefisso).
        2. \\bookOutputSuffix "Y" senza bookOutputName -> il file e'
           <base>-Y.pdf.
        3. Nessun book esplicito -> il file e' <base>.pdf.
        """
        import os, re
        if not source_ly_path or not os.path.isfile(source_ly_path):
            return []
        file_dir = os.path.dirname(source_ly_path)
        base = os.path.splitext(os.path.basename(source_ly_path))[0]

        book_names = []      # nomi completi (da \bookOutputName)
        suffixes = []        # suffissi (da \bookOutputSuffix senza name)
        has_book = False     # True se c'e' almeno un \book

        try:
            with open(source_ly_path, "r", encoding="utf-8") as f:
                content = f.read()
        except Exception as e:
            print(f"[BOOKS] errore lettura .ly: {e}")
            return []

        # Trova tutti i \book e per ognuno il suo bookOutputName/Suffix
        # (approssimazione: splitta sul \book)
        book_pattern = re.compile(r"\\book\s*\{")
        positions = [m.start() for m in book_pattern.finditer(content)]
        if positions:
            has_book = True
        positions.append(len(content))
        for i in range(len(positions) - 1):
            start = positions[i]
            end = positions[i + 1]
            block = content[start:end]
            # Rimuovi i commenti
            block_clean = re.sub(r"%[^\n]*", "", block)
            nm = re.search(r'\\bookOutputName\s+"([^"]+)"', block_clean)
            sf = re.search(r'\\bookOutputSuffix\s+"([^"]+)"', block_clean)
            if nm:
                book_names.append(nm.group(1))
            elif sf:
                suffixes.append(sf.group(1))
            else:
                # Book senza nome: usa base.pdf
                book_names.append(None)

        books = []
        seen = set()

        # Aggiungi SEMPRE base.pdf se esiste (partitura completa).
        # I \score top-level generano <base>.pdf, indipendentemente
        # dai \book con \bookOutputSuffix. Senza questo, i file che
        # hanno solo \book con suffix (es. SUITE_IN_BLU.ly) perdono
        # la partitura completa dal combo.
        base_pdf = os.path.join(file_dir, base + ".pdf")
        if os.path.exists(base_pdf):
            base_midi = os.path.join(file_dir, base + ".midi")
            books.append((base, base_pdf,
                          base_midi if os.path.exists(base_midi) else None))
            seen.add(base)

        # Se il file corrente e' un companion "-parts.ly", cerca anche
        # il master <base-senza-parts>.pdf e mettilo PRIMO, cosi'
        # l'utente puo' passare da partitura completa a singole parti
        # senza cambiare tab.
        if base.endswith('-parts'):
            master_base = base[:-len('-parts')]
            master_pdf = os.path.join(file_dir, master_base + ".pdf")
            if os.path.exists(master_pdf):
                master_midi = os.path.join(file_dir, master_base + ".midi")
                books.insert(0, ("Partitura completa", master_pdf,
                                 master_midi if os.path.exists(master_midi) else None))
                seen.add(master_base)

        def _add(label, pdf_name):
            if pdf_name in seen:
                return
            seen.add(pdf_name)
            pdf = os.path.join(file_dir, pdf_name + ".pdf")
            if not os.path.exists(pdf):
                return
            midi = os.path.join(file_dir, pdf_name + ".midi")
            books.append((label, pdf,
                          midi if os.path.exists(midi) else None))

        # Caso 1: bookOutputName (nome completo)
        for bn in book_names:
            if bn is None:
                _add(base, base)
            else:
                _add(bn, bn)

        # Caso 2: suffixes senza bookOutputName
        for suf in suffixes:
            stem = base + "-" + suf
            _add(stem, stem)

        # Fallback: se non abbiamo trovato nulla ma esiste base.pdf
        if not books:
            _add(base, base)

        print(f"[BOOKS] base={base!r} book_names={book_names} "
              f"suffixes={suffixes} -> {[b[0] for b in books]}")
        return books


    def _add_book_to_combo(self, label, pdf, source_ly):
        """Aggiunge un book al combo con etichetta corta + tooltip.
        Per le parti del companion (label = '<base>-parts-<Suffisso>'),
        mostra solo <Suffisso>. Per il master mostra 'Partitura completa'.
        Tooltip = label completa + nome file."""
        import os
        from PyQt6.QtCore import Qt
        display = label or os.path.basename(pdf)
        if source_ly:
            base_ly = os.path.splitext(os.path.basename(source_ly))[0]
            if display.startswith(base_ly + "-"):
                short = display[len(base_ly) + 1:]
                if short:
                    display = short
        self.pdf_file_combo.addItem(display, pdf)
        idx = self.pdf_file_combo.count() - 1
        tip = f"{label}\n{os.path.basename(pdf)}"
        self.pdf_file_combo.setItemData(
            idx, tip, Qt.ItemDataRole.ToolTipRole)

    def update_pdf_ui(self, pdf_path=None):
        """Popola il combo con tutti i book generati dal .ly corrente."""
        self.pdf_file_combo.blockSignals(True)
        self.pdf_file_combo.clear()

        # Determina il source_ly PRIMA del check "pdf_path esiste":
        # per un companion "-parts.ly" il main <base>-parts.pdf non
        # esiste (i PDF sono <base>-parts-Parte.pdf), quindi senza
        # questo il combo resterebbe vuoto finche' non si ricompila.
        ed = self.get_current_editor()
        source_ly = getattr(ed, 'filepath', None) if ed else None
        if not source_ly and pdf_path and os.path.exists(pdf_path):
            _bn = os.path.splitext(os.path.basename(pdf_path))[0]
            if "-parts-" in _bn:
                _idx = _bn.find("-parts-")
                source_ly = os.path.join(
                    os.path.dirname(pdf_path),
                    _bn[:_idx] + "-parts.ly",
                )
            else:
                source_ly = os.path.splitext(pdf_path)[0] + ".ly"
        if not source_ly:
            source_ly = getattr(self, '_last_compiled_source', None)
        self._current_book_source_ly = source_ly

        # Fallback speciale: companion "-parts.ly" -> mostra le parti
        # gia' compilate + il master (via _scan_pdf_books che ora
        # aggiunge "Partitura completa" in cima).
        if (not pdf_path or not os.path.exists(pdf_path)) and source_ly \
                and source_ly.endswith('-parts.ly'):
            books = self._scan_pdf_books(source_ly)
            if books:
                for label, pdf, midi in books:
                    self._add_book_to_combo(label, pdf, source_ly)
                self.pdf_file_combo.setEnabled(True)
                self.print_action.setEnabled(True)
                self.pdf_file_combo.blockSignals(False)
                
                _prev = getattr(self, 'current_loaded_pdf', None)
                if hasattr(self, '_last_companion_pdf'):
                    _prev = self._last_companion_pdf.get(source_ly, _prev)
                _idx_prev = self.pdf_file_combo.findData(_prev) if _prev else -1
                
                if _idx_prev >= 0:
                    self.pdf_file_combo.setCurrentIndex(_idx_prev)
                    if getattr(self, 'current_loaded_pdf', None) != _prev:
                        self._on_pdf_book_changed(_idx_prev)
                else:
                    self.pdf_file_combo.setCurrentIndex(0)
                    first_pdf = books[0][1]
                    if getattr(self, 'current_loaded_pdf', None) != first_pdf:
                        self._on_pdf_book_changed(0)
                return

        if not pdf_path or not os.path.exists(pdf_path):
            self.pdf_file_combo.addItem("Nessun PDF")
            self.pdf_file_combo.setEnabled(False)
            self.print_action.setEnabled(False)
            self.pdf_file_combo.blockSignals(False)
            return

        # pdf_path e' il main (<base>.pdf). Trova tutti i book.
        if not source_ly:
            source_ly = os.path.splitext(pdf_path)[0] + ".ly"

        books = self._scan_pdf_books(source_ly)
        if not books:
            # Fallback: mostra solo il main
            self._add_book_to_combo(
                os.path.basename(pdf_path), pdf_path, source_ly)
        else:
            for label, pdf, midi in books:
                self._add_book_to_combo(label, pdf, source_ly)
            # Il primo è sempre il main
            self.pdf_file_combo.setCurrentIndex(0)

        self.pdf_file_combo.setEnabled(True)
        self.print_action.setEnabled(True)
        self.pdf_file_combo.blockSignals(False)
        
        _prev = getattr(self, 'current_loaded_pdf', None)
        if source_ly and source_ly.endswith('-parts.ly') and hasattr(self, '_last_companion_pdf'):
            _prev = self._last_companion_pdf.get(source_ly, _prev)
        _idx_prev = self.pdf_file_combo.findData(_prev) if _prev else -1
        if _idx_prev >= 0:
            self.pdf_file_combo.setCurrentIndex(_idx_prev)
            if getattr(self, 'current_loaded_pdf', None) != _prev:
                self._on_pdf_book_changed(_idx_prev)

    def _on_pdf_book_changed(self, index):
        """L'utente ha scelto un book dal combo: ricarica PDF + MIDI."""
        import os
        if index < 0:
            return
        pdf_path = self.pdf_file_combo.currentData()
        if not pdf_path or not os.path.exists(pdf_path):
            return
        if getattr(self, '_current_book_source_ly', None) and self._current_book_source_ly.endswith('-parts.ly'):
            if not hasattr(self, '_last_companion_pdf'):
                self._last_companion_pdf = {}
            self._last_companion_pdf[self._current_book_source_ly] = pdf_path

        # Salva posizione scroll del PDF corrente
        if getattr(self, 'current_loaded_pdf', None) == pdf_path and hasattr(self.pdf_viewer, 'scroll_area'):
            v = self.pdf_viewer.scroll_area.verticalScrollBar().value()
            h = self.pdf_viewer.scroll_area.horizontalScrollBar().value()
            if not hasattr(self, 'pdf_positions'):
                self.pdf_positions = {}
            self.pdf_positions[pdf_path] = (v, h)

        self.current_loaded_pdf = pdf_path
        self.pdf_viewer.load_pdf(pdf_path)
        self.pdf_viewer.current_pdf = pdf_path

        # MIDI corrispondente (stesso suffisso)
        if not hasattr(self, 'export_pdf_action'):
            pass
        if hasattr(self, 'export_pdf_action'):
            self.export_pdf_action.setEnabled(True)

        # Trova il MIDI con stesso prefisso
        stem = os.path.splitext(pdf_path)[0]
        midi_path = stem + ".midi"
        if os.path.exists(midi_path):
            self.midi_viewer.load_midi(midi_path)
            self.midi_panel.file_combo.clear()
            self.midi_panel.file_combo.addItem(os.path.basename(midi_path))
            self._sync_tempo_from_editor()
        else:
            # Nessun MIDI per questo book: ferma e svuota
            try:
                self.midi_viewer.stop()
            except Exception:
                pass
            self.midi_panel.file_combo.clear()
            self.midi_panel.file_combo.addItem("(nessun MIDI)")
            self.midi_panel.set_playback_state("empty")

        self.status_bar.showMessage(
            f"Book: {self.pdf_file_combo.currentText()}", 2000)

    def print_pdf(self):
        if not hasattr(self, 'pdf_file_combo') or not self.current_file:
            return
            
        base_path = Path(self.current_file).with_suffix('')
        pdf_path = str(base_path.with_suffix('.pdf'))
        
        if os.path.exists(pdf_path):
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            dialog = QPrintDialog(printer, self)
            dialog.setWindowTitle(f"Stampa {os.path.basename(pdf_path)}")
            
            if dialog.exec() == QPrintDialog.DialogCode.Accepted:
                import subprocess
                try:
                    printer_name = printer.printerName()
                    copies = printer.copyCount()
                    
                    cmd = ['lp']
                    
                    if printer_name:
                        cmd.extend(['-d', printer_name])
                        
                    if copies > 1:
                        cmd.extend(['-n', str(copies)])
                        
                    if printer.printRange() == QPrinter.PrintRange.PageRange:
                        from_page = printer.fromPage()
                        to_page = printer.toPage()
                        if from_page > 0 and to_page > 0:
                            cmd.extend(['-P', f"{from_page}-{to_page}"])
                    
                    cmd.append(pdf_path)
                    
                    subprocess.Popen(cmd)
                    
                    nome_stampante_msg = printer_name if printer_name else "stampante predefinita"
                    self.status_bar.showMessage(f"Stampa avviata su {nome_stampante_msg} per: {os.path.basename(pdf_path)}")
                    
                except Exception as e:
                    QMessageBox.warning(self, "Errore", f"Comando di stampa fallito: {e}")
    def export_pdf_to(self):
        """Copia il PDF corrente in una cartella scelta dall'utente
        (USB, Documenti, ecc.)."""
        import os, shutil
        pdf_path = getattr(self.pdf_viewer, 'current_pdf', None)
        if not pdf_path or not os.path.exists(pdf_path):
            self.status_bar.showMessage(
                "Nessun PDF da esportare.", 2000)
            return

        # Default: /run/media/<user> se esiste, altrimenti Home
        user = os.environ.get("USER", "mario")
        start_dir = None
        for base in (f"/run/media/{user}", f"/media/{user}"):
            if os.path.exists(base):
                start_dir = base
                break
        if start_dir is None:
            start_dir = os.path.expanduser("~")

        # Precompila il nome del file
        default_name = os.path.basename(pdf_path)

        dlg = _ThemedFileDialog(
            self, "Esporta PDF in...", start_dir,
            "PDF (*.pdf);;Tutti i file (*.*)")
        dlg.setFileMode(QFileDialog.FileMode.AnyFile)
        dlg.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dlg.selectFile(default_name)

        if not dlg.exec():
            return
        selected = dlg.selectedFiles()
        if not selected:
            return
        dest = selected[0]
        if not dest.lower().endswith(".pdf"):
            dest += ".pdf"

        # Evita di copiare su se stesso
        try:
            if os.path.abspath(dest) == os.path.abspath(pdf_path):
                self.status_bar.showMessage(
                    "Destinazione uguale al file di origine.", 3000)
                return
        except Exception:
            pass

        try:
            shutil.copy2(pdf_path, dest)
            self.status_bar.showMessage(
                f"PDF esportato in: {dest}", 5000)
        except Exception as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "Errore esportazione",
                f"Impossibile copiare il PDF:\n{e}")


    def export_musicxml(self):
        """Esporta il file corrente in MusicXML usando lytk."""
        import os
        import shutil
        from PyQt6.QtCore import QProcess, QSettings
        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        ed = self.get_current_editor()
        if not ed:
            return

        filepath = getattr(ed, "filepath", None)
        if not filepath or not os.path.isfile(filepath):
            QMessageBox.warning(self, "Esporta MusicXML",
                                "Salva prima il file .ly.")
            return

        base = os.path.splitext(os.path.basename(filepath))[0]
        default_path = os.path.join(os.path.dirname(filepath), base + ".musicxml")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Esporta MusicXML", default_path,
            "MusicXML (*.musicxml);;Tutti i file (*)")
        if not out_path:
            return

        python_bin = self._find_lytk_python()
        if not python_bin:
            QMessageBox.critical(
                self, "lytk non trovato",
                "lytk non e' installato o non e' raggiungibile.\n\n"
                "Installa con:\n    pipx install lytk\n"
                "oppure crea un venv:\n    python3 -m venv ~/lytk-env\n"
                "    ~/lytk-env/bin/pip install lytk\n\n"
                "Poi riprova.")
            return

        script_path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                   "scripts", "lytk_export.py")
        if not os.path.isfile(script_path):
            QMessageBox.critical(self, "Errore",
                                 "Script di export non trovato: " + script_path)
            return

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.status_bar.showMessage("Esportazione MusicXML in corso...", 0)
        self._musicxml_process = proc

        def on_finished(exit_code, exit_status):
            output = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            self._musicxml_process = None
            self.status_bar.clearMessage()
            if exit_code == 0:
                QMessageBox.information(
                    self, "Esporta MusicXML",
                    "Esportazione completata:\n" + out_path + "\n\n" + output)
            else:
                QMessageBox.critical(
                    self, "Esporta MusicXML",
                    "Esportazione fallita (exit " + str(exit_code) + "):\n\n" + output)

        proc.finished.connect(on_finished)
        proc.start(python_bin, [script_path, filepath, out_path])

    def _force_progress_update(self, value, msg=None):
        """Aggiorna compile_progress e forza il repaint + processEvents."""
        if not hasattr(self, "compile_progress") or self.compile_progress is None:
            return
        from PyQt6.QtWidgets import QApplication
        self.compile_progress.setValue(value)
        self.compile_progress.repaint()
        QApplication.processEvents()
        if msg is not None and hasattr(self, "status_bar"):
            self.status_bar.showMessage(msg, 0)

    def _find_lytk_python(self):
        """Trova un interprete Python con lytk installato."""
        import os
        import shutil
        import sys
        from PyQt6.QtCore import QSettings

        qs = QSettings("LilyEditor", "LilyPondEditor")
        custom = qs.value("lytk_python_path", "", type=str)
        if custom and os.path.isfile(custom):
            return custom

        candidate = os.path.join(os.path.expanduser("~"), "lytk-env", "bin", "python")
        if os.path.isfile(candidate):
            return candidate

        lytk_which = shutil.which("lytk")
        if lytk_which:
            try:
                with open(lytk_which, "r", errors="ignore") as f:
                    first = f.readline().strip()
                if first.startswith("#!"):
                    interp = first[2:].strip().split()[0]
                    if os.path.isfile(interp):
                        return interp
            except OSError:
                pass

        try:
            import lytk  # noqa: F401
            return sys.executable
        except ImportError:
            return None


    def import_musicxml(self):
        """Importa un file MusicXML in GNU LilyPond usando musicxml2ly."""
        import os
        from PyQt6.QtCore import QProcess, QSettings
        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        musicxml_path, _ = QFileDialog.getOpenFileName(
            self, "Importa MusicXML", "",
            "MusicXML (*.musicxml *.xml);;Tutti i file (*)")
        if not musicxml_path:
            return

        base = os.path.splitext(os.path.basename(musicxml_path))[0]
        default_out = os.path.join(os.path.dirname(musicxml_path), base + ".ly")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva come .ly", default_out,
            "GNU LilyPond (*.ly);;Tutti i file (*)")
        if not out_path:
            return
        if not out_path.endswith(".ly"):
            out_path += ".ly"

        qs = QSettings("LilyEditor", "LilyPondEditor")
        lilypond_bin = qs.value("lilypond_path", "", type=str)

        import sys as _sys
        python_bin = _sys.executable

        script_path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                   "scripts", "musicxml_import.py")
        if not os.path.isfile(script_path):
            QMessageBox.critical(self, "Errore",
                                 "Script di import non trovato: " + script_path)
            return

        args = [script_path, musicxml_path, out_path]
        if lilypond_bin:
            args += ["--lilypond-bin", lilypond_bin]

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.status_bar.showMessage("Importazione MusicXML in corso...", 0)
        self._musicxml_import_process = proc

        def on_finished(exit_code, exit_status):
            output = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            self._musicxml_import_process = None
            self.status_bar.clearMessage()
            if exit_code == 0:
                self.open_specific_file(out_path)
                QMessageBox.information(
                    self, "Importa MusicXML",
                    "Importazione completata:\n" + out_path + "\n\n" + output)
            else:
                QMessageBox.critical(
                    self, "Importa MusicXML",
                    "Importazione fallita (exit " + str(exit_code) + "):\n\n" + output)

        proc.finished.connect(on_finished)
        proc.start(python_bin, args)


    def open_convert_ly_dialog(self):
        """Apre il dialog per convert-ly (mostra diff e applica)."""
        from .convert_ly_dialog import ConvertLyDialog
        ed = self.get_current_editor()
        if not ed:
            return
        fp = getattr(ed, "filepath", None)
        if fp:
            if not os.path.isfile(fp):
                QMessageBox.warning(
                    self, "File mancante",
                    "Il file della scheda corrente non esiste piu su disco.")
                return
            if self._has_unsaved_changes(ed):
                self.save_file()
                if self._has_unsaved_changes(ed):
                    QMessageBox.warning(
                        self, "Modifiche non salvate",
                        "Salva il file prima di usare convert-ly.")
                    return
        else:
            fp = self._get_unsaved_tmp_path(ed)
            if not fp:
                QMessageBox.warning(
                    self, "Attenzione",
                    "Impossibile creare il file temporaneo per convert-ly.")
                return
            try:
                with open(fp, "w", encoding="utf-8") as f:
                    f.write(ed.toPlainText())
            except Exception as e:
                QMessageBox.warning(
                    self, "Attenzione",
                    f"Impossibile scrivere nel file temporaneo: {e}")
                return
        dlg = ConvertLyDialog(self, file_path=fp)
        dlg.exec()

    def import_midi(self):
        """Importa un file MIDI in GNU LilyPond usando l'importatore nativo Python."""
        import os
        from PyQt6.QtWidgets import QFileDialog, QMessageBox
        from .midi_importer import convert_midi_to_lilypond

        midi_path, _ = QFileDialog.getOpenFileName(
            self, "Importa MIDI", "",
            "MIDI (*.mid *.midi);;Tutti i file (*)")
        if not midi_path:
            return

        base = os.path.splitext(os.path.basename(midi_path))[0]
        default_out = os.path.join(os.path.dirname(midi_path), base + ".ly")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva come .ly", default_out,
            "GNU LilyPond (*.ly);;Tutti i file (*)")
        if not out_path:
            return
        if not out_path.endswith(".ly"):
            out_path += ".ly"

        # Avviso sui limiti (solo la prima volta per sessione)
        if not getattr(self, "_midi_import_warned", False):
            QMessageBox.information(
                self, "Importa MIDI - Nota",
                "L'importazione MIDI di GalileVi usa un motore nativo in Python.\n\n"
                "Riconosce note, ritmo di base e terzine (scritte come frazioni \"*2/3\").\n"
                "Limiti noti: voci multiple appiattite su una singola, legature e dinamiche ignorate.\n\n"
                "Se il file e' complesso, esportalo in MusicXML da un editor di notazione "
                "(es. MuseScore) e usa 'Importa MusicXML...': il risultato sara' molto piu' leggibile."
            )
            self._midi_import_warned = True

        self.status_bar.showMessage("Importazione MIDI in corso...", 0)
        try:
            result = convert_midi_to_lilypond(midi_path)
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(result)
            self.status_bar.clearMessage()
            self.open_specific_file(out_path)
            QMessageBox.information(
                self, "Importa MIDI",
                "Importazione completata:\n" + out_path)
        except Exception as e:
            self.status_bar.clearMessage()
            QMessageBox.critical(
                self, "Importa MIDI",
                "Importazione fallita:\n\n" + str(e))

    def export_audio(self):
        """Esporta il file corrente in audio (OGG/MP3/WAV) via fluidsynth."""
        import os
        from PyQt6.QtCore import QProcess, QSettings
        from PyQt6.QtWidgets import QFileDialog, QMessageBox, QInputDialog

        ed = self.get_current_editor()
        if not ed:
            return

        filepath = getattr(ed, "filepath", None)
        if not filepath or not os.path.isfile(filepath):
            QMessageBox.warning(self, "Esporta Audio", "Salva prima il file .ly.")
            return

        fmt, ok = QInputDialog.getItem(
            self, "Esporta Audio",
            "Formato audio:",
            ["OGG (.ogg, consigliato)", "MP3 (.mp3)", "WAV (.wav, non compresso)"],
            0, False)
        if not ok:
            return
        fmt_key = fmt.split()[0].lower()
        ext = "." + fmt_key

        base = os.path.splitext(os.path.basename(filepath))[0]
        default_path = os.path.join(os.path.dirname(filepath), base + ext)
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva file audio", default_path,
            f"Audio (*{ext});;Tutti i file (*)")
        if not out_path:
            return
        if not out_path.lower().endswith(ext):
            out_path += ext

        qs = QSettings("LilyEditor", "LilyPondEditor")
        lilypond_bin = qs.value("lilypond_path", "", type=str)
        soundfont = qs.value("audio_soundfont_path", "", type=str)

        import sys as _sys
        python_bin = _sys.executable

        script_path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                   "scripts", "export_audio.py")
        if not os.path.isfile(script_path):
            QMessageBox.critical(self, "Errore",
                                 "Script di export audio non trovato: " + script_path)
            return

        args = [script_path, filepath, out_path]
        if lilypond_bin:
            args += ["--lilypond-bin", lilypond_bin]
        if soundfont:
            args += ["--soundfont", soundfont]
        args += ["--bitrate", "192"]

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.status_bar.showMessage("Esportazione audio in corso...", 0)
        self._audio_export_process = proc

        # Progress bar (riuso di compile_progress)
        if hasattr(self, "compile_progress"):
            self.compile_progress.setValue(0)
            self.compile_progress.setFormat("Audio: %p%")
            self.compile_progress.show()
            if hasattr(self, "log_status_label"):
                self.log_status_label.setText("Esportazione audio...")

        buffer = {"text": ""}

        def on_ready_read():
            chunk = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            buffer["text"] += chunk
            lines = buffer["text"].splitlines(keepends=True)
            if lines and not lines[-1].endswith("\n"):
                buffer["text"] = lines[-1]
                lines = lines[:-1]
            else:
                buffer["text"] = ""
            for line in lines:
                stripped = line.strip()
                print(f"[AUDIO-READY] {stripped!r}", flush=True)
                if stripped.startswith("PROGRESS:"):
                    try:
                        pct = int(stripped.split("PROGRESS:")[1].split()[0])
                        self._force_progress_update(
                            min(pct, 100),
                            msg=f"Esportazione audio: {pct}%")
                    except (ValueError, IndexError):
                        pass
                elif "==> 1/3" in stripped:
                    self._force_progress_update(10, msg="Audio: 1/3 lilypond")
                elif "==> 2/3" in stripped:
                    self._force_progress_update(15, msg="Audio: 2/3 fluidsynth")
                elif "==> 3/3" in stripped:
                    self._force_progress_update(75, msg="Audio: 3/3 ffmpeg")

        def on_finished(exit_code, exit_status):
            output = buffer["text"] + bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            self._audio_export_process = None
            self.status_bar.clearMessage()

            if hasattr(self, "compile_progress"):
                self.compile_progress.setValue(100)
                from PyQt6.QtCore import QTimer

                def _hide_audio_progress():
                    self.compile_progress.hide()
                    self.compile_progress.setFormat("%p%")
                    if hasattr(self, "log_status_label"):
                        self.log_status_label.setText("")

                QTimer.singleShot(1500, _hide_audio_progress)

            if exit_code == 0:
                QMessageBox.information(
                    self, "Esporta Audio",
                    "Esportazione completata:\n" + out_path + "\n\n" + output[-500:])
            else:
                QMessageBox.critical(
                    self, "Esporta Audio",
                    "Esportazione fallita (exit " + str(exit_code) + "):\n\n" + output[-1000:])

        proc.readyRead.connect(on_ready_read)
        proc.finished.connect(on_finished)
        proc.start(python_bin, args)


    def export_video(self):
        """Esporta il file corrente in video MP4 con barra-sequencer."""
        import os
        from PyQt6.QtCore import QProcess, QSettings
        from PyQt6.QtWidgets import QFileDialog, QMessageBox, QInputDialog

        ed = self.get_current_editor()
        if not ed:
            return

        filepath = getattr(ed, "filepath", None)
        if not filepath or not os.path.isfile(filepath):
            QMessageBox.warning(self, "Esporta Video", "Salva prima il file .ly.")
            return

        fps_str, ok = QInputDialog.getItem(
            self, "Esporta Video", "Frame per secondo (fps):",
            ["15", "20 (consigliato)", "25", "30"], 1, False)
        if not ok:
            return
        fps = int(fps_str.split()[0])

        intro_str, ok = QInputDialog.getItem(
            self, "Esporta Video",
            "Secondi di pagina intera prima dello zoom:",
            ["0 (zoom subito)", "1.5 (consigliato)", "3 (intro lunga)"], 1, False)
        if not ok:
            return
        intro = float(intro_str.split()[0])

        base = os.path.splitext(os.path.basename(filepath))[0]
        default_path = os.path.join(os.path.dirname(filepath), base + ".mp4")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Salva video", default_path, "Video MP4 (*.mp4);;Tutti i file (*)")
        if not out_path:
            return
        if not out_path.lower().endswith(".mp4"):
            out_path += ".mp4"

        qs = QSettings("LilyEditor", "LilyPondEditor")
        lilypond_bin = qs.value("lilypond_path", "", type=str)

        import sys as _sys
        python_bin = _sys.executable

        script_path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                   "scripts", "export_video.py")
        if not os.path.isfile(script_path):
            QMessageBox.critical(self, "Errore",
                                 "Script di export video non trovato: " + script_path)
            return

        args = [script_path, filepath, out_path,
                "--fps", str(fps),
                "--intro-seconds", str(intro)]

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.status_bar.showMessage("Esportazione video: avvio...", 0)
        self._video_export_process = proc
        buffer = {"text": ""}

        # Progress bar (riuso di compile_progress)
        if hasattr(self, "compile_progress"):
            self.compile_progress.setValue(0)
            self.compile_progress.setFormat("Video: %p%")
            self.compile_progress.show()
            print(f"[PROG-INIT] range={self.compile_progress.minimum()}-{self.compile_progress.maximum()}, value={self.compile_progress.value()}, visible={self.compile_progress.isVisible()}, format={self.compile_progress.format()!r}", flush=True)
            if hasattr(self, "log_status_label"):
                self.log_status_label.setText("Esportazione video...")

        import re as _re

        def on_ready_read():
            chunk = bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            buffer["text"] += chunk
            lines = buffer["text"].splitlines(keepends=True)
            if lines and not lines[-1].endswith("\n"):
                buffer["text"] = lines[-1]
                lines = lines[:-1]
            else:
                buffer["text"] = ""
            for line in lines:
                stripped = line.strip()
                print(f"[VIDEO-READY] {stripped!r}", flush=True)
                # Step fissi
                if "[1/6]" in stripped:
                    self._force_progress_update(5)
                    print(f"[PROG-SET] 5 -> value={self.compile_progress.value()}", flush=True)
                elif "[2/6]" in stripped:
                    self._force_progress_update(8)
                    print(f"[PROG-SET] 8 -> value={self.compile_progress.value()}", flush=True)
                elif "[3/6]" in stripped:
                    self._force_progress_update(12)
                    print(f"[PROG-SET] 12 -> value={self.compile_progress.value()}", flush=True)
                elif "[4/6]" in stripped:
                    self._force_progress_update(15)
                    print(f"[PROG-SET] 15 -> value={self.compile_progress.value()}", flush=True)
                elif "[6/6]" in stripped:
                    self._force_progress_update(95)
                    print(f"[PROG-SET] 95 -> value={self.compile_progress.value()}", flush=True)
                # Frame: "frame 40/200" -> 28% + (40/200)*67% = 28 + 13.4 = 41%
                m = _re.match(r"frame (\d+)/(\d+)", stripped)
                if m:
                    f_cur = int(m.group(1))
                    f_tot = int(m.group(2))
                    if f_tot > 0:
                        pct = 15 + round((f_cur / f_tot) * 75)
                        pct = min(pct, 90)
                        # Mostra il contatore nella barra: "Video: 100/1058"
                        self.compile_progress.setFormat(f"Video: {f_cur}/{f_tot}")
                        self._force_progress_update(
                            pct,
                            msg=f"Esportazione video: frame {f_cur}/{f_tot}")
                        if f_cur % 20 == 0:
                            print(f"[PROG-FRAME] pct={pct} -> value={self.compile_progress.value()}", flush=True)
                    self.status_bar.showMessage("Esportazione video: " + stripped, 0)

        def on_finished(exit_code, exit_status):
            output = buffer["text"] + bytes(proc.readAllStandardOutput()).decode("utf-8", errors="replace")
            self._video_export_process = None
            self.status_bar.clearMessage()

            if hasattr(self, "compile_progress"):
                self.compile_progress.setValue(100)
                from PyQt6.QtCore import QTimer

                def _hide_video_progress():
                    self.compile_progress.hide()
                    self.compile_progress.setFormat("%p%")
                    if hasattr(self, "log_status_label"):
                        self.log_status_label.setText("")

                QTimer.singleShot(1500, _hide_video_progress)

            if exit_code == 0:
                QMessageBox.information(
                    self, "Esporta Video",
                    "Esportazione completata:\n" + out_path + "\n\n" + output[-500:])
            else:
                QMessageBox.critical(
                    self, "Esporta Video",
                    "Esportazione fallita (exit " + str(exit_code) + "):\n\n" + output[-2000:])

        proc.readyRead.connect(on_ready_read)
        proc.finished.connect(on_finished)
        proc.start(python_bin, args)


    def imposta_percorso_inclusione(self):
        from PyQt6.QtWidgets import QFileDialog, QMessageBox
        
        # Recupera il percorso salvato in precedenza (se esiste)
        percorso_attuale = self.settings.value("lilypond_include_path", "")
        
        # Apre la finestra di dialogo per scegliere la cartella
        nuovo_percorso = QFileDialog.getExistingDirectory(
            self, 
            "Seleziona la cartella delle inclusioni (es. dove si trova gui.ly)", 
            percorso_attuale
        )
        
        # Se l'utente ha scelto una cartella (e non ha premuto Annulla), la salva
        if nuovo_percorso:
            # Validazione: avvisa se la cartella non contiene gui.ly
            import os as _os
            gui_present = _os.path.exists(_os.path.join(nuovo_percorso, "gui.ly"))
            self.settings.setValue("lilypond_include_path", nuovo_percorso)
            if gui_present:
                QMessageBox.information(
                    self,
                    "Percorso Aggiornato",
                    f"Percorso di inclusione impostato a:\n{nuovo_percorso}\n\n"
                    f"Trovato gui.ly in questa cartella. OK!"
                )
            else:
                QMessageBox.warning(
                    self,
                    "Attenzione",
                    f"Percorso di inclusione impostato a:\n{nuovo_percorso}\n\n"
                    f"ATTENZIONE: in questa cartella NON c'e' gui.ly.\n"
                    f"Se i tuoi file usano \\nbr, \\nht, \\rando (definiti in gui.ly),\n"
                    f"la compilazione fallira'.\n\n"
                    f"Seleziona la cartella che CONTIENE gui.ly (di solito ~/GalileVi)."
                )
    def esegui_convert_ly(self):
        ed = self.get_current_editor()
        if not ed: 
            return
            
        filepath = getattr(ed, 'filepath', None)
        if not filepath:
            QMessageBox.warning(self, "Attenzione", "Salva il file prima di aggiornarlo con convert-ly.")
            return

        # Salva prima le modifiche correnti
        self.save_file()
        
        import subprocess
        try:
            # Esegue convert-ly in-place sul file corrente
            risultato = subprocess.run(
                ['convert-ly', '-e', filepath], 
                stdout=subprocess.PIPE, 
                stderr=subprocess.PIPE, 
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            )
            
            if risultato.returncode == 0:
                # Ricarica il file aggiornato nell'editor
                with open(filepath, 'r', encoding='utf-8') as f:
                    content = f.read()
                ed.setPlainText(content)
                
                QMessageBox.information(
                    self, 
                    "Convert-ly", 
                    "Il file è stato aggiornato con successo alla sintassi corrente di GNU LilyPond!"
                )
                self.status_bar.showMessage("File aggiornato con convert-ly", 3000)
            else:
                QMessageBox.warning(
                    self, 
                    "Convert-ly", 
                    f"Errore durante la conversione:\n{risultato.stderr}"
                )
        except Exception as e:
            QMessageBox.critical(self, "Errore", f"Impossibile eseguire convert-ly:\n{e}")
    
    def search_text_in_all_tabs(self, word, target_file="", anchor_line=-1):
        import os
        import re
        from PyQt6.QtGui import QTextCursor


        # Pulizia totale: estrae solo lettere e numeri ignorando sporcizia invisibile del PDF
        parola_pulita = re.sub(r'[^a-zA-Z0-9]', '', word)
        if not parola_pulita: return
        
        ed = self.get_current_editor()

        # --- MOTORE IBRIDO DEFINITIVO ---
        # Se è un numero o una parola molto corta (es. "4", "A", "p") agisce SOLO a livello locale,
        # MA SOLO se non abbiamo un target_file dall'indice: se l'indice ci ha
        # detto in quale file cercare, andiamo la' e ignoriamo la ricerca locale.
        if ed and not target_file and (parola_pulita.isdigit() or len(parola_pulita) < 4):
            cursor = ed.textCursor()
            line_text = cursor.block().text()
            start_idx = -1
            match_len = len(parola_pulita)
            
            # 1. Cerca dentro le virgolette (es. \box "4", \box "A")
            for m in re.finditer(r'"([^"]+)"', line_text):
                testo_interno = re.sub(r'[^a-zA-Z0-9]', '', m.group(1))
                if parola_pulita in testo_interno or testo_interno in parola_pulita:
                    sub_idx = m.group(1).find(parola_pulita)
                    start_idx = m.start(1) + (sub_idx if sub_idx != -1 else 0)
                    if sub_idx == -1: match_len = len(m.group(1))
                    break
                    
            # 2. Cerca come Diteggiatura, Corda o Mano Destra (es. -1, \5, \da)
            if start_idx == -1:
                for m in re.finditer(r'[-_^\\"\s]([a-zA-Z]*)(' + re.escape(parola_pulita) + r')(?![0-9])', line_text):
                    start_idx = m.start(2)
                    break
                    
            # 3. Fallback: prima occorrenza assoluta nella riga
            if start_idx == -1:
                start_idx = line_text.find(parola_pulita)
                
            # Applica l'evidenziazione chirurgica
            if start_idx != -1:
                start_pos = cursor.block().position() + start_idx
                cursor.setPosition(start_pos)
                cursor.setPosition(start_pos + match_len, QTextCursor.MoveMode.KeepAnchor)
                ed.setTextCursor(cursor)
                self.status_bar.showMessage(f"Evidenziato: {parola_pulita}")
            else:
                cursor.clearSelection()
                ed.setTextCursor(cursor)
                
            return # BLOCCA SEMPRE LA RICERCA GLOBALE PER EVITARE SALTI IMPAZZITI
        # ------------------------------------------

        # Se è una parola normale (es. "Allegro", "Andante"), usa la barra di ricerca standard
        self.show_find_bar()
        self.find_bar.search_input.blockSignals(True)
        self.find_bar.search_input.setText(word)
        self.find_bar.search_input.blockSignals(False)

        # -- MOTORE DI PUNTEGGIO ASSOLUTO --
        def get_best_score_and_pos(text, search_word, anchor=-1):
            matches = [m for m in re.finditer(re.escape(search_word), text)]
            if not matches:
                matches = [m for m in re.finditer(re.escape(search_word), text, re.IGNORECASE)]
                if not matches: return -1, -1

            best_score = -1
            best_pos = -1

            for m in matches:
                line_start = text.rfind('\n', 0, m.start()) + 1
                line_end = text.find('\n', m.end())
                if line_end == -1: line_end = len(text)
                line = text[line_start:line_end].lower()

                current_score = 0
                if '=' in line: current_score += 1
                
                # Le parole chiave tipiche degli header valgono ORO (+10 punti)
                if any(k in line for k in ['title', 'subtitle', 'piece', 'composer', 'poet', 'meter', 'instrument', 'arranger']):
                    current_score += 10
                elif 'markup' in line:
                    current_score += 2
                    
                # --- INTEGRAZIONE CLAUDE: BONUS DI PROSSIMITÀ ---
                if anchor != -1:
                    line_num = text.count('\n', 0, m.start())
                    distanza = abs(line_num - anchor)
                    if distanza <= 15:  
                        current_score += 100 - (distanza * 5)  
                # ------------------------------------------------

                if current_score > best_score:
                    best_score = current_score
                    best_pos = m.start()

            return best_score, best_pos

        def highlight_in_editor(ed, search_word, pos):
            cursor = ed.textCursor()
            cursor.setPosition(pos)
            cursor.setPosition(pos + len(search_word), QTextCursor.MoveMode.KeepAnchor)
            ed.setTextCursor(cursor)
            ed.ensureCursorVisible()

        # 1. SE L'INDICE CI HA DATO UN target_file, lavoriamo SOLO su quello.
        #    Non facciamo deep search altrove: il testo cliccato appartiene
        #    per costruzione a quella pagina, quindi e' li' che va cercato.
        if target_file and os.path.exists(target_file):
            # Apri (o seleziona) la scheda del target
            self._suppress_pdf_reload = True
            try:
                target_ed = None
                for i in range(self.tabs.count()):
                    if getattr(self.tabs.widget(i), 'filepath', "") == target_file:
                        self.tabs.setCurrentIndex(i)
                        target_ed = self.tabs.widget(i)
                        break
                if target_ed is None:
                    self.open_specific_file(target_file)
                    target_ed = self.get_current_editor()
            finally:
                self._suppress_pdf_reload = False

            if target_ed is None:
                return

            content = target_ed.toPlainText()

            # Strategia A: match esatto della frase intera
            score, pos = get_best_score_and_pos(content, word, anchor_line)
            if pos != -1:
                highlight_in_editor(target_ed, word, pos)
                self.status_bar.showMessage(f"Trovato in: {os.path.basename(target_file)}")
                return

            # Strategia B: prova con le singole parole significative
            # (es. "FA#M 1) (DOM)" -> "FA#M", "(DOM)")
            import re as _re
            parole = [p for p in _re.split(r'[\s\(\)\[\],;:.!?]+', word) if len(p) >= 2]
            for parola in parole:
                score, pos = get_best_score_and_pos(content, parola, anchor_line)
                if pos != -1 and score > 0:
                    highlight_in_editor(target_ed, parola, pos)
                    self.status_bar.showMessage(f"Trovato in: {os.path.basename(target_file)} (parola: {parola})")
                    return

            # Strategia C: l'indice assegna UNA pagina a UN file, ma una
            # pagina del pdf-libro puo' contenere piu' file (es. header +
            # prime lezioni di Scale.ly). Se il target non contiene il testo,
            # cerchiamo in TUTTI i file .ly raggiungibili dal master, partendo
            # da quelli "vicini" (adiacenti nella mappa) e poi tutti gli altri.
            page_map = getattr(self.pdf_viewer, 'page_file_map', {})
            candidate_files = []
            seen = {os.path.abspath(target_file)}

            # 1) Prima i vicini nella mappa (pagina corrente +- 2)
            if isinstance(page_map, dict) and page_map:
                # Trova la pagina del target
                target_page = None
                for pg, entries in page_map.items():
                    for _y, path in entries:
                        if os.path.abspath(path) == os.path.abspath(target_file):
                            target_page = pg
                            break
                    if target_page is not None:
                        break

                if target_page is not None:
                    for delta in (0, -1, +1, -2, +2):
                        pg = target_page + delta
                        entries = page_map.get(pg, [])
                        for _y, path in entries:
                            cabs = os.path.abspath(path)
                            if cabs not in seen and os.path.exists(path):
                                seen.add(cabs)
                                candidate_files.append(path)

            # 2) Poi tutti gli altri .ly raggiungibili dal master
            try:
                from .page_indexer import _all_included_files
                master = getattr(self, '_last_compiled_source', None)
                if master and os.path.exists(master):
                    for fpath in sorted(_all_included_files(master)):
                        cabs = os.path.abspath(fpath)
                        if cabs not in seen and os.path.exists(fpath):
                            seen.add(cabs)
                            candidate_files.append(fpath)
            except Exception as e:
                pass

            for cand in candidate_files:
                if not os.path.exists(cand):
                    continue
                try:
                    with open(cand, 'r', encoding='utf-8', errors='ignore') as cf:
                        cand_content = cf.read()
                except Exception:
                    continue

                # Prova prima la frase intera
                parola_match = word
                score, pos = get_best_score_and_pos(cand_content, word, anchor_line)
                if pos == -1:
                    # Poi le singole parole
                    for parola in parole:
                        score, pos = get_best_score_and_pos(cand_content, parola, anchor_line)
                        if pos != -1 and score > 0:
                            parola_match = parola
                            break
                if pos != -1:
                    # Apri il file candidato e posiziona il cursore
                    self._suppress_pdf_reload = True
                    try:
                        cand_ed = None
                        for i in range(self.tabs.count()):
                            if getattr(self.tabs.widget(i), 'filepath', "") == cand:
                                self.tabs.setCurrentIndex(i)
                                cand_ed = self.tabs.widget(i)
                                break
                        if cand_ed is None:
                            self.open_specific_file(cand)
                            cand_ed = self.get_current_editor()
                    finally:
                        self._suppress_pdf_reload = False

                    if cand_ed is not None:
                        highlight_in_editor(cand_ed, parola_match, pos)
                        self.status_bar.showMessage(
                            f"Trovato in: {os.path.basename(cand)} (corretto dall'indice)"
                        )
                    return

            # Strategia D: l'indice dice la pagina, ma il testo cliccato
            # (es. "FA#M") NON e' nel contenuto di nessun file .ly: viene
            # generato da GNU LilyPond da qualche meccanismo esterno. Pero' il
            # NOME del file .ly spesso lo contiene (es. 032lezioneFA#M-ai.ly).
            # Cerchiamo tra i .ly raggiungibili dal master uno il cui nome
            # (senza estensione) contenga una delle parole del testo.
            import re as _re_name
            name_words = [p for p in _re_name.split(r'[\s\(\),;:.!?\[\]]+', word) if len(p) >= 3]
            # Aggiungi anche la forma "compatta" senza spazi/simboli
            compact = _re_name.sub(r'[^A-Za-z0-9#]+', '', word)
            if len(compact) >= 3:
                name_words.append(compact)

            if name_words:
                try:
                    from .page_indexer import _all_included_files
                    master = getattr(self, '_last_compiled_source', None)
                    name_candidates = []
                    if master and os.path.exists(master):
                        for fpath in sorted(_all_included_files(master)):
                            base = os.path.splitext(os.path.basename(fpath))[0]
                            base_low = base.lower()
                            for nw in name_words:
                                if nw.lower() in base_low:
                                    name_candidates.append((nw, fpath))
                                    break
                except Exception as e:
                    name_candidates = []

                if name_candidates:
                    # Ordina per "vicinanza" alla pagina corrente nella mappa
                    map_ranges = getattr(self.pdf_viewer, 'page_file_map', [])
                    def _rank(item):
                        _nw, fpath = item
                        fabs = os.path.abspath(fpath)
                        for idx, (_s, _e, p) in enumerate(map_ranges):
                            if os.path.abspath(p) == fabs:
                                return idx
                        return 9999
                    name_candidates.sort(key=_rank)

                    parola_name, best_name_file = name_candidates[0]
                    self._suppress_pdf_reload = True
                    try:
                        cand_ed = None
                        for i in range(self.tabs.count()):
                            if getattr(self.tabs.widget(i), 'filepath', "") == best_name_file:
                                self.tabs.setCurrentIndex(i)
                                cand_ed = self.tabs.widget(i)
                                break
                        if cand_ed is None:
                            self.open_specific_file(best_name_file)
                            cand_ed = self.get_current_editor()
                    finally:
                        self._suppress_pdf_reload = False

                    if cand_ed is not None:
                        self.status_bar.showMessage(
                            f"Aperto per nome file: {os.path.basename(best_name_file)}"
                        )
                    return

            # Nessun match nemmeno nel nome dei file
            self.status_bar.showMessage(
                f"Nessuna corrispondenza per '{word[:30]}' (target: {os.path.basename(target_file)})."
            )
            return

        # 2. X-RAY DEEP SEARCH (Se Point&Click è OFF e brancoliamo nel buio)
        best_global_score = -1
        best_tab_index = -1
        best_pos_in_tab = -1
        best_disk_file = None
        best_pos_in_disk = -1

        # A. Valuta tutte le schede aperte
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            if ed:
                score, pos = get_best_score_and_pos(ed.toPlainText(), word, anchor_line)
                if score > best_global_score:
                    best_global_score = score
                    best_tab_index = i
                    best_pos_in_tab = pos

        # B. Valuta tutto il resto del disco rigido in base al progetto
        if getattr(self, 'current_file', None):
            # --- LA MUSERUOLA PER IL SEGUGIO (Filtro anti-follia) ---
            parola_pulita = word.replace(" ", "").strip()
            is_safe_for_deep_search = not parola_pulita.isdigit() and len(parola_pulita) > 2
            
            if is_safe_for_deep_search:
                master_dir = os.path.dirname(self.current_file)
                self.status_bar.showMessage(f"Scansione intelligente di '{word}' su tutto il progetto...")

                for root_dir, _, files in os.walk(master_dir):
                    for file in files:
                        if file.endswith(('.ly', '.ily')):
                            full_path = os.path.join(root_dir, file)
                            
                            if any(getattr(self.tabs.widget(i), 'filepath', '') == full_path for i in range(self.tabs.count())):
                                continue

                            try:
                                with open(full_path, 'r', encoding='utf-8') as f:
                                    content = f.read()

                                score, pos = get_best_score_and_pos(content, word, anchor_line)
                                
                                # Se trova un file con un punteggio PIÙ ALTO, spodesta il re!
                                if score > best_global_score:
                                    best_global_score = score
                                    best_disk_file = full_path
                                    best_pos_in_disk = pos
                            except Exception:
                                pass
            else:
                self.status_bar.showMessage(f"Ricerca globale ignorata per '{word}' (termine numerico o troppo corto).")

        # 3. INCORONA IL VINCITORE ASSOLUTO E APRILO
        self._suppress_pdf_reload = True
        try:
            if best_disk_file:
                self.open_specific_file(best_disk_file)
                ed = self.get_current_editor()
                if ed:
                    highlight_in_editor(ed, word, best_pos_in_disk)
                    self.status_bar.showMessage(f"Trovato l'header perfetto in: {os.path.basename(best_disk_file)}")
            elif best_tab_index != -1:
                self.tabs.setCurrentIndex(best_tab_index)
                highlight_in_editor(self.tabs.widget(best_tab_index), word, best_pos_in_tab)
                self.status_bar.showMessage(f"Header trovato nella scheda: {self.tabs.tabText(best_tab_index)}")
            else:
                self.status_bar.showMessage(f"Nessuna corrispondenza trovata per '{word}'.")
        finally:
            self._suppress_pdf_reload = False
    
    # ==========================================
    # --- GESTIONE SESSIONI (SPAZI DI LAVORO) ---
    # ==========================================
    def _update_current_session(self):
        """Aggiorna la sessione attiva (current_session_name) con la lista
        di file attualmente aperti. Cosi' se l'utente chiude/aggiunge tab
        dopo aver caricato una sessione, la modifica viene ricordata.

        NON aggiorna se:
          - _is_restoring e' True (siamo in fase di caricamento sessione:
            le tab vengono chiuse e riaperte, non e' il momento di
            sovrascrivere la sessione)
          - _session_tracking_active e' False (nessuna sessione attiva)
        """
        if getattr(self, '_is_restoring', False):
            return
        if not getattr(self, '_session_tracking_active', False):
            return
        session_name = getattr(self, 'current_session_name', None)
        if not session_name:
            return
        import os
        open_files = []
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            fp = getattr(ed, 'filepath', None)
            if fp and os.path.exists(fp):
                open_files.append(fp)
        try:
            saved_sessions = self.settings.value("saved_sessions", {})
            if not isinstance(saved_sessions, dict):
                saved_sessions = {}
            if session_name not in saved_sessions:
                return  # sessione eliminata, non ricrearla
            saved_sessions[session_name] = open_files
            self.settings.setValue("saved_sessions", saved_sessions)
        except Exception:
            pass

    def clear_current_session(self):
        """Esce dalla sessione attiva (equivale a 'Nessuna sessione')."""
        self.current_session_name = None
        self.current_session_root = None
        self.settings.remove("last_session_name")
        self.update_window_title()
        self.update_sessions_menu()

    def update_sessions_menu(self):
        from PyQt6.QtGui import QAction, QActionGroup
        self.sessions_menu.clear()

        # 1. Comandi principali
        save_action = QAction("Salva sessione", self)
        save_action.setShortcut(QKeySequence("Ctrl+Alt+Shift+S"))
        save_action.triggered.connect(self.save_current_session)
        self.sessions_menu.addAction(save_action)

        new_action = QAction("Nuova sessione...", self)
        new_action.triggered.connect(self.save_session_as)
        self.sessions_menu.addAction(new_action)

        self.sessions_menu.addSeparator()

        # 2. Lista sessioni (radio buttons stile Frescobaldi)
        session_group = QActionGroup(self)
        session_group.setExclusive(True)

        # Voce "Nessuna sessione"
        no_session_action = QAction("Nessuna sessione", self)
        no_session_action.setCheckable(True)
        if not getattr(self, "current_session_name", None):
            no_session_action.setChecked(True)
        no_session_action.triggered.connect(self.clear_current_session)
        session_group.addAction(no_session_action)
        self.sessions_menu.addAction(no_session_action)

        # Sessioni salvate
        saved_sessions = self.settings.value("saved_sessions", {})
        if isinstance(saved_sessions, dict) and saved_sessions:
            current = getattr(self, "current_session_name", None)
            for session_name in sorted(saved_sessions.keys()):
                action = QAction(session_name, self)
                action.setCheckable(True)
                if session_name == current:
                    action.setChecked(True)
                action.triggered.connect(
                    lambda checked, name=session_name:
                        self.load_session(name))
                session_group.addAction(action)
                self.sessions_menu.addAction(action)
        else:
            empty = QAction("Nessuna sessione salvata", self)
            empty.setEnabled(False)
            self.sessions_menu.addAction(empty)

        self.sessions_menu.addSeparator()

        # 3. Gestione sessioni
        rename_action = QAction("Rinomina una sessione...", self)
        rename_action.triggered.connect(self.rename_session)
        self.sessions_menu.addAction(rename_action)

        root_action = QAction("Imposta cartella di lavoro...", self)
        root_action.triggered.connect(self.set_session_root)
        self.sessions_menu.addAction(root_action)

        open_root_action = QAction(
            "Apri cartella di lavoro nel file manager", self)
        open_root_action.triggered.connect(
            self.open_session_root_in_filemanager)
        self.sessions_menu.addAction(open_root_action)

        open_origin_action = QAction(
            "Apri cartella d’origine nel file manager", self)
        open_origin_action.triggered.connect(
            self.open_current_file_folder_in_filemanager)
        self.sessions_menu.addAction(open_origin_action)

        manage_action = QAction("Elimina una sessione...", self)
        manage_action.triggered.connect(self.manage_sessions)
        self.sessions_menu.addAction(manage_action)


    def _load_session_root_from_settings(self, session_name):
        """Legge la cartella di lavoro della sessione dalle QSettings.
        Ritorna None se non impostata."""
        roots = self.settings.value("session_roots", {})
        if not isinstance(roots, dict):
            return None
        path = roots.get(session_name)
        if path and os.path.isdir(path):
            return path
        return None

    def _save_session_root_to_settings(self, session_name, root_path):
        """Salva (o cancella, se None) la cartella di lavoro della sessione."""
        roots = self.settings.value("session_roots", {})
        if not isinstance(roots, dict):
            roots = {}
        if root_path:
            roots[session_name] = root_path
        else:
            roots.pop(session_name, None)
        self.settings.setValue("session_roots", roots)

    def set_session_root(self):
        """Chiede una cartella di lavoro per la sessione attiva."""
        import os
        from PyQt6.QtWidgets import QFileDialog, QMessageBox

        session_name = getattr(self, 'current_session_name', None)
        if not session_name:
            QMessageBox.information(
                self, "Cartella di lavoro",
                "Prima devi salvare o caricare una sessione.\n"
                "La cartella di lavoro e' associata a una sessione."
            )
            return

        start_dir = getattr(self, 'current_session_root', None) or ""
        if not start_dir:
            ed = self.get_current_editor()
            if ed:
                fp = getattr(ed, 'filepath', None)
                if fp and os.path.exists(fp):
                    start_dir = os.path.dirname(fp)

        new_root = QFileDialog.getExistingDirectory(
            self,
            f"Cartella di lavoro per la sessione '{session_name}'",
            start_dir
        )
        if new_root:
            self.current_session_root = new_root
            self._save_session_root_to_settings(session_name, new_root)
            self.status_bar.showMessage(
                f"Cartella di lavoro di '{session_name}': {new_root}", 4000
            )

    def open_session_root_in_filemanager(self):
        """Apre la cartella di lavoro nel file manager di sistema."""
        import subprocess
        root = getattr(self, 'current_session_root', None)
        if not root:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Cartella di lavoro",
                "Nessuna cartella di lavoro impostata per questa sessione."
            )
            return
        try:
            subprocess.Popen(['xdg-open', root])
        except Exception as e:
            print(f"[SESSION-ROOT] errore apertura: {e}")

    def open_current_file_folder_in_filemanager(self):
        import os
        import subprocess
        ed = self.get_current_editor()
        filepath = getattr(ed, "filepath", None) if ed else None
        if not filepath or not os.path.isfile(filepath):
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.information(
                self, "Cartella d’origine",
                "La scheda corrente non corrisponde a un file salvato."
            )
            return
        folder = os.path.dirname(os.path.abspath(filepath))
        try:
            subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            print("[CARTELLA-ORIGINE] errore apertura:", e)

    def _collect_open_files(self):
        """Ritorna la lista dei file attualmente aperti (solo quelli con
        un percorso valido su disco)."""
        import os
        open_files = []
        for i in range(self.tabs.count()):
            ed = self.tabs.widget(i)
            filepath = getattr(ed, 'filepath', None)
            if filepath and os.path.exists(filepath):
                open_files.append(filepath)
        return open_files

    def _save_session_with_name(self, name):
        """Salva la lista file correnti nella sessione 'name' (sovrascrive
        se esiste). Ritorna True se ha salvato."""
        from PyQt6.QtWidgets import QMessageBox
        open_files = self._collect_open_files()
        if not open_files:
            QMessageBox.warning(self, "Attenzione",
                                "Non ci sono file salvati su disco aperti in questa sessione.")
            return False

        saved_sessions = self.settings.value("saved_sessions", {})
        if not isinstance(saved_sessions, dict):
            saved_sessions = {}
        saved_sessions[name] = open_files
        self.settings.setValue("saved_sessions", saved_sessions)
        self.current_session_name = name
        self._session_tracking_active = True
        self.update_window_title()
        self.status_bar.showMessage(
            f"Sessione '{name}' salvata con {len(open_files)} documenti."
        )
        return True

    def save_current_session(self):
        """Salva la sessione. Se c'e' gia' un nome di sessione attivo,
        salva silenziosamente con quel nome. Altrimenti chiede il nome."""
        from PyQt6.QtWidgets import QInputDialog

        # Caso 1: sessione attiva -> salva direttamente
        current = getattr(self, 'current_session_name', None)
        if current:
            self._save_session_with_name(current)
            return

        # Caso 2: nessuna sessione -> chiedi nome (come "Salva come")
        self.save_session_as()

    def save_session_as(self):
        """Chiede un nome e salva la sessione con quel nome (sovrascrive
        se esiste)."""
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        name, ok = QInputDialog.getText(
            self, "Salva Sessione come...",
            "Nome per questa sessione (es. 'Concerto Bach'):"
        )
        if not ok or not name.strip():
            return
        name = name.strip()

        # Se esiste gia', chiedi conferma
        saved_sessions = self.settings.value("saved_sessions", {})
        if isinstance(saved_sessions, dict) and name in saved_sessions:
            reply = QMessageBox.question(
                self, "Sovrascrivere?",
                f"Esiste gia' una sessione chiamata '{name}'.\nSovrascrivere?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        self._save_session_with_name(name)

    def load_session(self, session_name):
        import os
        from PyQt6.QtWidgets import QMessageBox
        
        saved_sessions = self.settings.value("saved_sessions", {})
        if not isinstance(saved_sessions, dict):
            return
            
        if session_name in saved_sessions:
            files_to_open = saved_sessions[session_name]
            
            # --- FIX PyQt6: Se c'è un solo file, lo forza a tornare una lista ---
            if isinstance(files_to_open, str):
                files_to_open = [files_to_open]
            elif not isinstance(files_to_open, (list, tuple)):
                files_to_open = []
            # ------------------------------------------------------------------
            
            # --- INIZIO TRANSIZIONE PROTETTA ---
            # Caricare una sessione implica SEMPRE: chiudi tutte le tab
            # attuali e apri solo i file di questa sessione.
            self._is_restoring = True
            self.tabs.blockSignals(True)

            while self.tabs.count() > 0:
                self.close_tab(0)

            for file_path in files_to_open:
                if os.path.exists(file_path):
                    already_open = any(getattr(self.tabs.widget(i), 'filepath', '') == file_path for i in range(self.tabs.count()))
                    if not already_open:
                        self.open_specific_file(file_path)
                        self.add_recent_file(file_path) # Aggiorna la memoria dei recenti
            
            # --- FINE TRANSIZIONE PROTETTA ---
            self.tabs.blockSignals(False)
            self._is_restoring = False
            
            # --- IL FIX CRUCIALE: Forza il salvataggio della lista documenti in memoria! ---
            self.save_last_file()
            # -------------------------------------------------------------------------------
            
            if self.tabs.count() > 0:
                self.on_tab_changed(self.tabs.currentIndex())
            
            self.current_session_name = session_name
            # Carica la cartella di lavoro della sessione (se impostata)
            self.current_session_root = self._load_session_root_from_settings(session_name)
            # Da ora traccia le modifiche alle tab e aggiorna la sessione
            self._session_tracking_active = True
            self.update_window_title()
            if self.current_session_root:
                self.status_bar.showMessage(
                    f"Sessione '{session_name}' caricata (cartella: {os.path.basename(self.current_session_root)}).",
                    4000
                )
            else:
                self.status_bar.showMessage(f"Sessione '{session_name}' caricata.")

    def rename_session(self):
        """Rinomina una sessione esistente."""
        import os
        from PyQt6.QtWidgets import QInputDialog, QMessageBox

        saved_sessions = self.settings.value("saved_sessions", {})
        if not isinstance(saved_sessions, dict) or not saved_sessions:
            QMessageBox.information(self, "Rinomina Sessione",
                                    "Nessuna sessione salvata da rinominare.")
            return

        items = list(saved_sessions.keys())
        old_name, ok = QInputDialog.getItem(
            self, "Rinomina Sessione",
            "Seleziona la sessione da rinominare:",
            items, 0, False
        )
        if not ok or not old_name:
            return

        new_name, ok = QInputDialog.getText(
            self, "Rinomina Sessione",
            f"Nuovo nome per '{old_name}':",
            text=old_name
        )
        if not ok or not new_name.strip():
            return

        new_name = new_name.strip()
        if new_name == old_name:
            return
        if new_name in saved_sessions:
            QMessageBox.warning(self, "Rinomina Sessione",
                                f"Esiste gia' una sessione con nome '{new_name}'.\n"
                                f"Scegli un nome diverso.")
            return

        # Rinomina: copia la sessione sotto il nuovo nome, cancella la vecchia
        saved_sessions[new_name] = saved_sessions.pop(old_name)
        self.settings.setValue("saved_sessions", saved_sessions)

        # Copia anche la cartella di lavoro, se presente
        old_root = self._load_session_root_from_settings(old_name)
        if old_root:
            self._save_session_root_to_settings(new_name, old_root)
            self._save_session_root_to_settings(old_name, None)

        # Se la sessione rinominata era quella attiva, aggiorna il riferimento
        if getattr(self, 'current_session_name', None) == old_name:
            self.current_session_name = new_name
            self.update_window_title()

        self.status_bar.showMessage(
            f"Sessione rinominata: '{old_name}' -> '{new_name}'", 4000
        )

    def manage_sessions(self):
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        saved_sessions = self.settings.value("saved_sessions", {})
        if not isinstance(saved_sessions, dict) or not saved_sessions:
            return
            
        items = list(saved_sessions.keys())
        item, ok = QInputDialog.getItem(self, "Elimina Sessione", "Seleziona la sessione da eliminare:", items, 0, False)
        
        if ok and item:
            del saved_sessions[item]
            self.settings.setValue("saved_sessions", saved_sessions)
            # Cancella anche la cartella di lavoro associata (se presente)
            self._save_session_root_to_settings(item, None)
            # Se era la sessione attiva, resetta lo stato
            if getattr(self, 'current_session_name', None) == item:
                self.current_session_name = None
                self.current_session_root = None
                self._session_tracking_active = False
                self.update_window_title()
            self.status_bar.showMessage(f"Sessione '{item}' eliminata.")
    

    def update_window_title(self):
        app_name = "GalileVi - GNU LilyPond Editor"
        # Controlla se c'è una sessione attiva
        session_name = getattr(self, 'current_session_name', None)
        prefix = f"{session_name}: " if session_name else ""
        
        if self.tabs.count() == 0:
            self.setWindowTitle(f"{prefix}{app_name} - Nessun documento")
        elif self.current_file:
            self.setWindowTitle(f"{prefix}{self.current_file} - {app_name}")
        else:
            self.setWindowTitle(f"{prefix}Nuovo file - {app_name}")
    # ==========================================
    # --- MENU AIUTO E INFORMAZIONI ---
    # ==========================================
    def open_lilypond_docs(self):
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        # Apre direttamente la pagina dei manuali italiani di GNU LilyPond nel browser predefinito
        QDesktopServices.openUrl(QUrl("https://lilypond.org/manuals.it.html"))

    def extract_parts(self):
        """Estrae le parti strumentali/vocali in file .ly separati."""
        ed = self.get_current_editor()
        if not ed:
            return
        from .extract_parts import extract_parts_dialog
        extract_parts_dialog(self, ed, self.status_bar)

    def _test_crash_python(self):
        """Test: solleva un'eccezione Python non gestita."""
        raise RuntimeError(
            "Test crash Python intenzionale (per verificare il crash log)")

    def _test_crash_segv(self):
        """Test: provoca un segmentation fault C-level."""
        import ctypes
        from PyQt6.QtWidgets import QMessageBox
        reply = QMessageBox.warning(
            self, "Test crash SIGSEGV",
            "Questa azione termina GalileVi senza salvare.\n"
            "Continuare?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        ctypes.string_at(0)

    def split_parts(self):
        """Scompone il master in common.ly + parti + ensemble.ly."""
        ed = self.get_current_editor()
        if not ed:
            return
        from .split_parts import split_parts_dialog
        split_parts_dialog(self, ed, self.status_bar)

    def show_shortcuts_dialog(self):
        from PyQt6.QtWidgets import (
            QDialogButtonBox, QHeaderView, QTableWidget, QTableWidgetItem,
        )
        righe = {}
        for azione in self.findChildren(QAction):
            sequenza = azione.shortcut().toString(
                QKeySequence.SequenceFormat.NativeText)
            if not sequenza:
                continue
            nome = azione.text().replace("&", "").strip()
            if not nome:
                nome = azione.toolTip().strip()
            if not nome:
                continue
            righe[(sequenza, nome)] = (sequenza, nome)
        for scorciatoia in self.findChildren(QShortcut):
            sequenza = scorciatoia.key().toString(
                QKeySequence.SequenceFormat.NativeText)
            if not sequenza:
                continue
            nome = scorciatoia.objectName().strip() or "Comando da tastiera"
            righe.setdefault((sequenza, nome), (sequenza, nome))
        dati = sorted(righe.values(), key=lambda r: (r[1].lower(), r[0]))
        dialogo = QDialog(self)
        dialogo.setWindowTitle("Comandi da tastiera")
        dialogo.resize(620, 560)
        layout = QVBoxLayout(dialogo)
        cerca = QLineEdit(dialogo)
        cerca.setPlaceholderText("Cerca comando o scorciatoia...")
        cerca.setClearButtonEnabled(True)
        layout.addWidget(cerca)
        tabella = QTableWidget(len(dati), 2, dialogo)
        tabella.setHorizontalHeaderLabels(["Comando", "Scorciatoia"])
        tabella.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        tabella.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        tabella.verticalHeader().setVisible(False)
        tabella.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch)
        tabella.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.ResizeToContents)
        for i, (sequenza, nome) in enumerate(dati):
            tabella.setItem(i, 0, QTableWidgetItem(nome))
            tabella.setItem(i, 1, QTableWidgetItem(sequenza))
        layout.addWidget(tabella)
        def filtra(testo):
            testo = testo.strip().lower()
            for i in range(tabella.rowCount()):
                comando = tabella.item(i, 0).text().lower()
                sequenza = tabella.item(i, 1).text().lower()
                tabella.setRowHidden(
                    i, bool(testo) and testo not in comando and testo not in sequenza)
        cerca.textChanged.connect(filtra)
        pulsanti = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Close, parent=dialogo)
        pulsanti.rejected.connect(dialogo.reject)
        layout.addWidget(pulsanti)
        cerca.setFocus()
        from .i18n import translate_widget
        translate_widget(dialogo)
        dialogo.exec()

    def show_manuale_dialog(self):
        """Apre il manuale utente in una finestra dedicata."""
        try:
            from .dialogs.manuale import ManualeDialog
        except ImportError as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(self, "Manuale",
                                f"Modulo manuale non disponibile: {e}")
            return
        from .i18n import ui_language, translate_widget
        dlg = ManualeDialog(self, lingua='en' if ui_language() != 'it' else 'it')
        translate_widget(dlg)
        dlg.exec()

    def show_fingering_settings_dialog(self):
        from PyQt6.QtWidgets import QDialog, QFormLayout, QDoubleSpinBox, QCheckBox, QComboBox, QHBoxLayout, QPushButton, QMessageBox
        import re
        vals = {
            "left_size": self.settings.value("fingering_left_size", -3.0, type=float),
            "right_size": self.settings.value("fingering_right_size", -5.0, type=float),
            "string_size": self.settings.value("fingering_string_size", -4.0, type=float),
            "left_bold": self.settings.value("fingering_left_bold", False, type=bool),
            "right_bold": self.settings.value("fingering_right_bold", False, type=bool),
            "left_italic": self.settings.value("fingering_left_italic", False, type=bool),
            "right_italic": self.settings.value("fingering_right_italic", True, type=bool),
            "padding": self.settings.value("fingering_padding", 0.6, type=float),
            "x_offset": self.settings.value("fingering_x_offset", 0.0, type=float),
            "font": self.settings.value("fingering_font", "Predefinito", type=str),
        }
        dialog = QDialog(self)
        dialog.setWindowTitle("Personalizza diteggiatura")
        form = QFormLayout(dialog)
        spins = {}
        for key, label, lo, hi, step in [
            ("left_size", "Dimensione dita mano sinistra", -8, 2, 0.5),
            ("right_size", "Dimensione dita mano destra", -8, 2, 0.5),
            ("string_size", "Dimensione numeri di corda", -8, 2, 0.5),
            ("padding", "Distanza dalla nota (padding)", 0, 3, 0.1),
            ("x_offset", "Spostamento orizzontale dita SX", -3, 3, 0.1),
        ]:
            spin = QDoubleSpinBox()
            spin.setRange(lo, hi)
            spin.setSingleStep(step)
            spin.setDecimals(1)
            spin.setValue(vals[key])
            spins[key] = spin
            form.addRow(label, spin)
        left_bold = QCheckBox("Dita mano sinistra in neretto")
        left_bold.setChecked(vals["left_bold"])
        form.addRow(left_bold)
        right_bold = QCheckBox("Dita mano destra in neretto")
        right_bold.setChecked(vals["right_bold"])
        form.addRow(right_bold)
        left_italic = QCheckBox("Dita mano sinistra in corsivo")
        left_italic.setChecked(vals["left_italic"])
        form.addRow(left_italic)
        right_italic = QCheckBox("Dita mano destra in corsivo")
        right_italic.setChecked(vals["right_italic"])
        form.addRow(right_italic)
        font_combo = QComboBox()
        font_combo.addItems(["Predefinito", "Serif", "Sans", "Monospace"])
        font_combo.setCurrentText(vals["font"])
        form.addRow("Font", font_combo)
        buttons = QHBoxLayout()
        save_btn = QPushButton("Salva come predefinite")
        apply_btn = QPushButton("Applica al documento")
        cancel_btn = QPushButton("Annulla")
        buttons.addWidget(save_btn)
        buttons.addWidget(apply_btn)
        buttons.addWidget(cancel_btn)
        form.addRow(buttons)
        from .i18n import translate_widget
        translate_widget(dialog)
        def collect():
            return {
                "left_size": spins["left_size"].value(),
                "right_size": spins["right_size"].value(),
                "string_size": spins["string_size"].value(),
                "left_bold": left_bold.isChecked(),
                "right_bold": right_bold.isChecked(),
                "left_italic": left_italic.isChecked(),
                "right_italic": right_italic.isChecked(),
                "padding": spins["padding"].value(),
                "x_offset": spins["x_offset"].value(),
                "font": font_combo.currentText(),
            }
        def save_defaults():
            data = collect()
            for key, value in data.items():
                self.settings.setValue("fingering_" + key, value)
            self.status_bar.showMessage("Impostazioni diteggiatura salvate come predefinite", 4000)
            dialog.accept()
        def apply_document():
            data = collect()
            for key, value in data.items():
                self.settings.setValue("fingering_" + key, value)
            ed = self.get_current_editor()
            if not ed:
                QMessageBox.warning(dialog, "Nessun documento", "Apri o crea prima un documento.")
                return
            font_line = ""
            if data["font"] != "Predefinito":
                font_line = "      \\override Fingering.font-name = #\"" + data["font"].lower() + "\"\n"
                font_line += "      \\override StrokeFinger.font-name = #\"" + data["font"].lower() + "\"\n"
            block = (
                "% GalileVi diteggiatura inizio\n"
                "  \\context {\n    \\Staff\n"
                f"      \\override Fingering.font-size = #{data['left_size']:.1f}\n"
                f"      \\override Fingering.font-series = #'" + ("bold" if data["left_bold"] else "normal") + "\n"
                f"      \\override Fingering.font-shape = #'" + ("italic" if data["left_italic"] else "upright") + "\n"
                f"      \\override StrokeFinger.font-size = #{data['right_size']:.1f}\n"
                f"      \\override StrokeFinger.font-series = #'" + ("bold" if data["right_bold"] else "normal") + "\n"
                f"      \\override StrokeFinger.font-shape = #'" + ("italic" if data["right_italic"] else "upright") + "\n"
                f"      \\override StringNumber.font-size = #{data['string_size']:.1f}\n"
                f"      \\override Fingering.padding = #{data['padding']:.1f}\n"
                f"      \\override StrokeFinger.padding = #{data['padding']:.1f}\n"
                f"      \\override Fingering.X-offset = #{data['x_offset']:.1f}\n"
                + font_line +
                "  }\n"
                "% GalileVi diteggiatura fine\n"
            )
            text = ed.toPlainText()
            pattern = r"% GalileVi diteggiatura inizio.*?% GalileVi diteggiatura fine\n?"
            text = re.sub(pattern, "", text, flags=re.S)
            text = re.sub(r"(?m)^(%\s*\\layout\s*\{\n)\s*\}\n", r"\1", text)
            conflict = re.compile(r"^(\s*)(\\override\s+(?:Fingering|StrokeFinger|StringNumber)\.(?:font-size|font-series|font-name|padding|staff-padding|X-offset|extra-offset|bound-details\.down\.padding)\b.*)$", re.M)
            text, disabled = conflict.subn(lambda m: m.group(1) + "% GalileVi disattivato: " + m.group(2), text)
            layout_lines = [ln for ln in text.splitlines(True) if ln.lstrip().startswith("\\layout")]
            if layout_lines:
                out = []
                for ln in text.splitlines(True):
                    if ln.lstrip().startswith("\\layout") and "{" in ln and "}" in ln.split("{", 1)[1]:
                        head, tail = ln.rsplit("}", 1)
                        out.append(head.rstrip() + "\n" + block + "}" + tail)
                    else:
                        out.append(ln)
                        if ln.lstrip().startswith("\\layout") and "{" in ln:
                            out.append(block)
                new_text = "".join(out)
            else:
                lines = text.splitlines(True)
                insert_at = 0
                for i, line in enumerate(lines):
                    if "\\include" in line and "gui.ly" in line:
                        insert_at = i + 1
                        break
                    if line.startswith("\\version") or line.startswith("\\language"):
                        insert_at = i + 1
                lines.insert(insert_at, "\n\\layout {\n" + block + "}\n")
                new_text = "".join(lines)
            cursor = ed.textCursor()
            pos = cursor.position()
            cursor.beginEditBlock()
            cursor.select(cursor.SelectionType.Document)
            cursor.insertText(new_text)
            cursor.endEditBlock()
            cursor.setPosition(min(pos, len(new_text)))
            ed.setTextCursor(cursor)
            self.status_bar.showMessage("Diteggiatura applicata al documento: ricompila per vedere l'effetto", 5000)
            dialog.accept()
        save_btn.clicked.connect(save_defaults)
        apply_btn.clicked.connect(apply_document)
        cancel_btn.clicked.connect(dialog.reject)
        dialog.exec()

    def _open_external_url(self, url):
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        QDesktopServices.openUrl(QUrl(url))

    def show_about_dialog(self):
        import os
        from PyQt6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QTabWidget, QWidget
        from PyQt6.QtGui import QPixmap, QFont, QIcon
        from PyQt6.QtCore import Qt

        dialog = QDialog(self)
        dialog.setWindowTitle("A proposito di GalileVi")
        
        # --- CALCOLO PERCORSO ASSOLUTO DELL'ICONA ---
        # Dato che questo file è in /lilyeditor, torniamo indietro di una cartella per trovare l'immagine
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        icon_path = os.path.join(base_dir, "galilevi_icon.png")
        
        dialog.setWindowIcon(QIcon(icon_path))
        dialog.resize(440, 540) 

        layout = QVBoxLayout(dialog)

        # Creazione del contenitore a schede
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # ==========================================
        # --- SCHEDA 1: INFORMAZIONI ---
        # ==========================================
        tab_info = QWidget()
        info_layout = QVBoxLayout(tab_info)
        info_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Icona centrata (ORA USA IL PERCORSO ASSOLUTO)
        icon_label = QLabel()
        pixmap = QPixmap(icon_path)
        if not pixmap.isNull():
            pixmap = pixmap.scaled(110, 110, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
            icon_label.setPixmap(pixmap)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(icon_label)
        info_layout.addSpacing(10)

        # Titolo
        title_label = QLabel("GalileVi")
        title_font = QFont()
        title_font.setPointSize(22)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(title_label)

        # Versione (letta da lilyeditor.__init__.__version__)
        try:
            from lilyeditor import __version__ as _app_version
        except Exception:
            try:
                from . import __version__ as _app_version
            except Exception:
                _app_version = "?"
        version_label = QLabel(f"Versione {_app_version}")
        version_font = QFont()
        version_font.setPointSize(11)
        version_font.setBold(True)
        version_label.setFont(version_font)
        version_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(version_label)
        info_layout.addSpacing(15)

        # Descrizione
        desc_label = QLabel("Editor musicale avanzato per GNU LilyPond,\nprogettato con particolare attenzione alla chitarra classica,\nma perfettamente utilizzabile per tutti gli strumenti e gli ensemble.")
        desc_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(desc_label)
        info_layout.addSpacing(15)

        # Autore e Licenza
        author_label = QLabel("Copyright (c) 2026 di Mario Moles")
        author_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(author_label)

        license_label = QLabel('<a href="https://www.gnu.org/licenses/gpl-3.0.html" style="color: #4da6ff;">Rilasciato con licenza GNU GPL.</a>')
        license_label.setOpenExternalLinks(True)
        license_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(license_label)
        info_layout.addSpacing(15)

        credits_label = QLabel("Ringraziamenti per il supporto allo sviluppo:\nDeepSeek, Gemini e Muse")
        credits_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(credits_label)
        info_layout.addSpacing(12)
        support_label = QLabel('<a href="https://ko-fi.com/galilevi" style="color: #4da6ff;">☕ Sostieni GalileVi su Ko-fi</a> · <a href="https://github.com/sponsors/oiram73" style="color: #4da6ff;">GitHub Sponsors</a>')
        support_label.setOpenExternalLinks(True)
        support_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info_layout.addWidget(support_label)

        tabs.addTab(tab_info, "Informazioni")

        # ==========================================
        # --- SCHEDA 2: CARATTERISTICHE ---
        # ==========================================
        tab_features = QWidget()
        feat_layout = QVBoxLayout(tab_features)
        testo_feat = (
            "<p><b>Funzioni esclusive:</b></p>"
            "<ul>"
            "<li><b>Point & Click bidirezionale</b> (testo ↔ PDF)</li>"
            "<li>Visualizzatore PDF fluido (motore grafico QGraphicsView)</li>"
            "<li>Player MIDI integrato con barra-sequencer visiva</li>"
            "<li><b>Trasposizione intelligente</b> (gestisce \\relative e multi-voce)</li>"
            "<li><b>Estrazione parti</b> e scomposizione in file multi-part</li>"
            "<li>Editor avanzato: folding, auto-indent, syntax highlighting</li>"
            "<li>Quick Insert per diteggiature, corde e barré</li>"
            "<li><b>Sposta dito</b> direttamente dal PDF</li>"
            "<li>Spostamento e copia di note tra voci dal PDF, con ottave corrette</li>"
            "<li>Diff delle modifiche esterne e aggiornamento convert-ly assistito</li>"
            "<li>Gestione intelligente delle sessioni e multi-book PDF</li>"
            "</ul>"
            "<br><p><i>Sviluppato in Python con PyQt6, PyMuPDF, python-ly e GNU LilyPond.</i></p>"
        )
        feat_label = QLabel(testo_feat)
        feat_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        feat_label.setWordWrap(True)
        feat_layout.addWidget(feat_label)
        tabs.addTab(tab_features, "Caratteristiche")

        # ==========================================
        # --- PULSANTE OK CENTRATO ---
        # ==========================================
        btn_layout = QHBoxLayout()
        ok_btn = QPushButton("✓ OK")
        ok_btn.setFixedWidth(100)
        ok_btn.clicked.connect(dialog.accept)
        btn_layout.addStretch()
        btn_layout.addWidget(ok_btn)
        btn_layout.addStretch()

        layout.addLayout(btn_layout)

        dialog.exec()
    
    # ==========================================
    # --- FINESTRA IMPOSTAZIONI ---
    # ==========================================
    def _apply_editor_theme_to_all(self):
        """Ricarica il tema su tutti gli editor aperti."""
        try:
            for i in range(self.tabs.count()):
                ed = self.tabs.widget(i)
                if ed and hasattr(ed, 'reload_theme'):
                    ed.reload_theme()
        except Exception as e:
            print(f"Errore reload tema: {e}")

    def _save_current_theme_dialog(self, combo):
        """Salva il tema corrente (con override) in un file utente."""
        from PyQt6.QtWidgets import QInputDialog, QMessageBox
        from .theme import save_user_theme, get_editor_theme, get_ui_theme

        cur = combo.currentText()
        nome, ok = QInputDialog.getText(
            self, "Salva tema come...",
            "Nome del nuovo tema:",
            text=f"{cur} (personalizzato)")
        if not ok or not nome.strip():
            return

        # Colleziona i colori correnti (tema + override QSettings)
        editor_colors = get_editor_theme(cur)
        for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
            v = self.settings.value(f"editor_color_{k}", "", type=str)
            if v:
                editor_colors[k] = v
        ui_colors = get_ui_theme(cur)
        for k in list(ui_colors.keys()):
            v = self.settings.value(f"ui_color_{k}", "", type=str)
            if v:
                ui_colors[k] = v

        if save_user_theme(nome.strip(), {"editor": editor_colors, "ui": ui_colors}):
            if nome.strip() not in [combo.itemText(i) for i in range(combo.count())]:
                combo.addItem(nome.strip())
            combo.setCurrentText(nome.strip())
            self.settings.setValue("editor_theme", nome.strip())
            self.apply_app_theme(nome.strip())
            QMessageBox.information(
                self, "Tema salvato",
                f"Il tema '{nome.strip()}' è stato salvato in:\n"
                f"~/.config/LilyEditor/themes/")
        else:
            QMessageBox.warning(self, "Errore", "Impossibile salvare il tema.")

    def _delete_current_theme(self, combo):
        """Elimina un tema utente (non i default)."""
        from PyQt6.QtWidgets import QMessageBox
        from .theme import delete_user_theme, THEMES

        cur = combo.currentText()
        if cur in THEMES:
            QMessageBox.warning(self, "Impossibile eliminare",
                                "I temi predefiniti non possono essere eliminati.")
            return
        r = QMessageBox.question(
            self, "Elimina tema",
            f"Sei sicuro di voler eliminare il tema '{cur}'?")
        if r != QMessageBox.StandardButton.Yes:
            return
        if delete_user_theme(cur):
            idx = combo.findText(cur)
            if idx >= 0:
                combo.removeItem(idx)
            combo.setCurrentText("Scuro")
            self.settings.setValue("editor_theme", "Scuro")
            self.apply_app_theme("Scuro")
        else:
            QMessageBox.warning(self, "Errore", "Impossibile eliminare il tema.")

    def _export_theme_dialog(self, combo):
        """Esporta il tema corrente in un file .json scelto dall'utente."""
        from PyQt6.QtWidgets import QFileDialog, QMessageBox
        from .theme import get_editor_theme, get_ui_theme
        import json

        cur = combo.currentText()
        editor_colors = get_editor_theme(cur)
        for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
            v = self.settings.value(f"editor_color_{k}", "", type=str)
            if v:
                editor_colors[k] = v
        ui_colors = get_ui_theme(cur)
        for k in list(ui_colors.keys()):
            v = self.settings.value(f"ui_color_{k}", "", type=str)
            if v:
                ui_colors[k] = v

        path, _ = QFileDialog.getSaveFileName(
            self, "Esporta tema",
            f"{cur}.json", "JSON (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(
                json.dumps({"editor": editor_colors, "ui": ui_colors},
                           indent=2, ensure_ascii=False),
                encoding="utf-8")
            QMessageBox.information(self, "Esportato", f"Tema esportato in:\n{path}")
        except Exception as e:
            QMessageBox.warning(self, "Errore", f"Impossibile esportare:\n{e}")

    def _import_theme_dialog(self, combo):
        """Importa un tema da file .json nella cartella utente."""
        from PyQt6.QtWidgets import QFileDialog, QMessageBox, QInputDialog
        from .theme import save_user_theme
        import json

        path, _ = QFileDialog.getOpenFileName(
            self, "Importa tema", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if "editor" not in data:
                QMessageBox.warning(self, "Errore", "File non valido: manca 'editor'.")
                return
        except Exception as e:
            QMessageBox.warning(self, "Errore", f"Impossibile leggere:\n{e}")
            return

        nome = Path(path).stem
        ok, _ = QInputDialog.getText(
            self, "Importa tema", "Nome del tema:", text=nome)
        if not ok or not nome.strip():
            return
        if save_user_theme(nome.strip(), data):
            if nome.strip() not in [combo.itemText(i) for i in range(combo.count())]:
                combo.addItem(nome.strip())
            combo.setCurrentText(nome.strip())
            self.settings.setValue("editor_theme", nome.strip())
            self.apply_app_theme(nome.strip())
            QMessageBox.information(self, "Importato", f"Tema '{nome.strip()}' importato.")
        else:
            QMessageBox.warning(self, "Errore", "Impossibile salvare il tema importato.")

    def open_ui_color_editor_dialog(self):
        """Apre il dialog per personalizzare i colori dell'interfaccia."""
        from .theme import get_ui_theme
        cur = self.settings.value("editor_theme", "Scuro", type=str)
        base = get_ui_theme(cur)
        current = dict(base)
        for k in list(base.keys()):
            v = self.settings.value(f"ui_color_{k}", "", type=str)
            if v:
                current[k] = v
        dlg = UIColorDialog(self, current, base)
        if dlg.exec():
            new_colors = dlg.get_colors()
            for k, v in new_colors.items():
                if v != base.get(k):
                    self.settings.setValue(f"ui_color_{k}", v)
                else:
                    self.settings.remove(f"ui_color_{k}")
            self.apply_app_theme(cur)
            self.status_bar.showMessage("Colori interfaccia aggiornati.", 3000)

    def open_color_editor_dialog(self):
        """Dialog per personalizzare i singoli colori dell'editor."""
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout,
                                     QLabel, QPushButton, QColorDialog, QFrame,
                                     QComboBox)
        from PyQt6.QtGui import QColor
        from .theme import get_theme, list_themes

        dlg = QDialog(self)
        dlg.setWindowTitle("Personalizza colori editor")
        dlg.resize(460, 620)
        layout = QVBoxLayout(dlg)

        # Determina i colori di partenza
        theme_name = self.settings.value("editor_theme", "Scuro", type=str)
        if theme_name not in list_themes():
            theme_name = "Scuro"
        colors = get_theme(theme_name)
        # Applica eventuali override
        for k in list(colors.keys()):
            v = self.settings.value(f"editor_color_{k}", "", type=str)
            if v:
                colors[k] = v

        # Definizione dei campi da mostrare
        fields = [
            ("bg",       "Sfondo editor"),
            ("fg",       "Testo normale"),
            ("sel_bg",   "Sfondo selezione"),
            ("sel_fg",   "Testo selezione"),
            ("cmd",      "Comandi \\xxx"),
            ("str",      "Stringhe \"xxx\""),
            ("comment",  "Commenti % ..."),
            ("note",     "Note (c d e f g)"),
        ]

        color_buttons = {}

        def _make_button(key, label):
            h = QHBoxLayout()
            h.addWidget(QLabel(label), 1)
            btn = QPushButton(colors.get(key, "#000000"))
            btn.setMinimumWidth(120)
            def _apply_style(b, c):
                b.setStyleSheet(
                    f"background-color: {c}; color: "
                    + ("#000" if QColor(c).lightness() > 128 else "#fff")
                    + "; border: 1px solid #555; padding: 4px;"
                )
            _apply_style(btn, colors.get(key, "#000000"))
            def _on_click():
                c = QColorDialog.getColor(QColor(colors[key]), dlg,
                                          f"Scegli colore per: {label}")
                if c.isValid():
                    colors[key] = c.name()
                    btn.setText(c.name())
                    _apply_style(btn, c.name())
                    # modifica manuale: il preset attivo non e' piu' valido
                    try:
                        self.settings.setValue(
                            "editor_color_active_preset", "")
                        # aggiorna la combo se e' gia' costruita
                        if '_clear_preset_combo_active' in dir():
                            pass
                    except Exception:
                        pass
            btn.clicked.connect(_on_click)
            color_buttons[key] = btn
            h.addWidget(btn)
            layout.addLayout(h)

        for key, label in fields:
            _make_button(key, label)

        # ----- Helper: aggiorna graficamente i bottoni colori -----
        def _refresh_color_buttons():
            for key, _lbl in fields:
                c = colors[key]
                b = color_buttons[key]
                b.setText(c)
                b.setStyleSheet(
                    f"background-color: {c}; color: "
                    + ("#000" if QColor(c).lightness() > 128 else "#fff")
                    + "; border: 1px solid #555; padding: 4px;"
                )

        # ================= PRESET =================
        PRESET_KEY = "editor_color_presets"

        def _load_presets():
            import json as _json
            raw = self.settings.value(PRESET_KEY, "", type=str)
            if not raw:
                return {}
            try:
                return _json.loads(raw)
            except Exception:
                return {}

        def _save_presets(d):
            import json as _json
            self.settings.setValue(PRESET_KEY, _json.dumps(d))

        layout.addSpacing(10)
        h_preset = QHBoxLayout()
        h_preset.addWidget(QLabel("Preset:"))
        preset_combo = QComboBox()
        preset_combo.setMinimumWidth(140)
        h_preset.addWidget(preset_combo, 1)

        btn_preset_overwrite = QPushButton("Salva")
        btn_preset_overwrite.setToolTip(
            "Sovrascrive il preset selezionato con i colori correnti.")
        btn_preset_save = QPushButton("Salva come...")
        btn_preset_save.setToolTip(
            "Salva i colori correnti come NUOVO preset con nome.")
        btn_preset_del = QPushButton("Elimina")
        btn_preset_del.setToolTip("Elimina il preset selezionato.")
        h_preset.addWidget(btn_preset_overwrite)
        h_preset.addWidget(btn_preset_save)
        h_preset.addWidget(btn_preset_del)
        layout.addLayout(h_preset)

        def _refresh_preset_combo():
            presets = _load_presets()
            preset_combo.blockSignals(True)
            preset_combo.clear()
            preset_combo.addItem("\u2014 (nessuno)", "")
            for name in sorted(presets.keys()):
                preset_combo.addItem(name, name)
            preset_combo.blockSignals(False)

        ACTIVE_KEY = "editor_color_active_preset"

        def _set_active_preset(name):
            self.settings.setValue(ACTIVE_KEY, name or "")

        def _get_active_preset():
            return self.settings.value(ACTIVE_KEY, "", type=str) or ""

        def _apply_preset(name):
            if not name:
                _set_active_preset("")
                return
            presets = _load_presets()
            if name not in presets:
                return
            data = presets[name]
            for key, _lbl in fields:
                if key in data and isinstance(data[key], str):
                    colors[key] = data[key]
            _refresh_color_buttons()
            _set_active_preset(name)
            self.status_bar.showMessage(
                f"Preset '{name}' applicato.", 2500)

        def _save_preset_as():
            from PyQt6.QtWidgets import QInputDialog
            name, ok = QInputDialog.getText(
                dlg, "Salva preset",
                "Nome del preset (sovrascrive se esiste):")
            if not ok:
                return
            name = (name or "").strip()
            if not name:
                return
            presets = _load_presets()
            presets[name] = {k: colors[k] for k, _ in fields}
            _save_presets(presets)
            _set_active_preset(name)
            _refresh_preset_combo()
            for i in range(preset_combo.count()):
                if preset_combo.itemData(i) == name:
                    preset_combo.setCurrentIndex(i)
                    break
            self.status_bar.showMessage(
                f"Preset '{name}' salvato.", 3000)

        def _delete_preset():
            name = preset_combo.currentData()
            if not name:
                return
            from PyQt6.QtWidgets import QMessageBox
            r = QMessageBox.question(
                dlg, "Elimina preset",
                f"Eliminare il preset '{name}'?")
            if r != QMessageBox.StandardButton.Yes:
                return
            presets = _load_presets()
            presets.pop(name, None)
            _save_presets(presets)
            if _get_active_preset() == name:
                _set_active_preset("")
            _refresh_preset_combo()
            self.status_bar.showMessage(
                f"Preset '{name}' eliminato.", 3000)

        def _overwrite_preset():
            name = preset_combo.currentData()
            if not name:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(
                    dlg, "Salva preset",
                    "Nessun preset selezionato.\n"
                    "Usa 'Salva come...' per crearne uno nuovo.")
                return
            presets = _load_presets()
            presets[name] = {k: colors[k] for k, _ in fields}
            _save_presets(presets)
            _set_active_preset(name)
            self.status_bar.showMessage(
                f"Preset '{name}' sovrascritto.", 3000)

        preset_combo.currentIndexChanged.connect(
            lambda _i: _apply_preset(preset_combo.currentData()))
        btn_preset_overwrite.clicked.connect(_overwrite_preset)
        btn_preset_save.clicked.connect(_save_preset_as)
        btn_preset_del.clicked.connect(_delete_preset)
        _refresh_preset_combo()
        # Seleziona il preset attivo (se esiste ancora)
        _active = _get_active_preset()
        if _active:
            for i in range(preset_combo.count()):
                if preset_combo.itemData(i) == _active:
                    preset_combo.blockSignals(True)
                    preset_combo.setCurrentIndex(i)
                    preset_combo.blockSignals(False)
                    break

        # ============ ESPORTA / IMPORTA FILE ============
        layout.addSpacing(6)
        h_file = QHBoxLayout()
        h_file.addWidget(QLabel("File colori:"))
        h_file.addStretch()
        btn_export = QPushButton("Esporta...")
        btn_export.setToolTip("Salva i colori correnti in un file .json.")
        btn_import = QPushButton("Importa...")
        btn_import.setToolTip("Carica i colori da un file .json.")
        h_file.addWidget(btn_export)
        h_file.addWidget(btn_import)
        layout.addLayout(h_file)

        def _export_colors():
            from PyQt6.QtWidgets import QFileDialog, QMessageBox
            import json as _json
            path, _ = QFileDialog.getSaveFileName(
                dlg, "Esporta colori editor",
                "colori_editor.json",
                "JSON (*.json);;Tutti i file (*.*)")
            if not path:
                return
            if not path.lower().endswith(".json"):
                path += ".json"
            data = {
                "version": 1,
                "theme": theme_name,
                "colors": {k: colors[k] for k, _ in fields},
            }
            try:
                with open(path, "w", encoding="utf-8") as f:
                    _json.dump(data, f, indent=2, ensure_ascii=False)
                self.status_bar.showMessage(
                    f"Colori esportati in {path}", 4000)
            except Exception as e:
                QMessageBox.critical(dlg, "Errore esportazione",
                                     f"Impossibile salvare: {e}")

        def _import_colors():
            from PyQt6.QtWidgets import QFileDialog, QMessageBox
            import json as _json
            path, _ = QFileDialog.getOpenFileName(
                dlg, "Importa colori editor", "",
                "JSON (*.json);;Tutti i file (*.*)")
            if not path:
                return
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = _json.load(f)
            except Exception as e:
                QMessageBox.critical(dlg, "Errore importazione",
                                     f"Impossibile leggere: {e}")
                return
            loaded = data.get("colors", {}) if isinstance(data, dict) else {}
            applied = 0
            for key, _lbl in fields:
                if key in loaded and isinstance(loaded[key], str):
                    colors[key] = loaded[key]
                    applied += 1
            _refresh_color_buttons()
            self.settings.setValue("editor_color_active_preset", "")
            try:
                preset_combo.setCurrentIndex(0)
            except Exception:
                pass
            self.status_bar.showMessage(
                f"Importati {applied} colori da {path}", 4000)

        btn_export.clicked.connect(_export_colors)
        btn_import.clicked.connect(_import_colors)

        # Bottoni azione
        layout.addSpacing(10)
        h_actions = QHBoxLayout()
        btn_reset = QPushButton("Ripristina tema")
        def _reset():
            base = get_theme(theme_name)
            for k in fields:
                key = k[0]
                colors[key] = base[key]
                b = color_buttons[key]
                b.setText(base[key])
                b.setStyleSheet(
                    f"background-color: {base[key]}; color: "
                    + ("#000" if QColor(base[key]).lightness() > 128 else "#fff")
                    + "; border: 1px solid #555; padding: 4px;"
                )
        btn_reset.clicked.connect(_reset)
        h_actions.addWidget(btn_reset)

        btn_clear = QPushButton("Azzera personalizzazioni")
        btn_clear.setToolTip(
            "Rimuove tutti i colori personalizzati e torna al tema selezionato."
        )
        def _clear_overrides():
            # Cancella tutti gli override dalle QSettings
            for k in ("bg", "fg", "sel_bg", "sel_fg",
                      "cmd", "str", "comment", "note"):
                self.settings.remove(f"editor_color_{k}")
            # Ricarica i colori del tema base nel dialog
            base = get_theme(theme_name)
            for key, _lbl in fields:
                colors[key] = base[key]
                b = color_buttons[key]
                b.setText(base[key])
                b.setStyleSheet(
                    f"background-color: {base[key]}; color: "
                    + ("#000" if QColor(base[key]).lightness() > 128 else "#fff")
                    + "; border: 1px solid #555; padding: 4px;"
                )
            self.settings.setValue("editor_color_active_preset", "")
            try:
                preset_combo.setCurrentIndex(0)
            except Exception:
                pass
            self._apply_editor_theme_to_all()
        btn_clear.clicked.connect(_clear_overrides)
        h_actions.addWidget(btn_clear)

        h_actions.addStretch()

        btn_apply = QPushButton("Applica")
        btn_apply.setToolTip(
            "Salva i colori correnti e li applica all'editor, "
            "senza chiudere questa finestra.")
        def _apply_now():
            for key, _ in fields:
                self.settings.setValue(f"editor_color_{key}", colors[key])
            self._apply_editor_theme_to_all()
            self.status_bar.showMessage("Colori applicati.", 2500)
        btn_apply.clicked.connect(_apply_now)
        h_actions.addWidget(btn_apply)

        btn_ok = QPushButton("OK")
        btn_cancel = QPushButton("Annulla")
        btn_ok.clicked.connect(dlg.accept)
        btn_cancel.clicked.connect(dlg.reject)
        h_actions.addWidget(btn_ok)
        h_actions.addWidget(btn_cancel)
        layout.addLayout(h_actions)

        if dlg.exec():
            for key, _ in fields:
                self.settings.setValue(f"editor_color_{key}", colors[key])
            self._apply_editor_theme_to_all()
            self.status_bar.showMessage("Colori editor aggiornati.", 3000)

    def _refresh_bartoggle_tooltips(self):
        """Aggiorna tooltip barra-sequencer in base a point&click."""
        try:
            _checked = False
            _a = getattr(self, 'bar_sequencer_action', None)
            if _a is not None:
                _checked = _a.isChecked()
            _tt = self._bartoggle_tooltip(_checked)
            for _attr in ('bar_sequencer_action', 'bar_sequencer_tb_action'):
                _act = getattr(self, _attr, None)
                if _act is not None:
                    _act.setToolTip(_tt)
        except Exception:
            pass

    def _find_or_open_editor_for_file(self, file_path):
        """Trova editor per file, o None se non aperto."""
        import os as _os
        file_name = _os.path.basename(file_path)
        for i in range(self.tabs.count()):
            _ed = self.tabs.widget(i)
            if (getattr(_ed, "filepath", None) == file_path
                    or self.tabs.tabText(i).replace("*", "") == file_name):
                return _ed
        return None

    def _find_note_token_at(self, block_text, rel):
        """Trova token (accordo o nota) vicino a rel.
        Ritorna (start, end, is_chord) o None."""
        n = len(block_text)
        if n == 0:
            return None
        rel = max(0, min(rel, n - 1))
        def _is_ws(c):
            return c in " \t\n\r|{}"
        def _try_at(pos):
            if pos < 0 or pos >= n:
                return None
            lt = pos
            while lt >= 0 and not _is_ws(block_text[lt]):
                if block_text[lt] == "<":
                    break
                lt -= 1
            if lt >= 0 and block_text[lt] == "<":
                depth = 0
                gt = -1
                for k in range(lt, n):
                    c = block_text[k]
                    if c == "<":
                        depth += 1
                    elif c == ">":
                        depth -= 1
                        if depth == 0:
                            gt = k
                            break
                if gt >= 0:
                    return (lt, gt + 1, True)
            s = pos
            while s > 0 and not _is_ws(block_text[s-1]) and block_text[s-1] not in "<>":
                s -= 1
            e = pos
            while e < n and not _is_ws(block_text[e]) and block_text[e] not in "<>":
                e += 1
            token = block_text[s:e]
            if token and token[0] in "abcdefg":
                return (s, e, False)
            return None
        for d in range(0, 30):
            offsets = (0,) if d == 0 else (0, +d, -d)
            for offset in offsets:
                pos = rel + offset
                if pos < 0 or pos >= n:
                    continue
                r = _try_at(pos)
                if r:
                    return r
        return None

    def _find_token_at_line_col(self, ed, line, col):
        """Cerca token note/chord a (line, col). Fallback su righe +/-1..3
        se la riga data non ha token (link point&click stale).
        Ritorna (block, block_text, ts, te, is_chord, rel_col) o None."""
        doc = ed.document()
        for _delta in (0, +1, -1, +2, -2, +3, -3):
            _blk_nr = max(0, line - 1 + _delta)
            block = doc.findBlockByNumber(_blk_nr)
            if not block.isValid():
                continue
            block_text = block.text()
            rel = max(0, col - 1)
            info = self._find_note_token_at(block_text, rel)
            if not info:
                continue
            ts, te, is_chord = info
            rel_col = rel - ts
            return (block, block_text, ts, te, is_chord, rel_col)
        return None

    @staticmethod
    def _split_chord_pitches(inner):
        """Split per spazi rispettando parentesi e tweak extra-offset."""
        raw = []
        buf = ""
        depth = 0
        for c in inner:
            if c == "(":
                depth += 1
                buf += c
            elif c == ")":
                if depth > 0:
                    depth -= 1
                buf += c
            elif c == " " and depth == 0:
                if buf:
                    raw.append(buf)
                    buf = ""
            else:
                buf += c
        if buf:
            raw.append(buf)
        parts = []
        for tok in raw:
            if parts and (tok.startswith(chr(35))
                          or parts[-1].endswith("\\tweak")
                          or parts[-1].endswith("\\parenthesize")):
                parts[-1] = parts[-1] + " " + tok
            else:
                parts.append(tok)
        return parts
    def _move_fingering_in_element(self, el, delta_x, delta_y):
        """Aggiorna tweak extra-offset su un pitch element.
        Ritorna nuovo element o None se non c'e' diteggiatura."""
        def _fmt(v):
            if abs(v - round(v)) < 1e-9:
                return str(int(round(v)))
            return f"{v:.1f}"
        # 1) Rimuovi tweak extra-offset esistente (se c'e')
        m_tw = re.search(
            r"-\\tweak\s+#'extra-offset\s+#'\(\s*(-?[\d.]+)\s*\.\s*(-?[\d.]+)\s*\)",
            el)
        if m_tw:
            old_dx = float(m_tw.group(1))
            old_dy = float(m_tw.group(2))
            el_clean = el[:m_tw.start()] + el[m_tw.end():]
        else:
            old_dx, old_dy = 0.0, 0.0
            el_clean = el
        # 2) Trova il dito in el_clean (senza tweak, niente falsi -0.1)
        m_fg = re.search(r"-(?:[0-5]|\\d[maip]n?)", el_clean)
        if not m_fg:
            return None
        # 3) Nuovo tweak cumulativo
        new_dx = old_dx + delta_x
        new_dy = old_dy + delta_y
        new_tw = f"-\\tweak #'extra-offset #'({_fmt(new_dx)} . {_fmt(new_dy)})"
        # 4) Reinserisci tweak prima del dito
        return el_clean[:m_fg.start()] + new_tw + el_clean[m_fg.start():]

    def _has_fingering_at_pdf_hit(self, file_path, line, col):
        """True se il pitch specifico al link PDF ha una diteggiatura."""
        try:
            ed = self._find_or_open_editor_for_file(file_path)
            if ed is None:
                return False
            info = self._find_token_at_line_col(ed, line, col)
            if not info:
                return False
            _blk, block_text, ts, te, is_chord, rel_col = info
            token = block_text[ts:te]
            def _has_fg(s):
                s2 = re.sub(r"-\\tweak\s+#'extra-offset\s+#'\([^)]+\)", "", s)
                return bool(re.search(r"-(?:[0-5]|\\d[maip]n?)", s2))
            if is_chord:
                mm = re.match(r"^<([^>]+)>(.*)$", token)
                if not mm:
                    return False
                inner = mm.group(1)
                rel_in = max(0, rel_col - 1)
                parts = self._split_chord_pitches(inner)
                pos = 0
                target = None
                for p in parts:
                    if pos <= rel_in < pos + len(p):
                        target = p
                        break
                    pos += len(p) + 1
                if target is None:
                    return False
                return _has_fg(target)
            return _has_fg(token)
        except Exception as _e:
            return False

    def _move_fingering_at_pdf_hit(self, file_path, line, col, direction):
        """Sposta dito al link PDF sommando delta 0.1 sul pitch cliccato."""
        DELTA = 0.5
        dirs = {"up": (0, +DELTA), "down": (0, -DELTA),
                "right": (+DELTA, 0), "left": (-DELTA, 0)}
        if direction not in dirs:
            return
        dx, dy = dirs[direction]
        try:
            ed = self._find_or_open_editor_for_file(file_path)
            if ed is None:
                return
            info = self._find_token_at_line_col(ed, line, col)
            if not info:
                return
            _blk, block_text, ts, te, is_chord, rel_col = info
            token = block_text[ts:te]
            block_start = _blk.position()
            if is_chord:
                mm = re.match(r"^<([^>]+)>(.*)$", token)
                if not mm:
                    return
                inner = mm.group(1)
                suffix = mm.group(2)
                parts = self._split_chord_pitches(inner)
                rel_in = max(0, rel_col - 1)
                pos = 0
                target_idx = None
                for i, p in enumerate(parts):
                    if pos <= rel_in < pos + len(p):
                        target_idx = i
                        break
                    pos += len(p) + 1
                if target_idx is None:
                    return
                new_el = self._move_fingering_in_element(parts[target_idx], dx, dy)
                if new_el is None:
                    return
                parts[target_idx] = new_el
                new_token = f"<{' '.join(parts)}>{suffix}"
            else:
                new_token = self._move_fingering_in_element(token, dx, dy)
                if new_token is None:
                    return
            edit_cursor = QTextCursor(_blk)
            edit_cursor.setPosition(block_start + ts)
            edit_cursor.setPosition(block_start + te, QTextCursor.MoveMode.KeepAnchor)
            edit_cursor.beginEditBlock()
            edit_cursor.insertText(new_token)
            edit_cursor.endEditBlock()
            ed.setTextCursor(edit_cursor)
            ed.setFocus()
            self._trigger_autocompile_after_move()
        except Exception:
            pass

    def _bartoggle_tooltip(self, enabled):
        """Tooltip del pulsante toolbar in base allo stato."""
        try:
            _pc = self.pdf_viewer.has_point_and_click_links()
        except Exception:
            _pc = None
        if _pc is False:
            if enabled:
                return ("📊 Barra-sequencer ATTIVA\n"
                        "Clicca (o Ctrl+B) per disattivare.\n"
                        "⚠ PDF senza link point&click: la barra restera ferma.\n"
                        "Cambia \\pointAndClickOff in \\pointAndClickOn e ricompila.")
            return ("📊 Barra-sequencer non disponibile\n"
                    "PDF senza link point&click (pointAndClickOff?)\n"
                    "Cambia \\pointAndClickOff in \\pointAndClickOn e ricompila.")
        if enabled:
            return ("📊 Barra-sequencer ATTIVA\n"
                    "Clicca (o Ctrl+B) per disattivare.")
        else:
            return ("📊 Barra-sequencer DISATTIVATA\n"
                    "Clicca (o Ctrl+B) per riattivare.")

    def _apply_bartoggle_toolbar_style(self):
        """Applica lo stile CSS al pulsante toolbar della barra-sequencer.
        Chiamato dopo l'aggiunta alla toolbar perche' il QToolButton
        viene creato da Qt al momento dell'addAction."""
        try:
            from PyQt6.QtWidgets import QToolButton
            # Cerca il QToolButton corrispondente all'azione
            tb = getattr(self, 'toolbar', None)
            if tb is None:
                # Fallback: cerca tra i QToolButton della finestra
                for btn in self.findChildren(QToolButton):
                    if btn.defaultAction() is self.bar_sequencer_tb_action:
                        btn.setObjectName("bar_sequencer_btn")
                        btn.setStyleSheet("""
                            QToolButton#bar_sequencer_btn:checked {
                                background-color: #2d6cb5;
                                border: 1px solid #4a90d9;
                                color: #ffffff;
                            }
                            QToolButton#bar_sequencer_btn:!checked {
                                background-color: #3c3c3c;
                                border: 1px solid #555555;
                                color: #888888;
                            }
                            QToolButton#bar_sequencer_btn:hover {
                                border: 1px solid #888888;
                            }
                        """)
                        break
        except Exception as e:
            print(f"Stile bar-toggle: {e}")

    def _toggle_pdf_loupe(self):
        """Attiva/disattiva la lente d'ingrandimento sul PDF."""
        if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
            self.pdf_viewer.toggle_loupe()

    def _on_bar_sequencer_toggled(self, checked):
        try:
            self._ensure_pc_warning_wired()
        except Exception:
            pass
        try:
            if checked and self.pdf_viewer.has_point_and_click_links() is False:
                from PyQt6.QtWidgets import QToolTip
                from PyQt6.QtGui import QCursor
                QToolTip.showText(QCursor.pos(),
                    ("📊 Barra-sequencer non disponibile\nPDF senza link point&click (pointAndClickOff?)\nCambia \\pointAndClickOff in \\pointAndClickOn e ricompila."),
                    self)
                for _attr in ("bar_sequencer_action", "bar_sequencer_tb_action"):
                    _act = getattr(self, _attr, None)
                    if _act is not None:
                        _act.blockSignals(True)
                        _act.setChecked(False)
                        _act.blockSignals(False)
                        try:
                            _act.setToolTip(self._bartoggle_tooltip(False))
                        except Exception:
                            pass
                return
        except Exception:
            pass
        """Handler per il toggle barra-sequencer (toolbar + menu).
        Sincronizza i due QAction e aggiorna il PDFViewer."""
        # Sincronizza l'altro pulsante (evita loop)
        if hasattr(self, 'bar_sequencer_action'):
            if self.bar_sequencer_action.isChecked() != checked:
                self.bar_sequencer_action.blockSignals(True)
                self.bar_sequencer_action.setChecked(checked)
                self.bar_sequencer_action.blockSignals(False)
        if hasattr(self, 'bar_sequencer_tb_action'):
            if self.bar_sequencer_tb_action.isChecked() != checked:
                self.bar_sequencer_tb_action.blockSignals(True)
                self.bar_sequencer_tb_action.setChecked(checked)
                self.bar_sequencer_tb_action.blockSignals(False)
            # Aggiorna tooltip
            self.bar_sequencer_tb_action.setToolTip(
                self._bartoggle_tooltip(checked))
        # Aggiorna anche il tooltip del menu
        if hasattr(self, 'bar_sequencer_action'):
            self.bar_sequencer_action.setToolTip(
                self._bartoggle_tooltip(checked))
        # Applica al PDFViewer
        if hasattr(self, 'pdf_viewer') and hasattr(
                self.pdf_viewer, 'set_bar_sequencer_enabled'):
            self.pdf_viewer.set_bar_sequencer_enabled(checked)
            self.settings.setValue("bar_sequencer_enabled", checked)
        # Status bar feedback
        if hasattr(self, 'status_bar'):
            msg = ("Barra-sequencer attivata" if checked
                   else "Barra-sequencer disattivata")
            self.status_bar.showMessage(msg, 2500)

    def _ensure_pc_warning_wired(self):
        """Connette btn_play.clicked al check una sola volta."""
        if getattr(self, "_pc_warning_wired", False):
            return
        self._pc_warning_wired = True
        try:
            self.midi_panel.btn_play.clicked.connect(self._on_play_pc_warning)
        except Exception:
            pass

    def _on_play_pc_warning(self):
        """Avviso una-tantum al Play se barra non disponibile."""
        if getattr(self, "_pc_warning_shown", False):
            return
        try:
            if self.pdf_viewer.has_point_and_click_links() is False:
                self._pc_warning_shown = True
                from PyQt6.QtWidgets import QToolTip
                from PyQt6.QtGui import QCursor
                QToolTip.showText(QCursor.pos(),
                    ("📊 Barra-sequencer non disponibile\nPDF senza link point&click (pointAndClickOff?)\nCambia \\pointAndClickOff in \\pointAndClickOn e ricompila."),
                    self)
        except Exception:
            pass

    def open_settings_dialog(self):
        import json
        import os as _os
        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox,
            QPushButton, QFontComboBox, QTabWidget, QWidget,
            QGridLayout, QLineEdit, QComboBox, QCheckBox,
            QPlainTextEdit, QScrollArea, QGroupBox,
            QFileDialog, QMessageBox, QInputDialog,
        )
        from PyQt6.QtGui import QFont, QFontDatabase

        dialog = QDialog(self)
        dialog.setWindowTitle("Impostazioni GalileVi")
        dialog.resize(720, 620)

        main_layout = QVBoxLayout(dialog)
        tabs = QTabWidget()
        main_layout.addWidget(tabs)

        # ============ TAB 1: GENERALE ============
        tab_gen = QWidget()
        lay_gen = QVBoxLayout(tab_gen)

        h_gui = QHBoxLayout()
        h_gui.addWidget(QLabel("Dimensione testo Finestre e Menu:"))
        spin_gui = QSpinBox()
        spin_gui.setRange(8, 24)
        spin_gui.setValue(self.settings.value("gui_font_size", 11, type=int))
        h_gui.addWidget(spin_gui)
        h_gui.addStretch()
        lay_gen.addLayout(h_gui)

        h_editor = QHBoxLayout()
        h_editor.addWidget(QLabel("Dimensione testo Codice GNU LilyPond:"))
        spin_editor = QSpinBox()
        spin_editor.setRange(8, 36)
        spin_editor.setValue(self.settings.value("editor_font_size", 12, type=int))
        h_editor.addWidget(spin_editor)
        h_editor.addStretch()
        lay_gen.addLayout(h_editor)

        h_font = QHBoxLayout()
        h_font.addWidget(QLabel("Carattere dell'Editor:"))
        font_combo = QFontComboBox()
        font_combo.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        saved_font = self.settings.value("editor_font_family", "monospace", type=str)
        font_combo.setCurrentFont(QFont(saved_font))
        h_font.addWidget(font_combo, 1)
        lay_gen.addLayout(h_font)

        h_lang = QHBoxLayout()
        h_lang.addWidget(QLabel("Lingua interfaccia / Interface language:"))
        combo_lang = QComboBox()
        combo_lang.addItem("Automatica / Automatic", "")
        combo_lang.addItem("Italiano", "it")
        combo_lang.addItem("English", "en")
        saved_lang = self.settings.value("ui_language", "", type=str)
        idx_lang = combo_lang.findData(saved_lang)
        combo_lang.setCurrentIndex(max(0, idx_lang))
        h_lang.addWidget(combo_lang)
        h_lang.addStretch()
        lay_gen.addLayout(h_lang)

        lay_gen.addSpacing(15)
        h_auto = QHBoxLayout()
        chk_autosave = QCheckBox("Autosave")
        chk_autosave.setChecked(self.settings.value("autosave_enabled", True, type=bool))
        h_auto.addWidget(chk_autosave)
        h_auto.addWidget(QLabel("ogni"))
        spin_auto = QSpinBox()
        spin_auto.setRange(5, 600)
        spin_auto.setSuffix(" sec")
        spin_auto.setValue(self.settings.value("autosave_interval_sec", 10, type=int))
        h_auto.addWidget(spin_auto)
        h_auto.addStretch()
        lay_gen.addLayout(h_auto)

        h_auto_c = QHBoxLayout()
        h_auto_c.addWidget(QLabel("Autocompilazione dopo:"))
        spin_auto_c = QSpinBox()
        spin_auto_c.setRange(5, 600)
        spin_auto_c.setSuffix(" sec")
        spin_auto_c.setValue(self.settings.value("autocompile_interval_sec", 30, type=int))
        h_auto_c.addWidget(spin_auto_c)
        h_auto_c.addStretch()
        lay_gen.addLayout(h_auto_c)
        lay_gen.addStretch()

        # ============ TAB 2: ASPETTO ============
        tab_app = QWidget()
        lay_app = QVBoxLayout(tab_app)

        h_theme = QHBoxLayout()
        h_theme.addWidget(QLabel("Tema:"))
        combo_theme = QComboBox()
        try:
            from .theme import list_themes
            themes = list_themes()
        except ImportError:
            themes = ["Scuro"]
        combo_theme.addItems(themes)
        cur_theme = self.settings.value("editor_theme", "Scuro", type=str)
        if cur_theme in themes:
            combo_theme.setCurrentText(cur_theme)
        h_theme.addWidget(combo_theme)
        h_theme.addStretch()
        lay_app.addLayout(h_theme)

        h_theme_btns = QHBoxLayout()
        btn_custom = QPushButton("Personalizza editor...")
        btn_custom.clicked.connect(self.open_color_editor_dialog)
        h_theme_btns.addWidget(btn_custom)
        btn_custom_ui = QPushButton("Personalizza interfaccia...")
        btn_custom_ui.clicked.connect(self.open_ui_color_editor_dialog)
        h_theme_btns.addWidget(btn_custom_ui)
        lay_app.addLayout(h_theme_btns)

        h_theme_btns2 = QHBoxLayout()
        btn_save_theme = QPushButton("Salva tema come...")
        btn_save_theme.clicked.connect(lambda: self._save_current_theme_dialog(combo_theme))
        h_theme_btns2.addWidget(btn_save_theme)
        btn_delete_theme = QPushButton("Elimina tema")
        btn_delete_theme.clicked.connect(lambda: self._delete_current_theme(combo_theme))
        h_theme_btns2.addWidget(btn_delete_theme)
        btn_export_theme = QPushButton("Esporta...")
        btn_export_theme.clicked.connect(lambda: self._export_theme_dialog(combo_theme))
        h_theme_btns2.addWidget(btn_export_theme)
        btn_import_theme = QPushButton("Importa...")
        btn_import_theme.clicked.connect(lambda: self._import_theme_dialog(combo_theme))
        h_theme_btns2.addWidget(btn_import_theme)
        lay_app.addLayout(h_theme_btns2)

        lay_app.addSpacing(10)
        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        preview.setMaximumHeight(140)
        preview.setPlainText(
            '% Commento di esempio\n'
            '\\version "2.24.0"\n'
            "\\relative c' { c d e f g }\n"
            '\\include "gui.ly"'
        )
        lay_app.addWidget(preview)

        def _update_preview(theme_name):
            try:
                from .theme import get_theme
                colors_prev = get_theme(theme_name)
                for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
                    v = self.settings.value(f"editor_color_{k}", "", type=str)
                    if v:
                        colors_prev[k] = v
                preview.setStyleSheet(f"""
                    QPlainTextEdit {{
                        background-color: {colors_prev['bg']};
                        color: {colors_prev['fg']};
                        selection-background-color: {colors_prev['sel_bg']};
                        selection-color: {colors_prev['sel_fg']};
                        border: 1px solid #555;
                        padding: 4px;
                        font-family: 'Courier New';
                        font-size: 11px;
                    }}
                """)
                from .editor import LilyPondHighlighter
                if not hasattr(preview, "_preview_highlighter"):
                    preview._preview_highlighter = LilyPondHighlighter(preview.document(), {
                        "cmd": colors_prev["cmd"], "note": colors_prev["note"],
                        "str": colors_prev["str"], "comment": colors_prev["comment"],
                    })
                else:
                    preview._preview_highlighter.set_colors({
                        "cmd": colors_prev["cmd"], "note": colors_prev["note"],
                        "str": colors_prev["str"], "comment": colors_prev["comment"],
                    })
            except Exception:
                pass

        _update_preview(combo_theme.currentText())
        combo_theme.currentTextChanged.connect(_update_preview)
        lay_app.addStretch()

        # ============ TAB 3: TOOLBAR ============
        tab_tb = QWidget()
        lay_tb = QVBoxLayout(tab_tb)

        grp_tb = QGroupBox("Dimensioni Pulsanti")
        hb_tb = QHBoxLayout(grp_tb)
        hb_tb.addWidget(QLabel("Dimensione pulsanti:"))
        spin_btn = QSpinBox()
        spin_btn.setRange(16, 48)
        spin_btn.setSingleStep(2)
        spin_btn.setSuffix(" px")
        spin_btn.setValue(self._get_toolbar_btn_size())
        spin_btn.valueChanged.connect(self._apply_toolbar_btn_size)
        hb_tb.addWidget(spin_btn)
        for _lbl, _val in (("Piccola", 20), ("Normale", 24), ("Grande", 32), ("Extra", 40)):
            _b = QPushButton(_lbl)
            _b.clicked.connect(lambda _=False, v=_val, s=spin_btn: s.setValue(v))
            hb_tb.addWidget(_b)
        hb_tb.addStretch()
        lay_tb.addWidget(grp_tb)

        lay_tb.addStretch()

        # ============ TAB 4: LILYPOND E PDF ============
        tab_ly = QWidget()
        lay_ly = QVBoxLayout(tab_ly)

        grp_lily = QGroupBox("Eseguibile GNU LilyPond")
        lay_lily_g = QVBoxLayout(grp_lily)
        h_lily = QHBoxLayout()
        h_lily.addWidget(QLabel("Eseguibile:"))
        edit_lily = QLineEdit()
        edit_lily.setPlaceholderText("/usr/bin/lilypond")
        edit_lily.setText(self.settings.value("lilypond_path", "", type=str))
        h_lily.addWidget(edit_lily, 1)
        btn_lily_browse = QPushButton("Sfoglia...")
        h_lily.addWidget(btn_lily_browse)
        lay_lily_g.addLayout(h_lily)

        h_ver = QHBoxLayout()
        h_ver.addWidget(QLabel("Versione:"))
        combo_lily_ver = QComboBox()
        combo_lily_ver.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents)
        h_ver.addWidget(combo_lily_ver, 1)
        lay_lily_g.addLayout(h_ver)

        lbl_lily_ver = QLabel("")
        lbl_lily_ver.setStyleSheet("color: #888; font-size: 10px;")
        lay_lily_g.addWidget(lbl_lily_ver)

        def _update_lily_version_label():
            import subprocess as _sp
            path = edit_lily.text().strip() or "lilypond"
            try:
                out = _sp.check_output([path, "--version"], stderr=_sp.STDOUT, timeout=5).decode("utf-8", "ignore")
                first = out.splitlines()[0] if out else "?"
                lbl_lily_ver.setText(first)
            except Exception:
                lbl_lily_ver.setText(f"non trovato: {path}")

        def _on_browse_lily():
            start = edit_lily.text().strip()
            start_dir = _os.path.dirname(start) if start and _os.path.isfile(start) else "/usr/bin"
            f, _ = QFileDialog.getOpenFileName(dialog, "Scegli eseguibile lilypond",
                                                start_dir, "Eseguibili (*);;Tutti i file (*.*)")
            if f:
                edit_lily.setText(f)
                _populate_lily_versions()
                _update_lily_version_label()

        def _on_detect_versions():
            import glob as _glob
            from shutil import which as _which
            candidates = []
            w = _which("lilypond")
            if w:
                candidates.append(w)
            for p_ in ("/usr/bin/lilypond", "/usr/local/bin/lilypond"):
                if _os.path.exists(p_) and p_ not in candidates:
                    candidates.append(p_)
            for p_ in _glob.glob(_os.path.expanduser("~/bin/lilypond-*/bin/lilypond")):
                if p_ not in candidates:
                    candidates.append(p_)
            for p_ in _glob.glob("/opt/lilypond-*/bin/lilypond"):
                if p_ not in candidates:
                    candidates.append(p_)
            if not candidates:
                QMessageBox.information(dialog, "Rileva versioni",
                    "Nessun lilypond trovato nei percorsi comuni.")
                return
            choice, ok = QInputDialog.getItem(dialog, "Versioni trovate",
                "Scegli un lilypond:", candidates, 0, False)
            if ok and choice:
                edit_lily.setText(choice)
                _populate_lily_versions()
                _update_lily_version_label()

        btn_lily_browse.clicked.connect(_on_browse_lily)
        btn_lily_detect = QPushButton("Rileva versioni")
        btn_lily_detect.clicked.connect(_on_detect_versions)
        lay_lily_g.addWidget(btn_lily_detect)
        def _populate_lily_versions():
            import glob as _glob
            from shutil import which as _which
            candidates = []
            w = _which("lilypond")
            if w:
                candidates.append(w)
            for p_ in ("/usr/bin/lilypond", "/usr/local/bin/lilypond"):
                if _os.path.exists(p_) and p_ not in candidates:
                    candidates.append(p_)
            for p_ in _glob.glob(
                    _os.path.expanduser("~/bin/lilypond-*/bin/lilypond")):
                if p_ not in candidates:
                    candidates.append(p_)
            for p_ in _glob.glob("/opt/lilypond-*/bin/lilypond"):
                if p_ not in candidates:
                    candidates.append(p_)
            cur = edit_lily.text().strip()
            combo_lily_ver.blockSignals(True)
            combo_lily_ver.clear()
            combo_lily_ver.addItem("(personalizzato)", "")
            for c in candidates:
                combo_lily_ver.addItem(c, c)
            idx = combo_lily_ver.findData(cur)
            if idx < 0:
                idx = 0
            combo_lily_ver.setCurrentIndex(idx)
            combo_lily_ver.blockSignals(False)

        def _on_combo_lily_changed(idx):
            data = combo_lily_ver.itemData(idx)
            if data:
                edit_lily.setText(data)
                _update_lily_version_label()

        combo_lily_ver.currentIndexChanged.connect(_on_combo_lily_changed)
        _populate_lily_versions()
        _update_lily_version_label()
        lay_ly.addWidget(grp_lily)

        grp_inc = QGroupBox("Cartella inclusioni (gui.ly)")
        lay_inc = QVBoxLayout(grp_inc)
        h_inc = QHBoxLayout()
        h_inc.addWidget(QLabel("Cartella:"))
        edit_inc = QLineEdit()
        edit_inc.setPlaceholderText("/opt/galilevi")
        edit_inc.setText(self.settings.value("lilypond_include_path", "", type=str))
        h_inc.addWidget(edit_inc, 1)
        btn_inc_browse = QPushButton("Sfoglia...")
        h_inc.addWidget(btn_inc_browse)
        lay_inc.addLayout(h_inc)

        lbl_inc_status = QLabel("")
        lbl_inc_status.setStyleSheet("color: #888; font-size: 10px;")
        lay_inc.addWidget(lbl_inc_status)

        def _update_inc_status():
            path = edit_inc.text().strip()
            if not path:
                try:
                    from .compiler import _find_default_include_dir
                    d = _find_default_include_dir()
                    if d:
                        lbl_inc_status.setText(f"(vuoto: uso il default {d})")
                    else:
                        lbl_inc_status.setText("(vuoto: nessun gui.ly trovato automaticamente)")
                except Exception:
                    lbl_inc_status.setText("")
                return
            if not _os.path.isdir(path):
                lbl_inc_status.setText(f"Cartella non trovata: {path}")
                return
            if _os.path.isfile(_os.path.join(path, "gui.ly")):
                lbl_inc_status.setText(f"gui.ly trovato in {path}")
            else:
                lbl_inc_status.setText(f"ATTENZIONE: gui.ly NON trovato in {path}")

        def _on_browse_inc():
            start = edit_inc.text().strip()
            if not start or not _os.path.isdir(start):
                try:
                    from .compiler import _find_default_include_dir
                    start = _find_default_include_dir() or _os.path.expanduser("~")
                except Exception:
                    start = _os.path.expanduser("~")
            d = QFileDialog.getExistingDirectory(dialog, "Seleziona la cartella dove si trova gui.ly", start)
            if d:
                edit_inc.setText(d)
                _update_inc_status()

        btn_inc_browse.clicked.connect(_on_browse_inc)
        _update_inc_status()
        lay_ly.addWidget(grp_inc)

        grp_pdf = QGroupBox("Visualizzatore PDF e MIDI")
        lay_pdf = QVBoxLayout(grp_pdf)

        h_margin = QHBoxLayout()
        h_margin.addWidget(QLabel("Margine barra MIDI (px):"))
        spin_margin = QSpinBox()
        spin_margin.setRange(0, 100)
        spin_margin.setSuffix(" px")
        spin_margin.setValue(self.settings.value("bar_margin_px", 6, type=int))
        h_margin.addWidget(spin_margin)
        h_margin.addStretch()
        lay_pdf.addLayout(h_margin)

        h_sys = QHBoxLayout()
        h_sys.addWidget(QLabel("Soglia sistemi PDF (pt):"))
        spin_sys = QSpinBox()
        spin_sys.setRange(0, 200)
        spin_sys.setSuffix(" pt")
        spin_sys.setSpecialValueText("auto")
        spin_sys.setValue(self.settings.value("pdf_system_threshold", 0, type=int))
        h_sys.addWidget(spin_sys)
        h_sys.addStretch()
        lay_pdf.addLayout(h_sys)

        h_anim = QHBoxLayout()
        h_anim.addWidget(QLabel("Animazione cambio pagina:"))
        spin_anim = QSpinBox()
        spin_anim.setRange(0, 2000)
        spin_anim.setSingleStep(50)
        spin_anim.setSuffix(" ms")
        spin_anim.setSpecialValueText("disattivata")
        spin_anim.setValue(self.settings.value("pdf_animation_ms", 400, type=int))
        h_anim.addWidget(spin_anim)
        h_anim.addStretch()
        lay_pdf.addLayout(h_anim)

        h_sync = QHBoxLayout()
        h_sync.addWidget(QLabel("Ritardo barra MIDI:"))
        spin_sync = QSpinBox()
        spin_sync.setRange(-1000, 2000)
        spin_sync.setSingleStep(10)
        spin_sync.setSuffix(" ms")
        spin_sync.setValue(self.settings.value("pdf_sync_offset_ms", 100, type=int))
        h_sync.addWidget(spin_sync)
        h_sync.addStretch()
        lay_pdf.addLayout(h_sync)

        h_ftime = QHBoxLayout()
        h_ftime.addWidget(QLabel("Resta in modalità diteggiatura:"))
        spin_ftime = QSpinBox()
        spin_ftime.setRange(3, 120)
        spin_ftime.setSuffix(" sec")
        spin_ftime.setValue(self.settings.value("fingering_timeout_sec", 5, type=int))
        h_ftime.addWidget(spin_ftime)
        h_ftime.addStretch()
        lay_pdf.addLayout(h_ftime)

        lay_ly.addWidget(grp_pdf)
        lay_ly.addStretch()

        tabs.addTab(tab_gen, "Generale")
        tabs.addTab(tab_app, "Aspetto")
        tabs.addTab(tab_tb, "Toolbar")
        tabs.addTab(tab_ly, "GNU LilyPond e PDF")

        main_layout.addSpacing(10)
        btn_layout = QHBoxLayout()
        btn_save = QPushButton("Applica e Salva")
        btn_save.clicked.connect(dialog.accept)
        btn_layout.addStretch()
        btn_layout.addWidget(btn_save)
        main_layout.addLayout(btn_layout)

        from .i18n import translate_widget
        translate_widget(dialog)
        if dialog.exec():
            self.settings.setValue("ui_language", combo_lang.currentData())
            self.settings.setValue("gui_font_size", spin_gui.value())
            self.settings.setValue("editor_font_size", spin_editor.value())
            self.settings.setValue("editor_font_family", font_combo.currentFont().family())
            self.settings.setValue("lilypond_path", edit_lily.text().strip())
            self.settings.setValue("lilypond_include_path", edit_inc.text().strip())
            self.settings.setValue("bar_margin_px", spin_margin.value())
            self.settings.setValue("autosave_enabled", chk_autosave.isChecked())
            self.settings.setValue("autosave_interval_sec", spin_auto.value())
            self._apply_autosave_settings()
            self.settings.setValue("pdf_system_threshold", spin_sys.value())
            self.settings.setValue("pdf_animation_ms", spin_anim.value())
            self.settings.setValue("pdf_sync_offset_ms", spin_sync.value())
            self.settings.setValue("fingering_timeout_sec", spin_ftime.value())
            self.reload_fingering_timeout()
            self.settings.setValue("autocompile_interval_sec", spin_auto_c.value())
            self.reload_autocompile_timeout()

            old_theme = self.settings.value("editor_theme", "Scuro", type=str)
            new_theme = combo_theme.currentText()
            self.settings.setValue("editor_theme", new_theme)
            if old_theme != new_theme:
                for k in ("bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"):
                    self.settings.remove(f"editor_color_{k}")

            self.apply_app_theme(new_theme)
            self._apply_toolbar_btn_size(spin_btn.value())

            try:
                if hasattr(self, "pdf_viewer") and hasattr(self.pdf_viewer, "reload_bar_margin"):
                    self.pdf_viewer.reload_bar_margin()
                    if hasattr(self.pdf_viewer, "extract_note_coordinates"):
                        self.pdf_viewer.extract_note_coordinates()
            except Exception as e:
                print(f"Errore aggiornamento margine barra: {e}")

            self.apply_app_theme()
            self.status_bar.showMessage("Impostazioni aggiornate con successo.", 3000)

    def _open_emoji_picker(self, parent):
        import json
        from PyQt6.QtWidgets import (
            QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
            QGridLayout, QScrollArea, QWidget, QPushButton,
        )
        from PyQt6.QtGui import QFont

        dlg = QDialog(parent)
        dlg.setWindowTitle("Personalizza Icone")
        dlg.resize(640, 560)
        lay = QVBoxLayout(dlg)

        info = QLabel("Scegli il carattere/emoji preferito per ogni funzione.\\n"
                      "Lascia vuoto per usare il default.")
        lay.addWidget(info)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)

        defaults = {
            "📄": "Nuovo file", "🪄": "Wizard", "📂": "Apri", "💾": "Salva",
            "📑": "Duplica/Salva con nome", "↩": "Annulla", "↪": "Ripeti",
            "🔍": "Cerca", "🔄": "Sostituisci", "📐": "Reindenta",
            "🎵": "Compila", "🎯": "Point & Click", "🌙": "Tema (Luna)",
            "☀": "Tema (Sole)", "↗": "Apri con...", "📊": "Barra sequencer",
            "🔤": "Font Testo", "🔢": "Numeri battuta", "✂": "Trasponi",
            "⚙": "Impostazioni", "➕": "Aggiungi", "➖": "Rimuovi",
            "❌": "Elimina", "▶": "Play", "⏸": "Pausa", "⏹": "Stop",
        }

        try:
            current_overrides = json.loads(self.settings.value("emoji_overrides", "{}"))
        except Exception:
            current_overrides = {}

        edits = {}
        row = 0
        for emoji, desc in defaults.items():
            grid.addWidget(QLabel(f"<b>{emoji}</b>  -  {desc}"), row, 0)
            le = QLineEdit()
            le.setMaxLength(4)
            le.setPlaceholderText(emoji)
            le.setText(current_overrides.get(emoji, ""))
            le.setFont(QFont("Noto Emoji", 14))
            grid.addWidget(le, row, 1)
            edits[emoji] = le
            row += 1

        scroll.setWidget(content)
        lay.addWidget(scroll)

        btns = QHBoxLayout()
        btn_reset = QPushButton("Ripristina Default")
        def _reset():
            for le in edits.values():
                le.clear()
        btn_reset.clicked.connect(_reset)
        btns.addWidget(btn_reset)
        btns.addStretch()
        btn_ok = QPushButton("OK")
        btn_ok.clicked.connect(dlg.accept)
        btns.addWidget(btn_ok)
        btn_cancel = QPushButton("Annulla")
        btn_cancel.clicked.connect(dlg.reject)
        btns.addWidget(btn_cancel)
        lay.addLayout(btns)

        if dlg.exec():
            new_overrides = {}
            for emoji, le in edits.items():
                txt = le.text().strip()
                if txt and txt != emoji:
                    new_overrides[emoji] = txt
            self.settings.setValue("emoji_overrides", json.dumps(new_overrides))
            try:
                _EMOJI_PIX_CACHE.clear()
                _EMOJI_ICON_KEY.clear()
                _EMOJI_PIX_HASH.clear()
            except Exception:
                pass
            self._apply_toolbar_btn_size()

    def _linecol_to_offset(self, text, line, col):
        """Converte (line 1-based, col 1-based dal parser python-ly)
        in offset di carattere nel testo."""
        lines = text.split("\n")
        if line < 1 or line > len(lines):
            return 0
        offset = sum(len(lines[i]) + 1 for i in range(line - 1))
        offset += max(0, col - 1)
        return offset

    def _find_measure_span(self, vtext, target_measure, first_event_offset=None):
        """Ritorna (start, end) della misura target nel testo della voce
        (vtext = 'nome = { ... }', con vtext[0]='{' e vtext[-1]='}').
        start = carattere iniziale della misura
        end   = carattere successivo all'ultimo '|' della misura
        first_event_offset = offset (relativo a vtext) del primo evento
        musicale della voce (usato per la misura 1, per saltare i setup
        tipo \\global \\dita).
        Ritorna None se la misura non esiste."""
        if len(vtext) < 2 or vtext[0] != "{":
            return None
        brace_start = 1

        # Scansiona per trovare i '|' ignorando commenti e stringhe
        pipes = []
        i = brace_start
        depth = 1
        in_comment = False
        in_string = False
        while i < len(vtext) and depth > 0:
            c = vtext[i]
            if in_comment:
                if c == "\n":
                    in_comment = False
                i += 1
                continue
            if in_string:
                if c == "\\":
                    i += 2
                    continue
                if c == '"':
                    in_string = False
                i += 1
                continue
            if c == "%":
                in_comment = True
                i += 1
                continue
            if c == '"':
                in_string = True
                i += 1
                continue
            if c == "{":
                depth += 1
                i += 1
                continue
            if c == "}":
                depth -= 1
                if depth == 0:
                    break
                i += 1
                continue
            if c == "|":
                pipes.append(i)
            i += 1

        n = target_measure
        if n < 1:
            return None

        # Start
        if n == 1:
            start = first_event_offset if first_event_offset is not None else brace_start
            if start < brace_start:
                start = brace_start
        else:
            if n - 2 >= len(pipes):
                return None
            start = pipes[n - 2] + 1

        # Espandi indietro se il carattere precedente (ignorando spazi)
        # e' un '<' (accordo/diteggiatura). Il parser python-ly punta il
        # primo Note DENTRO l'accordo, non al '<'.
        j = start - 1
        while j >= 0 and vtext[j] in " \t":
            j -= 1
        if j >= 0 and vtext[j] == "<":
            start = j
            j = start - 1
            while j >= 0 and vtext[j] in " \t":
                j -= 1

        # NUOVO: se start non e' subito dopo un '\n', ma la riga
        # precedente e' solo indentazione (spazi/tab), sposta start al
        # '\n' cosi' la copia include l'indentazione originale della
        # battuta (non quella generica della voce).
        if start > 0 and vtext[start - 1] not in "\n":
            k = start - 1
            while k >= 0 and vtext[k] in " \t":
                k -= 1
            if k >= 0 and vtext[k] == "\n":
                start = k

        # End
        if n - 1 >= len(pipes):
            return None
        end = pipes[n - 1] + 1
        return (start, end)

    @staticmethod
    def _letter_index(token, lang="english"):
        canon = pitch.to_canonical(token, lang)
        if canon is None:
            return 0
        return "cdefgab".index(canon[0])

    @staticmethod
    def _natural_octave(letter, ref_pitch, ref_oct, lang="english"):
        """Ottava che una nota otterrebbe senza marks, dato il
        riferimento (ref_pitch, ref_oct) in \\relative."""
        if not ref_pitch or ref_oct is None:
            return 4
        pc_t = MainWindow._letter_index(letter, lang)
        pc_p = MainWindow._letter_index(ref_pitch, lang)
        diff = pc_t - pc_p
        if diff > 3:
            return ref_oct - 1
        if diff < -3:
            return ref_oct + 1
        return ref_oct

    def _voice_relative_info(self, text, voice_name, lang=None):
        """Se la voce e' dichiarata con \\relative, ritorna (pitch, oct)
        del pitch base (es. ('c', 4) per '\\relative c\''). Altrimenti None."""
        import re as _re
        if lang is None:
            lang = pitch.get_file_language(text)
        lines = text.split("\n")
        for l in lines:
            m = _re.match(r"\s*" + _re.escape(voice_name) + r"\s*=\s*",
                          l)
            if not m:
                continue
            _tok_re = pitch.note_token_re(lang)
            m2 = _re.search(r"\\relative\s+(" + _tok_re + r")([',]*)", l)
            if not m2:
                return None
            letter = m2.group(1)
            marks = m2.group(2) or ""
            octave = 3
            for c in marks:
                if c == "'":
                    octave += 1
                elif c == ",":
                    octave -= 1
            return (letter, octave)
        return None

    def _rewrite_measure_marks(self, measure_text, targets,
                                ref_pitch, ref_oct, lang="english"):
        """Riscrive i marks delle note in measure_text in modo che
        suonino alle ottave target specificate.
        targets: lista di (rel_offset, letter, target_abs_oct)
        ref_pitch/ref_oct: riferimento \\relative per la prima nota
        (le successive usano la nota precedente)."""
        import re as _re
        targets = sorted(targets, key=lambda x: x[0])
        _tok_re = pitch.note_token_re(lang)
        note_re = _re.compile(r"(" + _tok_re + r")([',]*)")
        result = []
        cur = 0
        prev_p = ref_pitch
        prev_o = ref_oct
        for rel_off, letter, t_oct in targets:
            if rel_off < cur or rel_off >= len(measure_text):
                continue
            result.append(measure_text[cur:rel_off])
            m = note_re.match(measure_text, rel_off)
            if m:
                cur_pitch = m.group(1)
                from .pitch import to_canonical as _tc
                canon = _tc(cur_pitch, lang)
                acc = canon[1] if canon else ""
                natural = self._natural_octave(cur_pitch, prev_p, prev_o,
                                                lang=lang)
                delta = t_oct - natural
                if delta > 0:
                    new_marks = "'" * delta
                elif delta < 0:
                    new_marks = "," * (-delta)
                else:
                    new_marks = ""
                result.append(cur_pitch + new_marks)
                # GNU LilyPond CONTA le note "g4\\rest" per il tracking
                # \\relative: vanno trattate come note normali.
                prev_p = cur_pitch
                prev_o = t_oct
                cur = m.end()
            else:
                cur = rel_off
        result.append(measure_text[cur:])
        return "".join(result)

    def _detect_missing_barlines(self, events, voices):
        """Analizza le voci e cerca misure "doppie" (durata ~ 2x la
        moda), indice probabile di '|' mancante.

        Ritorna lista di dict:
          {
            'voice': nome voce,
            'measure': numero misura,
            'dur': durata misurata (in beat),
            'expected': durata attesa (moda, in beat),
            'split_after_line': line (1-based) della nota dopo cui
                                inserire il '|',
            'split_after_col': col (1-based) della nota,
            'split_after_text': testo della nota,
          }
        La lista e' ordinata per (voice, measure).
        """
        issues = []
        for v in voices:
            v_notes = sorted(
                [e for e in events
                 if e.get("voice") == v and e.get("kind") == "note"],
                key=lambda e: e["timestamp"])
            if not v_notes:
                continue
            # Raggruppa per misura (min/max timestamp)
            meas_first = {}
            meas_last = {}
            for e in v_notes:
                m = e["measure"]
                if m not in meas_first:
                    meas_first[m] = e["timestamp"]
                meas_last[m] = e["timestamp"] + e.get("duration", 0)
            # Durata di ogni misura: dal primo evento al primo della
            # misura successiva. Per l'ultima, uso (last.timestamp +
            # durata) - first.timestamp.
            measures_sorted = sorted(meas_first.keys())
            durs = {}
            for i, m in enumerate(measures_sorted):
                if i + 1 < len(measures_sorted):
                    durs[m] = meas_first[measures_sorted[i + 1]] - meas_first[m]
                else:
                    durs[m] = meas_last[m] - meas_first[m]
            if not durs:
                continue
            # Moda (durata tipica): prendo la mediana
            sorted_d = sorted(durs.values())
            moda = sorted_d[len(sorted_d) // 2]
            if moda <= 0:
                continue
            # Cerco misure con durata ~ 2x moda
            for m in measures_sorted:
                d = durs[m]
                if d < 1.5 * moda - 1e-6:
                    continue
                # Quanti "split" ci stanno (2x, 3x, ...)?
                n_split = round(d / moda)
                if n_split < 2:
                    continue
                # Punto di split: l'ULTIMA nota prima di
                # meas_first[m] + moda (il '|' va dopo di lei).
                target = meas_first[m] + moda
                best_ev = None
                for e in v_notes:
                    if e["measure"] != m:
                        continue
                    if e["timestamp"] < target - 0.01:
                        if (best_ev is None
                                or e["timestamp"] > best_ev["timestamp"]):
                            best_ev = e
                if best_ev is None:
                    continue
                issues.append({
                    'voice': v,
                    'measure': m,
                    'dur': d,
                    'expected': moda,
                    'split_after_line': best_ev["line"],
                    'split_after_col': best_ev["col"],
                    'split_after_text': best_ev.get("text", ""),
                })
        return issues

    def _explicit_measure_durations(self, measure_text, dur_info, lang):
        """Rende espliciti i valori di durata impliciti in una misura.
        dur_info: lista di (rel_off, duration_beats) in measure_text.
        Processa in ordine DECRESCENTE di rel_off per non spostare
        gli offset precedenti man mano che si aggiungono caratteri."""
        import re as _re
        _re2 = _re
        if not dur_info:
            return measure_text
        result = measure_text
        items = sorted(dur_info, key=lambda x: -x[0])
        tok_re = (r"<[^>]+>|(?:" + pitch.note_token_re(lang)
                  + r")[\',]*")
        for rel_off, dur in items:
            if rel_off < 0 or rel_off >= len(result):
                continue
            m = _re.match(tok_re, result[rel_off:])
            if not m:
                continue
            tok_end = rel_off + m.end()
            # Se subito dopo il token c'e' gia' una cifra, la durata
            # e' esplicita: nulla da fare.
            if tok_end < len(result) and result[tok_end].isdigit():
                continue
            # Aggiungi la durata esplicita
            lily_dur = self._beats_to_lily_length(dur)
            result = result[:tok_end] + lily_dur + result[tok_end:]
        return result

    def duplicate_measure(self):
        """Punto d'ingresso: delega la logica al metodo interno."""
        self._duplicate_measure_inner()

    def _duplicate_measure_inner(self):
        """Duplica la battuta corrente in tutte le voci attive del file.
        Chiede all'utente se inserire la copia prima o dopo la battuta."""
        import re as _re2
        ed = self.get_current_editor()
        if not ed:
            return
        text = ed.toPlainText()
        if not text.strip():
            self.status_bar.showMessage("File vuoto.", 3000)
            return

        # 1) Trova la posizione del cursore in (line, col)
        cursor = ed.textCursor()
        cursor_pos = cursor.position()
        line = text[:cursor_pos].count("\n") + 1
        col = cursor_pos - text.rfind("\n", 0, cursor_pos)

        # 2) Parsa eventi
        from .ly_parser import parse_text
        try:
            events = parse_text(text)
        except Exception as e:
            self.status_bar.showMessage(f"Errore parser: {e}", 4000)
            return
        if not events:
            self.status_bar.showMessage("Nessuna nota trovata nel file.", 3000)
            return

        # 3) Trova la voce + misura di riferimento
        # Strategia: prima cerca eventi prima del cursore; se non ce ne sono
        # (es. cursore all'inizio), cerca sulla riga corrente; se ancora
        # nulla, cerca l'evento piu' vicino in assoluto.
        refs = [e for e in events if e.get("voice") and
                (e["line"] < line or (e["line"] == line and e["col"] <= col))]
        if not refs:
            # fallback 1: eventi sulla stessa riga (anche dopo il cursore)
            same_line = [e for e in events if e.get("voice")
                         and e["line"] == line]
            if same_line:
                # prendi quello con col piu' piccolo
                refs = [min(same_line, key=lambda e: e["col"])]
        if not refs:
            # fallback 2: evento con (line, col) minimo >= cursore
            after = [e for e in events if e.get("voice") and
                     (e["line"] > line or
                      (e["line"] == line and e["col"] > col))]
            if after:
                refs = [min(after, key=lambda e: (e["line"], e["col"]))]
        if not refs:
            self.status_bar.showMessage(
                "Cursore non su una voce musicale.", 3000)
            return
        ref = max(refs, key=lambda e: (e["line"], e["col"]))
        ref_voice = ref["voice"]
        ref_measure = ref["measure"]

        # 4) Dialog: Prima / Dopo / Prima di... / Dopo... / Annulla
        from PyQt6.QtWidgets import QMessageBox
        msg = QMessageBox(self)
        msg.setWindowTitle("Duplica battuta")
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setText(f"Duplicare la battuta <b>{ref_measure}</b> "
                    f"(voce di riferimento: <i>{ref_voice}</i>) "
                    f"in tutte le voci attive?")
        msg.setInformativeText("Dove inserire la copia?")
        btn_before = msg.addButton("Prima", QMessageBox.ButtonRole.ActionRole)
        btn_after = msg.addButton("Dopo", QMessageBox.ButtonRole.ActionRole)
        btn_before_di = msg.addButton("Prima di...",
                                      QMessageBox.ButtonRole.ActionRole)
        btn_after_di = msg.addButton("Dopo...",
                                     QMessageBox.ButtonRole.ActionRole)
        btn_cancel = msg.addButton("Annulla",
                                   QMessageBox.ButtonRole.RejectRole)
        btn_before.setToolTip("Inserisci la copia prima della battuta corrente")
        btn_after.setToolTip("Inserisci la copia dopo la battuta corrente")
        btn_before_di.setToolTip(
            "Inserisci la copia prima di una battuta specifica")
        btn_after_di.setToolTip(
            "Inserisci la copia dopo una battuta specifica")
        msg.setDefaultButton(btn_after)
        msg.exec()
        clicked = msg.clickedButton()
        if clicked is None or clicked is btn_cancel:
            return

        target_measure = ref_measure
        insert_before = (clicked is btn_before)

        if clicked is btn_before_di or clicked is btn_after_di:
            # Chiedi all'utente il numero della battuta target
            from PyQt6.QtWidgets import QInputDialog
            max_meas = max((e["measure"] for e in events
                            if e.get("voice")), default=1)
            title = ("Duplica prima di..."
                     if clicked is btn_before_di else "Duplica dopo...")
            label = ("Numero della battuta PRIMA della quale inserire la copia:"
                     if clicked is btn_before_di
                     else "Numero della battuta DOPO la quale inserire la copia:")
            n, ok = QInputDialog.getInt(
                self, title, label, ref_measure, 1, max_meas, 1)
            if not ok:
                return
            target_measure = n
            insert_before = (clicked is btn_before_di)

        # Da qui parte l'elaborazione pesante: mostro clessidra.
        from PyQt6.QtWidgets import QApplication
        from PyQt6.QtCore import Qt as _Qt
        _old_cursor = QApplication.overrideCursor()
        QApplication.setOverrideCursor(_Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            # 5) Trova tutte le voci
            voices = sorted(set(e["voice"] for e in events if e["voice"]))
            if not voices:
                self.status_bar.showMessage("Nessuna voce trovata.", 3000)
                return

            # 5a) Controllo coerenza: cerco misure "doppie" (durata
            # ~2x la moda) -> probabile '|' mancante. Se trovate, propongo
            # all'utente di aggiungerle automaticamente. Poi riprovo.
            from PyQt6.QtWidgets import QMessageBox
            from PyQt6.QtGui import QTextCursor

            def _check_barlines(events_now, voices_now, text_now):
                """Ritorna True se OK (nessun problema), False se l'utente
                ha annullato. Se l'utente accetta di aggiungere i '|',
                modifica l'editor e ritorna 'RETRY' per rifare il parse."""
                issues = self._detect_missing_barlines(events_now, voices_now)
                if not issues:
                    return True
                # Preparo il messaggio
                righe = []
                for iss in issues:
                    righe.append(
                        "  - %s, misura %d: durata %.1f beat "
                        "(attesi %.1f). '|' dopo '%s' alla riga %d"
                        % (iss["voice"], iss["measure"],
                           iss["dur"], iss["expected"],
                           iss["split_after_text"],
                           iss["split_after_line"]))
                msg2 = QMessageBox(self)
                msg2.setWindowTitle("Rilevate misure 'doppie'")
                msg2.setIcon(QMessageBox.Icon.Warning)
                msg2.setText(
                    "Alcune voci hanno misure con durata doppia "
                    "(probabile '|' mancante):")
                msg2.setInformativeText(
                    "\n".join(righe) +
                    "\n\nAggiungo i '|' mancanti?")
                btn_fix = msg2.addButton(
                    "Aggiungi '|'", QMessageBox.ButtonRole.AcceptRole)
                btn_skip = msg2.addButton(
                    "Duplica comunque",
                    QMessageBox.ButtonRole.DestructiveRole)
                btn_cancel = msg2.addButton(
                    "Annulla", QMessageBox.ButtonRole.RejectRole)
                msg2.setDefaultButton(btn_fix)
                msg2.exec()
                clicked = msg2.clickedButton()
                if clicked is btn_cancel:
                    return False
                if clicked is btn_skip:
                    return True
                # Aggiungi '|' dopo ogni split_after
                text_lines = text_now.split("\n")
                ops = []
                for iss in issues:
                    ln = iss["split_after_line"] - 1
                    col = iss["split_after_col"] - 1
                    if ln < 0 or ln >= len(text_lines):
                        continue
                    line = text_lines[ln]
                    import re as _re3
                    m3 = _re3.match(
                        r"[a-g](?:is|es|s|f)?[\',]*\d*\.*", line[col:])
                    if not m3:
                        continue
                    end_of_note = col + m3.end()
                    # Salta caratteri di chiusura (parentesi, slur, etc.):
                    # il '|' va FUORI dalle parentesi, altrimenti non e'
                    # riconosciuto come barline.
                    while (end_of_note < len(line)
                           and line[end_of_note] in ")]}>~"):
                        end_of_note += 1
                    abs_off = sum(len(l) + 1 for l in text_lines[:ln])
                    abs_off += end_of_note
                    ops.append(abs_off)
                # Applico in ordine decrescente (non sposta gli offset)
                cursor3 = ed.textCursor()
                cursor3.beginEditBlock()
                for p in sorted(ops, key=lambda x: -x):
                    c = QTextCursor(ed.document())
                    c.setPosition(p)
                    c.insertText("|")
                cursor3.endEditBlock()
                self.status_bar.showMessage(
                    "Aggiunti %d '|' mancanti. Riprovo..." % len(ops), 4000)
                return "RETRY"

            max_retry = 3
            for _retry in range(max_retry):
                res = _check_barlines(events, voices, text)
                if res is False:
                    return
                if res is True:
                    break
                # RETRY: ricarica text/events/voices E ricalcola ref_*
                # (il fix dei '|' puo' aver spostato le misure: il
                # ref_measure vecchio non e' piu' affidabile).
                text = ed.toPlainText()
                try:
                    events = parse_text(text)
                except Exception:
                    return
                voices = sorted(set(e["voice"] for e in events
                                    if e["voice"]))
                # Ricalcola ref_voice/ref_measure dalla posizione
                # corrente del cursore
                cursor = ed.textCursor()
                cursor_pos = cursor.position()
                line = text[:cursor_pos].count("\n") + 1
                col = cursor_pos - text.rfind("\n", 0, cursor_pos)
                refs = [e for e in events if e.get("voice") and
                        (e["line"] < line
                         or (e["line"] == line and e["col"] <= col))]
                if not refs:
                    same_line = [e for e in events if e.get("voice")
                                 and e["line"] == line]
                    if same_line:
                        refs = [min(same_line, key=lambda e: e["col"])]
                if not refs:
                    after = [e for e in events if e.get("voice") and
                             (e["line"] > line
                              or (e["line"] == line and e["col"] > col))]
                    if after:
                        refs = [min(after,
                                    key=lambda e: (e["line"], e["col"]))]
                if not refs:
                    self.status_bar.showMessage(
                        "Cursore non su una voce musicale (dopo fix '|').",
                        4000)
                    return
                ref = max(refs, key=lambda e: (e["line"], e["col"]))
                ref_voice = ref["voice"]
                ref_measure = ref["measure"]
            else:
                self.status_bar.showMessage(
                    "Troppi tentativi di fix '|'. Annullo.", 4000)
                return

            # 5b) Pre-edit: snapshot delle ottave assolute per ogni voce
            snap_by_voice = {}
            targets_by_voice = {}
            for v in voices:
                v_events = sorted(
                    [e for e in events
                     if e.get("voice") == v and e.get("kind") == "note"],
                    key=lambda e: e["timestamp"])
                snap = []
                for e in v_events:
                    try:
                        oct_abs = self._compute_abs_octave_of_note(text, e, events=events)
                    except Exception:
                        oct_abs = 4
                    snap.append((e["text"], oct_abs))
                snap_by_voice[v] = snap

                # Note da copiare (dalla misura ref)
                meas_idx = [i for i, e in enumerate(v_events)
                            if e["measure"] == ref_measure]
                if not meas_idx:
                    targets_by_voice[v] = None
                    continue
                copy_seq = [snap[i] for i in meas_idx]

                # Indici delle note della misura TARGET (dove va inserita
                # la copia) — possono differire da ref_measure quando
                # l'utente usa "Prima di..." / "Dopo..."
                meas_idx_tgt = [i for i, e in enumerate(v_events)
                                if e["measure"] == target_measure]
                if not meas_idx_tgt:
                    # target fuori range per questa voce: salta
                    targets_by_voice[v] = None
                    continue
                first_tgt = min(meas_idx_tgt)
                last_tgt = max(meas_idx_tgt)
                if insert_before:
                    targets_by_voice[v] = (
                        snap[:first_tgt] + copy_seq + snap[first_tgt:])
                else:
                    targets_by_voice[v] = (
                        snap[:last_tgt + 1] + copy_seq + snap[last_tgt + 1:])

            # 6) Per ogni voce, prepara l'inserimento
            edits = []
            ok_voices = []
            for v in voices:
                span = self._find_voice_span(text, v)
                if span is None:
                    continue
                bo, bc, _indent = span
                vtext = text[bo:bc + 1]

                # Offset del primo evento della voce (relativo a vtext)
                first_ev = min(
                    (e for e in events if e["voice"] == v),
                    key=lambda e: (e["line"], e["col"]),
                    default=None,
                )
                if first_ev is None:
                    continue
                first_abs = self._linecol_to_offset(
                    text, first_ev["line"], first_ev["col"])
                first_rel = first_abs - bo
                if first_rel < 1 or first_rel >= len(vtext):
                    first_rel = None

                # SOURCE span: la misura da copiare (dove sta il cursore)
                mspan_src = self._find_measure_span(
                    vtext, ref_measure, first_event_offset=first_rel)
                if mspan_src is None:
                    continue
                ms_start, ms_end = mspan_src

                # Fix \repeat: se lo span include "\repeat volta N {" o
                # "\repeat unfold N {", spostiamo ms_start subito dopo la
                # { cosi' la copia NON porta con se' il comando repeat.
                _rep_m = re.search(
                    r"\\repeat\s+\w+\s+\d*\s*\{", vtext[ms_start:ms_end])
                if _rep_m:
                    ms_start = ms_start + _rep_m.end()

                measure_text = vtext[ms_start:ms_end]
                if not measure_text.strip():
                    continue

                # TARGET span: dove inserire la copia
                if target_measure == ref_measure:
                    mt_start, mt_end = ms_start, ms_end
                else:
                    mspan_tgt = self._find_measure_span(
                        vtext, target_measure, first_event_offset=first_rel)
                    if mspan_tgt is None:
                        continue
                    mt_start, mt_end = mspan_tgt
                    # Stesso fix \repeat per il target
                    _rep_mt = re.search(
                        r"\\repeat\s+\w+\s+\d*\s*\{",
                        vtext[mt_start:mt_end])
                    if _rep_mt:
                        mt_start = mt_start + _rep_mt.end()

                # --- SE la voce usa \relative: riscrivi i marks delle note
                #     nella copia, in modo che suonino esattamente come
                #     l'originale. IMPORTANTE: applicare il rewrite PRIMA
                #     di aggiungere il prefisso \n, cosi' gli offset
                #     corrispondono al testo originale. ---
                rel_info = self._voice_relative_info(text, v)
                if rel_info is not None:
                    base_letter, base_oct = rel_info
                    # Riferimento "in ingresso" alla misura: l'ultima nota
                    # della voce PRIMA della misura target.
                    # Se la copia va DOPO la misura, il riferimento reale
                    # e' l'ultima nota della misura stessa (l'ultima nota
                    # che precede la copia).
                    voice_events = [e for e in events
                                    if e.get("voice") == v
                                    and e.get("kind") == "note"]
                    # Ultima nota che precede la copia nel testo finale:
                    # - se inseriamo DOPO, e' l'ultima nota della misura
                    # - se inseriamo PRIMA, e' l'ultima nota prima della misura
                    if insert_before:
                        prior = [e for e in voice_events
                                 if e["measure"] < target_measure]
                    else:
                        prior = [e for e in voice_events
                                 if e["measure"] <= target_measure]
                    if prior:
                        ref_ev = max(prior,
                                     key=lambda e: (e["measure"], e["timestamp"]))
                        ref_pitch = ref_ev["text"]
                        ref_oct = self._compute_abs_octave_of_note(text, ref_ev)
                    else:
                        ref_pitch = base_letter
                        ref_oct = base_oct
                    # Target: per ogni nota della misura, la sua ottava assoluta
                    lang_dup = pitch.get_file_language(text)

                    # Durata "effettiva" per ogni evento della voce: se non
                    # c'e' un Length esplicito nel testo, eredita l'ultima
                    # durata esplicita vista (GNU LilyPond fa cosi').
                    # IMPORTANTE: includere ANCHE le pause (kind="rest"):
                    # anche r4 aggiorna l'ultima durata vista.
                    eff_dur_map = {}
                    _last_dur = 1.0
                    _lines_v = text.split("\n")
                    _voice_events_all = sorted(
                        [e for e in events
                         if e.get("voice") == v
                         and e.get("kind") in ("note", "rest")],
                        key=lambda e: e["timestamp"])
                    for _e in _voice_events_all:
                        _ln = _e["line"] - 1
                        _line = _lines_v[_ln] if 0 <= _ln < len(_lines_v) else ""
                        _col = max(0, _e["col"] - 1)
                        _pos_after = _col
                        if _e.get("pitches") and len(_e["pitches"]) > 1:
                            _gt = _line.find(">", _col)
                            if _gt >= 0:
                                _pos_after = _gt + 1
                        else:
                            # Pattern nota OPPURE pausa (r con marks).
                            _mr = _re2.match(
                                r"(?:" + pitch.note_token_re(lang_dup)
                                + r"|r)['\,]*",
                                _line[_col:])
                            if _mr:
                                _pos_after = _col + _mr.end()
                        _is_expl = (_pos_after < len(_line)
                                    and _line[_pos_after].isdigit())
                        if _is_expl:
                            _last_dur = _e["duration"]
                        eff_dur_map[(_e["line"], _e["col"])] = _last_dur

                    meas_notes = [e for e in voice_events
                                  if e["measure"] == ref_measure]
                    targets = []
                    dur_info = []
                    _measure_abs_start = bo + ms_start
                    for e in meas_notes:
                        try:
                            abs_off = self._linecol_to_offset(
                                text, e["line"], e["col"])
                            rel_off = abs_off - _measure_abs_start
                            pitch_tok = e["text"]
                            abs_oct = self._compute_abs_octave_of_note(text, e)
                            targets.append((rel_off, pitch_tok, abs_oct))
                            # Per accordi, arretra al '<' come inizio token
                            # (la durata va dopo '>', non dopo il pitch).
                            dur_rel_off = rel_off
                            if e.get("pitches") and len(e["pitches"]) > 1:
                                # NB: dentro vtext gli offset sono
                                # relativi a bo, non a _measure_abs_start
                                # (che e' assoluto in text).
                                k = rel_off - 1
                                while (k >= 0
                                       and vtext[ms_start + k] in " \t"):
                                    k -= 1
                                if (k >= 0
                                        and vtext[ms_start + k] == "<"):
                                    dur_rel_off = k
                            dur_eff = eff_dur_map.get(
                                (e["line"], e["col"]), e["duration"])
                            dur_info.append((dur_rel_off, dur_eff))
                        except Exception:
                            continue
                    if targets:
                        # 1) Esplicita le durate implicite (prima del rewrite,
                        #    cosi' gli offset originali sono ancora validi).
                        measure_text = self._explicit_measure_durations(
                            measure_text, dur_info, lang_dup)
                        # 2) Ricalcola gli offset dei target sul nuovo testo
                        #    (le durate esplicite possono aver spostato i
                        #    token successivi).
                        targets = []
                        search_from = 0
                        for e in meas_notes:
                            try:
                                pitch_tok = e["text"]
                                if not pitch_tok:
                                    continue
                                pos = -1
                                cur_search = search_from
                                while cur_search < len(measure_text):
                                    found = measure_text.find(pitch_tok, cur_search)
                                    if found < 0:
                                        break
                                    prev_ch = measure_text[found - 1] if found > 0 else ""
                                    end_idx = found + len(pitch_tok)
                                    next_ch = measure_text[end_idx] if end_idx < len(measure_text) else ""
                                    bad_left = prev_ch == "\\" or prev_ch.isalpha()
                                    bad_right = pitch_tok[-1] not in ("'", ",") and next_ch.isalpha()
                                    if bad_left or bad_right:
                                        cur_search = found + 1
                                        continue
                                    pos = found
                                    break
                                if pos < 0:
                                    continue
                                search_from = pos + len(pitch_tok)
                                abs_oct = self._compute_abs_octave_of_note(
                                    text, e)
                                targets.append((pos, pitch_tok, abs_oct))
                            except Exception:
                                continue
                        # 3) Rewrite marks (ottave assolute)
                        if targets:
                            measure_text = self._rewrite_measure_marks(
                                measure_text, targets, ref_pitch, ref_oct,
                                lang=lang_dup)

                # Assicurati che la copia vada a capo, mantenendo
                # l'indentazione ORIGINALE della riga (non _indent generico).
                if not measure_text.startswith("\n"):
                    # 1) cerca il primo carattere non whitespace
                    i = 0
                    while i < len(measure_text) and measure_text[i] in " \t":
                        i += 1
                    if i < len(measure_text) and measure_text[i] == "\n":
                        # c'e' uno spazio/tab prima del \n: taglia fino al \n,
                        # cosi' manteniamo l'indentazione della riga originale
                        measure_text = measure_text[i:]
                    elif i > 0:
                        # solo spazi/tab iniziali prima del contenuto:
                        # aggiungi \n e manteniamo quei whitespace
                        measure_text = "\n" + measure_text
                    else:
                        # nessun whitespace: fallback con indent generico
                        measure_text = "\n" + _indent + measure_text

                # Separatore: se manca lo spazio prima/dopo, aggiungilo
                abs_start = bo + mt_start
                abs_end = bo + mt_end
                insert_at = abs_start if insert_before else abs_end

                # Prepara il testo da inserire con spaziature ragionevoli
                # (la battuta termina con '|', quindi aggiungiamo uno spazio prima
                # se il carattere precedente non e' whitespace, e dopo se il
                # successivo non e' whitespace o '|' o '}')
                prefix = ""
                suffix = ""
                if insert_before:
                    prev_c = text[abs_start - 1] if abs_start > 0 else ""
                    if prev_c and not prev_c.isspace():
                        prefix = " "
                    next_c = text[abs_end] if abs_end < len(text) else ""
                    if next_c and not next_c.isspace():
                        suffix = " "
                else:
                    prev_c = text[abs_end - 1] if abs_end > 0 else ""
                    if prev_c and not prev_c.isspace():
                        prefix = " "
                    next_c = text[abs_end] if abs_end < len(text) else ""
                    if next_c and not next_c.isspace():
                        suffix = " "

                edits.append((insert_at, prefix + measure_text + suffix))
                ok_voices.append(v)

            if not edits:
                self.status_bar.showMessage(
                    f"Battuta {ref_measure} non trovata in nessuna voce.", 4000)
                return

            # 7) Applica gli edit in ordine decrescente di posizione
            cur2 = ed.textCursor()
            cur2.beginEditBlock()
            for pos, ins in sorted(edits, key=lambda x: (-x[0], x[1])):
                cur2.setPosition(pos)
                cur2.insertText(ins)
            cur2.endEditBlock()

            # 7b) Post-edit: rebuild downstream dei marks per ogni voce
            rebuilt = 0
            for v in ok_voices:
                tgt = targets_by_voice.get(v)
                if tgt is None:
                    continue
                n = self._rebuild_voice_marks(ed, v, tgt)
                if n > 0:
                    rebuilt += n

            # Riporta il cursore in posizione ragionevole (dopo l'edit piu' alto)
            self.status_bar.showMessage(
                f"Battuta {ref_measure} duplicata in {len(ok_voices)} voci "
                f"({', '.join(ok_voices)}).", 5000)
        finally:
            if _old_cursor:
                QApplication.setOverrideCursor(_old_cursor)
            else:
                QApplication.restoreOverrideCursor()

    def transpose_dialog(self):
        """Apre il dialog di trasposizione."""
        ed = self.get_current_editor()
        if not ed:
            return
        from .transpose import transpose_dialog as _transpose
        _transpose(self, ed, self.status_bar)

    def _duplicate_in_editor(self):
        """Duplica selezione o nota/parola precedente nell'editor attivo."""
        ed = self.get_current_editor()
        if ed is None:
            return
        if hasattr(ed, "duplicate_text"):
            ed.duplicate_text()

    def _on_note_long_pressed(self, file_path, line, col):
        import os
        if not file_path:
            return
        ed = None
        file_name = os.path.basename(file_path)
        for i in range(self.tabs.count()):
            candidate = self.tabs.widget(i)
            if getattr(candidate, "filepath", None) == file_path:
                ed = candidate
                break
            if self.tabs.tabText(i).replace("*", "") == file_name:
                ed = candidate
        if ed is None:
            current_idx = self.tabs.currentIndex()
            self.open_specific_file(file_path)
            self.tabs.setCurrentIndex(current_idx)
            for i in range(self.tabs.count()):
                candidate = self.tabs.widget(i)
                if getattr(candidate, "filepath", None) == file_path:
                    ed = candidate
                    break
        if ed is None:
            return
        block = ed.document().findBlockByNumber(line)
        if not block.isValid():
            return
        text_line = block.text()
        self._inline_note_ed = ed
        self._inline_note_line = line
        self._inline_note_file = file_path
        self._inline_note_col = col
        if hasattr(self, 'inline_note_dock') and self.inline_note_dock is not None:
            self.inline_note_dock.set_note(file_path, line, col, text_line)
            from PyQt6.QtCore import QTimer
            def _show_dock():
                self.inline_note_dock.setVisible(True)
                # Forza lo splitter a dare 140px al widget in fondo
                h = self.central_splitter.height()
                self.central_splitter.setSizes([max(200, h - 140), 140])
            QTimer.singleShot(0, _show_dock)
        if getattr(self, '_inline_note_sync_conn_text', None) is not None:
            try:
                self._inline_note_sync_conn_text.disconnect()
                self._inline_note_sync_conn_cursor.disconnect()
            except Exception:
                pass
        def _sync():
            if not getattr(self, 'inline_note_dock', None):
                return
            if not self.inline_note_dock.isVisible():
                return
            if self.inline_note_dock.text_edit.hasFocus():
                return
            cursor = ed.textCursor()
            block = cursor.block()
            line = block.blockNumber()
            self._inline_note_line = line
            self.inline_note_dock.set_active_text(block.text(), line)
            self.inline_note_dock._original_text = block.text()
        ed.textChanged.connect(_sync)
        ed.cursorPositionChanged.connect(_sync)
        self._inline_note_sync_conn_text = ed.textChanged
        self._inline_note_sync_conn_cursor = ed.cursorPositionChanged
        _sync()

    def _apply_inline_note(self, new_text):
        import re as _re
        from PyQt6.QtGui import QTextCursor
        from .ly_parser import parse_text
        ed = getattr(self, '_inline_note_ed', None)
        line = getattr(self, '_inline_note_line', -1)
        if ed is None or line < 0:
            return
        block = ed.document().findBlockByNumber(line)
        if not block.isValid():
            return
        if block.text() == new_text:
            return
        old_text = ed.toPlainText()
        old_line = line + 1
        try:
            old_events = parse_text(old_text)
        except Exception:
            old_events = []

        def touches(event, first_line, last_line):
            positions = event.get("chord_positions") or [
                (event.get("line"), event.get("col"))]
            return any(
                pos_line is not None
                and first_line <= pos_line <= last_line
                for pos_line, _pos_col in positions)

        def voice_notes(events, voice):
            return sorted(
                [e for e in events
                 if e.get("voice") == voice
                 and e.get("kind") == "note"],
                key=lambda e: (float(e.get("timestamp") or 0.0),
                               e.get("line") or 0,
                               e.get("col") or 0))

        def target(text, event, events):
            lang = pitch.get_file_language(text)
            token_re = pitch.note_token_re(lang)
            raw_pitch = (event.get("pitches")
                         or [event.get("text") or ""])[0]
            match = _re.match("(" + token_re + ")", raw_pitch)
            pitch_name = (match.group(1) if match
                          else raw_pitch.rstrip("',"))
            return (pitch_name,
                    self._compute_abs_octave_of_note(
                        text, event, events))

        voices = {
            e.get("voice") for e in old_events
            if e.get("kind") == "note" and e.get("voice")
            and touches(e, old_line, old_line)}
        cursor = QTextCursor(block)
        cursor.beginEditBlock()
        try:
            cursor.setPosition(block.position())
            cursor.setPosition(
                block.position() + len(block.text()),
                QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(new_text)
            edited_text = ed.toPlainText()
            try:
                new_events = parse_text(edited_text)
            except Exception:
                new_events = []
            new_last_line = old_line + new_text.count("\n")
            voices.update(
                e.get("voice") for e in new_events
                if e.get("kind") == "note" and e.get("voice")
                and touches(e, old_line, new_last_line))
            for voice in voices:
                old_notes = voice_notes(old_events, voice)
                new_notes = voice_notes(new_events, voice)
                old_prefix = [
                    e for e in old_notes
                    if (e.get("line") or 0) < old_line]
                old_suffix = [
                    e for e in old_notes
                    if (e.get("line") or 0) > old_line]
                new_prefix = [
                    e for e in new_notes
                    if (e.get("line") or 0) < old_line]
                new_edited = [
                    e for e in new_notes
                    if old_line <= (e.get("line") or 0)
                    <= new_last_line]
                new_suffix = [
                    e for e in new_notes
                    if (e.get("line") or 0) > new_last_line]
                if len(old_prefix) != len(new_prefix):
                    continue
                if len(old_suffix) != len(new_suffix):
                    continue
                targets = (
                    [target(old_text, e, old_events)
                     for e in old_prefix]
                    + [target(edited_text, e, new_events)
                       for e in new_edited]
                    + [target(old_text, e, old_events)
                       for e in old_suffix])
                if len(targets) != len(new_notes):
                    continue
                self._rebuild_voice_marks(
                    ed, voice, targets, own_edit_block=False)
        finally:
            cursor.endEditBlock()
        ed.document().setModified(True)

    def _open_inline_note_in_master(self):
        f = getattr(self, '_inline_note_file', None)
        l = getattr(self, '_inline_note_line', -1)
        c = getattr(self, '_inline_note_col', 0)
        if f and l >= 0:
            self.proxy_goto_line_column(f, l, c)


    def _on_pdf_word_right_clicked(self, word):
        from PyQt6.QtWidgets import QInputDialog, QLineEdit, QMessageBox
        
        new_word, ok = QInputDialog.getText(
            self, "Modifica testo rapido", 
            f"Modifica '{word}' nel codice:", 
            QLineEdit.EchoMode.Normal, 
            word
        )
        if not ok or not new_word or new_word == word:
            return
            
        ed = self.get_current_editor()
        if not ed:
            return
            
        text = ed.toPlainText()
        if text.count(word) == 1:
            cursor = ed.textCursor()
            cursor.beginEditBlock()
            ed.setPlainText(text.replace(word, new_word))
            ed.document().setModified(True)
            cursor.endEditBlock()
            self.status_bar.showMessage(f"Testo modificato: '{word}' -> '{new_word}'", 3000)
        elif text.count(word) > 1:
            cur = ed.textCursor()
            if cur.hasSelection() and cur.selectedText() == word:
                cursor = ed.textCursor()
                cursor.beginEditBlock()
                cursor.insertText(new_word)
                cursor.endEditBlock()
                ed.document().setModified(True)
                self.status_bar.showMessage(f"Testo modificato: '{word}' -> '{new_word}'", 3000)
            else:
                cursor = ed.textCursor()
                cursor.beginEditBlock()
                ed.setPlainText(text.replace(word, new_word, 1))
                ed.document().setModified(True)
                cursor.endEditBlock()
                self.status_bar.showMessage(f"Modificata la prima occorrenza di '{word}'.", 3000)
        else:
            found = False
            for i in range(self.tabs.count()):
                ed_candidate = self.tabs.widget(i)
                if word in ed_candidate.toPlainText():
                    ed_candidate.setPlainText(ed_candidate.toPlainText().replace(word, new_word, 1))
                    ed_candidate.document().setModified(True)
                    self.tabs.setCurrentWidget(ed_candidate)
                    found = True
                    self.status_bar.showMessage(f"Testo modificato in un altro file.", 3000)
                    break
            if not found:
                self.status_bar.showMessage(f"Parola '{word}' non trovata nel codice.", 3000)

    def _edit_paper_block(self):
        from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QLabel,
            QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
            QHBoxLayout, QPlainTextEdit)
        from PyQt6.QtGui import QTextCursor, QFont
        import re

        ed = self.get_current_editor()
        if not ed:
            return
        text = ed.toPlainText()

        m_ss = re.search(r'#\(set-global-staff-size\s+([\d.]+)\)', text)
        staff_size = float(m_ss.group(1)) if m_ss else 20.0

        blocks = []
        pos = 0
        while True:
            m = re.search(r'\\paper\s*\{', text[pos:])
            if not m:
                break
            start_idx = pos + m.start()
            bo = pos + m.end() - 1
            depth = 1
            pos_end = bo + 1
            while pos_end < len(text) and depth > 0:
                if text[pos_end] == '{': depth += 1
                elif text[pos_end] == '}': depth -= 1
                pos_end += 1
            blocks.append((start_idx, pos_end))
            pos = pos_end

        has_paper = len(blocks) > 0
        current_content = ""
        first_start = -1

        if has_paper:
            first_start, first_end = blocks[0]
            bo = text.find('{', first_start)
            current_content = text[bo+1:first_end-1]
        else:
            current_content = "\n  % top-margin = 1.5\\cm\n  % bottom-margin = 1.5\\cm\n  % left-margin = 1.5\\cm\n  % right-margin = 1.5\\cm\n"

        SPIN_KEYS = ['top-margin', 'bottom-margin', 'left-margin', 'right-margin',
                     'indent', 'short-indent', 'paper-width', 'paper-height']
        DEFAULTS = {'top-margin': 1.0, 'bottom-margin': 2.0, 'left-margin': 1.0,
                    'right-margin': 1.0, 'indent': 1.5, 'short-indent': 0.9,
                    'paper-width': 21.0, 'paper-height': 29.7}

        spin_values = dict(DEFAULTS)
        remaining_lines = []

        for line in current_content.split('\n'):
            stripped = line.strip()
            mm = re.match(r'^([\w-]+)\s*=\s*([\d.]+)\s*\\cm\s*$', stripped)
            if mm and mm.group(1) in SPIN_KEYS:
                try:
                    spin_values[mm.group(1)] = float(mm.group(2))
                except ValueError:
                    remaining_lines.append(line)
            elif stripped and not stripped.startswith('%'):
                remaining_lines.append(line)

        dlg = QDialog(self)
        dlg.setWindowTitle(r"Modifica blocco \paper")
        dlg.resize(540, 580)
        layout = QVBoxLayout(dlg)

        ss_layout = QHBoxLayout()
        ss_layout.addWidget(QLabel("Dimensione pentagramma (Staff Size):"))
        ss_spin = QDoubleSpinBox()
        ss_spin.setRange(10.0, 40.0)
        ss_spin.setSingleStep(0.5)
        ss_spin.setDecimals(1)
        ss_spin.setValue(staff_size)
        ss_layout.addWidget(ss_spin)
        layout.addLayout(ss_layout)

        grp = QGroupBox("Valori principali (usa la rotellina del mouse)")
        form = QFormLayout(grp)
        spins = {}
        for key in SPIN_KEYS:
            sp = QDoubleSpinBox()
            sp.setRange(0, 100)
            sp.setDecimals(2)
            sp.setSingleStep(0.1)
            sp.setSuffix(" cm")
            sp.setValue(spin_values[key])
            form.addRow(key + ":", sp)
            spins[key] = sp
        layout.addWidget(grp)

        layout.addWidget(QLabel("Altri comandi (avanzato):"))
        extra = QPlainTextEdit()
        extra.setFont(QFont("Monospace", 10))
        extra.setPlainText('\n'.join(remaining_lines).strip())
        extra.setMaximumHeight(120)
        layout.addWidget(extra)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(dlg.accept)
        btns.rejected.connect(dlg.reject)
        layout.addWidget(btns)

        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        lines_out = []
        for key in SPIN_KEYS:
            v = spins[key].value()
            lines_out.append("  " + key + " = " + f"{v:.2f}" + "\\cm")

        extra_text = extra.toPlainText().strip()
        if extra_text:
            lines_out.append("  % --- altri comandi ---")
            for l in extra_text.split('\n'):
                lines_out.append(l)

        new_block = "\\paper {\n" + '\n'.join(lines_out) + "\n}"

        cursor = ed.textCursor()
        cursor.beginEditBlock()
        
        for s, e in reversed(blocks):
            cursor.setPosition(s)
            cursor.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
            
        if has_paper:
            cursor.setPosition(first_start)
            cursor.insertText(new_block)
        else:
            insert_idx = text.find('\\score')
            if insert_idx != -1:
                cursor.setPosition(insert_idx)
                cursor.insertText(new_block + "\n\n")
            else:
                cursor.movePosition(QTextCursor.MoveOperation.End)
                cursor.insertText("\n\n" + new_block)
        
        new_ss = ss_spin.value()
        ss_cmd = f"#(set-global-staff-size {new_ss:.1f})"
        
        new_text = ed.toPlainText()
        
        # 1. Rimuovi TUTTE le occorrenze ovunque si trovino (anche dentro blocchi)
        new_text = re.sub(r'#\(set-global-staff-size\s+[\d.]+\)\s*\n?', '', new_text)
        
        # 2. Inserisci a livello top (dopo ultimo include/version/pointAndClick)
        insert_pos = -1
        for pat in [r'(?m)^\s*\\include[^\n]*', r'(?m)^\s*\\version[^\n]*', r'(?m)^\s*\\pointAndClick\w*']:
            for m in re.finditer(pat, new_text):
                end = m.end()
                if end > insert_pos:
                    insert_pos = end
                    
        if insert_pos > 0:
            while insert_pos < len(new_text) and new_text[insert_pos] != '\n':
                insert_pos += 1
            insert_pos += 1
            new_text = new_text[:insert_pos] + ss_cmd + "\n" + new_text[insert_pos:]
        else:
            new_text = ss_cmd + "\n" + new_text
            
        ed.setPlainText(new_text)
                
        cursor.endEditBlock()
        ed.document().setModified(True)

        if has_paper and len(blocks) > 1:
            self.status_bar.showMessage(f"Ripuliti {len(blocks)-1} blocchi \\paper. Staff Size aggiornato.", 3000)
        else:
            self.status_bar.showMessage(r"Blocco \paper e Staff Size aggiornati.", 3000)
    def _on_note_right_clicked(self, file_path, line, col):
        """Menu contestuale con le voci disponibili + azioni."""
        try:
            self._show_note_context_menu(file_path, line, col)
        except Exception as e:
            import traceback
            traceback.print_exc()
            if hasattr(self, "status_bar"):
                self.status_bar.showMessage(f"Errore menu: {e}", 3000)

    @staticmethod
    def _parse_score_staves(text):
        """Parse del blocco \\score { ... } per estrarre la lista dei
        righi visivi (dall'alto in basso), ciascuno con label e voci.
        Ritorna lista di {'kind':..., 'label':..., 'voices':[...] }.
        """
        import re as _re

        def _find_block_end(s, i, opener, closer):
            depth = 1
            j = i + len(opener)
            while j < len(s) and depth > 0:
                if s[j:j+len(opener)] == opener:
                    depth += 1
                    j += len(opener)
                    continue
                if s[j:j+len(closer)] == closer:
                    depth -= 1
                    j += len(closer)
                    continue
                j += 1
            return j

        m_score = _re.search(r"\\score\s*\{", text)
        if not m_score:
            return []
        start = text.index("{", m_score.start())
        pos = start + 1
        depth = 1
        while pos < len(text) and depth > 0:
            c = text[pos]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            pos += 1
        score_text = text[start:pos]

        EXCL = {
            "clef", "relative", "fixed", "absolute", "key", "time",
            "tempo", "global", "dita", "layout", "midi", "header",
            "override", "revert", "set", "unset", "bar", "break",
            "pageBreak", "lineBreak", "noBreak", "new", "with",
            "partial", "repeat", "tuplet", "grace", "mark",
            "stemUp", "stemDown", "stemNeutral",
            "voiceOne", "voiceTwo", "voiceThree", "voiceFour",
            "oneVoice", "dynamicDown", "dynamicUp", "transpose",
            "context", "lyricsto", "lyricmode",
            "mergeDifferentlyDottedOn", "mergeDifferentlyHeadedOn",
        }

        def _extract_voices(body):
            out = []
            for vm in _re.finditer(r"\\([a-zA-Z][a-zA-Z0-9]*)", body):
                name = vm.group(1)
                if name in EXCL:
                    continue
                if name not in out:
                    out.append(name)
            return out

        pat = _re.compile(
            r"\\new\s+(Staff|PianoStaff|ChoirStaff|GrandStaff|StaffGroup)\b")
        staves = []

        # Teniamo traccia dei range gia' consumati da un PianoStaff/GrandStaff
        consumed_spans = []

        def _is_consumed(pos):
            for s, e in consumed_spans:
                if s <= pos < e:
                    return True
            return False

        for m in pat.finditer(score_text):
            if _is_consumed(m.start()):
                continue
            kind = m.group(1)
            body_start = m.end()
            while body_start < len(score_text) and score_text[body_start] in " \t\n":
                body_start += 1

            with_text = ""
            if score_text[body_start:body_start + 5] == "\\with":
                wstart = score_text.find("{", body_start)
                if wstart >= 0:
                    wend = _find_block_end(score_text, wstart, "{", "}")
                    with_text = score_text[wstart:wend]
                    body_start = wend
                    while (body_start < len(score_text)
                           and score_text[body_start] in " \t\n"):
                        body_start += 1

            if score_text[body_start:body_start + 2] == "<<":
                bend = _find_block_end(score_text, body_start, "<<", ">>")
            elif score_text[body_start:body_start + 1] == "{":
                bend = _find_block_end(score_text, body_start, "{", "}")
            else:
                continue
            body = score_text[body_start:bend]

            # Label
            label = None
            for source in (with_text, body):
                lm = _re.search(r'instrumentName\s*=\s*"([^"]*)"', source)
                if lm:
                    label = lm.group(1)
                    break
            if not label:
                label = kind

            # Voci (con gestione sub-staff per PianoStaff/GrandStaff)
            if kind in ("PianoStaff", "GrandStaff"):
                voices = []
                consumed_spans.append((m.start(), bend))
                # MuseScore export usa \context Staff = "N" (non \new Staff).
                # Estrai i nomi Voice direttamente dal body del PianoStaff:
                # sia \context Voice = "X" sia \new Voice = "X".
                voice_pat = _re.compile(
                    r'\\(?:new|context)\s+Voice\s*=\s*"([^"]+)"')
                for vm in voice_pat.finditer(body):
                    v = vm.group(1)
                    if v not in voices:
                        voices.append(v)
                # Fallback: vecchio formato \new Staff << ... >> con Voice inline
                if not voices:
                    sub_pat = _re.compile(r"\\new\s+Staff\b")
                    for sm in sub_pat.finditer(body):
                        s_start = sm.end()
                        while (s_start < len(body)
                               and body[s_start] in " \t\n"):
                            s_start += 1
                        if body[s_start:s_start + 1] == "{":
                            s_end = _find_block_end(body, s_start, "{", "}")
                            sub_body = body[s_start:s_end]
                            for v in _extract_voices(sub_body):
                                if v not in voices:
                                    voices.append(v)
            else:
                # Prima prova il pattern preciso (Voice nominate): formato
                # MuseScore/musicxml2ly (\context Voice = "X") e Frescobaldi
                # (\new Voice = "X"). Se trova, vince.
                voice_pat_named = _re.compile(
                    r'\\(?:new|context)\s+Voice\s*=\s*"([^"]+)"')
                named = [vm.group(1)
                         for vm in voice_pat_named.finditer(body)]
                if named:
                    voices = list(dict.fromkeys(named))
                else:
                    voices = _extract_voices(body)

            if voices:
                staves.append({
                    "kind": kind,
                    "label": label,
                    "voices": voices,
                    "start": start + m.start(),
                    "end": start + bend,
                })

        # ---- FALLBACK: cerca "nomeParte = \new Staff ..." a livello top ----
        # Caso tipico: quartetto d'archi dove \score contiene solo
        # \scoreAViolinIPart, ecc. (variabili), e le parti sono
        # definite come "scoreAViolinIPart = \new Staff ...".
        if not staves:
            top_pat = _re.compile(
                r"^([a-zA-Z][a-zA-Z0-9_]*)\s*=\s*(\\new\s+"
                r"(Staff|PianoStaff|ChoirStaff|GrandStaff|StaffGroup))\b",
                _re.MULTILINE)
            for m_top in top_pat.finditer(text):
                name = m_top.group(1)
                kind = m_top.group(3)
                # Trova l'inizio del blocco: dal '=' fino alla '}' di chiusura
                eq_pos = text.find("=", m_top.start())
                bo_search = text.find("{", eq_pos)
                if bo_search < 0:
                    continue
                # Conta graffe
                depth = 0
                pos = bo_search
                while pos < len(text):
                    if text[pos] == "{":
                        depth += 1
                    elif text[pos] == "}":
                        depth -= 1
                        if depth == 0:
                            break
                    pos += 1
                bc = pos
                line_start = text.rfind("\n", 0, m_top.start()) + 1
                block_text = text[line_start:bc + 1]
                # Label: cerca instrumentName = "..."
                label = name
                lm = _re.search(
                    r'instrumentName\s*=\s*"([^"]*)"', block_text)
                if lm:
                    label = lm.group(1)
                # Voci: cerca \xxx o { ... } dentro il blocco
                voices = []
                for vm in _re.finditer(
                        r"\\([a-zA-Z][a-zA-Z0-9_]*)", block_text):
                    vname = vm.group(1)
                    if vname in ("new", "Staff", "with", "clef",
                                 "instrumentName", "midiInstrument",
                                 "PianoStaff", "ChoirStaff", "StaffGroup"):
                        continue
                    if vname not in voices:
                        voices.append(vname)
                staves.append({
                    "kind": kind,
                    "label": label,
                    "voices": voices,
                    "start": line_start,
                    "end": bc + 1,
                })

        # ---- FIX POST-PROCESSING: correggi "end" troppo larghi ----
        # Se un blocco contiene caratteri che indicano che ha mangiato
        # la parte successiva o la chiusura del gruppo (>>), accorcia.
        for st in staves:
            if "start" not in st or "end" not in st:
                continue
            s = st["start"]
            e = st["end"]
            if e <= s or e > len(text):
                continue
            block = text[s:e]
            # Intervieni SOLO se lo span e' palesemente rotto:
            # _find_block_end dovrebbe gia' produrre un blocco bilanciato.
            # La vecchia patch "n_new_staff > 1" era per il vecchio
            # _find_block_end (che sbordava) ed e' ora dannosa per file
            # come SUITE-IN-BLU (PianoStaff con 2 \new Staff interni).
            if block.count("{") != block.count("}"):
                n_new_staff = block.count("\\new Staff")
                if n_new_staff > 1:
                    second = block.find("\\new Staff",
                                        block.find("\\new Staff") + 5)
                    cut = block.rfind("}", 0, second)
                    if cut > 0:
                        st["end"] = s + cut + 1
            # NOTA: rimosso il vecchio "taglia a \layout/\header/>>" —
            # rompeva i file MuseScore/musicxml2ly (primo >> = chiusura
            # Voice interna, non del PianoStaff). _find_block_end ora
            # conta correttamente << e >>, quindi non serve più.

        return staves

    def _markup_action_from_pdf(self, ed, line, col, mode):
        from PyQt6.QtGui import QTextCursor
        text = ed.toPlainText()
        lines = text.split("\n")
        if line < 0 or line >= len(lines):
            return False
        offset = sum(len(item) + 1 for item in lines[:line]) + col
        barline = text.find("|", offset)
        end = barline if barline >= 0 else len(text)
        cursor = ed.textCursor()
        cursor.setPosition(offset)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        ed.setTextCursor(cursor)
        if mode == "merge":
            done = ed.merge_markup_column()
        else:
            done = ed.invert_markup_events()
        if done:
            self.status_bar.showMessage("Markup aggiornati.", 3000)
        else:
            self.status_bar.showMessage(
                "Nessuna coppia di markup trovata sulla nota cliccata.",
                5000)
        return done

    def _show_note_context_menu(self, file_path, line, col):
        """Menu contestuale con azioni sulla nota cliccata."""
        import os
        from PyQt6.QtWidgets import QMenu
        from PyQt6.QtGui import QAction, QCursor
        from .ly_parser import parse_file
        import re as _re

        # 1) Editor corrispondente
        ed = None
        file_name = os.path.basename(file_path)
        exact_matches = []
        name_matches = []
        for i in range(self.tabs.count()):
            candidate = self.tabs.widget(i)
            if getattr(candidate, "filepath", None) == file_path:
                exact_matches.append(candidate)
            elif self.tabs.tabText(i).replace("*", "") == file_name:
                name_matches.append(candidate)
        if len(exact_matches) == 1:
            ed = exact_matches[0]
        elif len(exact_matches) == 0 and len(name_matches) == 1:
            ed = name_matches[0]
        if ed is None:
            self.status_bar.showMessage(
                "Editor della nota cliccata non identificato in modo univoco.",
                5000)
            return

        ed_path = getattr(ed, "filepath", None)
        if not ed_path:
            return

        # 2) Parse dal contenuto dell'editor (modifiche non ancora salvate incluse)
        from .ly_parser import parse_text as _parse_text
        _ly_text = ed.toPlainText()
        events = _parse_text(_ly_text)
        voices = {}
        for e in events:
            if e.get("voice"):
                voices.setdefault(e["voice"], 0)
                voices[e["voice"]] += 1

        EXCLUDED_NAMES = {
            "dita", "global", "music", "layout", "paper",
            "midi", "header", "score", "book", "bookpart",
        }
        for mm in _re.finditer(
                r"^[ \t]*([a-zA-Z][a-zA-Z0-9]*)\s*=([^\n{]*)\{",
                _ly_text, _re.MULTILINE):
            name = mm.group(1)
            rhs = mm.group(2)
            if name in EXCLUDED_NAMES:
                continue
            if _re.search(r"\\(relative|fixed|absolute)\b", rhs):
                voices.setdefault(name, 0)

        # Voce corrente
        current_voice = None
        for e in events:
            if e.get("kind") not in ("note", "rest"):
                continue
            positions = e.get("chord_positions") or [(e.get("line"), e.get("col"))]
            if (line + 1, col + 1) in positions:
                current_voice = e.get("voice")
                break

        if not voices:
            self.status_bar.showMessage("Nessuna voce trovata nel file.", 3000)
            return

        # 3) Menu
        menu = QMenu(self)

        try:
            if self._has_fingering_at_pdf_hit(file_path, line, col):
                _sub_fg = menu.addMenu("Sposta dito")
                for _lbl, _dir in (("su", "up"), ("giu", "down"),
                                   ("dx", "right"), ("sx", "left")):
                    _a = _sub_fg.addAction(_lbl)
                    _a.triggered.connect(
                        lambda checked=False, _d=_dir,
                               _fp=file_path, _ln=line, _cl=col:
                            self._move_fingering_at_pdf_hit(_fp, _ln, _cl, _d))
                menu.addSeparator()
        except Exception:
            pass
        if current_voice:
            header = QAction(f"Voce corrente: {current_voice}", self)
            header.setEnabled(False)
            menu.addAction(header)
            menu.addSeparator()

        other_voices = sorted(v for v in voices if v != current_voice)
        _sel_cur = ed.textCursor()
        _has_sel = _sel_cur.hasSelection()
        _sel_s = _sel_cur.selectionStart() if _has_sel else 0
        _sel_e = _sel_cur.selectionEnd() if _has_sel else 0
        _n_sel = (self._count_notes_in_selection(
                      _ly_text, _sel_s, _sel_e)
                  if (_has_sel and _sel_e > _sel_s) else 0)
        _ly_lines = _ly_text.split("\n")
        if 0 <= line < len(_ly_lines):
            _click_offset = sum(len(_l) + 1 for _l in _ly_lines[:line]) + col
        else:
            _click_offset = -1
        _click_in_selection = (
            _has_sel and _sel_s <= _click_offset < _sel_e)
        _use_bulk = (_click_in_selection and _n_sel >= 2)
        if current_voice:
            duplicate_label = (
                "Duplica selezione" if _use_bulk else "Duplica nota")
            duplicate_action = QAction(duplicate_label, self)
            duplicate_action.triggered.connect(
                lambda _c=False, _ed=ed, _ln=line, _cl=col,
                       _voice=current_voice, _ss=_sel_s, _se=_sel_e:
                    self._duplicate_note_or_selection_from_pdf(
                        _ed, _ln, _cl, _voice, _ss, _se))
            menu.addAction(duplicate_action)
            menu.addSeparator()
        merge_markup_pdf = QAction("Unisci markup in colonna", self)
        merge_markup_pdf.triggered.connect(
            lambda _c=False, _ed=ed, _ln=line, _cl=col:
                self._markup_action_from_pdf(_ed, _ln, _cl, "merge"))
        menu.addAction(merge_markup_pdf)
        invert_markup_pdf = QAction("Inverti markup", self)
        invert_markup_pdf.triggered.connect(
            lambda _c=False, _ed=ed, _ln=line, _cl=col:
                self._markup_action_from_pdf(_ed, _ln, _cl, "invert"))
        menu.addAction(invert_markup_pdf)
        menu.addSeparator()
        if not other_voices:
            empty = QAction("(nessun'altra voce)", self)
            empty.setEnabled(False)
            menu.addAction(empty)
        else:
            sub_move = menu.addMenu("Sposta a voce...")
            sub_copy = menu.addMenu("Copia a voce...")
            sub_repl = menu.addMenu("Sposta (sostituisci) a voce...")
            sub_cp_repl = menu.addMenu("Copia (sostituisci) a voce...")
            sub_merge = menu.addMenu("Sposta e unisci a voce...")
            sub_cp_merge = menu.addMenu("Copia e unisci a voce...")

            # Voci "bulk" solo se l'editor ha una selezione
            if _has_sel and _sel_e > _sel_s:
                _max_p = self._max_chord_pitches_in_selection(
                    _ly_text, _sel_s, _sel_e)
                if _max_p >= 2:
                    _pos_labels = []
                    for _pi in range(_max_p):
                        if _pi == 0:
                            _pos_labels.append(("1a (gravi)", 0))
                        elif _pi == _max_p - 1:
                            _pos_labels.append(
                                (f"{_pi + 1}a (acute/ultima)", _pi))
                        else:
                            _pos_labels.append((f"{_pi + 1}a", _pi))
                    for _op_name, _op_mode in (("Sposta", "move"),
                                                ("Copia", "copy")):
                        _root = menu.addMenu(
                            f"{_op_name} da selezione a voce...")
                        for _pos_name, _pos_idx in _pos_labels:
                            _sub = _root.addMenu(f"note {_pos_name}")
                            for v in other_voices:
                                _act = QAction(
                                    f"{v}  ({voices[v]} note)", self)
                                _act.triggered.connect(
                                    lambda _c=False, t=v, s=_sel_s,
                                           e=_sel_e, m=_op_mode,
                                           pi=_pos_idx:
                                        self._bulk_move_bottom(
                                            ed, s, e, t, mode=m,
                                            position=pi,
                                            source_voice=current_voice))
                                _sub.addAction(_act)
                menu.addSeparator()


            def _route(v, m):
                if _use_bulk:
                    return (lambda _c=False, t=v, mm=m:
                            self._bulk_move_notes_selection(
                                ed, _sel_s, _sel_e, t, mode=mm,
                                source_voice=current_voice))
                return (lambda _c=False, t=v, mm=m:
                        self._move_note_to_voice(
                            ed, line, col, t, mode=mm))

            for v in other_voices:
                n = voices[v]
                if _use_bulk:
                    label = f"{v}  ({n} note) - {_n_sel} selezionate"
                else:
                    label = f"{v}  ({n} note)"

                a1 = QAction(label, self)
                a1.triggered.connect(_route(v, "move"))
                sub_move.addAction(a1)

                ac = QAction(label, self)
                ac.triggered.connect(_route(v, "copy"))
                sub_copy.addAction(ac)

                a2 = QAction(label, self)
                a2.triggered.connect(_route(v, "replace"))
                sub_repl.addAction(a2)

                ac2 = QAction(label, self)
                ac2.triggered.connect(_route(v, "copy_replace"))
                sub_cp_repl.addAction(ac2)

                a3 = QAction(label, self)
                a3.triggered.connect(_route(v, "merge"))
                sub_merge.addAction(a3)

                ac3 = QAction(label, self)
                ac3.triggered.connect(_route(v, "copy_merge"))
                sub_cp_merge.addAction(ac3)

        # --- Sezione "Sposta al rigo sopra/sotto" (se multi-staff) ---
        try:
            staves = self._parse_score_staves(_ly_text)
        except Exception:
            staves = []

        if staves and current_voice and len(staves) > 1:
            cur_idx = -1
            for i, st in enumerate(staves):
                if current_voice in st["voices"]:
                    cur_idx = i
                    break

            if cur_idx >= 0:
                menu.addSeparator()

                def _add_staff_submenu(title, target_staff):
                    sub = menu.addMenu(title)
                    _use_bulk_st = _use_bulk
                    for v in target_staff["voices"]:
                        act = QAction(v, self)
                        if _use_bulk_st:
                            act.triggered.connect(
                                lambda _c=False, t=v:
                                    self._bulk_move_notes_selection(
                                        ed, _sel_s, _sel_e, t,
                                        mode="move",
                                        source_voice=current_voice))
                        else:
                            act.triggered.connect(
                                lambda _c=False, t=v:
                                    self._move_note_to_voice(
                                        ed, line, col, t, mode="move"))
                        sub.addAction(act)

                if cur_idx > 0:
                    above = staves[cur_idx - 1]
                    _add_staff_submenu(
                        f"Sposta al rigo sopra ({above['label']})", above)

                if cur_idx < len(staves) - 1:
                    below = staves[cur_idx + 1]
                    _add_staff_submenu(
                        f"Sposta al rigo sotto ({below['label']})", below)

        menu.addSeparator()
        info = QAction(f"File: {os.path.basename(ed_path)}", self)
        info.setEnabled(False)
        menu.addAction(info)

        menu.exec(QCursor.pos())


    @staticmethod
    def _beats_to_lily_durations(beats):
        """Spezza un valore in beat in componenti GNU LilyPond standard.
        Es. 2.5 -> ['2', '8']  |  1.0 -> ['4']  |  0.75 -> ['8', '16']"""
        # (beats, nome lilypond)
        units = [
            (4.0, "1"), (2.0, "2"), (1.0, "4"), (0.5, "8"),
            (0.25, "16"), (0.125, "32"), (0.0625, "64"),
        ]
        result = []
        remaining = beats
        for unit, name in units:
            while remaining >= unit - 1e-9:
                result.append(name)
                remaining -= unit
        return result  # vuoto se beats==0

    @staticmethod
    def _beats_to_lily_length(beats):
        """1.0 -> '4', 2.0 -> '2', 0.5 -> '8',
        1.5 -> '4.', 3.0 -> '2.', 0.75 -> '8.'"""
        units = [
            (4.0, "1"), (2.0, "2"), (1.0, "4"), (0.5, "8"),
            (0.25, "16"), (0.125, "32"), (0.0625, "64"),
        ]
        for unit, name in units:
            if abs(beats - unit) < 1e-6:
                return name
            if abs(beats - unit * 1.5) < 1e-6:
                return name + "."
            if abs(beats - unit * 1.75) < 1e-6:
                return name + ".."
        # fallback: ritorna la base piu' piccola
        return "4"

    # ------------------------------------------------------------------
    # Gestione ottave (relative mode di GNU LilyPond)
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_pitch_abs(pitch_str, prev_octave, base_octave):
        """Data una stringa pitch tipo "f", "f'", "f,", "cis''"
        e l'ottava assoluta della nota precedente (o base_octave se e' la
        prima del blocco), ritorna l'ottava assoluta della nota.
        I numeri sono cosi':
            - "f"    -> ottava piu' vicina alla precedente
            - "f'"   -> una ottava sopra la precedente
            - "f''"  -> due sopra
            - "f,"   -> una sotto
            - "f,,"  -> due sotto
        base_octave: ottava della prima nota del blocco (dal \\relative c'').
            \\relative c   -> base = 3
            \\relative c'  -> base = 4
            \\relative c'' -> base = 5
        """
        up = pitch_str.count("'")
        down = pitch_str.count(",")
        if up == 0 and down == 0:
            return prev_octave  # nota relativa
        return prev_octave + up - down

    @staticmethod
    def _pitch_class_of(pitch_token, lang="english"):
        """PC (0-11) di una nota in qualunque lingua.
        Wrapper a pitch.pitch_class_of. Default english per
        retrocompatibilita'."""
        return pitch.pitch_class_of(pitch_token, lang)

    @staticmethod
    def _get_lang(text):
        """Lingua del file letta da \\language \"\"\"."""
        return pitch.get_file_language(text)

    @staticmethod
    def _choose_octave_mark(target_pitch, target_octave,
                             prev_pitch, prev_octave, lang="english"):
        """Ritorna '' / " / "*n per far suonare la nota
        (target_pitch) esattamente all'ottava target_octave a partire
        dalla nota precedente (prev_pitch, prev_octave).
        Tiene conto della regola di GNU LilyPond relative mode:
        senza marks, la nota va nell'ottava piu' vicina (intervallo <= quarta).
        """
        pc_t = MainWindow._letter_index(target_pitch, lang)
        pc_p = MainWindow._letter_index(prev_pitch, lang)

        # Differenza pitch-class grezza, in [-11..+11]
        diff = pc_t - pc_p

        # Regola GNU LilyPond \relative: la nota senza marks va nell'ottava
        # che minimizza l'intervallo in semitoni.
        #   |diff| <= 6 -> stessa ottava della precedente
        #   diff > 6    -> una ottava sotto (per ridurre +7..+11 a -5..-1)
        #   diff <= -6  -> una ottava sopra (per ridurre -6..-11 a +6..+1)
        #   (il tritone -6 va all'acuto per matchare GNU LilyPond)
        if diff > 3:
            natural_oct = prev_octave - 1
        elif diff < -3:
            natural_oct = prev_octave + 1
        else:
            natural_oct = prev_octave

        # Marks per andare da natural_oct a target_octave
        delta = target_octave - natural_oct
        if delta > 0:
            return "'" * delta
        if delta < 0:
            return "," * (-delta)
        return ""

    @staticmethod
    def _relative_base_octave(rhs_text, lang="english"):
        """Estrae l'ottava base da 'rhs' di una definizione voce.
        Es: '\\relative c\'  -> 4
            '\\relative c   -> 3
            '\\relative c\'\'  -> 5
            '\\fixed c\'   -> 4 (fixed: la base e' letterale)
        Ritorna 4 se non trova nulla.
        """
        import re as _re
        _tok_re = pitch.note_token_re(lang)
        m = _re.search(
            r"\\(relative|fixed|absolute)\s+(" + _tok_re + r")([\',]*)",
            rhs_text)
        if not m:
            return 4
        marks = m.group(3) or ""
        # In relative mode: c -> 3, c' -> 4, c'' -> 5
        return 3 + marks.count("'") - marks.count(",")

    def _compute_abs_octave_of_note(self, text, ev, events=None):
        """Calcola l'ottava assoluta di una nota applicando la regola
        \relative di GNU LilyPond tra note successive:
          - senza marks, la nota va nell'ottava che rende minimo
            l'intervallo in semitoni (tie -> sopra).
        """
        import re as _re
        from .ly_parser import parse_text

        voice = ev.get("voice")
        if not voice:
            return 4

        lang = pitch.get_file_language(text)
        if events is None:
            events = parse_text(text)
        voice_events = sorted(
            [e for e in events
             if e.get("voice") == voice and e.get("kind") == "note"],
            key=lambda e: e["timestamp"])

        # Ottava e pitch base del \relative della voce
        rel = self._voice_relative_info(text, voice, lang=lang)
        if rel is not None:
            base_letter, base_oct = rel
        else:
            lines_tmp = text.split("\n")
            rhs = ""
            for l in lines_tmp:
                if _re.match(r"\s*" + _re.escape(voice) + r"\s*=", l):
                    rhs = l
                    break
            base_letter = "c"
            base_oct = self._relative_base_octave(rhs, lang=lang)

        lines = text.split("\n")
        prev_letter = None
        prev_oct = base_oct
        first = True

        _tok_re = pitch.note_token_re(lang)
        _marks_pat = _re.compile(r"(" + _tok_re + r")([',]*)")
        ev_line = ev.get("line")
        ev_col = ev.get("col")

        for e in voice_events:
            c_pitches = e.get("pitches") or []
            c_positions = e.get("chord_positions") or []
            if len(c_pitches) > 1:
                sub_items = []
                for idx, p_txt in enumerate(c_pitches):
                    if idx < len(c_positions):
                        p_line, p_col = c_positions[idx]
                    elif idx == 0:
                        p_line, p_col = e.get("line"), e.get("col")
                    else:
                        p_line, p_col = e.get("line"), None
                    sub_items.append((p_line, p_col, p_txt))
            else:
                sub_items = [(e.get("line"), e.get("col"), e.get("text"))]

            _first_letter = None
            _first_oct = None
            for _idx, (item_line, item_col, item_txt) in enumerate(sub_items):
                e_line = (item_line or 1) - 1
                e_col = max(0, (item_col or 1) - 1)
                lt = lines[e_line] if 0 <= e_line < len(lines) else ""
                m2 = _marks_pat.match(lt, e_col) if item_col is not None else None
                if m2:
                    letter = m2.group(1)
                    marks = m2.group(2) or ""
                elif item_txt:
                    m_txt = _marks_pat.match(str(item_txt))
                    if m_txt:
                        letter = m_txt.group(1)
                        marks = m_txt.group(2) or ""
                    else:
                        letter = "c"
                        marks = ""
                else:
                    letter = "c"
                    marks = ""
                # NB: GNU LilyPond CONTA le note "g4\\rest" per il tracking
                # \\relative (verificato con \\displayLilyMusic). Non skip.

                pc_cur = self._letter_index(letter, lang)
                if first:
                    # Prima nota: parte dal riferimento dichiarato in \relative
                    pc_prev = self._letter_index(base_letter, lang)
                    prev_oct_ref = base_oct
                    first = False
                else:
                    pc_prev = self._letter_index(prev_letter, lang)
                    prev_oct_ref = prev_oct

                # Regola GNU LilyPond: minimizza l'intervallo in semitoni
                diff = pc_cur - pc_prev
                if diff > 3:
                    natural = prev_oct_ref - 1
                elif diff < -3:
                    natural = prev_oct_ref + 1
                else:
                    natural = prev_oct_ref

                abs_oct = natural + marks.count("'") - marks.count(",")

                if (
                    item_line is not None
                    and item_col is not None
                    and item_line == ev_line
                    and item_col == ev_col
                ) or (
                    len(sub_items) == 1
                    and e.get("line") == ev_line
                    and e.get("col") == ev_col
                ):
                    return abs_oct

                if _idx == 0:
                    _first_letter = letter
                    _first_oct = abs_oct
                prev_oct = abs_oct
                prev_letter = letter

            if len(sub_items) > 1 and _first_letter is not None:
                prev_letter = _first_letter
                prev_oct = _first_oct

        return 4


    def _fix_note_octave(self, note_token, editor_text,
                          source_voice, target_voice,
                          source_event, target_insert_before_event=None,
                          lang=None, events=None):
        """Aggiusta apici/virgole di note_token per mantenere l'ottava
        assoluta della sorgente nel contesto della voce target."""
        import re as _re
        if lang is None:
            lang = pitch.get_file_language(editor_text)

        # Split del token in pitch + resto
        _tok_re = pitch.note_token_re(lang)
        m = _re.match(r"^(" + _tok_re + r")([\',]*)(.*)$", note_token)
        if not m:
            return note_token
        pitch_letter = m.group(1)
        old_marks = m.group(2)
        rest = m.group(3)

        # 1) Ottava assoluta della nota sorgente
        from .ly_parser import parse_text as _pt_fix
        _shared_evs = events if events is not None else _pt_fix(editor_text)
        src_abs_oct = self._compute_abs_octave_of_note(
            editor_text, source_event, events=_shared_evs)

        # 2) Pitch e ottava base del target
        target_rel = self._voice_relative_info(editor_text, target_voice, lang=lang)
        if target_rel is not None:
            target_base_pitch, target_base_oct = target_rel
        else:
            lines = editor_text.split("\n")
            for i, l in enumerate(lines):
                if _re.match(r"\s*" + _re.escape(target_voice) + r"\s*=", l):
                    rhs = l
                    break
            else:
                rhs = ""
            target_base_pitch = "c"
            target_base_oct = self._relative_base_octave(rhs, lang=lang)

        # 3) Ottava assoluta della nota che precede il punto di inserimento
        #    nel target
        target_events = sorted(
            [e for e in _shared_evs
             if e.get("voice") == target_voice and e.get("kind") == "note"],
            key=lambda e: e["timestamp"])

        # Trova l'ultimo evento target prima del punto di inserimento
        # (usiamo il timestamp della nota sorgente come soglia)
        target_prev_event = None
        for e in target_events:
            if e["timestamp"] < source_event["timestamp"]:
                target_prev_event = e

        if target_prev_event is None:
            # Nessuna nota prima -> relative parte dalla base del target
            prev_abs_oct = target_base_oct
        else:
            prev_abs_oct = self._compute_abs_octave_of_note(
                editor_text, target_prev_event, events=_shared_evs)

        # 4) Ottava assoluta e pitch di riferimento nel target
        if target_prev_event is None:
            prev_pitch = target_base_pitch
            prev_oct_val = target_base_oct
        else:
            prev_pitch = (target_prev_event.get("text") or target_base_pitch)
            prev_oct_val = prev_abs_oct

        # 5) Calcola i marks
        new_marks = self._choose_octave_mark(
            pitch_letter, src_abs_oct,
            prev_pitch, prev_oct_val, lang=lang)

        return pitch_letter + new_marks + rest

    def _rebuild_voice_marks(self, ed, voice, targets_seq,
                             own_edit_block=True):
        """Riscrive i marks di TUTTE le note della voce, cosi' che le
        ottave assolute risultanti corrispondano a targets_seq (lista di
        (pitch_str, abs_oct) nello stesso ordine delle note post-edit).
        Ritorna il numero di sostituzioni effettuate, oppure -1 se
        incoerente (numero note != len(targets_seq)).
        own_edit_block=False: non aprire un nuovo edit block (usato
        quando il chiamante e' gia' dentro un beginEditBlock, per
        mantenere l'undo atomico)."""
        import re as _re
        from PyQt6.QtGui import QTextCursor

        text = ed.toPlainText()
        lang = pitch.get_file_language(text)
        span = self._find_voice_span(text, voice)
        if span is None:
            return -1
        bo, bc, _ = span

        from .ly_parser import parse_text
        events = parse_text(text)
        voice_notes = sorted(
            [e for e in events
             if e.get("voice") == voice and e.get("kind") == "note"],
            key=lambda e: e["timestamp"])
        if len(voice_notes) != len(targets_seq):
            # Disallineamento: e' pericoloso riscrivere i marks.
            # Non fare nulla piuttosto che rovinare il file.
            print("[REBUILD] skip: %d note post-edit vs %d target (voce %s)"
                  % (len(voice_notes), len(targets_seq), voice))
            return -1


        # Riferimento base \relative della voce
        rel = self._voice_relative_info(text, voice, lang=lang)
        if rel is None:
            return 0   # niente \relative -> niente da fare
        base_letter, base_oct = rel

        lines = text.split("\n")
        _line_starts = [0]
        for _l in lines[:-1]:
            _line_starts.append(_line_starts[-1] + len(_l) + 1)
        _tok_re = pitch.note_token_re(lang)
        note_re = _re.compile(r"(" + _tok_re + r")([\',]*)")

        edits = []
        prev_pitch = base_letter
        prev_oct = base_oct
        for ev, (tgt_pitch, tgt_oct) in zip(voice_notes, targets_seq):
            ln = ev["line"] - 1
            if ln < 0 or ln >= len(lines):
                prev_pitch, prev_oct = tgt_pitch, tgt_oct
                continue
            col = max(0, ev["col"] - 1)
            line_text = lines[ln]
            m = note_re.match(line_text, col)
            if not m:
                prev_pitch, prev_oct = tgt_pitch, tgt_oct
                continue
            cur_pitch = m.group(1)
            old_marks = m.group(2) or ""

            pc_t = self._letter_index(cur_pitch, lang)
            pc_p = self._letter_index(prev_pitch, lang)
            diff = pc_t - pc_p
            if diff > 3:
                natural = prev_oct - 1
            elif diff < -3:
                natural = prev_oct + 1
            else:
                natural = prev_oct
            delta = tgt_oct - natural
            if delta > 0:
                new_marks = "'" * delta
            elif delta < 0:
                new_marks = "," * (-delta)
            else:
                new_marks = ""

            if new_marks != old_marks:
                char_start = _line_starts[ln] + col
                tok_len = len(cur_pitch) + len(old_marks)
                edits.append((char_start, char_start + tok_len,
                              cur_pitch + new_marks))

            # GNU LilyPond CONTA le note "g4\\rest" per il tracking
            # \\relative (verificato con \\displayLilyMusic): vanno
            # trattate come note normali.
            prev_pitch, prev_oct = cur_pitch, tgt_oct

            # --- Gestione pitch aggiuntivi di un accordo ---
            # Per gli altri pitch dell'accordo, manteniamo l'ottava
            # assoluta corrente (post-edit). Se l'utente ha spostato
            # la prima nota di un accordo, i pitch interni devono
            # restare "dove sono".
            chord_pitches = ev.get("pitches") or []
            if len(chord_pitches) > 1:
                positions = ev.get("chord_positions") or []
                # ATTENZIONE: GNU LilyPond usa il PRIMO pitch dell'accordo
                # come riferimento per la nota successiva.  Quindi il
                # loop interno usa variabili locali e NON tocca
                # prev_pitch/prev_oct (che restano il primo pitch).
                prev_pitch_local = cur_pitch
                prev_oct_local = tgt_oct
                for i in range(1, len(positions)):
                    ln_i, col_i = positions[i]
                    ln_i0 = ln_i - 1
                    col_i0 = max(0, col_i - 1)
                    if ln_i0 < 0 or ln_i0 >= len(lines):
                        continue
                    line_text_i = lines[ln_i0]
                    m_i = note_re.match(line_text_i, col_i0)
                    if not m_i:
                        continue
                    cur_pitch_i = m_i.group(1)
                    old_marks_i = m_i.group(2) or ""

                    pc_cur_i = self._letter_index(cur_pitch_i, lang)
                    pc_prev_i = self._letter_index(prev_pitch_local, lang)
                    diff_i = pc_cur_i - pc_prev_i
                    if diff_i > 3:
                        natural_i = prev_oct_local - 1
                    elif diff_i < -3:
                        natural_i = prev_oct_local + 1
                    else:
                        natural_i = prev_oct_local

                    abs_oct_i = (natural_i
                                 + old_marks_i.count("'")
                                 - old_marks_i.count(","))

                    delta_i = abs_oct_i - natural_i
                    if delta_i > 0:
                        new_marks_i = "'" * delta_i
                    elif delta_i < 0:
                        new_marks_i = "," * (-delta_i)
                    else:
                        new_marks_i = ""

                    if new_marks_i != old_marks_i:
                        char_start_i = _line_starts[ln_i0] + col_i0
                        tok_len_i = len(cur_pitch_i) + len(old_marks_i)
                        edits.append((char_start_i,
                                      char_start_i + tok_len_i,
                                      cur_pitch_i + new_marks_i))

                    prev_pitch_local = cur_pitch_i
                    prev_oct_local = abs_oct_i

        if not edits:
            return 0
        cur = ed.textCursor()
        if own_edit_block:
            cur.beginEditBlock()
        for s, e, new_tok in sorted(edits, key=lambda x: (-x[0], -x[1], x[2])):
            cur.setPosition(s)
            cur.setPosition(e, QTextCursor.MoveMode.KeepAnchor)
            cur.insertText(new_tok)
        if own_edit_block:
            cur.endEditBlock()
        return len(edits)

    def _duplicate_note_or_selection_from_pdf(
            self, editor, line, col, current_voice,
            selection_start=None, selection_end=None):
        import re as _re
        from PyQt6.QtGui import QTextCursor
        from .ly_parser import parse_text
        if editor is None or not current_voice:
            return False
        text = editor.toPlainText()
        lang = pitch.get_file_language(text)
        try:
            events = parse_text(text)
        except Exception:
            self.status_bar.showMessage(
                "Duplica: impossibile analizzare il file.", 3000)
            return False
        lines = text.split("\n")
        line_starts = []
        total = 0
        for text_line in lines:
            line_starts.append(total)
            total += len(text_line) + 1
        def event_offset(event):
            line_index = (event.get("line") or 1) - 1
            if line_index < 0 or line_index >= len(lines):
                return -1
            return line_starts[line_index] + max(
                0, (event.get("col") or 1) - 1)
        voice_notes = sorted(
            [e for e in events
             if e.get("voice") == current_voice
             and e.get("kind") == "note"],
            key=lambda e: (float(e.get("timestamp") or 0.0),
                           event_offset(e)))
        token_re = pitch.note_token_re(lang)
        targets = []
        for event in voice_notes:
            raw_pitch = (event.get("pitches") or [event.get("text") or ""])[0]
            match = _re.match("(" + token_re + ")", raw_pitch)
            pitch_name = match.group(1) if match else raw_pitch.rstrip("',")
            targets.append((
                pitch_name,
                self._compute_abs_octave_of_note(text, event, events)))
        click_offset = -1
        if 0 <= line < len(lines):
            click_offset = line_starts[line] + col
        duplicate_text = None
        insert_pos = None
        duplicate_targets = []
        insert_index = None
        has_selection = (
            selection_start is not None and selection_end is not None
            and selection_end > selection_start
            and selection_start <= click_offset < selection_end)
        if has_selection:
            selected_notes = []
            for index, event in enumerate(voice_notes):
                offset = event_offset(event)
                if selection_start <= offset < selection_end:
                    selected_notes.append((index, event))
            other_voice_events = [
                e for e in events
                if e.get("kind") in ("note", "rest")
                and e.get("voice") != current_voice
                and selection_start <= event_offset(e) < selection_end]
            if other_voice_events:
                self.status_bar.showMessage(
                    "Duplica: seleziona solo note della voce corrente.",
                    4000)
                return False
            if not selected_notes:
                self.status_bar.showMessage(
                    "Duplica: nessuna nota della voce nella selezione.",
                    4000)
                return False
            duplicate_text = text[selection_start:selection_end].strip()
            insert_pos = selection_end
            duplicate_targets = [targets[i] for i, _e in selected_notes]
            insert_index = selected_notes[-1][0] + 1
        else:
            clicked = None
            for event in events:
                if event.get("voice") != current_voice:
                    continue
                if event.get("kind") not in ("note", "rest"):
                    continue
                positions = event.get("chord_positions") or [
                    (event.get("line"), event.get("col"))]
                if (line + 1, col + 1) in positions:
                    clicked = event
                    break
            if clicked is None:
                self.status_bar.showMessage(
                    "Duplica: nota non trovata.", 3000)
                return False
            start = event_offset(clicked)
            if len(clicked.get("pitches") or []) > 1:
                scan = start - 1
                while scan >= 0 and text[scan] in " \t":
                    scan -= 1
                if scan >= 0 and text[scan] == "<":
                    start = scan
            token_pat = _re.compile(
                r"(?<![\\\-])(?:<[^>]+>|" + token_re + r"|[rRs])"
                r"[\',]*\d*\.*(?:\*\d+(?:/\d+)?)?"
                r"(?:~|\\[()\[\]]|-[^\s}|\]]|\^[^\s}|\]]|_[^\s}|\]]|\\\w+)*")
            match = token_pat.match(text, start)
            if match is None:
                self.status_bar.showMessage(
                    "Duplica: token non riconosciuto.", 3000)
                return False
            duplicate_text = match.group(0)
            insert_pos = match.end()
            if clicked.get("kind") == "note":
                for index, event in enumerate(voice_notes):
                    if event is clicked:
                        duplicate_targets = [targets[index]]
                        insert_index = index + 1
                        break
            else:
                insert_index = sum(
                    1 for e in voice_notes
                    if float(e.get("timestamp") or 0.0)
                    <= float(clicked.get("timestamp") or 0.0))
        if not duplicate_text or insert_pos is None or insert_index is None:
            return False
        new_targets = (
            targets[:insert_index] + duplicate_targets
            + targets[insert_index:])
        snapshot = text
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        try:
            insert_cursor = QTextCursor(editor.document())
            insert_cursor.setPosition(insert_pos)
            insert_cursor.insertText(" " + duplicate_text)
            rebuilt = self._rebuild_voice_marks(
                editor, current_voice, new_targets,
                own_edit_block=False)
            if rebuilt < 0:
                restore = QTextCursor(editor.document())
                restore.select(QTextCursor.SelectionType.Document)
                restore.insertText(snapshot)
                self.status_bar.showMessage(
                    "Duplica annullata: ottave non verificabili.", 4000)
                return False
        finally:
            cursor.endEditBlock()
        self._ensure_bar_checks_in_voices(editor, [current_voice])
        self._format_voices_one_measure_per_line(
            editor, [current_voice])
        editor.document().setModified(True)
        self.status_bar.showMessage(
            "Nota/selezione duplicata con ottave corrette.", 3000)
        try:
            self._trigger_autocompile_after_move(editor)
        except Exception:
            pass
        return True

    def _ensure_bar_checks_in_voice(self, editor, voice):
        import re as _re
        from PyQt6.QtGui import QTextCursor
        from .ly_parser import parse_text
        text = editor.toPlainText()
        try:
            events = parse_text(text)
        except Exception:
            return 0
        lang = pitch.get_file_language(text)
        lines = text.split("\n")
        line_starts = []
        total = 0
        for line in lines:
            line_starts.append(total)
            total += len(line) + 1
        token_pat = _re.compile(
            r"(?<![\\\-])(?:<[^>]+>|" + pitch.note_token_re(lang) + r"|[rRs])"
            r"[\',]*\d*\.*(?:\*\d+(?:/\d+)?)?"
            r"(?:~|\\[()\[\]]|-[^\s}|\]]|\^[^\s}|\]]|_[^\s}|\]]|\\\w+)*")
        insert_positions = []
        for event in events:
            if event.get("voice") != voice:
                continue
            if event.get("kind") not in ("note", "rest"):
                continue
            measure_beats = float(event.get("measure_beats") or 0.0)
            beat = float(event.get("beat_in_measure") or 0.0)
            duration = float(event.get("duration") or 0.0)
            if measure_beats <= 0 or duration <= 0:
                continue
            if abs(beat + duration - measure_beats) > 1e-3:
                continue
            line_index = (event.get("line") or 1) - 1
            col = max(0, (event.get("col") or 1) - 1)
            if line_index < 0 or line_index >= len(lines):
                continue
            line_text = lines[line_index]
            if len(event.get("pitches") or []) > 1:
                scan = col - 1
                while scan >= 0 and line_text[scan] in " \t":
                    scan -= 1
                if scan >= 0 and line_text[scan] == "<":
                    col = scan
            match = token_pat.match(line_text, col)
            if match is None:
                continue
            end_pos = line_starts[line_index] + match.end()
            probe = end_pos
            while probe < len(text) and text[probe] in " \t\r\n":
                probe += 1
            if probe >= len(text):
                continue
            if text[probe] in "|}":
                continue
            if text.startswith(chr(92) + "bar", probe):
                continue
            insert_positions.append(end_pos)
        insert_positions = sorted(set(insert_positions), reverse=True)
        if not insert_positions:
            return 0
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        try:
            for pos in insert_positions:
                c = QTextCursor(editor.document())
                c.setPosition(pos)
                c.insertText(" |")
        finally:
            cursor.endEditBlock()
        return len(insert_positions)

    def _ensure_bar_checks_in_voices(self, editor, voices):
        total = 0
        for voice in dict.fromkeys(v for v in voices if v):
            total += self._ensure_bar_checks_in_voice(editor, voice)
        return total

    def _one_measure_per_line_edits(self, text, start, end):
        edits = []
        i = 0
        depth = 0
        in_string = False
        escaped = False
        block_comment_depth = 0
        while i < len(text):
            ch = text[i]
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if block_comment_depth > 0:
                if ch == "%" and nxt == "{":
                    block_comment_depth += 1
                    i += 2
                    continue
                if ch == "%" and nxt == "}":
                    block_comment_depth -= 1
                    i += 2
                    continue
                i += 1
                continue
            if in_string:
                if escaped:
                    escaped = False
                elif ch == chr(92):
                    escaped = True
                elif ch == chr(34):
                    in_string = False
                i += 1
                continue
            if ch == "%" and nxt == "{":
                block_comment_depth = 1
                i += 2
                continue
            if ch == "%":
                while i < len(text) and text[i] not in "\r\n":
                    i += 1
                continue
            if ch == chr(34):
                in_string = True
                i += 1
                continue
            if ch == "{":
                depth += 1
                i += 1
                continue
            if ch == "}":
                depth = max(0, depth - 1)
                i += 1
                continue
            if ch == "|" and start <= i < end:
                prev_ch = text[i - 1] if i > 0 else ""
                if prev_ch == "|" or nxt == "|":
                    i += 1
                    continue
                prev_space_start = i
                while prev_space_start > start and text[prev_space_start - 1] in " \t":
                    prev_space_start -= 1
                if prev_space_start < i and prev_space_start > start:
                    prev_spaces = text[prev_space_start:i]
                    if len(prev_spaces) > 1 or "\t" in prev_spaces:
                        edits.append((prev_space_start, i, " "))
                j = i + 1
                while j < end and text[j] in " \t":
                    j += 1
                if j < end and text[j] not in "\r\n}%":
                    indent = "  " * max(1, depth)
                    edits.append((i + 1, j, "\n" + indent))
                i += 1
                continue
            i += 1
        return edits

    def _apply_one_measure_per_line(self, editor, start, end):
        from PyQt6.QtGui import QTextCursor
        text = editor.toPlainText()
        start = max(0, min(start, len(text)))
        end = max(start, min(end, len(text)))
        edits = self._one_measure_per_line_edits(text, start, end)
        if not edits:
            return 0
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        try:
            for pos_start, pos_end, replacement in reversed(edits):
                c = QTextCursor(editor.document())
                c.setPosition(pos_start)
                c.setPosition(pos_end, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(replacement)
        finally:
            cursor.endEditBlock()
        return len(edits)

    def _format_voices_one_measure_per_line(self, editor, voices):
        text = editor.toPlainText()
        spans = []
        for voice in dict.fromkeys(v for v in voices if v):
            span = self._find_voice_span(text, voice)
            if span is not None:
                spans.append(span)
        total = 0
        for brace_open, brace_close, _indent in sorted(
                spans, key=lambda item: item[0], reverse=True):
            total += self._apply_one_measure_per_line(
                editor, brace_open + 1, brace_close)
        return total

    def format_one_measure_per_line(self):
        editor = self.get_current_editor()
        if editor is None:
            return
        cursor = editor.textCursor()
        if cursor.hasSelection():
            start = cursor.selectionStart()
            end = cursor.selectionEnd()
            ambito = "selezione"
        else:
            start = 0
            end = len(editor.toPlainText())
            ambito = "documento"
        count = self._apply_one_measure_per_line(editor, start, end)
        if count:
            self.status_bar.showMessage(
                f"Una riga, una battuta: {count} ritorni a capo inseriti ({ambito}).",
                5000)
        else:
            self.status_bar.showMessage(
                f"Una riga, una battuta: nessuna modifica necessaria ({ambito}).",
                5000)

    def _find_voice_span(self, text, voice_name):
        """Ritorna (brace_open, brace_close, indent) per il blocco voce."""
        import re
        pat = re.compile(
            r"(" + re.escape(voice_name) + r"\s*=[^\n{]*)\{", re.MULTILINE)
        m = pat.search(text)
        if not m:
            return None
        bo = text.index("{", m.start())
        depth = 1
        pos = bo + 1
        while pos < len(text) and depth > 0:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        bc = pos - 1
        m_ind = re.search(r"\n([ \t]+)\S", text[bo:bc])
        indent = m_ind.group(1) if m_ind else "  "
        return bo, bc, indent

    @staticmethod
    def _gv_rest_tokens(beats):
        """Token di pausa la cui somma e' ESATTAMENTE beats.
        2.5 -> ['r2','r8']; 1/3 -> tuplet 3/2. Mai fallback '4'."""
        if beats is None or beats <= 1e-6:
            return []
        units = [(4.0,"1"),(2.0,"2"),(1.0,"4"),(0.5,"8"),
                 (0.25,"16"),(0.125,"32"),(0.0625,"64"),(0.03125,"128")]
        cands = []
        for u, n in units:
            cands.append((u, n))
            cands.append((u*1.5, n+"."))
            cands.append((u*1.75, n+".."))
            cands.append((u*1.875, n+"..."))
        cands.sort(key=lambda t: -t[0])

        def _greedy(x):
            out = []
            rem = x
            g = 0
            while rem > 1e-6 and g < 256:
                g += 1
                pick = None
                for v, n in cands:
                    if v <= rem + 1e-6:
                        pick = (v, n)
                        break
                if pick is None:
                    return None
                out.append("r" + pick[1])
                rem -= pick[0]
            return out if rem <= 1e-6 else None

        plain = _greedy(beats)
        if plain is not None:
            return plain
        inner = _greedy(beats * 1.5)
        if inner is not None:
            return ["\\once \\omit TupletNumber \\once \\omit TupletBracket "
                    "\\tuplet 3/2 { " + " ".join(inner) + " }"]
        q = round(beats * 128) / 128.0
        return _greedy(q) or ["r4"]

    def _build_measure_aligned_rests(self, gap_beats, measure_length, offset_in_measure):
        """Pause allineate alle misure; | solo ai confini reali."""
        if gap_beats is None or gap_beats < 1e-6:
            return ""
        if not measure_length or measure_length <= 0:
            measure_length = 4.0
        off = offset_in_measure % measure_length
        parts = []
        rem = gap_beats
        guard = 0
        while rem > 1e-6 and guard < 512:
            guard += 1
            space = measure_length - off
            if space <= 1e-6:
                off = 0.0
                space = measure_length
            chunk = min(rem, space)
            toks = self._gv_rest_tokens(chunk)
            if not toks:
                break
            parts.extend(toks)
            rem -= chunk
            off = (off + chunk) % measure_length
            if rem > 1e-6 and off < 1e-6:
                parts.append("|")
        return " ".join(parts)
    def _find_repeat_spans_in_voice(self, text, voice_name):
        """Trova i blocchi \\repeat [volta|unfold] N { ... } top-level
        dentro la voce. Ritorna lista di dict con:
        body_open, body_close, start_beat, len_beat."""
        import re
        from .ly_parser import parse_text
        span = self._find_voice_span(text, voice_name)
        if span is None:
            return []
        bo, bc, _ = span
        repeats = []
        body = text[bo:bc + 1]
        for m in re.finditer(
                r"\\repeat\s+(?:volta|unfold)\s+\d+\s*\{",
                body):
            p_open = bo + m.end() - 1
            depth = 1
            pos = p_open + 1
            while pos <= bc and depth > 0:
                if text[pos] == "{":
                    depth += 1
                elif text[pos] == "}":
                    depth -= 1
                pos += 1
            p_close = pos - 1
            repeats.append({"body_open": p_open, "body_close": p_close})
        if not repeats:
            return []
        events = parse_text(text)
        voice_events = [
            e for e in events
            if e.get("voice") == voice_name
            and e.get("kind") in ("note", "rest")]
        lines = text.split("\n")

        def _off(e):
            ln = (e.get("line") or 1) - 1
            col = (e.get("col") or 1) - 1
            if ln < 0 or ln >= len(lines):
                return None
            return sum(len(l) + 1 for l in lines[:ln]) + col

        for rep in repeats:
            evs = []
            for e in voice_events:
                o = _off(e)
                if o is None:
                    continue
                if rep["body_open"] < o < rep["body_close"]:
                    evs.append(e)
            if not evs:
                rep["start_beat"] = None
                rep["len_beat"] = None
                continue
            starts = [e["timestamp"] for e in evs]
            ends = [e["timestamp"] + e["duration"] for e in evs]
            rep["start_beat"] = min(starts)
            rep["len_beat"] = max(ends) - min(starts)
        return repeats

    def _map_target_beat_for_repeat(self, text, voice_name, target_beat,
                                     events):
        """Se target_beat cade oltre la fine reale della voce e la voce
        contiene un \\repeat, mappa il beat dentro il repeat (il parser
        NON unfolda). Ritorna il beat mappato o l'originale."""
        _dest = [e for e in events
                 if e.get("voice") == voice_name
                 and e.get("kind") in ("note", "rest")]
        if not _dest:
            return target_beat
        _max_end = max(
            e["timestamp"] + e["duration"] for e in _dest)
        if target_beat <= _max_end + 1e-6:
            return target_beat
        _reps = self._find_repeat_spans_in_voice(text, voice_name)
        for _rep in _reps:
            if (_rep.get("len_beat")
                    and _rep.get("start_beat") is not None
                    and _rep["len_beat"] > 1e-6):
                _rs = _rep["start_beat"]
                _rl = _rep["len_beat"]
                if target_beat >= _rs + _rl - 1e-6:
                    _off = (target_beat - _rs) % _rl
                    return _rs + _off
        return target_beat

    def _find_insert_position_for_beat(self, text, voice_name, target_beat, events=None):
        """Trova dove inserire una nota al beat target nella voce voice_name.
        Ritorna dict:
            {
              'insert_pos': int,          # offset carattere
              'prefix': str,              # pausa di compensazione (es. 'r4 ')
              'conflict_event': dict|None # evento che gia' occupa quel beat
              'conflict_span': (s,e)|None # range del token conflict
            }
        o None se la voce non esiste."""
        from .ly_parser import parse_text

        lang = pitch.get_file_language(text)
        span = self._find_voice_span(text, voice_name)
        if span is None:
            return None
        bo, bc, indent = span

        if events is None:
            events = parse_text(text)
        target_events = [e for e in events if e.get("voice") == voice_name and e.get("kind") in ("note", "rest")]
        if not target_events:
            dur = self._beats_to_lily_durations(target_beat)
            prefix = (" ".join("r" + d for d in dur) + " ") if target_beat > 1e-6 else ""
            return {
                "insert_pos": bc,
                "prefix": prefix,
                "conflict_event": None,
                "conflict_span": None,
            }

        target_events.sort(key=lambda e: e["timestamp"])

        beyond_voice_end = False
        prev_event = None
        next_event = None
        conflict_event = None
        for e in target_events:
            e_start = e["timestamp"]
            e_end = e_start + e["duration"]
            if e_start <= target_beat < e_end - 1e-6:
                conflict_event = e
                break
            elif e_end <= target_beat + 1e-6:
                prev_event = e
            else:
                next_event = e
                break

        # Nota dopo il beat target (per il fix marks della successiva)
        next_after = None
        for e in target_events:
            if e["timestamp"] > target_beat + 1e-6:
                next_after = e
                break

        # Cerca la posizione del token del conflict_event
        def _token_span(evt):
            lines = text.split("\n")
            ln = evt["line"] - 1
            if ln < 0 or ln >= len(lines):
                return None
            line_start = sum(len(l) + 1 for l in lines[:ln])
            line_text = lines[ln]
            col = max(0, evt["col"] - 1)
            _note_pat = r"(?:" + pitch.note_token_re(lang) + r"|[rRs])[\',]*\d*\.*(?:\*\d+)?"
            for mm in re.finditer(_note_pat, line_text):
                if mm.start() <= col <= mm.end():
                    start = mm.start()
                    end = mm.end()
                    # Espandi a <...>dur se la nota e' dentro un accordo:
                    # es. <b-\\din>4 -> span = [< , >+dur]
                    k = start - 1
                    while k >= 0 and line_text[k] in " \t":
                        k -= 1
                    if k >= 0 and line_text[k] == "<":
                        j = line_text.find(">", end)
                        if j >= 0:
                            start = k
                            end = j + 1
                            m_d = re.match(r"\d+\.*", line_text[end:])
                            if m_d:
                                end += m_d.end()
                    return (line_start + start, line_start + end)
            return None

        conflict_span = _token_span(conflict_event) if conflict_event else None

        # Se target_beat cade alla fine o DOPO un \\repeat della voce,
        # e non ci sono eventi nel target oltre il repeat, inserisci
        # DOPO il '}' del repeat (non dentro).
        if conflict_event is None:
            _reps = self._find_repeat_spans_in_voice(text, voice_name)
            for _rep in _reps:
                if _rep.get("start_beat") is None or not _rep.get("len_beat"):
                    continue
                _rep_end = _rep["start_beat"] + _rep["len_beat"]
                if target_beat >= _rep_end - 1e-6:
                    _has_after = any(
                        e["timestamp"] >= _rep_end - 1e-6
                        for e in target_events)
                    if not _has_after:
                        _after = _rep["body_close"] + 1
                        while _after < len(text) and text[_after] in " \t":
                            _after += 1
                        _gap = target_beat - _rep_end
                        _prefix = ""
                        if _gap > 1e-6:
                            _prefix = self._build_measure_aligned_rests(
                                _gap, 4.0, (_rep_end % 4.0)) + " "
                        return {
                            "insert_pos": _after,
                            "prefix": _prefix,
                            "conflict_event": None,
                            "conflict_span": None,
                            "prev_event": prev_event,
                            "next_event_coord": None,
                            "beyond_voice_end": False,
                            "last_event_end": _rep_end,
                        }

        if conflict_event is not None:
            # C'e' un conflitto: ritorna solo l'info
            return {
                "insert_pos": conflict_span[0] if conflict_span else bc,
                "prefix": "",
                "conflict_event": conflict_event,
                "conflict_span": conflict_span,
                "next_event_info": next_after,
            }

        # Nessun conflitto
        if next_event is not None:
            lines = text.split("\n")
            ln = next_event["line"] - 1
            col = max(0, next_event["col"] - 1)
            line_start = sum(len(l) + 1 for l in lines[:ln])
            ins = line_start + col
            if len(next_event.get("pitches") or []) > 1:
                scan = ins - 1
                while scan >= 0 and text[scan] in " \t":
                    scan -= 1
                if scan >= 0 and text[scan] == "<":
                    ins = scan
            if ins > 0 and text[ins - 1] == "\\":
                while ins > 0 and (text[ins - 1].isalpha() or text[ins - 1] == "\\"):
                    ins -= 1
                while ins > 0 and text[ins - 1] in " \t":
                    ins -= 1
            gap = target_beat if prev_event is None else target_beat - (prev_event["timestamp"] + prev_event["duration"])
            prefix = ""
            if gap > 1e-6:
                # Calcola offset nella misura corrente
                if prev_event is None:
                    offset_in_measure = 0.0
                else:
                    offset_in_measure = prev_event.get("beat_in_measure", 0.0) + prev_event["duration"]
                
                # Usa la nuova funzione per pause allineate alle misure
                prefix = self._build_measure_aligned_rests(gap, float((prev_event.get('measure_beats') if prev_event else None) or (next_event.get('measure_beats') if next_event else None) or 4.0), offset_in_measure) + " "
            beyond_voice_end = (
                next_event is None and prev_event is not None
                and target_beat > (prev_event["timestamp"]
                                   + prev_event["duration"]) + 1e-6
            )
            return {
                "insert_pos": ins,
                "prefix": prefix,
                "conflict_event": None,
                "conflict_span": None,
                "prev_event": prev_event,
                "next_event_coord": (next_event["line"], next_event["col"]),
                "beyond_voice_end": beyond_voice_end,
                "last_event_end": (
                    (prev_event["timestamp"] + prev_event["duration"])
                    if prev_event is not None
                    else 0.0
                ),
            }
        else:
            # In coda a prev_event
            if prev_event is None:
                ins = bc
            else:
                lines = text.split("\n")
                ln = prev_event["line"] - 1
                if 0 <= ln < len(lines):
                    col = max(0, prev_event["col"] - 1)
                    line_start = sum(len(l) + 1 for l in lines[:ln])
                    tok_start = line_start + col

                    chord_open = lines[ln].rfind("<", 0, col + 1)
                    chord_close = lines[ln].find(">", col) if chord_open >= 0 else -1
                    if chord_open >= 0 and chord_close >= col:
                        after_chord = re.match(r">\d*\.*", lines[ln][chord_close:])
                        end_col = chord_close + (after_chord.end() if after_chord else 1)
                        ins = line_start + end_col
                        if ins < len(text) and text[ins] == "\\":
                            cmd_m = re.match(r"\\[A-Za-z]+", text[ins:])
                            if cmd_m and cmd_m.group(0) in ("\\arpeggio", "\\fermata", "\\laissezVibrer", "\\repeatTie"):
                                ins += cmd_m.end()
                    else:
                        _tok_body = (
                            r"(?:" + pitch.note_token_re(lang) + r"|[rRs])"
                            r"[\',]*\d*\.*(?:\*\d+)?"
                            r"(?:~|\\[()\[\]]|-[^|\s)}\]]|\^[^|\s)}\]]|_[^|\s)}\]]|\\\w+)*"
                        )
                        lm = re.compile(_tok_body).match(lines[ln], col)
                        if lm:
                            ins = line_start + lm.end()
                        else:
                            _fallback_pat = (
                                r"(?:" + pitch.note_token_re(lang) + r"|[rRs])"
                                r"[\',]*\d*\.*(?:\*\d+)?"
                            )
                            fm = re.compile(_fallback_pat).match(text, tok_start)
                            ins = (tok_start + len(fm.group(0))) if fm else bc
                else:
                    ins = bc
            gap = target_beat if prev_event is None else target_beat - (prev_event["timestamp"] + prev_event["duration"])
            prefix = ""
            if gap > 1e-6:
                # Calcola offset nella misura corrente
                if prev_event is None:
                    offset_in_measure = 0.0
                else:
                    offset_in_measure = prev_event.get("beat_in_measure", 0.0) + prev_event["duration"]
                
                # Usa la nuova funzione per pause allineate alle misure
                prefix = self._build_measure_aligned_rests(gap, float((prev_event.get('measure_beats') if prev_event else None) or (next_event.get('measure_beats') if next_event else None) or 4.0), offset_in_measure) + " "
            return {
                "insert_pos": ins,
                "prefix": prefix,
                "conflict_event": None,
                "conflict_span": None,
                "prev_event": prev_event,
                "next_event_coord": (
                    (next_event["line"], next_event["col"])
                    if next_event is not None else None),
            }


    def _build_next_note_marks_fix(self, text, next_event,
                                    new_ref_pitch, new_ref_oct):
        """Corregge i marks della nota successiva per mantenere la sua
        ottava assoluta invariata dopo lo spostamento.
        new_ref_pitch/new_ref_oct = pitch e ottava del NUOVO riferimento
        per \relative (la prima nota dell'accordo spostato o la nota spostata).
        Ritorna (start, end, new_token) oppure None."""
        import re as _re
        from .pitch import get_file_language as _pitch_get_lang

        if next_event is None:
            return None

        lang = _pitch_get_lang(text)
        O_next = self._compute_abs_octave_of_note(text, next_event)

        lines = text.split("\n")
        ln = next_event["line"] - 1
        if ln < 0 or ln >= len(lines):
            return None
        col0 = max(0, next_event["col"] - 1)
        line_text = lines[ln]
        from .pitch import note_token_re as _pitch_tok_re
        _tok_re = _pitch_tok_re(lang)
        m = _re.compile(r"(" + _tok_re + r")([',]*)(\d*\.*)").match(line_text, col0)
        if not m:
            return None

        pitch = m.group(1)
        old_marks = m.group(2) or ""
        dur = m.group(3) or ""

        # Ottava "naturale" della next rispetto al nuovo riferimento
        pc_next = self._letter_index(pitch, lang)
        pc_ref = self._letter_index(new_ref_pitch, lang)
        diff = pc_next - pc_ref
        if diff > 3:
            natural = new_ref_oct - 1
        elif diff < -3:
            natural = new_ref_oct + 1
        else:
            natural = new_ref_oct

        needed_int = O_next - natural

        print(f"[NEXT-DBG] next={pitch}{old_marks}{dur} "
              f"O_next={O_next} ref={new_ref_pitch}{new_ref_oct} "
              f"pc_next={pc_next} pc_ref={pc_ref} diff={diff} "
              f"natural={natural} needed={needed_int}")

        if needed_int > 0:
            new_marks = "'" * needed_int
        elif needed_int < 0:
            new_marks = "," * (-needed_int)
        else:
            new_marks = ""

        if new_marks == old_marks:
            return None

        old_token = pitch + old_marks + dur
        new_token = pitch + new_marks + dur
        char_start = sum(len(l) + 1 for l in lines[:ln])
        start = char_start + col0
        end = start + len(old_token)
        return (start, end, new_token)


    def _autobar_after_move(self, editor, target_voice, target_beat,
                             events_shared=None):
        """Se la nota appena inserita chiude la battuta, aggiunge un '|'
        subito dopo il token inserito (se non c'e' gia')."""
        import re as _re
        from .ly_parser import parse_text as _pt
        try:
            text = editor.toPlainText()
        except Exception:
            return False
        if events_shared is not None:
            events = events_shared
        else:
            try:
                events = _pt(text)
            except Exception:
                return False
        lang = pitch.get_file_language(text)
        cand = [e for e in events
                if e.get("voice") == target_voice
                and e.get("kind") in ("note", "rest")
                and abs(float(e.get("timestamp") or 0) - target_beat) < 1e-3]
        if not cand:
            return False
        ev = cand[0]
        m_beats = float(ev.get("measure_beats") or 4.0)
        bim = float(ev.get("beat_in_measure") or 0.0)
        dur = float(ev.get("duration") or 0.0)
        if m_beats <= 0:
            return False
        if abs(bim + dur - m_beats) > 1e-3:
            return False
        lines = text.split("\n")
        ln = (ev.get("line") or 1) - 1
        if ln < 0 or ln >= len(lines):
            return False
        col = max(0, (ev.get("col") or 1) - 1)
        line_text = lines[ln]
        if len(ev.get("pitches") or []) > 1:
            scan = col - 1
            while scan >= 0 and line_text[scan] in " \t":
                scan -= 1
            if scan >= 0 and line_text[scan] == "<":
                col = scan
        tok_pat = _re.compile(
            r"(?<![\\\-])(?:<[^>]+>|" + pitch.note_token_re(lang) + r"|[rRs])"
            r"[\',]*\d*\.*(?:\*\d+)?"
            r"(?:~|\\[()\[\]]|-[^\s}|\]]|\^[^\s}|\]]|_[^\s}|\]]|\\\w+)*")
        m = tok_pat.match(line_text, col)
        if not m:
            return False
        line_start = sum(len(l) + 1 for l in lines[:ln])
        end_pos = line_start + m.end()
        k = end_pos
        while k < len(text) and text[k] in " \t":
            k += 1
        if k < len(text) and text[k] == "|":
            return False
        if k < len(text) and text[k] == "}":
            return False
        _span = self._find_voice_span(text, target_voice)
        indent = _span[2] if _span else "  "
        try:
            cur = editor.textCursor()
            cur.setPosition(end_pos)
            if k < len(text) and text[k] == "\n":
                cur.insertText(" |")
            else:
                cur.insertText(" |\n" + indent)
        except Exception:
            return False
        return True

    def _move_note_to_voice(self, editor, line, col, target_voice,
                             mode="move", events=None, whole_chord=False):
        """Sposta la nota selezionata alla voce target.
        mode:
          'move'         -> se conflitto, avvisa e non fare nulla
          'copy'         -> come 'move' ma la sorgente resta
          'replace'      -> se conflitto, sostituisce la nota esistente
          'copy_replace' -> come 'replace' ma la sorgente resta
          'merge'        -> se conflitto, unisce in accordo <nuova vecchia>
          'copy_merge'   -> come 'merge' ma la sorgente resta
        Sorgente -> pausa di pari durata (tranne in mode 'copy*')."""
        import os, re
        from PyQt6.QtGui import QTextCursor
        from .ly_parser import parse_file

        is_copy = mode.startswith("copy")
        if mode == "copy": base_mode = "move"
        elif mode == "copy_replace": base_mode = "replace"
        elif mode == "copy_merge": base_mode = "merge"
        else: base_mode = mode

        ed_path = getattr(editor, "filepath", None)
        if not ed_path:
            self.status_bar.showMessage("File .ly non aperto.", 3000)
            return

        # Leggi DALL'EDITOR (non dal disco): cosi' le posizioni tengono
        # conto delle modifiche non ancora salvate.
        text = editor.toPlainText()
        text_lines = text.split("\n")
        lang = pitch.get_file_language(text)

        if line >= len(text_lines):
            self.status_bar.showMessage("Linea fuori range.", 3000)
            return

        # 1) Trova il token della nota sorgente
        line_text = text_lines[line]
        # Lookbehind negativo: esclude match preceduti da \ o -
        # (es. la 'd' dentro '-\din' non e' una nota).
        _tok_re = pitch.note_token_re(lang)
        note_pat = re.compile(
            r"(?<![\\\-A-Za-z])(?:"
            r"[rRs][\',]*\d*\.*(?:\*\d+)?"
            r"|(?:" + _tok_re + r")[\',]*\d*\.*"
            r")")
        token_start_in_line = None
        note_token = None
        for mm in note_pat.finditer(line_text):
            if mm.start() <= col < mm.end():
                token_start_in_line = mm.start()
                note_token = mm.group(0)
                break
        if note_token is None:
            self.status_bar.showMessage("Nessuna nota trovata.", 3000)
            return

        # 1b) Rileva se la nota e' dentro un accordo <...>.
        #     Supporta sia accordi a 1 nota (es. <a-1>4) sia estrazione
        #     di una singola nota da accordi con piu' note.
        chord_start_in_line = None
        chord_end_in_line = None
        chord_suffix = ""    # la parte dopo il pitch dentro <...>
        chord_is_multi = False
        chord_full_start = None
        chord_full_end = None
        chord_item_start_in_line = None
        chord_item_end_in_line = None
        chord_whole_body = None
        chord_item_suffix = ""
        chord_multiline = False
        chord_abs_end = None
        chord_start_line0 = line
        chord_start_col0 = None
        source_scaling = ""
        explicit_scaling = ""
        source_suffix = ""
        source_tail = ""
        target_tail = ""
        dur_str = None
        i = token_start_in_line - 1
        while i >= 0:
            c = line_text[i]
            if c == ">":
                i = -1
                break
            if c == "<":
                break
            i -= 1
        if i >= 0 and line_text[i] == "<":
            j = line_text.find(">", token_start_in_line)
            if j >= 0:
                chord_body = line_text[i + 1:j]
                notes_in_chord = list(note_pat.finditer(chord_body))
                tail = line_text[j + 1:]
                m_dur = re.match(r"\d+\.*", tail)
                dur_str = m_dur.group(0) if m_dur else ""
                if len(notes_in_chord) > 1:
                    chord_is_multi = True
                    chord_full_start = i
                    chord_full_end = j + 1 + len(dur_str)
                    chord_whole_body = chord_body.strip()
                    # Espande la nota cliccata dentro chord_body con eventuali
                    # apici/virgole e modificatori/articolazioni attaccati
                    item_pat = re.compile(
                        r"(?:" + pitch.note_token_re(lang) + r")"
                        r"[\',]*(?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*"
                    )
                    rel_col = max(0, token_start_in_line - (i + 1))
                    chosen_m = None
                    for im in item_pat.finditer(chord_body):
                        if im.start() <= rel_col < im.end():
                            chosen_m = im
                            break
                    if chosen_m is None:
                        for im in item_pat.finditer(chord_body):
                            if im.start() <= rel_col <= im.end() + 1:
                                chosen_m = im
                                break
                    if chosen_m is None and notes_in_chord:
                        chosen_m = notes_in_chord[0]
                    if chosen_m is not None:
                        raw_item = chosen_m.group(0)
                        m_base = re.match(
                            r"^(" + pitch.note_token_re(lang) + r"[\',]*)(.*)$",
                            raw_item)
                        note_token = m_base.group(1) if m_base else raw_item
                        chord_item_suffix = m_base.group(2) if m_base else ""
                        chord_item_start_in_line = i + 1 + chosen_m.start()
                        chord_item_end_in_line = i + 1 + chosen_m.end()
                else:
                    chord_start_in_line = i
                    chord_end_in_line = j
                    # Suffix = tutto cio' che segue il pitch dentro <...>
                    # (es. "-1" diteggiatura corda, "-\\dp" dito pollice)
                    m_ch = note_pat.match(chord_body)
                    if m_ch:
                        chord_suffix = chord_body[m_ch.end():]

        if not chord_is_multi and chord_start_in_line is None:
            _line_start0 = sum(len(_l) + 1 for _l in text_lines[:line])
            _token_abs = _line_start0 + token_start_in_line
            _lt = text.rfind("<", 0, _token_abs)
            _gt_before = text.rfind(">", 0, _token_abs)
            _gt = text.find(">", _token_abs)
            if _lt > _gt_before and _gt > _token_abs and chr(10) in text[_lt:_gt]:
                _body = text[_lt + 1:_gt]
                _notes = list(note_pat.finditer(_body))
                _m_dur = re.match(r"\d+\.*", text[_gt + 1:])
                _dur = _m_dur.group(0) if _m_dur else ""
                if len(_notes) > 1:
                    _item_pat = re.compile(
                        r"(?:" + pitch.note_token_re(lang) + r")"
                        r"[\',]*(?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*"
                    )
                    _rel = _token_abs - (_lt + 1)
                    _chosen = None
                    for _im in _item_pat.finditer(_body):
                        if _im.start() <= _rel < _im.end():
                            _chosen = _im
                            break
                    if _chosen is not None:
                        chord_is_multi = True
                        chord_multiline = True
                        chord_body = _body
                        chord_whole_body = " ".join(_body.split())
                        dur_str = _dur
                        chord_full_start = _lt - _line_start0
                        chord_full_end = _gt + 1 + len(_dur) - _line_start0
                        chord_abs_end = _gt + 1 + len(_dur)
                        chord_start_line0 = text.count(chr(10), 0, _lt)
                        chord_start_col0 = _lt - (text.rfind(chr(10), 0, _lt) + 1)
                        _raw = _chosen.group(0)
                        _m_base = re.match(
                            r"^(" + pitch.note_token_re(lang) + r"[\',]*)(.*)$",
                            _raw, re.DOTALL)
                        note_token = _m_base.group(1) if _m_base else _raw
                        chord_item_suffix = _m_base.group(2) if _m_base else ""
                        chord_item_start_in_line = _lt + 1 + _chosen.start() - _line_start0
                        chord_item_end_in_line = _lt + 1 + _chosen.end() - _line_start0

        # 1c) rest_text e note_token completo
        _tail_re = re.compile(r"(\*\d+(?:/\d+)?)?((?:~|-[^\s}]+|\^[^\s}]+|_[^\s}]+)*)")
        if chord_is_multi:
            if chord_multiline and chord_abs_end is not None:
                _tail_match = _tail_re.match(text, chord_abs_end)
            else:
                _tail_start = chord_full_end if chord_full_end is not None else token_start_in_line
                _tail_match = _tail_re.match(line_text, _tail_start)
            source_scaling = (_tail_match.group(1) or "") if _tail_match else ""
            explicit_scaling = source_scaling
            source_suffix = (_tail_match.group(2) or "") if whole_chord and _tail_match else chord_item_suffix
            source_tail = source_scaling + (source_suffix if whole_chord else "")
        elif chord_start_in_line is not None:
            _tail_start = chord_end_in_line + 1 + (len(dur_str) if dur_str else 0)
            _tail_match = _tail_re.match(line_text, _tail_start)
            source_scaling = (_tail_match.group(1) or "") if _tail_match else ""
            explicit_scaling = source_scaling
            source_suffix = (_tail_match.group(2) or "") if _tail_match else ""
            source_tail = source_scaling + source_suffix
        else:
            _tail_start = token_start_in_line + len(note_token)
            _tail_match = _tail_re.match(line_text, _tail_start)
            source_scaling = (_tail_match.group(1) or "") if _tail_match else ""
            explicit_scaling = source_scaling
            source_suffix = (_tail_match.group(2) or "") if _tail_match else ""
            source_tail = source_scaling + source_suffix

        if chord_is_multi:
            rest_text = "r" + (dur_str if dur_str else "4") + explicit_scaling
            if whole_chord and chord_whole_body:
                note_token = "<" + chord_whole_body + ">" + (dur_str if dur_str else "4")
            else:
                note_token = note_token + (dur_str if dur_str else "4")
        elif chord_start_in_line is not None:
            rest_text = "r" + (dur_str if dur_str else "4") + explicit_scaling
            if dur_str:
                note_token = note_token + dur_str
            else:
                note_token = note_token + "4"
        else:
            m_dur = re.search(r"\d+\.*", note_token)
            rest_text = "r" + (m_dur.group(0) if m_dur else "4") + explicit_scaling

        # 1d) src_pos / src_end
        line_start = sum(len(l) + 1 for l in text_lines[:line])
        if whole_chord and chord_is_multi and chord_full_start is not None:
            src_pos = line_start + chord_full_start
            src_end = line_start + chord_full_end + len(source_tail)
        elif chord_is_multi and chord_item_start_in_line is not None:
            src_pos = line_start + chord_item_start_in_line
            src_end = line_start + chord_item_end_in_line
        elif chord_start_in_line is not None:
            src_pos = line_start + chord_start_in_line
            src_end = (line_start + chord_end_in_line + 1
                       + (len(dur_str) if dur_str else 0)
                       + len(source_tail))
        else:
            src_pos = line_start + token_start_in_line
            src_end = src_pos + len(note_token) + len(source_tail)
            if text[src_pos:src_end] != note_token + source_tail:
                self.status_bar.showMessage(
                    "Impossibile localizzare la nota.", 3000)
                return

        # 2) Trova evento sorgente e calcola il target_beat
        from .ly_parser import parse_text as _parse_text
        if events is None:
            events = _parse_text(text)
        source_event = None
        ref_col_for_match = (
            chord_start_in_line + 1
            if chord_is_multi and chord_start_in_line is not None
            else token_start_in_line + 1
        )
        
        # Prima troviamo l'evento cliccato (sorgente) per ottenere il beat corretto
        for e in events:
            if e.get("kind") not in ("note", "rest"):
                continue
            positions = e.get("chord_positions") or [(e.get("line"), e.get("col"))]
            if (line + 1, ref_col_for_match) in positions:
                source_event = e
                break
                    
        if source_event is None:
            self.status_bar.showMessage(
                f"Nota sorgente non trovata nel parser (line={line+1}).", 5000)
            return

        if source_event.get("voice") == target_voice:
            self.status_bar.showMessage(
                "La voce di destinazione coincide con la voce sorgente.",
                5000)
            return False
        if source_event.get("kind") == "rest":
            return self._move_rest_source_to_voice(
                editor, source_event, target_voice, mode, events)

        target_beat = source_event["timestamp"]

        # Durata effettiva della sorgente: esplicita o ereditata dal parser.
        _eff_dur = dur_str
        if not _eff_dur:
            _sd = source_event.get("duration") or source_event.get("_base")
            _eff_dur = self._beats_to_lily_length(_sd) if _sd else "4"

        # Durata ereditata: se la sorgente non aveva durata esplicita
        # (nota o accordo che eredita il valore precedente), usa il valore
        # reale calcolato dal parser, mai il fallback cablato "4".
        # Vale sia per la nota inserita sia per la pausa lasciata sul posto.
        if chord_is_multi or chord_start_in_line is not None:
            _has_explicit_dur = bool(dur_str)
        else:
            _has_explicit_dur = bool(re.search(r"\d", note_token))
        if not _has_explicit_dur:
            _sd = source_event.get("duration") or source_event.get("_base")
            if _sd:
                _real = self._beats_to_lily_length(_sd)
                rest_text = "r" + _real
                if chord_is_multi or chord_start_in_line is not None:
                    note_token = re.sub(r"4$", _real, note_token)
        if not source_scaling:
            _written_dur = dur_str
            if not _written_dur:
                _m_written = re.search(r"(\d+)(\.*)$", note_token)
                _written_dur = _m_written.group(0) if _m_written else ""
            _m_written = re.match(r"^(\d+)(\.*)$", _written_dur or "")
            _actual_dur = float(source_event.get("duration") or 0)
            if _m_written and _actual_dur > 0:
                _den = int(_m_written.group(1))
                _dots = len(_m_written.group(2))
                _written_beats = (4.0 / _den) * (2.0 - (0.5 ** _dots))
                _ratio = _actual_dur / _written_beats
                if abs(_ratio - 1.0) > 1e-6:
                    from fractions import Fraction
                    _frac = Fraction(_ratio).limit_denominator(64)
                    if _frac.denominator == 1:
                        source_scaling = "*" + str(_frac.numerator)
                    else:
                        source_scaling = "*" + str(_frac.numerator) + "/" + str(_frac.denominator)
        target_tail = source_scaling + source_suffix
        if note_token and note_token.startswith(" "):
            note_token = note_token[1:]
        if note_token and note_token.endswith(" "):
            note_token = note_token[:-1]
        
        # Ora troviamo l'evento nella voce di destinazione con il timestamp più vicino al target_beat
        target_event = None
        best_time_dist = 999.0
        
        # Filtriamo solo eventi significativi della voce di destinazione
        dest_events = [e for e in events if e.get("voice") == target_voice and e.get("kind") in ("note", "rest")]
        
        for e in dest_events:
            time_dist = abs(e["timestamp"] - target_beat)
            if time_dist < best_time_dist:
                best_time_dist = time_dist
                target_event = e
                
        if target_event is None:
            self.status_bar.showMessage(
                f"Voce di destinazione '{target_voice}' non trovata o vuota.", 5000)
            return

        # Aggiungi durata esplicita se manca
        if not re.search(r"\d", note_token):
            note_token += self._beats_to_lily_length(source_event["duration"])

        # Allinea le coordinate della nota sorgente dentro l'accordo per il
        # calcolo dell'ottava assoluta in \relative
        octave_event = source_event
        if chord_is_multi and not whole_chord and chord_item_start_in_line is not None:
            octave_event = dict(source_event)
            octave_event["line"] = line + 1
            octave_event["col"] = chord_item_start_in_line + 1

        # Aggiusta l'ottava in base al \relative della voce target
        note_token = self._fix_note_octave(
            note_token, text,
            source_voice=target_event.get("voice"),
            target_voice=target_voice,
            source_event=octave_event,
            lang=lang,
            events=events)

        # Se la sorgente era un accordo <...> con diteggiatura,
        # ricostruisci il token come <pitch_marks + suffix>durata
        if chord_start_in_line is not None and chord_suffix:
            m_rt = re.match(r"^(" + _tok_re + r"[\',]*)(\d+\.*)$",
                            note_token)
            if m_rt:
                pitch_marks = m_rt.group(1)
                dur = m_rt.group(2)
                note_token = f"<{pitch_marks}{chord_suffix}>{dur}"
        if base_mode != "merge" and target_tail:
            note_token += target_tail

        # 2b) Verifica che la voce target abbia almeno un evento (nota o pausa).
        _target_events = [e for e in events
                          if e.get("voice") == target_voice
                          and e.get("kind") in ("note", "rest")]
        if not _target_events:
            self.status_bar.showMessage(
                f"La voce '{target_voice}' è completamente vuota. "
                f"Scegli un'altra voce o inserisci la nota manualmente.",
                6000)
            return

        # 3) Trova posizione
        result = self._find_insert_position_for_beat(
            text, target_voice, target_beat, events=events)
        if result is None:
            self.status_bar.showMessage(
                f"Voce '{target_voice}' non trovata.", 4000)
            return

        conflict = result.get("conflict_event")
        conflict_span = result.get("conflict_span")

        # 3b) In GNU LilyPond la durata si eredita: se identica all'ultima
        # scritta nella voce target, ometterla.
        _pref = result.get("prefix") or ""
        _rests = re.findall(r"[rRs](\d+\.*)(?:\*\d+)?", _pref)
        _m_own = re.search(r"(\d+\.*)(?:\s*)$", note_token)
        if _m_own:
            _own = _m_own.group(1)
            _drop = False
            if _rests:
                _drop = (_rests[-1] == _own)
            else:
                _pe = result.get("prev_event")
                if _pe is not None and source_event.get("duration") is not None:
                    _drop = abs(_pe["duration"] - source_event["duration"]) < 1e-6
            if _drop:
                note_token = note_token[:_m_own.start(1)] + note_token[_m_own.end(1):]

        is_split_rest = False
        if conflict is not None and conflict.get("kind") == "rest" and conflict_span is not None:
            c_start, c_end = conflict_span
            if text[c_end:c_end+1] == "*":
                j = c_end + 1
                while j < len(text) and text[j].isdigit():
                    j += 1
                c_end = j
            old_dur = conflict["duration"]
            offset = target_beat - conflict["timestamp"]
            note_dur = source_event["duration"]

            if offset >= -1e-6 and offset + note_dur <= old_dur + 1e-6:
                rest_token = text[c_start:c_end].strip()
                if "*" in rest_token:
                    try:
                        base_token, num_str = rest_token.split("*", 1)
                        num_measures = int(num_str)
                    except ValueError:
                        base_token, num_measures = rest_token, 1
                else:
                    base_token, num_measures = rest_token, 1

                base_dur_str = base_token[1:].strip() if len(base_token) > 1 else "1"
                # R = pausa multi-misura: ogni unita' E' una battuta intera.
                # r = pausa parziale: old_dur NON e' la lunghezza di battuta,
                # quindi nessun confine va emesso. La battuta resta intatta
                # perche' prima + nota + dopo == old_dur.
                _is_mm = base_token.lstrip().startswith("R")

                if not _is_mm:
                    _before = offset
                    _after = old_dur - offset - note_dur
                    _seq = []
                    if _before > 1e-6:
                        _seq.extend(self._gv_rest_tokens(_before))
                    _seq.append(note_token)
                    if _after > 1e-6:
                        _seq.extend(self._gv_rest_tokens(_after))
                    new_text = " ".join(_seq)
                else:
                    measure_dur = old_dur / num_measures
                    measure_idx = int(offset / measure_dur + 1e-6)
                    offset_in_measure = offset - measure_idx * measure_dur

                    if offset_in_measure + note_dur > measure_dur + 1e-6:
                        self.status_bar.showMessage(
                            f"Impossibile: la nota al beat {target_beat:.2f} supera la fine della misura.",
                            6000)
                        return

                    rem_in_measure = measure_dur - (offset_in_measure + note_dur)
                    rem_measures = num_measures - (measure_idx + 1)

                    def _fmt_R(n):
                        if n <= 0: return None
                        return f"R{base_dur_str}*{n}" if n > 1 else f"R{base_dur_str}"

                    parts = []
                    if measure_idx > 0:
                        parts.append(" ".join(self._gv_rest_tokens(measure_idx * measure_dur)) + " |\n  ")

                    measure_parts = []
                    if offset_in_measure > 1e-6:
                        measure_parts.extend(self._gv_rest_tokens(offset_in_measure))
                    measure_parts.append(note_token)
                    if rem_in_measure > 1e-6:
                        measure_parts.extend(self._gv_rest_tokens(rem_in_measure))
                    parts.append(" ".join(measure_parts) + " |\n  ")

                    if rem_measures > 0:
                        parts.append(_fmt_R(rem_measures))

                    new_text = "".join(parts).rstrip()
                insert_pos = c_start
                replace_span = (c_start, c_end)
                is_split_rest = True
                conflict = None

        # 4) Gestione conflitto
        _duration_fill = ""
        if conflict is not None and base_mode == "move":
            az = "Copia" if is_copy else "Sposta"
            self.status_bar.showMessage(
                f"Conflitto metrico al beat {target_beat:.2f} in "
                f"'{target_voice}': usa '{az} (sostituisci)' o "
                f"'{az} e unisci'.", 6000)
            return
        if conflict is not None and base_mode in ("replace", "merge"):
            _c_start = float(conflict.get("timestamp", 0))
            if abs(target_beat - _c_start) > 1e-6:
                self.status_bar.showMessage(
                    f"Impossibile: il beat {target_beat:.2f} cade dentro una "
                    f"nota che inizia al beat {_c_start:.2f} in "
                    f"'{target_voice}'. Scegli un beat al confine della nota "
                    f"o modifica manualmente.", 7000)
                return
        if conflict is not None and base_mode in ("replace", "merge"):
            _source_dur = float(source_event.get("duration") or 0.0)
            _conflict_dur = float(conflict.get("duration") or 0.0)
            if _source_dur > _conflict_dur + 1e-6:
                self.status_bar.showMessage(
                    "Impossibile: la nota sorgente e piu lunga della nota da sostituire o unire.",
                    7000)
                return
            if _source_dur < _conflict_dur - 1e-6:
                _duration_fill = " " + " ".join(
                    self._gv_rest_tokens(_conflict_dur - _source_dur))
        if conflict is not None and conflict_span is None:
            self.status_bar.showMessage(
                "Impossibile localizzare la nota in conflitto.", 4000)
            return

        # Costruisci il testo da inserire
        if is_split_rest:
            pass
        elif conflict is None:
            insert_pos = result["insert_pos"]
            if result.get("beyond_voice_end"):
                _has_rep = bool(
                    self._find_repeat_spans_in_voice(text, target_voice))
                if not _has_rep:
                    end_beat = float(result.get("last_event_end", 0.0))
                    self.status_bar.showMessage(
                        f"Impossibile: il beat {target_beat:.2f} supera la fine "
                        f"rilevata della voce '{target_voice}' (beat {end_beat:.2f}).",
                        6000,
                    )
                    return
            prefix = result["prefix"]
            sep_before = ""
            if insert_pos > 0 and text[insert_pos - 1] not in " \t\n{":
                sep_before = " "
            if insert_pos < len(text) and text[insert_pos] == "\\":
                sep_before = sep_before or " "
            sep_after = ""
            if insert_pos < len(text) and text[insert_pos] in "}\\ ":
                sep_after = " "
            elif insert_pos < len(text) and text[insert_pos] == "\\":
                sep_after = " "
            _trailing_fill = ""
            if result.get("next_event_coord") is None:
                _prev_ev = result.get("prev_event")
                _measure_beats = float(
                    (_prev_ev.get("measure_beats") if _prev_ev else None)
                    or source_event.get("measure_beats")
                    or 4.0
                )
                _end_beat = target_beat + float(source_event.get("duration") or 0)
                _offset = _end_beat % _measure_beats
                if _offset > 1e-6 and _measure_beats - _offset > 1e-6:
                    _trailing_fill = " " + self._build_measure_aligned_rests(
                        _measure_beats - _offset, _measure_beats, _offset)
            new_text = sep_before + prefix + note_token + _trailing_fill + sep_after
            replace_span = None
        else:
            # Sostituisci o unisci
            c_start, c_end = conflict_span
            old_tok = text[c_start:c_end]
            if base_mode == "replace":
                new_text = note_token
            elif base_mode == "merge":
                m_chord_old = re.match(r"^<([^>]+)>(\d*\.*)$", old_tok)
                if m_chord_old:
                    old_chord_body = m_chord_old.group(1)
                    old_chord_dur = m_chord_old.group(2) or ""
                else:
                    m_single_old = re.match(r"^(" + _tok_re + r")([\',]*)((?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*)(\d*\.*)$", old_tok)
                    if m_single_old:
                        old_chord_body = m_single_old.group(1) + (m_single_old.group(2) or "") + (m_single_old.group(3) or "")
                        old_chord_dur = m_single_old.group(4) or ""
                    else:
                        self.status_bar.showMessage("Impossibile parsare nota target.", 3000)
                        return
                _item_re = re.compile(r"(" + _tok_re + r")([\',]*)((?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*)")
                pitches_old = []
                _pos = 0
                while _pos < len(old_chord_body):
                    _m = _item_re.search(old_chord_body, _pos)
                    if not _m:
                        break
                    pitches_old.append((_m.group(1), _m.group(2) or "", _m.group(3) or ""))
                    _pos = _m.end()
                if not pitches_old:
                    self.status_bar.showMessage("Impossibile estrarre pitch dal target.", 3000)
                    return
                pitches_new = []
                m_single_new = re.match(r"^(" + _tok_re + r")([\',]*)((?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*)(\d*\.*)$", note_token)
                if m_single_new:
                    pitches_new.append((m_single_new.group(1), m_single_new.group(2) or "", m_single_new.group(3) or ""))
                    dur_new = m_single_new.group(4) or ""
                else:
                    m_chord_new = re.match(r"^<([^>]+)>(\d*\.*)$", note_token)
                    if m_chord_new:
                        _pos_new = 0
                        _body_new = m_chord_new.group(1)
                        while _pos_new < len(_body_new):
                            _mn = _item_re.search(_body_new, _pos_new)
                            if not _mn:
                                break
                            pitches_new.append((_mn.group(1), _mn.group(2) or "", _mn.group(3) or ""))
                            _pos_new = _mn.end()
                        dur_new = m_chord_new.group(2) or ""
                    else:
                        pitches_new.append((note_token, "", ""))
                        dur_new = ""
                if not pitches_new:
                    self.status_bar.showMessage("Impossibile estrarre pitch dalla sorgente.", 3000)
                    return
                if source_suffix and not whole_chord:
                    _p0, _m0, _s0 = pitches_new[0]
                    pitches_new[0] = (_p0, _m0, _s0 + source_suffix)
                dur_new += source_scaling
                pitch_new = pitches_new[0][0]
                O_new = self._compute_abs_octave_of_note(text, target_event, events=events)
                O_old_first = self._compute_abs_octave_of_note(text, conflict, events=events)
                old_abs_octaves = [O_old_first]
                _prev_p = pitches_old[0][0]
                _prev_o = O_old_first
                for _p, _m, _s in pitches_old[1:]:
                    _pc_cur = self._letter_index(_p, lang)
                    _pc_prev = self._letter_index(_prev_p, lang)
                    _diff = _pc_cur - _pc_prev
                    if _diff > 3:
                        _natural = _prev_o - 1
                    elif _diff < -3:
                        _natural = _prev_o + 1
                    else:
                        _natural = _prev_o
                    _abs_o = _natural + _m.count("'") - _m.count(",")
                    old_abs_octaves.append(_abs_o)
                    _prev_p = _p
                    _prev_o = _abs_o
                new_body_parts = [_p + _m + _s for _p, _m, _s in pitches_new]
                _prev_p = pitches_new[0][0]
                _prev_o = O_new
                for _p, _m, _s in pitches_new[1:]:
                    _pc_cur = self._letter_index(_p, lang)
                    _pc_prev = self._letter_index(_prev_p, lang)
                    _diff = _pc_cur - _pc_prev
                    if _diff > 3:
                        _natural = _prev_o - 1
                    elif _diff < -3:
                        _natural = _prev_o + 1
                    else:
                        _natural = _prev_o
                    _prev_o = _natural + _m.count("'") - _m.count(",")
                    _prev_p = _p
                for (_p, _m_old, _s_old), _target_abs_o in zip(pitches_old, old_abs_octaves):
                    _pc_cur = self._letter_index(_p, lang)
                    _pc_prev = self._letter_index(_prev_p, lang)
                    _diff = _pc_cur - _pc_prev
                    if _diff > 3:
                        _natural = _prev_o - 1
                    elif _diff < -3:
                        _natural = _prev_o + 1
                    else:
                        _natural = _prev_o
                    _delta = _target_abs_o - _natural
                    if _delta > 0:
                        _new_marks = "'" * _delta
                    elif _delta < 0:
                        _new_marks = "," * (-_delta)
                    else:
                        _new_marks = ""
                    new_body_parts.append(_p + _new_marks + _s_old)
                    _prev_p = _p
                    _prev_o = _target_abs_o
                new_body = " ".join(new_body_parts)
                final_dur = dur_new or old_chord_dur or "4"
                new_text = f"<{new_body}>{final_dur}"
                if whole_chord and source_suffix:
                    new_text += source_suffix

            else:
                self.status_bar.showMessage("Modalita' non valida.", 3000)
                return
            if _duration_fill:
                new_text += _duration_fill
            insert_pos = c_start
            replace_span = (c_start, c_end)

        def _snap_out_of_backslash_cmd(pos, prefer="start"):
            if pos is None or pos <= 0 or pos >= len(text):
                return pos
            # Cerca eventuale backslash entro gli ultimi 32 caratteri
            left = max(0, pos - 32)
            chunk = text[left:pos]
            m_bs = re.search(r"\\([A-Za-z]*)$", chunk)
            if not m_bs:
                return pos
            cmd_start = left + m_bs.start()
            cmd_end = cmd_start + 1
            while cmd_end < len(text) and text[cmd_end].isalpha():
                cmd_end += 1
            if cmd_start < pos < cmd_end:
                return cmd_start if prefer == "start" else cmd_end
            return pos

        if insert_pos is not None:
            insert_pos = _snap_out_of_backslash_cmd(insert_pos, prefer="start")
        if replace_span is not None:
            _rs0 = _snap_out_of_backslash_cmd(replace_span[0], prefer="start")
            _rs1 = _snap_out_of_backslash_cmd(replace_span[1], prefer="end")
            replace_span = (_rs0, _rs1)
            # Ri-sincronizza lo span sul token vero: il parser puo' dare
            # un col off-by-1 quando il testo e' stato appena modificato
            # (es. prefix di riempimento). Cerchiamo il token reale
            # vicino all'offset calcolato e usiamo quello.
            _kind = conflict.get("kind") if conflict else None
            _pat = None
            if _kind == "rest":
                _pat = re.compile(r"(?<![\\\-])[rRs][\',]*\d*\.*(?:\*\d+)?")
            elif _kind == "note":
                _pat = re.compile(
                    r"(?<![\\\-])(?:" + pitch.note_token_re(lang)
                    + r")[\',]*\d*\.*")
            if _pat is not None:
                _scan_lo = max(0, _rs0 - 4)
                _scan_hi = min(len(text), _rs1 + 4)
                _m = _pat.search(text, _scan_lo, _scan_hi)
                _is_chord_span = text[_rs0:_rs0 + 1] == "<"
                if _m is not None and not _is_chord_span and _m.start() < _rs1 and _m.end() > _rs0:
                    replace_span = (_m.start(), _m.end())
                    insert_pos = _m.start()
            if conflict is not None:
                insert_pos = replace_span[0]

        _cf_beat = (conflict.get("timestamp") if conflict else None)
        _cf_dur = (conflict.get("duration") if conflict else None)
        _cf_meas = (conflict.get("measure") if conflict else None)

        # 5) PRE-EDIT: snapshot voci target + nuovi target assoluti
        src_abs_oct = self._compute_abs_octave_of_note(
            text, octave_event, events=events)

        tgt_events_snap = sorted(
            [e for e in events
             if e.get("voice") == target_voice and e.get("kind") == "note"],
            key=lambda e: e["timestamp"])
        tgt_oct_snap = []
        for e in tgt_events_snap:
            try:
                tgt_oct_snap.append(
                    self._compute_abs_octave_of_note(text, e, events=events))
            except Exception:
                tgt_oct_snap.append(4)

        new_target_octs = None
        if conflict is not None:
            c_idx = None
            for i, e in enumerate(tgt_events_snap):
                if (e["line"] == conflict["line"]
                        and e["col"] == conflict["col"]):
                    c_idx = i
                    break
            if c_idx is not None:
                if base_mode == "replace":
                    new_target_octs = list(tgt_oct_snap)
                    new_target_octs[c_idx] = src_abs_oct
                elif base_mode == "merge":
                    # Il parser conta <c' g>4 come UN solo evento,
                    # quindi il merge NON aggiunge un target: sostituisce
                    # l'ottava all'indice del conflitto (la sorgente
                    # diventa la prima nota dell'accordo).
                    new_target_octs = list(tgt_oct_snap)
                    new_target_octs[c_idx] = src_abs_oct
        else:
            ins_idx = None
            if is_split_rest:
                ins_idx = 0
                for i, e in enumerate(tgt_events_snap):
                    if e["timestamp"] < target_beat - 1e-6:
                        ins_idx = i + 1
                    else:
                        break
            else:
                next_coord = result.get("next_event_coord")
                if next_coord is not None:
                    for i, e in enumerate(tgt_events_snap):
                        if (e["line"], e["col"]) == next_coord:
                            ins_idx = i
                            break
            if ins_idx is None:
                ins_idx = len(tgt_oct_snap)
            new_target_octs = (tgt_oct_snap[:ins_idx]
                               + [src_abs_oct]
                               + tgt_oct_snap[ins_idx:])

        # 5b) PRE-EDIT voce source: snapshot senza la nota spostata
        # (dopo l'edit la nota sara' un r4, quindi il numero di eventi
        #  di tipo "note" della source cala di 1).
        source_voice = source_event.get("voice")
        src_new_octs = None
        if not is_copy and source_voice and source_voice != target_voice:
            src_events_snap = sorted(
                [e for e in events
                 if (e.get("voice") == source_voice
                     and e.get("kind") == "note")],
                key=lambda e: e["timestamp"])
            src_oct_snap = []
            for e in src_events_snap:
                try:
                    src_oct_snap.append(
                        self._compute_abs_octave_of_note(text, e, events=events))
                except Exception:
                    src_oct_snap.append(4)
            src_idx = None
            for i, e in enumerate(src_events_snap):
                if (e["line"] == source_event["line"]
                        and e["col"] == source_event["col"]):
                    src_idx = i
                    break
            if src_idx is not None:
                if chord_is_multi and not whole_chord and chord_full_start is not None:
                    _body_rel_s = max(0, chord_item_start_in_line - (chord_full_start + 1))
                    _body_rel_e = max(_body_rel_s, chord_item_end_in_line - (chord_full_start + 1))
                    _rem_check = " ".join(
                        (chord_body[:_body_rel_s] + chord_body[_body_rel_e:]).split()
                    )
                    if _rem_check:
                        src_new_octs = list(src_oct_snap)
                        _positions_se = source_event.get("chord_positions") or []
                        _moved_pi = None
                        for _pi, _ppt in enumerate(_positions_se):
                            _pl, _pc = _ppt
                            if (_pl == line + 1
                                    and _pc == chord_item_start_in_line + 1):
                                _moved_pi = _pi
                                break
                        if (_moved_pi is not None
                                and _moved_pi == 0
                                and len(_positions_se) > 1):
                            _npl, _npc = _positions_se[1]
                            _new_first_ev = {
                                "line": _npl,
                                "col": _npc,
                                "voice": source_event.get("voice"),
                                "kind": "note",
                            }
                            try:
                                _nf_abs = self._compute_abs_octave_of_note(
                                    text, _new_first_ev, events=events)
                                src_new_octs[src_idx] = _nf_abs
                            except Exception:
                                pass
                    else:
                        src_new_octs = (src_oct_snap[:src_idx]
                                        + src_oct_snap[src_idx + 1:])
                else:
                    src_new_octs = (src_oct_snap[:src_idx]
                                    + src_oct_snap[src_idx + 1:])

        next_marks_fix = None
        _pre_edit_text = text
        _bad_chord_pat = re.compile(r"<<|<[^>]*\b[rRs][0-9]")
        _bad_chord_before = len(_bad_chord_pat.findall(_pre_edit_text))
        _move_failed = False

        # 6) Applica modifiche (in ordine decrescente di offset)
        cursor = editor.textCursor()
        cursor.beginEditBlock()
        try:
            ops = []
            # a) modifica al target (insert o replace)
            if replace_span is not None:
                ops.append(("replace", insert_pos, replace_span[1], new_text))
            else:
                ops.append(("insert", insert_pos, None, new_text))
            # b) modifica alla sorgente (rimuovi nota da accordo o sostituisci con pausa)
            if not is_copy:
                if chord_is_multi and not whole_chord and chord_full_start is not None and chord_full_end is not None:
                    _full_start = line_start + chord_full_start
                    _full_end = line_start + chord_full_end
                    _body_s = max(0, chord_item_start_in_line - (chord_full_start + 1))
                    _body_e = max(_body_s, chord_item_end_in_line - (chord_full_start + 1))
                    _rem_body = self._recalc_chord_residual_marks(
                        text, events,
                        chord_start_line0 if chord_multiline else line,
                        chord_start_col0 if chord_multiline else chord_full_start,
                        chord_body, _body_s, _body_e,
                        source_event.get("voice"), lang,
                        pitch_positions=(source_event.get("chord_positions")
                                         if chord_multiline else None))
                    _chord_dur = _eff_dur
                    _chord_replacement = (
                        f"<{_rem_body}>{_chord_dur}" if _rem_body else rest_text
                    )
                    ops.append(("replace", _full_start, _full_end, _chord_replacement))
                else:
                    ops.append(("replace", src_pos, src_end, rest_text))
            # c) modifica marks prima nota successiva (se c'e')
            if next_marks_fix is not None:
                p1, p2, txt = next_marks_fix
                ops.append(("replace", p1, p2, txt))
            def _snap_doc_pos(doc_text, pos, prefer="start"):
                if pos is None or pos <= 0 or pos >= len(doc_text):
                    return pos
                left = max(0, pos - 32)
                m_bs = re.search(r"\\([A-Za-z]*)$", doc_text[left:pos])
                if not m_bs:
                    return pos
                cmd_start = left + m_bs.start()
                cmd_end = cmd_start + 1
                while cmd_end < len(doc_text) and doc_text[cmd_end].isalpha():
                    cmd_end += 1
                if cmd_start < pos < cmd_end:
                    return cmd_start if prefer == "start" else cmd_end
                return pos

            ops.sort(
                key=lambda x: (
                    -x[1],
                    0 if x[0] == "replace" else 1,
                    -(x[2] if x[2] is not None else x[1]),
                )
            )
            _cur_doc_text = editor.toPlainText()
            for kind, p1, p2, txt in ops:
                p1 = _snap_doc_pos(_cur_doc_text, p1, prefer="start")
                if p2 is not None:
                    p2 = _snap_doc_pos(_cur_doc_text, p2, prefer="end")
                c = QTextCursor(editor.document())
                c.setPosition(p1)
                if p2 is not None:
                    c.setPosition(p2, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(txt)

            # 7) Rebuild completo dei marks della voce target
            # (dentro lo stesso edit block, per undo atomico).
            # In modalita' bulk (skip_rebuild=True) accumulo gli octs
            # finali per voce e lascio al chiamante il rebuild finale.
            _rebuild_results = []
            if new_target_octs is not None:
                targets_seq = [("c", o) for o in new_target_octs]
                _rebuild_results.append(self._rebuild_voice_marks(
                    editor, target_voice, targets_seq,
                    own_edit_block=False))
            if src_new_octs is not None:
                targets_seq_src = [("c", o) for o in src_new_octs]
                _rebuild_results.append(self._rebuild_voice_marks(
                    editor, source_voice, targets_seq_src,
                    own_edit_block=False))
            _bad_chord_after = len(_bad_chord_pat.findall(editor.toPlainText()))
            if -1 in _rebuild_results or _bad_chord_after > _bad_chord_before:
                _move_failed = True
                _restore = QTextCursor(editor.document())
                _restore.select(QTextCursor.SelectionType.Document)
                _restore.insertText(_pre_edit_text)
        finally:
            cursor.endEditBlock()

        if _move_failed:
            self.status_bar.showMessage(
                "Operazione annullata: il risultato non era coerente.",
                6000)
            return False
        editor.setFocus()
        mode_label = {
            "move": "spostata", "copy": "copiata",
            "replace": "spostata (sostituita)", "copy_replace": "copiata (sostituita)",
            "merge": "spostata e unita", "copy_merge": "copiata e unita"
        }.get(mode, "spostata")
        self.status_bar.showMessage(
            f"Nota {mode_label} in '{target_voice}' al beat {target_beat:.2f}.",
            4000)

        try:
            cur_ab = editor.textCursor()
            cur_ab.beginEditBlock()
            try:
                self._autobar_after_move(editor, target_voice, target_beat,
                                          events_shared=None)
                if not getattr(self, '_in_bulk_move', False):
                    voci_toccate = [target_voice]
                    if not is_copy and source_voice:
                        voci_toccate.append(source_voice)
                    self._ensure_bar_checks_in_voices(
                        editor, voci_toccate)
                    self._format_voices_one_measure_per_line(
                        editor, voci_toccate)
            finally:
                cur_ab.endEditBlock()
        except Exception:
            pass

        if not getattr(self, '_in_bulk_move', False):
            self._trigger_autocompile_after_move()

    def _move_rest_source_to_voice(self, editor, source_event,
                                    target_voice, mode, events):
        """Sposta/Copia una PAUSA sorgente nella voce target.
        La sorgente viene rimossa (con trim dello spazio adiacente),
        la pausa viene inserita al beat corrispondente nella target."""
        import re
        from PyQt6.QtGui import QTextCursor

        is_copy = mode.startswith("copy")
        text = editor.toPlainText()
        lines = text.split("\n")
        ln = source_event["line"] - 1
        if ln < 0 or ln >= len(lines):
            self.status_bar.showMessage("Pausa sorgente fuori range.", 3000)
            return
        line_text = lines[ln]
        rest_pat = re.compile(r"(?<![\\\-A-Za-z])[rRs][\',]*\d*\.*(?:\*\d+)?")
        m = None
        src_col = max(0, source_event["col"] - 1)
        for mm in rest_pat.finditer(line_text):
            if mm.start() <= src_col <= mm.end():
                m = mm
                break
        if m is None:
            self.status_bar.showMessage("Pausa sorgente non localizzata.", 3000)
            return
        rest_token = m.group(0)
        if mode in ("merge", "copy_merge"):
            self.status_bar.showMessage(
                "Una pausa non si puo unire a una nota: usa sostituisci.",
                5000)
            return
        _rest_m = re.match(r"^([rRs])[\',]*(\d+\.*)?(\*\d+(?:/\d+)?)?$", rest_token)
        _actual_dur = float(source_event.get("duration") or 0.0)
        if _rest_m and _actual_dur > 0:
            _letter = _rest_m.group(1)
            _dur = _rest_m.group(2) or self._beats_to_lily_length(_actual_dur)
            _scaling = _rest_m.group(3) or ""
            _m_dur = re.match(r"^(\d+)(\.*)$", _dur)
            if _m_dur:
                _written = (4.0 / int(_m_dur.group(1))) * (2.0 - (0.5 ** len(_m_dur.group(2))))
                if _scaling:
                    _sc = _scaling[1:].split("/")
                    _written *= int(_sc[0]) / (int(_sc[1]) if len(_sc) > 1 else 1)
                _ratio = _actual_dur / _written
                if abs(_ratio - 1.0) > 1e-6:
                    from fractions import Fraction
                    _frac = Fraction(_ratio).limit_denominator(64)
                    _extra = "*" + str(_frac.numerator)
                    if _frac.denominator == 1:
                        pass
                    else:
                        _extra += "/" + str(_frac.denominator)
                    _scaling += _extra
            rest_token = _letter + _dur + _scaling
            spacer_token = "s" + _dur + _scaling
        else:
            spacer_token = "s" + self._beats_to_lily_length(_actual_dur)

        source_voice = source_event.get("voice")
        target_beat = source_event["timestamp"]

        result = self._find_insert_position_for_beat(
            text, target_voice, target_beat, events=events)
        if result is None:
            self.status_bar.showMessage(
                f"Voce '{target_voice}' non trovata.", 4000)
            return
        if result.get("beyond_voice_end"):
            self.status_bar.showMessage(
                f"Beat {target_beat:.2f} oltre fine voce '{target_voice}'.",
                6000)
            return
        conflict = result.get("conflict_event")
        conflict_span = result.get("conflict_span")

        if conflict is not None:
            if mode in ("replace", "copy_replace") and conflict_span:
                _source_dur = float(source_event.get("duration") or 0.0)
                _conflict_dur = float(conflict.get("duration") or 0.0)
                if _source_dur > _conflict_dur + 1e-6:
                    self.status_bar.showMessage(
                        "Impossibile: la pausa sorgente e piu lunga della nota da sostituire.",
                        7000)
                    return
                insert_pos = conflict_span[0]
                replace_span = conflict_span
                replace_payload = rest_token
                if _source_dur < _conflict_dur - 1e-6:
                    replace_payload += " " + " ".join(
                        self._gv_rest_tokens(_conflict_dur - _source_dur))
            else:
                self.status_bar.showMessage(
                    "Conflitto: usa sostituisci o sposta/copia altrove.", 5000)
                return
        else:
            insert_pos = result["insert_pos"]
            prefix = result.get("prefix") or ""
            sep_before = ""
            if insert_pos > 0 and text[insert_pos - 1] not in " \t\n{":
                sep_before = " "
            sep_after = ""
            if insert_pos < len(text) and text[insert_pos] in "}\\ |":
                sep_after = " "
            insert_payload = sep_before + prefix + rest_token + sep_after
            replace_span = None

        cursor = editor.textCursor()
        cursor.beginEditBlock()
        try:
            ops = []
            if replace_span is not None:
                ops.append(("replace", insert_pos, replace_span[1], replace_payload))
            else:
                ops.append(("insert", insert_pos, None, insert_payload))
            if not is_copy and source_voice and source_voice != target_voice:
                line_start = sum(len(l) + 1 for l in lines[:ln])
                remove_start = line_start + m.start()
                remove_end = line_start + m.end()
                ops.append(("replace", remove_start, remove_end, spacer_token))
            ops.sort(key=lambda x: -x[1])
            for kind, p1, p2, txt in ops:
                c = QTextCursor(editor.document())
                c.setPosition(p1)
                if p2 is not None:
                    c.setPosition(p2, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(txt)
        finally:
            cursor.endEditBlock()

        verb = "copiata" if is_copy else "spostata"
        self.status_bar.showMessage(
            f"Pausa {verb} in '{target_voice}' al beat {target_beat:.2f}.",
            4000)

        try:
            cur_ab = editor.textCursor()
            cur_ab.beginEditBlock()
            try:
                self._autobar_after_move(editor, target_voice, target_beat,
                                          events_shared=None)
                if not getattr(self, '_in_bulk_move', False):
                    voci_toccate = [target_voice]
                    if not is_copy and source_voice:
                        voci_toccate.append(source_voice)
                    self._ensure_bar_checks_in_voices(
                        editor, voci_toccate)
                    self._format_voices_one_measure_per_line(
                        editor, voci_toccate)
            finally:
                cur_ab.endEditBlock()
        except Exception:
            pass

        if not getattr(self, '_in_bulk_move', False):
            self._trigger_autocompile_after_move()

    def _trigger_autocompile_after_move(self):
        """Forza l'autocompilazione dopo uno spostamento/copia nota,
        cosi' i link point&click del PDF non restano stale.
        Usa lo stesso flusso di _on_idle_timeout (autosave + dirty
        check + compile queue), ma con intervallo 0 per non aspettare
        i 30s di default."""
        try:
            self._autosave_tick()
        except Exception:
            pass
        try:
            if hasattr(self, 'pdf_viewer') and self.pdf_viewer is not None:
                self.pdf_viewer.invalidate_cache()
        except Exception:
            pass
        if getattr(self, '_idle_timer', None) is not None:
            self._idle_timer.start(0)

    def _max_chord_pitches_in_selection(self, text, sel_start, sel_end):
        """Numero massimo di note in un accordo <...> dentro la selezione.
        Ritorna 0 se non ce ne sono di multi-nota."""
        from .ly_parser import parse_text
        if not text or sel_start >= sel_end:
            return 0
        try:
            events = parse_text(text)
        except Exception:
            return 0
        text_lines = text.split("\n")
        max_p = 0
        for e in events:
            if e.get("kind") != "note":
                continue
            positions = e.get("chord_positions") or []
            pitches_here = e.get("pitches") or []
            if len(pitches_here) <= 1 or len(positions) != len(pitches_here):
                continue
            bl, bc = positions[0]
            bl_0 = (bl or 1) - 1
            bc_0 = (bc or 1) - 1
            if bl_0 < 0 or bl_0 >= len(text_lines):
                continue
            offset = sum(len(l) + 1 for l in text_lines[:bl_0]) + bc_0
            if offset < sel_start or offset >= sel_end:
                continue
            if len(pitches_here) > max_p:
                max_p = len(pitches_here)
        return max_p

    def _count_notes_in_selection(self, text, sel_start, sel_end):
        """Conta le note (kind='note') con inizio dentro la selezione."""
        from .ly_parser import parse_text
        if not text or sel_start >= sel_end:
            return 0
        try:
            events = parse_text(text)
        except Exception:
            return 0
        lines = text.split("\n")
        n = 0
        for e in events:
            if e.get("kind") not in ("note", "rest"):
                continue
            line = (e.get("line") or 1) - 1
            col = (e.get("col") or 1) - 1
            if line < 0 or line >= len(lines):
                continue
            offset = sum(len(l) + 1 for l in lines[:line]) + col
            if sel_start <= offset < sel_end:
                n += 1
        return n

    def _bulk_move_notes_selection(self, editor, sel_start, sel_end,
                                    target_voice, mode="move",
                                    source_voice=None):
        """Wrapper UI per spostare/copiare TUTTE le note della selezione."""
        ok, fail, skipped = self._move_selection_notes_to_voice(
            editor, sel_start, sel_end, target_voice, mode=mode,
            source_voice=source_voice)
        if ok:
            voci_toccate = [target_voice]
            if source_voice and not mode.startswith("copy"):
                voci_toccate.append(source_voice)
            self._ensure_bar_checks_in_voices(editor, voci_toccate)
            self._format_voices_one_measure_per_line(editor, voci_toccate)
        verb = {
            "move": "spostati",
            "copy": "copiati",
            "replace": "spostati (sostituiti)",
            "copy_replace": "copiati (sostituiti)",
            "merge": "spostati (uniti)",
            "copy_merge": "copiati (uniti)",
        }.get(mode, "processati")
        msg = f"{ok} eventi {verb} in '{target_voice}'"
        if fail:
            msg += f" ({fail} fallite)"
        if skipped:
            msg += f", {skipped} saltate"
        self.status_bar.showMessage(msg, 5000)

    def _move_selection_notes_to_voice(
            self, editor, sel_start, sel_end, target_voice, mode="move",
            source_voice=None):
        """Sposta/Copia TUTTE le note (kind='note') della selezione
        nella voce target, elaborandole in ordine di beat crescente."""
        import re
        from .ly_parser import parse_text

        if sel_start >= sel_end:
            return (0, 0, 0)
        text0 = editor.toPlainText()
        lines0 = text0.split("\n")
        try:
            events0 = parse_text(text0)
        except Exception:
            return (0, 0, 0)
        specs = []
        for e in events0:
            if e.get("kind") not in ("note", "rest"):
                continue
            v = e.get("voice")
            if v is None or v == target_voice:
                continue
            if source_voice is not None and v != source_voice:
                continue
            line = (e.get("line") or 1) - 1
            col = (e.get("col") or 1) - 1
            if line < 0 or line >= len(lines0):
                continue
            offset = sum(len(l) + 1 for l in lines0[:line]) + col
            if offset < sel_start or offset >= sel_end:
                continue
            specs.append((offset, v, float(e.get("timestamp") or 0),
                          e.get("kind"), tuple(e.get("pitches") or ()),
                          round(float(e.get("duration") or 0), 6), 0))
        if not specs:
            return (0, 0, 0)
        specs.sort(key=lambda x: (x[2], x[0]))
        _seen = {}
        _numbered = []
        for _spec in specs:
            _key = _spec[1:]
            _occ = _seen.get(_key, 0)
            _seen[_key] = _occ + 1
            _numbered.append(_spec[:6] + (_occ,))
        specs = _numbered
        bad_pattern = re.compile(r"<[^>]*\b[rRs][0-9]")
        ok = 0
        fail = 0
        skipped = 0
        _initial_bad = len(bad_pattern.findall(text0))
        _consumed = {}
        _prev = getattr(self, '_in_bulk_move', False)
        self._in_bulk_move = True
        try:
            for orig_offset, want_voice, ts, want_kind, want_pitches, want_dur, occurrence in specs:
                text = editor.toPlainText()
                if len(bad_pattern.findall(text)) > _initial_bad:
                    editor.setPlainText(text0)
                    return (0, len(specs), skipped)
                try:
                    events = parse_text(text)
                except Exception:
                    fail += 1
                    break
                candidates = []
                for e in events:
                    if e.get("kind") != want_kind:
                        continue
                    if e.get("voice") != want_voice:
                        continue
                    if abs(float(e.get("timestamp") or 0) - ts) > 1e-3:
                        continue
                    if tuple(e.get("pitches") or ()) != want_pitches:
                        continue
                    if abs(float(e.get("duration") or 0) - want_dur) > 1e-6:
                        continue
                    candidates.append(e)
                _identity = (want_voice, ts, want_kind, want_pitches, want_dur, occurrence)
                _effective = occurrence - _consumed.get(_identity, 0)
                if _effective < 0 or _effective >= len(candidates):
                    skipped += 1
                    continue
                found = candidates[_effective]
                if want_kind == "rest" and any(
                        e.get("voice") == target_voice
                        and e.get("kind") == "rest"
                        and abs(float(e.get("timestamp") or 0) - ts) <= 1e-3
                        and abs(float(e.get("duration") or 0) - want_dur) <= 1e-6
                        for e in events):
                    skipped += 1
                    continue
                bl_p = (found.get("line") or 1) - 1
                bc_p = (found.get("col") or 1) - 1
                pre = text
                try:
                    self._move_note_to_voice(
                        editor, bl_p, bc_p, target_voice,
                        mode=mode, events=events,
                        whole_chord=len(want_pitches) > 1)
                except Exception:
                    editor.setPlainText(text0)
                    return (0, len(specs), skipped)
                if editor.toPlainText() == pre:
                    fail += 1
                    continue
                if len(bad_pattern.findall(editor.toPlainText())) > _initial_bad:
                    editor.setPlainText(text0)
                    return (0, len(specs), skipped)
                if not mode.startswith("copy"):
                    _consumed[_identity] = _consumed.get(_identity, 0) + 1
                ok += 1
        finally:
            self._in_bulk_move = _prev
        return (ok, fail, skipped)

    def _bulk_move_bottom(self, editor, sel_start, sel_end,
                          target_voice, mode="move", position=0,
                          source_voice=None):
        """Wrapper UI: chiama il motore bulk e mostra un riepilogo."""
        ok, fail, skipped = self._move_selection_bottom_notes_to_voice(
            editor, sel_start, sel_end, target_voice, mode=mode,
            position=position, source_voice=source_voice)
        if ok:
            voci_toccate = [target_voice]
            if source_voice and mode == "move":
                voci_toccate.append(source_voice)
            self._ensure_bar_checks_in_voices(editor, voci_toccate)
            self._format_voices_one_measure_per_line(editor, voci_toccate)
        verb = "spostate" if mode == "move" else "copiate"
        if position == 0:
            pos_lbl = "gravi (1a)"
        elif position == -1:
            pos_lbl = "acute (ultima)"
        else:
            pos_lbl = f"{position + 1}a"
        msg = f"{ok} note {pos_lbl} {verb} in '{target_voice}'"
        if fail:
            msg += f" ({fail} fallite)"
        if skipped:
            msg += f", {skipped} saltate (accordo corto)"
        self.status_bar.showMessage(msg, 5000)

    def _move_selection_bottom_notes_to_voice(
            self, editor, sel_start, sel_end, target_voice, mode="move",
            position=0, source_voice=None):
        """Per ogni accordo <...> multi-nota della selezione, estrae la
        nota all'indice `position` (0 = 1a, 1 = 2a, ..., -1 = ultima)
        e la sposta/copia nella voce target.

        Strategia: pre-scansione + processamento in ORDINE DECRESCENTE
        di offset. Le modifiche a offset alti non spostano gli offset
        bassi (che restano invariati nel testo), quindi ogni accordo
        e' processato esattamente una volta.

        Ritorna (ok, fail, skipped)."""
        import re
        from .ly_parser import parse_text

        if sel_start >= sel_end:
            return (0, 0, 0)

        text0 = editor.toPlainText()
        lines0 = text0.split("\n")
        try:
            events0 = parse_text(text0)
        except Exception:
            return (0, 0, 0)

        chord_specs = []
        skipped = 0
        for e in events0:
            if e.get("kind") != "note":
                continue
            if e.get("voice") is None or e.get("voice") == target_voice:
                continue
            if source_voice is not None and e.get("voice") != source_voice:
                continue
            positions = e.get("chord_positions") or []
            pitches = e.get("pitches") or []
            if len(pitches) <= 1 or len(positions) != len(pitches):
                continue
            bl, bc = positions[0]
            bl_0 = (bl or 1) - 1
            bc_0 = (bc or 1) - 1
            if bl_0 < 0 or bl_0 >= len(lines0):
                continue
            offset = sum(len(l) + 1 for l in lines0[:bl_0]) + bc_0
            if offset < sel_start or offset >= sel_end:
                continue
            if position == -1:
                pick_idx = len(pitches) - 1
            else:
                pick_idx = position
            if pick_idx < 0 or pick_idx >= len(positions):
                skipped += 1
                continue
            chord_specs.append((offset, e.get("voice"), pick_idx,
                                float(e.get("timestamp") or 0),
                                tuple(pitches),
                                round(float(e.get("duration") or 0), 6), 0))

        if not chord_specs:
            return (0, 0, skipped)

        # Ordina per beat CRESCENTE: le note si accumulano in ordine
        # temporale corretto anche quando il target voice ha un gap.
        chord_specs.sort(key=lambda x: (x[3], x[0]))
        _seen = {}
        _numbered = []
        for _spec in chord_specs:
            _key = _spec[1:]
            _occ = _seen.get(_key, 0)
            _seen[_key] = _occ + 1
            _numbered.append(_spec[:6] + (_occ,))
        chord_specs = _numbered

        bad_pattern = re.compile(r"<[^>]*\b[rRs][0-9]")
        _initial_bad = len(bad_pattern.findall(text0))
        _consumed = {}
        ok = 0
        fail = 0

        _prev_bulk = getattr(self, '_in_bulk_move', False)
        self._in_bulk_move = True
        try:
         for orig_offset, want_voice, pick_idx, _ts, want_pitches, want_dur, occurrence in chord_specs:
            text = editor.toPlainText()
            if len(bad_pattern.findall(text)) > _initial_bad:
                editor.setPlainText(text0)
                return (0, len(chord_specs), skipped)
            try:
                events = parse_text(text)
            except Exception:
                fail += 1
                break
            lines = text.split("\n")

            candidates = []
            for e in events:
                if e.get("kind") != "note":
                    continue
                if e.get("voice") != want_voice:
                    continue
                if abs(float(e.get("timestamp") or 0) - _ts) > 1e-3:
                    continue
                positions = e.get("chord_positions") or []
                pitches = e.get("pitches") or []
                if tuple(pitches) != want_pitches:
                    continue
                if abs(float(e.get("duration") or 0) - want_dur) > 1e-6:
                    continue
                if len(positions) != len(pitches):
                    continue
                candidates.append((e, positions, pitches))
            _identity = (want_voice, pick_idx, _ts, want_pitches, want_dur, occurrence)
            _effective = occurrence - _consumed.get(_identity, 0)
            if _effective < 0 or _effective >= len(candidates):
                skipped += 1
                continue
            found = candidates[_effective]
            _e, positions, pitches = found
            if pick_idx >= len(positions):
                skipped += 1
                continue
            bl, bc = positions[pick_idx]
            bl_p = (bl or 1) - 1
            bc_p = (bc or 1) - 1

            pre_text = text
            try:
                self._move_note_to_voice(
                    editor, bl_p, bc_p, target_voice, mode=mode,
                    events=events)
            except Exception:
                editor.setPlainText(text0)
                return (0, len(chord_specs), skipped)
            post_text = editor.toPlainText()
            if post_text == pre_text:
                fail += 1
                continue
            if len(bad_pattern.findall(post_text)) > _initial_bad:
                editor.setPlainText(text0)
                return (0, len(chord_specs), skipped)
            if mode == "move":
                _consumed[_identity] = _consumed.get(_identity, 0) + 1
            ok += 1
        finally:
            self._in_bulk_move = _prev_bulk

        return (ok, fail, skipped)

    def _recalc_chord_residual_marks(
            self, text, events, line, chord_start_col,
            chord_body, body_s, body_e, source_voice, lang,
            pitch_positions=None):
        """Dato un accordo <...> in una voce, ricalcola i marks delle
        note residue dopo la rimozione della nota in [body_s, body_e).
        Mantiene le ottave assolute originali delle note residue."""
        import re
        item_pat = re.compile(
            r"(" + pitch.note_token_re(lang) + r")([\',]*)"
            r"((?:~|\\[()\[\]]|-[^\s>]+|\^[^\s>]+|_[^\s>]+|\\\w+)*)")
        items = list(item_pat.finditer(chord_body))
        if not items:
            return " ".join(
                (chord_body[:body_s] + chord_body[body_e:]).split())

        orig_abs = []
        for _idx, im in enumerate(items):
            if pitch_positions and _idx < len(pitch_positions):
                _p_line, _p_col = pitch_positions[_idx]
            else:
                _p_line = line + 1
                _p_col = chord_start_col + im.start() + 2
            ev = {
                "line": _p_line,
                "col": _p_col,
                "voice": source_voice,
                "kind": "note",
            }
            try:
                orig_abs.append(self._compute_abs_octave_of_note(
                    text, ev, events=events))
            except Exception:
                orig_abs.append(4)

        extracted_idx = None
        for idx, im in enumerate(items):
            if im.start() <= body_s < im.end() or body_s <= im.start() < body_e:
                extracted_idx = idx
                break

        prev_pc = None
        prev_oct = None
        for e in sorted(events, key=lambda e: (e.get("line", 0), e.get("col", 0))):
            if (e.get("voice") == source_voice
                    and e.get("kind") == "note"
                    and (e.get("line") or 0, e.get("col") or 0)
                    < (line + 1, chord_start_col + 1)):
                try:
                    pa = self._compute_abs_octave_of_note(
                        text, e, events=events)
                    pc = self._letter_index(e.get("text") or "c", lang)
                    prev_pc = pc
                    prev_oct = pa
                except Exception:
                    pass
        if prev_pc is None:
            rel = self._voice_relative_info(text, source_voice, lang=lang)
            if rel:
                prev_pc = self._letter_index(rel[0], lang)
                prev_oct = rel[1]
            else:
                prev_pc = self._letter_index("c", lang)
                prev_oct = 4

        parts = []
        for idx, im in enumerate(items):
            if idx == extracted_idx:
                continue
            p_text = im.group(1)
            p_suffix = im.group(3) or ""
            pc = self._letter_index(p_text, lang)
            diff = pc - prev_pc
            if diff > 3:
                nat_oct = prev_oct - 1
            elif diff < -3:
                nat_oct = prev_oct + 1
            else:
                nat_oct = prev_oct
            target_abs = orig_abs[idx]
            delta = target_abs - nat_oct
            if delta > 0:
                marks = "'" * delta
            elif delta < 0:
                marks = "," * (-delta)
            else:
                marks = ""
            parts.append(p_text + marks + p_suffix)
            prev_pc = pc
            prev_oct = target_abs

        return " ".join(parts)

    def reindent_current_file(self):
        """Reindenta l'intero file corrente."""
        ed = self.get_current_editor()
        if not ed:
            return
        if not hasattr(ed, 'reindent_document'):
            self.status_bar.showMessage("Reindent non disponibile.", 2000)
            return
        n = ed.reindent_document()
        if n > 0:
            self.status_bar.showMessage(
                f"Reindentate {n} righe.", 3000)
        else:
            self.status_bar.showMessage(
                "Nessuna modifica necessaria.", 2000)

    def goto_matching_bracket(self):
        """Sposta il cursore sulla parentesi corrispondente.
        Funziona su { } ( ) [ ] < >, in entrambe le direzioni."""
        ed = self.get_current_editor()
        if not ed:
            return

        text = ed.toPlainText()
        cursor = ed.textCursor()
        pos = cursor.position()

        pairs = {'(': ')', '{': '}', '[': ']', '<': '>'}
        reverse_pairs = {v: k for k, v in pairs.items()}

        left_char  = text[pos - 1] if pos > 0 else ''
        right_char = text[pos] if pos < len(text) else ''

        match_pos = -1
        if right_char in pairs or right_char in reverse_pairs:
            match_pos = ed.find_matching_bracket(
                text, pos, right_char, pairs, reverse_pairs)
        elif left_char in pairs or left_char in reverse_pairs:
            match_pos = ed.find_matching_bracket(
                text, pos - 1, left_char, pairs, reverse_pairs)

        if match_pos == -1:
            self.status_bar.showMessage(
                "Nessuna parentesi corrispondente trovata.", 2000)
            return

        new_cursor = ed.textCursor()
        new_cursor.setPosition(match_pos)
        ed.setTextCursor(new_cursor)
        # il segnale cursorPositionChanged di editor.py aggiorna
        # automaticamente l'highlight della coppia di parentesi
        ed.setFocus()

    def wrap_with_repeat(self):
        ed = self.get_current_editor()
        if not ed:
            return
        from PyQt6.QtGui import QTextCursor
        import re as _re

        cursor = self._normalize_selection_for_wrap(ed)
        cursor.beginEditBlock()
        indent = "  "

        if cursor.hasSelection():
            testo_selezionato = cursor.selectedText().replace(chr(0x2029), chr(10))
            righe = testo_selezionato.split(chr(10))

            # Rimuovi indentazione comune iniziale (evita "  " doppio)
            # Trova il minimo di spazi iniziali nelle righe non vuote
            min_ind = None
            for r in righe:
                if not r.strip():
                    continue
                n = len(r) - len(r.lstrip(" "))
                if min_ind is None or n < min_ind:
                    min_ind = n
            if min_ind and min_ind > 0:
                righe = [r[min_ind:] if r.strip() else "" for r in righe]

            # Rimuovi righe vuote iniziali/finali (per non generare
            # blocchi con righe vuote dentro)
            while righe and not righe[0].strip():
                righe.pop(0)
            while righe and not righe[-1].strip():
                righe.pop()

            righe_indentate = [indent + r if r.strip() else "" for r in righe]
            nuovo_testo = ("\\repeat volta 2" + chr(10)
                           + "{" + chr(10)
                           + chr(10).join(righe_indentate)
                           + chr(10) + "}")
            cursor.insertText(nuovo_testo)
            insert_start = cursor.selectionStart() - len(nuovo_testo)
        else:
            nuovo_testo = ("\\repeat volta 2" + chr(10)
                           + "{" + chr(10) + indent + chr(10) + "}")
            cursor.insertText(nuovo_testo)
            insert_start = cursor.position() - len(nuovo_testo)

        # Reindenta SOLO la regione interessata: usa reindent globale,
        # poi riposiziona il cursore cercando l'\repeat volta appena
        # inserito (il reindent sposta il testo e la posizione salvata
        # non vale piu').
        self._reindent_silent(ed)
        text = ed.toPlainText()
        # Cerca l'ultimo \repeat volta prima della posizione originale
        # di inserimento + un buffer, oppure dopo (se il reindent ha
        # spostato in avanti)
        search_from = max(0, insert_start - 100)
        search_to = min(len(text), insert_start + 500)
        window = text[search_from:search_to]
        matches = list(_re.finditer(
            r"\\repeat\s+volta\s+\d+\s*\{", window))
        if matches:
            m = matches[-1]
            abs_end = search_from + m.end()
            # Spostati dopo il primo \n della graffa (riga interna)
            new_pos = abs_end
            if new_pos < len(text) and text[new_pos] == chr(10):
                new_pos += 1
            c = QTextCursor(ed.document())
            c.setPosition(new_pos)
            ed.setTextCursor(c)
            ed.ensureCursorVisible()

        cursor.endEditBlock()

    def wrap_with_repeat_and_alternatives(self):
        ed = self.get_current_editor()
        if not ed:
            return
        from .alternatives import wrap_with_repeat_and_alternatives as _wrap
        _wrap(self, ed, self.status_bar)

    def add_alternatives_to_repeat(self):
        ed = self.get_current_editor()
        if not ed:
            return
        from .alternatives import add_alternatives_to_repeat as _add
        _add(self, ed, self.status_bar)

    def _wrap_repeat_with_choice(self):
        """Racchiude in \\repeat volta 2. Se il file ha piu' voci,
        chiede se applicare a tutte le voci (stesse misure)."""
        ed = self.get_current_editor()
        if not ed:
            return

        cursor = ed.textCursor()
        if not cursor.hasSelection():
            self._wrap_with_brackets("repeat")
            return

        from .ly_parser import parse_text
        text = ed.toPlainText()
        sel_start = cursor.selectionStart()
        sel_end = cursor.selectionEnd()
        line1 = text[:sel_start].count("\n") + 1
        line2 = text[:sel_end].count("\n") + 1

        try:
            events = parse_text(text)
        except Exception:
            self._wrap_with_brackets("repeat")
            return

        # Voce corrente (dalla selezione)
        current_voices = set()
        measures_in_range = set()
        for e in events:
            if not e.get("voice"):
                continue
            if e["line"] >= line1 and e["line"] <= line2:
                current_voices.add(e["voice"])
                measures_in_range.add(e["measure"])

        # Tutte le voci del file
        all_voices = set()
        for e in events:
            if e.get("voice"):
                all_voices.add(e["voice"])

        # Se il file ha una sola voce, nessun dialog
        if len(all_voices) <= 1:
            self._wrap_with_brackets("repeat")
            return

        other_voices = sorted(all_voices - current_voices)
        if not other_voices:
            self._wrap_with_brackets("repeat")
            return

        from PyQt6.QtWidgets import QMessageBox
        voci_correnti = sorted(current_voices) if current_voices else ["(nessuna)"]
        misure_str = ", ".join(str(x) for x in sorted(measures_in_range))
        reply = QMessageBox.question(
            self, "Racchiudi in repeat",
            f"Applicare \\repeat volta 2 anche alle altre voci del file "
            f"(misure {misure_str})?\n\n"
            f"Voci selezionate: {', '.join(voci_correnti)}\n"
            f"Altre voci: {', '.join(other_voices)}",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            from .alternatives import wrap_with_repeat_multi
            wrap_with_repeat_multi(
                self, ed, self.status_bar,
                line1, line2, measures_in_range)
        else:
            self._wrap_with_brackets("repeat")


    def _normalize_selection_for_wrap(self, ed):
        """Se la selezione inizia dentro una coppia <...>, (...), [...],
        {...}, la espande all'indietro fino alla parentesi di apertura.
        Evita codice rotto come: <\\repeat volta 2 { c-\\dp>4 }."""
        from PyQt6.QtGui import QTextCursor
        cursor = ed.textCursor()
        if not cursor.hasSelection():
            return cursor
        text = ed.toPlainText()
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        changed = False
        for open_ch, close_ch in (('<', '>'), ('(', ')'),
                                   ('[', ']')):
            depth = 0
            open_pos = -1
            for i in range(start - 1, -1, -1):
                if text[i] == close_ch:
                    depth += 1
                elif text[i] == open_ch:
                    if depth == 0:
                        open_pos = i
                        break
                    depth -= 1
            if open_pos < 0:
                continue
            start = open_pos
            changed = True
        if changed:
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            ed.setTextCursor(cursor)
        return cursor

    def cleanup_durations(self):
        """Rimuove le durate ridondanti (uguali alla nota precedente).
        Conservativo: resetta su barline, tie, tuplet, grace, repeat,
        alternative, \\partial, cambi voce, blocchi <<>>."""
        ed = self.get_current_editor()
        if not ed:
            return
        from ly.lex import state as ly_state
        from PyQt6.QtGui import QTextCursor

        text = ed.toPlainText()
        s = ly_state('lilypond')
        tokens = list(s.tokens(text))
        n = len(tokens)

        to_remove = []
        last_duration = None
        context_stack = []
        current_depth = 0
        pending_context = False

        RESET_COMMANDS = {
            '\\partial', '\\repeat', '\\alternative', '\\new',
            '\\context', '\\voiceOne', '\\voiceTwo',
            '\\voiceThree', '\\voiceFour', '\\oneVoice',
            '\\bar',
        }
        RESET_BLOCK_COMMANDS = {
            '\\tuplet', '\\times', '\\grace', '\\slashedGrace',
            '\\acciaccatura', '\\appoggiatura', '\\afterGrace',
        }

        i = 0
        while i < n:
            tok = tokens[i]
            tname = type(tok).__name__
            tstr = str(tok)

            if tname in ('Space', 'LineComment', 'BlockComment'):
                i += 1
                continue

            if tname in ('Command', 'UserCommand'):
                if tstr in RESET_COMMANDS:
                    last_duration = None
                elif tstr in RESET_BLOCK_COMMANDS:
                    last_duration = None
                    pending_context = True
                i += 1
                continue

            if tname == 'PitchCommand':
                last_duration = None
                i += 1
                continue

            if tname == 'Tie':
                last_duration = None
                i += 1
                continue

            if tname == 'SequentialStart':
                current_depth += 1
                if pending_context:
                    context_stack.append(current_depth)
                    pending_context = False
                i += 1
                continue

            if tname == 'SequentialEnd':
                if context_stack and context_stack[-1] == current_depth:
                    context_stack.pop()
                last_duration = None
                current_depth -= 1
                i += 1
                continue

            if tname in ('SimultaneousStart', 'SimultaneousEnd'):
                last_duration = None
                i += 1
                continue

            if tname in ('Note', 'Rest', 'ChordEnd'):
                j = i + 1
                dur_token = None
                dur_end = None
                while j < n:
                    nxt = tokens[j]
                    nn = type(nxt).__name__
                    if nn in ('Space', 'LineComment', 'BlockComment'):
                        j += 1
                        continue
                    if nn in ('Length', 'DecimalValue'):
                        dur_token = nxt
                        dur_end = nxt.pos + len(str(nxt))
                        k = j + 1
                        while k < n and type(tokens[k]).__name__ in ('DotPath', 'Dot'):
                            dur_end = tokens[k].pos + len(str(tokens[k]))
                            k += 1
                        break
                    if nn in ('Unparsed', 'Octave'):
                        j += 1
                        continue
                    break
                if dur_token is not None:
                    dur_str = text[dur_token.pos:dur_end]
                    if last_duration == dur_str:
                        to_remove.append((dur_token.pos, dur_end))
                    last_duration = dur_str
                    i = j + 1
                    continue
                i += 1
                continue

            i += 1

        if not to_remove:
            self.status_bar.showMessage(
                "Nessuna durata ridondante trovata.", 3000)
            return

        cursor = ed.textCursor()
        cursor.beginEditBlock()
        for start, end in sorted(to_remove, key=lambda x: -x[0]):
            c = QTextCursor(ed.document())
            c.setPosition(start)
            c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            c.removeSelectedText()
        cursor.endEditBlock()

        self.status_bar.showMessage(
            f"Rimosse {len(to_remove)} durate ridondanti.", 4000)

    def convert_relative_abs(self):
        """Dialog: chiede direzione (relative -> absolute o viceversa)."""
        ed = self.get_current_editor()
        if not ed:
            return

        from PyQt6.QtWidgets import QInputDialog
        items = [
            "relative -> absolute",
            "absolute -> relative (TODO)",
        ]
        choice, ok = QInputDialog.getItem(
            self, "Converti voce",
            "Direzione di conversione:",
            items, 0, False)
        if not ok:
            return

        if choice.startswith("relative"):
            from .relative_abs import convert_voice_to_absolute
            convert_voice_to_absolute(self, ed, self.status_bar)
        else:
            from .relative_abs import convert_voice_to_relative
            convert_voice_to_relative(self, ed, self.status_bar)

    def _reindent_silent(self, ed, saved_cursor_pos=None):
        """Reindenta tutto il file con python-ly (stesso motore di
        Ctrl+Shift+I) senza mostrare messaggi."""
        from PyQt6.QtGui import QTextCursor
        if saved_cursor_pos is None:
            saved_cursor_pos = ed.textCursor().position()
        try:
            from ly.document import Document
            from ly.document import Cursor as LyCursor
            from ly.indent import Indenter
            doc = Document(ed.toPlainText())
            lcur = LyCursor(doc)
            lcur.select_all()
            Indenter().indent(lcur)
            new_text = doc.plaintext()
            if new_text == ed.toPlainText():
                return
            ed_cur = ed.textCursor()
            ed_cur.select(QTextCursor.SelectionType.Document)
            ed_cur.insertText(new_text)
            nc = ed.textCursor()
            nc.setPosition(min(saved_cursor_pos, len(new_text)))
            ed.setTextCursor(nc)
        except Exception:
            pass

    def show_wrap_menu(self):
        """Mostra il menu popup 'Racchiudi in...' vicino al cursore."""
        ed = self.get_current_editor()
        if not ed:
            return
        from PyQt6.QtWidgets import QMenu
        menu = QMenu(self)
        # --- RACCHIUDI ---
        menu.addAction("Racchiudi in \\repeat volta 2 { }").triggered.connect(
            self._wrap_repeat_with_choice)
        menu.addAction("Racchiudi in \\repeat con \\alternative...").triggered.connect(
            self.wrap_with_repeat_and_alternatives)
        menu.addAction("Aggiungi \\alternative al repeat vicino").triggered.connect(
            self.add_alternatives_to_repeat)
        menu.addAction("Racchiudi in ( )").triggered.connect(
            lambda: self._wrap_with_brackets("("))
        menu.addAction("Racchiudi in { }").triggered.connect(
            lambda: self._wrap_with_brackets("{"))
        menu.addAction("Racchiudi in [ ]").triggered.connect(
            lambda: self._wrap_with_brackets("["))
        menu.addSeparator()
        menu.addAction("Racchiudi in \\tuplet 3/2 { }").triggered.connect(
            lambda: self.wrap_with_tuplet(3, 2))
        menu.addAction("Racchiudi in \\tuplet 5/4 { }").triggered.connect(
            lambda: self.wrap_with_tuplet(5, 4))
        menu.addAction("Racchiudi in \\tuplet 7/4 { }").triggered.connect(
            lambda: self.wrap_with_tuplet(7, 4))
        menu.addAction("Racchiudi in \\tuplet N/M { }...").triggered.connect(
            self.wrap_with_tuplet_custom)
        menu.addSeparator()
        # --- RIMUOVI ---
        menu.addAction("Rimuovi \\repeat volta").triggered.connect(
            lambda: self._remove_brackets("repeat"))
        menu.addAction("Rimuovi ( )").triggered.connect(
            lambda: self._remove_brackets("("))
        menu.addAction("Rimuovi { }").triggered.connect(
            lambda: self._remove_brackets("{"))
        menu.addAction("Rimuovi [ ]").triggered.connect(
            lambda: self._remove_brackets("["))
        menu.addAction("Rimuovi \\tuplet").triggered.connect(
            lambda: self._remove_brackets("tuplet"))
        # Posiziona il menu sotto il cursore dell'editor
        try:
            rect = ed.cursorRect(ed.textCursor())
            global_pos = ed.mapToGlobal(rect.bottomLeft())
        except Exception:
            global_pos = None
        if global_pos is not None:
            menu.exec(global_pos)
        else:
            menu.exec()

    def _wrap_with_brackets(self, kind):
        """Racchiude la selezione (o apre coppia vuota) nella parentesi
        scelta: 'repeat', '(', '{', '['."""
        ed = self.get_current_editor()
        if not ed:
            return
        from PyQt6.QtGui import QTextCursor
        cursor = self._normalize_selection_for_wrap(ed)
        indent = "  "
        has_sel = cursor.hasSelection()
        sel_text = (cursor.selectedText().replace('\u2029', '\n')
                    if has_sel else "")
        is_multiline = ("\n" in sel_text)

        # Caso repeat: delega alla funzione esistente
        if kind == "repeat":
            self.wrap_with_repeat()
            return
        # Caso tuplet: delega (con default 3/2)
        if kind == "tuplet":
            self.wrap_with_tuplet(3, 2)
            return
        # Vecchio blocco inline (non piu' raggiunto per repeat/tuplet)
        if False:
            pattern = r'\\repeat\s+volta\s+\d+\s*\{'
            label = "\\repeat volta"
            before = text[:sel_end]
            m = None
            for m_iter in _re.finditer(pattern, before):
                m = m_iter
            if not m:
                self.status_bar.showMessage(
                    "Nessun " + label + " trovato.", 2500)
                return
            brace_open = m.end() - 1
            depth = 0
            brace_close = -1
            for i in range(brace_open, len(text)):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        brace_close = i
                        break
            if brace_close < 0:
                self.status_bar.showMessage(
                    label + ": } non trovata.", 2500)
                return
            if not (m.start() <= sel_start and sel_end <= brace_close):
                self.status_bar.showMessage(
                    "Il cursore non e' dentro un " + label + ".", 2500)
                return
            line_start = text.rfind(chr(10), 0, m.start()) + 1
            inner = text[brace_open + 1:brace_close]
            if inner.startswith(chr(10)):
                inner = inner[1:]
            inner = inner.rstrip()
            new_content = inner

            cursor.beginEditBlock()
            c2 = QTextCursor(ed.document())
            c2.setPosition(line_start)
            c2.setPosition(brace_close + 1,
                           QTextCursor.MoveMode.KeepAnchor)
            c2.insertText(new_content)

            try:
                from ly.document import Document
                from ly.document import Cursor as LyCursor
                from ly.indent import Indenter
                doc = Document(ed.toPlainText())
                lcur = LyCursor(doc)
                lcur.select_all()
                Indenter().indent(lcur)
                new_text = doc.plaintext()
                if new_text != ed.toPlainText():
                    saved_pos = cursor.position()
                    ed_cur = QTextCursor(ed.document())
                    ed_cur.select(QTextCursor.SelectionType.Document)
                    ed_cur.insertText(new_text)
                    nc = ed.textCursor()
                    nc.setPosition(min(saved_pos, len(new_text)))
                    ed.setTextCursor(nc)
            except Exception:
                pass

            cursor.endEditBlock()
            self.status_bar.showMessage(
                label + " rimosso.", 2000)
            return

        open_b, close_b = {
            "(": ("(", ")"),
            "[": ("[", "]"),
            "{": ("{", "}"),
        }[kind]

        # Graffe: multi-riga -> indentato; singola riga -> inline
        if kind == "{":
            if has_sel and is_multiline:
                righe = sel_text.split("\n")
                righe_indentate = [indent + r for r in righe]
                nuovo = "{\n" + "\n".join(righe_indentate) + "\n}"
                cursor.beginEditBlock()
                cursor.insertText(nuovo)
                self._reindent_silent(ed, saved_cursor_pos=cursor.position())
                cursor.endEditBlock()
            elif has_sel:
                cursor.insertText("{" + sel_text + "}")
            else:
                nuovo = "{\n" + indent + "\n}"
                cursor.insertText(nuovo)
                cursor.movePosition(QTextCursor.MoveOperation.Left,
                                    QTextCursor.MoveMode.MoveAnchor, 2)
                ed.setTextCursor(cursor)
            return

        # Tonde e quadre: GNU LilyPond vuole '(' subito dopo la prima
        # nota/accordo e ')' subito dopo l'ultima, NON includendo
        # eventuali '|', spazi, '}' finali.
        # Es: <c>\ <d>\ <e>| -> <c>( <d> <e>)|  NON  (<c> <d> <e>|)
        def _first_token_end(txt):
            depth = 0
            for i, ch in enumerate(txt):
                if ch == '<':
                    depth += 1
                elif ch == '>':
                    depth -= 1
                elif ch in (' ', '\n', '\t', '|', '}') and depth <= 0:
                    return i
            return len(txt)

        def _last_token_end(txt):
            # Salta all'indietro spazi, |, }, ], ), :, ; (non . perche'
            # e' la durata puntata es. 'c4.')
            i = len(txt) - 1
            skip = ' \n\t|}]):;'
            while i >= 0 and txt[i] in skip:
                i -= 1
            return i + 1

        if has_sel:
            first_end = _first_token_end(sel_text)
            last_end = _last_token_end(sel_text)
            if 0 < first_end <= last_end <= len(sel_text):
                new_text = (sel_text[:first_end] + open_b
                            + sel_text[first_end:last_end] + close_b
                            + sel_text[last_end:])
            elif 0 < first_end < len(sel_text):
                # last_end non valido ma first_end si': close in coda
                new_text = (sel_text[:first_end] + open_b
                            + sel_text[first_end:] + close_b)
            else:
                new_text = open_b + sel_text + close_b
            cursor.insertText(new_text)
        else:
            # Cursore singolo: coppia vuota con cursore in mezzo
            cursor.insertText(open_b + close_b)
            cursor.movePosition(QTextCursor.MoveOperation.Left,
                                QTextCursor.MoveMode.MoveAnchor, 1)
            ed.setTextCursor(cursor)

    @staticmethod
    def _find_enclosing_pair(text, sel_start, sel_end, open_ch, close_ch):
        """Trova la coppia (open_ch, close_ch) che contiene [sel_start,
        sel_end]. Ritorna (open_pos, close_pos) o None."""
        depth = 0
        close_pos = -1
        for i in range(sel_end, len(text)):
            if text[i] == open_ch:
                depth += 1
            elif text[i] == close_ch:
                if depth == 0:
                    close_pos = i
                    break
                depth -= 1
        if close_pos < 0:
            return None
        depth = 0
        open_pos = -1
        for i in range(sel_start - 1, -1, -1):
            if text[i] == close_ch:
                depth += 1
            elif text[i] == open_ch:
                if depth == 0:
                    open_pos = i
                    break
                depth -= 1
        if open_pos < 0:
            return None
        return (open_pos, close_pos)

    def _remove_brackets(self, kind):
        """Rimuove la coppia di parentesi piu' vicina al cursore/selezione.
        Per 'repeat' rimuove anche \\repeat volta N { e la }."""
        ed = self.get_current_editor()
        if not ed:
            return
        from PyQt6.QtGui import QTextCursor
        import re as _re
        cursor = ed.textCursor()
        text = ed.toPlainText()
        sel_start = cursor.selectionStart()
        sel_end = cursor.selectionEnd()

        if kind == "repeat":
            before = text[:sel_end]
            m = None
            for m_iter in _re.finditer(
                    r'\\repeat\s+volta\s+\d+\s*\{', before):
                m = m_iter
            if not m:
                self.status_bar.showMessage(
                    "Nessun \\repeat volta trovato.", 2500)
                return
            brace_open = m.end() - 1
            depth = 0
            brace_close = -1
            for i in range(brace_open, len(text)):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        brace_close = i
                        break
            if brace_close < 0:
                self.status_bar.showMessage(
                    "\\repeat volta: } non trovata.", 2500)
                return
            if not (m.start() <= sel_start and sel_end <= brace_close):
                self.status_bar.showMessage(
                    "Il cursore non e' dentro un \\repeat volta.", 2500)
                return
            # Rimuovi TUTTA la riga del \repeat (indent inclusa)
            line_start = text.rfind('\n', 0, m.start()) + 1
            inner = text[brace_open + 1:brace_close]
            if inner.startswith('\n'):
                inner = inner[1:]
            inner = inner.rstrip()
            # Contenuto: manteniamo la sua indentazione relativa,
            # l'indentazione finale la ricalcola python-ly sotto.
            new_content = inner

            cursor.beginEditBlock()
            c2 = QTextCursor(ed.document())
            c2.setPosition(line_start)
            c2.setPosition(brace_close + 1,
                           QTextCursor.MoveMode.KeepAnchor)
            c2.insertText(new_content)

            # Reindent automatico (stesso motore di Ctrl+Shift+I:
            # ly.indent.Indenter). Dentro il beginEditBlock esterno
            # per undo atomico: 1 solo Ctrl+Z annulla tutto.
            try:
                from ly.document import Document
                from ly.document import Cursor as LyCursor
                from ly.indent import Indenter
                doc = Document(ed.toPlainText())
                lcur = LyCursor(doc)
                lcur.select_all()
                Indenter().indent(lcur)
                new_text = doc.plaintext()
                if new_text != ed.toPlainText():
                    saved_pos = cursor.position()
                    ed_cur = QTextCursor(ed.document())
                    ed_cur.select(QTextCursor.SelectionType.Document)
                    ed_cur.insertText(new_text)
                    nc = ed.textCursor()
                    nc.setPosition(min(saved_pos, len(new_text)))
                    ed.setTextCursor(nc)
            except Exception:
                pass

            cursor.endEditBlock()
            self.status_bar.showMessage(
                "\\repeat volta rimosso.", 2000)
            return

        if kind == "tuplet":
            # Trova \tuplet N/M { (o \times N/M {) piu' vicino prima del cursore
            before = text[:sel_end]
            m = None
            for m_iter in _re.finditer(
                    r"\\(?:tuplet|times)\s+\d+\s*/\s*\d+\s*\{",
                    before):
                m = m_iter
            if not m:
                self.status_bar.showMessage(
                    "Nessun \\tuplet trovato.", 2500)
                return
            brace_open = m.end() - 1
            depth = 0
            brace_close = -1
            for i in range(brace_open, len(text)):
                if text[i] == '{':
                    depth += 1
                elif text[i] == '}':
                    depth -= 1
                    if depth == 0:
                        brace_close = i
                        break
            if brace_close < 0:
                self.status_bar.showMessage(
                    "\\tuplet: } non trovata.", 2500)
                return
            if not (m.start() <= sel_start and sel_end <= brace_close):
                self.status_bar.showMessage(
                    "Il cursore non e' dentro un \\tuplet.", 2500)
                return

            # Contenuto interno (senza le graffe esterne)
            inner = text[brace_open + 1:brace_close]
            if inner.startswith('\n'):
                inner = inner[1:]
            inner = inner.rstrip()

            # Rimuovi TUTTA la riga del \tuplet (indent inclusa)
            line_start = text.rfind('\n', 0, m.start()) + 1

            cursor.beginEditBlock()
            c2 = QTextCursor(ed.document())
            c2.setPosition(line_start)
            c2.setPosition(brace_close + 1,
                           QTextCursor.MoveMode.KeepAnchor)
            c2.insertText(inner)

            # Reindent automatico
            try:
                if hasattr(ed, "reindent_document"):
                    ed.reindent_document()
            except Exception:
                pass
            cursor.endEditBlock()

            self.status_bar.showMessage(
                "\\tuplet rimosso (note mantenute).", 2500)
            return

        open_b, close_b = {
            "(": ("(", ")"),
            "[": ("[", "]"),
            "{": ("{", "}"),
        }[kind]
        pair = self._find_enclosing_pair(
            text, sel_start, sel_end, open_b, close_b)
        if not pair:
            self.status_bar.showMessage(
                "Nessuna coppia " + open_b + close_b +
                " trovata attorno alla selezione.", 2500)
            return
        open_pos, close_pos = pair
        cursor.beginEditBlock()
        c2 = QTextCursor(ed.document())
        c2.setPosition(close_pos)
        c2.setPosition(close_pos + 1, QTextCursor.MoveMode.KeepAnchor)
        c2.removeSelectedText()
        c2.setPosition(open_pos)
        c2.setPosition(open_pos + 1, QTextCursor.MoveMode.KeepAnchor)
        c2.removeSelectedText()
        cursor.endEditBlock()
        self.status_bar.showMessage(
            "Coppia " + open_b + close_b + " rimossa.", 2000)

    def wrap_with_tuplet(self, num=3, den=2):
        """Racchiude la selezione in \\tuplet num/den { ... }.
        Inline se selezione di 1 riga, multi-riga se piu' righe.
        Cursore singolo: coppia vuota con cursore in mezzo."""
        ed = self.get_current_editor()
        if not ed:
            return
        from PyQt6.QtGui import QTextCursor
        cursor = self._normalize_selection_for_wrap(ed)
        has_sel = cursor.hasSelection()
        sel_text = (cursor.selectedText().replace(chr(0x2029), chr(10))
                    if has_sel else "")
        is_multiline = (chr(10) in sel_text)
        indent = "  "
        header = "\\tuplet " + str(num) + "/" + str(den)
        cursor.beginEditBlock()
        if has_sel:
            if is_multiline:
                righe = sel_text.split(chr(10))
                righe_ind = [indent + r for r in righe]
                nuovo = (header + chr(10) + "{" + chr(10)
                         + chr(10).join(righe_ind) + chr(10) + "}")
            else:
                nuovo = header + " { " + sel_text + " }"
            cursor.insertText(nuovo)
        else:
            nuovo = header + " {  }"
            cursor.insertText(nuovo)
            cursor.movePosition(QTextCursor.MoveOperation.Left,
                                QTextCursor.MoveMode.MoveAnchor, 2)
            ed.setTextCursor(cursor)
        self._reindent_silent(ed, saved_cursor_pos=cursor.position())
        cursor.endEditBlock()

    def wrap_with_tuplet_custom(self):
        """Dialog per scegliere N/M di un gruppo irregolare."""
        from PyQt6.QtWidgets import QInputDialog
        text, ok = QInputDialog.getText(
            self, "Gruppo irregolare",
            "Rapporto N/M (es. 3/2 = 3 note in tempo di 2):",
            text="3/2")
        if not ok or not text:
            return
        try:
            parts = text.split("/")
            if len(parts) != 2:
                raise ValueError()
            num, den = int(parts[0]), int(parts[1])
            if num <= 0 or den <= 0:
                raise ValueError()
        except Exception:
            self.status_bar.showMessage(
                "Formato non valido. Usa N/M (es. 3/2)", 3000)
            return
        self.wrap_with_tuplet(num, den)

    def toggle_point_and_click(self):
        ed = self.get_current_editor()
        if not ed: return

        from PyQt6.QtGui import QTextCursor
        import re
        
        text = ed.toPlainText()
        cursor = ed.textCursor()
        cursor.beginEditBlock()
        
        # FIX: Usa [ \t] per agganciare solo spazi/tabulazioni ignorando gli 'a capo' (\n)
        match = re.search(r'[ \t%]*\\pointAndClick(On|Off)', text)
        
        if match:
            start_pos = match.start()
            end_pos = match.end()
            matched_str = match.group(0)
            
            is_currently_off = 'Off' in matched_str and '%' not in matched_str
            
            # Sostituisce esattamente la stringa, lasciando intatti gli 'a capo' circostanti
            cursor.setPosition(start_pos)
            cursor.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
            
            if is_currently_off:
                cursor.insertText("\\pointAndClickOn")
                self.status_bar.showMessage("Point & Click: ATTIVATO", 3000)
            else:
                cursor.insertText("\\pointAndClickOff")
                self.status_bar.showMessage("Point & Click: DISATTIVATO", 3000)
        else:
            # Se non esiste, lo inserisce in modo pulito andando a capo
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            if "\\version" in cursor.block().text():
                # Va alla fine della riga del version e preme "Invio" virtualmente
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock)
                cursor.insertText("\n\\pointAndClickOff")
            else:
                cursor.insertText("\\pointAndClickOff\n")
            self.status_bar.showMessage("Point & Click: DISATTIVATO", 3000)
            
        cursor.endEditBlock()
        
        # Aggiorna l'icona
        if hasattr(self, 'update_pnc_icon'):
            self.update_pnc_icon()
    
    def update_pnc_icon(self):
        ed = self.get_current_editor()
        if not ed or not hasattr(self, 'pnc_action'): 
            return
        
        text = ed.toPlainText()
        is_off = False
        
        # Scansiona il testo per l'ultima occorrenza attiva
        for line in text.split('\n'):
            if '\\pointAndClick' in line:
                c_idx = line.find('%')
                p_off = line.find('\\pointAndClickOff')
                p_on = line.find('\\pointAndClickOn')
                
                # Se c'è un OFF attivo (non commentato)
                if p_off != -1 and (c_idx == -1 or c_idx > p_off):
                    is_off = True
                # Se c'è un ON attivo, sovrascrive l'OFF precedente
                elif p_on != -1 and (c_idx == -1 or c_idx > p_on):
                    is_off = False
                    
        if is_off:
            self._set_themed_emoji(self.pnc_action, "🚫")
            self.pnc_action.setToolTip("Point & Click: DISATTIVATO (Clicca per attivare)")
        else:
            self._set_themed_emoji(self.pnc_action, "🎯")
            self.pnc_action.setToolTip("Point & Click: ATTIVATO (Clicca per disattivare)")
    
    def handle_compiler_output(self, text):
        self.log_text.appendPlainText(text)
        
        if not hasattr(self, 'compile_progress'):
            return
            
        t_low = text.lower()
        current_val = self.compile_progress.value()
        new_val = current_val
        
        # 1. Traguardi principali
        if "pre-elaborazione" in t_low or "preprocessing" in t_low:
            new_val = 50
        elif "elaborazione di" in t_low or "processing" in t_low:
            new_val = 10
        elif "analisi" in t_low or "parsing" in t_low:
            new_val = 20
        elif "interpretazione" in t_low or "interpreting" in t_low:
            new_val = 35
        elif "numero ideale" in t_low or "ideal number" in t_low:
            new_val = 65
        elif "disegno" in t_low or "drawing systems" in t_low or "fitting music" in t_low:
            new_val = 80
        elif "scrittura" in t_low or "layout output" in t_low:
            new_val = 90
        elif "conversione" in t_low or "converting" in t_low:
            new_val = 95
        else:
            # 2. MICRO-AVANZAMENTO: Per ogni riga stampata, la barra avanza dell'1%
            # Si ferma al 95% in attesa del completamento ufficiale
            if current_val < 95 and text.strip():
                new_val = current_val + 1
                
        if new_val > current_val:
            self.compile_progress.setValue(new_val)
    
    def _on_note_shift_clicked(self, file_path, line, col):
        """Shift+Click su una nota del PDF: estende la selezione dalla
        nota di ancoraggio (impostata con click normale) fino a questa.
        L'anchor NON viene resettato: puoi fare piu' Shift+Click di
        seguito per estendere la selezione."""
        anchor = getattr(self, '_pdf_last_click', None)
        if not anchor:
            # Nessun anchor: comportamento come click normale
            self.proxy_goto_line_column(file_path, line, col)
            return
        ed = self.get_current_editor()
        if not ed:
            return
        a_file, a_line, a_col = anchor
        l1, c1 = a_line, a_col
        l2, c2 = line, col
        if (l1, c1) > (l2, c2):
            l1, c1, l2, c2 = l2, c2, l1, c1
        from PyQt6.QtGui import QTextCursor
        doc = ed.document()
        b1 = doc.findBlockByNumber(l1)
        b2 = doc.findBlockByNumber(l2)
        if not b1.isValid() or not b2.isValid():
            return
        p1 = b1.position() + max(0, c1 - 1)
        p2 = b2.position() + max(0, c2 - 1)
        text = ed.toPlainText()
        # Il link di GNU LilyPond punta a uno SPAZIO prima della nota, non
        # alla nota stessa. Skippa gli spazi per arrivare al primo
        # carattere della nota.
        while p1 < len(text) and text[p1] in ' \t':
            p1 += 1
        while p2 < len(text) and text[p2] in ' \t':
            p2 += 1
        # Ora estendi p2 fino a fine token (per includere tutta la nota B)
        while p2 < len(text) and text[p2] not in ' \t\n\r':
            p2 += 1
        cursor = ed.textCursor()
        cursor.setPosition(p1)
        cursor.setPosition(p2, QTextCursor.MoveMode.KeepAnchor)
        ed.setTextCursor(cursor)
        ed.setFocus()
        # Salva la selezione in modo persistente: se il click sul pulsante
        # del quick_dock fa perdere il focus, usiamo questa.
        sel_text = cursor.selectedText().replace('\u2029', '\n')
        if sel_text.strip():
            self._wrap_pending = {
                'text': sel_text,
                'start': p1,
                'end': p2,
            }
        # NON resettare _pdf_last_click: puoi continuare a estendere

    @staticmethod
    # ======================================================
    # Tokenizer python-ly (stessa logica di Frescobaldi)
    # ======================================================

    @staticmethod
    def _tokenize_line(line_text):
        """Tokenizza una riga con python-ly. Ritorna lista di
        (start, end, text, kind) in offset 0-based."""
        try:
            from ly.lex import state as _ly_state
            st = _ly_state('lilypond')
            out = []
            for t in st.tokens(line_text):
                try:
                    pos = int(t.pos)
                except Exception:
                    continue
                end = pos + len(t)
                if end <= pos:
                    continue
                out.append((pos, end, line_text[pos:end],
                            type(t).__name__))
            return out
        except Exception as e:
            import os as _os
            if _os.environ.get('GALILEVI_DEBUG_CURSOR'):
                import traceback
                print(f"[TOKENIZE] errore: {e}")
                traceback.print_exc()
            return []

    @staticmethod
    def _link_to_token_index(tokens, link_col_1based):
        """Data la colonna (1-based) del link GNU LilyPond, ritorna
        l'indice del token python-ly che la contiene, o -1.
        I link puntano spesso all'ultimo carattere del token:
        se la colonna e' esattamente dopo la fine del token,
        consideriamo quello."""
        idx = link_col_1based - 1
        for i, t in enumerate(tokens):
            if t[0] <= idx < t[1]:
                return i
        for i, t in enumerate(tokens):
            if t[1] == idx:
                return i
        return -1

    def _token_range_for_link(self, line_text, cl):
        """Data la colonna (1-based) del link e il testo della riga,
        ritorna (start, end) 0-based del token che il link copre.
        Gestisce note (con ottava), comandi (\\...), diteggiature (-N).
        Versione "range logici": precisa anche quando python-ly
        spezza male i token (es. <a'-\\dan-4>4)."""
        i = cl - 1
        n = len(line_text)
        if i < 0 or i >= n:
            return (i, i + 1)
        c = line_text[i]

        if c.isalpha():
            start = i
            j = i - 1
            while j >= 0:
                prev = line_text[j]
                if prev == '\\':
                    start = j
                    if j > 0 and line_text[j - 1] == '-':
                        start = j - 1
                    break
                elif prev == '-':
                    start = j
                    k = j - 1
                    while k >= 0 and line_text[k] in "',":
                        k -= 1
                    if k >= 0 and line_text[k].isalpha():
                        kk = k - 1
                        while kk >= 0 and (line_text[kk].isalnum()
                                           or line_text[kk] == '_'):
                            kk -= 1
                        is_cmd_tail = (kk >= 0 and line_text[kk] == '\\')
                        if not is_cmd_tail:
                            start = k
                    break
                elif prev.isalnum() or prev == '_':
                    start = j
                    j -= 1
                else:
                    break
            end = i + 1
            while end < n and line_text[end] in "',!?":
                end += 1
            return (start, end)

        if c.isdigit():
            start = i
            if i > 0 and line_text[i - 1] == '-':
                start = i - 1
                k = i - 2
                while k >= 0 and line_text[k] in "',":
                    k -= 1
                if k >= 0 and line_text[k].isalpha():
                    kk = k - 1
                    while kk >= 0 and (line_text[kk].isalnum()
                                       or line_text[kk] == '_'):
                        kk -= 1
                    is_cmd_tail = (kk >= 0 and line_text[kk] == '\\')
                    if not is_cmd_tail:
                        start = k
            j = i + 1
            while j < n and line_text[j].isdigit():
                j += 1
            return (start, j)

        if c == '-':
            start = i
            if i > 0 and line_text[i - 1].isalpha():
                start = i - 1
            j = i + 1
            while j < n and (line_text[j].isalnum() or line_text[j] == '_'):
                j += 1
            return (start, j)

        if c in "',!?":
            j = i
            while j > 0 and line_text[j - 1] in "',!?":
                j -= 1
            if j > 0 and line_text[j - 1].isalpha():
                return (j - 1, i + 1)
            return (i, i + 1)

        if c == '\\':
            j = i + 1
            while j < n and (line_text[j].isalnum() or line_text[j] == '_'):
                j += 1
            return (i, j)

        return (i, i + 1)

    def _on_editor_selection_changed(self):
        """Evidenzia nel PDF le note corrispondenti alla selezione
        corrente nell'editor. Se non c'e' selezione, evidenzia la
        nota piu' vicina al cursore (click singolo)."""
        ed = self.get_current_editor()
        if ed is None:
            return
        cur = ed.textCursor()
        try:
            doc = ed.document()
            if cur.hasSelection():
                start = cur.selectionStart()
                end = cur.selectionEnd()
                b1 = doc.findBlock(start)
                b2 = doc.findBlock(end)
                line1 = b1.blockNumber() + 1
                col1 = start - b1.position() + 1
                line2 = b2.blockNumber() + 1
                col2 = end - b2.position() + 1
            else:
                pos = cur.position()
                b = doc.findBlock(pos)
                line1 = line2 = b.blockNumber() + 1
                col1 = col2 = pos - b.position() + 1
        except Exception:
            self.pdf_viewer.set_highlight({})
            return

        clickables = getattr(self.pdf_viewer, "_all_clickables", [])
        if not clickables:
            return

        import re as _re
        parsed = []
        for qrect, uri, page_num in clickables:
            try:
                m = _re.search(r"textedit:.*?:(\d+):(\d+)", uri)
                if not m:
                    continue
                parsed.append((int(m.group(1)), int(m.group(2)),
                               qrect, page_num))
            except Exception:
                continue
        if not parsed:
            return
        hits = []
        if cur.hasSelection():
            # Selezione esplicita: match su tutto il range
            for ln, cl, qrect, page_num in parsed:
                if ln < line1 or ln > line2:
                    continue
                if ln == line1 and cl < col1:
                    continue
                if ln == line2 and cl > col2:
                    continue
                hits.append((qrect, page_num))
        else:
            # Click singolo: range "logici" (note estese con ottava,
            # comandi \... interi, diteggiature -N).
            # Regola: cursore su token se ts <= cursor < te.
            # Per i comandi \...: delay configurabile via env var
            # GALILEVI_CURSOR_CMD_OFFSET (default 1), per non far
            # apparire la cornice mentre il cursore e' ancora sul
            # separatore prima del comando.
            try:
                lines_text = ed.toPlainText().split("\n")
                line_text = (lines_text[line1 - 1]
                             if line1 - 1 < len(lines_text) else "")
            except Exception:
                line_text = ""
            cursor_idx = col1 - 1

            spans = []
            for ln, cl, qrect, page_num in parsed:
                if ln != line1:
                    continue
                ts, te = self._token_range_for_link(line_text, cl)
                spans.append((qrect, page_num, ts, te))

            chosen = None
            # 1. Match diretto: cursore dentro un token.
            inside = []
            for s in spans:
                first = (line_text[s[2]]
                         if 0 <= s[2] < len(line_text) else '')
                if first in ('\\', '-'):
                    if s[2] < cursor_idx < s[3]:
                        inside.append(s)
                else:
                    if s[2] <= cursor_idx < s[3]:
                        inside.append(s)
            if inside:
                inside.sort(key=lambda s: (s[3] - s[2]))
                chosen = (inside[0][0], inside[0][1])
            # 2. Se il cursore e' sul '-' davanti a '\cmd' o sul '\'
            #    del comando, il token e' il comando stesso.
            if chosen is None:
                cur_c = (line_text[cursor_idx]
                         if 0 <= cursor_idx < len(line_text) else '')
                nxt_c = (line_text[cursor_idx + 1]
                         if cursor_idx + 1 < len(line_text) else '')
                if cur_c == '-' and nxt_c == '\\':
                    for s in spans:
                        if (s[2] <= cursor_idx < s[3]
                                and 0 <= s[2] < len(line_text)
                                and line_text[s[2]] == '-'):
                            chosen = (s[0], s[1])
                            break
                elif cur_c == '\\':
                    for s in spans:
                        if s[2] <= cursor_idx < s[3]:
                            chosen = (s[0], s[1])
                            break
            # 3. Se il cursore e' su -N (o '-') dentro un accordo,
            #    usa il QRect del '<' (diteggiatura mano sinistra).
            if chosen is None:
                lt = line_text.rfind("<", 0, cursor_idx + 1)
                gt = line_text.find(">", cursor_idx)
                if lt >= 0 and gt > lt and lt < cursor_idx <= gt:
                    cur_c = (line_text[cursor_idx]
                             if 0 <= cursor_idx < len(line_text) else '')
                    prev_c = (line_text[cursor_idx - 1]
                              if cursor_idx > 0 else '')
                    if cur_c == '-' or cur_c.isdigit() or prev_c == '-':
                        for s in spans:
                            if s[2] == lt:
                                chosen = (s[0], s[1])
                                break
            # 4. Fallback: mantieni il token precedente.
            if chosen is None:
                before = [s for s in spans if s[3] <= cursor_idx]
                if before:
                    before.sort(key=lambda s: s[3], reverse=True)
                    chosen = (before[0][0], before[0][1])
            if chosen is not None:
                hits.append(chosen)

        rects_by_page = {}
        for qrect, page_num in hits:
            rects_by_page.setdefault(page_num, []).append(qrect)

        self.pdf_viewer.set_highlight(rects_by_page)

    def _on_pdf_blank_clicked(self):
        """Click su punto vuoto del PDF: deseleziona l'editor e
        invalida l'anchor per Shift+Click."""
        self._pdf_last_click = None
        self._wrap_pending = None
        ed = self.get_current_editor()
        if ed:
            cur = ed.textCursor()
            if cur.hasSelection():
                cur.clearSelection()
                ed.setTextCursor(cur)
        try:
            self.pdf_viewer.set_highlight({})
        except Exception:
            pass

    def _set_barre_corda(self, corda):
        """Se il cursore e' dentro un \\barre esistente: modifica solo la
        corda. Altrimenti memorizza la corda per il prossimo barrè."""
        ed = self.get_current_editor()
        if ed and corda:
            try:
                if self._replace_barre_params(ed, corda, is_corda=True):
                    self.statusBar().showMessage(
                        f"Barrè: aggiornata corda a {corda}", 2000)
                    return
            except Exception:
                import traceback
                traceback.print_exc()
        self._barre_corda = corda
        try:
            self.statusBar().showMessage(
                f"Barrè: {corda}" if corda else "Barrè: nessuna corda",
                2000)
        except Exception:
            pass

    def _find_existing_barre_before_cursor(self, ed):
        """Cerca l'ultimo \\barre #4 "..." prima del cursore nella riga.
        Ritorna (start, end, corda, tasto) o None.
        Se c'e' \\so tra il barre e il cursore, ritorna None."""
        import re
        cur = ed.textCursor()
        block = cur.block()
        bstart = block.position()
        rel = cur.position() - bstart
        text_before = block.text()[:rel]
        # Ignora i commenti "%...": sostituisci con spazi per mantenere
        # le posizioni. Cosi' non troviamo \\barre dentro i commenti.
        import re as _re
        text_clean = _re.sub(r'%[^\n]*', 
                             lambda mm: ' ' * len(mm.group()), 
                             text_before)
        bre = _re.compile(r'\\barre\s+#(\d+)\s+"([^"]*)"')
        last = None
        for m in bre.finditer(text_clean):
            last = m
        if not last:
            return None
        tail = text_before[last.end():]
        if '\\so' in tail:
            return None
        inner = last.group(2).strip()
        parts = inner.split()
        if len(parts) >= 2 and re.match(r'^\d+/\d+$', parts[0]):
            corda = parts[0]
            tasto = parts[-1]
        else:
            corda = ''
            tasto = inner
        return (bstart + last.start(), bstart + last.end(), corda, tasto)

    def _replace_barre_params(self, ed, cmd, is_corda):
        """Sostituisce nel \\barre esistente prima del cursore:
        corda (se is_corda) o tasto (altrimenti). Ritorna True se fatto."""
        found = self._find_existing_barre_before_cursor(ed)
        if not found:
            return False
        start, end, corda_att, tasto_att = found
        if is_corda:
            new_corda, new_tasto = cmd, tasto_att
        else:
            new_corda, new_tasto = corda_att, cmd
        if new_corda:
            nuovo_testo = f'\\barre #4 "{new_corda} {new_tasto}"'
        else:
            nuovo_testo = f'\\barre #4 "{new_tasto}"'
        from PyQt6.QtGui import QTextCursor
        cursor = ed.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        cursor.beginEditBlock()
        cursor.insertText(nuovo_testo)
        cursor.endEditBlock()
        ed.setFocus()
        return True

    def _remove_ranges_in_block(self, ed, patterns):
        """Rimuove tutti i match dei pattern (regex) nella riga corrente."""
        import re
        from PyQt6.QtGui import QTextCursor
        cur = ed.textCursor()
        block = cur.block()
        bstart = block.position()
        btext = block.text()
        ranges = []
        for pat in patterns:
            for m in re.finditer(pat, btext):
                ranges.append((m.start(), m.end()))
        if not ranges:
            return 0
        ranges.sort()
        merged = []
        for s, e in ranges:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        for s, e in reversed(merged):
            s2, e2 = s, e
            while s2 > 0 and btext[s2-1] in ' \t':
                s2 -= 1
            while e2 < len(btext) and btext[e2] in ' \t':
                e2 += 1
            # Se a inizio o fine riga, niente spazio residuo.
            # Se il char dopo e' '-' (dito) o '>' (fine accordo),
            # niente spazio: es. <c\4-2> -> <c-2>, <c\4> -> <c>.
            # Altrimenti UNO spazio per non attaccare le note adiacenti.
            if s2 == 0 or e2 == len(btext):
                repl = ''
            elif btext[e2] in '->':
                repl = ''
            else:
                repl = ' '
            c = ed.textCursor()
            c.setPosition(bstart + s2)
            c.setPosition(bstart + e2, QTextCursor.MoveMode.KeepAnchor)
            c.beginEditBlock()
            c.insertText(repl)
            c.endEditBlock()
        return len(merged)


    @staticmethod
    def _find_chord_at_cursor(text, pos):
        """Trova l'accordo <...> che contiene pos nel testo.
        Ritorna (lt, gt, pitch_idx, pitches) o None."""
        lt = -1
        depth = 0
        for i in range(pos - 1, -1, -1):
            ch = text[i]
            if ch == '>':
                depth += 1
            elif ch == '<':
                if depth == 0:
                    lt = i
                    break
                depth -= 1
        if lt < 0:
            return None
        gt = -1
        depth = 0
        for i in range(lt, len(text)):
            ch = text[i]
            if ch == '<':
                depth += 1
            elif ch == '>':
                depth -= 1
                if depth == 0:
                    gt = i
                    break
        if gt < 0:
            return None
        if not (lt < pos <= gt):
            return None
        inner = text[lt+1:gt]
        pitches = []
        cur = ''
        depth = 0
        for ch in inner:
            if ch in '{([':
                depth += 1
                cur += ch
            elif ch in '})]':
                depth -= 1
                cur += ch
            elif ch == ' ' and depth == 0:
                if cur:
                    pitches.append(cur)
                    cur = ''
            else:
                cur += ch
        if cur:
            pitches.append(cur)
        if not pitches:
            return None
        pitch_idx = 0
        cur_pos = lt + 1
        for idx, pp in enumerate(pitches):
            end_pos = cur_pos + len(pp)
            if cur_pos <= pos <= end_pos:
                pitch_idx = idx
                break
            cur_pos = end_pos + 1
        return lt, gt, pitch_idx, pitches

    @staticmethod
    def _split_pitch_modifiers(p):
        """Splitta un pitch GNU LilyPond sui '-' a depth 0.
        Es: "f-4-\\dm-\\tweak #'extra-offset #'(.5 . -8)-\\2"
            -> ['f', '4', '\\dm', "\\tweak #'extra-offset #'(.5 . -8)", '\\2']"""
        parts = []
        cur = ''
        depth = 0
        for ch in p:
            if ch in '{([':
                depth += 1
                cur += ch
            elif ch in '})]':
                depth -= 1
                cur += ch
            elif ch == '-' and depth == 0:
                if cur:
                    parts.append(cur)
                    cur = ''
            else:
                cur += ch
        if cur:
            parts.append(cur)
        return parts

    @staticmethod
    def _apply_fingering_to_pitch(pitch, new_fingering):
        """Applica una dita a un pitch, rimuovendo dita esistenti dello
        stesso tipo (SX o DX). Mantiene l'ordine: pitch, SX, DX, resto."""
        parts = MainWindow._split_pitch_modifiers(pitch)
        if not parts:
            return pitch
        core = parts[0]
        modifiers = parts[1:]
        m_core_corda = re.match(r'^(.*?)(\\[1-6])$', core)
        if m_core_corda:
            core = m_core_corda.group(1)
            modifiers = [m_core_corda.group(2)] + modifiers
        is_new_corda = bool(re.match(r'^\\[0-6]$', new_fingering))
        is_new_sx = new_fingering.isdigit()
        is_new_dx = (new_fingering.startswith(r'\d')
                     or new_fingering in (r'\\p', r'\\i', r'\\m', r'\\a'))

        def is_corda(m):
            return bool(re.match(r'^\\[0-6]$', m))

        def is_sx(m):
            return m.isdigit()

        def is_dx(m):
            return (m.startswith(r'\d')
                    or m in (r'\p', r'\i', r'\m', r'\a'))

        corde = []
        sx = []
        dx = []
        resto = []
        for m in modifiers:
            if is_corda(m):
                if is_new_corda:
                    continue
                corde.append(m)
            elif is_sx(m):
                if is_new_sx:
                    continue
                sx.append(m)
            elif is_dx(m):
                if is_new_dx:
                    continue
                dx.append(m)
            else:
                resto.append(m)
        if is_new_corda:
            corde.append(new_fingering)
        elif is_new_sx:
            sx.append(new_fingering)
        else:
            dx.append(new_fingering)
        head = core + ''.join(corde)
        tail = sx + dx + resto
        return '-'.join([head] + tail) if tail else head

    @staticmethod
    def _find_first_note_end(sel):
        r"""Trova la fine della prima nota + sue articolazioni.

        Include:
        - core: <...> (accordo) o lettera a-h
        - durata: cifre + punti
        - articolazioni: ^..., _..., -..., ~, (...), [...], \comando,
          \markup {...}, \italic {...} (con graffe bilanciate)

        Si ferma prima di:
        - prossima nota (lettera a-h, <, r/R)
        - barline |
        - fine stringa
        """
        n = len(sel)
        j = 0
        # skip whitespace iniziale
        while j < n and sel[j] in ' \t\n':
            j += 1
        if j >= n:
            return j
        # core nota: <...> oppure lettera
        if sel[j] == '<':
            depth = 0
            while j < n:
                if sel[j] == '<':
                    depth += 1
                elif sel[j] == '>':
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                j += 1
        elif sel[j].lower() in 'abcdefgh':
            j += 1
        else:
            return j
        # durata: cifre e punti
        while j < n and (sel[j].isdigit() or sel[j] == '.'):
            j += 1
        # articolazioni: consuma fino a prossima nota o | o fine
        while j < n:
            c = sel[j]
            if c in ' \t\n':
                k = j
                while k < n and sel[k] in ' \t\n':
                    k += 1
                if k >= n:
                    return k
                nc = sel[k]
                if nc == '|':
                    return j
                if nc == '<':
                    return j
                if nc == 'r' or nc == 'R':
                    return j
                if nc.lower() in 'abcdefgh':
                    return j
                j = k
                continue
            if c == '|':
                return j
            if c == '<':
                return j
            if c.lower() in 'abcdefghr' and not (j > 0 and sel[j-1] == '\\'):
                return j
            if c == '\\':
                j += 1
                if j < n:
                    start = j
                    while j < n and (sel[j].isalpha() or sel[j] == '-'):
                        j += 1
                    if j == start:
                        j += 1  # comando di un solo char: \<, \>, \!, \(, \)
                # controlla se c'e' { come argomento
                k = j
                while k < n and sel[k] in ' \t\n':
                    k += 1
                if k < n and sel[k] == '{':
                    j = k
                    depth = 0
                    while j < n:
                        if sel[j] == '{':
                            depth += 1
                        elif sel[j] == '}':
                            depth -= 1
                            if depth == 0:
                                j += 1
                                break
                        j += 1
                continue
            if c == '{':
                depth = 0
                while j < n:
                    if sel[j] == '{':
                        depth += 1
                    elif sel[j] == '}':
                        depth -= 1
                        if depth == 0:
                            j += 1
                            break
                    j += 1
                continue
            # altri char (^, _, -, ~, (, ), [, ], "): consuma
            j += 1
        return j

    def _find_barre_span(self, ed):
        """Trova lo span \\barre ... \\so che contiene il cursore.
        Ritorna (start_pos, end_pos) oppure None.
        Funziona anche se \\barre, \\sa e \\so stanno su righe diverse."""
        import re
        cur = ed.textCursor()
        cur_pos = cur.position()
        text = ed.toPlainText()
        bre = re.compile(r'\\barre\s+#\d+\s+"[^"]*"')
        last = None
        for m in bre.finditer(text):
            if m.start() > cur_pos:
                break
            # scarta se tra il \\barre e il cursore c'e' un \\so
            if '\\so' in text[m.end():cur_pos]:
                last = None
                continue
            last = m
        if not last:
            return None
        so_match = re.search(r'\\so', text[last.end():])
        if not so_match:
            return None
        return (last.start(), last.end() + so_match.end())

    def _find_corda_span(self, ed):
        """Trova lo span \\stXX ... \\so che contiene il cursore
        (corda continua, senza \\barre). Ritorna (start, end) o None."""
        import re
        cur = ed.textCursor()
        cur_pos = cur.position()
        text = ed.toPlainText()
        st_re = re.compile(r'\\st(?:u|d|t|q|c|s)(?:u)?')
        # Trova l'ultimo \\stXX prima del cursore che non abbia
        # gia' un \\so dopo (cioe' ancora "aperto").
        last = None
        for m in st_re.finditer(text):
            if m.start() > cur_pos:
                break
            if '\\so' in text[m.end():cur_pos]:
                last = None
                continue
            last = m
        if not last:
            return None
        so_match = re.search(r'\\so', text[last.end():])
        if not so_match:
            return None
        return (last.start(), last.end() + so_match.end())

    def _remove_ranges_in_span(self, ed, start, end, patterns):
        """Rimuove match di patterns nel range [start, end) anche
        multi-riga. Come _remove_ranges_in_block ma su uno span."""
        import re
        from PyQt6.QtGui import QTextCursor
        text = ed.toPlainText()[start:end]
        ranges = []
        for pat in patterns:
            for m in re.finditer(pat, text):
                ranges.append((m.start(), m.end()))
        if not ranges:
            return 0
        ranges.sort()
        merged = []
        for s, e in ranges:
            if merged and s <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], e))
            else:
                merged.append((s, e))
        span_text = ed.toPlainText()[start:end]
        for s, e in reversed(merged):
            s2, e2 = s, e
            while s2 > 0 and span_text[s2-1] in ' \t':
                s2 -= 1
            while e2 < len(span_text) and span_text[e2] in ' \t':
                e2 += 1
            # Inizio/fine span o newline adiacente -> nessuno spazio.
            # Se il char dopo e' '-' o '>', niente spazio (dito/accordo).
            # Altrimenti UNO spazio per non attaccare le note adiacenti.
            if s2 == 0 or span_text[s2-1] == '\n':
                repl = ''
            elif e2 == len(span_text) or span_text[e2] == '\n':
                repl = ''
            elif span_text[e2] in '->':
                repl = ''
            else:
                repl = ' '
            c = ed.textCursor()
            c.setPosition(start + s2)
            c.setPosition(start + e2, QTextCursor.MoveMode.KeepAnchor)
            c.beginEditBlock()
            c.insertText(repl)
            c.endEditBlock()
        return len(merged)

    def _remove_corda_from_cursor(self, ed):
        import re
        patterns = [
            r'\\st(?:u|d|t|q|c|s)(?:u)?',
            r"(?<=[a-g',])(?:\\[1-6])+",
        ]
        # Caso 1: dentro un \\barre ... \\so -> togli solo \\stXX
        span = self._find_barre_span(ed)
        if span:
            return self._remove_ranges_in_span(
                ed, span[0], span[1], patterns)
        # Caso 2: dentro una corda continua \\stXX ... \\so -> togli
        # \\stXX + \\sa + \\so (multi-riga)
        cspan = self._find_corda_span(ed)
        if cspan:
            patterns.append(r'\\(?:sa|so)')
            return self._remove_ranges_in_span(
                ed, cspan[0], cspan[1], patterns)
        # Caso 3: fallback riga singola
        patterns.append(r'\\(?:sa|so)')
        return self._remove_ranges_in_block(ed, patterns)

    def _remove_barre_from_cursor(self, ed):
        import re
        span = self._find_barre_span(ed)
        if not span:
            # Niente barre: rimuovi eventuali \\sa \\so orfani
            return self._remove_ranges_in_block(ed, [r'\\(?:sa|so)'])
        span_text = ed.toPlainText()[span[0]:span[1]]
        patterns = [r'\\barre\s+#\d+\s+"[^"]*"']
        if not re.search(r'\\st(?:u|d|t|q|c|s)(?:u)?', span_text):
            patterns.append(r'\\(?:sa|so)')
        return self._remove_ranges_in_span(
            ed, span[0], span[1], patterns)

    def _remove_all_from_cursor(self, ed):
        patterns = [
            r'\\barre\s+#\d+\s+"[^"]*"',
            r'\\st(?:u|d|t|q|c|s)(?:u)?',
            r"(?<=[a-g',])(?:\\[1-6])+",
            r'\\(?:sa|so)',
        ]
        span = self._find_barre_span(ed)
        if span:
            return self._remove_ranges_in_span(
                ed, span[0], span[1], patterns)
        cspan = self._find_corda_span(ed)
        if cspan:
            return self._remove_ranges_in_span(
                ed, cspan[0], cspan[1], patterns)
        return self._remove_ranges_in_block(ed, patterns)

    def _remove_dita_from_cursor(self, ed, which="all"):
        """Rimuove la diteggiatura dalle note sotto il cursore o nella
        selezione.
        which:  "all" = tutte, "sx" = solo cifre 0-4,
                "dx"  = solo comandi \\d* e \\p \\i \\m \\a.
        Ritorna il numero di note modificate."""
        import re
        from PyQt6.QtGui import QTextCursor

        cur = ed.textCursor()
        text = ed.toPlainText()

        if cur.hasSelection():
            start = cur.selectionStart()
            end = cur.selectionEnd()
        else:
            block = cur.block()
            bstart = block.position()
            btext = block.text()
            rel = cur.position() - bstart
            # calamita: se cursore su spazio, torna indietro di 1
            if 0 < rel < len(btext) and btext[rel] in ' \t':
                if btext[rel-1] not in ' \t':
                    rel -= 1
            ts = rel
            while ts > 0 and btext[ts-1] not in ' \t':
                ts -= 1
            te = rel
            while te < len(btext) and btext[te] not in ' \t':
                te += 1
            start = bstart + ts
            end = bstart + te

        snippet = text[start:end]

        # Match: <nota-dito1-dito2-durata>  (durata fuori dal <>)
        # Il pattern riconosce le dita come:
        #   - cifre singole 0-4
        #   - comandi \dp \di \dm \da \dpn \din \dmn \dan
        #   - comandi \p \i \m \a (fallback)
        n_modified = [0]

        def _is_sx(p):
            return bool(re.fullmatch(r'[0-4]', p))

        def _is_dx(p):
            if re.fullmatch(r'\\d[a-z]*', p):
                return True
            if re.fullmatch(r'\\[pima]', p):
                return True
            return False

        def _clean_chord(mo):
            inner = mo.group(1)
            parti = inner.split('-')
            if not parti:
                return mo.group(0)
            nota = parti[0]
            resti = []
            for p in parti[1:]:
                if not p:
                    continue
                if which in ("all", "sx") and _is_sx(p):
                    continue
                if which in ("all", "dx") and _is_dx(p):
                    continue
                resti.append(p)
            if resti:
                new_inner = nota + '-' + '-'.join(resti)
            else:
                new_inner = nota
            if new_inner != inner:
                n_modified[0] += 1
            return '<' + new_inner + '>'

        new_snippet = re.sub(r'<([^>]*)>', _clean_chord, snippet)

        if new_snippet == snippet:
            return 0

        c = ed.textCursor()
        c.setPosition(start)
        c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        c.beginEditBlock()
        c.insertText(new_snippet)
        c.endEditBlock()
        return n_modified[0]

    def _clear_wrap_state(self, ed):
        """Azzera lo stato di wrap (pending + selezione cursore) dopo
        una rimozione, per evitare che una selezione 'stantia' venga
        riusata con offset sbagliati."""
        self._wrap_pending = None
        if ed:
            c = ed.textCursor()
            if c.hasSelection():
                c.clearSelection()
                ed.setTextCursor(c)

    def _try_wrap_or_insert(self, cmd, action_type, wrap_with):
        """Se c'e' una selezione (o una selezione pendente salvata),
        avvolge con <cmd> <prima> \\sa <resto> \\so. Altrimenti si
        comporta come smart_insert_cmd."""
        if wrap_with == "corda":
            # Corda continua: se c'e' selezione, wrap come span.
            # Altrimenti: cerca \stXX prima della nota sotto il cursore
            # e lo sostituisce. Se non c'e', lo aggiunge.
            import re
            from PyQt6.QtGui import QTextCursor
            ed = self.get_current_editor()
            if not ed:
                return
            cur = ed.textCursor()
            # Caso A: selezione -> wrap (come span)
            # MA: se la selezione e' "finta" (breve, inizia con \ e non
            # contiene spazi, es. "\sa"), ignorala e usa il cursore.
            cur_sel = cur.selectedText().replace('\u2029', '\n').strip()
            is_real_sel = bool(cur_sel) and (
                ' ' in cur_sel
                or '\n' in cur_sel
                or len(cur_sel) > 12
                or not cur_sel.startswith('\\'))
            if is_real_sel:
                # Riusa la logica "span"
                wrap_with = "span"
                # Fall through al blocco span
            else:
                # Caso B: nessuna selezione -> sostituisci/aggiungi
                # prima della nota sotto il cursore.
                doc = ed.document()
                block = cur.block()
                bstart = block.position()
                btext = block.text()
                rel = cur.position() - bstart
                # Trova la nota sotto il cursore
                # 1. Calamita: se il cursore e' su uno spazio dopo una
                #    nota, spostati indietro.
                if 0 < rel < len(btext) and btext[rel] in ' \t':
                    if btext[rel-1] not in ' \t':
                        rel -= 1
                # 2. Confini del token
                ts = rel
                while ts > 0 and btext[ts-1] not in ' \t\n':
                    ts -= 1
                te = rel
                while te < len(btext) and btext[te] not in ' \t\n':
                    te += 1
                if ts >= te:
                    # Nessun token: fallback al comportamento normale
                    self.smart_insert_cmd(cmd, "normal")
                    return
                # 3. Cerca \stXX sulla riga PRIMA del cursore
                #    (anche non adiacente al token corrente).
                before = btext[:rel]
                st_re = re.compile(
                    r'\\st(?:u|d|t|q|c|s)(?:u)?')
                matches = list(st_re.finditer(before))
                if matches:
                    # Sostituisci l'ultimo \stXX trovato
                    m = matches[-1]
                    old_start = bstart + m.start()
                    old_end = bstart + m.end()
                    cursor = ed.textCursor()
                    cursor.setPosition(old_start)
                    cursor.setPosition(old_end, QTextCursor.MoveMode.KeepAnchor)
                    cursor.beginEditBlock()
                    cursor.insertText(cmd)
                    cursor.endEditBlock()
                    ed.setFocus()
                    return
                else:
                    # Nessun comando esistente: aggiungi \stXX  prima
                    insert_pos = bstart + ts
                    cursor = ed.textCursor()
                    cursor.setPosition(insert_pos)
                    cursor.beginEditBlock()
                    cursor.insertText(cmd + " ")
                    cursor.endEditBlock()
                    ed.setFocus()
                    return
            # (se wrap_with e' stato cambiato in "span", cade nel blocco sotto)

        if wrap_with == "remove_corda":
            ed = self.get_current_editor()
            if ed:
                n = self._remove_corda_from_cursor(ed)
                self._clear_wrap_state(ed)
                self.statusBar().showMessage(
                    f"Rimossi {n} elementi (corda)", 2000)
            return

        if wrap_with == "remove_barre":
            ed = self.get_current_editor()
            if ed:
                n = self._remove_barre_from_cursor(ed)
                self._clear_wrap_state(ed)
                self.statusBar().showMessage(
                    f"Rimossi {n} elementi (barre)", 2000)
            return

        if wrap_with == "remove_all":
            ed = self.get_current_editor()
            if ed:
                n = self._remove_all_from_cursor(ed)
                self._clear_wrap_state(ed)
                self.statusBar().showMessage(
                    f"Rimossi {n} elementi (tutto)", 2000)
            return

        if wrap_with in ("remove_dita", "remove_dita_sx", "remove_dita_dx"):
            ed = self.get_current_editor()
            if ed:
                if wrap_with == "remove_dita_sx":
                    which = "sx"
                    label = "dita SX"
                elif wrap_with == "remove_dita_dx":
                    which = "dx"
                    label = "dita DX"
                else:
                    which = "all"
                    label = "dite"
                n = self._remove_dita_from_cursor(ed, which)
                self._clear_wrap_state(ed)
                if n:
                    self.statusBar().showMessage(
                        f"{label.capitalize()} rimosse da {n} note", 2000)
                else:
                    self.statusBar().showMessage(
                        f"Nessuna diteggiatura ({label}) da rimuovere", 2000)
            return

        if wrap_with == "barre":
            # PRIMA: prova la modifica selettiva su barre esistente
            ed = self.get_current_editor()
            if ed:
                if self._replace_barre_params(ed, cmd, is_corda=False):
                    return
            # ALTRIMENTI: crea nuovo barre
            pending = getattr(self, '_wrap_pending', None)
            sel = None
            p1 = p2 = None
            if ed:
                cur = ed.textCursor()
                cur_sel = cur.selectedText().replace('\u2029', '\n')
                if cur_sel.strip():
                    sel = cur_sel
                    p1 = cur.selectionStart()
                    p2 = cur.selectionEnd()
                elif pending:
                    sel = pending['text']
                    p1 = pending['start']
                    p2 = pending['end']
            if not sel or not sel.strip():
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.information(
                    self, "Barrè",
                    "Seleziona prima le note sul PDF\n"
                    "(click sulla prima, Shift+Click sull'ultima).")
                return
            # Prima nota (fino a fine articolazioni incluse)
            j = self._find_first_note_end(sel)
            prima = sel[:j]
            resto = sel[j:]
            # Costruisci il testo tra virgolette: "[corda ]tasto"
            # Es: "II" oppure "5/6 II"
            corda = getattr(self, '_barre_corda', '') or ''
            if corda:
                testo = corda + " " + cmd
            else:
                testo = cmd
            # Se una sola nota: \barre #4 "<testo>" <nota>
            if not resto.strip():
                wrapped = ('\\barre #4 "' + testo + '" '
                           + prima.strip())
            else:
                # Formato: \barre #4 "<testo>" <prima>\sa <resto>\so <coda>
                n2 = len(resto)
                m = n2
                while m > 0 and resto[m-1] in ' \t\n':
                    m -= 1
                while m > 0 and resto[m-1] == '|':
                    m -= 1
                    while m > 0 and resto[m-1] in ' \t':
                        m -= 1
                coda = resto[m:] if m < n2 else ''
                resto_core = resto[:m] if m < n2 else resto
                resto_core_clean = resto_core.strip(' \t')
                wrapped = ('\\barre #4 "' + testo + '" '
                           + prima.strip() + '\\sa '
                           + resto_core_clean + '\\so'
                           + (' ' + coda.lstrip(' \t') if coda else ''))
            from PyQt6.QtGui import QTextCursor
            cursor = ed.textCursor()
            cursor.setPosition(p1)
            cursor.setPosition(p2, QTextCursor.MoveMode.KeepAnchor)
            cursor.beginEditBlock()
            cursor.insertText(wrapped)
            cursor.endEditBlock()
            self._wrap_pending = None
            return

        if wrap_with == "span":
            ed = self.get_current_editor()
            pending = getattr(self, '_wrap_pending', None)
            if ed and pending:
                # Usa la selezione pendente (salvata dallo Shift+Click)
                sel = pending['text']
                p1 = pending['start']
                p2 = pending['end']
                # Se la selezione reale e' diversa (utente ha cliccato
                # altrove), scartala e usa quella corrente.
                cur = ed.textCursor()
                cur_sel = cur.selectedText().replace('\u2029', '\n')
                if cur_sel.strip() and cur_sel != sel:
                    sel = cur_sel
                    p1 = cur.selectionStart()
                    p2 = cur.selectionEnd()
                    pending = {'text': sel, 'start': p1, 'end': p2}
                # Applica il wrap sulla selezione pendente.
                # Formato: <cmd> <prima> \sa <mezzo> <ultima> \so <coda>
                # Esempi:
                #   "b'2 b'2"          -> "\stu b'2 \sa b'2 \so"
                #   "b'2 b'2 |\n"      -> "\stu b'2 \sa b'2 \so |\n"
                #   "c4 d e f"          -> "\stu c4 \sa d e f \so"
                # 1. Trova fine della prima nota
                n = len(sel)
                j = 0
                while j < n and sel[j] in ' \t\n':
                    j += 1
                while j < n and sel[j] not in ' \t\n':
                    j += 1
                # 2. Trova fine dell'ultima nota, saltando dal fondo:
                #    whitespace, barline "|", whitespace (barline = coda)
                k = n
                while k > 0 and sel[k-1] in ' \t\n':
                    k -= 1
                while k > 0 and sel[k-1] == '|':
                    k -= 1
                    while k > 0 and sel[k-1] in ' \t':
                        k -= 1
                ultima_fine = k
                # 2b. Assorbi eventuali suffissi della nota (legature ~,
                #     parentesi, ecc.): sono parte della nota e vanno
                #     PRIMA di \so, non dopo.
                #     Es: "f'2 ~" -> "f'2 ~" (il ~ si attacca)
                #     Es: "f'2~"  -> "f'2~"
                while ultima_fine < n and sel[ultima_fine] in ' \t':
                    # guarda se subito dopo (saltando spazi) c'e' un '~'
                    j = ultima_fine
                    while j < n and sel[j] in ' \t':
                        j += 1
                    if j < n and sel[j] == '~':
                        ultima_fine = j + 1  # includi spazio + ~
                    else:
                        break
                # 3. Trova inizio dell'ultima nota
                k2 = ultima_fine
                while k2 > 0 and sel[k2-1] not in ' \t\n':
                    k2 -= 1
                ultima_inizio = k2
                # 4. Se e' una sola nota, niente span (evita \sa \so vuoto)
                if j >= ultima_inizio:
                    wrapped = cmd + " " + sel.strip()
                else:
                    prima = sel[:j]
                    mezzo = sel[j:ultima_inizio]
                    ultima = sel[ultima_inizio:ultima_fine]
                    coda = sel[ultima_fine:]
                    # Normalizza gli spazi per evitare drift ad ogni
                    # add/remove: sempre UN solo spazio tra i token.
                    mezzo_stripped = mezzo.strip()
                    if mezzo_stripped:
                        mezzo_clean = " " + mezzo_stripped + " "
                    else:
                        mezzo_clean = " "
                    coda_lstripped = coda.lstrip() if coda else ""
                    coda_clean = (" " + coda_lstripped) if coda_lstripped else ""
                    wrapped = (cmd + " " + prima.strip() + " \\sa"
                               + mezzo_clean + ultima + " \\so" + coda_clean)
                # Sostituisci il testo selezionato
                from PyQt6.QtGui import QTextCursor
                cursor = ed.textCursor()
                cursor.setPosition(p1)
                cursor.setPosition(p2, QTextCursor.MoveMode.KeepAnchor)
                cursor.beginEditBlock()
                cursor.insertText(wrapped)
                cursor.endEditBlock()
                # Consuma la selezione pendente
                self._wrap_pending = None
                return
        # Fallback: comportamento standard
        self.smart_insert_cmd(cmd, action_type)

    def smart_insert_cmd(self, text, action_type="normal"):
        # Qualsiasi azione dal pannello Inserimento Veloce attiva il flag
        # "fingering": il prossimo click sul PDF usera' la ricerca
        # "prossima nota dopo il cursore" invece dei link textedit (stale).
        self._trigger_fingering_flag()
        try:
            self._smart_insert_cmd_impl(text, action_type)
        except Exception:
            import traceback
            traceback.print_exc()
            try:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.warning(
                    self, "Errore inserimento",
                    f"Impossibile inserire '{text}'.\n\nVedi il terminale per il traceback."
                )
            except Exception:
                pass

    def _smart_insert_cmd_impl(self, text, action_type="normal"):
        ed = self.get_current_editor()
        if not ed:
            return

        import re
        from PyQt6.QtGui import QTextCursor
        cursor = ed.textCursor()
        # ... tutto il resto del corpo che avevi già ...
        block = cursor.block()
        block_text = block.text()
        block_start = block.position()

        # --- 1. Ancora: punto di partenza per trovare il token ---
        if cursor.hasSelection():
            anchor = cursor.selectionStart()
        else:
            anchor = cursor.position()

        rel = anchor - block_start

        # Calamita: se il cursore è subito dopo un token (su spazio o fine riga),
        # spostati indietro di uno per agganciare il token stesso.
        if 0 < rel < len(block_text) and block_text[rel] in ' \t\n\r':
            if block_text[rel - 1] not in ' \t\n\r':
                rel -= 1

        # --- 2. Trova i confini del token (basati su whitespace) ---
        tok_start = rel
        while tok_start > 0 and block_text[tok_start - 1] not in ' \t\n\r':
            tok_start -= 1
        tok_end = rel
        while tok_end < len(block_text) and block_text[tok_end] not in ' \t\n\r':
            tok_end += 1

        token = block_text[tok_start:tok_end]

        # Se dentro il token c'è un blocco <...>, ritaglia esattamente quello
        # (utile se il cursore è dentro qualcosa tipo {<c-1>4}).
        if '<' in token and '>' in token and token.index('<') < token.rindex('>'):
            lt = token.index('<')
            gt = token.rindex('>')
            tok_start = tok_start + lt
            tok_end = tok_start + (gt - lt + 1)
            # Estendi eventuale durata subito dopo il `>` (es. 4, 8., 16),
            # SOLO cifre e punti. NON mangiare altro (parentesi, backslash,
            # comandi di legatura) che fanno parte del contesto e vanno
            # conservati.
            while tok_end < len(block_text) and block_text[tok_end] in '0123456789.':
                tok_end += 1
            token = block_text[tok_start:tok_end]

        sel = token.strip()

        if not sel:
            cursor.setPosition(block_start + tok_start)
            if action_type == "prefix":
                cursor.insertText(f"{text} ")
            else:
                cursor.insertText(f"-{text}")
            ed.setTextCursor(cursor)
            return

        # --- 3. Parsing robusto: nota + dita esistenti + durata ---
        # SALVA PREFISSO e SUFFISSO per non perderli quando ricostruiamo.
        # Es. token = "<bf-4-\\di>(\\sa": prefisso="", suffisso="(\\sa"
        # Es. token = "<c-1>4)\\so": prefisso="", suffisso=")\\so"
        # Es. token = "g'4": prefisso="", suffisso=""
        prefix = ""
        suffix = ""

        is_chord_fragment = False
        m_chord = re.match(r'^<([^>]*)>([\d\.]*)', sel)
        if m_chord:
            inner = m_chord.group(1)
            durata = m_chord.group(2)
            parti = inner.split('-')
            nota_pura = parti[0]
            dita_esistenti = [p for p in parti[1:] if p]
            _m_nc = re.match(r'^(.*?)(\\[1-6])$', nota_pura)
            if _m_nc:
                nota_pura = _m_nc.group(1)
                dita_esistenti = [_m_nc.group(2)] + dita_esistenti
            match_end = m_chord.end()
            suffix = sel[match_end:]
        elif sel.startswith('<') and '>' not in sel:
            # Frammento di accordo multi-pitch: cursore dentro <e-0 f-4-...>
            # Il token catturato è "<e-0" (fino al primo spazio).
            is_chord_fragment = True
            inner_part = sel[1:]
            parti = inner_part.split('-')
            nota_pura = parti[0]
            dita_esistenti = [p for p in parti[1:] if p]
            durata = ''
        else:
            m_note = re.match(r"^([a-gA-G][',is]*[!\?]?)(\\[1-6])?([\d\.]*)", sel)
            if m_note:
                nota_pura = m_note.group(1)
                corda_attaccata = m_note.group(2) or ''
                durata = m_note.group(3)
                match_end = m_note.end()
                suffix = sel[match_end:]
            else:
                nota_pura = sel
                corda_attaccata = ''
                durata = ''
            dita_esistenti = [corda_attaccata] if corda_attaccata else []

        # --- 4. Componi il nuovo testo ---
        _corda_force = (action_type == "suffix"
                        and re.match(r'^\\[1-6]$', text))
        if _corda_force:
            action_type = "fingering"

        if action_type == "fingering":
            # Nuovo: gestione robusta accordo <...> con cursore su qualsiasi pitch
            chord_info = self._find_chord_at_cursor(block_text, rel)
            if chord_info:
                lt, gt, pitch_idx, pitches = chord_info
                old_pitch = pitches[pitch_idx]
                new_pitch = self._apply_fingering_to_pitch(old_pitch, text)
                pitches[pitch_idx] = new_pitch
                new_inner = ' '.join(pitches)
                dur_end = gt + 1
                while dur_end < len(block_text) and block_text[dur_end] in '0123456789.':
                    dur_end += 1
                durata_c = block_text[gt+1:dur_end]
                s_end = dur_end
                while s_end < len(block_text) and block_text[s_end] not in ' \t\n\r':
                    s_end += 1
                suffix_c = block_text[dur_end:s_end]
                new_text = f"<{new_inner}>{durata_c}{suffix_c}"
                cursor.setPosition(block_start + lt)
                cursor.setPosition(block_start + s_end, QTextCursor.MoveMode.KeepAnchor)
                cursor.beginEditBlock()
                cursor.insertText(new_text)
                cursor.endEditBlock()
                cursor.setPosition(block_start + lt + len(new_text))
                ed.setTextCursor(cursor)
                ed.setFocus()
                return
            # Fallback al parsing originale (comportamento precedente)
            is_new_sx = text.isdigit()
            is_new_dx = text.startswith('\\d') or text in ('\\p', '\\i', '\\m', '\\a')
            is_new_corda = bool(re.match(r'^\\[1-6]$', text))

            def is_corda(p): return bool(re.match(r'^\\[1-6]$', p))
            def is_sx(p): return p.isdigit()
            def is_dx(p): return p.startswith('\\d') or p in ('\\p', '\\i', '\\m', '\\a')

            corde_nuove = []
            sx_nuove = []
            dx_nuove = []
            resto_nuovo = []
            for p in dita_esistenti:
                if is_corda(p):
                    if is_new_corda:
                        continue
                    corde_nuove.append(p)
                elif is_sx(p):
                    if is_new_sx:
                        continue
                    sx_nuove.append(p)
                elif is_dx(p):
                    if is_new_dx:
                        continue
                    dx_nuove.append(p)
                else:
                    resto_nuovo.append(p)
            if is_new_corda:
                corde_nuove.append(text)
            elif is_new_sx:
                sx_nuove.append(text)
            else:
                dx_nuove.append(text)

            sezione_corde = "".join(corde_nuove)
            dita_nuove = sx_nuove + dx_nuove + resto_nuovo
            sezione_dita = "-" + "-".join(dita_nuove) if dita_nuove else ""
            if is_chord_fragment:
                new_text = f"<{nota_pura}{sezione_corde}{sezione_dita}"
            else:
                new_text = f"{prefix}<{nota_pura}{sezione_corde}{sezione_dita}>{durata}{suffix}"
        elif action_type == "markup":
            new_text = f"{sel}-{text}"
        elif action_type == "prefix":
            new_text = f"{text} {sel}"
        elif action_type == "suffix":
            new_text = f"{sel}{text}"
        else:
            new_text = f"{sel} {text}"

        # --- 5. Sostituisci il token e posiziona il cursore in fondo ---
        cursor.setPosition(block_start + tok_start)
        cursor.setPosition(block_start + tok_end, QTextCursor.MoveMode.KeepAnchor)
        cursor.insertText(new_text)
        cursor.setPosition(block_start + tok_start + len(new_text))
        ed.setTextCursor(cursor)
        ed.setFocus()
    
    def create_quick_insert_dock(self):
        from PyQt6.QtWidgets import (QDockWidget, QWidget, QVBoxLayout, QGridLayout,
                                     QToolButton, QScrollArea)
        from PyQt6.QtCore import Qt

        self.quick_dock = QDockWidget("Inserimento Veloce", self)
        self.quick_dock.setObjectName("QuickInsertDock")
        self.quick_dock.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # La larghezza verra' calcolata automaticamente al toggle in base
        # al sizeHint del contenuto (vedi _toggle_quick_dock).
        self._quick_container = None  # sara' impostato dopo

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setObjectName("QuickDockScroll")
        scroll.setStyleSheet("QScrollArea { border: none; background-color: #2b2b2b; }")
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        container = QWidget()
        container.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        btn_style = """
            QToolButton {
                background-color: #3c3c3c;
                border: 1px solid #555555;
                border-radius: 2px;
                color: #d3d3d3;
                font-weight: bold;
                font-size: 11px;
                padding: 0px;
            }
            QToolButton:hover { background-color: #4a4a4a; border: 1px solid #888888; }
            QToolButton:pressed { background-color: #ff7800; color: white; }
        """

        # --- Sezione collassabile (QToolBox-like) ---
        class CollapsibleSection(QWidget):
            def __init__(self, title, expanded=False, parent=None):
                super().__init__(parent)
                self.is_expanded = expanded
                self._title = title

                outer = QVBoxLayout(self)
                outer.setContentsMargins(0, 0, 0, 0)
                outer.setSpacing(0)

                self.header = QToolButton()
                self.header.setText(("\u25bc " if expanded else "\u25b6 ") + title)
                self.header.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                self.header.setStyleSheet("""
                    QToolButton {
                        background-color: #323232;
                        border: none;
                        border-bottom: 1px solid #444;
                        color: #a8d1ff;
                        font-weight: bold;
                        font-size: 11px;
                        text-align: left;
                        padding: 4px 6px;
                    }
                    QToolButton:hover { background-color: #3c3c3c; }
                """)
                self.header.setObjectName("CollapsibleHeader")
                self.header.clicked.connect(self.toggle)
                outer.addWidget(self.header)

                self.content = QWidget()
                self.content.setObjectName("CollapsibleContent")
                self.content.setStyleSheet("background-color: #2b2b2b;")
                self.content_layout = QVBoxLayout(self.content)
                self.content_layout.setContentsMargins(4, 4, 4, 4)
                self.content_layout.setSpacing(4)
                outer.addWidget(self.content)
                self.content.setVisible(expanded)

            def add_widget(self, widget):
                self.content_layout.addWidget(widget)

            def toggle(self):
                self.is_expanded = not self.is_expanded
                self.content.setVisible(self.is_expanded)
                self.header.setText(("\u25bc " if self.is_expanded else "\u25b6 ") + self._title)

        from PyQt6.QtGui import QFont, QFontDatabase

        # Font con copertura per i simboli musicali Unicode (U+1D100-U+1D1FF).
        # Qt NON fa fallback automatico su questi glifi: vanno assegnati a mano.
        music_font_family = None
        for fam in ("Noto Music", "NotoMusic", "Bravura", "Leland"):
            if fam in QFontDatabase.families():
                music_font_family = fam
                break
        if music_font_family:
            print(f"[GalileVi] Font musicale per le chiavi: {music_font_family}")
        else:
            print("[GalileVi] Nessun font musicale trovato.")

        def make_grid(buttons, action_type, cols=4, btn_size=26, use_music_font=False, wrap_with=None):
            grid_w = QWidget()
            grid = QGridLayout(grid_w)
            grid.setSpacing(2)
            grid.setContentsMargins(0, 0, 0, 0)
            row, col = 0, 0
            for text, cmd in buttons:
                btn = QToolButton()
                btn.setText(text)
                if isinstance(btn_size, tuple):
                    btn.setFixedSize(*btn_size)
                else:
                    btn.setFixedSize(btn_size, btn_size)
                if use_music_font and music_font_family:
                    btn.setStyleSheet("""
                        QToolButton {
                            background-color: #3c3c3c;
                            border: 1px solid #555555;
                            border-radius: 2px;
                            color: #d3d3d3;
                            padding: 0px;
                        }
                        QToolButton:hover { background-color: #4a4a4a; border: 1px solid #888888; }
                        QToolButton:pressed { background-color: #ff7800; color: white; }
                    """)
                    fnt = btn.font()
                    fnt.setFamily(music_font_family)
                    fnt.setPointSize(14)
                    fnt.setBold(False)
                    btn.setFont(fnt)
                else:
                    btn.setStyleSheet(btn_style)
                # objectName per restyle dinamico da _apply_widget_styles
                btn.setObjectName(
                    "QuickDockButtonMusic" if use_music_font else "QuickDockButton"
                )
                btn.setToolTip(f"Inserisce: {cmd}")
                btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                if wrap_with:
                    btn.clicked.connect(lambda checked=False, c=cmd, at=action_type, ww=wrap_with: self._try_wrap_or_insert(c, at, ww))
                else:
                    btn.clicked.connect(lambda checked=False, c=cmd, at=action_type: self.smart_insert_cmd(c, at))
                grid.addWidget(btn, row, col)
                col += 1
                if col >= cols:
                    col = 0
                    row += 1
            grid.setColumnStretch(cols, 1)
            return grid_w

        # --- Mano Sinistra (aperta) ---
        s = CollapsibleSection("Mano Sinistra", expanded=True)
        s.add_widget(make_grid(
            [("0", "0"), ("1", "1"), ("2", "2"), ("3", "3"), ("4", "4")],
            "fingering"))
        layout.addWidget(s)

        # --- Mano Destra Appoggiato ---
        s = CollapsibleSection("Mano Destra (Appoggiato)")
        s.add_widget(make_grid(
            [("p", "\\dp"), ("i", "\\di"), ("m", "\\dm"), ("a", "\\da")],
            "fingering"))
        layout.addWidget(s)

        # --- Mano Destra Libero ---
        s = CollapsibleSection("Mano Destra (Libero)")
        s.add_widget(make_grid(
            [("p", "\\dpn"), ("i", "\\din"), ("m", "\\dmn"), ("a", "\\dan")],
            "fingering"))
        layout.addWidget(s)

        # --- Corde ---
        s = CollapsibleSection("Corda continua")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        # Sotto il pentagramma (DOWN)
        vl.addWidget(make_grid(
            [("\u2460", "\\stu"), ("\u2461", "\\std"), ("\u2462", "\\stt"),
             ("\u2463", "\\stq"), ("\u2464", "\\stc"), ("\u2465", "\\sts")],
            "normal", wrap_with="corda"))
        # Sopra il pentagramma (UP)
        vl.addWidget(make_grid(
            [("\u2460\u2191", "\\stuu"), ("\u2461\u2191", "\\stdu"),
             ("\u2462\u2191", "\\sttu"), ("\u2463\u2191", "\\stqu"),
             ("\u2464\u2191", "\\stcu"), ("\u2465\u2191", "\\stsu")],
            "normal", wrap_with="corda"))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Corda singola (\1 \2 \3 \4 \5 \6) ---
        s = CollapsibleSection("Corda singola")
        s.add_widget(make_grid(
            [("1", "\\1"), ("2", "\\2"), ("3", "\\3"),
             ("4", "\\4"), ("5", "\\5"), ("6", "\\6")],
            "suffix"))
        layout.addWidget(s)
        # --- Barré (2 gruppi) ---
        s = CollapsibleSection("Barré")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        # Riga 1: quante corde copre il barrè (1/6..6/6). La scelta e'
        # memorizzata e applicata al prossimo tasto cliccato.
        # Bypassiamo make_grid perche' i pulsanti NON devono inserire
        # comandi, ma solo chiamare _set_barre_corda.
        def _make_corda_grid():
            from PyQt6.QtWidgets import QGridLayout, QToolButton as _QTB
            g = QWidget()
            gr = QGridLayout(g)
            gr.setSpacing(2)
            gr.setContentsMargins(0, 0, 0, 0)
            items = [("1/6", "1/6"), ("2/6", "2/6"), ("3/6", "3/6"),
                     ("4/6", "4/6"), ("5/6", "5/6"), ("6/6", "6/6")]
            r = c = 0
            for txt, corda in items:
                b = _QTB()
                b.setText(txt)
                b.setFixedSize(46, 24)
                b.setStyleSheet(btn_style)
                b.setObjectName("QuickDockButton")
                b.setToolTip(f"Barrè su {corda} corde")
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                b.clicked.connect(
                    lambda checked=False, cc=corda:
                        self._set_barre_corda(cc))
                gr.addWidget(b, r, c)
                c += 1
                if c >= 3:
                    c = 0
                    r += 1
            # Reset
            b = _QTB()
            b.setText("Reset")
            b.setFixedSize(46, 24)
            b.setStyleSheet(btn_style)
            b.setObjectName("QuickDockButton")
            b.setToolTip("Rimuovi la selezione corde")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda checked=False: self._set_barre_corda(''))
            gr.addWidget(b, r, c)
            return g
        vl.addWidget(_make_corda_grid())
        # Riga 2: tasto (I-VIII) -> produce \barre #4 "[corda ]tasto" ...
        vl.addWidget(make_grid(
            [("I", "I"), ("II", "II"), ("III", "III"), ("IV", "IV"),
             ("V", "V"), ("VI", "VI"), ("VII", "VII"), ("VIII", "VIII")],
            "normal", cols=4, wrap_with="barre"))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Rimuovi ---
        s = CollapsibleSection("Rimuovi")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("Rimuovi corda", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_corda"))
        vl.addWidget(make_grid(
            [("Rimuovi barre", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_barre"))
        vl.addWidget(make_grid(
            [("Rimuovi dita SX", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_dita_sx"))
        vl.addWidget(make_grid(
            [("Rimuovi dita DX", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_dita_dx"))
        vl.addWidget(make_grid(
            [("Rimuovi dita (tutte)", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_dita"))
        vl.addWidget(make_grid(
            [("Rimuovi tutto", "x")],
            "normal", cols=1, btn_size=(120, 24), wrap_with="remove_all"))
        s.add_widget(w)
        layout.addWidget(s)


        # --- Dinamiche ---
        s = CollapsibleSection("Dinamiche")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("pp", "\\pp"), ("p", "\\p"), ("mp", "\\mp"),
             ("mf", "\\mf"), ("f", "\\f"), ("ff", "\\ff")],
            "normal"))
        vl.addWidget(make_grid(
            [("sfz", "\\sfz"), ("fp", "\\fp"), ("cresc.", "\\cresc"),
             ("dim.", "\\decresc"), ("\\<", "\\<"), ("\\>", "\\>")],
            "normal", cols=3, btn_size=(46, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Indicazioni estese ---
        s = CollapsibleSection("Indicazioni estese")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("8va", "\\ottava #1"), ("8vb", "\\ottava #-1"),
             ("15ma", "\\ottava #2"), ("15mb", "\\ottava #-2"),
             ("Fine", "\\ottava #0")],
            "prefix", cols=2, btn_size=(60, 26)))
        vl.addWidget(make_grid(
            [("Resp.", "\\breathe"), ("Cesura", "\\caesura"),
             ("Segno", "\\segno"), ("Coda", "\\coda")],
            "normal", cols=2, btn_size=(60, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Segni rapidi (abbreviazioni articolazioni) ---
        s = CollapsibleSection("Segni rapidi")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [(">", "->"), ("^", "-^"), ("!", "-!"),
             (".", "-."), ("-", "--"), ("_", "-_")],
            "suffix", cols=3, btn_size=(40, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Abbellimenti ---
        s = CollapsibleSection("Abbellimenti")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("tr", "\\trill"), ("mord", "\\mordent"),
             ("prall", "\\prall"), ("turn", "\\turn")],
            "normal", cols=4, btn_size=(40, 26)))
        vl.addWidget(make_grid(
            [("prallprall", "\\prallprall"),
             ("prallmord", "\\prallmordent"),
             ("upprall", "\\upprall"),
             ("downprall", "\\downprall"),
             ("upmord", "\\upmordent"),
             ("downmord", "\\downmordent"),
             ("revturn", "\\reverseturn"),
             ("slashturn", "\\slashturn"),
             ("haydn", "\\haydnturn")],
            "normal", cols=3, btn_size=(60, 26)))
        vl.addWidget(make_grid(
            [("fermata", "\\fermata"),
             ("shortf", "\\shortfermata"),
             ("longf", "\\longfermata"),
             ("vlongf", "\\verylongfermata"),
             ("gliss", "\\glissando")],
            "normal", cols=2, btn_size=(66, 26)))
        vl.addWidget(make_grid(
            [("acc", "\\acciaccatura"), ("app", "\\appoggiatura"),
             ("grace", "\\grace")],
            "prefix", cols=2, btn_size=(60, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Gruppi irregolari ---
        s = CollapsibleSection("Gruppi irregolari")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("3:2", "\\tuplet 3/2 { }"), ("5:4", "\\tuplet 5/4 { }"),
             ("6:4", "\\tuplet 6/4 { }"), ("7:4", "\\tuplet 7/4 { }"),
             ("9:8", "\\tuplet 9/8 { }"), ("2:3", "\\tuplet 2/3 { }"),
             ("4:5", "\\tuplet 4/5 { }"), ("4:7", "\\tuplet 4/7 { }")],
            "prefix", cols=2, btn_size=(66, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Tempi & Metri ---
        s = CollapsibleSection("Tempi & Metri")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("2/4", "\\time 2/4"), ("3/4", "\\time 3/4"),
             ("4/4", "\\time 4/4"), ("6/8", "\\time 6/8"),
             ("3/8", "\\time 3/8"), ("5/4", "\\time 5/4"),
             ("2/2", "\\time 2/2"), ("9/8", "\\time 9/8")],
            "prefix", cols=4, btn_size=(40, 26)))
        vl.addWidget(make_grid(
            [("partial 4", "\\partial 4"), ("partial 8", "\\partial 8"),
             ("partial 16", "\\partial 16")],
            "prefix", cols=3, btn_size=(66, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Tonalità & Chiavi ---
        s = CollapsibleSection("Tonalità & Chiavi")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        # Chiavi
        vl.addWidget(make_grid(
            [("\U0001D11E treble",   "\\\\clef treble"),
             ("\U0001D122 bass",       "\\\\clef bass"),
             ("\U0001D11E treble_8", "\\\\clef \"treble_8\""),
             ("\U0001D122 bass_8",     "\\\\clef \"bass_8\""),
             ("\U0001D121 alto",     "\\\\clef alto"),
             ("\U0001D121 tenor",    "\\\\clef tenor")],
            "prefix", cols=2, btn_size=(96, 32), use_music_font=True))
        # Maggiori
        vl.addWidget(make_grid(
            [("C", "\\key c \\major"), ("G", "\\key g \\major"),
             ("D", "\\key d \\major"), ("A", "\\key a \\major"),
             ("E", "\\key e \\major"), ("F", "\\key f \\major"),
             ("Bb", "\\key bes \\major")],
            "prefix", cols=4, btn_size=(40, 26)))
        # Minori
        vl.addWidget(make_grid(
            [("Am", "\\key a \\minor"), ("Em", "\\key e \\minor"),
             ("Bm", "\\key b \\minor"), ("Dm", "\\key d \\minor"),
             ("Gm", "\\key g \\minor"), ("Cm", "\\key c \\minor")],
            "prefix", cols=3, btn_size=(66, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Testo & Markup ---
        s = CollapsibleSection("Testo & Markup")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("markup", "\\markup"), ("mark", "\\mark"),
             ("textMark", "\\textMark"), ("textEndMark", "\\textEndMark")],
            "prefix", cols=2, btn_size=(66, 26)))
        vl.addWidget(make_grid(
            [("italic", "\\italic"), ("bold", "\\bold"),
             ("underline", "\\underline"), ("smallCaps", "\\smallCaps")],
            "normal", cols=2, btn_size=(66, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Ripetizioni & Segni ---
        s = CollapsibleSection("Ripetizioni & Segni")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("volta 2", "\\repeat volta 2 { }"), ("volta 3", "\\repeat volta 3 { }"),
             ("alternative", "\\alternative { }"), ("unfold", "\\repeat unfold 2 { }"),
             ("percent 2", "\\repeat percent 2 { }"),
             ("percent 4", "\\repeat percent 4 { }")],
            "prefix", cols=2, btn_size=(66, 26)))
        vl.addWidget(make_grid(
            [("\\|\\|", "\\bar \"||\""), ("|.", "\\bar \"|.\""),
             ("|:|", "\\bar \"|:\""), (":|.", "\\bar \":|.\""),
             (".|", "\\bar \".|\"")],
            "normal", cols=3, btn_size=(50, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Articolazioni ---
        s = CollapsibleSection("Articolazioni")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("stacc.", "-."), ("staccatiss.", "-!"),
             ("tenuto", "--"), ("accent", "->"),
             ("marcato", "-^"), ("portato", "-_"),
             ("stopped", "-+")],
            "suffix", cols=3, btn_size=(50, 26)))
        vl.addWidget(make_grid(
            [("fermata", "\\fermata"), ("upbow", "\\upbow"),
             ("downbow", "\\downbow"), ("arco", "\\arco"),
             ("open", "\\open"),
             ("espress.", "\\espressivo"),
             ("flageolet", "\\flageolet"),
             ("harmonic", "\\harmonic"),
             ("laissez", "\\laissezVibrer"),
             ("snappizz.", "\\snappizzicato")],
            "markup", cols=2, btn_size=(66, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Timbro ---
        s = CollapsibleSection("Timbro")
        s.add_widget(make_grid(
            [("Quasi tasto", "\\qt"), ("Tra buca", "\\tbp"),
             ("Sul ponte", "\\po"), ("Normale", "\\no")],
            "markup", cols=2, btn_size=60))
        layout.addWidget(s)

        # --- Utility (2 gruppi) ---
        s = CollapsibleSection("Utility")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("Pause ON", "\\mergeRestsOn"), ("Pause OFF", "\\mergeRestsOff"),
             ("Gliss. Acc.", "\\chordGlissando"), ("Salta Gliss.", "\\gls")],
            "normal", cols=2, btn_size=60))
        vl.addWidget(make_grid(
            [("Rosso", "\\cred"), ("Verde", "\\cgreen"),
             ("Blu", "\\cblue"), ("Nero", "\\cblack")],
            "normal", cols=2, btn_size=60))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Includi ---
        s = CollapsibleSection("Include")
        btn_inc = QToolButton()
        btn_inc.setText("\U0001F4C4 Includi gui.ly")
        btn_inc.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn_inc.setStyleSheet(btn_style + "\nQToolButton { padding: 6px 12px; font-size: 12px; }")
        btn_inc.clicked.connect(lambda checked=False: self.smart_insert_cmd('\\\\include "gui.ly"\n', "include"))
        s.add_widget(btn_inc)
        layout.addWidget(s)

        # --- Struttura (segni di sezione, stacchi, barre speciali) ---
        s = CollapsibleSection("Struttura")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("Section", "\\section"), ("Mark", "\\mark"),
             ("Coda", "\\coda"), ("VarCoda", "\\varcoda"),
             ("Segno", "\\segno"), ("DC", "\\dc"),
             ("DC al Coda", "\\dccalCoda"),
             ("DS", "\\ds"), ("DS al Coda", "\\dsalCoda"),
             ("Fine", "\\fine")],
            "prefix", cols=2, btn_size=(66, 26)))
        vl.addWidget(make_grid(
            [("|", "\\bar \"|\""), ("||", "\\bar \"||\""),
             (".|", "\\bar \".|\""), ("|.", "\\bar \"|.\""),
             ("||.", "\\bar \"||.\""), ("dashed", "\\bar \"dashed\"")],
            "prefix", cols=3, btn_size=(46, 26)))
        vl.addWidget(make_grid(
            [("PageBreak", "\\pageBreak"), ("LineBreak", "\\lineBreak"),
             ("NoBreak", "\\noBreak")],
            "prefix", cols=1, btn_size=(100, 24)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Trillo & Ornamenti ---
        s = CollapsibleSection("Trillo & Ornamenti")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("tr", "\\trill"), ("mord", "\\mordent"),
             ("turn", "\\turn"), ("prall", "\\prall")],
            "normal", cols=2, btn_size=(60, 26)))
        vl.addWidget(make_grid(
            [("fermata", "\\fermata"), ("gliss", "\\glissando"),
             ("arpeggio", "\\arpeggio"), ("armonico", "\\harmonic")],
            "normal", cols=2, btn_size=(60, 26)))
        s.add_widget(w)
        layout.addWidget(s)

        # --- Tempo graduale ---
        s = CollapsibleSection("Tempo graduale")
        w = QWidget()
        vl = QVBoxLayout(w)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(4)
        vl.addWidget(make_grid(
            [("\\<", "\\<"), ("\\>", "\\>"), ("\\!", "\\!")],
            "normal", cols=3, btn_size=(40, 26)))
        vl.addWidget(make_grid(
            [("cresc.", "\\cresc"), ("dim.", "\\decresc")],
            "normal", cols=2, btn_size=(60, 26)))
        vl.addWidget(make_grid(
            [("rit.", "\\rit."), ("accel.", "\\accel."),
             ("a tempo", "\\aTempo")],
            "prefix", cols=1, btn_size=(100, 24)))
        s.add_widget(w)
        layout.addWidget(s)

        scroll.setWidget(container)
        self.quick_dock.setWidget(scroll)
        self._quick_container = container

        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.quick_dock)
        self.quick_dock.setVisible(True)
        self._arrange_docks()

    def _arrange_docks(self):
        """Disposizione iniziale dei dock:
            LeftDockWidgetArea:
              colonna sx: QuickDock
              colonna dx: MIDI (alto), Editor (centro), Log (basso)
        """
        from PyQt6.QtCore import Qt, QTimer

        self.setDockNestingEnabled(True)

        # QuickDock nella colonna sinistra
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.quick_dock)

        # MIDI a destra di QuickDock (split orizzontale)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.midi_dock)
        self.splitDockWidget(self.quick_dock, self.midi_dock,
                             Qt.Orientation.Horizontal)

        # Editor sotto MIDI
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.editor_dock)
        self.splitDockWidget(self.midi_dock, self.editor_dock,
                             Qt.Orientation.Vertical)

        # Log sotto Editor
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.log_dock)
        self.splitDockWidget(self.editor_dock, self.log_dock,
                             Qt.Orientation.Vertical)

        # Applica larghezza ottimale al QuickDock
        QTimer.singleShot(50, self._fit_quick_dock_width)
        QTimer.singleShot(400, self._fit_quick_dock_width)

