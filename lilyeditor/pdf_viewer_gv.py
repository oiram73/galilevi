"""PDF viewer basato su QGraphicsView (refactor in corso).

Questo modulo sostituira' gradualmente lilyeditor/pdf_viewer.py.
Espone la stessa API pubblica (segnali + metodi) usata da main_window,
ma internamente usa QGraphicsView per uno zoom fluido O(1) con anchor
nativo sotto al puntatore.

STATO ATTUALE (scheletro):
  ✓ load_pdf, clear, zoom_in/out, next/prev_page, _goto_page
  ✓ Segnali dichiarati (page_info, pdf_loaded_signal, zoom_updated,
    nav_next/prev_enabled, note_clicked, note_shift_clicked,
    note_right_clicked, note_blank_clicked, note_hovered,
    note_unhovered, word_clicked)
  ✓ apply_theme (base)
  ✓ current_pdf, page_file_map
  ✓ Zoom con Ctrl+rotellina + AnchorUnderMouse
  ✓ Pan con drag tasto sinistro

DA COMPLETARE (fasi successive):
  - Point&click (link textedit -> note_clicked)
  - Hover note + hover parole
  - Highlight da selezione (set_highlight)
  - Barra-sequencer (progress line + update_note_position_timed)
  - Extract noteheads / beat_map (extract_note_coordinates)
  - MIDI progress (update_midi_progress)
  - Side-by-side
  - Zoom modes (Larghezza/Altezza/Pagina/percentuale)
"""
import os
try:
    import pymupdf as fitz  # PyMuPDF >= 1.24
except ImportError:
    import fitz  # PyMuPDF < 1.24

from PyQt6.QtWidgets import QWidget, QVBoxLayout, QGraphicsView, QGraphicsScene, QGraphicsPixmapItem
from PyQt6.QtGui import QImage, QPixmap, QPainter, QPen, QColor, QBrush, QPainterPath
from PyQt6.QtCore import (Qt, pyqtSignal, QTimer, QSettings, QRectF,
                          QPropertyAnimation, QEasingCurve, QThread)


# Render base: ogni pagina e' renderizzata a questo zoom una sola volta.
# La view scala poi il pixmap con QTransform (O(1)).
BASE_ZOOM = 2.5  # ridotto da 4.0 per apertura rapida, re-render high-res in background
PAGE_SPACING = 20  # pixel in scene coords tra una pagina e l'altra


class _GV(QGraphicsView):
    """Sottoclasse di QGraphicsView: disegna hover e highlight in
    drawForeground (coordinate scena, scalano con lo zoom)."""

    def __init__(self, scene, parent=None):
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self._hover_rect = None
        self._highlight_rects = []
        self._hover_word_rect = None
        self._progress_rect = None
        self.show_progress_line = False
        self.page_down_callback = None
        self.page_up_callback = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_PageDown and self.page_down_callback is not None:
            self.page_down_callback()
            event.accept()
            return
        if event.key() == Qt.Key.Key_PageUp and self.page_up_callback is not None:
            self.page_up_callback()
            event.accept()
            return
        super().keyPressEvent(event)

    def drawForeground(self, painter, rect):
        super().drawForeground(painter, rect)

        # Highlight note: cornice verde, coerente con hover.
        if self._highlight_rects:
            painter.save()
            painter.setRenderHint(
                QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(50, 200, 100, 220), 1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for r in self._highlight_rects:
                rr = r.adjusted(-5, -6, 5, 6)
                painter.drawRoundedRect(rr, 4, 4)
            painter.restore()
        # Hover nota: cornice blu, coerente con hover parola.
        if self._hover_rect is not None:
            painter.save()
            painter.setRenderHint(
                QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(0, 120, 255, 220), 1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            r = self._hover_rect.adjusted(-5, -6, 5, 6)
            painter.drawRoundedRect(r, 4, 4)
            painter.restore()
        # Cornice della parola di testo sotto al mouse:
        # solo bordo, angoli arrotondati, nessuno sfondo.
        if self._hover_word_rect is not None:
            painter.save()
            painter.setRenderHint(
                QPainter.RenderHint.Antialiasing, True)
            pen = QPen(QColor(0, 120, 255, 220), 1.5)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            r = self._hover_word_rect.adjusted(-3, -3, 3, 3)
            painter.drawRoundedRect(r, 3, 3)
            painter.restore()
            
        # Barra-sequencer (linea verticale con frecce) - stile
        if getattr(self, "show_progress_line", False) and getattr(self, "_progress_rect", None) is not None:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

            r = self._progress_rect
            cx = r.center().x()
            bar_w = 6.0  # più spessa (prima era 4.0)
            bar_rect = QRectF(cx - bar_w / 2.0, r.top(), bar_w, r.height())

            color = QColor(220, 30, 30, 230)  # rosso acceso
            painter.setBrush(QBrush(color))
            painter.setPen(QPen(color, 1.0))

            # Corpo della barra
            painter.drawRect(bar_rect)

            # Triangolo superiore (punta in giù, vertice sul bordo superiore)
            tri_h = 14.0
            tri_w = tri_h * 2.0 / 1.7320508  # base di triangolo equilatero
            p_top = QPainterPath()
            p_top.moveTo(cx, bar_rect.top())                        # vertice in basso
            p_top.lineTo(cx - tri_w / 2.0, bar_rect.top() - tri_h)  # base sinistra
            p_top.lineTo(cx + tri_w / 2.0, bar_rect.top() - tri_h)  # base destra
            p_top.closeSubpath()
            painter.drawPath(p_top)

            # Triangolo inferiore (punta in su, vertice sul bordo inferiore)
            p_bot = QPainterPath()
            p_bot.moveTo(cx, bar_rect.bottom())                          # vertice in alto
            p_bot.lineTo(cx - tri_w / 2.0, bar_rect.bottom() + tri_h)    # base sinistra
            p_bot.lineTo(cx + tri_w / 2.0, bar_rect.bottom() + tri_h)    # base destra
            p_bot.closeSubpath()
            painter.drawPath(p_bot)

            painter.restore()


def _encode_qimage_png(img):
    """QImage -> PNG bytes (per cache compressa)."""
    try:
        from PyQt6.QtCore import QBuffer, QIODevice
        buf = QBuffer()
        buf.open(QIODevice.OpenModeFlag.WriteOnly)
        if img.save(buf, "PNG"):
            return bytes(buf.data())
    except Exception as e:
        print(f"[GV-LOAD] errore encode PNG: {e}")
    return b""

def _decode_png_qimage(png_bytes):
    """PNG bytes -> QImage (o None se fallisce)."""
    if not png_bytes:
        return None
    try:
        from PyQt6.QtGui import QImage
        img = QImage()
        if img.loadFromData(png_bytes, "PNG"):
            return img
    except Exception as e:
        print(f"[GV-LOAD] errore decode PNG: {e}")
    return None

class PDFRenderWorker(QThread):
    """Render on-demand: prime N pagine subito, poi coda da viewer."""
    started = pyqtSignal(int)
    page_sizes_ready = pyqtSignal(object)
    page_ready = pyqtSignal(int, object, int, int, object)
    finished_all = pyqtSignal(object)
    geometric_ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, pdf_path, zoom, page_spacing, initial_pages=1):
        super().__init__()
        self.pdf_path = pdf_path
        self.zoom = zoom
        self.page_spacing = page_spacing
        self.initial_pages = initial_pages
        self._cancelled = False
        self._queue = []
        self._rendered = set()
        import threading as _thr
        self._lock = _thr.Lock()
        self._doc = None

    def cancel(self):
        self._cancelled = True

    def request_page(self, idx):
        with self._lock:
            if idx not in self._rendered and idx not in self._queue:
                self._queue.append(idx)

    def request_page_priority(self, idx):
        with self._lock:
            if idx not in self._rendered:
                if idx in self._queue:
                    self._queue.remove(idx)
                self._queue.insert(0, idx)

    def _render_page(self, idx, mat):
        try:
            from PyQt6.QtGui import QImage
            from PyQt6.QtCore import QRectF
            page = self._doc[idx]
            pix = page.get_pixmap(matrix=mat)
            fmt = (QImage.Format.Format_RGBA8888 if pix.alpha
                   else QImage.Format.Format_RGB888)
            img = QImage(pix.samples, pix.width, pix.height,
                         pix.stride, fmt).copy()
            page_words = []
            try:
                for w in page.get_text("words"):
                    wx0, wy0, wx1, wy1, wtext = w[0], w[1], w[2], w[3], w[4]
                    if not wtext.strip():
                        continue
                    wrect = QRectF(wx0 * self.zoom, wy0 * self.zoom,
                                   (wx1 - wx0) * self.zoom, (wy1 - wy0) * self.zoom)
                    page_words.append({'page': idx, 'rect': wrect, 'word': wtext})
            except Exception:
                pass
            self.page_ready.emit(idx, img, pix.width, pix.height, page_words)
            return True
        except Exception as e:
            print(f"[PDFRenderWorker] errore render {idx}: {e}")
            return False

    def run(self):
        try:
            import pymupdf as fitz
            self._doc = fitz.open(self.pdf_path)
            n = len(self._doc)
            self.started.emit(n)
            mat = fitz.Matrix(self.zoom, self.zoom)
            sizes = []
            for i in range(n):
                r = self._doc[i].rect
                sizes.append((int(r.width * self.zoom), int(r.height * self.zoom)))
            self.page_sizes_ready.emit(sizes)
            for i in range(min(self.initial_pages, n)):
                if self._cancelled: return
                self._render_page(i, mat)
                with self._lock:
                    self._rendered.add(i)
            self.finished_all.emit({
                'words': [], 'geometric_systems': [],
                'tempo_info': None, 'measure_distribution': None,
                'total_pages': n,
            })
            while not self._cancelled:
                with self._lock:
                    idx = self._queue.pop(0) if self._queue else None
                if idx is not None:
                    if self._render_page(idx, mat):
                        with self._lock:
                            self._rendered.add(idx)
                else:
                    self.msleep(30)
        except Exception as e:
            self.failed.emit(str(e))
        finally:
            if self._doc:
                try: self._doc.close()
                except Exception: pass



class _GeometricWorker(QThread):
    """Estrae sistemi geometrici in un thread separato (parallelo al render)."""
    ready = pyqtSignal(object)

    def __init__(self, pdf_path):
        super().__init__()
        self.pdf_path = pdf_path
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        if self._cancelled:
            return
        geo, tempo, dist = [], None, None
        try:
            from .seq_geometric import (extract_systems_from_pdf,
                                        get_tempo_info,
                                        compute_measure_distribution)
            import time as _t
            _t0 = _t.time()
            geo = extract_systems_from_pdf(self.pdf_path)
            import os
            ly_path = self.pdf_path.rsplit(".", 1)[0] + ".ly"
            if os.path.exists(ly_path):
                tempo = get_tempo_info(ly_path)
                dist = compute_measure_distribution(geo, len(geo) * 2.2)
        except Exception as e:
            import traceback
            print(f"[GeometricWorker] Errore: {e}")
            traceback.print_exc()
        if not self._cancelled:
            self.ready.emit({
                'geometric_systems': geo,
                'tempo_info': tempo,
                'measure_distribution': dist,
            })


class _SpacetimeWorker(QThread):
    """Estrae il dump spacetime in background."""
    finished_data = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, ly_path, cache_file):
        super().__init__()
        self.ly_path = ly_path
        self.cache_file = cache_file

    def run(self):
        try:
            from .spacetime_dump import extract_spacetime
            data = extract_spacetime(self.ly_path)
            try:
                import json
                with open(self.cache_file, "w", encoding="utf-8") as f:
                    json.dump(data, f)
            except Exception:
                pass
            self.finished_data.emit(data)
        except Exception as e:
            self.failed.emit(str(e))



class _ZoomRenderWorker(QThread):
    """Renderizza le pagine visibili ad alta risoluzione in un thread separato."""
    page_ready = pyqtSignal(int, object)  # (index, QImage)
    finished_render = pyqtSignal()

    def __init__(self, pdf_path, zoom, page_indices):
        super().__init__()
        self.pdf_path = pdf_path
        self.zoom = zoom
        self.page_indices = page_indices
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            try:
                import pymupdf as fitz
            except ImportError:
                import fitz
            doc = fitz.open(self.pdf_path)
            mat = fitz.Matrix(self.zoom, self.zoom)
            from PyQt6.QtGui import QImage
            for i in self.page_indices:
                if self._cancelled:
                    break
                try:
                    page = doc[i]
                    pix = page.get_pixmap(matrix=mat)
                    fmt = QImage.Format.Format_RGBA8888 if pix.alpha else QImage.Format.Format_RGB888
                    img = QImage(pix.samples, pix.width, pix.height, pix.stride, fmt).copy()
                    self.page_ready.emit(i, img)
                except Exception as e:
                    print(f"[ZOOM-HR] page {i} error: {e}")
            doc.close()
        except Exception as e:
            print(f"[ZOOM-HR] worker error: {e}")
        finally:
            self.finished_render.emit()


class PDFViewer(QWidget):
    """Sostituto drop-in di pdf_viewer.PDFViewer (refactor QGraphicsView)."""

    # --- Segnali: STESSA firma di pdf_viewer.PDFViewer ---
    pdf_loaded = pyqtSignal()
    move_fingering_requested = pyqtSignal(str, int, int, str)
    note_clicked = pyqtSignal(str, int, int)
    note_shift_clicked = pyqtSignal(str, int, int)
    note_long_pressed = pyqtSignal(str, int, int)
    note_right_clicked = pyqtSignal(str, int, int)
    note_blank_clicked = pyqtSignal()
    note_hovered = pyqtSignal(str, int, int)
    note_unhovered = pyqtSignal()
    word_clicked = pyqtSignal(str, str, int)
    word_clicked = pyqtSignal(str, str, int)
    word_right_clicked = pyqtSignal(str)
    zoom_updated = pyqtSignal(str)
    pdf_loaded_signal = pyqtSignal(bool)
    page_updated = pyqtSignal(str)
    page_info = pyqtSignal(int, int)          # (current_1based, total)
    nav_prev_enabled = pyqtSignal(bool)
    nav_next_enabled = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)

        # --- Stato pubblico (usato da main_window) ---
        self.current_pdf = None
        self._overlay_widget = None
        self.page_file_map = []          # popolato dall'esterno
        self.current_page = 0            # 0-based
        self.total_pages = 0
        self.pdf_document = None
        self.current_zoom = BASE_ZOOM    # interno (scala scena)
        self.side_by_side = False
        self.show_progress_line = False
        self._spacetime_data = None
        self._match_curve = None
        self._spacetime_loading = False
        self._spacetime_failed = False
        self._is_compiling = False
        self._spacetime_worker = None
        self._render_worker = None
        self._geo_worker = None
        self._pending_async_state = None
        self.pdf_document = None  # Doc PyMuPDF corrente (per link lazy)
        # Cache PDF (QPixmap in RAM, LRU max 2)
        self._pdf_cache = {}
        self._cache_order = []
        self._MAX_CACHE = 1
        self._current_render_path = None
        self._current_render_images = []
        self._current_render_pngs = []
        self._current_render_sizes = []
        self._current_render_y = 0
        self._placeholder_mode = False
        self._last_valid_snapshot = None
        # True durante un salto programmatico (prev/next_page):
        # impedisce a _update_page_from_scroll di sovrascrivere
        # current_page durante l'animazione.
        self._nav_programmatic = False

        # --- Lente d'ingrandimento (Ctrl+H) ---
        self._loupe_active = False
        self._loupe_widget = None
        self._loupe_size = 220
        self._loupe_zoom = 2.5

        self.settings = QSettings("LilyEditor", "LilyPondEditor")
        self.zoom_mode = self.settings.value("pdf_zoom_mode", "Larghezza")

        # --- QGraphicsView ---
        self._scene = QGraphicsScene(self)
        try:
            from PyQt6.QtGui import QBrush as _QB, QColor as _QC
            self._scene.setBackgroundBrush(_QB(_QC(64, 64, 64)))
        except Exception:
            pass
        self._view = _GV(self._scene)
        self._view.page_down_callback = self.next_page
        self._view.page_up_callback = self.prev_page
        try:
            from PyQt6.QtGui import QBrush as _QB2, QColor as _QC2
            self._view.setBackgroundBrush(_QB2(_QC2(255, 255, 255)))
        except Exception:
            pass
        try:
            from PyQt6.QtWidgets import QGraphicsView as _QGV
            from PyQt6.QtWidgets import QGraphicsScene as _QGS
            self._view.setOptimizationFlags(
                _QGV.OptimizationFlag.DontSavePainterState
                | _QGV.OptimizationFlag.DontAdjustForAntialiasing
            )
            self._view.setViewportUpdateMode(_QGV.ViewportUpdateMode.MinimalViewportUpdate)
            if hasattr(self, '_scene') and self._scene is not None:
                self._scene.setItemIndexMethod(_QGS.ItemIndexMethod.NoIndex)
        except Exception as _e:
            pass
        self._zoom_timer = QTimer(self)
        self._zoom_timer.setSingleShot(True)
        self._zoom_timer.timeout.connect(self._render_high_res)
        self._zoom_worker = None
        self._zoom_target_zoom = BASE_ZOOM

        self._view.setRenderHints(
            QPainter.RenderHint.Antialiasing
            | QPainter.RenderHint.SmoothPixmapTransform)
        self._view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self._view.setTransformationAnchor(
            QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self._view.setOptimizationFlag(
            QGraphicsView.OptimizationFlag.DontAdjustForAntialiasing, True)
        self._view.setBackgroundBrush(QBrush(QColor(64, 64, 64)))
        self._view.setAlignment(Qt.AlignmentFlag.AlignHCenter
                                | Qt.AlignmentFlag.AlignTop)
        self._view.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # Cursore di default: freccia (come Frescobaldi). Diventa
        # "dito indice" solo quando c'e' hover su nota/parola.
        self._view.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self._view.viewport().installEventFilter(self)
        self._view.installEventFilter(self)
        self._view.verticalScrollBar().valueChanged.connect(
            self._update_page_from_scroll)

        # Lista di item (uno per pagina), allineata a pdf_labels
        # del vecchio modulo: main_window non la usa direttamente, ma
        # serve internamente per _goto_page, page_info, ecc.
        self._page_items = []

        # Link textedit cliccabili: lista di dict
        #   {'page': int, 'rect': QRectF (scene coords), 'file': str,
        #    'line': int, 'col': int, 'uri': str}
        # Riempita in load_pdf, usata in mousePressEvent.
        self._clickables = []
        # Parole di testo (titoli, sottotitoli, tempo, nomi strumenti...)
        # per il point&click sul testo. Lista di dict:
        #   {'page': int, 'rect': QRectF (scene), 'word': str}
        self._text_words = []

        # Pagina "attiva" per il point&click (semplice: Y del click)
        self._current_page_for_click = 0

        # Alias per compatibilita': main_window usa pdf_viewer.scroll_area
        # in un paio di punti (es. pdf_positions). In QGraphicsView
        # esponiamo la view stessa: ha verticalScrollBar/horizontalScrollBar.
        self.scroll_area = self._view

        # Contenitore
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._view)

    # --- Lente d'ingrandimento ----------------------------------------

    def toggle_loupe(self):
        """Attiva/disattiva la lente d'ingrandimento."""
        if self._loupe_active:
            self._deactivate_loupe()
        else:
            self._activate_loupe()

    def _activate_loupe(self):
        """Crea il widget lente e lo mostra sotto il cursore."""
        from PyQt6.QtWidgets import QLabel
        from PyQt6.QtCore import Qt as _Qt
        if self._loupe_widget is None:
            self._loupe_widget = QLabel(self._view.viewport())
            self._loupe_widget.setStyleSheet(
                "QLabel { background-color: #000; "
                "border: 2px solid #888; }"
            )
            self._loupe_widget.setFixedSize(self._loupe_size, self._loupe_size)
            self._loupe_widget.setAttribute(
                _Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._loupe_widget.show()
        self._loupe_active = True
        self._view.viewport().setCursor(_Qt.CursorShape.CrossCursor)
        pos = self._view.viewport().mapFromGlobal(
            self._view.viewport().cursor().pos())
        self._update_loupe(pos)

    def _deactivate_loupe(self):
        """Nasconde la lente."""
        self._loupe_active = False
        if self._loupe_widget is not None:
            self._loupe_widget.hide()
        self._view.viewport().setCursor(
            __import__("PyQt6.QtCore", fromlist=["Qt"]).Qt.CursorShape.ArrowCursor)

    def _update_loupe(self, pos):
        """Aggiorna posizione e contenuto della lente.
        pos = coordinate nel viewport (top-left = 0,0)."""
        if not self._loupe_active or self._loupe_widget is None:
            return
        # 1. Posiziona la lente: in alto a destra del cursore,
        #    clampata dentro il viewport.
        vp_w = self._view.viewport().width()
        vp_h = self._view.viewport().height()
        lx = pos.x() + 24
        ly = pos.y() - self._loupe_size - 12
        if lx + self._loupe_size > vp_w:
            lx = pos.x() - self._loupe_size - 24
        if ly < 0:
            ly = pos.y() + 24
        lx = max(0, min(lx, vp_w - self._loupe_size))
        ly = max(0, min(ly, vp_h - self._loupe_size))
        self._loupe_widget.move(lx, ly)

        # 2. Calcola il rettangolo nella scena attorno al cursore
        #    da ingrandire.
        half = self._loupe_size / (2.0 * self._loupe_zoom)
        scene_pt = self._view.mapToScene(pos)
        rect = __import__("PyQt6.QtCore", fromlist=["QRectF"]).QRectF(
            scene_pt.x() - half, scene_pt.y() - half,
            2 * half, 2 * half)
        # 3. Renderizza la scena nel rettangolo come pixmap
        from PyQt6.QtGui import QPixmap, QPainter
        pm = QPixmap(self._loupe_size, self._loupe_size)
        pm.fill(__import__("PyQt6.QtGui", fromlist=["QColor"]).QColor("#000"))
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self._scene.render(painter, __import__("PyQt6.QtCore", fromlist=["QRectF"]).QRectF(0, 0, self._loupe_size, self._loupe_size), rect)
        painter.end()
        self._loupe_widget.setPixmap(pm)

    @staticmethod
    def _parse_textedit_uri(uri):
        """Estrae (file_path, line, col) da un link textedit di GNU LilyPond.
        Formato tipico: textedit:///path/file.ly:LINE:COL[:...]"""
        import re
        import os
        from urllib.parse import unquote
        m = re.search(r'textedit:(?://)?([^:]+):(\d+):(\d+)', uri)
        if not m:
            return None
        fpath = unquote(m.group(1))
        # A volte il path e' /path/to/file: rimuovi eventuali slash
        # ridondanti (textedit:///path -> //path, ci serve /path)
        if fpath.startswith('//'):
            fpath = fpath[1:]
        try:
            # line 0-based per Qt, col resta 1-based
            # Redirect: PDF di Estrai Parti puntano al file stripped
            # '-parts-src.ily'. L'utente ha aperto il master: ridirigi.
            if fpath.endswith('-parts-src.ily'):
                _master = fpath[:-len('-parts-src.ily')] + '.ly'
                if os.path.isfile(_master):
                    fpath = _master
            return fpath, int(m.group(2)) - 1, int(m.group(3))
        except Exception:
            return None

    # ---------------------------------------------------------------
    # API pubblica
    # ---------------------------------------------------------------
    def _start_links_extraction(self, pdf_path, page_sizes):
        # Se page_sizes è vuoto, prova a ricavarlo da _current_render_sizes
        if not page_sizes and self._current_render_sizes:
            page_sizes = list(self._current_render_sizes)
        """Prepara lazy loading dei link (on-demand per pagina visibile)."""
        try:
            import pymupdf as fitz  # PyMuPDF >= 1.24
        except ImportError:
            import fitz  # PyMuPDF < 1.24
        from PyQt6.QtCore import QTimer
        self._links_extract_doc = fitz.open(pdf_path)
        self._links_extract_mat = fitz.Matrix(BASE_ZOOM, BASE_ZOOM)
        self._links_extract_page_sizes = page_sizes
        self._links_extract_page_tops = []
        _y = 0
        for _w, _h in page_sizes:
            self._links_extract_page_tops.append(_y)
            _y += _h + PAGE_SPACING
        self._links_extract_result = []
        self._links_loaded_pages = set()
        self._links_loading = True
        if not getattr(self, '_lazy_scroll_connected', False):
            try:
                self._view.verticalScrollBar().valueChanged.connect(
                    self._on_scroll_lazy)
                self._lazy_scroll_connected = True
            except Exception:
                pass
        QTimer.singleShot(0, self._process_links_batch)

    def _on_scroll_lazy(self):
        """Debounce 150ms sullo scroll."""
        from PyQt6.QtCore import QTimer
        if not hasattr(self, '_scroll_debounce_timer'):
            self._scroll_debounce_timer = QTimer(self)
            self._scroll_debounce_timer.setSingleShot(True)
            self._scroll_debounce_timer.setInterval(30)
            self._scroll_debounce_timer.timeout.connect(
                self._process_links_batch)
        self._scroll_debounce_timer.start()
        # Lazy rendering QPixmap: rilascia/ripristina pagine lontane
        if not hasattr(self, '_render_debounce_timer'):
            self._render_debounce_timer = QTimer(self)
            self._render_debounce_timer.setSingleShot(True)
            self._render_debounce_timer.setInterval(50)
            self._render_debounce_timer.timeout.connect(self._update_visible_window)
        self._render_debounce_timer.start()

    def _compute_scene_rect(self):
        """SceneRect da _current_render_sizes (tutte le pagine, anche senza item).
        Fix lazy pre-impagina: scrollbar fino in fondo anche con soli 10 item."""
        from PyQt6.QtCore import QRectF
        if not self._current_render_sizes:
            return QRectF()
        max_x = 0.0
        max_y = 0.0
        y_acc = 0.0
        for i, (w, h) in enumerate(self._current_render_sizes):
            if i < len(self._page_items):
                _sc = self._page_items[i].scale()
            else:
                _sc = 1.0
            max_x = max(max_x, w * _sc)
            y_acc += h * _sc + PAGE_SPACING
        max_y = y_acc
        return QRectF(0, 0, max_x, max_y)

    def _update_visible_window(self):
        """Rilascia QPixmap delle pagine lontane, ricarica quelle visibili.
        QImage resta sempre in _current_render_images. Solo QPixmap viene
        liberato per ridurre RAM su file grossi."""
        if not self._page_items or not self._current_render_images:
            return
        try:
            n = len(self._page_items)
            _vr = self._view.mapToScene(self._view.viewport().rect()).boundingRect()
            scene_y = _vr.top()
            scene_h = _vr.height()
            sizes = self._current_render_sizes
            # Indice prima pagina visibile
            vis_first = 0
            y_acc = 0
            for i, (_, h) in enumerate(sizes):
                if y_acc + h >= scene_y:
                    vis_first = i
                    break
                y_acc += h + PAGE_SPACING
            # Indice ultima pagina visibile
            vis_last = n - 1
            y_acc = 0
            for i, (_, h) in enumerate(sizes):
                if y_acc > scene_y + scene_h:
                    vis_last = max(0, i - 1)
                    break
                y_acc += h + PAGE_SPACING
            # Isteresi: 2 soglie per evitare ping-pong sullo scroll
            load_lo = max(0, vis_first - 12)
            load_hi = min(n - 1, vis_last + 12)
            rel_lo  = max(0, vis_first - 20)
            rel_hi  = min(n - 1, vis_last + 20)
            from PyQt6.QtGui import QPixmap
            released = 0
            restored = 0
            for i, item in enumerate(self._page_items):
                if i >= len(self._current_render_pngs):
                    break
                state = item.data(0)
                if load_lo <= i <= load_hi:
                    if state == "unloaded":
                        _img = None
                        # Preferisci QImage in RAM se presente
                        if i < len(self._current_render_images) and self._current_render_images[i] is not None:
                            _img = self._current_render_images[i]
                        elif i < len(self._current_render_pngs) and self._current_render_pngs[i] is not None:
                            _img = _decode_png_qimage(self._current_render_pngs[i])
                            if _img is not None:
                                self._current_render_images[i] = _img
                        if _img is not None:
                            item.setPixmap(QPixmap.fromImage(_img))
                            item.setData(0, None)
                            restored += 1
                elif i < rel_lo or i > rel_hi:
                    if state is None:
                        item.setPixmap(QPixmap())
                        item.setData(0, "unloaded")
                        if i < len(self._current_render_images):
                            self._current_render_images[i] = None
                        released += 1
            # Richiedi al worker le pagine visibili mancanti
            # Crea item mancanti per pagine visibili (lazy pre-impagina)
            if vis_last >= len(self._page_items):
                from PyQt6.QtWidgets import QGraphicsPixmapItem as _QGI
                for i in range(len(self._page_items), min(vis_last + 5, self.total_pages)):
                    if i >= len(self._current_render_sizes):
                        break
                    w_i, h_i = self._current_render_sizes[i]
                    y_i = sum(s2[1] + PAGE_SPACING for s2 in self._current_render_sizes[:i])
                    item = _QGI(QPixmap())
                    item.setData(0, "unloaded")
                    item.setData(1, (w_i, h_i))
                    item.setPos(0, y_i)
                    self._scene.addItem(item)
                    self._page_items.append(item)
                self._scene.setSceneRect(self._compute_scene_rect())
            if getattr(self, '_render_worker', None) is not None:
                # Priorità: pagine VISIBILI prima, poi buffer
                for i in range(vis_first, vis_last + 1):
                    if i < len(self._page_items):
                        it = self._page_items[i]
                        if it.data(0) == "unloaded" and (i >= len(self._current_render_pngs) or self._current_render_pngs[i] is None):
                            self._render_worker.request_page_priority(i)
                for i in range(load_lo, load_hi + 1):
                    if i < len(self._page_items):
                        it = self._page_items[i]
                        if it.data(0) == "unloaded" and (i >= len(self._current_render_pngs) or self._current_render_pngs[i] is None):
                            self._render_worker.request_page(i)
                # Prefetch pagina successiva (in fondo)
                _next = min(n - 1, vis_last + 6)
                if _next > vis_last and _next < len(self._page_items):
                    it = self._page_items[_next]
                    if it.data(0) == "unloaded":
                        self._render_worker.request_page(_next)
            if released or restored:
                self._scene.update()
                print(f"[GV-LAZY] released={released} restored={restored}")
        except Exception as e:
            print(f"[GV-LAZY] errore: {e}")

    def _get_visible_pages(self):
        """Ritorna lista di pagine visibili + 1 di buffer."""
        try:
            rect = self._view.mapToScene(
                self._view.viewport().rect()).boundingRect()
            y_top = rect.top()
            y_bot = rect.bottom()
            pages = []
            for i, top in enumerate(self._links_extract_page_tops):
                h = self._links_extract_page_sizes[i][1]
                if top + h >= y_top and top <= y_bot:
                    pages.append(i)
            if not pages:
                return [0, 1, 2]
            first, last = pages[0], pages[-1]
            return list(range(max(0, first - 1),
                              min(self.total_pages, last + 2)))
        except Exception:
            return [0, 1, 2]

    def _process_links_batch(self):
        """Estrae link per una pagina visibile non ancora caricata."""
        from PyQt6.QtCore import QTimer
        if not hasattr(self, '_links_extract_result'):
            return
        try:
            visible = self._get_visible_pages()
            needed = [p for p in visible
                      if p not in self._links_loaded_pages]
            if not needed:
                self._links_loading = False
                return
            i = needed[0]
            _pw, _ph = self._links_extract_page_sizes[i]
            y_top = self._links_extract_page_tops[i]
            try:
                page = self._links_extract_doc[i]
                _all_links = page.get_links()
                for link in _all_links:
                    uri = link.get('uri', '')
                    if uri.startswith('textedit:'):
                        r = link['from'] * self._links_extract_mat
                        rect_rel = QRectF(r.x0, r.y0, r.width, r.height)
                        rect_abs = QRectF(r.x0, r.y0 + y_top, r.width, r.height)
                        parsed = self._parse_textedit_uri(uri)
                        if parsed is None:
                            continue
                        fpath, line, col = parsed
                        self._links_extract_result.append({
                            'page': i, 'rect': rect_abs, 'rect_rel': rect_rel,
                            'file': fpath, 'line': line, 'col': col,
                            'uri': uri,
                        })
                    elif uri.startswith('http://') or uri.startswith('https://'):
                        r = link['from'] * self._links_extract_mat
                        rect_rel = QRectF(r.x0, r.y0, r.width, r.height)
                        rect_abs = QRectF(r.x0, r.y0 + y_top, r.width, r.height)
                        self._links_extract_result.append({
                            'page': i, 'rect': rect_abs, 'rect_rel': rect_rel,
                            'file': None, 'line': None, 'col': None,
                            'uri': uri,
                        })
            except Exception as e:
                print(f"[GV] errore link pagina {i}: {e}")
            self._links_loaded_pages.add(i)
            self._clickables = list(self._links_extract_result)
            self._update_clickables_scene_coords()
            still_needed = [p for p in self._get_visible_pages()
                            if p not in self._links_loaded_pages]
            if still_needed:
                QTimer.singleShot(30, self._process_links_batch)
            else:
                self._links_loading = False
        except Exception as e:
            print(f"[GV] errore lazy: {e}")
            self._links_loading = False



    def load_pdf(self, pdf_path, restore_from=None):
        import time as _t
        self._t_load_start = _t.time()
        """Carica un PDF. Usa cache se disponibile, altrimenti rendering
        progressivo in background (pagina 1 appare in ~50ms).

        restore_from: (v, h) opzionale. Se fornito, ripristina quello
        scroll invece di usare lo stato corrente del viewer.
        """
        try:
            if not pdf_path or not os.path.exists(pdf_path):
                self.clear()
                return

            # --- SALVA stato attuale O usa restore_from ---
            if restore_from is not None:
                _saved_page = 0
                _saved_v, _saved_h = int(restore_from[0]), int(restore_from[1])
                _saved_zoom = self.zoom_mode
                _has_prev_state = True
                print(f"[GV-LOAD] restore_from: v={_saved_v} h={_saved_h}")
            else:
                _saved_page = self.current_page
                _saved_v = self._view.verticalScrollBar().value()
                _saved_h = self._view.horizontalScrollBar().value()
                _saved_zoom = self.zoom_mode
                _has_prev_state = bool(self._page_items)
                if _has_prev_state:
                    print(f"[GV-LOAD] salvo stato: page={_saved_page} v={_saved_v} h={_saved_h} zoom={_saved_zoom}")

            # Cancella TUTTI i worker precedenti (evita QThread orfani
            # quando si cambia book velocemente con la rotellina sul combo).
            for _attr in ('_render_worker', '_geo_worker',
                          '_spacetime_worker', '_zoom_worker'):
                _w = getattr(self, _attr, None)
                if _w is not None:
                    try:
                        if hasattr(_w, 'cancel'):
                            _w.cancel()
                        if _w.isRunning():
                            _w.wait(500)
                    except Exception:
                        pass
                    setattr(self, _attr, None)
            # Ferma anche il timer del geo-worker delayed (se c'era).
            if getattr(self, '_geo_timer', None) is not None:
                try:
                    self._geo_timer.stop()
                except Exception:
                    pass
                self._geo_timer = None

            self._pending_async_state = (_saved_page, _saved_v, _saved_h,
                                         _saved_zoom, _has_prev_state)

            # --- CACHE HIT? ---
            if pdf_path in self._pdf_cache:
                print(f"[GV-LOAD] Cache HIT: {os.path.basename(pdf_path)}")
                self._load_from_cache(pdf_path)
                try:
                    self.pdf_loaded.emit()
                except Exception:
                    pass
                return

            # --- CACHE MISS: rendering progressivo ---
            self.current_pdf = pdf_path
            try:
                self.pdf_loaded.emit()
            except Exception:
                pass
            self._spacetime_data = None
            self._match_curve = None
            _snap = self._last_valid_snapshot
            _use_placeholder = (
                _snap is not None
                and _snap[0] == pdf_path
                and bool(self._page_items)
                and bool(_snap[1].get('sizes'))
            )
            if _use_placeholder:
                self._placeholder_mode = True
                print(f"[GV-LOAD] placeholder mode attivo: {os.path.basename(pdf_path)}")
            else:
                self._placeholder_mode = False
                self._scene.clear()
                self._page_items = []
            self._text_words = []
            self._clickables = []
            self._all_clickables = []
            self._current_render_path = pdf_path
            self._current_render_images = []
            self._current_render_pngs = []
            self._current_render_sizes = []
            self._current_render_y = 0

            self._render_worker = PDFRenderWorker(pdf_path, BASE_ZOOM, PAGE_SPACING)
            self._render_worker.started.connect(self._on_render_started)
            self._render_worker.page_sizes_ready.connect(self._on_page_sizes_ready)
            self._render_worker.page_ready.connect(self._on_page_ready)
            self._render_worker.finished_all.connect(self._on_render_finished)
            self._render_worker.geometric_ready.connect(self._on_geometric_ready)
            self._render_worker.failed.connect(self._on_render_failed)
            self._render_worker.start()
            if getattr(self, '_geo_worker', None) is not None:
                try:
                    self._geo_worker.cancel()
                    self._geo_worker.wait(200)
                except Exception:
                    pass
            from PyQt6.QtCore import QTimer as _QT_GEO
            def _delayed_geo(_p=pdf_path):
                if self._current_render_path != self.current_pdf:
                    return
                self._geo_worker = _GeometricWorker(_p)
                self._geo_worker.ready.connect(self._on_geometric_ready)
                self._geo_worker.start()
            # QTimer cancellabile: se arriva un altro load_pdf prima
            # dei 300ms, il vecchio timer viene fermato (singleShot
            # non e' cancellabile, QTimer.start() si).
            if getattr(self, '_geo_timer', None) is not None:
                try:
                    self._geo_timer.stop()
                except Exception:
                    pass
            self._geo_timer = _QT_GEO()
            self._geo_timer.setSingleShot(True)
            self._geo_timer.timeout.connect(_delayed_geo)
            self._geo_timer.start(300)
            print(f"[GV-LOAD] Rendering progressivo avviato: {os.path.basename(pdf_path)}")
        except Exception as e:
            print("[GV] errore load_pdf:", e)
            self.clear()

    def has_point_and_click_links(self):
        """True se PDF corrente ha link point&click (almeno 1)."""
        _p = getattr(self, "current_pdf", None)
        if not _p:
            return None
        _cache = getattr(self, "_pc_links_cache", None)
        if _cache is None:
            _cache = {}
            self._pc_links_cache = _cache
        try:
            import os as _os_c
            _mt = _os_c.path.getmtime(_p)
        except Exception:
            _mt = 0
        _key = (_p, _mt)
        if _key in _cache:
            return _cache[_key]
        try:
            import fitz
            _doc = fitz.open(_p)
            try:
                _has = any(len(pg.get_links()) > 0 for pg in _doc)
            finally:
                _doc.close()
            _cache[_key] = _has
            return _has
        except Exception:
            return None

    def _show_viewport_overlay(self):
        """Screenshot della viewport come overlay: nasconde il reload."""
        if not getattr(self, '_page_items', None):
            return
        try:
            from PyQt6.QtWidgets import QLabel
            from PyQt6.QtCore import Qt
            if self._overlay_widget is None:
                self._overlay_widget = QLabel(self._view.viewport())
                self._overlay_widget.setAttribute(
                    Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                self._overlay_widget.setScaledContents(True)
            pix = self._view.viewport().grab()
            self._overlay_widget.setPixmap(pix)
            self._overlay_widget.setGeometry(self._view.viewport().rect())
            self._overlay_widget.raise_()
            self._overlay_widget.show()
            # Nascondi scrollbar durante il reload (anche loro "saltano")
            try:
                from PyQt6.QtCore import Qt as _Qt
                self._view.setVerticalScrollBarPolicy(_Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                self._view.setHorizontalScrollBarPolicy(_Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            except Exception:
                pass
            print("[GV-LOAD] overlay viewport mostrato", flush=True)
        except Exception as e:
            print(f"[GV-LOAD] overlay errore: {e}", flush=True)

    def _hide_viewport_overlay(self):
        if self._overlay_widget is not None:
            try:
                self._overlay_widget.hide()
                try:
                    from PyQt6.QtCore import Qt as _Qt
                    self._view.setVerticalScrollBarPolicy(_Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                    self._view.setHorizontalScrollBarPolicy(_Qt.ScrollBarPolicy.ScrollBarAsNeeded)
                except Exception:
                    pass
                print("[GV-LOAD] overlay viewport rimosso", flush=True)
            except Exception:
                pass

    def _on_render_started(self, total_pages):
        """Worker ha iniziato: sappiamo quante pagine ci sono."""
        if self._current_render_path != self.current_pdf:
            return  # stale
        self.total_pages = total_pages
        self.page_updated.emit(f"Pagina 1 di {total_pages}")
        self.page_info.emit(1, total_pages)
        self.nav_next_enabled.emit(total_pages > 1)

    def _on_page_sizes_ready(self, sizes):
        """Pre-impagina tutte le pagine (vuote) appena arrivano le dimensioni."""
        import time as _t
        _t0 = _t.time()
        if self._current_render_path != self.current_pdf:
            return
        from PyQt6.QtGui import QPixmap
        from PyQt6.QtWidgets import QGraphicsPixmapItem
        try:
            _snap = self._last_valid_snapshot
            _placeholder_ok = False
            if (self._placeholder_mode and _snap is not None
                    and _snap[0] == self.current_pdf
                    and len(self._page_items) >= len(sizes)):
                _old_sizes = _snap[1].get('sizes') or []
                if len(_old_sizes) == len(sizes):
                    _placeholder_ok = True
                    for (_wa, _ha), (_wb, _hb) in zip(_old_sizes, sizes):
                        if abs(_wa - _wb) > 1.0 or abs(_ha - _hb) > 1.0:
                            _placeholder_ok = False
                            break
            if _placeholder_ok:
                print(f"[GV-LOAD] placeholder: layout identico ({len(sizes)} pagine), mantengo item")
                self._current_render_sizes = list(sizes)
                self._current_render_images = [None] * len(sizes)
                self._current_render_pngs = [None] * len(sizes)
                self.total_pages = len(sizes)
                for _it in self._page_items[:len(sizes)]:
                    _it.setData(0, "unloaded")
                self._scene.setSceneRect(self._compute_scene_rect())
                # PATCH 10: in placeholder mode chiedi SUBITO al worker le
                # pagine visibili (scroll ancora vecchio, layout identico).
                # singleShot(0) per non rientrare nel signal handler del worker.
                QTimer.singleShot(0, self._update_visible_window)
                return
            if self._placeholder_mode:
                print("[GV-LOAD] placeholder: layout cambiato, fallback rebuild")
                self._placeholder_mode = False
            self._scene.clear()
            self._page_items = []
            self._current_render_sizes = list(sizes)
            self._current_render_images = [None] * len(sizes)
            self._current_render_pngs = [None] * len(sizes)
            self.total_pages = len(sizes)
            # Pre-impagina solo prime 10 pagine (le altre on-demand via _ensure_page_items)
            INITIAL = len(sizes) if len(sizes) <= 30 else 10
            y = 0
            for i, (w, h) in enumerate(sizes[:INITIAL]):
                item = QGraphicsPixmapItem(QPixmap())
                item.setData(0, "unloaded")
                item.setData(1, (w, h))
                item.setPos(0, y)
                self._scene.addItem(item)
                self._add_page_border(item, w, h)
                self._page_items.append(item)
                y += h + PAGE_SPACING
            self._current_render_y = y
            self._scene.setSceneRect(self._compute_scene_rect())
            self._hide_viewport_overlay()
            print(f"[GV-LOAD] Pre-impaginate {len(self._page_items)}/{len(sizes)} pagine in {(_t.time()-_t0)*1000:.0f}ms")
            # Per file grandi, crea gli item mancanti in background (placeholder bianchi)
            if len(self._page_items) < len(sizes):
                from PyQt6.QtCore import QTimer as _QT_FILL
                _QT_FILL.singleShot(100, self._fill_remaining_items)
        except Exception as e:
            print(f"[GV-LOAD] Errore page_sizes_ready: {e}")

    def _add_page_border(self, item, w, h):
        from PyQt6.QtWidgets import QGraphicsRectItem
        from PyQt6.QtGui import QPen, QBrush, QColor
        rect = QGraphicsRectItem(0, 0, w, h, item)
        rect.setPen(QPen(QColor(160, 160, 160), 2))
        rect.setZValue(-1)

    def _fill_remaining_items(self):
        """Crea item placeholder per tutte le pagine mancanti (sfondo bianco)."""
        from PyQt6.QtGui import QPixmap
        from PyQt6.QtWidgets import QGraphicsPixmapItem
        if not self._current_render_sizes:
            return
        n_total = len(self._current_render_sizes)
        n_current = len(self._page_items)
        if n_current >= n_total:
            return
        for i in range(n_current, n_total):
            w, h = self._current_render_sizes[i]
            y = sum(s2[1] + PAGE_SPACING for s2 in self._current_render_sizes[:i])
            item = QGraphicsPixmapItem(QPixmap())
            item.setData(0, "unloaded")
            item.setData(1, (w, h))
            item.setPos(0, y)
            self._scene.addItem(item)
            self._add_page_border(item, w, h)
            self._page_items.append(item)
        self._scene.setSceneRect(self._compute_scene_rect())
        print(f"[GV-LOAD] Fill remaining: {n_total - n_current} item creati (tot {n_total})")

    def _on_page_ready(self, idx, img, w, h, words):
        """Pagina renderizzata: salva QImage + PNG, aggiorna pixmap se visibile."""
        import time as _t
        _t0 = _t.time()
        if self._current_render_path != self.current_pdf:
            return
        from PyQt6.QtGui import QPixmap
        try:
            while len(self._page_items) <= idx:
                from PyQt6.QtWidgets import QGraphicsPixmapItem
                item = QGraphicsPixmapItem(QPixmap())
                item.setData(0, "unloaded")
                item.setData(1, (w, h))
                y = sum(s2[1] + PAGE_SPACING for s2 in self._current_render_sizes[:len(self._page_items)])
                item.setPos(0, y)
                self._scene.addItem(item)
                self._add_page_border(item, w, h)
                self._page_items.append(item)
            while len(self._current_render_images) <= idx:
                self._current_render_images.append(None)
                self._current_render_pngs.append(None)
            self._current_render_images[idx] = img
            item = self._page_items[idx]
            y_off = sum(s2[1] + PAGE_SPACING for s2 in self._current_render_sizes[:idx])
            for wd in words:
                wd['rect'].translate(0, y_off)
            self._text_words.extend(words)
            _vr = self._view.mapToScene(self._view.viewport().rect()).boundingRect()
            item_y = item.pos().y()
            item_h = self._current_render_sizes[idx][1] if idx < len(self._current_render_sizes) else h
            _do_swap = self._placeholder_mode or (item_y + item_h >= _vr.top() - 500 and item_y <= _vr.bottom() + 500)
            print(f"[PAGE-READY] idx={idx} placeholder={self._placeholder_mode} swap={_do_swap} item_y={item_y:.0f} vr_top={_vr.top():.0f} vr_bot={_vr.bottom():.0f}", flush=True)
            if _do_swap:
                item.setPixmap(QPixmap.fromImage(img))
                item.setData(0, None)
            from PyQt6.QtCore import QTimer as _QT
            _QT.singleShot(50, lambda i=idx, im=img: self._encode_and_save_png(i, im))
        except Exception as e:
            print(f"[GV-LOAD] Errore page_ready: {e}")

    def _prefetch_initial(self):
        """Pre-render pagine 3-6 in background dopo il primo paint."""
        if not getattr(self, '_render_worker', None):
            return
        n = min(7, len(self._page_items))
        count = 0
        for i in range(3, n):
            if i < len(self._current_render_pngs) and self._current_render_pngs[i] is None:
                self._render_worker.request_page(i)
                count += 1
        if count:
            print(f"[PREFETCH] richieste {count} pagine (3-{n-1})")

    def _encode_and_save_png(self, idx, img):
        if idx >= len(self._current_render_pngs):
            return
        if self._current_render_pngs[idx] is not None:
            return
        try:
            self._current_render_pngs[idx] = _encode_qimage_png(img)
        except Exception:
            pass

    def _on_render_finished(self, metadata):
        """Worker ha finito: setup finale + salvataggio in cache."""
        if self._current_render_path != self.current_pdf:
            return  # stale
        # Imposta sizes per i link lazy
        self._current_render_sizes = list(self._current_render_sizes)
        try:
            # Salva in cache
            pdf_path = self._current_render_path
            self._pdf_cache[pdf_path] = {
                'images': list(self._current_render_pngs),
                'sizes': list(self._current_render_sizes),
                'words': list(self._text_words),
                'geometric_systems': metadata.get('geometric_systems', []),
                'tempo_info': metadata.get('tempo_info'),
                'measure_distribution': metadata.get('measure_distribution'),
                'total_pages': metadata.get('total_pages', len(self._page_items)),
            }
            # LRU eviction
            if pdf_path in self._cache_order:
                self._cache_order.remove(pdf_path)
            self._cache_order.append(pdf_path)
            while len(self._cache_order) > self._MAX_CACHE:
                old = self._cache_order.pop(0)
                self._pdf_cache.pop(old, None)
                print(f"[GV-LOAD] Cache evict: {os.path.basename(old)}")
            _t_fin_start = __import__('time').time()
            self._finalize_load(pdf_path, metadata)
            _t_fin_elapsed = __import__('time').time() - _t_fin_start
            _t_total = __import__('time').time() - getattr(self, '_t_load_start', _t_fin_start)
            # Hide overlay gestito dentro _finalize_load (sincronizzato col restore scroll)
            print(f"[GV-LOAD] Renderizzate {len(self._current_render_images)} pagine (progressivo)")
            # Ripristina SUBITO le pagine visibili (QPixmap)
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._update_visible_window)
            QTimer.singleShot(150, self._prefetch_initial)
        except Exception as e:
            print(f"[GV-LOAD] Errore post-render: {e}")

    def _encode_pngs_chunked(self, start=0, chunk=5):
        """Encoda QImage -> PNG in background, chunk da 10 pagine per tick.
        Non blocca la UI (100ms liberi tra un chunk e l'altro)."""
        from PyQt6.QtCore import QTimer
        if self._current_render_path != self.current_pdf:
            return  # stale
        n = len(self._current_render_images)
        end = min(start + chunk, n)
        for i in range(start, end):
            if i >= len(self._current_render_pngs):
                break
            if self._current_render_pngs[i] is None and self._current_render_images[i] is not None:
                self._current_render_pngs[i] = _encode_qimage_png(self._current_render_images[i])
        if end < n:
            self._update_visible_window()
            QTimer.singleShot(20, lambda: self._encode_pngs_chunked(end, chunk))
        else:
            # Finito: aggiorna cache e log
            if self.current_pdf in self._pdf_cache:
                self._pdf_cache[self.current_pdf]['images'] = list(self._current_render_pngs)
            n_ok = sum(1 for x in self._current_render_pngs if x is not None)
            print(f"[GV-LOAD] Encode PNG completato ({n_ok}/{n} pagine)")
            self._update_visible_window()

    def _on_geometric_ready(self, data):
        """Arriva DOPO _on_render_finished: aggiorna geometric e ricalcola."""
        if self._current_render_path != self.current_pdf:
            return
        self._geometric_systems = data.get('geometric_systems', [])
        self._tempo_info = data.get('tempo_info')
        self._measure_distribution = data.get('measure_distribution')
        self._has_suspect_systems = any(
            s.get("x_min_note") and s.get("x_min_note", 0) > s.get("x_min", 0) + 80
            for s in self._geometric_systems
        )
        # Aggiorna anche cache
        if self.current_pdf in self._pdf_cache:
            self._pdf_cache[self.current_pdf]['geometric_systems'] = self._geometric_systems
            self._pdf_cache[self.current_pdf]['tempo_info'] = self._tempo_info
            self._pdf_cache[self.current_pdf]['measure_distribution'] = self._measure_distribution
        # Invalida _match_curve se serve
        if getattr(self, '_has_suspect_systems', False):
            self._match_curve = []
        elif getattr(self, '_match_curve', None) is not None:
            self._match_curve = None
        print(f"[GEOM-READY] {len(self._geometric_systems)} sistemi, suspect={self._has_suspect_systems}")

    def _on_render_failed(self, msg):
        print(f"[GV-LOAD] Errore rendering PDF: {msg}")
        self._hide_viewport_overlay()
        self.pdf_loaded_signal.emit(False)

    def _load_from_cache(self, pdf_path):
        """Ricostruisce la scena dalla cache (istantaneo)."""
        from PyQt6.QtGui import QPixmap
        from PyQt6.QtWidgets import QGraphicsPixmapItem
        cached = self._pdf_cache[pdf_path]
        self.current_pdf = pdf_path
        self._spacetime_data = None
        self._match_curve = None
        self._scene.clear()
        self._page_items = []
        self._text_words = list(cached['words'])
        self._clickables = []
        self._all_clickables = []
        # Popola _current_render_pngs (backward compat: encode se QImage)
        self._current_render_pngs = []
        self._current_render_images = []
        for img_or_png in cached['images']:
            if isinstance(img_or_png, bytes):
                self._current_render_pngs.append(img_or_png)
            else:
                self._current_render_pngs.append(_encode_qimage_png(img_or_png))
            self._current_render_images.append(None)
        cached['images'] = list(self._current_render_pngs)

        y = 0
        for i, (w, h) in enumerate(cached['sizes']):
            item = QGraphicsPixmapItem(QPixmap())
            item.setData(0, "unloaded")
            item.setData(1, (w, h))
            item.setPos(0, y)
            self._scene.addItem(item)
            self._add_page_border(item, w, h)
            self._page_items.append(item)
            y += h + PAGE_SPACING
        self._scene.setSceneRect(self._compute_scene_rect())
        self._current_render_sizes = list(cached['sizes'])
        # LRU touch
        if pdf_path in self._cache_order:
            self._cache_order.remove(pdf_path)
        self._cache_order.append(pdf_path)
        self._finalize_load(pdf_path, cached)
        # Fallback: se geometric e' vuoto (deferred), carica da disk cache
        if not self._geometric_systems:
            try:
                from .seq_geometric import extract_systems_from_pdf, get_tempo_info
                self._geometric_systems = extract_systems_from_pdf(pdf_path)
                self._has_suspect_systems = any(
                    s.get("x_min_note") and s.get("x_min_note", 0) > s.get("x_min", 0) + 80
                    for s in self._geometric_systems
                )
                import os as _os2
                ly_path = pdf_path.rsplit(".", 1)[0] + ".ly"
                if _os2.path.exists(ly_path):
                    self._tempo_info = get_tempo_info(ly_path)
            except Exception as e:
                print(f"[GV-LOAD] geometric fallback errore: {e}")
        # Ripristina pixmap visibili (era lazy)
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(0, self._update_visible_window)

    def _finalize_load(self, pdf_path, metadata):
        """Setup comune: geometric, links, scroll/zoom, segnali."""
        import time as _t
        _t_prev = _t.time()
        self.total_pages = metadata.get('total_pages', len(self._page_items))
        # Apri un nuovo doc per i link lazy (il worker ha chiuso il suo)
        try:
            import pymupdf as fitz
            if self.pdf_document is not None:
                try:
                    self.pdf_document.close()
                except Exception:
                    pass
            self.pdf_document = fitz.open(pdf_path)
        except Exception as e:
            print(f"[GV-LOAD] Errore apertura pdf_document: {e}")
            self.pdf_document = None
        self._geometric_systems = metadata.get('geometric_systems', [])
        self._has_suspect_systems = any(
            s.get("x_min_note") and s.get("x_min_note", 0) > s.get("x_min", 0) + 80
            for s in self._geometric_systems
        )
        self._tempo_info = metadata.get('tempo_info')
        self._measure_distribution = metadata.get('measure_distribution')
        self._spacetime_data = None
        self._spacetime_failed = False
        self._audio_measure_starts = []
        self._audio_measure_durations = []
        self._audio_tick_max = 0
        self._vis_durations = []
        self._vis_starts = []
        try:
            enabled = self.settings.value("bar_sequencer_enabled", True, type=bool)
            self.set_bar_sequencer_enabled(enabled)
            print(f"[GV-LOAD] barra-sequencer: {'ON' if enabled else 'OFF'}")
        except Exception:
            pass
        try:
            self._links_loading = True
            self._start_links_extraction(pdf_path, list(self._current_render_sizes) or
                                          [(0, 0)] * self.total_pages)
        except Exception as e:
            print(f"[GV-LOAD] Errore links: {e}")
        print(f"[GV-LOAD] link: lazy on-demand, text_words={len(self._text_words)}", flush=True)
        if self._text_words:
            w0 = self._text_words[0]
            print(f"[GV-LOAD] prima parola: {w0['word']!r} @ page={w0['page']} "
                  f"({w0['rect'].x():.0f},{w0['rect'].y():.0f},"
                  f"{w0['rect'].width():.0f}x{w0['rect'].height():.0f})", flush=True)
        self._reposition_pages()
        state = self._pending_async_state
        self._pending_async_state = None
        if state:
            _saved_page, _saved_v, _saved_h, _saved_zoom, _has_prev_state = state
        else:
            _saved_page, _saved_v, _saved_h = 0, 0, 0
            _saved_zoom = self.zoom_mode
            _has_prev_state = False
        if _has_prev_state:
            self.current_page = _saved_page
        else:
            self.current_page = 0
        try:
            QTimer.singleShot(0, lambda: self.set_zoom_mode(_saved_zoom))
        except Exception:
            pass
        def _final_restore():
            import time as _tt
            if _has_prev_state:
                self._view.verticalScrollBar().setValue(_saved_v)
                self._view.horizontalScrollBar().setValue(_saved_h)
                print(f"[GV-LOAD] ripristinato scroll v={_saved_v} h={_saved_h}")
            else:
                self._view.verticalScrollBar().setValue(0)
                self._view.horizontalScrollBar().setValue(0)
            # Riattiva updates dopo lo scroll: paint unico alla posizione giusta
            try:
                self._view.setUpdatesEnabled(True)
                self._view.viewport().update()
            except Exception:
                pass
        QTimer.singleShot(0, _final_restore)
        self.page_updated.emit(f"Pagina 1 di {self.total_pages}")
        self.page_info.emit(1, self.total_pages)
        self.nav_prev_enabled.emit(False)
        self.nav_next_enabled.emit(self.total_pages > 1)
        self.pdf_loaded_signal.emit(True)

    def invalidate_cache(self):
        """Svuota la cache PDF (dopo compilazione).
        Salva lo snapshot corrente per il reload con placeholder."""
        if self.current_pdf and self.current_pdf in self._pdf_cache:
            self._last_valid_snapshot = (
                self.current_pdf, self._pdf_cache[self.current_pdf])
            print(f"[GV-LOAD] snapshot salvato per {os.path.basename(self.current_pdf)}")
        self._pdf_cache.clear()
        self._cache_order.clear()
        print("[GV-LOAD] Cache invalidata")


    def clear(self):
        self._hide_viewport_overlay()
        self._placeholder_mode = False
        # Cancella worker se in corso
        if self._render_worker and self._render_worker.isRunning():
            self._render_worker.cancel()
            self._render_worker.wait(500)
        self._render_worker = None
        """Svuota il viewer."""
        self._scene.clear()
        self._page_items = []
        self.pdf_document = None
        self.current_pdf = None
        self.total_pages = 0
        self.current_page = 0
        self.pdf_loaded_signal.emit(False)

    def _update_page_from_scroll(self, v_val):
        """Aggiorna self.current_page in base allo scroll verticale
        e emette i segnali page_info/nav_next/prev."""
        if getattr(self, '_nav_programmatic', False):
            return
        if not self._page_items:
            return
        # Trova la pagina visibile in alto (o la prima che si vede)
        scene_y = self._view.mapToScene(0, 0).y()
        # Considera la pagina che contiene (o e' piu' vicina a) scene_y
        best_idx = 0
        best_dist = float('inf')
        for i, item in enumerate(self._page_items):
            item_y = item.pos().y()
            _dims = item.data(1)
            item_h = _dims[1] if _dims else item.pixmap().height()
            # Distanza tra scene_y e la pagina
            if item_y <= scene_y <= item_y + item_h:
                best_idx = i
                best_dist = 0
                break
            d = min(abs(scene_y - item_y),
                    abs(scene_y - (item_y + item_h)))
            if d < best_dist:
                best_dist = d
                best_idx = i
        if best_idx != self.current_page:
            self.current_page = best_idx
            self.page_updated.emit(
                f"Pagina {best_idx + 1} di {self.total_pages}")
            self.page_info.emit(best_idx + 1, self.total_pages)
            self.nav_prev_enabled.emit(best_idx > 0)
            self.nav_next_enabled.emit(
                best_idx < self.total_pages - 1)

    def set_zoom_mode(self, text):
        """Modalita' zoom: 'Larghezza', 'Altezza', 'Pagina', '150%'..."""
        self.zoom_mode = text
        self.settings.setValue("pdf_zoom_mode", text)
        self.zoom_updated.emit(text)
        if not self.pdf_document or self.total_pages == 0:
            return
        try:
            # Salva la posizione delle scrollbar in percentuale PRIMA
            # dello zoom (0.0 = cima, 1.0 = fondo).
            _old_vbar = self._view.verticalScrollBar()
            _old_hbar = self._view.horizontalScrollBar()
            _v_max_before = _old_vbar.maximum()
            _h_max_before = _old_hbar.maximum()
            _v_ratio = (_old_vbar.value() / _v_max_before
                        if _v_max_before > 0 else 0.0)
            _h_ratio = (_old_hbar.value() / _h_max_before
                        if _h_max_before > 0 else 0.0)
            
            page = self.pdf_document[0]
            rect = page.rect
            vp_w = max(100, self._view.viewport().width() - 15)
            vp_h = max(100, self._view.viewport().height() - 15)
            if text == "Larghezza":
                # Zoom tale per cui la pagina base sta nella viewport
                target_w = vp_w
            elif text == "Altezza":
                target_h = vp_h
                target_w = int(rect.width * (target_h / rect.height))
            elif text == "Pagina":
                s_w = vp_w / rect.width
                s_h = vp_h / rect.height
                s = min(s_w, s_h)
                target_w = int(rect.width * s)
            elif "%" in text:
                val = float(text.replace("%", ""))
                # 100% = BASE_ZOOM
                target_w = int(rect.width * BASE_ZOOM * (val / 100.0))
            else:
                return
            # Applica scale uniforme
            if self._page_items:
                _d0 = self._page_items[0].data(1)
                current_item_w = _d0[0] if _d0 else self._page_items[0].pixmap().width()
            else:
                current_item_w = target_w
            # Tiene conto dello scale corrente dell'item (impostato
            # dal rendering adattivo high-res) per non sballare il calcolo.
            current_item_scale = (self._page_items[0].scale()
                                  if self._page_items else 1.0)
            if current_item_w <= 0 or current_item_scale <= 0:
                return
            factor = target_w / (current_item_w * current_item_scale)
            # Applica un transform "reset + scale"
            self._view.resetTransform()
            self._view.scale(factor, factor)
            
            # Correzione overflow: la scrollbar verticale potrebbe apparire
            # dopo lo scale, restringendo il viewport. Se ora c'e' overflow
            # orizzontale, riduciamo il fattore di conseguenza.
            if text == "Larghezza":
                for _ in range(3):
                    hbar = self._view.horizontalScrollBar()
                    if hbar.maximum() <= 0:
                        break
                    new_vp_w = max(100, self._view.viewport().width() - 5)
                    factor = factor * (new_vp_w / target_w)
                    self._view.resetTransform()
                    self._view.scale(factor, factor)
            
            # Ripristina la stessa percentuale di scroll.
            _new_vbar = self._view.verticalScrollBar()
            _new_hbar = self._view.horizontalScrollBar()
            _new_v_max = _new_vbar.maximum()
            _new_h_max = _new_hbar.maximum()
            if _new_v_max > 0:
                _new_vbar.setValue(int(_new_v_max * _v_ratio))
            if _new_h_max > 0:
                _new_hbar.setValue(int(_new_h_max * _h_ratio))
            
            self._zoom_timer.start(100)
        except Exception as e:
            print("[GV] errore set_zoom_mode:", e)

    def zoom_in(self):
        self._view.scale(1.15, 1.15)
        self._zoom_timer.start(100)
        pct = int(round(self._view.transform().m11() * 100))
        self.zoom_updated.emit(f"{pct}%")
        self.zoom_mode = f"{pct}%"
        self.settings.setValue("pdf_zoom_mode", self.zoom_mode)

    def zoom_out(self):
        self._view.scale(1 / 1.15, 1 / 1.15)
        self._zoom_timer.start(100)
        pct = int(round(self._view.transform().m11() * 100))
        self.zoom_updated.emit(f"{pct}%")
        self.zoom_mode = f"{pct}%"
        self.settings.setValue("pdf_zoom_mode", self.zoom_mode)

    def next_page(self):
        if self.current_page < self.total_pages - 1:
            self._goto_page(self.current_page + 1)

    def prev_page(self):
        if self.current_page > 0:
            self._goto_page(self.current_page - 1)

    def _goto_page(self, page_index, animate=True):
        if not (0 <= page_index < self.total_pages):
            return
        self.current_page = page_index
        item = self._page_items[page_index]
        scale = self._view.transform().m22()
        v_bar = self._view.verticalScrollBar()
        h_bar = self._view.horizontalScrollBar()
        target_v = int(item.pos().y() * scale)
        target_v = max(v_bar.minimum(), min(target_v, v_bar.maximum()))
        target_h = 0
        if self.side_by_side and page_index % 2 == 1:
            target_h = int(item.pos().x() * scale)
            target_h = max(h_bar.minimum(),
                           min(target_h, h_bar.maximum()))
        # Disabilita l'aggiornamento da scroll durante l'animazione
        # programmatica, poi lo riabilita a fine animazione.
        self._nav_programmatic = True
        self._animate_scroll(target_v=target_v, target_h=target_h,
                             duration_ms=250 if animate else 0)
        # Ripristina il flag dopo l'animazione (QTimer asincrono)
        QTimer.singleShot(
            300,
            lambda: setattr(self, '_nav_programmatic', False))
        self.page_updated.emit(
            f"Pagina {page_index + 1} di {self.total_pages}")
        self.page_info.emit(page_index + 1, self.total_pages)
        self.nav_prev_enabled.emit(page_index > 0)
        self.nav_next_enabled.emit(page_index < self.total_pages - 1)

    def _animate_scroll(self, target_v=None, target_h=None,
                        duration_ms=250):
        """Anima le scrollbar verso i target (OutCubic, durata ms).
        Con duration_ms <= 0 scatta subito (no animazione)."""
        v_bar = self._view.verticalScrollBar()
        h_bar = self._view.horizontalScrollBar()
        if duration_ms <= 0:
            if target_v is not None:
                v_bar.setValue(target_v)
            if target_h is not None:
                h_bar.setValue(target_h)
            return
        # Verticale
        if target_v is not None:
            if not hasattr(self, '_v_anim'):
                self._v_anim = QPropertyAnimation(
                    v_bar, b"value", self)
                self._v_anim.setEasingCurve(
                    QEasingCurve.Type.OutCubic)
            self._v_anim.stop()
            self._v_anim.setDuration(duration_ms)
            self._v_anim.setStartValue(v_bar.value())
            self._v_anim.setEndValue(target_v)
            self._v_anim.start()
        # Orizzontale
        if target_h is not None:
            if not hasattr(self, '_h_anim'):
                self._h_anim = QPropertyAnimation(
                    h_bar, b"value", self)
                self._h_anim.setEasingCurve(
                    QEasingCurve.Type.OutCubic)
            self._h_anim.stop()
            self._h_anim.setDuration(duration_ms)
            self._h_anim.setStartValue(h_bar.value())
            self._h_anim.setEndValue(target_h)
            self._h_anim.start()

    # --- Stub / no-op per fase successiva ---

    def set_highlight(self, rects_per_page, scroll_to=True):
        """Evidenzia i rect delle note corrispondenti a una selezione
        dell'editor.
        rects_per_page: dict {page_idx: [QRectF (scene coords), ...]}
        scroll_to=True: scrolla per mostrare il primo rect."""
        all_rects = []
        if rects_per_page:
            for pidx, rects in rects_per_page.items():
                for r in rects:
                    all_rects.append(r)
        self._view._highlight_rects = all_rects
        # QGraphicsView non ridisegna il foreground chiamando
        # semplicemente viewport().update(): serve anche invalidare
        # la cache del viewport.
        try:
            self._view.viewport().update()
            self._view.resetCachedContent()
            self._scene.update()
        except Exception:
            pass
        if scroll_to and all_rects:
            try:
                r = all_rects[0]
                self._view.ensureVisible(r, 60, 120)
            except Exception:
                pass

    def extract_note_coordinates(self):
        """TODO Fase 4: noteheads + all_clickables in scene coords."""
        pass

    def set_side_by_side(self, enabled):
        """Abilita/disabilita la vista a 2 pagine per riga."""
        self.side_by_side = bool(enabled)
        self.settings.setValue("pdf_side_by_side", self.side_by_side)
        self._reposition_pages()


    def _update_clickables_scene_coords(self):
        """Ricalcola i rect dei clickable in coordinate di scena,
        tenendo conto della posizione corrente delle pagine (es. side-by-side)."""
        for c in getattr(self, '_clickables', []):
            rel = c.get('rect_rel')
            page = c.get('page', 0)
            if rel is not None and page < len(getattr(self, '_page_items', [])):
                pos = self._page_items[page].pos()
                c['rect'] = rel.translated(pos)
        self._all_clickables = [
            (c['rect'], c['uri'], c['page'])
            for c in getattr(self, '_clickables', [])
        ]

    def _reposition_pages(self):
        """Ricalcola le posizioni X/Y degli item in base a side_by_side."""
        if not self._page_items:
            return
        from PyQt6.QtWidgets import QGraphicsPixmapItem
        gap = PAGE_SPACING
        if self.side_by_side:
            # 2 colonne: impagino a coppie
            y = 0
            max_h_in_row = 0
            for i, item in enumerate(self._page_items):
                col = i % 2
                if col == 0:
                    # nuova riga
                    if i > 0:
                        y += max_h_in_row + gap
                        max_h_in_row = 0
                    item.setPos(0, y)
                else:
                    # seconda colonna: X = width effettiva della pagina precedente + gap
                    prev = self._page_items[i - 1]
                    _pd = prev.data(1)
                    prev_w = (_pd[0] if _pd else prev.pixmap().width()) * prev.scale()
                    item.setPos(prev_w + gap, y)
                _dims = item.data(1)
                _h = _dims[1] if _dims else item.pixmap().height()
                h = _h * item.scale()
                if h > max_h_in_row:
                    max_h_in_row = h
        else:
            # 1 colonna: X=0, Y cumulativo
            y = 0
            for item in self._page_items:
                item.setPos(0, y)
                _dims = item.data(1)
                _h = _dims[1] if _dims else item.pixmap().height()
                y += _h * item.scale() + gap
        # Aggiorna la posizione dei clickable (se la pagina si sposta)
        self._update_clickables_scene_coords()
        # Aggiorna la scene rect e lo scroll
        self._scene.setSceneRect(self._compute_scene_rect())
        self._view.verticalScrollBar().setValue(0)
        self._view.horizontalScrollBar().setValue(0)

    def set_bar_sequencer_enabled(self, enabled):
        self.show_progress_line = bool(enabled)
        if hasattr(self, "_view"):
            self._view.show_progress_line = bool(enabled)
            if not enabled:
                self._view._progress_rect = None
            self._view.viewport().update()

    def reload_bar_margin(self):
        pass

    def apply_theme(self, ui):
        """Tema: sfondo scuro chiaro."""
        try:
            self._view.setBackgroundBrush(QBrush(QColor(64, 64, 64)))
        except Exception:
            pass

    def show_midi_progress(self):
        """Mostra la barra-sequencer (solo se abilitata nelle preferenze)."""
        try:
            enabled = self.settings.value("bar_sequencer_enabled", True, type=bool)
        except Exception:
            enabled = True
        if enabled:
            self.set_bar_sequencer_enabled(True)

    def hide_midi_progress(self):
        """Nasconde la barra-sequencer."""
        self.set_bar_sequencer_enabled(False)

    def update_midi_progress(self, *args, **kwargs):
        """Stub: mantenuto per compatibilità."""
        pass

    def update_note_position(self, *args, **kwargs):
        """Stub: mantenuto per compatibilità."""
        pass

    def _ensure_spacetime_loaded(self):
        """Ritorna True se i dati spacetime sono pronti (avvia worker se serve)."""
        if self._spacetime_data is not None:
            return True
        if self._spacetime_failed:
            return False
        if self._spacetime_loading:
            return False
        if self._is_compiling:
            return False

        ly_path = self.current_pdf.rsplit(".", 1)[0] + ".ly"
        if not os.path.exists(ly_path):
            self._spacetime_failed = True
            return False

        import json
        from pathlib import Path as _P
        cache_dir = _P.home() / ".cache" / "galilevi"
        cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file = cache_dir / (os.path.basename(ly_path) + ".spacetime.json")

        ly_mtime = os.path.getmtime(ly_path)
        if cache_file.exists() and os.path.getmtime(cache_file) >= ly_mtime:
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                from .spacetime_dump import CACHE_VERSION
                if cached.get("cache_version") != CACHE_VERSION:
                    print(f"[SPACETIME] Cache obsoleta (v{cached.get('cache_version')} != v{CACHE_VERSION}), ricompilo")
                    raise FileNotFoundError("cache version mismatch")
                self._spacetime_data = cached
                # v5 DTW: costruisci match_curve anche dal ramo cache
                if getattr(self, '_match_curve', None) is None:
                    if getattr(self, '_has_suspect_systems', False):
                        self._match_curve = []
                    else:
                        try:
                            from .match_curve import build_match_curve
                            pdf = getattr(self, 'current_pdf', None)
                            if pdf:
                                self._match_curve = build_match_curve(pdf, cached, n_staves=len(self._geometric_systems))
                            else:
                                self._match_curve = []
                        except Exception as e:
                            print(f'[MATCH_CURVE] build errore (cache): {e}')
                            self._match_curve = []
                print(f"[SPACETIME] Cache caricata: {len(self._spacetime_data['systems'])} sistemi")
                # Fix: chiama _build_audio_map anche al load da cache
                # (prima veniva chiamato solo in _on_spacetime_ready)
                self._build_audio_map(self._spacetime_data)
                return True
            except Exception as e:
                print(f"[SPACETIME] Cache corrotta, ricompilo: {e}")

        self._spacetime_loading = True
        self._spacetime_worker = _SpacetimeWorker(ly_path, str(cache_file))
        self._spacetime_worker.finished_data.connect(self._on_spacetime_ready)
        self._spacetime_worker.failed.connect(self._on_spacetime_error)
        self._spacetime_worker.start()
        print("[SPACETIME] Estrazione in background avviata...")
        return False

    def _on_spacetime_ready(self, data):
        self._spacetime_data = data
        # v5 DTW: costruisci match_curve (bypass counter)
        import time as _t
        _t_step = _t.time()
        if getattr(self, '_match_curve', None) is None:
            if getattr(self, '_has_suspect_systems', False):
                self._match_curve = []
            else:
                try:
                    from .match_curve import build_match_curve
                    pdf = getattr(self, 'current_pdf', None)
                    if pdf:
                        self._match_curve = build_match_curve(pdf, self._spacetime_data, n_staves=len(self._geometric_systems))
                    else:
                        self._match_curve = []
                except Exception as e:
                    print(f'[MATCH_CURVE] build errore: {e}')
                    self._match_curve = []
        self._spacetime_loading = False
        _t_step = _t.time()
        self._build_audio_map(data)

    def _build_audio_map(self, data):
        """Pre-calcola durate misure e timeline audio (repeat+anacrusi)."""
        mst = data.get("measure_start_ticks", [])
        pm = data.get("playback_map", [])
        tick_max = data.get("tick_max", 0)
        if not mst or not pm:
            self._audio_measure_starts = []
            self._audio_measure_durations = []
            self._audio_tick_max = 0
            return
        
        # Durate misure visive
        vis_durations = []
        for i in range(len(mst) - 1):
            vis_durations.append(mst[i+1] - mst[i])
        if len(mst) > 0:
            vis_durations.append(tick_max - mst[-1])
        
        # Espandi secondo playback_map
        audio_durations = []
        for vm in pm:
            if vm < len(vis_durations):
                audio_durations.append(vis_durations[vm])
            else:
                audio_durations.append(vis_durations[-1])
        
        audio_starts = []
        acc = 0
        for d in audio_durations:
            audio_starts.append(acc)
            acc += d
        
        self._audio_measure_durations = audio_durations
        self._audio_measure_starts = audio_starts
        self._audio_tick_max = acc
        self._vis_durations = vis_durations
        self._vis_starts = mst

        print(f"[SPACETIME] Dump pronto (background): {len(data['systems'])} sistemi, tick_max={data.get('tick_max', '?')}")

    def _on_spacetime_error(self, msg):
        self._spacetime_failed = True
        self._spacetime_loading = False
        print(f"[SPACETIME] Errore in background: {msg}")

    def set_compilation_state(self, is_compiling):
        """Imposta lo stato di compilazione manuale (blocca il dump)."""
        self._is_compiling = bool(is_compiling)

    def kill_spacetime_worker(self):
        """Termina il worker spacetime se attivo."""
        if self._spacetime_worker is not None:
            try:
                self._spacetime_worker.quit()
                if not self._spacetime_worker.wait(1000):
                    self._spacetime_worker.terminate()
                    self._spacetime_worker.wait(500)
            except Exception as e:
                print(f"[SPACETIME] Errore kill worker: {e}")
            self._spacetime_worker = None
            self._spacetime_loading = False


    def update_note_position_timed(self, idx, num, elapsed, total, *args, **kwargs):
        """Aggiorna la barra-sequencer in base al tempo trascorso.
        Usa il motore geometrico v2: (page, x, y_top, y_bot).
        """
        if not getattr(self, "show_progress_line", False):
            return
        if not getattr(self, "_geometric_systems", None):
            return
        if total <= 0:
            return
        # Assicurati che la view sia allineata (può capitare dopo un toggle)
        self._view.show_progress_line = True

        from PyQt6.QtCore import QRectF

        # Compensazione del ritardo visivo (audio vs schermo).
        # 60 ms è un buon compromesso per la maggior parte delle schede audio.
        from PyQt6.QtCore import QSettings
        _s = QSettings("LilyEditor", "LilyPondEditor")
        SYNC_OFFSET = _s.value("pdf_sync_offset_ms", 100, type=int) / 1000.0
        adjusted_elapsed = min(max(elapsed + SYNC_OFFSET, 0.0), total)

        # Prova a usare il dump spacetime (preciso)
        if self._ensure_spacetime_loaded():
            res = self._compute_from_spacetime(adjusted_elapsed, total)
            if res is None:
                return
        elif getattr(self, "_spacetime_loading", False):
            # Dump in caricamento: blocca la barra (nessun movimento)
            return
        else:
            # Fallback: stima geometrica
            from .seq_geometric import (
                sync_geometric, compute_measure_distribution)
            n_battute = 0
            if getattr(self, "_tempo_info", None):
                dur = self._tempo_info["duration_per_measure"]
                if dur > 0:
                    n_battute = total / dur
            if n_battute <= 0:
                n_battute = len(self._geometric_systems) * 2.2
            distribution = compute_measure_distribution(
                self._geometric_systems, n_battute)
            res = sync_geometric(adjusted_elapsed, total, self._geometric_systems,
                                self._tempo_info, distribution)
            if not res:
                return

        page, x, y_top, y_bot = res
        
        if page >= len(self._page_items):
            return

        page_item = self._page_items[page]
        page_x = page_item.pos().x()
        page_y = page_item.pos().y()
        
        x_scene = page_x + (x * BASE_ZOOM)
        y_top_scene = page_y + (y_top * BASE_ZOOM)
        y_bot_scene = page_y + (y_bot * BASE_ZOOM)
        
        rect = QRectF(x_scene, y_top_scene, 4, y_bot_scene - y_top_scene)
        self._view._progress_rect = rect
        self._view.viewport().update()

        # Scroll automatico: se la barra è fuori o vicina ai bordi, centra
        self._maybe_scroll_to_bar(rect)

    def _maybe_scroll_to_bar(self, rect):
        """Se la barra è fuori dalla viewport (o vicina al bordo), scrolla."""
        view = self._view
        vp = view.viewport()
        # Retta della viewport in coordinate scena
        vp_tl = view.mapToScene(0, 0)
        vp_br = view.mapToScene(vp.width(), vp.height())
        vp_rect = QRectF(vp_tl, vp_br)
        
        # Margine: la barra è "vicina al bordo" se dista meno di 80px
        margin = 80.0  # in coordinate scena (= pixel a zoom 1)
        # Controlla se il rect è completamente dentro con margine
        needs_scroll_v = False
        bar_y = rect.center().y()
        if bar_y < vp_rect.top() + margin:
            needs_scroll_v = True
        elif bar_y > vp_rect.bottom() - margin:
            needs_scroll_v = True
        
        needs_scroll_h = False
        bar_x = rect.center().x()
        if bar_x < vp_rect.left() + margin:
            needs_scroll_h = True
        elif bar_x > vp_rect.right() - margin:
            needs_scroll_h = True
        
        if not (needs_scroll_v or needs_scroll_h):
            return
        
        # Calcola target: centra la barra
        target_v = None
        target_h = None
        v_bar = view.verticalScrollBar()
        h_bar = view.horizontalScrollBar()
        
        if needs_scroll_v:
            # vp_tl.y() è la coordinata scena del top della viewport.
            # Vogliamo che bar_y sia al centro della viewport:
            # nuova_vp_top = bar_y - vp_height/2
            vp_h_scene = vp_rect.height()
            new_vp_top = bar_y - vp_h_scene / 2
            delta_scene = new_vp_top - vp_rect.top()
            # Converti in pixel scrollbar
            delta_scroll = int(delta_scene * view.transform().m11())
            target_v = max(0, v_bar.value() + delta_scroll)
        
        if needs_scroll_h:
            vp_w_scene = vp_rect.width()
            new_vp_left = bar_x - vp_w_scene / 2
            delta_scene = new_vp_left - vp_rect.left()
            delta_scroll = int(delta_scene * view.transform().m11())
            target_h = max(0, h_bar.value() + delta_scroll)
        
        # Se un'animazione di scroll è già in corso, non avviarne un'altra
        if getattr(self, '_scroll_animating', False):
            return
        
        # Anima scroll (250ms) e blocca _update_page_from_scroll
        self._scroll_animating = True
        self._nav_programmatic = True
        self._animate_scroll(target_v, target_h, duration_ms=250)
        from PyQt6.QtCore import QTimer
        def _finish():
            self._scroll_animating = False
            self._nav_programmatic = False
        QTimer.singleShot(300, _finish)

    def measure_to_seek_percent(self, measure_visual, mid_total_time=None):
        """Converte una misura visiva (1-based) nel percent (0-100) del
        player MIDI, cioe' rispetto a mid_total_time (durata totale del
        file MIDI). Se mid_total_time e' None usa l'ultimo tempo noto
        della tempo_timeline (fallback legacy)."""
        if measure_visual is None or measure_visual < 1:
            return None
        if not self._ensure_spacetime_loaded():
            return None
        data = self._spacetime_data
        if not data:
            return None
        mst = data.get("measure_start_ticks", [])
        if not mst:
            return None
        if measure_visual > len(mst):
            measure_visual = len(mst)
        vis_idx = measure_visual - 1
        tick_target = float(mst[vis_idx])

        tt = data.get("tempo_timeline", [])
        if not tt:
            tick_max = data.get("tick_max", 0)
            if tick_max <= 0:
                return None
            return (tick_target / tick_max) * 100.0

        denom = mid_total_time if (mid_total_time and mid_total_time > 0) else tt[-1][0]
        if denom <= 0:
            return None

        if tick_target <= tt[0][1]:
            t_target = tt[0][0]
        elif tick_target >= tt[-1][1]:
            t_target = tt[-1][0]
        else:
            lo, hi = 0, len(tt) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if tt[mid][1] < tick_target:
                    lo = mid + 1
                else:
                    hi = mid
            t0, tk0 = tt[lo - 1]
            t1, tk1 = tt[lo]
            if tk1 == tk0:
                t_target = t0
            else:
                frac = (tick_target - tk0) / (tk1 - tk0)
                t_target = t0 + frac * (t1 - t0)

        pct = (t_target / denom) * 100.0
        return max(0.0, min(100.0, pct))

    def _compute_from_spacetime(self, elapsed, total):

        # v5 DTW: se match_curve esiste, usala (bypass counter)
        if getattr(self, '_match_curve', None):
            import bisect as _bisect
            _times = [pt[0] for pt in self._match_curve]
            _idx = _bisect.bisect_left(_times, elapsed)
            if _idx <= 0:
                _pt = self._match_curve[0]
                return (_pt[1], _pt[2], _pt[3], _pt[4])
            if _idx >= len(_times):
                _pt = self._match_curve[-1]
                return (_pt[1], _pt[2], _pt[3], _pt[4])
            _t0, _p0, _x0, _yt0, _yb0 = self._match_curve[_idx-1]
            _t1, _p1, _x1, _yt1, _yb1 = self._match_curve[_idx]
            if _t1 == _t0:
                return (_p0, _x0, _yt0, _yb0)
            _frac = max(0.0, min(1.0, (elapsed - _t0) / (_t1 - _t0)))
            if _p0 != _p1 or abs(_yt0 - _yt1) > 30:
                return (_p0, _x0, _yt0, _yb0) if _frac < 0.5 else (_p1, _x1, _yt1, _yb1)
            _x = _x0 + _frac * (_x1 - _x0)
            _yt = _yt0 + _frac * (_yt1 - _yt0)
            _yb = _yb0 + _frac * (_yb1 - _yb0)
            return (_p0, _x, _yt, _yb)
        """Calcola (page, x_pdf, y_top, y_bot) usando il dump spacetime esatto.
        
        Ritorna None se qualcosa non torna.
        """
        if not self._spacetime_data or not self._geometric_systems:
            return None
        
        data = self._spacetime_data

        tick_max = data["tick_max"]
        if tick_max <= 0:
            return None
        
        # Tick corrente proporzionale al tempo
        # Calcola il tick usando la mappa dei repeat (se disponibile)
        playback_map = data.get("playback_map", [])
        measure_start_ticks = data.get("measure_start_ticks", [])

        if (playback_map and self._tempo_info 
                and self._audio_tick_max > 0 and self._audio_measure_starts):
            pct = elapsed / total if total > 0 else 0
            
            # Se playback_map e' identita' (nessun repeat), la timeline audio
            # coincide con quella visiva. Usa direttamente tick_max per evitare
            # offset sistematico (es. 1 misura persa dal parser: Farewell-D).
            is_identity = (len(playback_map) == len(self._audio_measure_starts)
                           and all(playback_map[i] == i for i in range(len(playback_map))))
            
            if is_identity:
                tempo_timeline = data.get("tempo_timeline", [])
                if tempo_timeline and tempo_timeline[-1][1] >= 0.8 * tick_max:
                    if elapsed <= tempo_timeline[0][0]:
                        tick_cur = float(tempo_timeline[0][1])
                    elif elapsed >= tempo_timeline[-1][0]:
                        tick_cur = float(tempo_timeline[-1][1])
                    else:
                        lo_t, hi_t = 0, len(tempo_timeline) - 1
                        while lo_t < hi_t:
                            mid_t = (lo_t + hi_t + 1) // 2
                            if tempo_timeline[mid_t][0] <= elapsed:
                                lo_t = mid_t
                            else:
                                hi_t = mid_t - 1
                        if lo_t + 1 < len(tempo_timeline):
                            t_a, v_a = tempo_timeline[lo_t]
                            t_b, v_b = tempo_timeline[lo_t + 1]
                            if t_b > t_a:
                                frac_t = max(0.0, min(1.0, (elapsed - t_a) / (t_b - t_a)))
                                tick_cur = v_a + frac_t * (v_b - v_a)
                            else:
                                tick_cur = float(v_a)
                        else:
                            tick_cur = float(tempo_timeline[lo_t][1])
                else:
                    tick_cur = pct * tick_max
                audio_tick = tick_cur
            else:
                # Con repeat: usa playback_map
                audio_tick = pct * self._audio_tick_max

                # Bisezione per trovare la misura audio
                lo, hi = 0, len(self._audio_measure_starts) - 1
                audio_measure = 0
                while lo <= hi:
                    mid = (lo + hi) // 2
                    if self._audio_measure_starts[mid] <= audio_tick:
                        audio_measure = mid
                        lo = mid + 1
                    else:
                        hi = mid - 1

                if audio_measure >= len(playback_map):
                    audio_measure = len(playback_map) - 1

                start = self._audio_measure_starts[audio_measure]
                dur = self._audio_measure_durations[audio_measure]
                frac = (audio_tick - start) / dur if dur > 0 else 0
                frac = max(0.0, min(1.0, frac))

                visual_measure = playback_map[audio_measure]
                if visual_measure < len(self._vis_starts) and visual_measure < len(self._vis_durations):
                    tick_cur = self._vis_starts[visual_measure] + frac * self._vis_durations[visual_measure]
                else:
                    tick_cur = audio_tick
        elif measure_start_ticks and self._tempo_info and playback_map:
            # Fallback proporzionale
            pct = elapsed / total if total > 0 else 0
            audio_measure_float = pct * len(playback_map)
            audio_measure = min(int(audio_measure_float), len(playback_map) - 1)
            frac_measure = audio_measure_float - audio_measure
            visual_measure = playback_map[audio_measure]
            if visual_measure < len(measure_start_ticks) - 1:
                start_tick = measure_start_ticks[visual_measure]
                end_tick = measure_start_ticks[visual_measure + 1]
                tick_cur = start_tick + frac_measure * (end_tick - start_tick)
            else:
                start_tick = measure_start_ticks[-1]
                tick_cur = start_tick + frac_measure * (tick_max - start_tick)
        else:
            tick_cur = (elapsed / total) * tick_max
            # v5 Step 2: override con tempo_timeline (mido timing preciso)
            tempo_timeline = data.get('tempo_timeline', [])
            if tempo_timeline and tempo_timeline[-1][1] >= 0.8 * tick_max:
                lo, hi = 0, len(tempo_timeline) - 1
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if tempo_timeline[mid][0] <= elapsed:
                        lo = mid
                    else:
                        hi = mid - 1
                if lo + 1 < len(tempo_timeline):
                    t0, tk0 = tempo_timeline[lo]
                    t1, tk1 = tempo_timeline[lo + 1]
                    if t1 > t0:
                        frac = max(0.0, min(1.0, (elapsed - t0) / (t1 - t0)))
                        tick_cur = tk0 + frac * (tk1 - tk0)
                    else:
                        tick_cur = float(tk0)
                else:
                    tick_cur = float(tempo_timeline[lo][1])
        
        # Trova il sistema del dump che contiene questo tick.
        # Se siamo in un gap (pausa/respiro tra un rigo e il successivo),
        # restiamo sull'ultimo sistema che termina prima del tick corrente,
        # così la barra non salta all'ultimo sistema del brano.
        sys_idx = None
        for i, s in enumerate(data["systems"]):
            if s["tick_start"] <= tick_cur <= s["tick_end"]:
                sys_idx = i
                break

        if sys_idx is None:
            if tick_cur < data["systems"][0]["tick_start"]:
                sys_idx = 0
            else:
                last_done = 0
                for i, s in enumerate(data["systems"]):
                    if s["tick_end"] < tick_cur:
                        last_done = i
                    else:
                        break
                sys_idx = last_done
        
        # Controlla che ci sia un sistema PDF corrispondente.
        # Se il PDF ha piu' staves che sistemi (es. Staff + TabStaff),
        # unisci gli staves in sistemi visivi.
        from .seq_geometric import merge_staves_into_systems
        n_dump = len(data["systems"])
        pdf_systems = merge_staves_into_systems(self._geometric_systems, n_dump)
        
        # Se il dump ha piu' sistemi del PDF (es. FABER 8 vs 6, counter
        # Scheme conta sub-sistemi), scala proporzionalmente invece di
        # restituire None (che farebbe sparire la barra).
        if sys_idx >= len(pdf_systems):
            if len(data["systems"]) > 0:
                sys_idx = int(sys_idx * len(pdf_systems) / len(data["systems"]))
                sys_idx = min(sys_idx, len(pdf_systems) - 1)
            else:
                return None
        
        dump_sys = data["systems"][sys_idx]
        pdf_sys = pdf_systems[sys_idx]
        # pdf_x_base = prima nota vera (Emmentaler), ma non prima di x_min.
        # Su file dove Emmentaler da' un valore sospetto (piu' a sinistra
        # di x_min, es. nota di un'altra voce o falso positivo), usa x_min.
        x_note = pdf_sys.get("x_min_note")
        if x_note is None or x_note < pdf_sys["x_min"]:
            pdf_x_base = pdf_sys["x_min"]
        else:
            pdf_x_base = x_note
        
        # Scala X: dump -> PDF
        dump_w = dump_sys["x_max"] - dump_sys["x_min"]
        pdf_w = pdf_sys["x_max"] - pdf_x_base
        if dump_w <= 0:
            scale_x = 1.0
        else:
            scale_x = pdf_w / dump_w
        
        # Interpola la X. Priorita': barline (spaziatura uniforme) > note.
        events = dump_sys["events"]
        barlines = dump_sys.get("barlines") or []
        # Prepende (tick_start, x_min) ai barlines: senza di esso, quando
        # tick_cur e' prima della prima barline (inizio rigo), il codice
        # usa la X della PRIMA barline (= fine della prima battuta) ->
        # la barra salta a meta' rigo per poi tornare indietro.
        if len(barlines) >= 2:
            anchor_map = {}
            for ev in events:
                if len(ev) >= 2:
                    t_ev, x_ev = ev[0], ev[1]
                    if t_ev not in anchor_map or x_ev < anchor_map[t_ev]:
                        anchor_map[t_ev] = x_ev
            anchor_map[dump_sys["tick_start"]] = dump_sys["x_min"]
            for bl in barlines:
                anchor_map[bl[0]] = bl[1]
            anchors = sorted(anchor_map.items(), key=lambda item: item[0])
        else:
            anchors = events

        if not anchors:
            x_dump = dump_sys["x_min"]
        else:
            x_dump = dump_sys["x_max"]  # default: bordo destro del rigo
            if tick_cur <= anchors[0][0]:
                x_dump = anchors[0][1]
            elif tick_cur >= anchors[-1][0]:
                x_dump = anchors[-1][1]
            else:
                for j in range(len(anchors) - 1):
                    t0, x0 = anchors[j][0], anchors[j][1]
                    t1, x1 = anchors[j + 1][0], anchors[j + 1][1]
                    if t0 <= tick_cur <= t1:
                        if t1 == t0:
                            x_dump = x0
                        else:
                            frac = (tick_cur - t0) / (t1 - t0)
                            x_dump = x0 + frac * (x1 - x0)
                        break
        
        # Converti in coordinata PDF
        x_pdf = pdf_x_base + (x_dump - dump_sys["x_min"]) * scale_x
        x_pdf = max(pdf_x_base, min(pdf_sys["x_max"], x_pdf))
        
        return (pdf_sys["page"], x_pdf, pdf_sys["y_top"], pdf_sys["y_bot"])

    def open_externally(self):
        """Apre il PDF corrente col visore di sistema."""
        try:
            if self.current_pdf and os.path.exists(self.current_pdf):
                import subprocess
                subprocess.Popen(["xdg-open", self.current_pdf])
        except Exception:
            pass

    # ---------------------------------------------------------------
    # Eventi
    # ---------------------------------------------------------------

    def _render_high_res(self):
        """Avvia il rendering ad alta risoluzione in un thread separato."""
        if not getattr(self, "current_pdf", None):
            return
        try:
            current_zoom = self._view.transform().m11()
            if current_zoom <= BASE_ZOOM * 1.05:
                return

            view_rect = self._view.mapToScene(self._view.viewport().rect()).boundingRect()
            visible = []
            for i, item in enumerate(getattr(self, "_page_items", [])):
                if item.sceneBoundingRect().intersects(view_rect):
                    visible.append(i)
            if not visible:
                return

            if getattr(self, "_zoom_worker", None) is not None:
                try:
                    self._zoom_worker.cancel()
                    self._zoom_worker.wait(200)
                except Exception:
                    pass

            self._zoom_target_zoom = current_zoom
            self._zoom_worker = _ZoomRenderWorker(self.current_pdf, current_zoom, visible)
            self._zoom_worker.page_ready.connect(self._on_zoom_page_ready)
            self._zoom_worker.start()
        except Exception as e:
            print(f"[ZOOM-HR] errore: {e}")

    def _on_zoom_page_ready(self, index, img):
        """Riceve un QImage dal worker e aggiorna il pixmap."""
        try:
            if index >= len(self._page_items):
                return
            from PyQt6.QtGui import QPixmap
            from PyQt6.QtCore import Qt
            item = self._page_items[index]
            item.setPixmap(QPixmap.fromImage(img))
            zoom = getattr(self, "_zoom_target_zoom", BASE_ZOOM)
            item.setScale(BASE_ZOOM / zoom)
            item.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        except Exception as e:
            print(f"[ZOOM-HR] update error: {e}")


    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta != 0:
                factor = 1.0 + (delta / 120.0) * 0.15
                # Su = zoom IN
                self._view.scale(factor, factor)
                self._zoom_timer.start(100)
                # NOTA: m11 e' gia' il fattore di scala relativo a 100%.
                # NON dividere per BASE_ZOOM (bug precedente: 150% -> 75%).
                pct = int(round(self._view.transform().m11() * 100))
                self.zoom_updated.emit(f"{pct}%")
                # Aggiorna zoom_mode cosi' il prossimo load_pdf
                # ripristina questa percentuale invece del vecchio valore.
                self.zoom_mode = f"{pct}%"
                self.settings.setValue("pdf_zoom_mode", self.zoom_mode)
                event.accept()
                return
        super().wheelEvent(event)

    def eventFilter(self, source, event):
        # Ctrl+rotellina: zoom fluido (lo zoom e' una trasformazione
        # della view, quindi l'evento arriva alla view stessa, non al
        # contenitore PDFViewer).
        if event.type() == event.Type.Wheel:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                delta = event.angleDelta().y()
                if delta != 0:
                    factor = 1.0 + (delta / 120.0) * 0.15
                    self._view.scale(factor, factor)
                    self._zoom_timer.start(100)
                    pct = int(round(self._view.transform().m11() * 100))
                    self.zoom_updated.emit(f"{pct}%")
                    self.zoom_mode = f"{pct}%"
                    self.settings.setValue("pdf_zoom_mode", self.zoom_mode)
                    return True

        # Hover: quando il mouse si muove sulla viewport, cerca un
        # clickable sotto al punto e aggiorna il rettangolo blu.
        if event.type() == event.Type.MouseMove:
            if source == self._view.viewport():
                if getattr(self, '_loupe_active', False):
                    self._update_loupe(event.position().toPoint())
                scene_pos = self._view.mapToScene(
                    event.position().toPoint())
                hit = self._find_clickable(scene_pos)
                new_hover = hit['rect'] if hit else None
                # Se non c'e' una nota sotto, cerca una parola di testo
                word_hit = None
                if hit is None:
                    word_hit = self._find_word(scene_pos)
                new_word_hover = word_hit['rect'] if word_hit else None
                changed = (new_hover != self._view._hover_rect
                           or new_word_hover
                           != self._view._hover_word_rect)
                if changed:
                    self._view._hover_rect = new_hover
                    self._view._hover_word_rect = new_word_hover
                    try:
                        self._view.viewport().update()
                    except Exception:
                        pass
                    if hit:
                        if hit.get('file') is not None:
                            self.note_hovered.emit(
                                hit['file'], hit['line'], hit['col'])
                        else:
                            self.note_unhovered.emit()
                    else:
                        self.note_unhovered.emit()
                # Cursore: dito indice su nota/parola, freccia altrove.
                # Solo se non c'e' un drag in corso.
                if not event.buttons():
                    if hit is not None or word_hit is not None:
                        self._view.viewport().setCursor(
                            Qt.CursorShape.PointingHandCursor)
                    else:
                        self._view.viewport().setCursor(
                            Qt.CursorShape.ArrowCursor)

        # Mouse esce dalla viewport: pulisci hover
        if event.type() == event.Type.Leave:
            if source == self._view.viewport():
                if (self._view._hover_rect is not None
                        or self._view._hover_word_rect is not None):
                    self._view._hover_rect = None
                    self._view._hover_word_rect = None
                    self._view.viewport().update()
                    self.note_unhovered.emit()
                self._view.viewport().setCursor(
                    Qt.CursorShape.ArrowCursor)

        # Click sinistro / destro sulla viewport: mappa in scene coords
        # e cerca un link textedit sotto al punto.
        if event.type() == event.Type.MouseButtonPress:
            if source == self._view.viewport():
                scene_pos = self._view.mapToScene(
                    event.position().toPoint())
                hit = self._find_clickable(scene_pos)
                btn = event.button()
                if hit is not None:
                    uri = hit.get('uri', '')
                    if uri.startswith('http://') or uri.startswith('https://'):
                        if btn == Qt.MouseButton.LeftButton:
                            from PyQt6.QtGui import QDesktopServices
                            from PyQt6.QtCore import QUrl
                            QDesktopServices.openUrl(QUrl(uri))
                            return True
                        elif btn == Qt.MouseButton.RightButton:
                            from PyQt6.QtWidgets import QApplication, QMenu, QToolTip
                            from PyQt6.QtGui import QCursor, QDesktopServices
                            from PyQt6.QtCore import QUrl
                            menu = QMenu(self._view.viewport())
                            act_open = menu.addAction("Apri nel browser")
                            act_copy = menu.addAction("Copia link")
                            word_hit = self._find_word(scene_pos)
                            act_edit = None
                            if word_hit:
                                act_edit = menu.addAction(
                                    f"Modifica testo '{word_hit['word']}'")
                            chosen = menu.exec(QCursor.pos())
                            if chosen == act_open:
                                QDesktopServices.openUrl(QUrl(uri))
                            elif chosen == act_copy:
                                QApplication.clipboard().setText(uri)
                                QToolTip.showText(
                                    QCursor.pos(),
                                    f"Link copiato negli appunti:\n{uri}",
                                    self._view.viewport())
                            elif act_edit is not None and chosen == act_edit:
                                self.word_clicked.emit(
                                    word_hit['word'],
                                    self._target_file_for_word(word_hit), -1)
                            event.accept()
                            return True
                    is_shift = bool(
                        event.modifiers()
                        & Qt.KeyboardModifier.ShiftModifier)
                    if btn == Qt.MouseButton.LeftButton:
                        if is_shift:
                            self.note_shift_clicked.emit(
                                hit['file'], hit['line'], hit['col'])
                        else:
                            self._ensure_long_press_timer()
                            self._long_press_hit = hit
                            self._long_press_fired = False
                            self._long_press_timer.start(600)
                        return True
                    elif btn == Qt.MouseButton.RightButton:
                        if hit.get('file') is not None:
                            self.note_right_clicked.emit(
                                hit['file'], hit['line'], hit['col'])
                        return True
                else:
                    if btn == Qt.MouseButton.LeftButton:
                        # Prova parola di testo (titoli, tempo...)
                        word_hit = self._find_word(scene_pos)
                        if word_hit:
                            self.word_clicked.emit(
                                word_hit['word'],
                                self._target_file_for_word(word_hit), -1)
                            return True
                        # Vuoto: deseleziona
                        self.note_blank_clicked.emit()
                        return False
                    elif btn == Qt.MouseButton.RightButton:
                        word_hit = self._find_word(scene_pos)
                        if word_hit:
                            self.word_right_clicked.emit(word_hit['word'])
                            return True

        if event.type() == event.Type.MouseButtonRelease:
            if source == self._view.viewport():
                if event.button() == Qt.MouseButton.LeftButton:
                    _timer = getattr(self, '_long_press_timer', None)
                    if _timer is not None and _timer.isActive():
                        _timer.stop()
                        _hit = getattr(self, '_long_press_hit', None)
                        _fired = getattr(self, '_long_press_fired', False)
                        self._long_press_hit = None
                        self._long_press_fired = False
                        if (not _fired and _hit is not None
                                and _hit.get('file') is not None):
                            self.note_clicked.emit(_hit['file'], _hit['line'], _hit['col'])
                        return True
        # Esc: chiude la lente se attiva
        if event.type() == event.Type.KeyPress and event.key() == 0x01000000:
            if getattr(self, '_loupe_active', False):
                self._deactivate_loupe()
                return True

        return super().eventFilter(source, event)

    def _target_file_for_word(self, word_hit):
        page_map = getattr(self, "page_file_map", None)
        if not isinstance(page_map, dict) or not page_map:
            return ""
        page = word_hit.get("page")
        if page is None:
            return ""
        entries = page_map.get(page + 1) or page_map.get(str(page + 1))
        if not entries:
            return ""
        if page >= len(getattr(self, "_page_items", [])):
            return entries[0][1]
        page_top = self._page_items[page].pos().y()
        y_pdf = (word_hit["rect"].center().y() - page_top) / BASE_ZOOM
        target = entries[0][1]
        for y_top, path in entries:
            if y_top <= y_pdf + 2.0:
                target = path
            else:
                break
        return target

    def _find_word(self, scene_pos):
        """Cerca una parola di testo sotto scene_pos (hit esatto)."""
        for w in self._text_words:
            if w['rect'].contains(scene_pos):
                return w
        return None

    def _on_long_press_timeout(self):
        if getattr(self, '_long_press_hit', None):
            hit = self._long_press_hit
            self._long_press_fired = True
            self.note_long_pressed.emit(hit['file'], hit['line'], hit['col'])

    def _ensure_long_press_timer(self):
        if getattr(self, '_long_press_timer', None) is None:
            from PyQt6.QtCore import QTimer
            self._long_press_timer = QTimer(self)
            self._long_press_timer.setSingleShot(True)
            self._long_press_timer.timeout.connect(self._on_long_press_timeout)
            self._long_press_hit = None
            self._long_press_fired = False

    def _find_clickable(self, scene_pos, max_near_dist=0.0):
        px = scene_pos.x()
        py = scene_pos.y()
        best = None
        best_area = None
        for c in self._clickables:
            if c["rect"].contains(scene_pos):
                area = c["rect"].width() * c["rect"].height()
                if best_area is None or area < best_area:
                    best = c
                    best_area = area
        if best is not None:
            return best
        best_dist = max_near_dist
        near = None
        for c in self._clickables:
            r = c["rect"]
            dx = max(r.left() - px, 0, px - r.right())
            dy = max(r.top() - py, 0, py - r.bottom())
            d = (dx * dx + dy * dy) ** 0.5
            if d < best_dist:
                best_dist = d
                near = c
        return near

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # Ricalcola zoom mode al resize
        try:
            if self.total_pages > 0:
                QTimer.singleShot(
                    50, lambda: self.set_zoom_mode(self.zoom_mode))
        except Exception:
            pass
