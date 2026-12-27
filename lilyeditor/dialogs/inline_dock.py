from PyQt6.QtWidgets import (QWidget, QSizePolicy, QVBoxLayout, QHBoxLayout,
                             QPushButton, QLabel, QPlainTextEdit)
from PyQt6.QtGui import QFont
from PyQt6.QtCore import pyqtSignal, Qt, QTimer
from ..editor import LilyPondHighlighter


class InlineNoteDock(QWidget):
    apply_requested = pyqtSignal(str)
    close_requested = pyqtSignal()
    open_master_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(140)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(2, 2, 2, 2)
        layout.setSpacing(2)

        info_layout = QHBoxLayout()
        self.lbl_info = QLabel("Nessuna nota selezionata")
        info_layout.addWidget(self.lbl_info)
        info_layout.addStretch()

        self.btn_open = QPushButton("Apri master completo")
        self.btn_apply = QPushButton("Applica")
        self.btn_close = QPushButton("Chiudi")
        info_layout.addWidget(self.btn_open)
        info_layout.addWidget(self.btn_apply)
        info_layout.addWidget(self.btn_close)
        layout.addLayout(info_layout)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text_edit.setFont(QFont("Monospace", 10))
        self.text_edit.setFixedHeight(50)
        self.text_edit.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        try:
            self._highlighter = LilyPondHighlighter(self.text_edit.document())
        except Exception:
            pass
        layout.addWidget(self.text_edit)

        # Invece di self.setWidget(container) (che e' di QDockWidget),
        # impostiamo il container come layout principale del QWidget.

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(container)

        self.btn_apply.clicked.connect(self._on_apply)
        self.btn_close.clicked.connect(self.close_requested.emit)
        self.btn_open.clicked.connect(self.open_master_requested.emit)

        self._current_file = None
        self._current_line = -1
        self._original_text = ""
        self._suppress_update = False

        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.setInterval(500)
        self._apply_timer.timeout.connect(self._on_apply_timer)
        self.text_edit.textChanged.connect(self._on_text_changed)
        self.hide()

    def set_note(self, file_path, line, col, text):
        self._current_file = file_path
        self._current_line = line
        self._original_text = text
        self._suppress_update = True
        self.lbl_info.setText(f"<b>{file_path.split('/')[-1]}</b> - riga {line + 1}")
        self.text_edit.setPlainText(text)
        cursor = self.text_edit.textCursor()
        cursor.setPosition(min(col, len(text)))
        self.text_edit.setTextCursor(cursor)
        self._suppress_update = False
        self.show()
        self.raise_()
        self.text_edit.setFocus()

    def set_active_text(self, text, line):
        if self.text_edit.hasFocus():
            return
        if text == self.text_edit.toPlainText():
            self._current_line = line
            return
        self._current_line = line
        self._original_text = text
        self._suppress_update = True
        cursor_pos = self.text_edit.textCursor().position()
        self.text_edit.setPlainText(text)
        cursor = self.text_edit.textCursor()
        cursor.setPosition(min(len(text), cursor_pos))
        self.text_edit.setTextCursor(cursor)
        self._suppress_update = False

    def _on_apply(self):
        text = self.text_edit.toPlainText()
        if text != self._original_text:
            self.apply_requested.emit(text)
            self._original_text = text

    def _on_text_changed(self):
        if self._suppress_update:
            return
        self._apply_timer.start()

    def _on_apply_timer(self):
        self._on_apply()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)
