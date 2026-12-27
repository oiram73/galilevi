"""Funzioni per gestione \repeat volta + \alternative."""

import re
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import QInputDialog


def _get_indent_of_line(text, pos):
    """Ritorna l'indentazione della riga che contiene pos."""
    line_start = text.rfind("\n", 0, pos) + 1
    indent = ""
    for ch in text[line_start:pos]:
        if ch in " \t":
            indent += ch
        else:
            break
    return indent


def _wrap_block_around_measure(text, start_abs, end_abs, before_text):
    """Sostituisce [start_abs, end_abs] con before_text + contenuto indentato + }"""
    measure_text = text[start_abs:end_abs]
    while measure_text.startswith("\n"):
        measure_text = measure_text[1:]
    while measure_text.endswith("\n"):
        measure_text = measure_text[:-1]

    prefix_nl = ""
    if start_abs > 0 and text[start_abs - 1] not in "\n":
        prefix_nl = "\n"

    line_start = text.rfind("\n", 0, start_abs) + 1
    base_indent = ""
    for ch in text[line_start:start_abs]:
        if ch in " \t":
            base_indent += ch
        else:
            break

    inner_indent = base_indent + "  "
    m_lines = measure_text.split("\n")
    m_lines_ind = []
    for l in m_lines:
        if l.strip():
            m_lines_ind.append(inner_indent + l.lstrip())
        else:
            m_lines_ind.append("")
    m_body = "\n".join(m_lines_ind)

    return prefix_nl + before_text + m_body + "\n" + base_indent + "}"


def wrap_with_repeat_and_alternatives(parent, ed, status_bar):
    """Racchiude la selezione in \repeat volta N + \alternative."""
    from .ly_parser import parse_text

    n, ok = QInputDialog.getInt(
        parent, "Repeat con alternative",
        "Numero di ripetizioni (\\repeat volta N):",
        2, 2, 20, 1)
    if not ok:
        return
    m, ok = QInputDialog.getInt(
        parent, "Repeat con alternative",
        f"Numero di rami \\alternative (default {n}):",
        n, 1, 20, 1)
    if not ok:
        return

    text = ed.toPlainText()
    cursor = ed.textCursor()
    if not cursor.hasSelection():
        status_bar.showMessage("Seleziona prima una o piu' misure.", 3000)
        return

    sel_start = cursor.selectionStart()
    sel_end = cursor.selectionEnd()
    line1 = text[:sel_start].count("\n") + 1
    line2 = text[:sel_end].count("\n") + 1

    try:
        events = parse_text(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return

    measures = set()
    current_voices = set()
    for e in events:
        if not e.get("voice"):
            continue
        if e["line"] >= line1 and e["line"] <= line2:
            measures.add(e["measure"])
            current_voices.add(e["voice"])

    if not measures or not current_voices:
        status_bar.showMessage("Selezione non su misure valide.", 3000)
        return

    first_measure = min(measures)
    last_measure = max(measures)
    all_voices = set(e["voice"] for e in events if e.get("voice"))

    print(f"[ALT] misure {first_measure}..{last_measure}, "
          f"voci={sorted(all_voices)}")

    lines = text.split("\n")
    spans = []
    for voice in sorted(all_voices):
        span = parent._find_voice_span(text, voice)
        if span is None:
            continue
        bo, bc, _indent = span
        vtext = text[bo:bc + 1]

        voice_events = [e for e in events if e.get("voice") == voice]
        if not voice_events:
            continue
        first_ev = min(voice_events, key=lambda e: (e["line"], e["col"]))
        first_abs = (sum(len(l) + 1 for l in lines[:first_ev["line"] - 1])
                     + first_ev["col"] - 1)
        first_rel = first_abs - bo
        if first_rel < 1 or first_rel >= len(vtext):
            first_rel = None

        mspan_first = parent._find_measure_span(
            vtext, first_measure, first_event_offset=first_rel)
        mspan_last = parent._find_measure_span(
            vtext, last_measure, first_event_offset=first_rel)
        if mspan_first is None or mspan_last is None:
            print(f"[ALT] voce {voice}: misure non trovate")
            continue
        spans.append((voice, bo + mspan_first[0], bo + mspan_last[1]))

    if not spans:
        status_bar.showMessage("Nessuna misura trovata nelle voci.", 3000)
        return

    def _make_alt_block(base_indent, m_count):
        rami = []
        for _ in range(m_count):
            rami.append(
                base_indent + "  {\n"
                + base_indent + "    \n"
                + base_indent + "  }"
            )
        return (
            base_indent + "\\alternative\n"
            + base_indent + "{\n"
            + "\n".join(rami) + "\n"
            + base_indent + "}"
        )

    spans.sort(key=lambda x: -x[2])
    cursor.beginEditBlock()
    try:
        for voice, start_abs, end_abs in spans:
            base_indent = _get_indent_of_line(text, start_abs)
            before = (
                "\\repeat volta " + str(n) + "\n"
                + base_indent + "{\n"
            )
            body = _wrap_block_around_measure(
                text, start_abs, end_abs, before)
            alt = "\n" + _make_alt_block(base_indent, m)
            full = body + alt

            c = QTextCursor(ed.document())
            c.setPosition(start_abs)
            c.setPosition(end_abs, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(full)
    finally:
        cursor.endEditBlock()

    status_bar.showMessage(
        f"Repeat+alternative applicato a {len(spans)} voci "
        f"(misure {first_measure}..{last_measure}).", 4000)


def _find_closing_brace(text, open_pos):
    """Data la posizione di '{' aperta, ritorna la posizione di '}' chiusa."""
    if open_pos < 0 or open_pos >= len(text) or text[open_pos] != '{':
        return -1
    depth = 0
    for i in range(open_pos, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return i
    return -1


def _find_repeat_span_in_voice(text, voice_span_start, voice_span_end,
                                target_measures, events):
    """Trova il \repeat volta N { ... } dentro lo span della voce
    che copre le misure target. Ritorna (repeat_start_abs, repeat_end_abs)."""
    span_text = text[voice_span_start:voice_span_end]
    pattern = r"\\repeat\s+volta\s+\d+\s*\{"
    for m in re.finditer(pattern, span_text):
        repeat_abs_start = voice_span_start + m.start()
        brace_open_abs = voice_span_start + m.end() - 1
        brace_close_abs = _find_closing_brace(text, brace_open_abs)
        if brace_close_abs < 0:
            continue
        line_open = text[:brace_open_abs].count("\n") + 1
        line_close = text[:brace_close_abs].count("\n") + 1
        measures_covered = set()
        for e in events:
            if not e.get("voice"):
                continue
            if line_open <= e["line"] <= line_close:
                measures_covered.add(e["measure"])
        if measures_covered == set(target_measures):
            return (repeat_abs_start, brace_close_abs)
    return None


def add_alternatives_to_repeat(parent, ed, status_bar):
    """Trova il \\repeat volta N vicino al cursore e aggiunge \\alternative.
    Se il file ha piu' voci, chiede se applicare a tutte."""
    from .ly_parser import parse_text
    from PyQt6.QtWidgets import QMessageBox

    text = ed.toPlainText()
    cursor = ed.textCursor()
    pos = cursor.position()

    # 1) Trova il repeat corrente
    pattern = r"\\repeat\s+volta\s+(\d+)\s*\{"
    matches = list(re.finditer(pattern, text))
    target = None
    for m in matches:
        if m.start() <= pos:
            target = m
        else:
            break
    if target is None:
        status_bar.showMessage(
            "Nessun \\repeat volta trovato prima del cursore.", 3000)
        return

    n = int(target.group(1))
    brace_open = target.end() - 1
    brace_close = _find_closing_brace(text, brace_open)
    if brace_close < 0:
        status_bar.showMessage(
            "\\repeat volta: } di chiusura non trovata.", 3000)
        return

    # 2) Voci del file
    try:
        events = parse_text(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return
    all_voices = set(e["voice"] for e in events if e.get("voice"))

    # 3) Misure coperte dal repeat corrente
    line_open = text[:brace_open].count("\n") + 1
    line_close = text[:brace_close].count("\n") + 1
    measures_in_repeat = set()
    voices_in_repeat = set()
    for e in events:
        if not e.get("voice"):
            continue
        if line_open <= e["line"] <= line_close:
            measures_in_repeat.add(e["measure"])
            voices_in_repeat.add(e["voice"])

    if not measures_in_repeat:
        status_bar.showMessage("Nessuna misura trovata nel repeat.", 3000)
        return

    first_measure = min(measures_in_repeat)
    last_measure = max(measures_in_repeat)

    print(f"[ALT-DBG] Repeat copre misure {first_measure}..{last_measure}, "
          f"voci={sorted(voices_in_repeat)}")

    # 4) Chiedi apply_all se multi-voce
    apply_all = False
    if len(all_voices) > 1:
        reply = QMessageBox.question(
            parent, "Aggiungi alternative",
            f"Il file ha {len(all_voices)} voci.\n"
            f"Applicare \\alternative anche alle altre voci "
            f"(misure {first_measure}..{last_measure})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        apply_all = (reply == QMessageBox.StandardButton.Yes)

    # 5) Chiedi numero rami
    m_count, ok = QInputDialog.getInt(
        parent, "Aggiungi \\alternative",
        f"Numero di rami \\alternative (default {n}):",
        n, 1, 20, 1)
    if not ok:
        return

    # 6) Costruisci il blocco alternative per la voce corrente
    base_indent = _get_indent_of_line(text, target.start())
    rami = []
    for _ in range(m_count):
        rami.append(
            base_indent + "  {\n"
            + base_indent + "    \n"
            + base_indent + "  }"
        )
    alt_block = (
        "\n" + base_indent + "\\alternative\n"
        + base_indent + "{\n"
        + "\n".join(rami) + "\n"
        + base_indent + "}"
    )

    # 7) Raccogli operazioni (voce, azione, pos_start, pos_end, alt_text)
    lines = text.split("\n")
    ops = []

    for voice in sorted(all_voices):
        span = parent._find_voice_span(text, voice)
        if span is None:
            continue
        bo, bc, _indent = span
        vtext = text[bo:bc + 1]
        voice_events = [e for e in events if e.get("voice") == voice]
        if not voice_events:
            continue
        first_ev = min(voice_events, key=lambda e: (e["line"], e["col"]))
        first_abs = (sum(len(l) + 1 for l in lines[:first_ev["line"] - 1])
                     + first_ev["col"] - 1)
        first_rel = first_abs - bo
        if first_rel < 1 or first_rel >= len(vtext):
            first_rel = None

        mspan_first = parent._find_measure_span(
            vtext, first_measure, first_event_offset=first_rel)
        mspan_last = parent._find_measure_span(
            vtext, last_measure, first_event_offset=first_rel)
        if mspan_first is None or mspan_last is None:
            continue

        target_measures = set(range(first_measure, last_measure + 1))
        repeat_span = _find_repeat_span_in_voice(
            text, bo, bc, target_measures, events)

        if repeat_span is not None:
            repeat_end = repeat_span[1]
            rest = text[repeat_end + 1:repeat_end + 200]
            if re.search(r"\\alternative", rest):
                print(f"[ALT-DBG] voce {voice}: ha gia' alternative, salto")
                continue
            # Aggiungi solo alternative
            voice_indent = _get_indent_of_line(text, repeat_span[0])
            rami_v = []
            for _ in range(m_count):
                rami_v.append(
                    voice_indent + "  {\n"
                    + voice_indent + "    \n"
                    + voice_indent + "  }"
                )
            alt_v = (
                "\n" + voice_indent + "\\alternative\n"
                + voice_indent + "{\n"
                + "\n".join(rami_v) + "\n"
                + voice_indent + "}"
            )
            ops.append(("add", repeat_end + 1, None, alt_v, voice))
        else:
            if voice in voices_in_repeat:
                # Voce corrente senza repeat trovato: usa brace_close
                ops.append(("add", brace_close + 1, None, alt_block, voice))
            elif apply_all:
                # Altre voci senza repeat: wrappa + alternative
                start_abs = bo + mspan_first[0]
                end_abs = bo + mspan_last[1]
                base_indent_v = _get_indent_of_line(text, start_abs)
                before = (
                    "\\repeat volta " + str(n) + "\n"
                    + base_indent_v + "{\n"
                )
                rami_v = []
                for _ in range(m_count):
                    rami_v.append(
                        base_indent_v + "  {\n"
                        + base_indent_v + "    \n"
                        + base_indent_v + "  }"
                    )
                alt_v = (
                    "\n" + base_indent_v + "\\alternative\n"
                    + base_indent_v + "{\n"
                    + "\n".join(rami_v) + "\n"
                    + base_indent_v + "}"
                )
                ops.append(("wrap", start_abs, end_abs, before + "BODY" + "\n" + base_indent_v + "}" + alt_v, voice))

    if not ops:
        status_bar.showMessage("Nessuna operazione da eseguire.", 3000)
        return

    # 8) Applica in ordine decrescente di posizione
    ops.sort(key=lambda x: -x[1])
    cursor.beginEditBlock()
    try:
        for action, pos_start, pos_end, text_or_body, voice in ops:
            if action == "add":
                c = QTextCursor(ed.document())
                c.setPosition(pos_start)
                c.insertText(text_or_body)
            elif action == "wrap":
                # text_or_body contiene "before + BODY + alt" con placeholder
                m_body = text[pos_start:pos_end]
                while m_body.startswith("\n"):
                    m_body = m_body[1:]
                while m_body.endswith("\n"):
                    m_body = m_body[:-1]
                base_indent_v = _get_indent_of_line(text, pos_start)
                inner_indent = base_indent_v + "  "
                m_lines = m_body.split("\n")
                m_lines_ind = []
                for l in m_lines:
                    if l.strip():
                        m_lines_ind.append(inner_indent + l.lstrip())
                    else:
                        m_lines_ind.append("")
                m_body_ind = "\n".join(m_lines_ind)
                full = text_or_body.replace("BODY", m_body_ind)
                c = QTextCursor(ed.document())
                c.setPosition(pos_start)
                c.setPosition(pos_end, QTextCursor.MoveMode.KeepAnchor)
                c.insertText(full)
            print(f"[ALT-DBG] {action} su voce {voice} a pos {pos_start}")
    finally:
        cursor.endEditBlock()

    # Cursore nel primo ramo del primo repeat
    ed.ensureCursorVisible()
    status_bar.showMessage(
        f"\alternative applicato a {len(ops)} voci "
        f"(misure {first_measure}..{last_measure}).", 4000)

def wrap_with_repeat_multi(parent, ed, status_bar, line1, line2, measures):
    """Applica \repeat volta 2 { ... } alla stessa selezione metrica."""
    from .ly_parser import parse_text

    text = ed.toPlainText()
    lines = text.split("\n")

    try:
        events = parse_text(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return

    all_voices = set(e["voice"] for e in events if e.get("voice"))
    if not all_voices:
        status_bar.showMessage("Nessuna voce trovata.", 3000)
        return

    first_measure = min(measures)
    last_measure = max(measures)
    print(f"[ALT-MULTI] misure {first_measure}..{last_measure}, "
          f"voci={sorted(all_voices)}")

    spans = []
    for voice in sorted(all_voices):
        span = parent._find_voice_span(text, voice)
        if span is None:
            continue
        bo, bc, _indent = span
        vtext = text[bo:bc + 1]

        voice_events = [e for e in events if e.get("voice") == voice]
        if not voice_events:
            continue
        first_ev = min(voice_events, key=lambda e: (e["line"], e["col"]))
        first_abs = (sum(len(l) + 1 for l in lines[:first_ev["line"] - 1])
                     + first_ev["col"] - 1)
        first_rel = first_abs - bo
        if first_rel < 1 or first_rel >= len(vtext):
            first_rel = None

        mspan_first = parent._find_measure_span(
            vtext, first_measure, first_event_offset=first_rel)
        mspan_last = parent._find_measure_span(
            vtext, last_measure, first_event_offset=first_rel)
        if mspan_first is None or mspan_last is None:
            print(f"[ALT-MULTI] voce {voice}: misure non trovate")
            continue
        spans.append((voice, bo + mspan_first[0], bo + mspan_last[1]))

    if not spans:
        status_bar.showMessage("Nessuna misura trovata.", 3000)
        return

    spans.sort(key=lambda x: -x[2])
    cursor = ed.textCursor()
    cursor.beginEditBlock()
    try:
        for voice, start_abs, end_abs in spans:
            base_indent = _get_indent_of_line(text, start_abs)
            before = (
                "\\repeat volta 2\n"
                + base_indent + "{\n"
            )
            body = _wrap_block_around_measure(
                text, start_abs, end_abs, before)
            c = QTextCursor(ed.document())
            c.setPosition(start_abs)
            c.setPosition(end_abs, QTextCursor.MoveMode.KeepAnchor)
            c.insertText(body)
    finally:
        cursor.endEditBlock()

    status_bar.showMessage(
        f"Repeat applicato a {len(spans)} voci "
        f"(misure {first_measure}..{last_measure}).", 4000)
