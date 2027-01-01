"""
Editor di testo con syntax highlighting per GNU LilyPond
"""

import re
import os
from PyQt6.QtWidgets import (QCompleter, QPlainTextEdit, QWidget, QTextEdit,
                              QStyle)
from PyQt6.QtGui import QStandardItem, QStandardItemModel
from PyQt6.QtGui import QSyntaxHighlighter, QTextCharFormat, QColor, QFont, QTextCursor
from PyQt6.QtCore import QRegularExpression, Qt, QStringListModel, pyqtSignal, QTimer, QSize, QRect

def _clean_for_indent(s):
    """Rimuove stringhe e commenti da una riga, per contare { e }."""
    s = re.sub(r'"[^"]*"', '', s)
    s = re.sub(r'%.*', '', s)
    return s


class LineNumberArea(QWidget):
    """Margine sinistro che disegna i numeri di riga."""
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_area_width(), 0)

    def paintEvent(self, event):
        self.editor.line_number_area_paint_event(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            x = event.pos().x()
            if x < self.editor.FOLD_AREA_WIDTH:
                self.editor._handle_fold_click(event.pos().y())
                return
        super().mousePressEvent(event)


class LilyPondHighlighter(QSyntaxHighlighter):
    def __init__(self, document, colors=None):
        super().__init__(document)
        self.highlightingRules = []
        self.set_colors(colors or {})

    def set_colors(self, colors):
        """(Ri)costruisce le regole di highlighting con i colori dati.
        `colors` e' un dict con chiavi: cmd, note, str, comment.
        Se una chiave manca, usa il default scuro."""
        default = {
            "cmd": "#569cd6", "note": "#4ec9b0",
            "str": "#ce9178", "comment": "#6a9955",
        }
        col = {**default, **(colors or {})}

        self.highlightingRules = []

        command_format = QTextCharFormat()
        command_format.setForeground(QColor(col["cmd"]))
        command_format.setFontWeight(QFont.Weight.Bold)
        self.highlightingRules.append((QRegularExpression(r"\\[a-zA-Z]+"), command_format))

        note_format = QTextCharFormat()
        note_format.setForeground(QColor(col["note"]))
        self.highlightingRules.append((QRegularExpression(r"\b[a-g](?:es|is)*(?:\d+)?\b"), note_format))

        string_format = QTextCharFormat()
        string_format.setForeground(QColor(col["str"]))
        self.highlightingRules.append((QRegularExpression(r'"[^"]*"'), string_format))

        self.single_comment_format = QTextCharFormat()
        self.single_comment_format.setForeground(QColor(col["comment"]))
        self.single_comment_format.setFontItalic(True)
        self.highlightingRules.append((QRegularExpression(r"%(?![{}]).*"), self.single_comment_format))

        self.multi_comment_format = QTextCharFormat()
        self.multi_comment_format.setForeground(QColor(col["comment"]))
        self.multi_comment_format.setFontItalic(True)

        self.comment_start_expr = QRegularExpression(r"%\{")
        self.comment_end_expr = QRegularExpression(r"%\}")

        # Forza rehighlight di tutto il documento
        self.rehighlight()

    def highlightBlock(self, text):
        for pattern, fmt in self.highlightingRules:
            match_iterator = pattern.globalMatch(text)
            while match_iterator.hasNext():
                match = match_iterator.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)

        self.setCurrentBlockState(0)

        start_index = 0
        if self.previousBlockState() != 1:
            match = self.comment_start_expr.match(text)
            start_index = match.capturedStart()
        
        while start_index >= 0:
            match = self.comment_end_expr.match(text, start_index)
            end_index = match.capturedStart()
            comment_length = 0

            if end_index == -1:
                self.setCurrentBlockState(1) 
                comment_length = len(text) - start_index
            else:
                comment_length = end_index - start_index + match.capturedLength()

            self.setFormat(start_index, comment_length, self.multi_comment_format)
            match = self.comment_start_expr.match(text, start_index + comment_length)
            start_index = match.capturedStart()


GM_INSTRUMENTS = ['acoustic grand', 'bright acoustic', 'electric grand', 'honky-tonk', 'electric piano 1', 'electric piano 2', 'harpsichord', 'clavinet', 'celesta', 'glockenspiel', 'music box', 'vibraphone', 'marimba', 'xylophone', 'tubular bells', 'dulcimer', 'drawbar organ', 'percussive organ', 'rock organ', 'church organ', 'reed organ', 'accordion', 'harmonica', 'tango accordion', 'acoustic guitar (nylon)', 'acoustic guitar (steel)', 'electric guitar (jazz)', 'electric guitar (clean)', 'electric guitar (muted)', 'overdriven guitar', 'distortion guitar', 'guitar harmonics', 'acoustic bass', 'electric bass (finger)', 'electric bass (pick)', 'fretless bass', 'slap bass 1', 'slap bass 2', 'synth bass 1', 'synth bass 2', 'violin', 'viola', 'cello', 'contrabass', 'tremolo strings', 'pizzicato strings', 'orchestral harp', 'timpani', 'string ensemble 1', 'string ensemble 2', 'synthstrings 1', 'synthstrings 2', 'choir aahs', 'voice oohs', 'synth voice', 'orchestra hit', 'trumpet', 'trombone', 'tuba', 'muted trumpet', 'french horn', 'brass section', 'synthbrass 1', 'synthbrass 2', 'soprano sax', 'alto sax', 'tenor sax', 'baritone sax', 'oboe', 'english horn', 'bassoon', 'clarinet', 'piccolo', 'flute', 'recorder', 'pan flute', 'blown bottle', 'shakuhachi', 'whistle', 'ocarina', 'lead 1 (square)', 'lead 2 (sawtooth)', 'lead 3 (calliope)', 'lead 4 (chiff)', 'lead 5 (charang)', 'lead 6 (voice)', 'lead 7 (fifths)', 'lead 8 (bass + lead)', 'pad 1 (new age)', 'pad 2 (warm)', 'pad 3 (polysynth)', 'pad 4 (choir)', 'pad 5 (bowed)', 'pad 6 (metallic)', 'pad 7 (halo)', 'pad 8 (sweep)', 'fx 1 (rain)', 'fx 2 (soundtrack)', 'fx 3 (crystal)', 'fx 4 (atmosphere)', 'fx 5 (brightness)', 'fx 6 (goblins)', 'fx 7 (echoes)', 'fx 8 (sci-fi)', 'sitar', 'banjo', 'shamisen', 'koto', 'kalimba', 'bag pipe', 'fiddle', 'shanai', 'tinkle bell', 'agogo', 'steel drums', 'woodblock', 'taiko drum', 'melodic tom', 'synth drum', 'reverse cymbal', 'guitar fret noise', 'breath noise', 'seashore', 'bird tweet', 'telephone ring', 'helicopter', 'applause', 'gunshot']


class LilyPondEditor(QPlainTextEdit):
    font_size_changed = pyqtSignal(int)

    FOLD_AREA_WIDTH = 14
    
    # --- SEGNALI ANTI-CRASH PER IL MIDI ---
    _internal_highlight_midi_note = pyqtSignal(int, int)
    _internal_clear_highlight = pyqtSignal()
    
    def __init__(self):
        super().__init__()
        
        # Connessione sicura dei segnali
        self._internal_highlight_midi_note.connect(self._safe_highlight_midi_note)
        self._internal_clear_highlight.connect(self._safe_clear_highlight)
        
        self.init_ui()
        self.cursorPositionChanged.connect(self.match_brackets)
        # ExtraSelections: riga corrente + highlight MIDI
        self._midi_extra_selections = []
        self._current_line_selection = None
        self.cursorPositionChanged.connect(self._update_current_line_highlight)
        self._update_current_line_highlight()

    def setPlainText(self, text):
        self.setUpdatesEnabled(False)
        if hasattr(self, 'highlighter'):
            self.highlighter.setDocument(None)
        super().setPlainText(text)
        if hasattr(self, 'highlighter'):
            self.highlighter.setDocument(self.document())
        self.setUpdatesEnabled(True)
        
    def init_ui(self):
        from PyQt6.QtCore import QSettings
        _s = QSettings("LilyEditor", "LilyPondEditor")
        _size = _s.value("editor_font_size", 12, type=int)
        _family = _s.value("editor_font_family", "Courier New", type=str)
        font = QFont(_family, _size)
        font.setStyleHint(QFont.StyleHint.TypeWriter)
        self.setFont(font)
        self.setTabStopDistance(40)
        # --- MARGINE NUMERI DI RIGA ---
        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(
            lambda: self.line_number_area.update())
        self._update_line_number_area_width(0)
        # Stato folding
        self._collapsed_starts = set()
        self._fold_pairs_cache = None
        self._fold_pairs_dirty = True
        self.textChanged.connect(self._invalidate_folds)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        # Installa event filter sul viewport per Ctrl+rotellina (zoom font)
        self.viewport().installEventFilter(self)

        # Tema scuro dell'editor (sfondo + testo + selezione)
        # I colori vengono letti da QSettings (vedi reload_theme).
        # Default: tema Scuro.
        self.highlighter = LilyPondHighlighter(self.document())
        self.reload_theme()
        
        self.setPlaceholderText(
            "Scrivi qui il tuo codice GNU LilyPond...\n\n"
            "Esempio:\n"
            "\\version \"2.24.0\"\n"
            "\\relative c' {\n"
            "  c d e f g a b c\n"
            "}"
        )
        
        self.completer = QCompleter(self)
        self.completer.setWidget(self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseSensitive)
        
        popup = self.completer.popup()
        popup.setMinimumWidth(300)
        popup.setStyleSheet("""
            QListView {
                background-color: #1e1e1e;
                color: #e0e0e0;
                border: 1px solid #555555;
                selection-background-color: #4da6ff;
                selection-color: #ffffff;
                font-size: 14px;
                padding: 3px;
            }
        """)
        
        self.completer.activated.connect(self.insert_completion)

        # --- COMPLETER DEDICATO AGLI \include ---
        # Si attiva SOLO quando il cursore e' dentro \include "..."
        # Mostra le cartelle e i file .ly disponibili nella directory
        # corrente (o in una sottodirectory digitata).
        self.include_completer = QCompleter(self)
        self.include_completer.setWidget(self)
        self.include_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.include_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseSensitive)
        popup_inc = self.include_completer.popup()
        popup_inc.setMinimumWidth(400)
        popup_inc.setStyleSheet("""
            QListView {
                background-color: #1e1e1e;
                color: #e0e0e0;
                border: 1px solid #555555;
                selection-background-color: #4da6ff;
                selection-color: #ffffff;
                font-size: 14px;
                padding: 3px;
            }
        """)
        self.include_completer.activated.connect(self.insert_include_completion)

        # --- Completer per midiInstrument ---
        self.midi_inst_completer = QCompleter(self)
        self.midi_inst_completer.setWidget(self)
        self.midi_inst_completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        self.midi_inst_completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        popup_midi = self.midi_inst_completer.popup()
        popup_midi.setStyleSheet("""
            QListView {
                background-color: #2b2b2b;
                color: #d3d3d3;
                border: 1px solid #555;
                font-family: monospace;
            }
            QListView::item:selected {
                background-color: #4a90d9;
                color: #ffffff;
            }
        """)
        self.midi_inst_completer.activated.connect(self.insert_midi_inst_completion)

        self.lilypond_keywords = [
            "\\absolute", "\\acciaccatura", "\\accidentalStyle", "\\addlyrics", "\\alternative",
            "\\appoggiatura", "\\arpeggio", "\\autoBeamOff", "\\autoBeamOn", "\\bar",
            "\\barre", "\\book", "\\break", "\\breathe", "\\chordmode", "\\chords",
            "\\clef", "\\coda", "\\context", "\\crescendo", "\\crossStaff", "\\cueDuring",
            "\\decrescendo", "\\default", "\\diminuendo", "\\downbow", "\\drums",
            "\\dynamicDown", "\\dynamicUp", "\\extra-offset", "\\fermata", "\\figuremode",
            "\\figures", "\\fine", "\\glissando", "\\grace", "\\header", "\\hide",
            "\\include", "\\instrumentName", "\\key", "\\language", "\\layout", "\\lyricmode",
            "\\lyrics", "\\major", "\\markup", "\\markuplist", "\\melisma", "\\melismaEnd",
            "\\midi", "\\minor", "\\new", "\\noBreak", "\\notemode", "\\omit", "\\once",
            "\\override", "\\pageBreak", "\\paper", "\\partCombine", "\\partial",
            "\\phrasingSlurDown", "\\phrasingSlurUp", "\\relative", "\\repeat", "\\rest",
            "\\revert", "\\score", "\\segno", "\\set", "\\slurDown", "\\slurUp", "\\staff",
            "\\stemDown", "\\stemUp", "\\teeny", "\\tempo", "\\tempoWholesPerMinute", 
            "\\temporary", "\\tenuto", "\\textEndMark", "\\textLengthOff", "\\textLengthOn",
            "\\textMark", "\\textSpannerDown", "\\textSpannerNeutral", "\\textSpannerUp",
            "\\tieDown", "\\tieUp", "\\time", "\\transpose", "\\tuplet", "\\tweak",
            "\\unfoldRepeats", "\\unset", "\\upbow", "\\version", "\\voiceOne", "\\voiceTwo",
            "\\voiceThree", "\\voiceFour", "\\with"
        ]
        self.lilypond_keywords.sort()
        self.completer.setModel(QStringListModel(self.lilypond_keywords, self.completer))

    def reload_theme(self):
        """Rilegge tema e colori da QSettings e li applica all'editor
        e al highlighter."""
        # Margine interno del testo (senza toccare la scrollbar)
        try:
            self.document().setDocumentMargin(4)
        except Exception:
            pass
        try:
            from PyQt6.QtCore import QSettings
            from .theme import get_theme, list_themes
        except ImportError:
            # Fallback se theme.py non c'e'
            return
        settings = QSettings("LilyEditor", "LilyPondEditor")
        theme_name = settings.value("editor_theme", "Scuro", type=str)
        if theme_name not in list_themes():
            theme_name = "Scuro"
        colors = get_theme(theme_name)

        # Override con colori personalizzati se presenti
        custom_keys = ["bg", "fg", "sel_bg", "sel_fg", "cmd", "str", "comment", "note"]
        for k in custom_keys:
            v = settings.value(f"editor_color_{k}", "", type=str)
            if v:
                colors[k] = v

        # Salva i colori del tema per usi successivi (line numbers, ecc.)
        self._theme_bg = colors.get('bg')
        self._theme_fg = colors.get('fg')
        self._theme_comment = colors.get('comment')

        # Applica stylesheet SOLO al QPlainTextEdit (evita conflitti
        # di ereditarieta' dello stile globale Qt).
        self.setStyleSheet(f"""
            QPlainTextEdit {{
                background-color: {colors['bg']};
                color: {colors['fg']};
                selection-background-color: {colors['sel_bg']};
                selection-color: {colors['sel_fg']};
                border: none;
                padding: 0px;
                margin: 0px;
            }}
            QPlainTextEdit:focus {{
                outline: none;
            }}
        """)

        # Ridisegna i numeri di riga col nuovo colore
        try:
            if hasattr(self, 'line_number_area') and self.line_number_area:
                self.line_number_area.update()
        except Exception:
            pass

        # Applica lo stile direttamente alle scrollbar (Qt non propaga
        # il CSS del genitore ai QScrollBar dei QAbstractScrollArea).
        sb_style = f"""
            QScrollBar:vertical {{
                background: {colors['bg']};
                width: 12px;
                margin: 0;
                border: none;
            }}
            QScrollBar::handle:vertical {{
                background: #555555;
                min-height: 20px;
                border-radius: 5px;
                margin: 2px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: #777777;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
                border: none;
                background: none;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: {colors['bg']};
            }}
            QScrollBar:horizontal {{
                background: {colors['bg']};
                height: 12px;
                margin: 0;
                border: none;
            }}
            QScrollBar::handle:horizontal {{
                background: #555555;
                min-width: 20px;
                border-radius: 5px;
                margin: 2px;
            }}
            QScrollBar::handle:horizontal:hover {{
                background: #777777;
            }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
                width: 0;
                border: none;
                background: none;
            }}
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
                background: {colors['bg']};
            }}
        """
        try:
            self.verticalScrollBar().setStyleSheet(sb_style)
            self.horizontalScrollBar().setStyleSheet(sb_style)
        except Exception as e:
            print(f"Errore style scrollbar: {e}")

        # Applica colori al highlighter
        if hasattr(self, 'highlighter') and self.highlighter is not None:
            self.highlighter.set_colors({
                "cmd": colors["cmd"],
                "note": colors["note"],
                "str": colors["str"],
                "comment": colors["comment"],
            })

    def insert_completion(self, completion):
        tc = self.textCursor()
        prefix_len = len(self.completer.completionPrefix())
        tc.movePosition(tc.MoveOperation.Left, tc.MoveMode.KeepAnchor, prefix_len)
        tc.insertText(completion)
        self.setTextCursor(tc)

    # --- METODI PER IL COMPLETER \include ---

    def _midi_inst_complete_reset(self, cr, prefix):
        """Chiama complete() e forza la selezione sulla prima riga.
        Se c'e' un solo match, QCompleter potrebbe non mostrare il popup
        (pensa che non ci sia nulla da completare): forziamo show()."""
        self.midi_inst_completer.setCompletionPrefix(prefix)
        self.midi_inst_completer.complete(cr)
        m = self.midi_inst_completer.completionModel()
        if not m or m.rowCount() == 0:
            return
        popup = self.midi_inst_completer.popup()
        if not popup.isVisible():
            # Forza popup anche con 1 solo match
            popup.setCurrentIndex(m.index(0, 0))
            popup.show()
        else:
            popup.setCurrentIndex(m.index(0, 0))

    def _get_midi_inst_context(self):
        """Ritorna il testo dentro midiInstrument = "..." se il cursore
        e' tra le virgolette. None altrimenti.
        Usa posizione del cursore (piu' robusto della regex)."""
        cursor = self.textCursor()
        block_text = cursor.block().text()
        pos = cursor.positionInBlock()

        # 1) Trova la virgoletta di apertura piu' vicina prima del cursore
        open_q = block_text.rfind('"', 0, pos)
        if open_q < 0:
            # Il cursore potrebbe essere subito dopo la virgoletta di apertura
            open_q = block_text.rfind('"', 0, pos + 1)
            if open_q < 0:
                return None

        # 2) Verifica che prima della " ci sia midiInstrument
        prefix = block_text[max(0, open_q - 60):open_q]
        if 'midiInstrument' not in prefix:
            return None

        # 3) Trova la virgoletta di chiusura dopo il cursore (o fine blocco)
        close_q = block_text.find('"', pos)
        if close_q < 0:
            close_q = len(block_text)

        # 4) Il cursore deve essere tra open_q e close_q (inclusi)
        if not (open_q <= pos <= close_q):
            return None

        return block_text[open_q + 1:close_q]

    def _populate_midi_inst_completer(self, prefix):
        """Popola il completer con gli strumenti GM filtrati per prefisso.
        Supporta prefissi multi-parola: ogni parola del prefisso deve essere
        un prefisso di una parola nel nome (case-insensitive)."""
        from PyQt6.QtGui import QStandardItemModel, QStandardItem
        import re as _re
        model = QStandardItemModel(self.midi_inst_completer)
        p = (prefix or "").lower().strip()
        words = [w for w in p.split() if w]
        count = 0
        for name in GM_INSTRUMENTS:
            name_words = _re.findall(r"[a-z0-9]+", name.lower())
            if not words:
                match = True
            else:
                match = all(
                    any(nw.startswith(w) for nw in name_words)
                    for w in words
                )
            if match:
                item = QStandardItem(name)
                model.appendRow(item)
                count += 1
        self.midi_inst_completer.setModel(model)
        return count

    def insert_midi_inst_completion(self, text):
        """Inserisce lo strumento scelto, sostituendo il contenuto tra le
        virgolette. Se la virgoletta di chiusura non esiste, la aggiunge."""
        cursor = self.textCursor()
        block_text = cursor.block().text()
        pos = cursor.positionInBlock()

        # Trova " di apertura
        open_q = block_text.rfind('"', 0, pos)
        if open_q < 0:
            return
        if 'midiInstrument' not in block_text[max(0, open_q - 60):open_q]:
            return

        # Trova " di chiusura (dopo il cursore)
        close_q = block_text.find('"', pos)
        has_close = close_q >= 0

        block_start = cursor.block().position()
        content_start = open_q + 1
        content_end = close_q if has_close else len(block_text)

        # Seleziona SOLO il contenuto (tra le virgolette, senza toccarle)
        c = QTextCursor(cursor)
        c.setPosition(block_start + content_start)
        c.setPosition(block_start + content_end,
                      QTextCursor.MoveMode.KeepAnchor)
        c.insertText(text)

        # Se mancava la chiusura, aggiungila DOPO il testo inserito
        if not has_close:
            c.insertText('"')

        # Posiziona il cursore dopo la virgoletta di chiusura
        new_pos = block_start + content_start + len(text) + 1
        c.setPosition(new_pos)
        self.setTextCursor(c)

    def _get_include_context(self):
        r"""Ritorna il testo digitato dopo l'ultimo \include " se il
        cursore e' dentro le virgolette, altrimenti None."""
        tc = self.textCursor()
        block = tc.block()
        text = block.text()
        pos = tc.positionInBlock()
        before = text[:pos]
        import re as _re
        m = _re.search(r'\\include\s+"([^"]*)$', before)
        if not m:
            return None
        return m.group(1)

    def _populate_include_completer(self, prefix):
        r"""Popola il completer include in base al testo digitato.
        Se il prefisso contiene '/', naviga nella sottocartella indicata.
        Altrimenti elenca ricorsivamente tutti i .ly sotto base_dir
        (come Frescobaldi), mostrando il path relativo."""
        filepath = getattr(self, 'filepath', None)
        if not filepath:
            return 0
        base_dir = os.path.dirname(filepath)
        if not os.path.isdir(base_dir):
            return 0

        model = QStandardItemModel(self.include_completer)
        count = 0
        MAX_ITEMS = 500

        def _add(display, insert_rel):
            nonlocal count
            if count >= MAX_ITEMS:
                return False
            item = QStandardItem(display)
            item.setData(insert_rel, Qt.ItemDataRole.UserRole)
            item.setEditable(False)
            model.appendRow(item)
            count += 1
            return True

        if '/' in prefix:
            dir_part, leaf = prefix.rsplit('/', 1)
            search_dir = os.path.join(base_dir, dir_part)
            if not os.path.isdir(search_dir):
                return 0
            try:
                for entry in sorted(os.listdir(search_dir)):
                    if entry.startswith('.'):
                        continue
                    full = os.path.join(search_dir, entry)
                    if os.path.isdir(full):
                        display = "\U0001F4C1 " + entry + "/"
                        name = entry + "/"
                    elif entry.endswith('.ly'):
                        display = "\U0001F4C4 " + entry
                        name = entry
                    else:
                        continue
                    if leaf and not entry.startswith(leaf):
                        continue
                    full_rel = dir_part + '/' + name
                    if not _add(display, full_rel):
                        break
            except OSError:
                return 0
        else:
            leaf = prefix
            try:
                for root, dirs, files in os.walk(base_dir):
                    dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
                    rel_root = os.path.relpath(root, base_dir)
                    for entry in sorted(files):
                        if entry.startswith('.') or not entry.endswith('.ly'):
                            continue
                        if rel_root == '.':
                            rel = entry
                        else:
                            rel = rel_root.replace(os.sep, '/') + '/' + entry
                        if leaf and not (entry.startswith(leaf) or rel.startswith(leaf) or rel.rsplit("/",1)[-1].startswith(leaf)):
                            continue
                        if not _add("\U0001F4C4 " + rel, rel):
                            break
                    if count >= MAX_ITEMS:
                        break
            except OSError:
                return 0

        self.include_completer.setModel(model)
        return count

    def insert_include_completion(self, completion):
        r"""Sostituisce il testo digitato dopo \include " con il
        completamento selezionato. Il completion passato puo' contenere
        l'emoji iniziale: la rimuovo prima di inserire il testo."""
        # Rimuovi emoji e spazio iniziale
        clean = completion
        if clean and clean[0] in "📁📄":
            clean = clean[2:]  # emoji + spazio
        tc = self.textCursor()
        prefix = self._get_include_context()
        if prefix is None:
            return
        tc.movePosition(tc.MoveOperation.Left, tc.MoveMode.KeepAnchor, len(prefix))
        tc.insertText(clean)

        if clean.endswith('/'):
            # E' una cartella: riapri il popup per continuare a navigare
            self.setTextCursor(tc)
            from PyQt6.QtCore import QTimer
            QTimer.singleShot(0, self._reopen_include_popup)
        else:
            # E' un file: aggiungi automaticamente la " di chiusura,
            # se non e' gia' presente dopo il cursore.
            block_text = tc.block().text()
            pos_in_block = tc.positionInBlock()
            if pos_in_block >= len(block_text) or block_text[pos_in_block] != '"':
                tc.insertText('"')
            self.setTextCursor(tc)

    def _reopen_include_popup(self):
        r"""Riapre il popup include con i contenuti della cartella corrente."""
        new_prefix = self._get_include_context()
        if new_prefix is None:
            return
        n = self._populate_include_completer(new_prefix)
        if n > 0:
            self.include_completer.setCompletionPrefix('')
            cr = self.cursorRect()
            cr.setWidth(450)
            self.include_completer.complete(cr)

    def get_word_under_cursor(self):
        tc = self.textCursor()
        block_text = tc.block().text()
        pos_in_block = tc.positionInBlock()
        
        start = pos_in_block
        while start > 0 and block_text[start-1] not in " \n\t\r{}()<>[]|":
            start -= 1
        return block_text[start:pos_in_block]

    def eventFilter(self, obj, event):
        """Intercetta Ctrl+rotellina sul viewport per lo zoom del font."""
        from PyQt6.QtCore import Qt, QEvent
        if event.type() == QEvent.Type.Wheel:
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                delta = event.angleDelta().y()
                if delta != 0:
                    step = 1 if delta > 0 else -1
                    self.change_font_size(step)
                    event.accept()
                    return True
        return super().eventFilter(obj, event)

    def change_font_size(self, delta):
        """Cambia la dimensione del font dell'editor, salva in QSettings
        ed emette font_size_changed (per aggiornare lo stylesheet globale)."""
        from PyQt6.QtCore import QSettings
        from PyQt6.QtGui import QCursor
        from PyQt6.QtWidgets import QToolTip
        
        font = self.font()
        old_size = font.pointSize()
        new_size = max(8, min(40, old_size + delta))
        if new_size == old_size:
            return
        
        font.setPointSize(new_size)
        self.setFont(font)
        
        # Aggiorna il margine dei numeri di riga
        try:
            self._update_line_number_area_width(0)
            self.line_number_area.update()
        except Exception:
            pass
        
        # Salva in QSettings
        settings = QSettings("LilyEditor", "LilyPondEditor")
        settings.setValue("editor_font_size", new_size)
        
        # Emetti il segnale (main_window ricostruirà lo stylesheet)
        self.font_size_changed.emit(new_size)
        
        # Feedback tooltip sotto il cursore
        try:
            QToolTip.showText(QCursor.pos(), f"Font: {new_size}pt", self)
        except Exception:
            pass

    def keyPressEvent(self, event):
        # Gestione tasti quando il popup midi_inst_completer è visibile
        if (self.midi_inst_completer.popup() is not None
                and self.midi_inst_completer.popup().isVisible()):
            if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return,
                               Qt.Key.Key_Tab):
                idx = self.midi_inst_completer.popup().currentIndex()
                if idx.isValid():
                    completion = idx.data(Qt.ItemDataRole.DisplayRole)
                    self.insert_midi_inst_completion(completion)
                self.midi_inst_completer.popup().hide()
                event.accept()
                return
            if event.key() == Qt.Key.Key_Escape:
                self.midi_inst_completer.popup().hide()
                event.accept()
                return

        if (event.modifiers() & Qt.KeyboardModifier.ControlModifier) and event.key() == Qt.Key.Key_D:
            self.duplicate_text()
            return

        # Trigger autocompletamento midiInstrument quando si digita "
        if event.text() == '"':
            super().keyPressEvent(event)
            ctx = self._get_midi_inst_context()
            if ctx is not None:
                n = self._populate_midi_inst_completer(ctx)
                if n > 0:
                    cr = self.cursorRect()
                    cr.setWidth(400)
                    self._midi_inst_complete_reset(cr, ctx)
            return

        # Trigger live: mentre si digita un carattere dentro midiInstrument = "
        if (event.text() and event.text().isprintable()
                and not (event.modifiers() & Qt.KeyboardModifier.ControlModifier)):
            ctx_before = self._get_midi_inst_context()
            if ctx_before is not None:
                # Se è uno spazio, nascondi il popup per evitare che
                # QCompleter lo processi come "separatore di token",
                # poi reinserisci lo spazio e riapri il popup.
                is_space = (event.text() == " ")
                popup = self.midi_inst_completer.popup()
                was_visible = popup is not None and popup.isVisible()
                if is_space and was_visible:
                    popup.hide()

                super().keyPressEvent(event)

                ctx_after = self._get_midi_inst_context()
                if ctx_after is not None:
                    n = self._populate_midi_inst_completer(ctx_after)
                    if n > 0:
                        cr = self.cursorRect()
                        cr.setWidth(400)
                        self._midi_inst_complete_reset(cr, ctx_after)
                    else:
                        self.midi_inst_completer.popup().hide()
                return

        # --- Ctrl+Spazio: apri manualmente il popup include/midi ---
        if (event.modifiers() & Qt.KeyboardModifier.ControlModifier
                and event.key() == Qt.Key.Key_Space):
            # Prima controlla se siamo in un midiInstrument
            midi_ctx = self._get_midi_inst_context()
            if midi_ctx is not None:
                n = self._populate_midi_inst_completer(midi_ctx)
                if n > 0:
                    cr = self.cursorRect()
                    cr.setWidth(400)
                    self._midi_inst_complete_reset(cr, midi_ctx)
                return

            include_prefix = self._get_include_context()
            if include_prefix is not None:
                n = self._populate_include_completer(include_prefix)
                if n > 0:
                    self.include_completer.setCompletionPrefix('')
                    cr = self.cursorRect()
                    cr.setWidth(450)
                    self.include_completer.complete(cr)
                return
            # Fuori dall'include, apri il completer keyword
            keyword_prefix = self.get_word_under_cursor()
            if keyword_prefix.startswith('\\'):
                self.completer.setCompletionPrefix(keyword_prefix)
                if self.completer.completionCount() > 0:
                    cr = self.cursorRect()
                    cr.setWidth(450)
                    self.completer.complete(cr)
                return
            return

        # Se il popup include e' visibile, gestisci Enter/Esc/Tab qui
        if self.include_completer.popup() and self.include_completer.popup().isVisible():
            if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape,
                               Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                event.ignore()
                return

        if self.completer.popup() and self.completer.popup().isVisible():
            if event.key() in (Qt.Key.Key_Enter, Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                event.ignore()
                return

        # --- AUTO-INDENT su Enter ---
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            # Lascia fare a Qt, poi aggiungi l'indentazione
            super().keyPressEvent(event)
            self._apply_auto_indent()
            return

        # --- AUTO-NEWLINE dopo "|" ---
        # NB: su tastiera IT il '|' richiede Shift, quindi non possiamo
        # pretendere "no modifiers". Escludiamo solo Ctrl/Alt/Meta.
        _mods = event.modifiers()
        _blocking = (Qt.KeyboardModifier.ControlModifier
                     | Qt.KeyboardModifier.AltModifier
                     | Qt.KeyboardModifier.MetaModifier)
        if event.text() == '|' and not (_mods & _blocking):
            super().keyPressEvent(event)
            self._schedule_auto_newline_after_bar()
            return

        # --- GESTIONE CONTESTO \include ---
        # Prima di super().keyPressEvent, controlla se stiamo digitando
        # dentro un \include "...". Se si', usa il completer include.
        include_prefix = self._get_include_context()
        if include_prefix is not None and event.text():
            super().keyPressEvent(event)
            new_prefix = self._get_include_context()
            if new_prefix is not None:
                n = self._populate_include_completer(new_prefix)
                if n > 0:
                    self.include_completer.setCompletionPrefix(new_prefix)
                    cr = self.cursorRect()
                    cr.setWidth(450)
                    self.include_completer.complete(cr)
                else:
                    self.include_completer.popup().hide()
            return

        super().keyPressEvent(event)
        prefix = self.get_word_under_cursor()

        if not event.text():
            return

        if prefix.startswith('\\') and len(prefix) >= 2:
            self.completer.setCompletionPrefix(prefix)
            if self.completer.completionCount() > 0:
                popup = self.completer.popup()
                popup.setCurrentIndex(self.completer.completionModel().index(0, 0))
                cr = self.cursorRect()
                calc_width = self.completer.popup().sizeHintForColumn(0) + self.completer.popup().verticalScrollBar().sizeHint().width() + 30
                cr.setWidth(max(calc_width, 300))
                self.completer.complete(cr)
            else:
                self.completer.popup().hide()
        else:
            self.completer.popup().hide()
            
    def parse_lilypond_notes(self, text):
        lines = text.splitlines()
        note_lines = []
        unique_note_lines = []
        note_pattern = re.compile(r"\b([a-g]|h)(?:is|es|as|eses|isis)*[\',]*[!?]?(?:[0-9]+)?\.*(?=\s|[-~_()\[\]\\\{\\}]|$|\d)")
        in_block_comment = False
        
        for line_num, line in enumerate(lines):
            stripped_line = ""
            i = 0
            while i < len(line):
                if not in_block_comment:
                    if line[i:i+2] == "%{":
                        in_block_comment = True
                        i += 2
                        continue
                    elif line[i] == "%":
                        break
                    else:
                        stripped_line += line[i]
                        i += 1
                else:
                    if line[i:i+2] == "%}":
                        in_block_comment = False
                        i += 2
                    else:
                        i += 1
                        
            stripped_line = re.sub(r'"[^"]*"', '', stripped_line)
            stripped_line = re.sub(r'\\relative\s+([a-g]|h)[\',]*', '', stripped_line, flags=re.IGNORECASE)
            stripped_line = re.sub(r'\\key\s+([a-g]|h)(is|es|as)?', '', stripped_line, flags=re.IGNORECASE)
            stripped_line = re.sub(r'\\transpose\s+([a-g]|h)[\',]*\s+([a-g]|h)[\',]*', '', stripped_line, flags=re.IGNORECASE)
            stripped_line = re.sub(r'\\[a-zA-Z]+', '', stripped_line)
            
            matches = note_pattern.findall(stripped_line.lower())
            if matches:
                for _ in matches:
                    note_lines.append(line_num)
                if line_num not in unique_note_lines:
                    unique_note_lines.append(line_num)
                    
        return note_lines, unique_note_lines

    # --- COMANDI RICEVUTI DAL BACKGROUND THREAD ---
    def highlight_midi_note(self, note_index, total_notes):
        self._internal_highlight_midi_note.emit(int(note_index), int(total_notes))

    def clear_midi_highlight(self):
        self._internal_clear_highlight.emit()

    # --- FUNZIONI ESEGUITE IN SICUREZZA NEL THREAD PRINCIPALE ---
    def _safe_highlight_midi_note(self, note_index, total_notes):
        if hasattr(self, 'pdf_sync_lines') and self.pdf_sync_lines:
            if total_notes <= 0: return
            progress = note_index / total_notes
            idx = int(progress * len(self.pdf_sync_lines))
            idx = max(0, min(idx, len(self.pdf_sync_lines) - 1))
            self.highlight_line(self.pdf_sync_lines[idx])
        else:
            text = self.toPlainText()
            _, unique_note_lines = self.parse_lilypond_notes(text)
            if not unique_note_lines or total_notes <= 0: return
            progress = note_index / total_notes
            idx = int(progress * len(unique_note_lines))
            idx = max(0, min(idx, len(unique_note_lines) - 1))
            self.highlight_line(unique_note_lines[idx])

    def highlight_line(self, line_num):
        from PyQt6.QtGui import QTextFormat, QColor, QTextCursor
        block = self.document().findBlockByNumber(line_num)
        if block.isValid():
            cursor = QTextCursor(block)
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(QColor(50, 80, 110, 150))
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = cursor
            selection.cursor.clearSelection()
            self._midi_extra_selections = [selection]
        else:
            self._midi_extra_selections = []
        self._refresh_extra_selections()

    def _safe_clear_highlight(self):
        self._midi_extra_selections = []
        self._refresh_extra_selections()

    def _update_current_line_highlight(self):
        """Evidenzia la riga corrente con uno sfondo giallo tenue."""
        from PyQt6.QtGui import QTextFormat, QColor, QTextCursor
        cur = self.textCursor()
        block = cur.block()
        if not block.isValid():
            self._current_line_selection = None
        else:
            c = QTextCursor(block)
            sel = QTextEdit.ExtraSelection()
            sel.format.setBackground(QColor(255, 255, 180, 60))
            sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            sel.cursor = c
            sel.cursor.clearSelection()
            self._current_line_selection = sel
        self._refresh_extra_selections()

    def _refresh_extra_selections(self):
        """Combina riga corrente + highlight MIDI in un'unica lista."""
        sels = []
        if self._current_line_selection is not None:
            sels.append(self._current_line_selection)
        sels.extend(self._midi_extra_selections)
        sels.extend(getattr(self, '_bracket_extra_selections', []))
        self.setExtraSelections(sels)

    # --- GESTIONE MARGINE NUMERI DI RIGA ---
    # ---------- FOLDING ----------
    def _get_fold_pairs(self):
        """Ritorna {pos_open: pos_close} per ogni coppia { } bilanciata,
        ignorando stringhe "..." e commenti % e %{ %}."""
        if (getattr(self, '_fold_pairs_cache', None) is not None
                and not getattr(self, '_fold_pairs_dirty', True)):
            return self._fold_pairs_cache

        text = self.toPlainText()
        pairs = {}
        stack = []
        i = 0
        n = len(text)
        in_string = False
        in_block_comment = False
        while i < n:
            if (not in_string and not in_block_comment
                    and text.startswith('%{', i)):
                in_block_comment = True
                i += 2
                continue
            if in_block_comment:
                if text.startswith('%}', i):
                    in_block_comment = False
                    i += 2
                    continue
                i += 1
                continue
            c = text[i]
            if c == '"':
                in_string = not in_string
                i += 1
                continue
            if in_string:
                i += 1
                continue
            if c == '%':
                j = text.find('\n', i)
                i = (j + 1) if j != -1 else n
                continue
            if c == '{':
                stack.append(i)
            elif c == '}':
                if stack:
                    op = stack.pop()
                    pairs[op] = i
            i += 1

        self._fold_pairs_cache = pairs
        self._fold_pairs_dirty = False
        return pairs

    def _invalidate_folds(self):
        self._fold_pairs_dirty = True
        try:
            self._apply_folds()
        except Exception:
            pass
        try:
            self.line_number_area.update()
        except Exception:
            pass

    def _apply_folds(self):
        """Applica la visibilita' dei blocchi collassati."""
        pairs = self._get_fold_pairs()
        doc = self.document()
        block_ranges = []
        for pos in list(getattr(self, '_collapsed_starts', set())):
            if pos not in pairs:
                self._collapsed_starts.discard(pos)
                continue
            bo = doc.findBlock(pos)
            bc = doc.findBlock(pairs[pos])
            if bo.isValid() and bc.isValid():
                block_ranges.append((bo.blockNumber(), bc.blockNumber()))
        block = doc.begin()
        while block.isValid():
            bn = block.blockNumber()
            visible = True
            for (a, b) in block_ranges:
                if a < bn < b:
                    visible = False
                    break
            if block.isVisible() != visible:
                block.setVisible(visible)
            block = block.next()
        doc.markContentsDirty(0, doc.characterCount())
        self.viewport().update()

    def _toggle_fold(self, pos_open):
        if not hasattr(self, '_collapsed_starts'):
            self._collapsed_starts = set()
        s = self._collapsed_starts
        if pos_open in s:
            s.discard(pos_open)
        else:
            s.add(pos_open)
        self._apply_folds()
        self.line_number_area.update()

    def _handle_fold_click(self, y):
        """Trova il blocco alla Y e toggla il fold se ha una '{'."""
        pairs = self._get_fold_pairs()
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(
            self.contentOffset()).top()
        while block.isValid():
            bottom = top + self.blockBoundingRect(block).height()
            if top <= y <= bottom:
                base = block.position()
                for i, ch in enumerate(block.text()):
                    if ch == '{':
                        pos = base + i
                        if pos in pairs:
                            self._toggle_fold(pos)
                            return
                return
            top = bottom
            block = block.next()
    # ---------- /FOLDING ----------

    def line_number_area_width(self):
        """Larghezza del margine = zona frecce + numeri."""
        digits = 1
        max_num = max(1, self.blockCount())
        while max_num >= 10:
            max_num //= 10
            digits += 1
        numbers_w = 8 + self.fontMetrics().horizontalAdvance('9') * digits
        return self.FOLD_AREA_WIDTH + numbers_w

    def _update_line_number_area_width(self, _):
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect, dy):
        if dy:
            self.line_number_area.scroll(0, dy)
        else:
            self.line_number_area.update(
                0, rect.y(),
                self.line_number_area.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(cr.left(), cr.top(),
                  self.line_number_area_width(), cr.height()))

    def line_number_area_paint_event(self, event):
        """Disegna frecce folding + numeri di riga."""
        from PyQt6.QtGui import QPainter, QColor
        painter = QPainter(self.line_number_area)
        theme_bg = getattr(self, '_theme_bg', None)
        theme_comment = getattr(self, '_theme_comment', None)
        theme_fg = getattr(self, '_theme_fg', None)

        if theme_bg:
            bg = QColor(theme_bg)
            if bg.lightness() > 128:
                bg = bg.darker(105)
            else:
                bg = bg.lighter(120)
        else:
            bg = QColor(self.palette().base().color())
        painter.fillRect(event.rect(), bg)

        # Colore numeri: grigio neutro, adattato alla luminosita' dello
        # sfondo. Chiaro -> grigio scuro, scuro -> grigio chiaro.
        if bg.lightness() > 128:
            fg = QColor("#555555")   # grigio scuro su sfondo chiaro
            fg_cur = QColor("#c07000")  # arancione scuro su chiaro
        else:
            fg = QColor("#a8a8a8")   # grigio chiaro su sfondo scuro
            fg_cur = QColor("#ffc864")  # arancione tenue su scuro

        try:
            pairs = self._get_fold_pairs()
            collapsed = getattr(self, '_collapsed_starts', set())
        except Exception:
            pairs = {}
            collapsed = set()

        block = self.firstVisibleBlock()
        block_number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(
            self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        cur_line = self.textCursor().blockNumber()
        width = self.line_number_area.width() - 4
        height = self.fontMetrics().height()
        fold_w = self.FOLD_AREA_WIDTH
        num_w = width - fold_w

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                # Cerca una { foldabile su questa riga
                fold_pos = None
                base = block.position()
                txt = block.text()
                for i, ch in enumerate(txt):
                    if ch == '{':
                        p = base + i
                        if p in pairs:
                            fold_pos = p
                            break
                # Disegna freccia (▼ aperto / ▶ chiuso)
                if fold_pos is not None:
                    arrow = "\u25B6" if fold_pos in collapsed else "\u25BC"
                    painter.setPen(fg)
                    painter.drawText(
                        0, int(top), fold_w, height,
                        Qt.AlignmentFlag.AlignCenter, arrow)
                # Numero riga
                if block_number == cur_line:
                    painter.setPen(fg_cur)
                else:
                    painter.setPen(fg)
                painter.drawText(fold_w, int(top), num_w, height,
                                 Qt.AlignmentFlag.AlignRight,
                                 str(block_number + 1))
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            block_number += 1
    # ---------------------------------------

    # --- RESTO DELLE FUNZIONI DELL'EDITOR ---
    def _apply_auto_indent(self):
        """Aggiunge indentazione alla riga appena creata dopo Invio.
        Regole:
        - Se la riga precedente ha piu' { che }, indent +1
        - Se la nuova riga inizia con }, indent -1
        - Se la riga precedente finisce con {, indent +1 anche se
          il conteggio e' pari (tipico "\relative c' {" a fine riga)
        """
        from PyQt6.QtGui import QTextCursor
        cur = self.textCursor()
        block = cur.block()
        rel = cur.position() - block.position()
        text_before = block.text()[:rel]
        text_after = block.text()[rel:]

        # Prendi la riga PRECEDENTE per calcolare il contesto
        prev_block = block.previous()
        if not prev_block.isValid():
            return

        prev_text = prev_block.text()
        prev_clean = _clean_for_indent(prev_text)
        # Solo la parte PRIMA dell'eventuale Enter (il testo prima non conta)
        # Ma la riga precedente e' quella intera, quindi va bene.

        n_open = prev_clean.count('{') - prev_clean.count('}')
        prev_stripped = prev_text.lstrip()
        base_indent_prev = len(prev_text) - len(prev_stripped)

        # Se la nuova riga inizia con }, togli un livello
        text_after_stripped = text_after.lstrip()
        delta = -1 if text_after_stripped.startswith('}') else 0

        # Se la riga precedente finisce con { la nuova va indentata di +1
        prev_ends_open = prev_clean.rstrip().endswith('{')

        indent_level = max(0, n_open) + delta + (1 if prev_ends_open else 0)
        indent_str = ' ' * (base_indent_prev + indent_level * 2)

        # Rimuovi eventuale indentazione gia' messa da Qt
        block_text = block.text()
        leading = len(block_text) - len(block_text.lstrip(' '))
        if leading > 0:
            c = self.textCursor()
            c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
            c.movePosition(QTextCursor.MoveOperation.Right,
                           QTextCursor.MoveMode.KeepAnchor, leading)
            c.removeSelectedText()
        # Inserisci la nuova indentazione
        c = self.textCursor()
        c.movePosition(QTextCursor.MoveOperation.StartOfBlock)
        c.insertText(indent_str)
        # Riporta il cursore a fine riga
        c.movePosition(QTextCursor.MoveOperation.EndOfBlock)
        self.setTextCursor(c)

    def _schedule_auto_newline_after_bar(self):
        """Dopo aver digitato '|', aspetta 250ms. Se nel frattempo
        l'utente non ha digitato altro, inserisce newline + indent.
        Se ha digitato altro (es. un secondo '|' per '||'), non fa nulla.
        """
        from PyQt6.QtGui import QTextCursor
        pos_after = self.textCursor().position()
        # Salva in un attributo per confronto
        self._pending_bar_pos = pos_after

        def _do():
            if getattr(self, '_pending_bar_pos', None) != pos_after:
                return
            cur = self.textCursor()
            if cur.position() != pos_after:
                return
            block = cur.block()
            rel = cur.position() - block.position()
            text_before = block.text()[:rel]
            text_after = block.text()[rel:]

            stripped = text_before.rstrip()
            # Ultimo carattere deve essere '|'
            if not stripped.endswith('|'):
                return
            # Se contiene \bar, non toccare
            if '\\bar' in text_before:
                return
            # Se c'e' altro testo dopo il cursore, non toccare
            if text_after.strip():
                return
            # Non aggiungere se siamo dentro un commento
            if '%' in _clean_for_indent(text_before):
                # _clean_for_indent rimuove il commento, quindi se
                # contiene ancora | vuol dire che era nel commento
                pass

            # Calcola indentazione corrente
            prev_stripped = block.text().lstrip()
            base_indent = len(block.text()) - len(prev_stripped)
            indent_str = ' ' * base_indent

            # Conta { e } non chiusi nella riga
            line_clean = _clean_for_indent(text_before)
            n_open = line_clean.count('{') - line_clean.count('}')
            if n_open > 0:
                indent_str += '  ' * n_open

            cur.insertText('\n' + indent_str)
            self.setTextCursor(cur)

        QTimer.singleShot(250, _do)

    def reindent_document(self):
        """Reindenta TUTTO il documento secondo la struttura GNU LilyPond,
        usando ly.indent (lo stesso motore di Frescobaldi).
        Ritorna il numero di righe cambiate."""
        try:
            from ly.document import Document, Cursor
            from ly.indent import Indenter
        except ImportError:
            return 0

        text = self.toPlainText()
        cur = self.textCursor()
        pos = cur.position()

        try:
            doc = Document(text)
            lcur = Cursor(doc)
            lcur.select_all()
            ind = Indenter()
            ind.indent(lcur)
            new_text = doc.plaintext()
        except Exception as e:
            print(f"[REINDENT] errore: {e}")
            return 0

        if new_text == text:
            return 0

        # Conta righe cambiate
        old_lines = text.split('\n')
        new_lines = new_text.split('\n')
        n_changed = sum(1 for a, b in zip(old_lines, new_lines) if a != b)
        n_changed += abs(len(old_lines) - len(new_lines))

        # Sostituisci il contenuto (con beginEditBlock per undo unico)
        from PyQt6.QtGui import QTextCursor
        c = self.textCursor()
        c.beginEditBlock()
        c.select(QTextCursor.SelectionType.Document)
        c.insertText(new_text)
        c.endEditBlock()

        # Ripristina cursore
        new_pos = min(pos, len(new_text))
        c2 = self.textCursor()
        c2.setPosition(new_pos)
        self.setTextCursor(c2)
        return n_changed


    @staticmethod
    def _lily_col_to_char_index(text, col):
        """GNU LilyPond conta la posizione in BYTE (utf-8); Python indicizza in
        CARATTERI. Su righe che contengono accenti o simboli non-ASCII i due
        indici divergono e il cursore finisce spostato di una o piu' posizioni.
        Qui convertiamo l'offset in byte nell'indice di carattere corretto."""
        if col <= 0:
            return 0
        try:
            raw = text.encode('utf-8')
            if col <= len(raw):
                return len(raw[:col].decode('utf-8', errors='ignore'))
        except Exception:
            pass
        return min(col, len(text))

    def goto_line_column(self, line, col, token=""):
        block = self.document().findBlockByNumber(line)
        if block.isValid():
            text = block.text()
            if not text:
                cursor = self.textCursor()
                cursor.setPosition(block.position())
                self.setTextCursor(cursor)
                self.setFocus()
                return
                
            col = self._lily_col_to_char_index(text, col)
            col = max(0, min(col, len(text) - 1))
            # NB: si avanza sugli spazi solo se il punto esatto e' vuoto,
            # e MAI all'indietro: il cursore non deve saltare al token prima.
            while col < len(text) and text[col].isspace():
                col += 1
            if col >= len(text):
                col = len(text) - 1
                
            import re
            start_idx = col
            end_idx = col
            parola = ""
            
            pattern = r'"[^"]*"|\\[a-zA-Z]+|\\[0-9]|\\[<>!]|[-_^][>.^-_+!?]|[-_^]|[a-zA-Z0-9\',]+|.'
            for match in re.finditer(pattern, text):
                if match.start() <= col < match.end():
                    start_idx = match.start()
                    end_idx = match.end()
                    parola = match.group()
                    break
            
            comandi_composti = ["\\clef", "\\time", "\\key", "\\tempo", "\\instrumentName", "\\midiInstrument"]
            
            if parola in comandi_composti:
                temp_idx = end_idx
                while temp_idx < len(text) and text[temp_idx].isspace():
                    temp_idx += 1
                while temp_idx < len(text) and not text[temp_idx].isspace():
                    temp_idx += 1
                end_idx = temp_idx
                
            elif start_idx > 0:
                prev_text = text[:start_idx].rstrip()
                for cmd in comandi_composti:
                    if prev_text.endswith(cmd):
                        start_idx = prev_text.rfind(cmd)
                        break

            markup_commands = ["\\mark", "\\markup", "\\text", "\\tempo", "\\instrumentName", "\\dynamic", "_", "^", "-"]
            
            if parola.startswith('"') and parola.endswith('"'):
                start_idx += 1
                end_idx -= 1
            elif parola in markup_commands:
                match = re.search(r'("[^"]*"(?:\s*"[^"]*")*)', text[start_idx:start_idx+60])
                if match:
                    new_start = start_idx + match.start(1)
                    new_end = start_idx + match.end(1)
                    if match.group(1).count('"') == 2:
                        new_start += 1
                        new_end -= 1
                    start_idx = new_start
                    end_idx = new_end
                    
            cursor = self.textCursor()
            cursor.setPosition(block.position() + start_idx)
            self.setTextCursor(cursor)
            self.centerCursor()
            self.setFocus()

    def highlight_hover(self, line, col):
        from PyQt6.QtGui import QTextFormat, QTextCharFormat, QColor, QTextCursor
        from PyQt6.QtWidgets import QTextEdit
        
        cursor = QTextCursor(self.document())
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(QTextCursor.MoveOperation.Down, QTextCursor.MoveMode.MoveAnchor, line)
        
        block = cursor.block()
        testo_riga = block.text()
        
        if not testo_riga:
            self.clear_hover()
            return
            
        col = self._lily_col_to_char_index(testo_riga, col)
        col = max(0, min(col, len(testo_riga) - 1))
        while col < len(testo_riga) and testo_riga[col].isspace():
            col += 1
        if col >= len(testo_riga):
            col = len(testo_riga) - 1
            
        import re
        start_idx = col
        end_idx = col
        parola = ""
        
        pattern = r'"[^"]*"|\\[a-zA-Z]+|\\[0-9]|\\[<>!]|[-_^][>.^-_+!?]|[-_^]|[a-zA-Z0-9\',]+|.'
        for match in re.finditer(pattern, testo_riga):
            if match.start() <= col < match.end():
                start_idx = match.start()
                end_idx = match.end()
                parola = match.group()
                break
        
        comandi_composti = ["\\clef", "\\time", "\\key", "\\tempo", "\\instrumentName", "\\midiInstrument"]
        
        if parola in comandi_composti:
            temp_idx = end_idx
            while temp_idx < len(testo_riga) and testo_riga[temp_idx].isspace():
                temp_idx += 1
            while temp_idx < len(testo_riga) and not testo_riga[temp_idx].isspace():
                temp_idx += 1
            end_idx = temp_idx 
            
        elif start_idx > 0:
            prev_text = testo_riga[:start_idx].rstrip()
            for cmd in comandi_composti:
                if prev_text.endswith(cmd):
                    start_idx = prev_text.rfind(cmd)
                    break

        markup_commands = ["\\mark", "\\markup", "\\text", "\\tempo", "\\instrumentName", "\\dynamic", "_", "^", "-"]
        
        if parola.startswith('"') and parola.endswith('"'):
            start_idx += 1
            end_idx -= 1
        elif parola in markup_commands:
            match = re.search(r'("[^"]*"(?:\s*"[^"]*")*)', testo_riga[start_idx:start_idx+60])
            if match:
                new_start = start_idx + match.start(1)
                new_end = start_idx + match.end(1)
                if match.group(1).count('"') == 2:
                    new_start += 1
                    new_end -= 1
                start_idx = new_start
                end_idx = new_end
                
        cursor.setPosition(block.position() + start_idx)
        cursor.setPosition(block.position() + end_idx, QTextCursor.MoveMode.KeepAnchor)
        
        fmt = QTextCharFormat()
        fmt.setBackground(QColor("#3d5a80")) 
        
        selection = QTextEdit.ExtraSelection()
        selection.format = fmt
        selection.cursor = cursor
        
        self.hover_selection = selection
        self.update_extra_selections()

    def clear_hover(self):
        self.hover_selection = None
        self.update_extra_selections()
        
    def update_extra_selections(self):
        selections = []
        if hasattr(self, 'midi_selection') and self.midi_selection:
            selections.append(self.midi_selection)
        if hasattr(self, 'hover_selection') and self.hover_selection:
            selections.append(self.hover_selection)
        self.setExtraSelections(selections) 
        
    def search_and_highlight_word(self, word, target_file="", anchor_line=-1):
        import re
        from PyQt6.QtGui import QTextCursor
        
        if not word: return False
        
        clean_word = word.strip().strip(".,;:!()[]\"'")
        if not clean_word: return False
        
        cursor = self.textCursor()
        current_pos = cursor.position()
        text = self.toPlainText()
        
        exact_pattern = r'["\{]\s*' + re.escape(clean_word) + r'\s*["\}]'
        matches = list(re.finditer(exact_pattern, text, re.IGNORECASE))
        
        if not matches:
            fallback_pattern = r'\b' + re.escape(clean_word) + r'\b'
            matches = list(re.finditer(fallback_pattern, text, re.IGNORECASE))
            
        if matches:
            if len(matches) == 1:
                best_match = matches[0]
            elif anchor_line >= 0:
                # Il testo puo' ripetersi identico in piu' punti dello spartito
                # (ritornelli, indicazioni ricorrenti...). La posizione del
                # cursore non dice nulla su QUALE occorrenza corrisponde al
                # punto cliccato sul PDF; la riga della nota piu' vicina
                # (calcolata da GNU LilyPond stesso) invece si', quindi scegliamo
                # l'occorrenza sulla riga sorgente piu' vicina a quell'ancora.
                best_match = min(
                    matches,
                    key=lambda m: abs(text.count('\n', 0, m.start()) - anchor_line)
                )
            else:
                best_match = min(matches, key=lambda m: abs(m.start() - current_pos))
            if best_match.group().startswith(('"', '{')) and best_match.group().endswith(('"', '}')):
                cursor.setPosition(best_match.start() + 1)
                cursor.setPosition(best_match.end() - 1, QTextCursor.MoveMode.KeepAnchor)
            else:
                cursor.setPosition(best_match.start())
                cursor.setPosition(best_match.end(), QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cursor)
            self.ensureCursorVisible()
            return True
        return False
            
    def duplicate_text(self):
        """Duplica:
        - la selezione, se presente (mantenendo la selezione sull'originale);
        - altrimenti il blocco <...> che contiene il cursore;
        - altrimenti la parola/nota precedente al cursore."""
        import re
        cursor = self.textCursor()

        # --- 1) Selezione esplicita ---
        if cursor.hasSelection():
            sel_start = cursor.selectionStart()
            sel_end = cursor.selectionEnd()
            text_to_duplicate = cursor.selectedText().replace('\u2029', '\n')
            cursor.beginEditBlock()
            cursor.setPosition(sel_end)
            cursor.insertText(" " + text_to_duplicate)
            cursor.endEditBlock()
            # Ripristina la selezione ORIGINALE (non estenderla al testo aggiunto)
            cur = self.textCursor()
            cur.setPosition(sel_start)
            cur.setPosition(sel_end, QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(cur)
            return

        # --- 2) Blocco <...> che contiene o precede il cursore ---
        block_text = cursor.block().text()
        pos_in_block = cursor.positionInBlock()
        for m in re.finditer(r'<[^<>]*>', block_text):
            if m.start() < pos_in_block <= m.end():
                cursor.beginEditBlock()
                cursor.insertText(" " + m.group(0))
                cursor.endEditBlock()
                return

        # --- 3) Fallback: parola/nota precedente ---
        end_idx = pos_in_block
        while end_idx > 0 and block_text[end_idx - 1].isspace():
            end_idx -= 1
        start_idx = end_idx
        while start_idx > 0 and not block_text[start_idx - 1].isspace():
            start_idx -= 1
        if start_idx < end_idx:
            word = block_text[start_idx:end_idx]
            if pos_in_block == end_idx:
                # Se e' una nota GNU LilyPond (a, fs, bes, a'4, c\fermata...),
                # duplica SOLO il pitch base senza ottava ne' durata.
                m_note = re.match(r'^([a-g][a-z]*)', word)
                if m_note:
                    word = m_note.group(1)
                cursor.beginEditBlock()
                cursor.insertText(" " + word)
                cursor.endEditBlock()
            else:
                cursor.beginEditBlock()
                cursor.insertText(word + " ")
                cursor.endEditBlock()

    def match_brackets(self):
        extra_selections = []
        cursor = self.textCursor()
        pos = cursor.position()
        text = self.toPlainText()

        pairs = {'(': ')', '{': '}', '[': ']', '<': '>'}
        reverse_pairs = {v: k for k, v in pairs.items()}

        left_char = text[pos - 1] if pos > 0 else ''
        right_char = text[pos] if pos < len(text) else ''

        match_pos = -1
        bracket_pos = -1
        # reset: se non troviamo un match, gli highlight bracket vanno rimossi
        self._bracket_extra_selections = []

        if right_char in pairs or right_char in reverse_pairs:
            bracket_pos = pos
            match_pos = self.find_matching_bracket(text, bracket_pos, right_char, pairs, reverse_pairs)
        elif left_char in pairs or left_char in reverse_pairs:
            bracket_pos = pos - 1
            match_pos = self.find_matching_bracket(text, bracket_pos, left_char, pairs, reverse_pairs)

        if match_pos != -1:
            from PyQt6.QtWidgets import QTextEdit
            bracket_format = QTextCharFormat()
            bracket_format.setBackground(QColor("#4a4a4a"))
            bracket_format.setForeground(QColor("#ff7800"))
            bracket_format.setFontWeight(QFont.Weight.Bold)

            sel1 = QTextEdit.ExtraSelection()
            sel1.format = bracket_format
            sel1.cursor = self.textCursor()
            sel1.cursor.setPosition(bracket_pos)
            sel1.cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
            extra_selections.append(sel1)

            sel2 = QTextEdit.ExtraSelection()
            sel2.format = bracket_format
            sel2.cursor = self.textCursor()
            sel2.cursor.setPosition(match_pos)
            sel2.cursor.movePosition(QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor)
            extra_selections.append(sel2)

        self._bracket_extra_selections = extra_selections
        self._refresh_extra_selections()
    
    def toggle_comment(self):
        """Ctrl+K: selezione parziale in %{ %}; righe intere con %;
        senza selezione commenta dal cursore a fine riga."""
        from PyQt6.QtGui import QTextCursor
        import re
        cursor = self.textCursor()
        cursor.beginEditBlock()
        try:
            if cursor.hasSelection():
                doc = self.document()
                start_pos = cursor.selectionStart()
                end_pos = cursor.selectionEnd()
                selected = cursor.selectedText().replace("\u2029", "\n")
                if start_pos >= 2:
                    before = doc.toPlainText()[start_pos - 2:start_pos]
                    if before in ("^\\", "_\\", "-\\"):
                        start_pos -= 2
                        selected = before + selected
                start_block = doc.findBlock(start_pos)
                end_block = doc.findBlock(end_pos)
                full_lines = (
                    start_pos <= start_block.position()
                    + len(start_block.text())
                    - len(start_block.text().lstrip())
                    and end_pos >= end_block.position()
                    + len(end_block.text().rstrip()))
                if not full_lines:
                    stripped = selected.strip()
                    if stripped.startswith("%{") and stripped.endswith("%}"):
                        inner = stripped[2:-2]
                        if inner.startswith(" "):
                            inner = inner[1:]
                        if inner.endswith(" "):
                            inner = inner[:-1]
                        replacement = inner
                    else:
                        replacement = "%{ " + selected + " %}"
                    c = self.textCursor()
                    c.setPosition(start_pos)
                    c.setPosition(end_pos, QTextCursor.MoveMode.KeepAnchor)
                    c.insertText(replacement)
                    c.setPosition(start_pos)
                    c.setPosition(start_pos + len(replacement),
                                  QTextCursor.MoveMode.KeepAnchor)
                    self.setTextCursor(c)
                    return
                if end_pos == end_block.position() and end_block != start_block:
                    end_block = end_block.previous()
                blocks = []
                b = start_block
                while b.isValid():
                    blocks.append(b)
                    if b == end_block:
                        break
                    b = b.next()
                all_commented = True
                for b in blocks:
                    t = b.text()
                    if t.strip() and not re.match(r'^\s*%', t):
                        all_commented = False
                        break
                for b in reversed(blocks):
                    text = b.text()
                    if all_commented:
                        new_text = re.sub(r'^(\s*)%[ \t]?', r'\1', text)
                    elif text.strip() == '':
                        new_text = text
                    else:
                        new_text = re.sub(r'^(\s*)(.*)', r'\1% \2', text)
                    if new_text != text:
                        c = self.textCursor()
                        c.setPosition(b.position())
                        c.setPosition(b.position() + len(text),
                                       QTextCursor.MoveMode.KeepAnchor)
                        c.insertText(new_text)
                return
            pos = cursor.position()
            block = cursor.block()
            line_end = block.position() + len(block.text())
            tail = block.text()[pos - block.position():]
            c = self.textCursor()
            if tail.startswith("% "):
                c.setPosition(pos)
                c.setPosition(pos + 2, QTextCursor.MoveMode.KeepAnchor)
                c.insertText("")
            elif tail.startswith("%"):
                c.setPosition(pos)
                c.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
                c.insertText("")
            elif tail.strip() == "":
                c.setPosition(pos)
                c.insertText("% ")
            else:
                c.setPosition(pos)
                c.insertText("% ")
            c.setPosition(pos)
            self.setTextCursor(c)
        finally:
            cursor.endEditBlock()


    def _parse_two_markup_events(self):
        import re
        cursor = self.textCursor()
        if cursor.hasSelection() is False:
            return None
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        text = self.document().toPlainText()[start:end]
        pattern = re.compile(r'([\^_\-])\\markup\b')
        matches = list(pattern.finditer(text))
        if len(matches) != 2:
            return None
        events = []
        for match in matches:
            pos = match.end()
            while pos < len(text) and text[pos].isspace():
                pos += 1
            arg_start = pos
            if pos < len(text) and text[pos] == "{":
                depth = 0
                in_string = False
                escaped = False
                while pos < len(text):
                    ch = text[pos]
                    if in_string:
                        if escaped:
                            escaped = False
                        elif ch == "\\":
                            escaped = True
                        elif ch == '"':
                            in_string = False
                    elif ch == '"':
                        in_string = True
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            pos += 1
                            break
                    pos += 1
                if depth != 0:
                    return None
            elif pos < len(text) and text[pos] == "\\":
                pos += 1
                while pos < len(text) and (
                        text[pos].isalpha() or text[pos] == "-"):
                    pos += 1
                while pos < len(text) and text[pos].isspace():
                    pos += 1
                if pos < len(text) and text[pos] == "{":
                    depth = 0
                    while pos < len(text):
                        if text[pos] == "{":
                            depth += 1
                        elif text[pos] == "}":
                            depth -= 1
                            if depth == 0:
                                pos += 1
                                break
                        pos += 1
                    if depth != 0:
                        return None
                elif pos < len(text) and text[pos] == '"':
                    pos += 1
                    while pos < len(text) and text[pos] != '"':
                        pos += 1
                    if pos >= len(text):
                        return None
                    pos += 1
                else:
                    return None
            elif pos < len(text) and text[pos] == '"':
                pos += 1
                while pos < len(text) and text[pos] != '"':
                    pos += 1
                if pos >= len(text):
                    return None
                pos += 1
            else:
                return None
            events.append({
                "start": match.start(),
                "end": pos,
                "direction": match.group(1),
                "arg": text[arg_start:pos],
                "text": text[match.start():pos],
            })
        if text[events[0]["end"]:events[1]["start"]].strip():
            return None
        return start + events[0]["start"], start + events[1]["end"], events

    def _replace_selection_markup(self, start, end, replacement):
        from PyQt6.QtGui import QTextCursor
        cursor = self.textCursor()
        cursor.beginEditBlock()
        try:
            c = self.textCursor()
            c.setPosition(start)
            c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(replacement)
            c.setPosition(start)
            c.setPosition(start + len(replacement),
                          QTextCursor.MoveMode.KeepAnchor)
            self.setTextCursor(c)
        finally:
            cursor.endEditBlock()

    def merge_markup_column(self):
        parsed = self._parse_two_markup_events()
        if parsed is None:
            return False
        start, end, events = parsed
        lines = []
        for event in reversed(events):
            arg = event["arg"].strip()
            if arg.startswith("{") and arg.endswith("}"):
                content = arg[1:-1].strip()
            else:
                content = arg
            lines.append("  \\line {" + content + "}")
        replacement = (
            events[0]["direction"] + "\\markup \\left-column {\n"
            + "\n".join(lines) + "\n}")
        self._replace_selection_markup(start, end, replacement)
        return True

    def invert_markup_events(self):
        parsed = self._parse_two_markup_events()
        if parsed is None:
            return self._invert_column_lines()
        start, end, events = parsed
        replacement = events[1]["text"] + events[0]["text"]
        self._replace_selection_markup(start, end, replacement)
        return True

    def _invert_column_lines(self):
        import re
        cursor = self.textCursor()
        if cursor.hasSelection() is False:
            return False
        start = cursor.selectionStart()
        end = cursor.selectionEnd()
        text = self.document().toPlainText()[start:end]
        column = re.search(r'\\(?:left-)?column\s*\{', text)
        if column is None:
            return False
        lines = []
        for match in re.finditer(r'\\line\s*\{', text):
            pos = match.end()
            depth = 1
            in_string = False
            escaped = False
            while pos < len(text) and depth > 0:
                ch = text[pos]
                if in_string:
                    if escaped:
                        escaped = False
                    elif ch == "\\":
                        escaped = True
                    elif ch == '"':
                        in_string = False
                elif ch == '"':
                    in_string = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                pos += 1
            if depth != 0:
                return False
            lines.append((match.start(), pos, text[match.start():pos]))
        if len(lines) != 2:
            return False
        first, second = lines
        replacement = (
            text[:first[0]] + second[2]
            + text[first[1]:second[0]] + first[2]
            + text[second[1]:])
        markup = re.search(
            r'[\^_\-]\\markup\s+\\(?:left-)?column\s*\{', text)
        if markup is None:
            self._replace_selection_markup(start, end, replacement)
            return True
        pos = markup.end()
        depth = 1
        in_string = False
        escaped = False
        while pos < len(text) and depth > 0:
            ch = text[pos]
            if in_string:
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_string = False
            elif ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            return False
        segment = replacement[markup.start():pos]
        self._replace_selection_markup(
            start + markup.start(), start + pos, segment)
        return True

    def find_matching_bracket(self, text, start_pos, char, pairs, reverse_pairs):
        if char in pairs:
            target = pairs[char]
            count = 1
            for i in range(start_pos + 1, len(text)):
                if text[i] == char:
                    count += 1
                elif text[i] == target:
                    count -= 1
                    if count == 0:
                        return i
        elif char in reverse_pairs:
            target = reverse_pairs[char]
            count = 1
            for i in range(start_pos - 1, -1, -1):
                if text[i] == char:
                    count += 1
                elif text[i] == target:
                    count -= 1
                    if count == 0:
                        return i
        return -1