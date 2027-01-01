"""Dialog per convert-ly: mostra diff e applica conversione GNU LilyPond."""
import os
import subprocess
import difflib
import html
import shutil

from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTextEdit, QFileDialog, QMessageBox, QFormLayout,
)
from PyQt6.QtGui import QFont, QTextOption


def _find_convert_ly():
    exe = shutil.which("convert-ly")
    if exe:
        return exe
    candidates = [
        "/usr/bin/convert-ly",
        "/usr/local/bin/convert-ly",
        os.path.expanduser("~/bin/convert-ly"),
    ]
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


class ConvertLyDialog(QDialog):
    def __init__(self, parent=None, file_path=None):
        super().__init__(parent)
        self.setWindowTitle("convert-ly — aggiorna versione GNU LilyPond")
        self.resize(900, 700)
        self._converted_text = None
        self._original_text = None
        self._target_path = file_path

        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.edit_path = QLineEdit()
        if file_path:
            self.edit_path.setText(file_path)
        btn_browse = QPushButton("Sfoglia...")
        btn_browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.edit_path)
        row.addWidget(btn_browse)
        form.addRow("File:", row)

        self.edit_from = QLineEdit()
        self.edit_from.setPlaceholderText("(auto: da \\version del file)")
        form.addRow("Da versione:", self.edit_from)

        self.edit_to = QLineEdit()
        self.edit_to.setPlaceholderText("(auto: versione di convert-ly installata)")
        form.addRow("A versione:", self.edit_to)

        layout.addLayout(form)

        bar = QHBoxLayout()
        self.btn_run = QPushButton("Esegui convert-ly")
        self.btn_run.clicked.connect(self._run)
        self.btn_apply = QPushButton("Applica al file")
        self.btn_apply.setEnabled(False)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_save_as = QPushButton("Salva come...")
        self.btn_save_as.setEnabled(False)
        self.btn_save_as.clicked.connect(self._save_as)
        bar.addWidget(self.btn_run)
        bar.addWidget(self.btn_apply)
        bar.addWidget(self.btn_save_as)
        bar.addStretch()
        btn_close = QPushButton("Chiudi")
        btn_close.clicked.connect(self.reject)
        bar.addWidget(btn_close)
        layout.addLayout(bar)

        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.output.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.output.setWordWrapMode(QTextOption.WrapMode.WrapAnywhere)
        f = QFont("monospace")
        f.setStyleHint(QFont.StyleHint.TypeWriter)
        self.output.setFont(f)
        layout.addWidget(self.output, 1)

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

        self._exe = _find_convert_ly()
        if not self._exe:
            self.btn_run.setEnabled(False)
            self.lbl_status.setText("convert-ly non trovato nel PATH.")
        else:
            self.lbl_status.setText(f"convert-ly: {self._exe}")

    def _browse(self):
        start = os.path.dirname(self.edit_path.text()) if self.edit_path.text() else os.path.expanduser("~")
        path, _ = QFileDialog.getOpenFileName(
            self, "Scegli file GNU LilyPond", start,
            "GNU LilyPond (*.ly);;Tutti i file (*)"
        )
        if path:
            self.edit_path.setText(path)

    def _run(self):
        path = self.edit_path.text().strip()
        if not path or not os.path.isfile(path):
            QMessageBox.warning(self, "File mancante", "Seleziona un file .ly valido.")
            return
        if not self._exe:
            return

        try:
            with open(path, "r", encoding="utf-8") as fh:
                original = fh.read()
        except Exception as e:
            QMessageBox.critical(self, "Errore lettura", str(e))
            return

        cmd = [self._exe, "-l", "PROGRESS"]
        from_v = self.edit_from.text().strip()
        to_v = self.edit_to.text().strip()
        if from_v:
            cmd.append(f"--from={from_v}")
        if to_v:
            cmd.append(f"--to={to_v}")
        cmd.append(path)

        self.output.setPlainText("Esecuzione: " + " ".join(cmd) + "\n\n")
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            QMessageBox.warning(self, "Timeout", "convert-ly non ha risposto entro 120s.")
            return
        except Exception as e:
            QMessageBox.critical(self, "Errore esecuzione", str(e))
            return

        converted = proc.stdout
        log_text = proc.stderr

        if proc.returncode != 0 and not converted:
            self.output.setPlainText("convert-ly fallito.\n\n--- stderr ---\n" + log_text)
            return

        self._original_text = original
        self._converted_text = converted
        self._target_path = path

        self.output.setHtml(self._build_html(original, converted, log_text))

        diff = list(difflib.unified_diff(
            original.splitlines(), converted.splitlines(), lineterm=""
        ))
        n_add = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
        n_del = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))

        if converted == original:
            self.btn_apply.setEnabled(False)
            self.btn_save_as.setEnabled(True)
            self.lbl_status.setText("Nessuna modifica: il file è già alla versione corrente.")
        else:
            self.btn_apply.setEnabled(True)
            self.btn_save_as.setEnabled(True)
            self.lbl_status.setText(f"Conversione completata: +{n_add} / -{n_del} righe.")

    def _build_html(self, original, converted, log_text):
        def esc(s):
            return html.escape(s)

        parts = []
        if log_text.strip():
            parts.append("<h3>Log convert-ly</h3>")
            parts.append("<pre style='background:#222;color:#ddd;padding:6px;white-space:pre-wrap;overflow-wrap:anywhere;'>"
                         + esc(log_text) + "</pre>")
        parts.append("<h3>Diff</h3>")
        diff = list(difflib.unified_diff(
            original.splitlines(),
            converted.splitlines(),
            fromfile="originale",
            tofile="convertito",
            lineterm=""
        ))
        if not diff:
            parts.append("<p><i>Nessuna differenza.</i></p>")
            return "".join(parts)

        parts.append("<pre style='font-family:monospace;white-space:pre-wrap;overflow-wrap:anywhere;'>")
        for line in diff:
            if line.startswith("+++") or line.startswith("---") or line.startswith("@@"):
                parts.append(f"<span style='color:#888;'>{esc(line)}</span>\n")
            elif line.startswith("+"):
                parts.append(f"<span style='color:#0a0;background:#eaffea;'>{esc(line)}</span>\n")
            elif line.startswith("-"):
                parts.append(f"<span style='color:#c00;background:#ffeaea;'>{esc(line)}</span>\n")
            else:
                parts.append(esc(line) + "\n")
        parts.append("</pre>")
        return "".join(parts)

    def _apply(self):
        if self._converted_text is None or not self._target_path:
            return
        path = self._target_path
        backup = path + ".bak_convertly"
        parent = self.parent()
        if parent is not None and hasattr(parent, "_self_written_paths"):
            parent._self_written_paths.add(path)
            parent._self_written_paths.add(os.path.abspath(path))
        try:
            if not os.path.exists(backup):
                shutil.copy2(path, backup)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(self._converted_text)
        except Exception as e:
            QMessageBox.critical(self, "Errore scrittura", str(e))
            return

        self.lbl_status.setText(f"File aggiornato: {path} (backup: {backup})")
        self.btn_apply.setEnabled(False)

        parent = self.parent()
        if parent is not None:
            if hasattr(parent, "_register_watch_for_path"):
                parent._register_watch_for_path(path)
            if hasattr(parent, "_remember_stat"):
                parent._remember_stat(path)
        if parent is not None:
            reloaded = False
            try:
                if hasattr(parent, "tabs"):
                    for i in range(parent.tabs.count()):
                        w = parent.tabs.widget(i)
                        fp = getattr(w, "filepath", None) or getattr(w, "_unsaved_tmp_path", None) or getattr(w, "_file_path", None) or getattr(w, "file_path", None)
                        if fp == path:
                            with open(path, "r", encoding="utf-8") as fh:
                                content = fh.read()
                            cursor = w.textCursor()
                            pos = cursor.position()
                            w.blockSignals(True)
                            try:
                                w.setPlainText(content)
                                cursor = w.textCursor()
                                cursor.setPosition(min(pos, len(content)))
                                w.setTextCursor(cursor)
                                w.document().setModified(not getattr(w, "filepath", None))
                            finally:
                                w.blockSignals(False)
                            parent.tabs.setCurrentIndex(i)
                            reloaded = True
                            break
            except Exception:
                pass
            if not reloaded and hasattr(parent, "open_specific_file"):
                try:
                    parent.open_specific_file(path)
                except Exception:
                    pass

    def _save_as(self):
        if self._converted_text is None:
            return
        out, _ = QFileDialog.getSaveFileName(
            self, "Salva convertito come",
            self._target_path or os.path.expanduser("~"),
            "GNU LilyPond (*.ly);;Tutti i file (*)"
        )
        if not out:
            return
        try:
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(self._converted_text)
        except Exception as e:
            QMessageBox.critical(self, "Errore scrittura", str(e))
            return
        self.lbl_status.setText(f"Salvato: {out}")
