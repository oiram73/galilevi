from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QPlainTextEdit)
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtCore import pyqtSignal, Qt
from ..editor import LilyPondHighlighter

class InlineEditorDialog(QDialog):
    text_applied = pyqtSignal(str)
    open_master_requested = pyqtSignal()

    def __init__(self, file_path, line, col, text_line, parent=None):
        super().__init__(parent)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setWindowTitle("Modifica sul posto")
        self.resize(800, 150)
        layout = QVBoxLayout(self)

        short_name = file_path.split('/')[-1]
        lbl_info = QLabel(f"<b>{short_name}</b> - riga {line + 1}")
        layout.addWidget(lbl_info)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setPlainText(text_line)
        self.text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        try:
            self.text_edit.setFont(QFont("Monospace", 11))
            self._highlighter = LilyPondHighlighter(self.text_edit.document())
        except Exception:
            pass
        layout.addWidget(self.text_edit)

        btn_layout = QHBoxLayout()
        self.btn_open = QPushButton("Apri master completo")
        self.btn_save = QPushButton("Applica")
        self.btn_close = QPushButton("Chiudi")
        btn_layout.addWidget(self.btn_open)
        btn_layout.addStretch()
        btn_layout.addWidget(self.btn_save)
        btn_layout.addWidget(self.btn_close)
        layout.addLayout(btn_layout)

        self.btn_save.clicked.connect(self._on_apply)
        self.btn_close.clicked.connect(self.close)
        self.btn_open.clicked.connect(self._on_open_master)

        cursor = self.text_edit.textCursor()
        cursor.setPosition(col if col <= len(text_line) else 0)
        self.text_edit.setTextCursor(cursor)
        self.text_edit.setFocus()

    def _on_apply(self):
        self.text_applied.emit(self.text_edit.toPlainText())

    def _on_open_master(self):
        self.open_master_requested.emit()
        self.close()

    def get_text(self):
        return self.text_edit.toPlainText()
