"""Conversione voce \\relative <-> \\absolute."""

import re
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QMessageBox


def _find_notes_in_block(text, block_start, block_end):
    """Trova tutte le note nel blocco (start..end) con pitch+marks+durata.
    Ritorna lista di (pos_start_abs, pos_end_abs, letter, marks, durata)."""
    pat = re.compile(r"([a-g])(is|es)?([',]*)(\d*\.*)")
    result = []
    i = block_start
    while i < block_end:
        c = text[i]
        # Salta commenti
        if c == '%':
            nl = text.find('\n', i)
            if nl < 0:
                break
            i = nl + 1
            continue
        # Salta stringhe
        if c == '"':
            end = text.find('"', i + 1)
            if end < 0:
                break
            i = end + 1
            continue
        # Salta comandi (\\relative, \\absolute, \\stemUp, ecc.)
        if c == '\\':
            j = i + 1
            while j < block_end and (text[j].isalnum() or text[j] == '-'):
                j += 1
            i = j
            continue
        # Cerca una nota
        m = pat.match(text, i)
        if m:
            letter = m.group(1)
            result.append((i, m.end(), letter, m.group(3), m.group(4)))
            i = m.end()
            continue
        i += 1
    return result


def _abs_octave(letter, marks):
    """Dato letter (c..b) e marks (', '') calcola ottava assoluta
    nel modo assoluto GNU LilyPond: c = ottava 3, c' = 4, c'' = 5, c, = 2."""
    return 3 + marks.count("'") - marks.count(",")


def _marks_for_abs(letter, abs_oct):
    """Ritorna la stringa di marks per rappresentare abs_oct."""
    if abs_oct > 3:
        return "'" * (abs_oct - 3)
    elif abs_oct < 3:
        return "," * (3 - abs_oct)
    return ""


def _pitch_class(letter):
    """c=0, d=2, e=4, f=5, g=7, a=9, b=11."""
    return {"c": 0, "d": 2, "e": 4, "f": 5,
            "g": 7, "a": 9, "b": 11}[letter]


def _find_voice_block(text, voice_name):
    """Ritorna (start_rel, end_rel, kind, base_marks) per il blocco voce.
    kind = 'relative' o 'absolute' o 'plain'.
    Se relative, base_marks = marks base (es. "'" per \\relative c').
    Se absolute/plain, base_marks = "". """
    pat = re.compile(
        r"(" + re.escape(voice_name) + r"\s*=)\s*(\\(relative|absolute)\s+([a-g][',]*)?\s*)?\{",
        re.MULTILINE)
    m = pat.search(text)
    if not m:
        return None
    brace_open = text.index("{", m.start())
    depth = 1
    pos = brace_open + 1
    while pos < len(text) and depth > 0:
        if text[pos] == "{":
            depth += 1
        elif text[pos] == "}":
            depth -= 1
        pos += 1
    brace_close = pos - 1

    kind = m.group(3) or "plain"
    base_marks = m.group(4) or ""
    # base_marks include la lettera: es "c'" -> "'"
    if base_marks and base_marks[0] in "abcdefg":
        base_marks = base_marks[1:]
    return (m.start(), brace_close, kind, base_marks, brace_open, brace_close)


def convert_voice_to_absolute(parent, ed, status_bar):
    """Converte la voce corrente da \\relative a \\absolute."""
    from .ly_parser import parse_text

    text = ed.toPlainText()
    cursor = ed.textCursor()
    pos = cursor.position()
    line = text[:pos].count("\n") + 1
    col = pos - text.rfind("\n", 0, pos)

    # Trova voce corrente
    try:
        events = parse_text(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return

    current_voice = None
    best_dist = 999
    for e in events:
        if not e.get("voice") or e["line"] != line:
            continue
        d = abs(e["col"] - col)
        if d < best_dist:
            best_dist = d
            current_voice = e["voice"]
    if current_voice is None:
        for e in events:
            if e.get("voice") and (e["line"] < line
                                    or (e["line"] == line and e["col"] <= col)):
                current_voice = e["voice"]
    if current_voice is None:
        status_bar.showMessage("Cursore non su una voce.", 3000)
        return

    span = _find_voice_block(text, current_voice)
    if span is None:
        status_bar.showMessage(
            f"Blocco voce '{current_voice}' non trovato.", 3000)
        return
    (block_start, block_end, kind, base_marks,
     brace_open, brace_close) = span

    if kind == "absolute":
        status_bar.showMessage(
            f"Voce '{current_voice}' gia' in modalita' assoluta.", 3000)
        return

    # Per ogni nota, calcola ottava assoluta
    # Se kind=relative: abs = base_marks_oct + (marks della nota)
    #   prev applica la regola minimizza semitoni.
    # Se kind=plain: abs = ottava dei marks (assume c=3 base)
    notes = _find_notes_in_block(text, brace_open + 1, brace_close)

    replacements = []
    if kind == "relative":
        base_oct = _abs_octave("c", base_marks)
        prev_letter = None
        prev_abs = base_oct
        first = True
        for start, end, letter, marks, dur in notes:
            pc_cur = _pitch_class(letter)
            if first:
                pc_prev = _pitch_class("c")
                prev_ref = base_oct
                first = False
            else:
                pc_prev = _pitch_class(prev_letter)
                prev_ref = prev_abs
            diff = pc_cur - pc_prev
            # Regola: se |diff| <= 6 stessa ottava, altrimenti spostati
            if diff > 6:
                natural = prev_ref - 1
            elif diff < -6:
                natural = prev_ref + 1
            else:
                natural = prev_ref
            abs_oct = natural + marks.count("'") - marks.count(",")
            new_marks = _marks_for_abs(letter, abs_oct)
            new_tok = letter + new_marks + dur
            replacements.append((start, end, new_tok))
            prev_letter = letter
            prev_abs = abs_oct
    else:
        # kind=plain: ogni nota ha marks espliciti relativi a c=3
        for start, end, letter, marks, dur in notes:
            abs_oct = _abs_octave(letter, marks)
            new_marks = _marks_for_abs(letter, abs_oct)
            new_tok = letter + new_marks + dur
            replacements.append((start, end, new_tok))

    if not replacements:
        status_bar.showMessage("Nessuna nota trovata.", 3000)
        return

    # Sostituisci: prima le note, poi l'header (\\relative -> \\absolute)
    # Applica in ordine decrescente di posizione
    replacements.sort(key=lambda x: -x[0])

    cursor.beginEditBlock()
    try:
        for start, end, new_tok in replacements:
            c = QTextCursor(ed.document())
            c.setPosition(start)
            c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(new_tok)

        # Ora sostituisci l'header \\relative ... { con \\absolute {
        # Trova "\\relative <pitch> {" o "\\relative {" prima di brace_open
        prefix = text[:brace_open]
        m_hdr = re.search(
            r"\\relative\s+[a-g][',]*\s*$",
            prefix[block_start:])
        if m_hdr:
            header_start = block_start + m_hdr.start()
            header_end = brace_open
            c = QTextCursor(ed.document())
            c.setPosition(header_start)
            c.setPosition(header_end, QTextCursor.MoveMode.KeepAnchor)
            c.insertText("\\absolute ")
    finally:
        cursor.endEditBlock()

    status_bar.showMessage(
        f"Voce '{current_voice}' convertita in assoluto.", 3000)


def convert_voice_to_relative(parent, ed, status_bar):
    """Converte la voce corrente da \\absolute a \\relative."""
    from .ly_parser import parse_text

    text = ed.toPlainText()
    cursor = ed.textCursor()
    pos = cursor.position()
    line = text[:pos].count("\n") + 1
    col = pos - text.rfind("\n", 0, pos)

    try:
        events = parse_text(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return

    current_voice = None
    best_dist = 999
    for e in events:
        if not e.get("voice") or e["line"] != line:
            continue
        d = abs(e["col"] - col)
        if d < best_dist:
            best_dist = d
            current_voice = e["voice"]
    if current_voice is None:
        for e in events:
            if e.get("voice") and (e["line"] < line
                                    or (e["line"] == line and e["col"] <= col)):
                current_voice = e["voice"]
    if current_voice is None:
        status_bar.showMessage("Cursore non su una voce.", 3000)
        return

    span = _find_voice_block(text, current_voice)
    if span is None:
        status_bar.showMessage(
            f"Blocco voce '{current_voice}' non trovato.", 3000)
        return
    (block_start, block_end, kind, base_marks,
     brace_open, brace_close) = span

    if kind == "relative":
        status_bar.showMessage(
            f"Voce '{current_voice}' gia' in modalita' relative.", 3000)
        return

    notes = _find_notes_in_block(text, brace_open + 1, brace_close)
    if not notes:
        status_bar.showMessage("Nessuna nota trovata.", 3000)
        return

    # Determina base = prima nota (lettera + marks)
    first_start, first_end, first_letter, first_marks, first_dur = notes[0]
    first_abs_oct = _abs_octave(first_letter, first_marks)
    base_marks = _marks_for_abs(first_letter, first_abs_oct)
    base_pitch = first_letter + base_marks

    # Costruisci le nuove note
    replacements = []
    prev_letter = first_letter
    prev_abs = first_abs_oct
    for i, (start, end, letter, marks, dur) in enumerate(notes):
        abs_oct = _abs_octave(letter, marks)
        if i == 0:
            # Prima nota: senza marks (e' la base)
            new_marks = ""
        else:
            pc_cur = _pitch_class(letter)
            pc_prev = _pitch_class(prev_letter)
            diff = pc_cur - pc_prev
            if diff > 6:
                natural = prev_abs - 1
            elif diff < -6:
                natural = prev_abs + 1
            else:
                natural = prev_abs
            delta = abs_oct - natural
            if delta > 0:
                new_marks = "'" * delta
            elif delta < 0:
                new_marks = "," * (-delta)
            else:
                new_marks = ""
        new_tok = letter + new_marks + dur
        replacements.append((start, end, new_tok))
        prev_letter = letter
        prev_abs = abs_oct

    replacements.sort(key=lambda x: -x[0])

    cursor.beginEditBlock()
    try:
        for start, end, new_tok in replacements:
            c = QTextCursor(ed.document())
            c.setPosition(start)
            c.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(new_tok)

        # Sostituisci header \absolute { con \relative <base> {
        prefix = text[:brace_open]
        m_hdr = re.search(r"\\absolute\s*$", prefix[block_start:])
        if m_hdr:
            header_start = block_start + m_hdr.start()
            header_end = brace_open
            c = QTextCursor(ed.document())
            c.setPosition(header_start)
            c.setPosition(header_end, QTextCursor.MoveMode.KeepAnchor)
            c.insertText("\\relative " + base_pitch + " ")
    finally:
        cursor.endEditBlock()

    status_bar.showMessage(
        f"Voce '{current_voice}' convertita in relative "
        f"(base {base_pitch}).", 4000)
