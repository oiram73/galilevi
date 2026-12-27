from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout
from PyQt6.QtCore import pyqtSignal

class FindBar(QWidget):
    # I SEGNALI DEVONO STARE QUI, IN CIMA ALLA CLASSE
    find_requested = pyqtSignal(str, bool)
    replace_requested = pyqtSignal(str, str)
    replace_all_requested = pyqtSignal(str, str)
    close_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FindBar")
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(4, 4, 4, 4)
        main_layout.setSpacing(2)

        # Riga 1: Trova
        find_layout = QHBoxLayout()
        self.find_input = QLineEdit()
        self.find_input.setPlaceholderText("Trova...")
        self.find_input.returnPressed.connect(lambda: self._on_find(False))
        self.btn_prev = QPushButton("▲")
        self.btn_prev.setToolTip("Trova precedente")
        self.btn_prev.clicked.connect(lambda: self._on_find(True))
        self.btn_next = QPushButton("▼")
        self.btn_next.setToolTip("Trova successivo")
        self.btn_next.clicked.connect(lambda: self._on_find(False))
        self.search_input = self.find_input  # alias per retrocompatibilità
        find_layout.addWidget(self.find_input)
        find_layout.addWidget(self.btn_prev)
        find_layout.addWidget(self.btn_next)

        # Riga 2: Sostituisci
        replace_layout = QHBoxLayout()
        self.replace_input = QLineEdit()
        self.replace_input.setPlaceholderText("Sostituisci con...")
        self.replace_input.returnPressed.connect(self._on_replace)
        self.btn_replace = QPushButton("Sostituisci")
        self.btn_replace.clicked.connect(self._on_replace)
        self.btn_replace_all = QPushButton("Sostituisci tutto")
        self.btn_replace_all.clicked.connect(self._on_replace_all)
        replace_layout.addWidget(self.replace_input)
        replace_layout.addWidget(self.btn_replace)
        replace_layout.addWidget(self.btn_replace_all)

        # Chiudi
        self.btn_close = QPushButton("✕")
        self.btn_close.setToolTip("Chiudi")
        self.btn_close.clicked.connect(self.close_requested.emit)

        top_layout = QHBoxLayout()
        top_layout.addLayout(find_layout)
        top_layout.addWidget(self.btn_close)

        main_layout.addLayout(top_layout)
        main_layout.addLayout(replace_layout)

    def _on_find(self, backward=False):
        if self.find_input.text():
            self.find_requested.emit(self.find_input.text(), backward)

    def _on_replace(self):
        if self.find_input.text():
            self.replace_requested.emit(self.find_input.text(), self.replace_input.text())

    def _on_replace_all(self):
        if self.find_input.text():
            self.replace_all_requested.emit(self.find_input.text(), self.replace_input.text())

    # Metodi di retrocompatibilità per il menu
    def find_next(self):
        self._on_find(False)

    def find_prev(self):
        self._on_find(True)

    def keyPressEvent(self, event):
        from PyQt6.QtCore import Qt
        if event.key() == Qt.Key.Key_Escape:
            self.close_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def focus_find(self):
        self.find_input.setFocus()
        self.find_input.selectAll()
