"""
Versione di GalileVi, letta da piu' fonti in ordine di priorita':
  1. importlib.metadata (se installato come pacchetto Python)
  2. File VERSION accanto a questo modulo (dev) o in /opt/GalileVi/ (installato)
  3. Fallback hardcoded (in caso di problemi)
"""

import os

_FALLBACK_VERSION = "1.1.7"


def get_version():
    """Ritorna la versione corrente dell'applicazione."""
    # 1. Prova importlib.metadata (se un giorno diventa pacchetto Python)
    try:
        from importlib.metadata import version as _v
        return _v("galilevi")
    except Exception:
        pass

    # 2. File VERSION nella directory del pacchetto
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "..", "VERSION"),        # dev: ~/GalileVi/VERSION
        os.path.join(here, "VERSION"),               # dentro lilyeditor/
        "/opt/GalileVi/VERSION",                     # installato da pacchetto
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    v = f.read().strip()
                    if v:
                        return v
            except Exception:
                pass

    # 3. Fallback
    return _FALLBACK_VERSION


def get_full_version():
    """Ritorna la versione con pkgrel se disponibile (es. '1.0.5-1')."""
    try:
        from importlib.metadata import version as _v
        return _v("galilevi")
    except Exception:
        pass
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(here, "..", "VERSION"),
        os.path.join(here, "VERSION"),
        "/opt/GalileVi/VERSION",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    v = f.read().strip()
                    if v:
                        return v
            except Exception:
                pass
    return _FALLBACK_VERSION
