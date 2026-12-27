"""Contenitore generico con barra del titolo personalizzata."""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QToolButton


class PanelWrapper(QWidget):
    def __init__(self, title, content_widget):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        header = QWidget()
        header.setStyleSheet("background-color: #1e1e1e; border-bottom: 1px solid #3c3c3c;")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(8, 4, 8, 4)
        
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("color: #999999; font-weight: bold; border: none;")
        
        self.btn_close = QToolButton()
        self.btn_close.setText("✕")
        self.btn_close.setStyleSheet("QToolButton { color: #999999; border: none; background: transparent; font-size: 14px; } QToolButton:hover { color: #ff4444; }")
        self.btn_close.clicked.connect(self.hide)
        
        header_layout.addWidget(lbl_title)
        header_layout.addStretch()
        header_layout.addWidget(self.btn_close)
        
        layout.addWidget(header)
        layout.addWidget(content_widget)

# --- CLASSE: Barra di Ricerca (Ctrl + F) ---
