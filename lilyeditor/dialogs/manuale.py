import re
"""Dialog per il manuale utente di GalileVi."""
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTextBrowser, QLineEdit,
    QPushButton, QLabel, QSplitter, QListWidget, QListWidgetItem,
    QDialogButtonBox, QComboBox
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QKeySequence, QShortcut


INDICE_IT = [
    ("1. Introduzione",          "1-introduzione"),
    ("2. Requisiti",             "2-requisiti"),
    ("3. Primi passi",           "3-primi-passi"),
    ("4. Interfaccia",           "4-interfaccia"),
    ("5. Editor di testo",       "5-editor-di-testo"),
    ("6. Compilazione",          "6-compilazione"),
    ("7. Visualizzatore PDF",    "7-visualizzatore-pdf"),
    ("8. Point & Click",         "8-point--click"),
    ("9. Barra-sequencer",       "9-barra-sequencer"),
    ("10. MIDI",                 "10-midi"),
    ("11. Inserimento Veloce",   "11-inserimento-veloce"),
    ("12. Wizard nuovo spartito","12-wizard-nuovo-spartito"),
    ("13. Sposta nota",          "13-sposta-nota"),
    ("14. Temi e impostazioni",  "14-temi-e-impostazioni"),
    ("15. Trasposizione",        "15-trasposizione"),
    ("16. Scorciatoie tastiera", "16-scorciatoie-da-tastiera"),
    ("17. Risoluzione problemi", "17-risoluzione-problemi"),
    ("18. Info",                 "18-info"),
]

INDICE_EN = [
    ("1. Introduction",          "1-introduction"),
    ("2. Requirements",          "2-requirements"),
    ("3. Getting started",       "3-getting-started"),
    ("4. Interface",             "4-interface"),
    ("5. Text editor",           "5-text-editor"),
    ("6. Compilation",           "6-compilation"),
    ("7. PDF viewer",            "7-pdf-viewer"),
    ("8. Point & Click",         "8-point--click"),
    ("9. Bar-sequencer",         "9-bar-sequencer"),
    ("10. MIDI",                 "10-midi"),
    ("11. Quick Insert",         "11-quick-insert"),
    ("12. New score wizard",     "12-new-score-wizard"),
    ("13. Move note",            "13-move-note"),
    ("14. Themes and settings",  "14-themes-and-settings"),
    ("15. Transposition",        "15-transposition"),
    ("16. Keyboard shortcuts",   "16-keyboard-shortcuts"),
    ("17. Troubleshooting",      "17-troubleshooting"),
    ("18. Info",                 "18-info"),
]

# Alias per compatibilita' con codice esistente
INDICE = INDICE_IT


class ManualeDialog(QDialog):
    """Finestra del manuale utente con rendering Markdown e indice."""

    def __init__(self, parent=None, lingua="it"):
        super().__init__(parent)
        self.setWindowTitle("Manuale GalileVi")
        self.resize(1100, 750)
        self._lingua = lingua
        self._markdown = ""
        self._path = ""

        self._load_manuale()

        layout = QVBoxLayout(self)

        # Barra ricerca
        search_row = QHBoxLayout()
        search_row.addWidget(QLabel("Cerca:"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("cerca nel manuale...")
        self.search_input.returnPressed.connect(self._do_search)
        search_row.addWidget(self.search_input)
        btn_search = QPushButton("Cerca")
        btn_search.clicked.connect(self._do_search)
        search_row.addWidget(btn_search)
        search_row.addSpacing(20)
        search_row.addWidget(QLabel("Lingua:"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Italiano", "it")
        self.lang_combo.addItem("English", "en")
        self.lang_combo.currentIndexChanged.connect(self._on_lang_changed)
        search_row.addWidget(self.lang_combo)
        layout.addLayout(search_row)

        # Splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.indice = QListWidget()
        self.indice.setFixedWidth(240)
        self._popola_indice()
        self.indice.itemClicked.connect(self._goto_anchor)
        splitter.addWidget(self.indice)

        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setMarkdown(self._markdown)
        splitter.addWidget(self.browser)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        # Riga inferiore: pulsante "Apri PDF" + Chiudi
        bottom_row = QHBoxLayout()
        self.btn_pdf = QPushButton("Apri PDF del manuale")
        self.btn_pdf.setToolTip(
            "Apre la versione PDF del manuale con il visualizzatore di sistema")
        self.btn_pdf.clicked.connect(self._open_pdf)
        bottom_row.addWidget(self.btn_pdf)
        bottom_row.addStretch(1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.reject)
        bottom_row.addWidget(btns)
        layout.addLayout(bottom_row)

        QShortcut(QKeySequence("Escape"), self, self.reject)
        QShortcut(QKeySequence("Ctrl+F"), self, self._focus_search)

    def _open_pdf(self):
        """Apre il PDF del manuale (IT/EN) nel visualizzatore interno."""
        here = os.path.dirname(os.path.abspath(__file__))
        name = "MANUAL.pdf" if self._lingua == "en" else "MANUALE.pdf"
        candidates = [
            os.path.join(here, "..", "..", name),
            os.path.join("/opt/GalileVi", name),
        ]
        path = None
        for p in candidates:
            p = os.path.abspath(p)
            if os.path.isfile(p):
                path = p
                break
        if not path:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "PDF non trovato",
                f"{name} non e' presente nell'installazione.\n"
                f"Rigeneralo con: ./scripts/build_manuals_pdf.sh")
            return
        # Prova ad aprire nel pannello PDF principale della MainWindow
        mw = self.parent()
        if (mw is not None
                and hasattr(mw, "pdf_viewer")
                and mw.pdf_viewer is not None):
            try:
                mw._saved_spartito_pdf = getattr(
                    mw.pdf_viewer, "current_pdf", None)
                mw.pdf_viewer.load_pdf(path)
                try:
                    mw.status_bar.showMessage(
                        f"Manuale PDF ({'EN' if self._lingua == 'en' else 'IT'}) "
                        f"caricato nel pannello principale. "
                        f"Premi Compila per tornare alla partitura.",
                        8000)
                except Exception:
                    pass
                self.accept()
                return
            except Exception as e:
                from PyQt6.QtWidgets import QMessageBox
                QMessageBox.warning(
                    self, "Errore PDF",
                    f"Impossibile caricare {name} nel pannello principale: {e}")
                return
        # Fallback: dialog separata con PDFViewer interno
        from PyQt6.QtWidgets import QDialog, QVBoxLayout
        from PyQt6.QtCore import Qt as _Qt
        try:
            from ..pdf_viewer_gv import PDFViewer
        except Exception as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "Viewer PDF",
                f"Visualizzatore PDF non disponibile: {e}")
            return
        dlg = QDialog(self)
        dlg.setWindowTitle(
            f"Manuale PDF ({'EN' if self._lingua == 'en' else 'IT'})")
        dlg.resize(1000, 800)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(0, 0, 0, 0)
        viewer = PDFViewer()
        layout.addWidget(viewer, 1)
        dlg._manuale_viewer = viewer
        dlg._manuale_pdf_path = path
        dlg.show()
        try:
            viewer.load_pdf(path)
        except Exception as e:
            from PyQt6.QtWidgets import QMessageBox
            QMessageBox.warning(
                self, "Errore PDF",
                f"Impossibile caricare {name}: {e}")
            dlg.close()

    def _on_lang_changed(self, index):
        """Cambia manuale IT/EN e aggiorna indice."""
        lang = self.lang_combo.itemData(index)
        self._lingua = lang
        self._load_manuale()
        self.browser.setMarkdown(self._markdown)
        self._popola_indice()
        if hasattr(self, "btn_pdf"):
            self.btn_pdf.setText(
                "Open manual PDF" if lang == "en"
                else "Apri PDF del manuale")

    def _focus_search(self):
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _popola_indice(self):
        """(Ri)popola l'indice in base alla lingua corrente."""
        self.indice.clear()
        lista = INDICE_EN if self._lingua == "en" else INDICE_IT
        for titolo, anchor in lista:
            it = QListWidgetItem(titolo)
            it.setData(Qt.ItemDataRole.UserRole, anchor)
            self.indice.addItem(it)

    def _load_manuale(self):
        here = os.path.dirname(os.path.abspath(__file__))
        if self._lingua == "en":
            candidates = [
                os.path.join(here, "..", "..", "MANUAL.md"),
                "/opt/GalileVi/MANUAL.md",
            ]
        else:
            candidates = [
                os.path.join(here, "..", "..", "MANUALE.md"),
                "/opt/GalileVi/MANUALE.md",
            ]
        self._path = None
        for p in candidates:
            p = os.path.abspath(p)
            if os.path.isfile(p):
                self._path = p
                break
        if not self._path:
            lang_name = "MANUAL.md" if self._lingua == "en" else "MANUALE.md"
            self._markdown = f"# Errore\n\n{lang_name} non trovato."
            return
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                self._markdown = f.read()
            # Sostituisce la versione hardcoded con quella reale dell'app
            try:
                from .. import __version__
                import re as _re
                self._markdown = _re.sub(
                    r"\*\*Versione\*\*: [^\n]+",
                    f"**Versione**: {__version__}",
                    self._markdown,
                )
                self._markdown = _re.sub(
                    r"\*\*Version\*\*: [^\n]+",
                    f"**Version**: {__version__}",
                    self._markdown,
                )
            except Exception:
                pass  # Se fallisce, lascia il testo com'e'
        except Exception as e:
            self._markdown = f"# Errore\n\n{e}"

    def _goto_anchor(self, item):
        """Porta in cima alla viewport la sezione dell'indice."""
        from PyQt6.QtGui import QTextCursor
        titolo = item.text()  # "13. Sposta nota"
        doc = self.browser.document()

        # 1) Cerca blocco che inizia con "N." (heading renderizzato)
        mm = re.match(r"^(\d+)\.", titolo)
        if not mm:
            return
        numero = mm.group(1) + "."

        target_block = None
        block = doc.begin()
        while block.isValid():
            txt = block.text().strip()
            if txt.startswith(numero) and len(txt) < 80:
                target_block = block
                break
            block = block.next()

        if target_block is None:
            # Fallback: usa find() classico
            found = doc.find(titolo)
            if not found.isNull():
                target_block = found.block()
            else:
                return

        # 2) Posiziona cursore sul blocco
        cur = QTextCursor(target_block)
        self.browser.setTextCursor(cur)

        # 3) Forza scroll in cima
        self.browser.ensureCursorVisible()
        rect = self.browser.cursorRect(cur)
        sb = self.browser.verticalScrollBar()
        sb.setValue(sb.value() + rect.top() - 5)


    def _do_search(self):
        txt = self.search_input.text()
        if not txt:
            return
        if not self.browser.find(txt):
            self.browser.moveCursor(
                self.browser.textCursor().MoveOperation.Start)
            self.browser.find(txt)
