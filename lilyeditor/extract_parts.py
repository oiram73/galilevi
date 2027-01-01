"""Estrai parti strumentali/vocali generando un companion .ly con \\book."""

import os
import re
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QDialogButtonBox, QMessageBox, QCheckBox,
)
from PyQt6.QtCore import Qt


def _has_explicit_books(text):
    return bool(re.search(r"^\s*\\book\s*\{", text, re.MULTILINE))


def _safe_label(label):
    return re.sub(r"[^a-zA-Z0-9_-]", "_", label or "Parte")


def _extract_block(text, pat_str):
    pat = re.compile(pat_str, re.MULTILINE)
    m = pat.search(text)
    if not m:
        return ""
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
    line_start = text.rfind("\n", 0, m.start()) + 1
    return text[line_start:bc + 1]


def _extract_header(text):
    return _extract_block(text, r"\\header\s*\{")


def _strip_top_level_header(text):
    m = re.search(r'^\\header\s*\{', text, re.MULTILINE)
    if not m:
        return text
    start = m.start()
    bo = text.index('{', start)
    depth = 1
    pos = bo + 1
    while pos < len(text) and depth > 0:
        if text[pos] == '{': depth += 1
        elif text[pos] == '}': depth -= 1
        pos += 1
    return text[:start] + text[pos:]


def _strip_top_level_score(text):
    idx = text.find('\n\\score')
    if idx > 0:
        return text[:idx] + '\n'
    if text.lstrip().startswith('\\score'):
        return ''
    return text


def _add_dita_and_gui(text):
    lines = text.split('\n')
    
    has_include = any(l.strip() == '\\include "gui.ly"' for l in lines)
    if not has_include:
        for i, l in enumerate(lines):
            if l.strip().startswith('\\version'):
                lines.insert(i + 1, '\\include "gui.ly"')
                break
                
    has_dita_block = any(l.strip().startswith('dita = {') for l in lines)
    if not has_dita_block:
        dita_block = """dita = {
  \\override StringNumber.add-stem-support = ##t
  \\override StrokeFinger.avoid-slur = #'outside
  \\override StrokeFinger.add-stem-support = ##t
  \\override StrokeFinger.font-size = #-5
  \\override StringNumber.staff-padding = #'1.5
  \\override Staff.OttavaBracket.dash-period = #0.2
  \\override StringNumber.bound-details.down.padding = #2
  \\override Accidental.extra-offset = #'(0.25 . 0)
  \\override Fingering.extra-offset = #'(0.25 . 0)
  \\override Glissando.extra-offset = #'(-0.25 . 0)
  \\override Glissando.bound-details.right.padding = #1.5
  \\override Glissando.minimum-length = #5
  \\override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
  \\override Glissando.thickness = #2
  \\override Score.Arpeggio.X-offset = #'-1.5
}"""
        insert_idx = -1
        depth = 0
        for i, l in enumerate(lines):
            # Rimuoviamo commenti e stringhe per non farci ingannare da '{' o '='
            clean = re.sub(r'%.*$', '', l)
            clean = re.sub(r'"(?:\\.|[^"\\])*"', '', clean)
            stripped = clean.strip()
            
            # Se siamo a livello 0 e troviamo una vera variabile musicale (es. = \relative o = {)
            if depth == 0:
                if re.match(r'^[a-zA-Z_]\w*\s*=\s*(?:\\[a-zA-Z]+|\{|<<)', stripped):
                    insert_idx = i
                    break
                    
            # Aggiorniamo la profondità
            depth += clean.count('{') + clean.count('<<')
            depth -= clean.count('}') + clean.count('>>')
        if insert_idx != -1:
            block_lines = dita_block.split('\n')
            # Inserisci due righe vuote prima, il blocco, due righe vuote dopo
            lines.insert(insert_idx, '')
            lines.insert(insert_idx, '')
            for dl in reversed(block_lines):
                lines.insert(insert_idx, dl)
            lines.insert(insert_idx, '')
            lines.insert(insert_idx, '')

    for i, l in enumerate(lines):
        if re.match(r'^\s*\w+\s*=\s*\\relative', l) or re.match(r'^\s*\w+\s*=\s*\\absolute', l):
            if '\\dita' not in l:
                lines[i] = l.rstrip() + ' \\dita'
                
    return '\n'.join(lines)


def generate_companion(master_path, text, parts, include_midi=True):
    master_name = os.path.splitext(os.path.basename(master_path))[0]
    master_basename = os.path.basename(master_path)

    header_block = _extract_header(text)

    stripped_text = _strip_top_level_score(text)
    stripped_text = _strip_top_level_header(stripped_text)

    stripped_name = master_name + '-parts-src.ily'
    stripped_path = os.path.join(os.path.dirname(master_path), stripped_name)
    try:
        with open(stripped_path, 'w', encoding='utf-8') as f:
            f.write(stripped_text)
    except Exception as e:
        print(f"[EXTRACT] errore scrittura stripped: {e}")

    lines = []
    lines.append('\\version "2.24.4"')
    lines.append('\\include "gui.ly"')
    lines.append("%% AUTO-GENERATED by GalileVi")
    lines.append("")
    lines.append("pageBreak = #(define-music-function () () (make-music 'SequentialMusic 'void #t))")
    lines.append("")
    lines.append(f'\\include "{stripped_name}"')
    lines.append("")
    lines.append("\\pointAndClickOn")
    lines.append("")

    for st in parts:
        label = st.get("label") or "Parte"
        safe = _safe_label(label)
        block = text[st["start"]:st["end"]]

        var_name = None
        vm = re.match(r"^([a-zA-Z][a-zA-Z0-9_]*)\s*=", block.strip())
        if vm:
            var_name = vm.group(1)

        lines.append(f"% ========== PARTE: {label} ==========")
        lines.append("\\book {")
        lines.append(f'  \\bookOutputSuffix "{safe}"')
        lines.append("  \\bookpart {")
        lines.append("    \\score {")
        
        if header_block:
            hb_lines = header_block.split("\n")
            for hl in hb_lines[:-1]:
                lines.append("      " + hl)
            lines.append(f'        instrument = "{label}"')
            lines.append("      " + hb_lines[-1])
            
        prefix = "      "
        if var_name:
            lines.append(f"{prefix}\\{var_name}")
        else:
            for bline in block.split("\n"):
                lines.append(prefix + bline)
            n_open = block.count("<<") - block.count(">>")
            if n_open > 0:
                for _ in range(n_open):
                    lines.append(prefix + "        >>")
        lines.append("      \\layout { }")
        if include_midi:
            lines.append("      \\midi { }")
        lines.append("    }")
        lines.append("  }")
        lines.append("}")
        lines.append("")

    return "\n".join(lines)


def extract_parts_dialog(parent, ed, status_bar):
    text = ed.toPlainText()
    filepath = getattr(ed, "filepath", None)

    if not filepath:
        QMessageBox.warning(
            parent, "Estrai parti",
            "Salva prima il file master (Ctrl+S) per estrarre le parti.")
        return
    if not os.path.isfile(filepath):
        QMessageBox.warning(
            parent, "Estrai parti",
            f"Il file master non esiste su disco:\n{filepath}")
        return

    if _has_explicit_books(text):
        QMessageBox.information(
            parent, "Estrai parti",
            "Questo file ha gia' blocchi \\book con \\bookOutputSuffix.\n\n"
            "GNU LilyPond genera gia' i PDF delle singole parti automaticamente "
            "compilando questo file. Non serve estrarre nulla.")
        return

    try:
        staves = parent._parse_score_staves(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parsing: {e}", 4000)
        return

    if not staves:
        status_bar.showMessage("Nessuna parte trovata nel file.", 3000)
        return

    needs_dita = any(cmd in text for cmd in ('\\dm', '\\dp', '\\st', '\\barre', '\\dita'))
    if needs_dita:
        reply = QMessageBox.question(
            parent, "Aggiungi \\dita e gui.ly",
            "Il file usa diteggiature. Vuoi che aggiunga \\include \"gui.ly\" "
            "e il blocco dita = { ... } al master?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if reply == QMessageBox.StandardButton.Yes:
            from PyQt6.QtGui import QTextCursor
            cursor = ed.textCursor()
            cursor.beginEditBlock()
            doc_text = ed.toPlainText()
            new_text = _add_dita_and_gui(doc_text)
            if new_text != doc_text:
                ed.setPlainText(new_text)
                ed.document().setModified(True)
                text = new_text
            cursor.endEditBlock()
            try:
                staves = parent._parse_score_staves(text)
            except Exception as e:
                status_bar.showMessage(f"Errore parsing dopo aggiunta: {e}", 4000)
                return

    dlg = QDialog(parent)
    dlg.setWindowTitle("Estrai parti -> genera companion")
    dlg.resize(560, 420)
    layout = QVBoxLayout(dlg)
    lbl = QLabel(
        "Seleziona le parti da includere nel file companion:\n"
        "(il companion include il master e crea un \\book per ogni parte)")
    lbl.setWordWrap(True)
    layout.addWidget(lbl)

    list_widget = QListWidget()
    for i, st in enumerate(staves):
        label = st.get("label") or f"Parte {i+1}"
        kind = st.get("kind", "Staff")
        voices = ", ".join(st.get("voices", []))
        it = QListWidgetItem(f"{label}  [{kind}]  - {voices}")
        it.setData(Qt.ItemDataRole.UserRole, i)
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(Qt.CheckState.Checked)
        list_widget.addItem(it)
    layout.addWidget(list_widget)

    chk_midi = QCheckBox("Includi blocco MIDI per ogni parte")
    chk_midi.setChecked(True)
    layout.addWidget(chk_midi)

    btns = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok
        | QDialogButtonBox.StandardButton.Cancel)
    btns.accepted.connect(dlg.accept)
    btns.rejected.connect(dlg.reject)
    layout.addWidget(btns)

    if not dlg.exec():
        return

    selected = []
    for i in range(list_widget.count()):
        it = list_widget.item(i)
        if it.checkState() == Qt.CheckState.Checked:
            idx = it.data(Qt.ItemDataRole.UserRole)
            selected.append(staves[idx])

    if not selected:
        status_bar.showMessage("Nessuna parte selezionata.", 3000)
        return

    companion_text = generate_companion(
        filepath, text, selected, include_midi=chk_midi.isChecked())

    master_name = os.path.splitext(os.path.basename(filepath))[0]
    companion_dir = os.path.dirname(filepath)
    companion_name = master_name + "-parts.ly"
    companion_path = os.path.join(companion_dir, companion_name)

    if os.path.isfile(companion_path):
        reply = QMessageBox.question(
            parent, "Estrai parti",
            f"Il file companion esiste gia':\n{companion_path}\n\n"
            "Sovrascrivere?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes)
        if reply != QMessageBox.StandardButton.Yes:
            return

    try:
        with open(companion_path, "w", encoding="utf-8") as f:
            f.write(companion_text)
    except Exception as e:
        QMessageBox.critical(parent, "Errore",
                             f"Impossibile scrivere {companion_path}:\n{e}")
        return

    parent.add_new_tab(companion_name, companion_text, companion_path)

    QMessageBox.information(
        parent, "Companion creato",
        f"File companion generato:\n{companion_path}\n\n"
        "Ora compila (Ctrl+M) questa scheda per ottenere:\n"
        f"  - {master_name}.pdf (partitura completa)\n"
        f"  - {master_name}-<Parte>.pdf (una per ogni parte)")
    status_bar.showMessage(
        f"Companion creato. Compila con Ctrl+M.", 6000)


def update_stripped_ily(master_path, companion_path):
    if not os.path.isfile(master_path):
        return False
    with open(master_path, 'r', encoding='utf-8') as f:
        text = f.read()
    stripped = _strip_top_level_score(text)
    stripped = _strip_top_level_header(stripped)
    
    companion_dir = os.path.dirname(companion_path)
    master_name = os.path.splitext(os.path.basename(master_path))[0]
    stripped_name = master_name + '-parts-src.ily'
    stripped_path = os.path.join(companion_dir, stripped_name)
    
    with open(stripped_path, 'w', encoding='utf-8') as f:
        f.write(stripped)
    return True
