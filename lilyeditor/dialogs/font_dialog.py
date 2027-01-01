"""Dialogo per applicare font personalizzati al markup GNU LilyPond."""

import re

from PyQt6.QtGui import QFont, QFontDatabase, QTextCursor
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel,
    QFontComboBox, QComboBox, QSpinBox, QDialogButtonBox, QLineEdit,
)
from PyQt6.QtCore import Qt


def run_font_dialog(ed, parent, status_bar):
    """Versione estratta di insert_font_markup.

    Parametri:
        ed: l'editor GNU LilyPond corrente (con .textCursor() e .insertText())
        parent: QWidget padre per il dialogo modale
        status_bar: barra di stato per i messaggi di feedback
    """

    cursor = ed.textCursor()
    cursor_line = QTextCursor(cursor)
    cursor_line.movePosition(QTextCursor.MoveOperation.StartOfLine)
    cursor_line.movePosition(QTextCursor.MoveOperation.EndOfLine, QTextCursor.MoveMode.KeepAnchor)
        
    line_text = cursor_line.selectedText().replace('\u2029', '')
        
    # Default: leggi l'ultimo font usato da QSettings (se esiste).
    # Se l'utente ha gia' applicato un font in precedenza, il dialog
    # parte da quello invece del generico "Noto Sans 12" di sistema.
    from PyQt6.QtCore import QSettings
    _settings = QSettings("LilyEditor", "LilyPondEditor")

    current_font = QFont()
    _last_family = _settings.value("last_font_family", "", type=str)
    _last_style = _settings.value("last_font_style", "", type=str)
    _last_size = _settings.value("last_font_size", 12, type=int)

    if _last_family:
        current_font = QFontDatabase.font(_last_family, _last_style, _last_size)
        if current_font.family() != _last_family:
            # Fallback: crea QFont manualmente
            current_font = QFont(_last_family, _last_size)
            if _last_style and "bold" in _last_style.lower():
                current_font.setBold(True)
            if _last_style and "italic" in _last_style.lower():
                current_font.setItalic(True)
    else:
        current_font.setPointSize(_last_size)
        
    # Helper per analizzare le stringhe dei font
    def parse_font_string(raw_font_str):
        is_bold = False
        is_italic = False
        clean_family = raw_font_str
            
        for style_word in ["italic", "oblique", "bold", "regular", "normal"]:
            if re.search(fr'(?i)\b{style_word}\b', clean_family):
                if style_word in ["italic", "oblique"]: is_italic = True
                if style_word == "bold": is_bold = True
                clean_family = re.sub(fr'(?i)\b{style_word}\b', '', clean_family)
            
        clean_family = " ".join(clean_family.split()) 
        current_font.setFamily(clean_family)
        current_font.setBold(is_bold)
        current_font.setItalic(is_italic)
            
        if is_bold and is_italic:
            current_font.setStyleName("Bold Italic")
        elif is_bold:
            current_font.setStyleName("Bold")
        elif is_italic:
            current_font.setStyleName("Italic")
                
    current_text = ""
    is_assignment = False
    inline_start = -1
    inline_end = -1
    match_font = None
    match_var = None
        
    col = cursor.columnNumber()
        
    # 1. RILEVAMENTO: Assegnazione globale (es. meter = ...)
    match_var = re.match(r'^(\s*)([a-zA-Z_-]+)\s*=\s*(.*)', line_text)
        
    if match_var:
        is_assignment = True
        rest = match_var.group(3)
            
        font_pattern = r'(\\override\s*#\'\(font-name\s*\.\s*"([^"]+)"\s*\)(?:\s*\\(?:abs-)?fontsize\s*#[\d\.]+\s*)?)\s*(.*)'
        match_font = re.search(font_pattern, rest)
            
        if match_font:
            parse_font_string(match_font.group(2).strip())
            size_m = re.search(r'\\(abs-)?fontsize\s*#(\d+)', match_font.group(1))
            if size_m: current_font.setPointSize(int(size_m.group(2)))
                
            current_text = match_font.group(3).strip()
            if current_text.endswith('}') and not current_text.startswith('{'):
                current_text = current_text[:-1].strip()
        else:
            clean_rest = re.sub(r'^\\markup\s*', '', rest).strip()
            if clean_rest.startswith('{') and clean_rest.endswith('}'):
                current_text = clean_rest[1:-1].strip()
            else:
                current_text = clean_rest
    else:
        # 2. RILEVAMENTO INTELLIGENTE: Markup in mezzo alla partitura (Point & Click)
        markup_idx = line_text.rfind(r'\markup', 0, col + 1)
        if markup_idx == -1 and col < len(line_text) and line_text[col:].startswith(r'\markup'):
            markup_idx = col
                
        if markup_idx != -1:
            brace_count = 0
            has_started_braces = False
            found_end = -1
            for i in range(markup_idx, len(line_text)):
                if line_text[i] == '{':
                    brace_count += 1
                    has_started_braces = True
                elif line_text[i] == '}':
                    brace_count -= 1
                        
                if has_started_braces and brace_count == 0:
                    found_end = i + 1
                    break
                        
            # Se non ci sono parentesi graffe, prova a cercare una semplice stringa
            if found_end == -1:
                m = re.match(r'\\markup\s*(?:\\override\s*#\'\(font-name[^"]+"[^"]+"\)\s*)?(?:\\(?:abs-)?fontsize\s*#[\d\.]+\s*)?"([^"]+)"', line_text[markup_idx:])
                if m: found_end = markup_idx + m.end()
                        
            # Se il cursore si trova all'interno di questo blocco markup, catturalo!
            if found_end != -1 and col <= found_end:
                inline_start = markup_idx
                inline_end = found_end
                slice_text = line_text[inline_start:inline_end]
                    
                fm = re.search(r'font-name\s*\.\s*"([^"]+)"', slice_text)
                if fm: parse_font_string(fm.group(1).strip())
                    
                sm = re.search(r'\\(abs-)?fontsize\s*#(\d+)', slice_text)
                if sm: current_font.setPointSize(int(sm.group(2)))
                        
                clean_inner = re.sub(r'^\\markup\s*', '', slice_text).strip()
                if clean_inner.startswith('{') and clean_inner.endswith('}'):
                    clean_inner = clean_inner[1:-1].strip()
                clean_inner = re.sub(r'\\override\s*#\'\(font-name\s*\.\s*"[^"]+"\s*\)\s*', '', clean_inner)
                clean_inner = re.sub(r'\\(abs-)?fontsize\s*#[\d\.]+\s*', '', clean_inner)
                current_text = clean_inner.strip()
                    
        # Fallback se non trova nessun markup intorno al cursore
        if inline_start == -1:
            if cursor.hasSelection():
                current_text = cursor.selectedText().replace('\u2029', '')
            else:
                cursor.select(QTextCursor.SelectionType.WordUnderCursor)
                current_text = cursor.selectedText().replace('\u2029', '')
            
    # 3. FINESTRA DI DIALOGO 
    class FontSearchDialog(QDialog):
        def __init__(self, start_font, start_text, parent=None):
            super().__init__(parent)
            self.setWindowTitle("Ricerca Font Intelligente")
            self.resize(550, 150)
            layout = QVBoxLayout(self)
                
            grid = QGridLayout()
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(4)
                
            # Riga 0: etichetta "Testo:"
            # Riga 1: campo input a piena larghezza (span 3 colonne)
            grid.addWidget(QLabel("Testo:"), 0, 0, 1, 3)
            self.text_input = QLineEdit(start_text)
            self.text_input.setStyleSheet("background-color: #1e1e1e; color: #ffffff; padding: 4px; border: 1px solid #555;")
            grid.addWidget(self.text_input, 1, 0, 1, 3)
                
            # Riga 2: etichette delle 3 colonne
            # Riga 3: campi delle 3 colonne
            grid.addWidget(QLabel("Famiglia (scrivi il nome):"), 2, 0)
            grid.addWidget(QLabel("Stile:"), 2, 1)
            grid.addWidget(QLabel("Dimensione:"), 2, 2)
                
            from PyQt6.QtCore import QTimer as _QTimer
            self._forced_family = start_font.family() or ""

            self.font_combo = QFontComboBox()
            self.font_combo.setEditable(True)
            self.font_combo.setCurrentFont(start_font)

            # Se il font corrente non e' tra i font di sistema
            # (es. Z003, URW Gothic di Ghostscript), QFontComboBox
            # non lo trova e seleziona il primo della lista ("Noto Sans").
            # Fix: aggiungiamo il font come PRIMO elemento e lo selezioniamo,
            # cosi' resta visibile e non viene sovrascritto dallo scroll.
            _target_family = start_font.family() or ""
            if _target_family and self.font_combo.currentText() != _target_family:
                self.font_combo.insertItem(0, _target_family)
                self.font_combo.setCurrentIndex(0)
            self._forced_family = _target_family

            self.style_combo = QComboBox()
            self.size_spin = QSpinBox()
            self.size_spin.setRange(1, 200)
            self.size_spin.setValue(start_font.pointSize() if start_font.pointSize() > 0 else 12)
                
            grid.addWidget(self.font_combo, 3, 0)
            grid.addWidget(self.style_combo, 3, 1)
            grid.addWidget(self.size_spin, 3, 2)
                
            grid.setColumnStretch(0, 3)
            grid.setColumnStretch(1, 2)
            grid.setColumnStretch(2, 1)
                
            layout.addLayout(grid)
                
            # Salva lo stile iniziale per ripristinarlo dopo update_styles
            self._initial_style = start_font.styleName() or ""
            if not self._initial_style:
                if start_font.bold() and start_font.italic():
                    self._initial_style = "Bold Italic"
                elif start_font.bold():
                    self._initial_style = "Bold"
                elif start_font.italic():
                    self._initial_style = "Italic"

            self.font_combo.currentFontChanged.connect(self.update_styles)
            self.font_combo.editTextChanged.connect(
                lambda t: self.update_styles(self.font_combo.currentFont()))
            self.update_styles(self.font_combo.currentFont())
                
            target_style = start_font.styleName()
            if not target_style:
                target_style = "Bold Italic" if start_font.bold() and start_font.italic() else ("Bold" if start_font.bold() else ("Italic" if start_font.italic() else "Regular"))
                
            idx = self.style_combo.findText(target_style, Qt.MatchFlag.MatchContains)
            if idx >= 0:
                self.style_combo.setCurrentIndex(idx)
                
            btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            btns.accepted.connect(self.accept)
            btns.rejected.connect(self.reject)
            layout.addWidget(btns)
                
        def update_styles(self, font):
            self.style_combo.clear()
            # Usa il testo del combobox (funziona anche per font non di sistema)
            family = self.font_combo.currentText().strip()
            if not family:
                family = font.family() if font else ""
            styles = QFontDatabase.styles(family) if family else []
            if styles:
                self.style_combo.addItems(styles)
            else:
                self.style_combo.addItem("Normal")
            # Ripristina lo stile attuale se presente
            if hasattr(self, "_initial_style") and self._initial_style:
                idx = self.style_combo.findText(
                    self._initial_style, Qt.MatchFlag.MatchContains)
                if idx >= 0:
                    self.style_combo.setCurrentIndex(idx)
                    
        def get_font(self):
            family = self.font_combo.currentText().strip()
            if not family:
                family = self.font_combo.currentFont().family()
            style = self.style_combo.currentText()
            font = QFontDatabase.font(family, style, self.size_spin.value())
            # Se il font non esiste nel sistema (es. Z003 di Ghostscript),
            # QFontDatabase.font restituisce un font vuoto: crea un QFont
            # manuale con family/points + bold/italic stimati dallo stile.
            if font.family() != family:
                font = QFont(family, self.size_spin.value())
                if style and "bold" in style.lower():
                    font.setBold(True)
                if style and "italic" in style.lower():
                    font.setItalic(True)
                font.setStyleName(style or "Normal")
            return font

    # 4. SOSTITUZIONE CHIRURGICA NEL TESTO
    dialog = FontSearchDialog(current_font, current_text, parent)
    if dialog.exec():
        font = dialog.get_font()

        # Salva l'ultimo font usato per le prossime aperture
        _settings.setValue("last_font_family", font.family())
        _settings.setValue("last_font_style", font.styleName() or "Normal")
        _settings.setValue("last_font_size",
                           font.pointSize() if font.pointSize() > 0 else 12)
            
        font_family = " ".join(font.family().split())
        font_size = font.pointSize() if font.pointSize() > 0 else 12
            
        style_name = font.styleName()
        if style_name and style_name.lower() not in ["normal", "regular", ""]:
            full_font_name = f"{font_family} {style_name}"
        else:
            styles = []
            if font.bold(): styles.append("Bold")
            if font.italic(): styles.append("Italic")
            if styles:
                full_font_name = f"{font_family} {' '.join(styles)}"
            else:
                full_font_name = font_family
                    
        final_text = dialog.text_input.text().strip()
        if not final_text:
            final_text = '"TESTO"'
                
        if final_text.startswith('{') and final_text.endswith('}'):
            formatted_text = final_text
        elif final_text.startswith('"') and final_text.endswith('"'):
            formatted_text = final_text
        elif '\\' in final_text or '"' in final_text:
            formatted_text = f"{{ {final_text} }}"
        else:
            formatted_text = f'"{final_text}"'
                
        if is_assignment:
            if match_font:
                prefix_index = match_var.start(3) + match_font.start(1)
                prefix = line_text[:prefix_index]
                suffix = " }" if (match_font.group(3).strip().endswith('}') and not current_text.endswith('}')) else ""
                new_override = f"\\override #'(font-name . \"{full_font_name}\") \\abs-fontsize #{font_size}"
                cursor_line.insertText(f"{prefix}{new_override} {formatted_text}{suffix}")
            else:
                prefix = line_text[:match_var.start(3)]
                cursor_line.insertText(f"{prefix}\\markup {{ \\override #'(font-name . \"{full_font_name}\") \\abs-fontsize #{font_size} {formatted_text} }}")
        elif inline_start != -1:
            # Sostituisce chirurgicamente solo il blocco markup identificato in mezzo alla riga!
            prefix = line_text[:inline_start]
            suffix = line_text[inline_end:]
            markup_code = f"\\markup {{ \\override #'(font-name . \"{full_font_name}\") \\abs-fontsize #{font_size} {formatted_text} }}"
            cursor_line.insertText(prefix + markup_code + suffix)
        else:
            markup_code = f"\\markup {{ \\override #'(font-name . \"{full_font_name}\") \\abs-fontsize #{font_size} {formatted_text} }}"
            cursor.insertText(markup_code)
                
        status_bar.showMessage(f"Font applicato: {full_font_name} {font_size}pt", 3000)

