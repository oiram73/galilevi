"""Dialog di confronto tra due PDF con diff colorato pixel-level.

Modalità normale: due pane affiancati (A = PDF corrente, B = PDF scelto).
Modalità diff: la pane B mostra una mappa colorata del confronto:
  - nero  = pixel presenti in entrambi i PDF
  - rosso = pixel solo nel PDF corrente (A)
  - blu   = pixel solo nel PDF di confronto (B)
  - bianco = sfondo in entrambi
"""

import os
from typing import Optional

try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:  # pragma: no cover
    import fitz  # PyMuPDF < 1.24

try:
    from PIL import Image, ImageChops
    _HAS_PIL = True
except ImportError:  # pragma: no cover
    _HAS_PIL = False

from PyQt6.QtCore import Qt, QSettings
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSpinBox, QCheckBox, QFileDialog, QSplitter, QWidget,
    QMessageBox, QSizePolicy, QFrame,
)


SETTINGS_ORG = "LilyEditor"
SETTINGS_APP = "LilyPondEditor"

RENDER_DPI = 150
INK_THRESHOLD_DEFAULT = 128
COLOR_BOTH = (0, 0, 0)
COLOR_ONLY_A = (220, 0, 0)
COLOR_ONLY_B = (0, 80, 200)
COLOR_BG = (255, 255, 255)


class _PixmapPane(QLabel):
    """QLabel che mostra una pixmap scalata a KeepAspectRatio sul widget."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(240, 240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,
                           QSizePolicy.Policy.Expanding)
        self.setStyleSheet(
            "background-color: #1e1e1e; color: #dddddd;"
            "border: 1px solid #444;"
        )
        self._original: Optional[QPixmap] = None

    def set_page_pixmap(self, pix: Optional[QPixmap], placeholder: str = ""):
        self._original = pix
        if pix is None or pix.isNull():
            self.clear()
            self.setText(placeholder)
        else:
            self._update_scaled()

    def _update_scaled(self):
        if self._original is None or self._original.isNull():
            return
        scaled = self._original.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.setPixmap(scaled)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_scaled()


class PDFDiffDialog(QDialog):
    """Dialog non-modale per confrontare due PDF affiancati."""

    def __init__(self, current_pdf_path: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Confronta PDF — GalileVi")
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setModal(False)
        self.resize(1300, 920)

        self._settings = QSettings(SETTINGS_ORG, SETTINGS_APP)
        self._doc_a: Optional[fitz.Document] = None
        self._doc_b: Optional[fitz.Document] = None
        self._path_a: Optional[str] = None
        self._path_b: Optional[str] = None
        self._current_page = 0
        self._diff_mode = False
        self._swap_ab = False
        self._threshold = INK_THRESHOLD_DEFAULT

        self._build_ui()

        if current_pdf_path and os.path.isfile(current_pdf_path):
            self._load_doc_a(current_pdf_path)

        self._refresh_toolbar()
        self._render_both()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 6, 6, 6)
        root.setSpacing(6)

        file_row = QHBoxLayout()
        file_row.setSpacing(6)

        file_row.addWidget(QLabel("A (corrente):"))
        self.lbl_path_a = QLabel("(nessuno)")
        self.lbl_path_a.setStyleSheet("color: #888;")
        self.lbl_path_a.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_path_a.setMinimumWidth(300)
        file_row.addWidget(self.lbl_path_a, 1)

        self.btn_choose_a = QPushButton("Scegli A...")
        self.btn_choose_a.clicked.connect(self._choose_a)
        file_row.addWidget(self.btn_choose_a)

        file_row.addWidget(self._vsep())

        file_row.addWidget(QLabel("B (confronto):"))
        self.lbl_path_b = QLabel("(nessuno)")
        self.lbl_path_b.setStyleSheet("color: #888;")
        self.lbl_path_b.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_path_b.setMinimumWidth(300)
        file_row.addWidget(self.lbl_path_b, 1)

        self.btn_choose_b = QPushButton("Scegli B...")
        self.btn_choose_b.clicked.connect(self._choose_b)
        file_row.addWidget(self.btn_choose_b)

        root.addLayout(file_row)

        nav_row = QHBoxLayout()
        nav_row.setSpacing(6)

        self.btn_prev = QPushButton("\u25c0")
        self.btn_prev.setFixedWidth(36)
        self.btn_prev.clicked.connect(self._prev_page)
        nav_row.addWidget(self.btn_prev)

        nav_row.addWidget(QLabel("Pag."))

        self.spin_page = QSpinBox()
        self.spin_page.setMinimum(1)
        self.spin_page.setMaximum(1)
        self.spin_page.setFixedWidth(70)
        self.spin_page.valueChanged.connect(self._on_page_spin_changed)
        nav_row.addWidget(self.spin_page)

        self.lbl_total = QLabel("/ 0")
        self.lbl_total.setStyleSheet("color: #888;")
        nav_row.addWidget(self.lbl_total)

        self.btn_next = QPushButton("\u25b6")
        self.btn_next.setFixedWidth(36)
        self.btn_next.clicked.connect(self._next_page)
        nav_row.addWidget(self.btn_next)

        nav_row.addWidget(self._vsep())

        self.chk_diff = QCheckBox("Modalità Diff")
        self.chk_diff.toggled.connect(self._on_diff_toggled)
        nav_row.addWidget(self.chk_diff)

        self.chk_swap = QCheckBox("Scambia A/B")
        self.chk_swap.toggled.connect(self._on_swap_toggled)
        nav_row.addWidget(self.chk_swap)

        nav_row.addWidget(self._vsep())

        nav_row.addWidget(QLabel("Soglia:"))

        self.spin_thresh = QSpinBox()
        self.spin_thresh.setMinimum(40)
        self.spin_thresh.setMaximum(220)
        self.spin_thresh.setValue(INK_THRESHOLD_DEFAULT)
        self.spin_thresh.setFixedWidth(70)
        self.spin_thresh.setToolTip(
            "Soglia ink: pixel più scuri del valore sono considerati 'tratto'.")
        self.spin_thresh.valueChanged.connect(self._on_threshold_changed)
        nav_row.addWidget(self.spin_thresh)

        nav_row.addStretch(1)
        root.addLayout(nav_row)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.pane_a = _PixmapPane()
        self.pane_b = _PixmapPane()
        self.splitter.addWidget(self._wrap_with_label("A — PDF corrente", self.pane_a))
        self.splitter.addWidget(self._wrap_with_label("B — PDF di confronto", self.pane_b))
        self.splitter.setSizes([650, 650])
        root.addWidget(self.splitter, 1)

        self.legend = QLabel(
            '<span style="background:#000;color:#fff;padding:2px 6px;">'
            '&nbsp;nero = identico&nbsp;</span> '
            '<span style="background:#dc0000;color:#fff;padding:2px 6px;">'
            '&nbsp;rosso = solo A&nbsp;</span> '
            '<span style="background:#0050c8;color:#fff;padding:2px 6px;">'
            '&nbsp;blu = solo B&nbsp;</span>'
        )
        self.legend.setStyleSheet("color: #ccc; padding-top: 4px;")
        self.legend.setVisible(False)
        root.addWidget(self.legend)

    def _vsep(self) -> QFrame:
        f = QFrame()
        f.setFrameShape(QFrame.Shape.VLine)
        f.setFrameShadow(QFrame.Shadow.Sunken)
        return f

    def _wrap_with_label(self, title: str, pane: QWidget) -> QWidget:
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        lbl = QLabel(title)
        lbl.setStyleSheet("font-weight: bold; color: #ddd;")
        v.addWidget(lbl)
        v.addWidget(pane, 1)
        return box

    def _load_doc_a(self, path: str):
        if self._doc_a is not None:
            try:
                self._doc_a.close()
            except Exception:
                pass
            self._doc_a = None
        try:
            self._doc_a = fitz.open(path)
            self._path_a = path
        except Exception as e:
            QMessageBox.warning(self, "PDF A non valido", str(e))
            self._path_a = None

    def _load_doc_b(self, path: str):
        if self._doc_b is not None:
            try:
                self._doc_b.close()
            except Exception:
                pass
            self._doc_b = None
        try:
            self._doc_b = fitz.open(path)
            self._path_b = path
        except Exception as e:
            QMessageBox.warning(self, "PDF B non valido", str(e))
            self._path_b = None

    def _choose_a(self):
        start = self._settings.value("last_compare_pdf_a", os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli PDF A (corrente)", start, "PDF (*.pdf);;Tutti (*)")
        if path:
            self._load_doc_a(path)
            self._settings.setValue("last_compare_pdf_a", path)
            self._refresh_toolbar()
            self._reset_page_if_needed()
            self._render_both()

    def _choose_b(self):
        start = self._settings.value("last_compare_pdf", os.path.expanduser("~"))
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli PDF B (confronto)", start, "PDF (*.pdf);;Tutti (*)")
        if path:
            self._load_doc_b(path)
            self._settings.setValue("last_compare_pdf", path)
            self._refresh_toolbar()
            self._reset_page_if_needed()
            self._render_both()

    def _on_page_spin_changed(self, val: int):
        self._current_page = max(0, val - 1)
        self._render_both()

    def _prev_page(self):
        if self._current_page > 0:
            self.spin_page.setValue(self._current_page)

    def _next_page(self):
        if self._current_page + 1 < self._max_pages():
            self.spin_page.setValue(self._current_page + 2)

    def _max_pages(self) -> int:
        na = self._doc_a.page_count if self._doc_a else 0
        nb = self._doc_b.page_count if self._doc_b else 0
        return max(na, nb, 1)

    def _reset_page_if_needed(self):
        n = self._max_pages()
        self.spin_page.blockSignals(True)
        self.spin_page.setMaximum(n)
        if self._current_page >= n:
            self._current_page = 0
            self.spin_page.setValue(1)
        self.spin_page.blockSignals(False)

    def _on_diff_toggled(self, checked: bool):
        self._diff_mode = checked
        self.legend.setVisible(checked)
        self._render_both()

    def _on_swap_toggled(self, checked: bool):
        self._swap_ab = checked
        self._render_both()

    def _on_threshold_changed(self, val: int):
        self._threshold = val
        if self._diff_mode:
            self._render_both()

    def _refresh_toolbar(self):
        self.lbl_path_a.setText(
            os.path.basename(self._path_a) if self._path_a else "(nessuno)")
        self.lbl_path_b.setText(
            os.path.basename(self._path_b) if self._path_b else "(nessuno)")
        self._reset_page_if_needed()
        self.lbl_total.setText(f"/ {self._max_pages()}")

    def _render_both(self):
        self._render_pane_a()
        if self._diff_mode:
            self._render_pane_b_diff()
        else:
            self._render_pane_b_plain()

    def _render_pane_a(self):
        if self._doc_a is None:
            self.pane_a.set_page_pixmap(None, "Nessun PDF A (corrente)")
            return
        if self._current_page >= self._doc_a.page_count:
            self.pane_a.set_page_pixmap(None, "Pagina non presente in A")
            return
        try:
            qpix = self._render_page_qpixmap(self._doc_a, self._current_page)
            self.pane_a.set_page_pixmap(qpix)
        except Exception as e:
            self.pane_a.set_page_pixmap(None, f"Errore render A: {e}")

    def _render_pane_b_plain(self):
        if self._doc_b is None:
            self.pane_b.set_page_pixmap(None, "Scegli un PDF B...")
            return
        if self._current_page >= self._doc_b.page_count:
            self.pane_b.set_page_pixmap(None, "Pagina non presente in B")
            return
        try:
            qpix = self._render_page_qpixmap(self._doc_b, self._current_page)
            self.pane_b.set_page_pixmap(qpix)
        except Exception as e:
            self.pane_b.set_page_pixmap(None, f"Errore render B: {e}")

    def _render_pane_b_diff(self):
        if not _HAS_PIL:
            self.pane_b.set_page_pixmap(
                None, "Pillow non installato.\nInstalla python-pillow per il diff.")
            return
        if self._doc_a is None or self._doc_b is None:
            self.pane_b.set_page_pixmap(None, "Servono entrambi i PDF per il diff.")
            return
        if self._current_page >= self._doc_a.page_count:
            self.pane_b.set_page_pixmap(None, "Pagina non presente in A")
            return
        if self._current_page >= self._doc_b.page_count:
            self.pane_b.set_page_pixmap(None, "Pagina non presente in B")
            return
        try:
            pil = self._compute_diff(
                self._doc_a, self._doc_b, self._current_page,
                self._threshold, self._swap_ab)
            qpix = self._pil_to_qpixmap(pil)
            self.pane_b.set_page_pixmap(qpix)
        except Exception as e:
            self.pane_b.set_page_pixmap(None, f"Errore diff: {e}")

    @staticmethod
    def _render_page_qpixmap(doc, page_idx: int) -> QPixmap:
        page = doc[page_idx]
        zoom = RENDER_DPI / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=matrix, alpha=False)
        img = QImage(
            pix.samples, pix.width, pix.height,
            pix.stride, QImage.Format.Format_RGB888,
        ).copy()
        return QPixmap.fromImage(img)

    @staticmethod
    def _compute_diff(doc_a, doc_b, page_idx: int,
                      threshold: int, swap: bool) -> "Image.Image":
        page_a = doc_a[page_idx]
        page_b = doc_b[page_idx]
        zoom = RENDER_DPI / 72.0
        matrix = fitz.Matrix(zoom, zoom)

        pix_a = page_a.get_pixmap(matrix=matrix, alpha=False)
        pix_b = page_b.get_pixmap(matrix=matrix, alpha=False)

        w = max(pix_a.width, pix_b.width)
        h = max(pix_a.height, pix_b.height)

        img_a = Image.frombytes("RGB", (pix_a.width, pix_a.height), pix_a.samples)
        img_b = Image.frombytes("RGB", (pix_b.width, pix_b.height), pix_b.samples)

        if img_a.size != (w, h):
            padded = Image.new("RGB", (w, h), COLOR_BG)
            padded.paste(img_a, (0, 0))
            img_a = padded
        if img_b.size != (w, h):
            padded = Image.new("RGB", (w, h), COLOR_BG)
            padded.paste(img_b, (0, 0))
            img_b = padded

        if swap:
            img_a, img_b = img_b, img_a

        g_a = img_a.convert("L")
        g_b = img_b.convert("L")
        ink_a = g_a.point(lambda x: 255 if x < threshold else 0)
        ink_b = g_b.point(lambda x: 255 if x < threshold else 0)

        both   = ImageChops.multiply(ink_a, ink_b)
        only_a = ImageChops.subtract(ink_a, ink_b)
        only_b = ImageChops.subtract(ink_b, ink_a)

        out = Image.new("RGB", (w, h), COLOR_BG)
        out.paste(COLOR_BOTH,   mask=both)
        out.paste(COLOR_ONLY_A, mask=only_a)
        out.paste(COLOR_ONLY_B, mask=only_b)
        return out

    @staticmethod
    def _pil_to_qpixmap(pil) -> QPixmap:
        if pil.mode != "RGB":
            pil = pil.convert("RGB")
        data = pil.tobytes("raw", "RGB")
        qimg = QImage(
            data, pil.width, pil.height, pil.width * 3,
            QImage.Format.Format_RGB888,
        ).copy()
        return QPixmap.fromImage(qimg)

    def closeEvent(self, event):
        for doc in (self._doc_a, self._doc_b):
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass
        super().closeEvent(event)


if __name__ == "__main__":
    import sys
    from PyQt6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    a = sys.argv[1] if len(sys.argv) > 1 else None
    dlg = PDFDiffDialog(a)
    if len(sys.argv) > 2:
        dlg._load_doc_b(sys.argv[2])
        dlg._refresh_toolbar()
        dlg._render_both()
    dlg.show()
    sys.exit(app.exec())
