"""Console dei messaggi GNU LilyPond con evidenziazione degli errori cliccabili."""
import re

from PyQt6.QtGui import QSyntaxHighlighter, QTextCharFormat, QColor, QTextCursor
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QPlainTextEdit


class LogHighlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.link_format = QTextCharFormat()
        self.link_format.setForeground(QColor("#4da6ff"))
        self.link_format.setFontUnderline(True)

    def highlightBlock(self, text):
        if re.search(r':\d+:\d+:', text) or re.search(r':\d+:\s', text):
            self.setFormat(0, len(text), self.link_format)

# --- CLASSE: Terminale con hover del mouse ---
class LogConsole(QPlainTextEdit):
    # (file_path, line, col)  - file_path puo' essere "" se non trovato
    error_clicked = pyqtSignal(str, int, int, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True) 
        self.highlighter = LogHighlighter(self.document())

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        cursor = self.cursorForPosition(event.pos())
        cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
        text = cursor.selectedText()
        if re.search(r':\d+:\d+:', text) or re.search(r':\d+:\s', text):
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor) 

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        cursor = self.cursorForPosition(event.pos())
        # BlockUnderCursor: riga LOGICA intera (non riga visiva),
        # cosi' il word wrap non taglia il path iniziale.
        cursor.select(QTextCursor.SelectionType.BlockUnderCursor)
        text = cursor.selectedText()

        # Formato GNU LilyPond tipico:
        #   /path/to/file.ly:LINE:COL: errore: ...
        #   /path/to/file.ly:LINE: errore: ...
        # Proviamo a estrarre il path (assoluto o relativo).
        m = re.search(
            r'(.+?\.ly):(\d+)(?::(\d+))?:', text)
        if m:
            path = m.group(1).replace('\u2029', '').replace('\u2028', '').strip()
            line = int(m.group(2)) - 1
            col = (int(m.group(3)) - 1) if m.group(3) else 0
            # Estrae il token dell'errore (es. «\dm») se presente
            m_tok = re.search(r'«([^»]+)»', text)
            token = m_tok.group(1) if m_tok else ''
            self.error_clicked.emit(path, line, col, token)
            return
        # Fallback: solo ":LINE:COL:" senza path (raro)
        m2 = re.search(r':(\d+):(\d+):', text)
        if m2:
            line = int(m2.group(1)) - 1
            col = int(m2.group(2)) - 1
            self.error_clicked.emit("", line, col)
            return
        m3 = re.search(r':(\d+):\s', text)
        if m3:
            line = int(m3.group(1)) - 1
            self.error_clicked.emit("", line, 0)

# --- CLASSE: Barra del titolo personalizzata per i pannelli ---
