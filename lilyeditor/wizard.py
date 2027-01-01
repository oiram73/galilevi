from PyQt6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QLineEdit, QComboBox, QSpinBox, QDialogButtonBox,
                             QFormLayout, QGroupBox, QTabWidget, QWidget,
                             QCheckBox, QGridLayout, QListWidget, QListWidgetItem,
                             QPushButton, QAbstractItemView)
from PyQt6.QtCore import Qt


# Traduzione delle note naturali per lingua.
# Deve corrispondere a \\language "..." di GNU LilyPond.
LANG_NOTES = {
    "english":    {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "b"},
    "italiano":   {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "nederlands": {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "bes"},
    "deutsch":    {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "h"},
    "français":   {"c": "do",  "d": "ré",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "español":    {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "espanol":    {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "português":  {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "catalan":    {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "norsk":      {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "h"},
    "suomi":      {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "h"},
    "vlaams":     {"c": "do",  "d": "re",  "e": "mi",  "f": "fa",
                   "g": "sol", "a": "la",  "b": "si"},
    "svenska":    {"c": "c",   "d": "d",   "e": "e",   "f": "f",
                   "g": "g",   "a": "a",   "b": "h"},
}


def translate_notes(code, lang):
    """Sostituisce \\key <nota> e \\relative <nota> con i nomi
    localizzati in base a `lang`."""
    if lang == "english" or lang not in LANG_NOTES:
        return code
    m = LANG_NOTES[lang]
    import re as _re

    def _sub_key(mo):
        note = mo.group(1)
        return "\\key " + m.get(note, note)

    def _sub_rel(mo):
        note = mo.group(1)
        return "\\relative " + m.get(note, note)

    code = _re.sub(r"\\key\s+([a-g])\b", _sub_key, code)
    code = _re.sub(r"\\relative\s+([a-g])\b", _sub_rel, code)
    return code



# Catalogo strumenti: (etichetta, clef GNU LilyPond, tipo_template)
#   "standard" -> uno staff, 1 voce
#   "chitarra" -> staff treble_8, N voci + blocco `dita`
INSTRUMENT_CATALOG = [
    ("Archi", [
        ("Violino",      "treble",   "standard"),
        ("Viola",        "alto",     "standard"),
        ("Violoncello",  "bass",     "standard"),
        ("Contrabbasso", "bass",     "standard"),
    ]),
    ("Fiati", [
        ("Flauto",     "treble", "standard"),
        ("Clarinetto", "treble", "standard"),
        ("Tromba",     "treble", "standard"),
    ]),
    ("Tastiera", [
        ("Pianoforte", "treble", "piano"),
    ]),
    ("Voci", [
        ("Soprano", "treble",   "standard"),
        ("Alto",    "treble",   "standard"),
        ("Tenore",  "treble_8", "standard"),
        ("Basso",   "bass",     "standard"),
    ]),
    ("Altro", [
        ("Chitarra classica",  "treble_8", "chitarra"),
        ("Strumento generico", "treble",   "standard"),
    ]),
]

# Mapping label -> General MIDI instrument (nome GNU LilyPond).
# Usato per generare `midiInstrument` coerente con `instrumentName`.
# Riferimento GM: https://www.midi.org/specifications-old/item/gm-level-1-sound-set
MIDI_INSTRUMENTS = {
    "Violino":             "violin",
    "Viola":               "viola",
    "Violoncello":         "cello",
    "Contrabbasso":        "contrabass",
    "Flauto":              "flute",
    "Clarinetto":          "clarinet",
    "Tromba":              "trumpet",
    "Pianoforte":          "acoustic grand",
    "Soprano":             "choir aahs",
    "Alto":                "choir aahs",
    "Tenore":              "choir aahs",
    "Basso":               "choir aahs",
    "Chitarra classica":   "acoustic guitar (nylon)",
    "Strumento generico":  "acoustic grand",
}

def _gm_instrument(label):
    """General MIDI per una label del catalogo (fallback: pianoforte)."""
    return MIDI_INSTRUMENTS.get(label, "acoustic grand")


def _sanitize(name):
    """Nome variabile GNU LilyPond: parte minuscola, CamelCase interno."""
    parts = []
    for w in name.split():
        cleaned = "".join(c for c in w if c.isalnum())
        if cleaned:
            parts.append(cleaned.capitalize())
    joined = "".join(parts) or "Parte"
    return joined[0].lower() + joined[1:]


class ScoreWizardDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurazione assistita di un nuovo spartito – GalileVi")
        self.resize(850, 600)
        self.selected_parts = []  # dict: label, clef, template

        main_layout = QVBoxLayout(self)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        self.tab_titles = QWidget()
        self.init_titles_tab()
        self.tabs.addTab(self.tab_titles, "Titoli e Intestazioni")

        self.tab_parts = QWidget()
        self.init_parts_tab()
        self.tabs.addTab(self.tab_parts, "Parti e Voci")

        self.tab_settings = QWidget()
        self.init_settings_tab()
        self.tabs.addTab(self.tab_settings, "Impostazioni spartito")

        bottom_layout = QHBoxLayout()
        self.btn_clear = QLabel("🧹 Svuota campi")
        self.btn_clear.setStyleSheet("color: #aaa; cursor: pointer;")

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok
                                | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)

        bottom_layout.addWidget(self.btn_clear)
        bottom_layout.addStretch()
        bottom_layout.addWidget(btns)
        main_layout.addLayout(bottom_layout)

    # ---------------- TAB TITOLI (invariato) ----------------
    def init_titles_tab(self):
        layout = QGridLayout(self.tab_titles)
        form = QFormLayout()
        self.in_dedication = QLineEdit()
        self.in_title = QLineEdit("Nuovo Brano")
        self.in_subtitle = QLineEdit()
        self.in_subsubtitle = QLineEdit()
        self.in_meter = QLineEdit("Chitarra")
        self.in_composer = QLineEdit()
        self.in_arranger = QLineEdit()
        self.in_poet = QLineEdit()
        self.in_album = QLineEdit()
        self.in_opus = QLineEdit()
        self.in_copyright = QLineEdit()
        self.in_tagline = QLineEdit()

        form.addRow("Dedica:", self.in_dedication)
        form.addRow("Titolo:", self.in_title)
        form.addRow("Sottotitolo:", self.in_subtitle)
        form.addRow("Sotto-sottotitolo:", self.in_subsubtitle)
        form.addRow("Strumento:", self.in_meter)
        form.addRow("Compositore:", self.in_composer)
        form.addRow("Arrangiatore:", self.in_arranger)
        form.addRow("Paroliere:", self.in_poet)
        form.addRow("Brano:", self.in_album)
        form.addRow("Opera:", self.in_opus)
        form.addRow("Copyright:", self.in_copyright)
        form.addRow("Tagline:", self.in_tagline)

        layout.addLayout(form, 0, 0)

    # ---------------- TAB PARTI (NUOVO) ----------------
    def init_parts_tab(self):
        outer = QVBoxLayout(self.tab_parts)
        lists_row = QHBoxLayout()

        # ---- Lista sinistra: disponibili ----
        left = QVBoxLayout()
        left.addWidget(QLabel("Parti disponibili:"))
        self.available_list = QListWidget()
        for cat, instrs in INSTRUMENT_CATALOG:
            cat_item = QListWidgetItem(cat)
            cat_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            f = cat_item.font()
            f.setBold(True)
            cat_item.setFont(f)
            cat_item.setData(Qt.ItemDataRole.UserRole, None)
            self.available_list.addItem(cat_item)
            for label, clef, template in instrs:
                it = QListWidgetItem(f"    {label}")
                it.setData(Qt.ItemDataRole.UserRole, (label, clef, template))
                self.available_list.addItem(it)
        self.available_list.itemDoubleClicked.connect(lambda _: self._add_part())
        left.addWidget(self.available_list)

        btn_add = QPushButton("➕ Aggiungi")
        btn_add.clicked.connect(self._add_part)
        left.addWidget(btn_add)
        lists_row.addLayout(left, 1)

        # ---- Lista destra: spartito ----
        right = QVBoxLayout()
        right.addWidget(QLabel("Spartito:"))
        self.score_list = QListWidget()
        self.score_list.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection)
        right.addWidget(self.score_list)

        btn_row = QHBoxLayout()
        btn_remove = QPushButton("✗ Togli")
        btn_remove.clicked.connect(self._remove_part)
        btn_up = QPushButton("▲")
        btn_up.setFixedWidth(36)
        btn_up.clicked.connect(lambda: self._move_part(-1))
        btn_down = QPushButton("▼")
        btn_down.setFixedWidth(36)
        btn_down.clicked.connect(lambda: self._move_part(1))
        btn_row.addWidget(btn_remove)
        btn_row.addStretch()
        btn_row.addWidget(btn_up)
        btn_row.addWidget(btn_down)
        right.addLayout(btn_row)
        lists_row.addLayout(right, 1)

        outer.addLayout(lists_row)

        # ---- Voci polifoniche ----
        voices_row = QHBoxLayout()

        voices_row.addWidget(QLabel("Voci chitarra:"))
        self.in_voices = QSpinBox()
        self.in_voices.setRange(1, 4)
        self.in_voices.setValue(2)
        self.in_voices.valueChanged.connect(self._refresh_score_list)
        voices_row.addWidget(self.in_voices)

        voices_row.addSpacing(20)
        voices_row.addWidget(QLabel("Voci piano RH:"))
        self.in_piano_voices_rh = QSpinBox()
        self.in_piano_voices_rh.setRange(1, 4)
        self.in_piano_voices_rh.setValue(1)
        self.in_piano_voices_rh.valueChanged.connect(self._refresh_score_list)
        voices_row.addWidget(self.in_piano_voices_rh)

        voices_row.addSpacing(20)
        voices_row.addWidget(QLabel("Voci piano LH:"))
        self.in_piano_voices_lh = QSpinBox()
        self.in_piano_voices_lh.setRange(1, 4)
        self.in_piano_voices_lh.setValue(1)
        self.in_piano_voices_lh.valueChanged.connect(self._refresh_score_list)
        voices_row.addWidget(self.in_piano_voices_lh)

        voices_row.addStretch()
        outer.addLayout(voices_row)

    def _add_part(self):
        item = self.available_list.currentItem()
        if item is None:
            return
        data = item.data(Qt.ItemDataRole.UserRole)
        if data is None:
            return
        label, clef, template = data
        self.selected_parts.append(
            {"label": label, "clef": clef, "template": template})
        self._refresh_score_list()
        self.score_list.setCurrentRow(len(self.selected_parts) - 1)

    def _remove_part(self):
        row = self.score_list.currentRow()
        if row < 0:
            return
        del self.selected_parts[row]
        self._refresh_score_list()

    def _move_part(self, delta):
        row = self.score_list.currentRow()
        if row < 0:
            return
        new = row + delta
        if 0 <= new < len(self.selected_parts):
            self.selected_parts[row], self.selected_parts[new] = \
                self.selected_parts[new], self.selected_parts[row]
            self._refresh_score_list()
            self.score_list.setCurrentRow(new)

    def _refresh_score_list(self):
        self.score_list.clear()
        for p in self.selected_parts:
            label = p["label"]
            if p["template"] == "chitarra" and self.in_voices.value() > 1:
                label += f"  ({self.in_voices.value()} voci)"
            elif p["template"] == "piano":
                label += (f"  (RH {self.in_piano_voices_rh.value()}"
                          f", LH {self.in_piano_voices_lh.value()} voci)")
            self.score_list.addItem(label)

    # ---------------- TAB IMPOSTAZIONI (invariato) ----------------
    def init_settings_tab(self):
        layout = QVBoxLayout(self.tab_settings)
        group = QGroupBox("Parametri Musicali e di Compilazione")
        form = QFormLayout(group)

        self.in_key = QComboBox()
        self.in_key.addItems(["c \\major", "a \\minor", "g \\major",
                              "e \\minor", "d \\major", "b \\minor",
                              "f \\major", "d \\minor"])

        self.in_language = QComboBox()
        self.in_language.addItems([
            "english", "italiano", "nederlands", "deutsch", "français",
            "español", "português", "catalan", "norsk", "suomi",
            "vlaams", "espanol",
        ])
        self.in_language.setCurrentText("english")

        self.in_time = QLineEdit("4/4")
        self.in_tempo = QLineEdit("4 = 100")
        self.chk_midi = QCheckBox("Genera blocco MIDI integrato")
        self.chk_midi.setChecked(True)

        form.addRow("Tonalità:", self.in_key)
        form.addRow("Lingua delle note:", self.in_language)
        form.addRow("Indicazione di tempo:", self.in_time)
        form.addRow("Metronomo:", self.in_tempo)
        form.addRow("", self.chk_midi)
        layout.addWidget(group)

    # ---------------- GENERAZIONE ----------------
    def generate_lilypond_code(self):
        parts = self.selected_parts
        chitarra_voices = self.in_voices.value()
        piano_voices_rh = self.in_piano_voices_rh.value()
        piano_voices_lh = self.in_piano_voices_lh.value()
        voice_suffixes = ["One", "Two", "Three", "Four"]

        lang = self.in_language.currentText() or "english"
        code = "\\version \"2.24.0\"\n"
        code += f"\\language \"{lang}\"\n"
        code += "\\include \"gui.ly\"\n\n"

        # Blocco `dita` solo se c'e' almeno una chitarra
        if any(p["template"] == "chitarra" for p in parts):
            code += "dita = {\n"
            code += "  \\override StringNumber.add-stem-support = ##t\n"
            code += "  \\override StrokeFinger.avoid-slur = #'outside\n"
            code += "  \\override StrokeFinger.add-stem-support = ##t\n"
            code += "  \\override StrokeFinger.font-size = #-5\n"
            code += "  \\override StringNumber.staff-padding = #'1.5\n"
            code += "  \\override Staff.OttavaBracket.dash-period = #0.2\n"
            code += "  \\override StringNumber.bound-details.down.padding = #2\n"
            code += "  \\override Accidental.extra-offset = #'(0.25 . 0)\n"
            code += "  \\override Fingering.extra-offset = #'(0.25 . 0)\n"
            code += "  \\override Glissando.extra-offset = #'(-0.25 . 0)\n"
            code += "  \\override Glissando.bound-details.right.padding = #1.5\n"
            code += "  \\override Glissando.minimum-length = #5\n"
            code += "  \\override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods\n"
            code += "  \\override Glissando.thickness = #2\n"
            code += "  \\override Score.Arpeggio.X-offset = #'-1.5\n"
            code += "}\n\n"

        code += "\\paper {\n"
        code += "  #(set-paper-size \"a4\")\n"
        code += "  indent = 28\\mm\n"
        code += "}\n\n"

        code += "global = {\n"
        code += f"  \\key {self.in_key.currentText()}\n"
        code += f"  \\time {self.in_time.text()}\n"
        code += f"  \\tempo {self.in_tempo.text()}\n"
        code += "}\n\n"

        # Variabili musicali per ciascuna parte.
        # NOTA: GNU LilyPond NON accetta cifre nei nomi di variabili, uso lettere.
        import string
        letters = string.ascii_lowercase
        part_meta = []
        for idx, p in enumerate(parts):
            suffix = letters[idx] if idx < len(letters) else f"x{idx}"
            base = _sanitize(p["label"]) + suffix
            n_voices = chitarra_voices if p["template"] == "chitarra" else 1
            part_meta.append((base, n_voices, p))

            if p["template"] == "piano":
                # Grand staff: N voci per RH + N voci per LH
                for hand, clef_ref, n_h in (
                        ("RH", "c'", piano_voices_rh),
                        ("LH", "c",  piano_voices_lh)):
                    for v in range(n_h):
                        var = base + voice_suffixes[v] + hand
                        code += f"{var} = \\relative {clef_ref} {{\n"
                        code += "  \\global\n"
                        code += f"  % {p['label']} - {hand} voce {v + 1} - qui seguono le note\n"
                        code += "   \n"
                        code += "}\n\n"
            else:
                for v in range(n_voices):
                    var = base + voice_suffixes[v]
                    code += f"{var} = \\relative c' {{\n"
                    code += "  \\global\n"
                    if p["template"] == "chitarra":
                        code += "  \\dita\n"
                    code += f"  % {p['label']} - voce {v + 1} - qui seguono le note\n"
                    code += "   \n"
                    code += "}\n\n"

        # Score body (parti) — riutilizzato per layout e midi
        score_body = "  <<\n"
        for base, n_voices, p in part_meta:
            if p["template"] == "piano":
                score_body += "    \\new PianoStaff \\with {\n"
                score_body += f'      instrumentName = "{p["label"]}"\n'
                score_body += f'      midiInstrument = "{_gm_instrument(p["label"])}"\n'
                score_body += "    } <<\n"
                score_body += f'      \\new Staff {{ \\clef "{p["clef"]}" '
                if piano_voices_rh > 1:
                    refs_rh = " \\\\ ".join(
                        "\\" + base + voice_suffixes[v] + "RH"
                        for v in range(piano_voices_rh))
                    score_body += f"<< {refs_rh} >> }}\n"
                else:
                    score_body += f"\\{base}OneRH }}\n"
                score_body += '      \\new Staff { \\clef "bass" '
                if piano_voices_lh > 1:
                    refs_lh = " \\\\ ".join(
                        "\\" + base + voice_suffixes[v] + "LH"
                        for v in range(piano_voices_lh))
                    score_body += f"<< {refs_lh} >> }}\n"
                else:
                    score_body += f"\\{base}OneLH }}\n"
                score_body += "    >>\n"
            else:
                score_body += "    \\new Staff \\with {\n"
                score_body += f'      instrumentName = "{p["label"]}"\n'
                score_body += f'      midiInstrument = "{_gm_instrument(p["label"])}"\n'
                score_body += "    } {\n"
                score_body += f'      \\clef "{p["clef"]}"\n'
                if n_voices > 1:
                    refs = " \\\\ ".join("\\" + base + voice_suffixes[v]
                                         for v in range(n_voices))
                    score_body += f"      << {refs} >>\n"
                else:
                    score_body += f"      \\{base}One\n"
                score_body += "    }\n"
        score_body += "  >>\n"

        # --- Primo score: layout + header (il PDF mantiene i repeat) ---
        code += "\\score {\n"
        code += score_body
        code += "  \\layout { }\n"
        code += "  \\header {\n"
        fields = [
            ("dedication", self.in_dedication.text()),
            ("title",      self.in_title.text()),
            ("subtitle",   self.in_subtitle.text()),
            ("subsubtitle",self.in_subsubtitle.text()),
            ("meter",      self.in_meter.text()),
            ("composer",   self.in_composer.text()),
            ("arranger",   self.in_arranger.text()),
            ("poet",       self.in_poet.text()),
            ("album",      self.in_album.text()),
            ("opus",       self.in_opus.text()),
            ("copyright",  self.in_copyright.text()),
            ("tagline",    self.in_tagline.text()),
        ]
        for key, val in fields:
            if val.strip():
                code += f'    {key} = "{val}"\n'
            elif key == "tagline":
                code += "    tagline = ##f\n"
        code += "  }\n"
        code += "}\n"

        # --- Secondo score: solo MIDI con unfoldRepeats ---
        if self.chk_midi.isChecked():
            code += "\n% Il blocco midi con unfoldRepeats serve per far\n"
            code += "% suonare i repeat volta nel file MIDI generato.\n"
            code += "\\score {\n"
            code += "  \\new Voice {\n"
            code += "    \\unfoldRepeats \\new StaffGroup\n"
            for line in score_body.rstrip("\n").split("\n"):
                code += "    " + line + "\n"
            code += "  }\n"
            code += "  \\midi {\n"
            code += f"    \\tempo {self.in_tempo.text()}\n"
            code += "  }\n"
            code += "}\n"

        # Traduzione delle note nella lingua scelta
        code = translate_notes(code, self.in_language.currentText() or "english")
        return code
