import json
import os
import threading
import urllib.request

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QMessageBox
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtCore import QUrl

from lilyeditor.version import get_version

API = "https://api.github.com/repos/oiram73/galilevi/releases/latest"
DOWNLOAD = "https://oiram73.github.io/galilevi/download.html"


def _tuple(v):
    parts = []
    for p in str(v).lstrip("v").split("-")[0].split("."):
        digits = "".join(c for c in p if c.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


class _Checker(QObject):
    found = pyqtSignal(str, str)

    def run(self):
        try:
            req = urllib.request.Request(API, headers={"User-Agent": "GalileVi"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.load(r)
            tag = data.get("tag_name", "")
            url = data.get("html_url", DOWNLOAD)
            if tag and _tuple(tag) > _tuple(get_version()):
                self.found.emit(tag.lstrip("v"), url)
        except Exception:
            pass


def check_for_updates(window):
    if os.environ.get("GALILEVI_NO_UPDATE_CHECK"):
        return
    checker = _Checker(window)

    def show(version, url):
        box = QMessageBox(window)
        box.setWindowTitle("GalileVi")
        box.setText("Nuova versione disponibile: " + version)
        box.setInformativeText("Aprire la pagina di download?")
        open_btn = box.addButton("Apri download", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Più tardi", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is open_btn:
            QDesktopServices.openUrl(QUrl(DOWNLOAD))

    checker.found.connect(show)
    threading.Thread(target=checker.run, daemon=True).start()
