"""Scomponi una partitura in file separati per parte + ensemble.
Architettura:
- <master>-common.ily : config condivisa (language, include gui, paper, global)
- <master>-<Parte>.ly : include common + definisce note + \book parte
- <master>-ensemble.ly: include common + include tutte le parti + \book Score
Modifiche a <Parte>.ly si riflettono in ensemble.ly (grazie a include).
"""

import os
import re
import shutil
from datetime import datetime
from PyQt6.QtWidgets import (
    QMessageBox, QDialog, QVBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QDialogButtonBox,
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


def _extract_preamble(text):
    """Estrae solo \\language e \\include, NON \\version (va in ogni file)."""
    lines = []
    for line in text.split("\n")[:15]:
        s = line.strip()
        if (s.startswith("\\language") or s.startswith("\\include")):
            lines.append(line)
        elif s.startswith("\\pointAndClick") or s.startswith("\\version"):
            continue  # ignoriamo P&C e version (li gestiamo noi)
        elif s and not s.startswith("%"):
            break
    return "\n".join(lines)


def _find_definitions_for_part(text, st, all_defs):
    """Trova le definizioni di variabili usate dalla parte (violinoaOne...)."""
    block = text[st["start"]:st["end"]]
    used = set()
    for m in re.finditer(r"\\([a-zA-Z][a-zA-Z0-9_]*)", block):
        name = m.group(1)
        if name in ("new", "Staff", "with", "clef", "instrumentName",
                    "midiInstrument", "PianoStaff", "ChoirStaff",
                    "StaffGroup", "relative", "absolute", "fixed",
                    "global", "dita"):
            continue
        if name in all_defs:
            used.add(name)
    return used


def _find_all_definitions(text):
    """Trova TUTTE le definizioni di variabili (nome = ... { ... })."""
    defs = {}
    pat = re.compile(r"^([a-zA-Z][a-zA-Z0-9_]*)\s*=\s*", re.MULTILINE)
    for m in pat.finditer(text):
        name = m.group(1)
        if name in ("global", "dita", "header", "paper", "layout", "midi"):
            continue
        bo = text.find("{", m.end())
        if bo < 0:
            continue
        depth = 1
        pos = bo + 1
        while pos < len(text) and depth > 0:
            if text[pos] == "{":
                depth += 1
            elif text[pos] == "}":
                depth -= 1
            pos += 1
        if depth != 0:
            continue
        bc = pos - 1
        line_start = text.rfind("\n", 0, m.start()) + 1
        defs[name] = text[line_start:bc + 1]
    return defs


def split_parts_dialog(parent, ed, status_bar):
    """Dialog + scomposizione del file in parti separate (multi-file)."""
    filepath = getattr(ed, "filepath", None)
    if not filepath:
        QMessageBox.warning(parent, "Scomponi",
                            "Salva prima il file master (Ctrl+S).")
        return
    if not os.path.isfile(filepath):
        QMessageBox.warning(parent, "Scomponi",
                            f"Il file master non esiste:\n{filepath}")
        return

    text = ed.toPlainText()

    if _has_explicit_books(text):
        QMessageBox.information(
            parent, "Scomponi",
            "Questo file ha gia' blocchi \\book. GNU LilyPond genera gia' "
            "i PDF delle parti. Non serve scomporlo.")
        return

    try:
        staves = parent._parse_score_staves(text)
    except Exception as e:
        status_bar.showMessage(f"Errore parser: {e}", 4000)
        return

    if not staves:
        status_bar.showMessage("Nessuna parte trovata.", 3000)
        return

    dlg = QDialog(parent)
    dlg.setWindowTitle("Scomponi in file per parte")
    dlg.resize(600, 460)
    layout = QVBoxLayout(dlg)
    lbl = QLabel(
        "Crea un'architettura multi-file:\n"
        "  1. <nome>.ly -> <nome>.ly.original (backup)\n"
        "  2. <nome>-common.ily (version, language, include, paper, global)\n"
        "  3. <nome>-<Parte>.ly per ogni parte (note + book)\n"
        "  4. <nome>-ensemble.ly (include tutte le parti + book Score)\n\n"
        "Vantaggi:\n"
        "  - Compilare una parte e' 1-2s invece di 15s\n"
        "  - Modifiche a <Parte>.ly si riflettono in ensemble (via include)\n"
        "  - Modifiche a <common>.ily si riflettono in tutti\n\n"
        "Seleziona le parti da includere:")
    lbl.setWordWrap(True)
    layout.addWidget(lbl)

    list_widget = QListWidget()
    for i, st in enumerate(staves):
        label = st.get("label") or f"Parte {i+1}"
        it = QListWidgetItem(f"{label}")
        it.setData(Qt.ItemDataRole.UserRole, i)
        it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
        it.setCheckState(Qt.CheckState.Checked)
        list_widget.addItem(it)
    layout.addWidget(list_widget)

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
            selected.append(staves[it.data(Qt.ItemDataRole.UserRole)])

    if not selected:
        status_bar.showMessage("Nessuna parte selezionata.", 3000)
        return

    master_dir = os.path.dirname(filepath)
    master_base = os.path.splitext(os.path.basename(filepath))[0]

    # 1) Backup master
    base, ext = os.path.splitext(filepath)
    original_path = base + ".original" + ext
    if os.path.isfile(original_path):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        original_path = base + f".original_{ts}" + ext
    try:
        shutil.move(filepath, original_path)
        print(f"[SPLIT] Backup: {original_path}")
    except Exception as e:
        QMessageBox.critical(parent, "Errore",
                             f"Impossibile rinominare il master:\n{e}")
        return

    # 2) Estrai blocchi
    header = _extract_block(text, r"\\header\s*\{")
    paper = _extract_block(text, r"\\paper\s*\{")
    global_def = _extract_block(text, r"^global\s*=\s*\{")
    dita_def = _extract_block(text, r"^dita\s*=\s*\{")
    preamble = _extract_preamble(text)
    all_defs = _find_all_definitions(text)

    # 3) Scrivi common.ily (solo config, niente note, niente header)
    # Il version va in cima a ogni file principale, non qui.
    common_lines = []
    common_lines.append(r"\pointAndClickOn")
    common_lines.append("")
    if preamble:
        common_lines.append(preamble)
        common_lines.append("")
        
    common_lines.append(r"% Neutralizza \pageBreak per le parti individuali")
    common_lines.append("pageBreak = #(define-music-function () () (make-music 'SequentialMusic 'void #t))")
    common_lines.append("")
    
    if paper:
        common_lines.append(paper)
        common_lines.append("")
    if global_def:
        common_lines.append(global_def)
        common_lines.append("")
    if dita_def:
        common_lines.append(dita_def)
        common_lines.append("")

    common_path = os.path.join(master_dir, master_base + "-common.ily")
    try:
        with open(common_path, "w", encoding="utf-8") as f:
            f.write("\n".join(common_lines))
        print(f"[SPLIT] Scritto: {common_path}")
    except Exception as e:
        QMessageBox.critical(parent, "Errore",
                             f"Impossibile scrivere common.ily:\n{e}")
        return

    # 4) Per ogni parte: file .ly che include common + definisce note + book
    generated_parts = []  # (safe, path)
    for st in selected:
        label = st.get("label") or "Parte"
        safe = _safe_label(label)
        block = text[st["start"]:st["end"]]

        # Trova TUTTE le variabili usate da questa parte
        used_vars = _find_definitions_for_part(text, st, all_defs)

        part_lines = [
            '\\version "2.24.4"',
            f'\\include "{master_base}-common.ily"',
            "",
        ]
        # Scrivi le definizioni delle note (violinoaOne = ... ecc.)
        for vname in sorted(used_vars):
            def_text = all_defs[vname]
            def_text = def_text.replace('\\pageBreak', '')
            def_text = def_text.replace('\\stemUp', '')
            def_text = def_text.replace('\\stemDown', '')
            def_text = def_text.replace('\\stemNeutral', '')
            part_lines.append(def_text)
            part_lines.append("")

        # Book della parte
        part_lines.extend([
            "\\book {",
            f'  \\bookOutputName "{master_base}-{safe}"',
            "  \\bookpart {",
            "    \\score {",
        ])
        # Usa il blocco \new Staff originale
        for bline in block.split("\n"):
            bline = bline.replace('\\pageBreak', '')
            bline = bline.replace('\\stemUp', '')
            bline = bline.replace('\\stemDown', '')
            bline = bline.replace('\\stemNeutral', '')
            part_lines.append("      " + bline)
        part_lines.append("      \\layout { }")
        # Header DENTRO lo score (evita doppio titolo)
        if header:
            for hl in header.split("\n"):
                part_lines.append("      " + hl)
        part_lines.extend([
            "      \\midi { }",
            "    }",
            "  }",
            "}",
        ])

        part_path = os.path.join(master_dir,
                                 f"{master_base}-{safe}.ly")
        try:
            with open(part_path, "w", encoding="utf-8") as f:
                part_text = "\n".join(part_lines)
                part_text = part_text.replace(r'\stemUp', '').replace(r'\stemDown', '').replace(r'\stemNeutral', '').replace(r'\pageBreak', '')
                f.write(part_text)
            generated_parts.append((safe, part_path))
            print(f"[SPLIT] Scritto: {part_path} (note: {sorted(used_vars)})")
        except Exception as e:
            print(f"[SPLIT] Errore {part_path}: {e}")

    # 5) ensemble.ly: include common + include tutti i file parti + book Score
    ensemble_lines = [
        '\\version "2.24.4"',
        f'\\include "{master_base}-common.ily"',
        "",
    ]
    for safe, _ in generated_parts:
        ensemble_lines.append(f'\\include "{master_base}-{safe}.ly"')
    ensemble_lines.append("")

    # Book Score: usa le variabili delle note (non i book delle parti)
    ensemble_lines.append("\\book {")
    ensemble_lines.append(f'  \\bookOutputName "{master_base}-ensemble"')
    ensemble_lines.extend([
        "  \\bookpart {",
        "    \\score {",
        "      <<",
    ])
    for st in selected:
        block = text[st["start"]:st["end"]]
        # Estrai solo il \new Staff ... { ... } (senza usare le variabili
        # definite nella parte, perché sono già definite tramite include)
        for bline in block.split("\n"):
            ensemble_lines.append("        " + bline)
    ensemble_lines.extend([
        "      >>",
        "      \\layout { }",
    ])
    if header:
        for hl in header.split("\n"):
            ensemble_lines.append("      " + hl)
    ensemble_lines.extend([
        "      \\midi { }",
        "    }",
        "  }",
        "}",
    ])

    ensemble_path = os.path.join(master_dir,
                                 f"{master_base}-ensemble.ly")
    try:
        with open(ensemble_path, "w", encoding="utf-8") as f:
            ens_text = "\n".join(ensemble_lines)
            ens_text = ens_text.replace(r'\stemUp', '').replace(r'\stemDown', '').replace(r'\stemNeutral', '').replace(r'\pageBreak', '')
            f.write(ens_text)
        print(f"[SPLIT] Scritto: {ensemble_path}")
    except Exception as e:
        QMessageBox.critical(parent, "Errore",
                             f"Impossibile scrivere ensemble.ly:\n{e}")
        return

    # Apri ensemble.ly in nuova tab
    with open(ensemble_path, "r", encoding="utf-8") as f:
        ensemble_text = f.read()
    parent.add_new_tab(os.path.basename(ensemble_path),
                       ensemble_text, ensemble_path)

    QMessageBox.information(
        parent, "Scomposizione completata",
        f"Creati:\n"
        f"  - {master_base}.ly.original (backup)\n"
        f"  - {master_base}-common.ily (config)\n"
        f"  - {len(generated_parts)} file <nome>-<Parte>.ly\n"
        f"  - {master_base}-ensemble.ly\n\n"
        f"Modifica una parte e compilala (Ctrl+M) per PDF veloce.\n"
        f"Compila ensemble per aggiornare TUTTI i PDF.\n"
        f"Le modifiche alle parti si riflettono automaticamente "
        f"nell'ensemble.")
    status_bar.showMessage(
        f"Scomposizione completata. {len(generated_parts) + 2} file creati.",
        6000)
