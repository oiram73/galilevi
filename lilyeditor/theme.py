"""
Temi e colori per GalileVi.

Ogni tema ha DUE sezioni:
  - "editor": colori per l'editor GNU LilyPond (syntax highlighting)
  - "ui":     colori per l'interfaccia (menu, toolbar, dock, dialog)
"""

import json
from pathlib import Path

THEMES = {
    "Scuro": {
        "editor": {
            "bg":       "#282828",
            "fg":       "#d8d8d8",
            "sel_bg":   "#264f78",
            "sel_fg":   "#ffffff",
            "cmd":      "#569cd6",
            "str":      "#ce9178",
            "comment":  "#6a9955",
            "note":     "#4ec9b0",
        },
        "ui": {
            "window_bg":                  "#2b2b2b",
            "window_fg":                  "#e6e6e6",
            "menu_bg":                    "#323232",
            "menu_fg":                    "#e6e6e6",
            "menu_hl_bg":                 "#4a4a4a",
            "menu_border":                "#1e1e1e",
            "toolbar_bg":                 "#323232",
            "toolbar_btn_bg":             "#404040",
            "toolbar_btn_fg":             "#ffffff",
            "toolbar_btn_border":         "#5f5f5f",
            "toolbar_btn_hover_bg":       "#4a4a4a",
            "toolbar_btn_hover_border":   "#707070",
            "toolbar_btn_pressed_bg":     "#303030",
            "dock_title_bg":              "#2b2b2b",
            "dock_title_fg":              "#cccccc",
            "separator_bg":               "#2b2b2b",
            "separator_hover":            "#4a90d9",
            "button_bg":                  "#4a4a4a",
            "button_fg":                  "#ffffff",
            "button_border":              "#5f5f5f",
            "button_hover_bg":            "#585858",
            "button_pressed_bg":          "#303030",
            "button_disabled_bg":         "#3a3a3a",
            "button_disabled_fg":         "#7a7a7a",
            "slider_groove":              "#303030",
            "slider_handle":              "#ff7800",
            "slider_handle_border":       "#cc6000",
            "scrollbar_bg":               "#2b2b2b",
            "scrollbar_handle":           "#555555",
            "scrollbar_handle_hover":     "#808080",
            "tab_bg":                     "#2b2b2b",
            "tab_fg":                     "#cccccc",
            "tab_sel_bg":                 "#383838",
            "tab_sel_fg":                 "#ffffff",
            "log_bg":                     "#2a2a2a",
            "log_fg":                     "#a8d1ff",
            "log_bar_bg":                 "#424242",
            "quick_btn_bg":               "#4a4a4a",
            "quick_btn_fg":               "#d3d3d3",
            "quick_btn_border":           "#5f5f5f",
            "quick_btn_hover_bg":         "#585858",
            "quick_btn_hover_border":     "#909090",
            "quick_btn_pressed_bg":       "#ff7800",
            "quick_btn_pressed_fg":       "#ffffff",
            "quick_scroll_bg":            "#3a3a3a",
            "accent":                     "#ff7800",
        },
    },

    "Chiaro": {
        "editor": {
            "bg":       "#ffffff",
            "fg":       "#1f1f1f",
            "sel_bg":   "#add6ff",
            "sel_fg":   "#000000",
            "cmd":      "#0000ff",
            "str":      "#a31515",
            "comment":  "#008000",
            "note":     "#267f99",
        },
        "ui": {
            "window_bg":                  "#f0f0f0",
            "window_fg":                  "#1f1f1f",
            "menu_bg":                    "#e8e8e8",
            "menu_fg":                    "#1f1f1f",
            "menu_hl_bg":                 "#d0d0d0",
            "menu_border":                "#c8c8c8",
            "toolbar_bg":                 "#e8e8e8",
            "toolbar_btn_bg":             "#e0e0e0",
            "toolbar_btn_fg":             "#1f1f1f",
            "toolbar_btn_border":         "#b0b0b0",
            "toolbar_btn_hover_bg":       "#d0d0d0",
            "toolbar_btn_hover_border":   "#909090",
            "toolbar_btn_pressed_bg":     "#c0c0c0",
            "dock_title_bg":              "#e0e0e0",
            "dock_title_fg":              "#555555",
            "separator_bg":               "#e0e0e0",
            "separator_hover":            "#4a90d9",
            "button_bg":                  "#e0e0e0",
            "button_fg":                  "#1f1f1f",
            "button_border":              "#b0b0b0",
            "button_hover_bg":            "#d0d0d0",
            "button_pressed_bg":          "#c0c0c0",
            "button_disabled_bg":         "#f0f0f0",
            "button_disabled_fg":         "#a0a0a0",
            "slider_groove":              "#cccccc",
            "slider_handle":              "#ff7800",
            "slider_handle_border":       "#cc6000",
            "scrollbar_bg":               "#f0f0f0",
            "scrollbar_handle":           "#b0b0b0",
            "scrollbar_handle_hover":     "#909090",
            "tab_bg":                     "#e0e0e0",
            "tab_fg":                     "#555555",
            "tab_sel_bg":                 "#f0f0f0",
            "tab_sel_fg":                 "#1f1f1f",
            "log_bg":                     "#fafafa",
            "log_fg":                     "#0055aa",
            "log_bar_bg":                 "#e8e8e8",
            "quick_btn_bg":               "#e0e0e0",
            "quick_btn_fg":               "#1f1f1f",
            "quick_btn_border":           "#b0b0b0",
            "quick_btn_hover_bg":         "#d0d0d0",
            "quick_btn_hover_border":     "#909090",
            "quick_btn_pressed_bg":       "#ff7800",
            "quick_btn_pressed_fg":       "#ffffff",
            "quick_scroll_bg":            "#f0f0f0",
            "accent":                     "#ff7800",
        },
    },

    "Monokai": {
        "editor": {
            "bg":       "#272822",
            "fg":       "#f8f8f2",
            "sel_bg":   "#49483e",
            "sel_fg":   "#ffffff",
            "cmd":      "#f92672",
            "str":      "#e6db74",
            "comment":  "#75715e",
            "note":     "#a6e22e",
        },
        "ui": {
            "window_bg":                  "#272822",
            "window_fg":                  "#f8f8f2",
            "menu_bg":                    "#1e1f1c",
            "menu_fg":                    "#f8f8f2",
            "menu_hl_bg":                 "#49483e",
            "menu_border":                "#151612",
            "toolbar_bg":                 "#1e1f1c",
            "toolbar_btn_bg":             "#3e3d32",
            "toolbar_btn_fg":             "#f8f8f2",
            "toolbar_btn_border":         "#4e4d42",
            "toolbar_btn_hover_bg":       "#4e4d42",
            "toolbar_btn_hover_border":   "#6e6d62",
            "toolbar_btn_pressed_bg":     "#151612",
            "dock_title_bg":              "#1e1f1c",
            "dock_title_fg":              "#a6a69e",
            "separator_bg":               "#272822",
            "separator_hover":            "#fd971f",
            "button_bg":                  "#3e3d32",
            "button_fg":                  "#f8f8f2",
            "button_border":              "#4e4d42",
            "button_hover_bg":            "#4e4d42",
            "button_pressed_bg":          "#151612",
            "button_disabled_bg":         "#272822",
            "button_disabled_fg":         "#75715e",
            "slider_groove":              "#1e1f1c",
            "slider_handle":              "#fd971f",
            "slider_handle_border":       "#cc7a19",
            "scrollbar_bg":               "#272822",
            "scrollbar_handle":           "#49483e",
            "scrollbar_handle_hover":     "#6e6d62",
            "tab_bg":                     "#1e1f1c",
            "tab_fg":                     "#a6a69e",
            "tab_sel_bg":                 "#272822",
            "tab_sel_fg":                 "#f8f8f2",
            "log_bg":                     "#1e1f1c",
            "log_fg":                     "#a6e22e",
            "log_bar_bg":                 "#1e1f1c",
            "quick_btn_bg":               "#3e3d32",
            "quick_btn_fg":               "#f8f8f2",
            "quick_btn_border":           "#4e4d42",
            "quick_btn_hover_bg":         "#4e4d42",
            "quick_btn_hover_border":     "#6e6d62",
            "quick_btn_pressed_bg":       "#fd971f",
            "quick_btn_pressed_fg":       "#272822",
            "quick_scroll_bg":            "#272822",
            "accent":                     "#fd971f",
        },
    },

    "Solarized": {
        "editor": {
            "bg":       "#002b36",
            "fg":       "#839496",
            "sel_bg":   "#073642",
            "sel_fg":   "#93a1a1",
            "cmd":      "#268bd2",
            "str":      "#2aa198",
            "comment":  "#586e75",
            "note":     "#859900",
        },
        "ui": {
            "window_bg":                  "#002b36",
            "window_fg":                  "#839496",
            "menu_bg":                    "#073642",
            "menu_fg":                    "#93a1a1",
            "menu_hl_bg":                 "#0d4d5c",
            "menu_border":                "#001f27",
            "toolbar_bg":                 "#073642",
            "toolbar_btn_bg":             "#0d4d5c",
            "toolbar_btn_fg":             "#eee8d5",
            "toolbar_btn_border":         "#586e75",
            "toolbar_btn_hover_bg":       "#1a5f70",
            "toolbar_btn_hover_border":   "#93a1a1",
            "toolbar_btn_pressed_bg":     "#001f27",
            "dock_title_bg":              "#073642",
            "dock_title_fg":              "#839496",
            "separator_bg":               "#002b36",
            "separator_hover":            "#268bd2",
            "button_bg":                  "#073642",
            "button_fg":                  "#93a1a1",
            "button_border":              "#586e75",
            "button_hover_bg":            "#0d4d5c",
            "button_pressed_bg":          "#001f27",
            "button_disabled_bg":         "#002b36",
            "button_disabled_fg":         "#586e75",
            "slider_groove":              "#073642",
            "slider_handle":              "#268bd2",
            "slider_handle_border":       "#1a6fa8",
            "scrollbar_bg":               "#002b36",
            "scrollbar_handle":           "#073642",
            "scrollbar_handle_hover":     "#586e75",
            "tab_bg":                     "#073642",
            "tab_fg":                     "#839496",
            "tab_sel_bg":                 "#002b36",
            "tab_sel_fg":                 "#93a1a1",
            "log_bg":                     "#001f27",
            "log_fg":                     "#2aa198",
            "log_bar_bg":                 "#073642",
            "quick_btn_bg":               "#073642",
            "quick_btn_fg":               "#93a1a1",
            "quick_btn_border":           "#586e75",
            "quick_btn_hover_bg":         "#0d4d5c",
            "quick_btn_hover_border":     "#93a1a1",
            "quick_btn_pressed_bg":       "#268bd2",
            "quick_btn_pressed_fg":       "#002b36",
            "quick_scroll_bg":            "#002b36",
            "accent":                     "#268bd2",
        },
    },
    "Frescobaldi": {
        "editor": {
            "bg":       "#ffffff",
            "fg":       "#202020",
            "sel_bg":   "#b5d5ff",
            "sel_fg":   "#000000",
            "cmd":      "#000080",
            "str":      "#a52a2a",
            "comment":  "#808080",
            "note":     "#006400",
        },
        "ui": {
            "window_bg":                  "#f2f2f2",
            "window_fg":                  "#202020",
            "menu_bg":                    "#f2f2f2",
            "menu_fg":                    "#202020",
            "menu_hl_bg":                 "#d0d8e0",
            "menu_border":                "#c0c0c0",
            "toolbar_bg":                 "#f2f2f2",
            "toolbar_btn_bg":             "#e8e8e8",
            "toolbar_btn_fg":             "#202020",
            "toolbar_btn_border":         "#c0c0c0",
            "toolbar_btn_hover_bg":       "#d0d8e0",
            "toolbar_btn_hover_border":   "#a0a8b0",
            "toolbar_btn_pressed_bg":     "#b0b8c0",
            "dock_title_bg":              "#e0e0e0",
            "dock_title_fg":              "#404040",
            "separator_bg":               "#f2f2f2",
            "separator_hover":            "#3daee9",
            "button_bg":                  "#e8e8e8",
            "button_fg":                  "#202020",
            "button_border":              "#c0c0c0",
            "button_hover_bg":            "#d0d8e0",
            "button_pressed_bg":          "#b0b8c0",
            "button_disabled_bg":         "#f2f2f2",
            "button_disabled_fg":         "#a0a0a0",
            "slider_groove":              "#d0d0d0",
            "slider_handle":              "#3daee9",
            "slider_handle_border":       "#2980b9",
            "scrollbar_bg":               "#f2f2f2",
            "scrollbar_handle":           "#c0c0c0",
            "scrollbar_handle_hover":     "#a0a0a0",
            "tab_bg":                     "#e8e8e8",
            "tab_fg":                     "#404040",
            "tab_sel_bg":                 "#ffffff",
            "tab_sel_fg":                 "#202020",
            "log_bg":                     "#ffffff",
            "log_fg":                     "#202020",
            "log_bar_bg":                 "#e8e8e8",
            "quick_btn_bg":               "#e8e8e8",
            "quick_btn_fg":               "#202020",
            "quick_btn_border":           "#c0c0c0",
            "quick_btn_hover_bg":         "#d0d8e0",
            "quick_btn_hover_border":     "#a0a8b0",
            "quick_btn_pressed_bg":       "#3daee9",
            "quick_btn_pressed_fg":       "#ffffff",
            "quick_scroll_bg":            "#f2f2f2",
            "accent":                     "#3daee9",
        },
    },
}


def _user_themes_dir():
    """Ritorna la cartella utente dei temi, creandola se serve."""
    d = Path.home() / ".config" / "LilyEditor" / "themes"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_user_themes():
    """Ritorna i nomi dei temi utente (file .json)."""
    d = _user_themes_dir()
    return sorted(p.stem for p in d.glob("*.json"))


def load_user_theme(name):
    """Carica un tema utente da file. Ritorna None se non esiste."""
    d = _user_themes_dir()
    p = d / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_user_theme(name, theme_dict):
    """Salva un tema utente su file. Ritorna True se ok."""
    safe = "".join(c for c in name if c.isalnum() or c in " _-").strip()
    if not safe:
        return False
    d = _user_themes_dir()
    p = d / f"{safe}.json"
    try:
        p.write_text(json.dumps(theme_dict, indent=2, ensure_ascii=False),
                     encoding="utf-8")
        return True
    except Exception:
        return False


def delete_user_theme(name):
    """Elimina un tema utente. Ritorna True se ok."""
    d = _user_themes_dir()
    p = d / f"{name}.json"
    if not p.exists():
        return False
    try:
        p.unlink()
        return True
    except Exception:
        return False


def list_themes():
    """Temi di default + temi utente, in ordine alfabetico."""
    return sorted(set(THEMES.keys()) | set(list_user_themes()))


def get_theme(name):
    """Colori editor: prima cerca nei temi utente, poi nei default."""
    user = load_user_theme(name)
    if user and "editor" in user:
        return dict(user["editor"])
    return dict(THEMES.get(name, THEMES["Scuro"])["editor"])


def get_editor_theme(name):
    """Alias esplicito per i colori editor."""
    return get_theme(name)


def get_ui_theme(name):
    """Colori UI: prima utente, poi default."""
    user = load_user_theme(name)
    if user and "ui" in user:
        return dict(user["ui"])
    return dict(THEMES.get(name, THEMES["Scuro"])["ui"])


def build_global_stylesheet(ui, gui_size=11, editor_size=12,
                             editor_font="monospace"):
    """Costruisce il QSS globale dell'applicazione dal dict `ui`."""
    return f"""
    QMainWindow, QDialog, QWidget {{
        background-color: {ui['window_bg']};
        color: {ui['window_fg']};
    }}
    QPlainTextEdit {{
        border: none;
        padding: 0px;
    }}
    QMenuBar, QMenu {{
        background-color: {ui['menu_bg']};
        color: {ui['menu_fg']};
        border-bottom: 1px solid {ui['menu_border']};
    }}
    QMenuBar {{
        background-color: {ui['menu_bg']};
        color: {ui['menu_fg']};
    }}
    QMenuBar::item {{
        background: transparent;
        color: {ui['menu_fg']};
        padding: 4px 10px;
    }}
    QMenuBar::item:selected, QMenuBar::item:hover {{
        background-color: {ui['menu_hl_bg']};
        color: {ui['menu_fg']};
    }}
    QMenu {{
        background-color: {ui['menu_bg']};
        color: {ui['menu_fg']};
        border: 1px solid {ui['menu_border']};
    }}
    QMenu::item {{
        background: transparent;
        color: {ui['menu_fg']};
        padding: 4px 20px;
    }}
    QMenu::item:selected, QMenu::item:hover {{
        background-color: {ui['menu_hl_bg']};
        color: {ui['menu_fg']};
    }}
    QMenu::separator {{
        height: 1px;
        background: {ui['menu_border']};
        margin: 4px 0px;
    }}
    QToolBar {{
        background-color: {ui['toolbar_bg']};
        border: none;
        spacing: 4px;
        padding: 4px;
    }}
    QToolBar QToolButton {{
        background-color: {ui['toolbar_btn_bg']};
        color: {ui['toolbar_btn_fg']};
        border: 1px solid {ui['toolbar_btn_border']};
        border-radius: 4px;
        font-size: 18px;
        width: 32px;
        height: 32px;
        padding: 0px;
    }}
    QToolBar QToolButton:hover {{
        background-color: {ui['toolbar_btn_hover_bg']};
        border: 1px solid {ui['toolbar_btn_hover_border']};
    }}
    QToolBar QToolButton:pressed {{
        background-color: {ui['toolbar_btn_pressed_bg']};
    }}
    QToolBar QToolButton::menu-indicator {{
        subcontrol-origin: padding;
        subcontrol-position: bottom right;
        bottom: 2px;
        right: 2px;
        width: 8px;
        height: 8px;
    }}
    QDockWidget::title {{
        background: {ui['dock_title_bg']};
        padding: 6px;
        font-weight: bold;
        color: {ui['dock_title_fg']};
    }}
    QMainWindow::separator {{
        background: {ui['separator_bg']};
        width: 4px;
        height: 4px;
        border: none;
        margin: 0px;
        padding: 0px;
    }}
    QMainWindow::separator:hover {{
        background: {ui['separator_hover']};
    }}
    QPushButton {{
        background-color: {ui['button_bg']};
        border: 1px solid {ui['button_border']};
        border-radius: 4px;
        padding: 5px 15px;
        color: {ui['button_fg']};
    }}
    QPushButton:hover {{ background-color: {ui['button_hover_bg']}; }}
    QPushButton:pressed {{ background-color: {ui['button_pressed_bg']}; }}
    QPushButton:disabled {{
        background-color: {ui['button_disabled_bg']};
        color: {ui['button_disabled_fg']};
        border: 1px solid {ui['button_disabled_bg']};
    }}
    QSlider::groove:horizontal {{
        border: 1px solid {ui['slider_groove']};
        height: 6px;
        background: {ui['slider_groove']};
        margin: 2px 0;
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {ui['slider_handle']};
        border: 1px solid {ui['slider_handle_border']};
        width: 14px;
        margin: -4px 0;
        border-radius: 7px;
    }}
    QScrollBar:vertical {{
        border: none;
        background-color: {ui['scrollbar_bg']};
        width: 14px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {ui['scrollbar_handle']};
        min-height: 20px;
        border-radius: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: {ui['scrollbar_handle_hover']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
        background: none;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: none;
    }}
    QScrollBar:horizontal {{
        border: none;
        background-color: {ui['scrollbar_bg']};
        height: 14px;
        margin: 0px;
    }}
    QScrollBar::handle:horizontal {{
        background-color: {ui['scrollbar_handle']};
        min-width: 20px;
        border-radius: 7px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background-color: {ui['scrollbar_handle_hover']};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
        background: none;
    }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: none;
    }}
    QAbstractScrollArea::corner {{
        background-color: {ui['scrollbar_bg']};
        border: none;
    }}
    QToolTip {{
        background-color: {ui['menu_bg']};
        color: {ui['menu_fg']};
        border: 1px solid {ui['menu_border']};
        padding: 3px;
    }}
    /* INPUT / COMBOBOX / SPINBOX */
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox, QTextEdit {{
        background-color: {ui['button_bg']};
        color: {ui['button_fg']};
        border: 1px solid {ui['button_border']};
        border-radius: 3px;
        padding: 3px 6px;
        min-height: 18px;
        selection-background-color: {ui['menu_hl_bg']};
    }}
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
        border: 1px solid {ui['toolbar_btn_hover_border']};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 18px;
        background: {ui['button_bg']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {ui['menu_bg']};
        color: {ui['menu_fg']};
        selection-background-color: {ui['menu_hl_bg']};
        border: 1px solid {ui['menu_border']};
        outline: none;
    }}

    /* CHECKBOX */
    QCheckBox {{
        color: {ui['window_fg']};
        spacing: 6px;
    }}
    QCheckBox::indicator {{
        width: 14px; height: 14px;
        border: 1px solid {ui['button_border']};
        border-radius: 2px;
        background-color: {ui['button_bg']};
    }}
    QCheckBox::indicator:hover {{
        border: 1px solid {ui['toolbar_btn_hover_border']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {ui['accent']};
        border: 1px solid {ui['accent']};
    }}

    /* GROUPBOX */
    QGroupBox {{
        border: 1px solid {ui['button_border']};
        border-radius: 4px;
        padding-top: 14px;
        color: {ui['window_fg']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 8px;
        padding: 0 4px;
        color: {ui['window_fg']};
    }}

    /* TOOLBAR WIDGETS */
    QToolBar QLabel {{
        background: transparent;
        color: {ui['window_fg']};
        padding: 0 4px;
    }}
    QStatusBar {{
        background-color: {ui['toolbar_bg']};
        color: {ui['window_fg']};
        border-top: 1px solid {ui['menu_border']};
    }}
    QStatusBar::item {{
        border: none;
    }}

    /* PROGRESS BAR */
    QProgressBar {{
        border: 1px solid {ui['button_border']};
        border-radius: 3px;
        text-align: center;
        color: {ui['button_fg']};
        background-color: {ui['button_bg']};
        height: 12px;
    }}
    QProgressBar::chunk {{
        background-color: {ui['accent']};
        border-radius: 2px;
    }}
    """


def build_tabs_stylesheet(ui):
    """QSS per QTabWidget/QTabBar."""
    return f"""
    QTabWidget::pane {{
        border: none;
        background: {ui['tab_sel_bg']};
    }}
    QTabBar::tab {{
        background: {ui['tab_bg']};
        color: {ui['tab_fg']};
        padding: 8px 15px;
        border: 1px solid {ui['menu_border']};
        border-bottom: none;
    }}
    QTabBar::tab:selected {{
        background: {ui['tab_sel_bg']};
        color: {ui['tab_sel_fg']};
        font-weight: bold;
    }}
    QTabBar::tab:hover:!selected {{
        background: {ui['menu_hl_bg']};
    }}
    """


def build_quickdock_button_stylesheet(ui):
    """QSS per i pulsanti del QuickDock."""
    return f"""
    QToolButton {{
        background-color: {ui['quick_btn_bg']};
        border: 1px solid {ui['quick_btn_border']};
        border-radius: 2px;
        color: {ui['quick_btn_fg']};
        font-weight: bold;
        font-size: 11px;
        padding: 0px;
    }}
    QToolButton:hover {{
        background-color: {ui['quick_btn_hover_bg']};
        border: 1px solid {ui['quick_btn_hover_border']};
    }}
    QToolButton:pressed {{
        background-color: {ui['quick_btn_pressed_bg']};
        color: {ui['quick_btn_pressed_fg']};
    }}
    """

def build_collapsible_header_stylesheet(ui):
    """QSS per l'header delle CollapsibleSection."""
    return f"""
    QToolButton {{
        background-color: {ui['menu_bg']};
        border: none;
        border-bottom: 1px solid {ui['menu_border']};
        color: {ui['window_fg']};
        font-weight: bold;
        font-size: 11px;
        text-align: left;
        padding: 4px 6px;
    }}
    QToolButton:hover {{
        background-color: {ui['menu_hl_bg']};
    }}
    """


def build_collapsible_content_stylesheet(ui):
    """QSS per il content delle CollapsibleSection."""
    return f"background-color: {ui['window_bg']};"

