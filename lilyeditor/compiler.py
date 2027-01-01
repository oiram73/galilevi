"""
Compilatore GNU LilyPond
"""

import subprocess
import os
from pathlib import Path
from PyQt6.QtCore import QThread, pyqtSignal, QSettings

# ==============================================================================
# 🎯 VERSIONE LILYPOND
# Il percorso viene letto da QSettings("LilyEditor", "LilyPondEditor"),
# chiave "lilypond_path". Se non impostato, si usa il valore di default
# qui sotto (o "lilypond" dal PATH).
# Modificabile dalla dialog Impostazioni di GalileVi.
# ==============================================================================
LILYPOND_CMD_DEFAULT = "lilypond"


def _find_default_include_dir():
    """Cerca una cartella di default che contenga gui.ly.
    Ordine:
      1. /opt/GalileVi/ (installato da pacchetto)
      2. ~/GalileVi/ (ambiente di sviluppo)
      3. <dir di questo file>/.. (relativa al sorgente)
    Ritorna il primo path che contiene gui.ly, o None."""
    candidates = [
        "/opt/GalileVi",
        os.path.join(os.path.expanduser("~"), "GalileVi"),
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    ]
    for c in candidates:
        try:
            if os.path.isdir(c) and os.path.isfile(os.path.join(c, "gui.ly")):
                return c
        except Exception:
            continue
    return None


def _get_lilypond_cmd():
    """Ritorna il comando lilypond configurato dall'utente, o il default."""
    settings = QSettings("LilyEditor", "LilyPondEditor")
    val = settings.value("lilypond_path", "", type=str)
    if val and os.path.exists(val):
        return val
    # Prova il default
    if os.path.exists(LILYPOND_CMD_DEFAULT):
        return LILYPOND_CMD_DEFAULT
    # Fallback: quello nel PATH
    import shutil as _sh
    which = _sh.which("lilypond")
    if which:
        return which
    return "lilypond"


# Retrocompatibilita': moduli che importano LILYPOND_CMD
LILYPOND_CMD = LILYPOND_CMD_DEFAULT

class LilyPondCompiler(QThread):
    finished = pyqtSignal(bool, str, str, str)
    progress = pyqtSignal(str)
    
    def __init__(self):
        super().__init__()
        self.file_path = None
        self.callback = None
        self.progress_callback = None
        self.include_path = ""
        # Se True, lilypond gira con nice -n 19 ionice -c 3 (priorita' bassa)
        self.use_nice = False
        # Override temporaneo dell'eseguibile (Ctrl+Shift+M), non persistente
        self.lilypond_cmd_override = None
        
    def compile(self, file_path, callback, progress_callback=None, nice=False):
        self.file_path = file_path
        self.use_nice = nice
        
        # --- Leggiamo il percorso di inclusione salvato nelle impostazioni ---
        settings = QSettings("LilyEditor", "LilyPondEditor")
        self.include_path = settings.value("lilypond_include_path", "")
        # ---------------------------------------------------------------------
        
        try:
            self.finished.disconnect()
        except TypeError:
            pass
        try:
            self.progress.disconnect()
        except TypeError:
            pass
            
        self.finished.connect(callback)
        if progress_callback:
            self.progress.connect(progress_callback)
            
        self.start()
        
    def run(self):
        if not self.file_path:
            self.finished.emit(False, "Nessun file specificato", None, None)
            return
            
        try:
            file_dir = os.path.dirname(self.file_path)
            file_name = os.path.basename(self.file_path)
            
            old_cwd = os.getcwd()
            os.chdir(file_dir)
            
            try:
                # --- Costruiamo il comando dinamicamente ---
                _exe = self.lilypond_cmd_override or _get_lilypond_cmd()
                cmd = [_exe, '--pdf']

                # ORDINE IMPORTANTE: prima l'include_path delle impostazioni
                # (dove sta il gui.ly "buono"), poi la directory del file,
                # poi le sue sottodirectory. Cosi' se ci sono piu' gui.ly in
                # giro, vince quello configurato dall'utente.
                include_dirs = []
                if self.include_path and os.path.exists(self.include_path):
                    include_dirs.append(self.include_path)
                include_dirs.append(file_dir)
                try:
                    for entry in sorted(os.listdir(file_dir)):
                        full = os.path.join(file_dir, entry)
                        if os.path.isdir(full) and not entry.startswith('.'):
                            try:
                                if any(fn.endswith('.ly')
                                       for fn in os.listdir(full)):
                                    include_dirs.append(full)
                            except OSError:
                                pass
                except OSError:
                    pass

                # Fallback UNIVERSALE: aggiungi SEMPRE in coda la cartella
                # di default con gui.ly (/opt/GalileVi o ~/GalileVi), se
                # non e' gia' nell'elenco. Cosi':
                # - se l'utente ha configurato include_path con gui.ly,
                #   quello vince (e' primo nei -I)
                # - altrimenti il default entra in coda e risolve comunque
                default_dir = _find_default_include_dir()
                if default_dir and default_dir not in include_dirs:
                    include_dirs.append(default_dir)

                for d in include_dirs:
                    cmd.extend(['-I', d])

                cmd.append(file_name)

                # Priorita' bassa se richiesto (auto-compilazione in idle)
                if self.use_nice:
                    import shutil
                    nice_prefix = []
                    if shutil.which('nice'):
                        nice_prefix = ['nice', '-n', '19']
                        if shutil.which('ionice'):
                            nice_prefix.extend(['ionice', '-c', '3'])
                    cmd = nice_prefix + cmd
                # -------------------------------------------
                
                process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1, 
                    universal_newlines=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                )
                
                for line in process.stdout:
                    clean_line = line.strip()
                    if clean_line:
                        self.progress.emit(clean_line)
                        
                process.wait()
                os.chdir(old_cwd)
                
                if process.returncode == 0:
                    pdf_path = str(Path(self.file_path).with_suffix('.pdf'))
                    midi_path = str(Path(self.file_path).with_suffix('.midi'))
                    self.finished.emit(True, "", pdf_path, midi_path)
                else:
                    self.finished.emit(False, "\nCompilazione terminata con errori.", None, None)
                    
            except FileNotFoundError:
                os.chdir(old_cwd)
                self.finished.emit(False, f"GNU LilyPond non trovato al percorso specificato:\n{LILYPOND_CMD}", None, None)
                
        except Exception as e:
            self.finished.emit(False, f"Errore durante la compilazione: {str(e)}", None, None)