#!/usr/bin/env python3
"""
LilyPond Editor - Applicazione desktop per l'editing di file LilyPond
Basato su PyQt6
"""

import sys
import os
os.environ["QT_LOGGING_RULES"] = "qt.widgets.layout=false" # Zittisce i borbottii dei dock
if sys.platform.startswith("linux"):
    os.environ.setdefault("QT_QPA_PLATFORMTHEME", "kde")

# Se non siamo nel virtual environment e questo esiste, ri-esegui con il python del venv
venv_python = os.path.join(os.path.dirname(os.path.abspath(__file__)), "venv", "bin", "python")
if (os.path.exists(venv_python)
        and sys.executable != venv_python
        and "GALILEVI_INSTALLED" not in os.environ):
    os.execv(venv_python, [venv_python] + sys.argv)


# --- CRASH LOGGING ---
# Cattura sia eccezioni Python (excepthook) sia segfault C-level
# (faulthandler) e li scrive su ~/.local/share/GalileVi/crash.log.
# Duplica anche stderr su file per catturare warning di Qt/PyMuPDF.
import faulthandler as _faulthandler
import traceback as _traceback
from datetime import datetime as _datetime

_crash_dir = os.path.expanduser("~/.local/share/GalileVi")
try:
    os.makedirs(_crash_dir, exist_ok=True)
    _crash_log_path = os.path.join(_crash_dir, "crash.log")
    _crash_log = open(_crash_log_path, "a", encoding="utf-8", buffering=1)
    _crash_log.write(
        f"\n\n===== Sessione {_datetime.now().isoformat(timespec='seconds')} =====\n"
    )
    _crash_log.write(f"  argv: {' '.join(sys.argv)}\n")
    _crash_log.write(f"  python: {sys.version.split()[0]}\n")
    _faulthandler.enable(file=_crash_log, all_threads=True)
except Exception as _e:
    _crash_log = None
    _crash_log_path = None
    print(f"[STARTUP] Impossibile aprire crash log: {_e}", file=sys.stderr)


class _TeeStream:
    """Duplica stderr su file (crash.log) e sul terminale originale."""
    def __init__(self, original, log_file):
        self._original = original
        self._log = log_file

    def write(self, data):
        for s in (self._original, self._log):
            if s is None:
                continue
            try:
                s.write(data)
                s.flush()
            except Exception:
                pass

    def flush(self):
        for s in (self._original, self._log):
            if s is None:
                continue
            try:
                s.flush()
            except Exception:
                pass


_original_stderr = sys.stderr
if _crash_log is not None:
    sys.stderr = _TeeStream(_original_stderr, _crash_log)


def _uncaught_exception(exc_type, exc_value, exc_tb):
    """Scrive un traceback completo nel log su eccezioni Python non gestite."""
    for stream in (_crash_log, _original_stderr):
        if stream is None:
            continue
        try:
            stream.write("\n===== UNCAUGHT EXCEPTION =====\n")
            _traceback.print_exception(
                exc_type, exc_value, exc_tb, file=stream)
            stream.flush()
        except Exception:
            pass


sys.excepthook = _uncaught_exception
if _crash_log_path:
    print(f"[STARTUP] Crash log: {_crash_log_path}")
# --- FINE CRASH LOGGING ---


from PyQt6.QtWidgets import QApplication, QSplashScreen
# Aggiunto QIcon all'importazione!
from PyQt6.QtGui import QPixmap, QIcon
from PyQt6.QtCore import Qt, QTimer, QEventLoop, qInstallMessageHandler
from lilyeditor.main_window import MainWindow

# --- TRAPPOLA PER I MESSAGGI DEL TERMINALE ---
def silent_qt_messages(mode, context, message):
    if "resizeDocks" in message:
       return  # silenzia solo quello specifico avviso
    # Tutto il resto va su stderr come farebbe Qt di default
    sys.stderr.write(message + "\n")
    sys.stderr.flush()
# ---------------------------------------------

def _find_lilypond():
    """Ritorna il path di LilyPond o None se non trovato."""
    import shutil
    # 1) Prova la logica di compiler.py (rispetta QSettings)
    try:
        from lilyeditor.compiler import _get_lilypond_cmd
        cmd = _get_lilypond_cmd()
        if cmd and shutil.which(cmd):
            return cmd
        # _get_lilypond_cmd puo' ritornare un path assoluto
        import os as _os
        if cmd and _os.path.isfile(cmd):
            return cmd
    except Exception:
        pass
    # 2) Fallback: shutil.which
    p = shutil.which("lilypond")
    if p:
        return p
    # 3) Fallback: path comuni
    import os as _os
    for candidate in (
        "/home/mario/bin/lilypond-2.24.4/bin/lilypond",
        "/usr/bin/lilypond",
        "/usr/local/bin/lilypond",
    ):
        if _os.path.isfile(candidate) and _os.access(candidate, _os.X_OK):
            return candidate
    return None


def _warn_missing_lilypond(parent=None):
    """Mostra un avviso non bloccante se LilyPond non e' installato."""
    from PyQt6.QtWidgets import QMessageBox
    msg = QMessageBox(parent)
    msg.setIcon(QMessageBox.Icon.Warning)
    msg.setWindowTitle("LilyPond non trovato")
    msg.setText("LilyPond non e' installato o non e' raggiungibile.")
    msg.setInformativeText(
        "Senza LilyPond GalileVi non puo' compilare i file .ly.\n\n"
        "Puoi comunque aprire e modificare i sorgenti, ma non generare "
        "PDF ne' MIDI.\n\n"
        "Installa LilyPond e configura il percorso in:\n"
        "  Modifica -> Impostazioni -> LilyPond\n\n"
        "Su Arch/Manjaro:\n"
        "  sudo pacman -S lilypond\n\n"
        "Su Debian/Mint/Ubuntu:\n"
        "  sudo apt install lilypond\n\n"
        "Oppure scarica da lilypond.org."
    )
    msg.setStandardButtons(QMessageBox.StandardButton.Ok)
    msg.exec()


def _try_send_to_existing_instance(paths):
    """Se un'altra istanza e' gia' in ascolto, invia i path e ritorna True."""
    from PyQt6.QtNetwork import QLocalSocket
    name = "galilevi-single-instance"
    sock = QLocalSocket()
    sock.connectToServer(name)
    if not sock.waitForConnected(300):
        return False
    payload = "\n".join(paths) + "\n"
    sock.write(payload.encode("utf-8"))
    sock.flush()
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def _start_ipc_server(window):
    """Avvia il QLocalServer che riceve i path dalle istanze successive."""
    from PyQt6.QtNetwork import QLocalServer
    name = "galilevi-single-instance"
    QLocalServer.removeServer(name)
    srv = QLocalServer()
    if not srv.listen(name):
        print(f"[IPC] listen fallita: {srv.errorString()}")
        return None

    def _on_new_connection():
        conn = srv.nextPendingConnection()
        if conn is None:
            return

        def _read():
            data = bytes(conn.readAll()).decode("utf-8", errors="ignore")
            paths = [p.strip() for p in data.splitlines() if p.strip()]
            if not paths:
                try:
                    window.raise_()
                    window.activateWindow()
                except Exception:
                    pass
            for p in paths:
                if os.path.isfile(p):
                    try:
                        window.open_specific_file(p)
                        window.raise_()
                        window.activateWindow()
                    except Exception as e:
                        print(f"[IPC] errore apertura {p}: {e}")
            conn.disconnectFromServer()

        conn.readyRead.connect(_read)
        conn.disconnected.connect(conn.deleteLater)

    srv.newConnection.connect(_on_new_connection)
    return srv


def main():
    # Attiva il silenziatore prima di avviare l'app
    qInstallMessageHandler(silent_qt_messages)
    
    _early_file_args = [a for a in sys.argv[1:] if os.path.isfile(a)]
    app = QApplication(sys.argv)
    if _try_send_to_existing_instance(_early_file_args):
        sys.exit(0)
    try:
        from PyQt6.QtGui import QIcon
        QIcon.setThemeName("breeze-dark")
    except Exception:
        pass

    try:
        from PyQt6.QtGui import QFontDatabase
        QFontDatabase.setApplicationEmojiFontFamilies(["Noto Color Emoji"])
    except Exception:
        pass

    # --- TRADUZIONI ITALIANE PER I DIALOGHI STANDARD QT ---
    # Carica il file .qm italiano di Qt (bottoni Save/Discard/Cancel,
    # menu contestuali, ecc.). Senza questo i bottoni restano in inglese
    # anche con messaggi personalizzati in italiano.
    try:
        from PyQt6.QtCore import QTranslator, QLocale, QLibraryInfo
        _qt_translator = QTranslator()
        _qt_tr_path = QLibraryInfo.path(
            QLibraryInfo.LibraryPath.TranslationsPath)
        if _qt_translator.load(
                QLocale("it"), "qt", "_", _qt_tr_path):
            app.installTranslator(_qt_translator)
            print(f"[i18n] Traduzioni Qt italiane caricate da {_qt_tr_path}")
        else:
            print(f"[i18n] Nessuna traduzione Qt italiane trovata in "
                  f"{_qt_tr_path} (bottoni standard resteranno in inglese)")
    except Exception as e:
        print(f"[i18n] Impossibile caricare traduzioni Qt: {e}")
    # ------------------------------------------------------

    app.setApplicationName("GalileVi")
    app.setOrganizationName("LilyEditor")
    # Forza lo stile Fusion: il platform theme KDE altrimenti sovrascrive
    # i colori impostati via QSS. Fusion rispetta il QSS, KDE continua
    # a gestire i dialoghi nativi (file picker, notifiche, ecc.).
    app.setStyle("Fusion")
        
    # --- FIX: ICONA GLOBALE E UNIFICAZIONE SULLA BARRA (KDE/WAYLAND) ---
    current_dir = os.path.dirname(os.path.abspath(__file__))
    
    # Imposta l'icona ufficiale dell'applicazione (assicurati che il file si chiami così)
    icon_path = os.path.join(current_dir, "galilevi_icon.png") 
    app.setWindowIcon(QIcon(icon_path))
    
    # Questo comando impedisce lo sdoppiamento sulla barra di KDE
    app.setDesktopFileName("galilevi") 
    # -------------------------------------------------------------------
    
    # --- CONFIGURAZIONE SPLASH SCREEN ---
    # Cerca 'splash.jpg' (nome fisso, standard). Se non lo trova, cerca
    # il primo 'splash_*.jpg' (retrocompatibilita' con vecchi nomi).
    # Cosi' basta sostituire il file 'splash.jpg' ad ogni aggiornamento.
    def _find_splash(base_dir):
        # 1. Nome fisso
        p = os.path.join(base_dir, "splash.jpg")
        if os.path.exists(p):
            return p
        # 2. Fallback: primo splash_*.jpg in ordine alfabetico inverso
        try:
            import glob
            candidates = sorted(glob.glob(os.path.join(base_dir, "splash_*.jpg")))
            if candidates:
                return candidates[-1]
        except Exception:
            pass
        return None

    image_path = _find_splash(current_dir)
    if not image_path:
        print("[GalileVi] ATTENZIONE: nessuno splash trovato "
              "(cerca 'splash.jpg' o 'splash_*.jpg')")

    # Carica l'immagine originale
    pixmap = QPixmap(image_path) if image_path else QPixmap()
    
    # Ridimensiona l'immagine (es. larghezza 700, altezza 500)
    pixmap = pixmap.scaled(
        700, 
        500, 
        Qt.AspectRatioMode.KeepAspectRatio, 
        Qt.TransformationMode.SmoothTransformation
    )
    
    splash = None
    if sys.platform != "win32":
        splash = QSplashScreen(pixmap, Qt.WindowType.WindowStaysOnTopHint)
        splash.show()
    
    # Pausa NON BLOCCANTE ridotta a 1.5 secondi (1500 millisecondi)
    loop = QEventLoop()
    QTimer.singleShot(1500, loop.quit)
    loop.exec()
    # ------------------------------------
    
    if os.environ.get("GALILEVI_MINIMAL") == "1":
        from PyQt6.QtWidgets import QMainWindow, QLabel
        window = QMainWindow()
        window.setCentralWidget(QLabel("GalileVi minimal OK"))
        window.resize(500, 300)
    else:
        window = MainWindow()
    window.show()

    _ipc_server = _start_ipc_server(window)

    _file_args = [a for a in sys.argv[1:] if os.path.isfile(a)]
    for _fp in _file_args:
        try:
            window.open_specific_file(_fp)
        except Exception as _e:
            print(f"[CLI] errore apertura {_fp}: {_e}")

    if splash is not None:
        splash.finish(window)

    from lilyeditor.update_check import check_for_updates
    QTimer.singleShot(2500, lambda: check_for_updates(window))

    # Controlla LilyPond (avviso non bloccante se manca)
    if _find_lilypond() is None:
        from PyQt6.QtCore import QTimer as _QTimer
        _QTimer.singleShot(300, lambda: _warn_missing_lilypond(window))

    sys.exit(app.exec())

if __name__ == "__main__":
    main()