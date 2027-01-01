"""Trasposizione di note in un file GNU LilyPond."""

import os
import re
from ly.pitch import pitchReader, Pitch
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QRadioButton,
    QComboBox, QSpinBox, QButtonGroup, QDialogButtonBox,
)
from PyQt6.QtGui import QTextCursor


_STEP_SEMITONES = [0, 2, 4, 5, 7, 9, 11]

_SUPPORTED_LANGS = (
    "nederlands", "english", "deutsch", "italiano", "espanol",
    "francais", "portugues", "catalan", "norsk", "suomi",
    "vlaams", "svenska",
)

# Comandi dopo i quali la "nota" non va trasposta (e' config)
_SKIP_COMMANDS = (
    "\\key", "\\relative", "\\absolute", "\\fixed",
    "\\clef", "\\time", "\\tempo", "\\partial",
    "\\bar", "\\mark", "\\tuplet", "\\times",
)


def _get_language(text):
    m = re.search(r'\\language\s+"([^"]+)"', text)
    if m:
        lang = m.group(1).lower()
        if lang in _SUPPORTED_LANGS:
            return lang
    return "nederlands"


def _parse_note_token(tok, reader):
    i = len(tok)
    up = down = 0
    # Prima strippa la durata (numeri e punti), es. "ef'2." -> "ef'"
    while i > 0 and tok[i - 1] in "0123456789.":
        i -= 1
    # Poi strippa gli apici/virgole
    while i > 0 and tok[i - 1] in "',":
        if tok[i - 1] == "'":
            up += 1
        else:
            down += 1
        i -= 1
    base = tok[:i]
    result = reader(base)
    if result is False:
        return None
    note, alter = result
    alter_2x = int(round(alter * 2))
    return (note, alter_2x, up - down)


def _format_note(note, alter_2x, octave, lang):
    p = Pitch()
    p.note = note
    p.alter = alter_2x * 0.5
    p.octave = octave
    return p.output(lang)


def _abs_semitones(note, alter_2x, octave):
    return _STEP_SEMITONES[note] + alter_2x + 12 * octave


# Semitoni naturali della scala maggiore (C=0, D=2, E=4, F=5, G=7, A=9, B=11)
_NATURAL_SEMITONES = [0, 2, 4, 5, 7, 9, 11]

# Tabella (gradi, qualità) -> semitoni.
# gradi: 1=seconda, 2=terza, 3=quarta, 4=quinta, 5=sesta, 6=settima, 7=ottava
# qualità: "mag", "min", "giu", "dim", "aug"
_INTERVAL_SEMITONES = {
    (1, "mag"): 2, (1, "min"): 1, (1, "dim"): 0, (1, "aug"): 3,
    (2, "mag"): 4, (2, "min"): 3, (2, "dim"): 2, (2, "aug"): 5,
    (3, "giu"): 5, (3, "dim"): 4, (3, "aug"): 6,
    (4, "giu"): 7, (4, "dim"): 6, (4, "aug"): 8,
    (5, "mag"): 9, (5, "min"): 8, (5, "dim"): 7, (5, "aug"): 10,
    (6, "mag"): 11, (6, "min"): 10, (6, "dim"): 9, (6, "aug"): 12,
    (7, "giu"): 12, (7, "dim"): 11, (7, "aug"): 13,
}


def get_interval_semitones(gradi, qualita):
    """Ritorna il numero di semitoni per (gradi, qualità). None se invalido."""
    return _INTERVAL_SEMITONES.get((int(gradi), qualita))


def _transpose_with_interval(note, alter_2x, orig_oct, delta_d, delta_sem):
    """Traspone una nota di delta_d gradi diatonici e delta_sem semitoni.
    Calcola l'alterazione necessaria per la nuova lettera.
    Ritorna (new_note, new_alter_2x, new_oct) o None se l'alterazione
    risultante sarebbe oltre il doppio diesis/bemolle."""
    orig_sem = _NATURAL_SEMITONES[note] + alter_2x + 12 * orig_oct
    target_sem = orig_sem + delta_sem

    candidates = []
    for dd_offset in (0, 1, -1):
        dd = delta_d + dd_offset
        raw = note + dd
        new_note = raw % 7
        new_oct = orig_oct + raw // 7
        nat_sem_new = _NATURAL_SEMITONES[new_note] + 12 * new_oct
        alter_needed = target_sem - nat_sem_new
        if -2 <= alter_needed <= 2:
            candidates.append((abs(alter_needed), abs(dd_offset), new_note, alter_needed, new_oct))

    if not candidates:
        return None

    candidates.sort(key=lambda x: (x[0], x[1]))
    _, _, new_note, alter_needed, new_oct = candidates[0]
    return (new_note, alter_needed, new_oct)


def _choose_delta_d(delta_sem):
    """Sceglie il delta diatonico globale per una trasposizione cromatica.
    Mantiene il rapporto diatonico originale (es. c4 d e f -1sem -> b4 cs ds e)."""
    if delta_sem == 0:
        return 0
    if delta_sem == 1:
        return 0
    if delta_sem == -1:
        return -1
    return int(round(delta_sem * 7 / 12))


def _find_note_for_semitones(abs_sem, prefer_alter_2x=0, prefer_direction=0):
    """Trova la scrittura enarmonica per un semitono assoluto.

    prefer_direction: 0 = nessuna preferenza, >0 = preferisci i diesis,
                      <0 = preferisci i bemolli. Usato solo come tie-breaker.
    """
    candidates = []
    for n in range(7):
        for a_2x in (-2, -1, 0, 1, 2):
            remainder = abs_sem - _STEP_SEMITONES[n] - a_2x
            if remainder % 12 == 0:
                o = remainder // 12
                if -9 <= o <= 9:
                    candidates.append((n, a_2x, o))
    if not candidates:
        return None

    def score(c):
        n, a_2x, o = c
        # Priorità assoluta: il naturale (0) vince sempre.
        if a_2x == 0:
            base = 0.0
        elif a_2x == prefer_alter_2x:
            base = 1.0
        else:
            base = 2.0 + abs(a_2x - prefer_alter_2x)
        # Tie-breaker: se trasponiamo in giù, penalizza i diesis;
        # se trasponiamo in su, penalizza i bemolli.
        if prefer_direction < 0 and a_2x > 0:
            base += 0.1
        elif prefer_direction > 0 and a_2x < 0:
            base += 0.1
        return base

    candidates.sort(key=score)
    return candidates[0]


def _get_voice_span(text, voice_name):
    pat = re.compile(
        r"(" + re.escape(voice_name) + r"\s*=[^\n{]*)\{", re.MULTILINE)
    m = pat.search(text)
    if not m:
        return None
    header = m.group(0)
    bo = text.index("{", m.start())
    depth = 1
    pos = bo + 1
    while pos < len(text) and depth > 0:
        if text[pos] == "{":
            depth += 1
        elif text[pos] == "}":
            depth -= 1
        pos += 1
    bc = pos - 1
    m_rel = re.search(r'\\relative\s+([a-h][\',]*)', header)
    if m_rel:
        return ("relative", m_rel.group(1), bo + 1, bc)
    return ("absolute", None, bo + 1, bc)


def _relative_base_octave(base_tok):
    marks = base_tok[1:]
    up = marks.count("'")
    down = marks.count(",")
    return 3 + up - down



def _find_notes_in_range(text, start_abs, end_abs, reader):
    from ly.lex import state
    result = []
    note_pat = re.compile(r"[a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?[',]*\d*\.*")
    s = state("lilypond")
    prev_cmd = None
    for tok in s.tokens(text):
        tname = type(tok).__name__
        if tname == "Command":
            prev_cmd = str(tok)
            continue
        if tname in ("Space", "LineComment", "BlockComment"):
            continue
        if tname == "Note":
            pos = tok.pos
            if pos < start_abs or pos >= end_abs:
                prev_cmd = None
                continue
            # Salta se è parte di un comando spezzato (es. \arpeggio_
            # emette Unparsed '\\' + Note 'arpeggio' + Direction '_'):
            # la 'a' di 'arpeggio' non deve essere trattata come nota.
            if pos > 0 and text[pos - 1] == "\\":
                prev_cmd = None
                continue
            if prev_cmd in _SKIP_COMMANDS:
                prev_cmd = None
                continue
            m2 = note_pat.match(text, pos)
            if not m2:
                prev_cmd = None
                continue
            token = m2.group(0)
            parsed = _parse_note_token(token, reader)
            if parsed is not None:
                result.append((pos, m2.end(), token, parsed))
            prev_cmd = None
            continue
        prev_cmd = None
    return result


def _transpose_absolute_voice(notes, delta_sem, lang):
    delta_d = _choose_delta_d(delta_sem)
    edits = []
    for nstart, nend, tok, (note, alter_2x, octave) in notes:
        r = _transpose_with_interval(note, alter_2x, octave, delta_d, delta_sem)
        if r is None:
            continue
        n, a_2x, o = r
        new_tok = _format_note(n, a_2x, o, lang)
        if new_tok != tok:
            edits.append((nstart, nend, new_tok))
    return edits


def _transpose_absolute_voice_diatonic(notes, delta_d, delta_sem, lang):
    """Trasposizione diatonica per voci in modalità absolute (o fallback)."""
    edits = []
    for nstart, nend, tok, (note, alter_2x, octave) in notes:
        r = _transpose_with_interval(note, alter_2x, octave, delta_d, delta_sem)
        if r is None:
            continue
        n, a_2x, o = r
        new_tok = _format_note(n, a_2x, o, lang)
        if new_tok != tok:
            edits.append((nstart, nend, new_tok))
    return edits


def _transpose_relative_voice(base_tok, notes, delta_sem, lang, reader):
    """Trasposizione di una voce in modalita' relative.
    Usa Pitch.makeAbsolute/makeRelative di python-ly per le ottave."""
    base_parsed = _parse_note_token(base_tok, reader)
    if base_parsed is None:
        return []
    base_note, base_alter_2x, base_marks = base_parsed
    base_pitch_abs = Pitch(base_note, base_alter_2x * 0.5, 3 + base_marks)

    delta_d = _choose_delta_d(delta_sem)

    edits = []
    prev_orig_pitch = base_pitch_abs
    prev_transp_pitch = base_pitch_abs
    is_first = True
    for nstart, nend, tok, (note, alter_2x, marks) in notes:
        # 1) Ottava assoluta dell'originale
        p_orig = Pitch(note, alter_2x * 0.5, marks)
        p_orig.makeAbsolute(prev_orig_pitch)
        orig_abs_oct = p_orig.octave

        # 2) Trasponi in assoluto
        r = _transpose_with_interval(note, alter_2x, orig_abs_oct, delta_d, delta_sem)
        if r is None:
            prev_orig_pitch = p_orig
            prev_transp_pitch = Pitch(note, alter_2x * 0.5, orig_abs_oct)
            is_first = False
            continue
        new_note, new_alter_2x, new_oct = r

        # 3) Marks relativi al trasposto precedente
        p_transp_abs = Pitch(new_note, new_alter_2x * 0.5, new_oct)
        p_transp_rel = p_transp_abs.copy()
        p_transp_rel.makeRelative(prev_transp_pitch)
        marks_val = p_transp_rel.octave
        marks_str = ("'" * marks_val) if marks_val > 0 else ("," * (-marks_val))

        m_dur = re.search(r'\d[\d.]*$', tok)
        dur_str = m_dur.group(0) if m_dur else ""
        pitch_only = _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")
        m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
        if m_p:
            new_tok = m_p.group(1) + marks_str + dur_str
            if new_tok != tok:
                edits.append((nstart, nend, new_tok))

        # Aggiorna prev
        prev_orig_pitch = p_orig
        prev_transp_pitch = p_transp_abs
        is_first = False
    return edits


def _transpose_relative_voice_diatonic(base_tok, notes, delta_d, lang, reader, quality=None):
    """Come _transpose_relative_voice ma con delta diatonico (gradi).
    Se quality è specificata, calcola l'alterazione per far suonare la nota
    alla distanza corretta in semitoni; altrimenti mantiene l'alterazione."""
    base_parsed = _parse_note_token(base_tok, reader)
    if base_parsed is None:
        return []
    base_note, base_alter_2x, base_marks = base_parsed
    base_pitch_abs = Pitch(base_note, base_alter_2x * 0.5, 3 + base_marks)

    # Calcola delta_sem se quality fornita
    delta_sem = None
    if quality is not None:
        gradi = abs(delta_d)
        sem_base = get_interval_semitones(gradi, quality)
        if sem_base is None:
            sem_base = 0
        delta_sem = sem_base if delta_d >= 0 else -sem_base

    edits = []
    prev_orig_pitch = base_pitch_abs
    prev_transp_pitch = base_pitch_abs
    for nstart, nend, tok, (note, alter_2x, marks) in notes:
        p_orig = Pitch(note, alter_2x * 0.5, marks)
        p_orig.makeAbsolute(prev_orig_pitch)
        orig_abs_oct = p_orig.octave

        if delta_sem is None:
            raw = note + delta_d
            new_note = raw % 7
            new_alter_2x = alter_2x
            new_oct = orig_abs_oct + raw // 7
        else:
            r = _transpose_with_interval(note, alter_2x, orig_abs_oct, delta_d, delta_sem)
            if r is None:
                new_note, new_alter_2x, new_oct = note, alter_2x, orig_abs_oct
            else:
                new_note, new_alter_2x, new_oct = r

        p_transp_abs = Pitch(new_note, new_alter_2x * 0.5, new_oct)
        p_transp_rel = p_transp_abs.copy()
        p_transp_rel.makeRelative(prev_transp_pitch)
        marks_val = p_transp_rel.octave
        marks_str = ("'" * marks_val) if marks_val > 0 else ("," * (-marks_val))
        m_dur = re.search(r"\d[\d.]*$", tok)
        dur_str = m_dur.group(0) if m_dur else ""
        pitch_only = _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")
        m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
        if m_p:
            new_tok = m_p.group(1) + marks_str + dur_str
            if new_tok != tok:
                edits.append((nstart, nend, new_tok))
        prev_orig_pitch = p_orig
        prev_transp_pitch = p_transp_abs
    return edits


def _find_key_note_ranges(text, reader):
    """Trova (nstart, nend, tok, parsed) di ogni nota dentro \\key <nota>."""
    result = []
    pat = re.compile(r"\\key\s+([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)")
    for m in pat.finditer(text):
        tok = m.group(1)
        nstart = m.start(1)
        nend = m.end(1)
        parsed = _parse_note_token(tok, reader)
        if parsed is not None:
            result.append((nstart, nend, tok, parsed))
    return result


def _transpose_key_note_semitones(parsed, delta_sem, lang):
    note, alter_2x, _ = parsed
    abs_sem = _abs_semitones(note, alter_2x, 4)
    new_abs = abs_sem + delta_sem
    result = _find_note_for_semitones(new_abs, prefer_alter_2x=alter_2x, prefer_direction=delta_sem)
    if result is None:
        return None
    new_note, new_alter_2x, _ = result
    return _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")


def _transpose_key_note_diatonic(parsed, delta_d, lang, quality=None):
    note, alter_2x, _ = parsed
    if quality is None:
        new_note = (note + delta_d) % 7
        return _format_note(new_note, alter_2x, 0, lang).rstrip("',")
    # Con quality: calcola l'alterazione
    gradi = abs(delta_d)
    sem_base = get_interval_semitones(gradi, quality) or 0
    delta_sem = sem_base if delta_d >= 0 else -sem_base
    r = _transpose_with_interval(note, alter_2x, 4, delta_d, delta_sem)
    if r is None:
        new_note = (note + delta_d) % 7
        return _format_note(new_note, alter_2x, 0, lang).rstrip("',")
    new_note, new_alter_2x, _ = r
    return _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")


def _find_all_voices(text):
    """Trova tutti i blocchi voce (nome = ... { ... }) a livello top.
    Ritorna lista di (name, mode, base_tok, start_abs, end_abs)."""
    result = []
    pat = re.compile(
        r"^([a-zA-Z][a-zA-Z0-9_]*)\s*=\s*([^{]*)\{",
        re.MULTILINE)
    for m in pat.finditer(text):
        name = m.group(1)
        prefix = m.group(2)
        if name in ("dita", "global", "header", "paper", "layout", "midi"):
            continue
        m_rel = re.search(r'\\relative\s+([a-h][\',]*)', prefix)
        if m_rel:
            mode = "relative"
            base_tok = m_rel.group(1)
        else:
            mode = "absolute"
            base_tok = None
        bo = text.index("{", m.start())
        depth = 1
        pos = bo + 1
        while pos < len(text) and depth > 0:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        bc = pos - 1
        result.append((name, mode, base_tok, bo + 1, bc))
    return result


def _apply_edits(ed, edits, status_bar):
    """Applica gli edit in ordine decrescente di offset e mantiene la selezione."""
    if not edits:
        status_bar.showMessage("Nessuna modifica applicata.", 3000)
        return
    edits.sort(key=lambda x: -x[0])
    cursor = ed.textCursor()
    
    has_sel = cursor.hasSelection()
    sel_start = cursor.selectionStart()
    sel_end = cursor.selectionEnd()
    
    # Calcola i nuovi offset della selezione (basandosi sulle posizioni originali)
    if has_sel:
        for nstart, nend, new_tok in edits:
            delta = len(new_tok) - (nend - nstart)
            if nstart < sel_start:
                sel_start += delta
                sel_end += delta
            elif nstart < sel_end:
                sel_end += delta
                
    cursor.beginEditBlock()
    try:
        for nstart, nend, new_tok in edits:
            c = QTextCursor(ed.document())
            c.setPosition(nstart)
            c.setPosition(nend, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(new_tok)
    finally:
        cursor.endEditBlock()
        
    if has_sel:
        cursor.setPosition(sel_start)
        cursor.setPosition(sel_end, QTextCursor.MoveMode.KeepAnchor)
        ed.setTextCursor(cursor)
        
    status_bar.showMessage(f"Trasposte {len(edits)} note.", 4000)


def _transpose_relative_voice_subset(base_tok, notes, delta_sem, start_abs, end_abs, lang, reader):
    """Come _transpose_relative_voice, ma traspone solo le note nella selezione,
    ricalcolando i marks di tutta la voce per mantenere le altezze assolute."""
    base_parsed = _parse_note_token(base_tok, reader)
    if base_parsed is None: return []
    base_note, base_alter_2x, base_marks = base_parsed
    base_pitch_abs = Pitch(base_note, base_alter_2x * 0.5, 3 + base_marks)

    edits = []
    prev_orig_pitch = base_pitch_abs
    prev_transp_pitch = base_pitch_abs

    for nstart, nend, tok, (note, alter_2x, marks) in notes:
        p_orig = Pitch(note, alter_2x * 0.5, marks)
        p_orig.makeAbsolute(prev_orig_pitch)
        orig_abs_oct = p_orig.octave

        if start_abs <= nstart < end_abs:
            delta_d = _choose_delta_d(delta_sem)
            result = _transpose_with_interval(note, alter_2x, orig_abs_oct, delta_d, delta_sem)
            if result is None:
                new_note, new_alter_2x, new_oct = note, alter_2x, orig_abs_oct
            else:
                new_note, new_alter_2x, new_oct = result
        else:
            new_note, new_alter_2x, new_oct = note, alter_2x, orig_abs_oct

        p_transp_abs = Pitch(new_note, new_alter_2x * 0.5, new_oct)
        p_transp_rel = p_transp_abs.copy()
        p_transp_rel.makeRelative(prev_transp_pitch)
        marks_val = p_transp_rel.octave
        marks_str = ("'" * marks_val) if marks_val > 0 else ("," * (-marks_val))

        m_dur = re.search(r'\d[\d.]*$', tok)
        dur_str = m_dur.group(0) if m_dur else ""
        pitch_only = _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")
        m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
        if m_p:
            new_tok = m_p.group(1) + marks_str + dur_str
            if new_tok != tok:
                edits.append((nstart, nend, new_tok))

        prev_orig_pitch = p_orig
        prev_transp_pitch = p_transp_abs
    return edits


def _transpose_relative_voice_subset_diatonic(base_tok, notes, delta_d, start_abs, end_abs, lang, reader, quality=None):
    """Come _transpose_relative_voice_diatonic, ma solo per la selezione."""
    base_parsed = _parse_note_token(base_tok, reader)
    if base_parsed is None: return []
    base_note, base_alter_2x, base_marks = base_parsed
    base_pitch_abs = Pitch(base_note, base_alter_2x * 0.5, 3 + base_marks)

    # Calcola delta_sem se quality fornita
    delta_sem = None
    if quality is not None:
        gradi = abs(delta_d)
        sem_base = get_interval_semitones(gradi, quality)
        if sem_base is None:
            sem_base = 0
        delta_sem = sem_base if delta_d >= 0 else -sem_base

    edits = []
    prev_orig_pitch = base_pitch_abs
    prev_transp_pitch = base_pitch_abs

    for nstart, nend, tok, (note, alter_2x, marks) in notes:
        p_orig = Pitch(note, alter_2x * 0.5, marks)
        p_orig.makeAbsolute(prev_orig_pitch)
        orig_abs_oct = p_orig.octave

        if start_abs <= nstart < end_abs:
            if delta_sem is None:
                raw = note + delta_d
                new_note = raw % 7
                new_alter_2x = alter_2x
                new_oct = orig_abs_oct + raw // 7
            else:
                r = _transpose_with_interval(note, alter_2x, orig_abs_oct, delta_d, delta_sem)
                if r is None:
                    new_note, new_alter_2x, new_oct = note, alter_2x, orig_abs_oct
                else:
                    new_note, new_alter_2x, new_oct = r
        else:
            new_note, new_alter_2x, new_oct = note, alter_2x, orig_abs_oct

        p_transp_abs = Pitch(new_note, new_alter_2x * 0.5, new_oct)
        p_transp_rel = p_transp_abs.copy()
        p_transp_rel.makeRelative(prev_transp_pitch)
        marks_val = p_transp_rel.octave
        marks_str = ("'" * marks_val) if marks_val > 0 else ("," * (-marks_val))

        m_dur = re.search(r'\d[\d.]*$', tok)
        dur_str = m_dur.group(0) if m_dur else ""
        pitch_only = _format_note(new_note, new_alter_2x, 0, lang).rstrip("',")
        m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
        if m_p:
            new_tok = m_p.group(1) + marks_str + dur_str
            if new_tok != tok:
                edits.append((nstart, nend, new_tok))

        prev_orig_pitch = p_orig
        prev_transp_pitch = p_transp_abs
    return edits


def _transpose_voice(voice_notes, mode, base_tok, delta_sem, lang, reader):
    """Trasponi una voce a seconda della modalita'."""
    if mode == "relative":
        return _transpose_relative_voice(
            base_tok, voice_notes, delta_sem, lang, reader)
    return _transpose_absolute_voice(voice_notes, delta_sem, lang)


def transpose_dialog(parent, ed, status_bar):
    from .ly_parser import parse_text
    text = ed.toPlainText()
    cursor = ed.textCursor()
    has_selection = cursor.hasSelection()

    dlg = QDialog(parent)
    dlg.setWindowTitle("Trasponi")
    dlg.resize(440, 400)
    layout = QVBoxLayout(dlg)

    layout.addWidget(QLabel("<b>Ambito:</b>"))
    rb_sel = QRadioButton("Selezione corrente")
    rb_voice = QRadioButton("Voce corrente (cursore)")
    rb_allvoices = QRadioButton("Tutte le voci")
    rb_all = QRadioButton("Tutto il file (incl. \\key, \\relative)")
    if has_selection:
        rb_sel.setChecked(True)
    else:
        rb_sel.setEnabled(False)
        rb_voice.setChecked(True)
    grp = QButtonGroup(dlg)
    grp.addButton(rb_sel)
    grp.addButton(rb_voice)
    grp.addButton(rb_allvoices)
    grp.addButton(rb_all)
    layout.addWidget(rb_sel)
    layout.addWidget(rb_voice)
    layout.addWidget(rb_allvoices)
    layout.addWidget(rb_all)

    layout.addSpacing(10)
    layout.addWidget(QLabel("<b>Tipo:</b>"))
    type_combo = QComboBox()
    type_combo.addItem("Semitoni (cromatico)", "semitone")
    type_combo.addItem("Toni (2 semitoni)", "tone")
    type_combo.addItem("Intervallo diatonico (mantieni alterazione)", "diatonic")
    layout.addWidget(type_combo)

    interval_combo = QComboBox()
    for gradi, label in [
            (1, "Seconda"), (2, "Terza"), (3, "Quarta"),
            (4, "Quinta"), (5, "Sesta"), (6, "Settima"), (7, "Ottava")]:
        interval_combo.addItem(label, gradi)
    interval_combo.setVisible(False)
    layout.addWidget(interval_combo)

    quality_combo = QComboBox()
    quality_combo.setVisible(False)
    layout.addWidget(quality_combo)

    def _quality_options_for_gradi(gradi):
        # 2a, 3a, 6a, 7a: mag/min/dim/aug
        # 4a, 5a, 8a: giu/dim/aug
        if gradi in (1, 2, 5, 6):
            return [("Maggiore", "mag"), ("Minore", "min"),
                    ("Diminuita", "dim"), ("Aumentata", "aug")]
        else:
            return [("Giusta", "giu"),
                    ("Diminuita", "dim"), ("Aumentata", "aug")]

    def _popola_quality_combo():
        current = quality_combo.currentData()
        quality_combo.blockSignals(True)
        quality_combo.clear()
        gradi = interval_combo.currentData() or 1
        for label, val in _quality_options_for_gradi(gradi):
            quality_combo.addItem(label, val)
        # ripristina se possibile
        if current is not None:
            for i in range(quality_combo.count()):
                if quality_combo.itemData(i) == current:
                    quality_combo.setCurrentIndex(i)
                    break
        quality_combo.blockSignals(False)

    def _on_type_changed(_):
        visible = type_combo.currentData() == "diatonic"
        interval_combo.setVisible(visible)
        quality_combo.setVisible(visible)
        if visible:
            _popola_quality_combo()
    type_combo.currentIndexChanged.connect(_on_type_changed)
    interval_combo.currentIndexChanged.connect(_popola_quality_combo)

    qty_row = QHBoxLayout()
    qty_row.addWidget(QLabel("Quantità:"))
    qty_spin = QSpinBox()
    qty_spin.setRange(1, 12)
    qty_spin.setValue(1)
    qty_row.addWidget(qty_spin)
    direction_combo = QComboBox()
    direction_combo.addItem("Su", 1)
    direction_combo.addItem("Giù", -1)
    qty_row.addWidget(direction_combo)
    qty_row.addStretch()
    layout.addLayout(qty_row)

    preview_label = QLabel("")
    preview_label.setStyleSheet("color: #888; font-family: monospace;")
    layout.addWidget(preview_label)

    def _update_preview():
        kind = type_combo.currentData()
        d = direction_combo.currentData()
        if kind == "semitone":
            preview_label.setText(
                f"Shift cromatico: {qty_spin.value() * d:+d} semitoni")
        elif kind == "tone":
            preview_label.setText(
                f"Shift cromatico: {qty_spin.value() * 2 * d:+d} semitoni")
        elif kind == "diatonic":
            n = interval_combo.currentData() or 1
            qual = quality_combo.currentData() or "?"
            sem = get_interval_semitones(n, qual)
            preview_label.setText(
                f"Intervallo: {n}° ({qual}) {d:+d} -> {sem * d:+d} semitoni")

    for w in (type_combo, interval_combo, direction_combo, quality_combo):
        w.currentIndexChanged.connect(_update_preview)
    qty_spin.valueChanged.connect(_update_preview)
    _update_preview()

    btns = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok
        | QDialogButtonBox.StandardButton.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    layout.addWidget(btns)

    if not dlg.exec():
        return

    kind = type_combo.currentData()
    direction = direction_combo.currentData()
    qty = qty_spin.value()

    lang = _get_language(text)
    try:
        reader = pitchReader(lang)
    except Exception as e:
        status_bar.showMessage(f"Lingua non supportata: {e}", 4000)
        return

    # Determina il range/tipo di applicazione
    if rb_sel.isChecked():
        start_abs = cursor.selectionStart()
        end_abs = cursor.selectionEnd()

        # \key dentro la selezione (intero token deve cadere dentro)
        try:
            key_ranges_in_sel = [
                (ks, ke, ktok, kparsed)
                for ks, ke, ktok, kparsed in _find_key_note_ranges(text, reader)
                if start_abs <= ks and ke <= end_abs
            ]
        except Exception:
            key_ranges_in_sel = []
        key_positions_in_sel = {(ks, ke) for ks, ke, _, _ in key_ranges_in_sel}

        notes = _find_notes_in_range(text, start_abs, end_abs, reader)
        notes = [(a, b, t, p) for a, b, t, p in notes
                 if (a, b) not in key_positions_in_sel]

        if not notes and not key_ranges_in_sel:
            status_bar.showMessage("Nessuna nota trovata.", 3000)
            return

        voices = _find_all_voices(text)
        edits = []
        
        # Identifica le voci toccate dalla selezione
        affected_voices = []
        for name, vmode, vbase, s, e in voices:
            if max(s, start_abs) < min(e, end_abs):
                affected_voices.append((name, vmode, vbase, s, e))

        if not affected_voices:
            # Fallback (selezione fuori da qualsiasi voce definita)
            if kind == "diatonic":
                delta_d = (interval_combo.currentData() or 1) * direction
                qual = quality_combo.currentData()
                for nstart, nend, tok, (note, alter_2x, marks) in notes:
                    raw = note + delta_d
                    new_note = raw % 7
                    oct_shift = raw // 7
                    new_marks = marks + oct_shift
                    marks_str = ("'" * new_marks) if new_marks > 0 else ("," * (-new_marks))
                    m_dur = re.search(r'\d[\d.]*$', tok)
                    dur_str = m_dur.group(0) if m_dur else ""
                    pitch_only = _format_note(new_note, alter_2x, 0, lang).rstrip("',")
                    m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
                    if m_p:
                        new_tok = m_p.group(1) + marks_str + dur_str
                        if new_tok != tok:
                            edits.append((nstart, nend, new_tok))
            else:
                delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)
                edits = _transpose_voice(notes, "absolute", None, delta_sem, lang, reader)
        else:
            for name, vmode, vbase, s, e in affected_voices:
                vnotes = _find_notes_in_range(text, s, e, reader)
                if not vnotes: continue

                if vmode == "relative":
                    if kind == "diatonic":
                        delta_d = (interval_combo.currentData() or 1) * direction
                        qual = quality_combo.currentData()
                        edits.extend(_transpose_relative_voice_subset_diatonic(vbase, vnotes, delta_d, start_abs, end_abs, lang, reader, quality=qual))
                    else:
                        delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)
                        edits.extend(_transpose_relative_voice_subset(vbase, vnotes, delta_sem, start_abs, end_abs, lang, reader))
                else:
                    # Voce absolute: trasponiamo solo le note nella selezione
                    sel_notes = [(ns, ne, tk, p) for ns, ne, tk, p in vnotes if start_abs <= ns < end_abs]
                    if not sel_notes: continue
                    
                    if kind == "diatonic":
                        delta_d = (interval_combo.currentData() or 1) * direction
                        qual = quality_combo.currentData()
                        for nstart, nend, tok, (note, alter_2x, marks) in sel_notes:
                            raw = note + delta_d
                            new_note = raw % 7
                            oct_shift = raw // 7
                            new_marks = marks + oct_shift
                            marks_str = ("'" * new_marks) if new_marks > 0 else ("," * (-new_marks))
                            m_dur = re.search(r'\d[\d.]*$', tok)
                            dur_str = m_dur.group(0) if m_dur else ""
                            pitch_only = _format_note(new_note, alter_2x, 0, lang).rstrip("',")
                            m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
                            if m_p:
                                new_tok = m_p.group(1) + marks_str + dur_str
                                if new_tok != tok:
                                    edits.append((nstart, nend, new_tok))
                    else:
                        delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)
                        edits.extend(_transpose_absolute_voice(sel_notes, delta_sem, lang))

        # \key dentro la selezione
        if key_ranges_in_sel:
            if kind == "diatonic":
                dd_key = (interval_combo.currentData() or 1) * direction
                qual_key = quality_combo.currentData()
                for ks, ke, ktok, kparsed in key_ranges_in_sel:
                    new_ktok = _transpose_key_note_diatonic(
                        kparsed, dd_key, lang, quality=qual_key)
                    if new_ktok and new_ktok != ktok:
                        edits.append((ks, ke, new_ktok))
            else:
                dsem_key = (qty * 2 * direction) if kind == "tone" else (qty * direction)
                for ks, ke, ktok, kparsed in key_ranges_in_sel:
                    new_ktok = _transpose_key_note_semitones(
                        kparsed, dsem_key, lang)
                    if new_ktok and new_ktok != ktok:
                        edits.append((ks, ke, new_ktok))

        _apply_edits(ed, edits, status_bar)
        return

    if rb_voice.isChecked():
        try:
            events = parse_text(text)
        except Exception as e:
            status_bar.showMessage(f"Errore parser: {e}", 4000)
            return
        pos = cursor.position()
        line = text[:pos].count("\n") + 1
        col = pos - text.rfind("\n", 0, pos)
        cur_voice = None
        best_dist = 999
        for e in events:
            if e.get("voice") and e["line"] == line:
                d = abs(e["col"] - col)
                if d < best_dist:
                    best_dist = d
                    cur_voice = e["voice"]
        if not cur_voice:
            status_bar.showMessage("Nessuna voce al cursore.", 3000)
            return
        span = _get_voice_span(text, cur_voice)
        if not span:
            status_bar.showMessage(f"Voce '{cur_voice}' non trovata.", 3000)
            return
        mode, base_tok, start_abs, end_abs = span
        notes = _find_notes_in_range(text, start_abs, end_abs, reader)
        if not notes:
            status_bar.showMessage("Nessuna nota trovata.", 3000)
            return
        if kind == "diatonic":
            delta_d = (interval_combo.currentData() or 1) * direction
            qual = quality_combo.currentData()
            edits = []
            for nstart, nend, tok, (note, alter_2x, marks) in notes:
                new_note = (note + delta_d) % 7
                marks_str = ("'" * marks) if marks > 0 else ("," * (-marks))
                m_dur = re.search(r'\d[\d.]*$', tok)
                dur_str = m_dur.group(0) if m_dur else ""
                pitch_only = _format_note(
                    new_note, alter_2x, 0, lang).rstrip("',")
                m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
                if m_p:
                    new_tok = m_p.group(1) + marks_str + dur_str
                    if new_tok != tok:
                        edits.append((nstart, nend, new_tok))
        else:
            delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)
            edits = _transpose_voice(notes, mode, base_tok, delta_sem, lang, reader)
        _apply_edits(ed, edits, status_bar)
        return

    if rb_allvoices.isChecked():
        voices = _find_all_voices(text)
        if not voices:
            status_bar.showMessage("Nessuna voce trovata nel file.", 3000)
            return
        all_edits = []
        for name, vmode, vbase, s, e in voices:
            vnotes = _find_notes_in_range(text, s, e, reader)
            if not vnotes:
                continue
            if kind == "diatonic":
                delta_d = (interval_combo.currentData() or 1) * direction
                qual = quality_combo.currentData()
                if vmode == "relative":
                    all_edits.extend(_transpose_relative_voice_diatonic(
                        vbase, vnotes, delta_d, lang, reader, quality=qual))
                else:
                    for nstart, nend, tok, (note, alter_2x, marks) in vnotes:
                        raw = note + delta_d
                        new_note = raw % 7
                        oct_shift = raw // 7
                        new_marks = marks + oct_shift
                        marks_str = ("'" * new_marks) if new_marks > 0 else ("," * (-new_marks))
                        m_dur = re.search(r'\d[\d.]*$', tok)
                        dur_str = m_dur.group(0) if m_dur else ""
                        pitch_only = _format_note(
                            new_note, alter_2x, 0, lang).rstrip("',")
                        m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
                        if m_p:
                            new_tok = m_p.group(1) + marks_str + dur_str
                            if new_tok != tok:
                                all_edits.append((nstart, nend, new_tok))
            else:
                delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)
                all_edits.extend(_transpose_voice(
                    vnotes, vmode, vbase, delta_sem, lang, reader))
        _apply_edits(ed, all_edits, status_bar)
        return

    # Tutto il file: itera voci + gestisci \key separatamente
    voices = _find_all_voices(text)
    key_ranges = _find_key_note_ranges(text, reader)
    key_positions = {(s, e) for s, e, _, _ in key_ranges}

    if kind == "diatonic":
        delta_d = (interval_combo.currentData() or 1) * direction
        qual = quality_combo.currentData()
    else:
        delta_sem = (qty * 2 * direction) if kind == "tone" else (qty * direction)

    all_edits = []
    for name, vmode, vbase, s, e in voices:
        vnotes = _find_notes_in_range(text, s, e, reader)
        vnotes = [(a, b, t, p) for a, b, t, p in vnotes if (a, b) not in key_positions]
        if not vnotes:
            continue
        if kind == "diatonic":
            if vmode == "relative":
                all_edits.extend(_transpose_relative_voice_diatonic(
                    vbase, vnotes, delta_d, lang, reader, quality=qual))
            else:
                for nstart, nend, tok, (note, alter_2x, marks) in vnotes:
                    raw = note + delta_d
                    new_note = raw % 7
                    oct_shift = raw // 7
                    new_marks = marks + oct_shift
                    marks_str = ("'" * new_marks) if new_marks > 0 else ("," * (-new_marks))
                    m_dur = re.search(r'\d[\d.]*$', tok)
                    dur_str = m_dur.group(0) if m_dur else ""
                    pitch_only = _format_note(
                        new_note, alter_2x, 0, lang).rstrip("',")
                    m_p = re.match(r"^([a-h](?:isis|eses|ss|ff|is|es|s|f|d|b)?)", pitch_only)
                    if m_p:
                        new_tok = m_p.group(1) + marks_str + dur_str
                        if new_tok != tok:
                            all_edits.append((nstart, nend, new_tok))
        else:
            all_edits.extend(_transpose_voice(
                vnotes, vmode, vbase, delta_sem, lang, reader))

    for nstart, nend, tok, parsed in key_ranges:
        if kind == "diatonic":
            new_tok = _transpose_key_note_diatonic(parsed, delta_d, lang, quality=qual)
        else:
            new_tok = _transpose_key_note_semitones(parsed, delta_sem, lang)
        if new_tok and new_tok != tok:
            all_edits.append((nstart, nend, new_tok))

    if not all_edits:
        status_bar.showMessage("Nessuna modifica applicata.", 3000)
        return
    _apply_edits(ed, all_edits, status_bar)
