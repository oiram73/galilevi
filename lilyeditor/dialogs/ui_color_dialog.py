"""Dialog per la personalizzazione dei colori dell'interfaccia (UI)."""
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGroupBox, QGridLayout,
    QPushButton, QLabel, QColorDialog, QDialogButtonBox, QScrollArea, QWidget
)
from PyQt6.QtGui import QColor


# Etichette leggibili per le chiavi del dizionario "ui"
UI_LABELS = {
    "window_bg": ("Sfondo finestra", "Generale"),
    "window_fg": ("Testo finestra", "Generale"),
    "menu_bg": ("Sfondo menu", "Menu"),
    "menu_fg": ("Testo menu", "Menu"),
    "menu_hl_bg": ("Menu (hover)", "Menu"),
    "toolbar_bg": ("Sfondo toolbar", "Toolbar"),
    "toolbar_btn_bg": ("Pulsante", "Toolbar"),
    "toolbar_btn_fg": ("Icona/Testo", "Toolbar"),
    "toolbar_btn_hover_bg": ("Pulsante (hover)", "Toolbar"),
    "dock_title_bg": ("Titolo dock", "Dock e Tab"),
    "dock_title_fg": ("Testo dock", "Dock e Tab"),
    "tab_bg": ("Tab inattivo", "Dock e Tab"),
    "tab_fg": ("Testo tab", "Dock e Tab"),
    "tab_sel_bg": ("Tab attivo", "Dock e Tab"),
    "tab_sel_fg": ("Testo tab attivo", "Dock e Tab"),
    "button_bg": ("Sfondo pulsante", "Pulsanti"),
    "button_fg": ("Testo pulsante", "Pulsanti"),
    "button_hover_bg": ("Pulsante (hover)", "Pulsanti"),
    "button_pressed_bg": ("Pulsante (premuto)", "Pulsanti"),
    "log_bg": ("Sfondo log", "Log e Console"),
    "log_fg": ("Testo log", "Log e Console"),
    "scrollbar_bg": ("Sfondo scrollbar", "Scrollbar"),
    "scrollbar_handle": ("Maniglia scrollbar", "Scrollbar"),
    "accent": ("Accento (toggle, slider)", "Accento"),
    "slider_groove": ("Binario slider", "Slider"),
    "slider_handle": ("Maniglia slider", "Slider"),
    "slider_handle_border": ("Bordo maniglia slider", "Slider"),
}


class UIColorDialog(QDialog):
    """Dialog per modificare i colori dell'interfaccia."""

    def __init__(self, parent, current_colors, base_colors):
        super().__init__(parent)
        self.setWindowTitle("Personalizza colori interfaccia")
        self.resize(600, 700)
        self.colors = dict(current_colors)
        self.base_colors = dict(base_colors)
        self.buttons = {}

        main_layout = QVBoxLayout(self)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)

        # Raggruppa per categoria
        categories = {}
        for key, (label, cat) in UI_LABELS.items():
            if cat not in categories:
                categories[cat] = []
            categories[cat].append((key, label))

        for cat, items in categories.items():
            group = QGroupBox(cat)
            grid = QGridLayout(group)
            for i, (key, label) in enumerate(items):
                lbl = QLabel(label + ":")
                btn = QPushButton()
                btn.setFixedWidth(100)
                current = self.colors.get(key, "#000000")
                btn.setStyleSheet(
                    f"background-color: {current}; "
                    f"border: 1px solid #888; border-radius: 3px;"
                )
                btn.clicked.connect(
                    lambda checked=False, k=key, b=btn: self._pick_color(k, b)
                )
                self.buttons[key] = btn
                grid.addWidget(lbl, i, 0)
                grid.addWidget(btn, i, 1)
            layout.addWidget(group)

        layout.addStretch()
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

        # Pulsanti
        btn_row = QHBoxLayout()
        btn_reset = QPushButton("Ripristina dal tema")
        btn_reset.clicked.connect(self._reset_to_base)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch()

        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        btn_row.addWidget(btns)
        main_layout.addLayout(btn_row)

    def _pick_color(self, key, button):
        current = self.colors.get(key, "#000000")
        color = QColorDialog.getColor(QColor(current), self, "Scegli colore")
        if color.isValid():
            self.colors[key] = color.name()
            button.setStyleSheet(
                f"background-color: {color.name()}; "
                f"border: 1px solid #888; border-radius: 3px;"
            )

    def _reset_to_base(self):
        self.colors = dict(self.base_colors)
        for key, btn in self.buttons.items():
            c = self.colors.get(key, "#000000")
            btn.setStyleSheet(
                f"background-color: {c}; "
                f"border: 1px solid #888; border-radius: 3px;"
            )

    def get_colors(self):
        return dict(self.colors)
