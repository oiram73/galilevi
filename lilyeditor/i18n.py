import os
from PyQt6.QtCore import QLocale, QSettings
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QDockWidget, QLabel, QMenu, QPushButton, QTabWidget, QGroupBox, QCheckBox, QSpinBox, QLineEdit, QTableWidget, QComboBox

EN = {
"Messaggi GNU LilyPond": "GNU LilyPond messages", "Pronto": "Ready", "Dimensione pulsanti:": "Button size:",
"&Nuovo": "&New", "Nuovo da &Wizard...": "New from &Wizard...", "&Apri": "&Open",
"Apri dalla cartella del file attuale...": "Open from current file folder...", "File r&ecenti": "R&ecent files",
"&Salva": "&Save", "Salva &come...": "Save &as...", "&Ricarica documento": "&Reload document",
"Esporta &MusicXML...": "Export &MusicXML...", "&Importa MusicXML...": "&Import MusicXML...",
"Importa &MIDI...": "Import &MIDI...", "Esporta &Audio (OGG/MP3/WAV)...": "Export &Audio (OGG/MP3/WAV)...",
"Esporta &Video (MP4)...": "Export &Video (MP4)...", "&Estrai parti strumentali...": "&Extract instrumental parts...",
"&Scomponi in file per parte...": "&Split into part files...", "Ripristina sessione all'avvio": "Restore session on startup",
"&Esci": "&Exit", "&Modifica": "&Edit", "&Annulla": "&Undo", "Inserisci \\include \"gui.ly\" (dita)": "Insert \\include \"gui.ly\" (fingering)",
"Personalizza diteggiatura...": "Customise fingering...", "&Ripeti": "&Redo", "&Taglia": "Cu&t", "&Copia": "&Copy",
"&Incolla": "&Paste", "&Duplica nota/selezione": "&Duplicate note/selection", "&Trasponi...": "&Transpose...",
"Duplica &battuta...": "Duplicate &measure...", "Una riga, una battuta": "One line, one measure",
"Mostra/nascondi numeri di battuta": "Show/hide measure numbers", "C&ommenta/Decommenta": "Co&mment/Uncomment",
"Raggruppa multi-pause (R1*N)": "Group multi-rests (R1*N)", "Unisci markup in colonna": "Merge markup in column",
"Inverti markup adiacenti": "Swap adjacent markup", "&Racchiudi in...": "&Enclose in...",
"&Terzina (\\tuplet 3/2)": "&Triplet (\\tuplet 3/2)", "&Gruppo irregolare...": "&Irregular group...",
"&Reindenta tutto il file": "&Reindent whole file", "&Pulisci durate ridondanti": "&Clean redundant durations",
"&Converti voce: relative/assoluto...": "&Convert voice: relative/absolute...", "Vai a &parentesi corrispondente": "Go to matching &bracket",
"🔎 &Cerca...": "🔎 &Find...", "Cerca successi&vo": "Find &next", "Cerca &precedente": "Find &previous",
"⚙ &Impostazioni...": "⚙ &Settings...", "&Compila": "&Build", "&Compila GNU LilyPond": "&Compile GNU LilyPond",
"Aggiorna con &convert-ly": "Update with &convert-ly", "🔄 &Rigenera indice pagine": "🔄 &Regenerate page index",
"&Visualizza": "&View", "📊 &Barra-sequencer": "📊 &Bar sequencer", "🔍 &Lente d'ingrandimento PDF": "🔍 PDF &magnifier",
"📖 Pagine affiancate": "📖 Side-by-side pages", "Confronta con PDF...": "Compare with PDF...",
"&Documenti": "&Documents", "&Sessioni": "&Sessions", "A&iuto": "&Help", "📕 &Manuale GalileVi": "📕 GalileVi &Manual",
"⌨ &Comandi da tastiera": "⌨ &Keyboard shortcuts", "📖 &Documentazione GNU LilyPond": "📖 GNU LilyPond &Documentation",
"ℹ &Informazioni su GalileVi": "ℹ &About GalileVi", "☕ &Sostieni GalileVi": "☕ &Support GalileVi",
"Offerta su Ko-fi": "Donate on Ko-fi", "File modificato esternamente": "File modified externally",
"Mantieni versione attuale": "Keep current version", "Ricarica file": "Reload file",
"Compilazione in corso...": "Compiling...",
}

def ui_language():
    forced = os.environ.get("GALILEVI_LANG", "").strip().lower()
    if forced:
        return forced[:2]
    saved = QSettings("LilyEditor", "LilyPondEditor").value("ui_language", "")
    if saved:
        return str(saved)[:2]
    return QLocale.system().name()[:2]

def translate_widget(root):
    if ui_language() == "it":
        return
    for cls in (QAction, QMenu, QDockWidget, QLabel, QPushButton, QGroupBox, QCheckBox):
        for obj in root.findChildren(cls):
            try:
                text = obj.title() if isinstance(obj, QGroupBox) else obj.text() if hasattr(obj, "text") else obj.windowTitle()
            except Exception:
                continue
            if text in EN:
                if cls is QDockWidget:
                    obj.setWindowTitle(EN[text])
                elif cls is QGroupBox:
                    obj.setTitle(EN[text])
                else:
                    obj.setText(EN[text])
            for getter, setter in [("toolTip", "setToolTip"), ("statusTip", "setStatusTip")]:
                if hasattr(obj, getter):
                    tip = getattr(obj, getter)()
                    if tip in EN:
                        getattr(obj, setter)(EN[tip])
    if hasattr(root, "windowTitle") and root.windowTitle() in EN:
        root.setWindowTitle(EN[root.windowTitle()])
    for combo in root.findChildren(QComboBox):
        for i in range(combo.count()):
            if combo.itemText(i) in EN:
                combo.setItemText(i, EN[combo.itemText(i)])
    for edit in root.findChildren(QLineEdit):
        if edit.placeholderText() in EN:
            edit.setPlaceholderText(EN[edit.placeholderText()])
    for table in root.findChildren(QTableWidget):
        for i in range(table.columnCount()):
            item = table.horizontalHeaderItem(i)
            if item and item.text() in EN:
                item.setText(EN[item.text()])
        for r in range(table.rowCount()):
            for c in range(table.columnCount()):
                item = table.item(r, c)
                if item and item.text() in EN:
                    item.setText(EN[item.text()])
    for spin in root.findChildren(QSpinBox):
        if spin.specialValueText() in EN:
            spin.setSpecialValueText(EN[spin.specialValueText()])
    for tabs in root.findChildren(QTabWidget):
        for i in range(tabs.count()):
            if tabs.tabText(i) in EN:
                tabs.setTabText(i, EN[tabs.tabText(i)])
    if hasattr(root, "statusBar") and root.statusBar() and root.statusBar().currentMessage() in EN:
        root.statusBar().showMessage(EN[root.statusBar().currentMessage()])
EN.update({
"Ricarica &automatica (modifiche esterne)": "Auto &reload (external changes)",
"Nuovo file vuoto": "New empty file", "Nuovo da Wizard (Ctrl+Shift+N)": "New from Wizard (Ctrl+Shift+N)",
"Apri file esistente": "Open existing file", "Salva (Ctrl+S)": "Save (Ctrl+S)",
"Salva con nome (Ctrl+Shift+S)": "Save as (Ctrl+Shift+S)", "Annulla (Ctrl+Z)": "Undo (Ctrl+Z)",
"Ripeti (Ctrl+Y)": "Redo (Ctrl+Y)", "Cerca (Ctrl+F)": "Find (Ctrl+F)",
"Sostituisci (apre la barra di ricerca)": "Replace (opens find bar)",
"Reindenta tutto il file (Ctrl+Shift+I)": "Reindent whole file (Ctrl+Shift+I)",
"Esporta Audio (OGG/MP3/WAV)": "Export Audio (OGG/MP3/WAV)", "Esporta Video": "Export Video",
"Esporta MusicXML": "Export MusicXML", "Importa MusicXML": "Import MusicXML", "Importa MIDI": "Import MIDI",
"Font Testo (Applica font personalizzato)": "Text Font (apply custom font)",
"Mostra/nascondi numeri di battuta": "Show/hide measure numbers",
"Duplica nota/selezione (Ctrl+D)": "Duplicate note/selection (Ctrl+D)",
"Trasponi... (Ctrl+Shift+Y)": "Transpose... (Ctrl+Shift+Y)",
"Scomponi in file per parte...": "Split into part files...",
"Apri/chiudi Inserimento Veloce (Ctrl+I)": "Open/close Quick Insert (Ctrl+I)",
"Rimuovi i pdf individuali dei singoli brani": "Remove individual piece PDFs",
"Rigenera indice pagine (1-3 min)": "Regenerate page index (1-3 min)",
"Attiva/Disattiva Point & Click": "Enable/Disable Point & Click",
"Compila GNU LilyPond (Ctrl+M)": "Compile GNU LilyPond (Ctrl+M)",
"Inserisci/Vai al blocco \\paper": "Insert/Go to \\paper block",
"Stampa PDF": "Print PDF", "Vai alla pagina (Invio per confermare)": "Go to page (Enter to confirm)",
"Pagina precedente": "Previous page", "Pagina successiva": "Next page",
"Rimpicciolisci": "Zoom out", "Ingrandisci": "Zoom in",
"Apri con visualizzatore esterno": "Open with external viewer",
"Cambia tema (Scuro / Chiaro)": "Change theme (Dark / Light)",
})
EN.update({
"Impostazioni GalileVi": "GalileVi Settings", "Generale": "General", "Aspetto": "Appearance",
"Dimensione testo Finestre e Menu:": "Window and menu text size:",
"Dimensione testo Codice GNU LilyPond:": "GNU LilyPond code text size:", "Carattere dell'Editor:": "Editor font:",
"ogni": "every", "Autocompilazione dopo:": "Auto-compile after:", "Tema:": "Theme:",
"Personalizza editor...": "Customise editor...", "Personalizza interfaccia...": "Customise interface...",
"Salva tema come...": "Save theme as...", "Elimina tema": "Delete theme", "Esporta...": "Export...",
"Applica e Salva": "Apply and Save", "Impostazioni aggiornate con successo.": "Settings updated successfully.",
})
EN.update({
"GNU LilyPond e PDF": "GNU LilyPond and PDF", "Importa...": "Import...",
"Dimensioni Pulsanti": "Button sizes", "Piccola": "Small", "Normale": "Normal", "Grande": "Large",
"Eseguibile GNU LilyPond": "GNU LilyPond executable", "Eseguibile:": "Executable:", "Sfoglia...": "Browse...",
"Versione:": "Version:", "Rileva versioni": "Detect versions",
"Cartella inclusioni (gui.ly)": "Include folder (gui.ly)", "Cartella:": "Folder:",
"Visualizzatore PDF e MIDI": "PDF and MIDI viewer", "Margine barra MIDI (px):": "MIDI bar margin (px):",
"Soglia sistemi PDF (pt):": "PDF system threshold (pt):", "Animazione cambio pagina:": "Page change animation:",
"disattivata": "disabled", "Ritardo barra MIDI:": "MIDI bar delay:",
"Resta in modalità diteggiatura:": "Stay in fingering mode:",
})
EN.update({
"Inserimento Veloce": "Quick Insert", "Struttura": "Structure",
"Salva sessione": "Save session", "Nuova sessione...": "New session...",
"Nessuna sessione": "No session", "Rinomina una sessione...": "Rename a session...",
"Imposta cartella di lavoro...": "Set working folder...",
"Apri cartella di lavoro nel file manager": "Open working folder in file manager",
"Apri cartella d'origine nel file manager": "Open source folder in file manager",
"Elimina una sessione...": "Delete a session...",
})
EN.update({
"Comandi da tastiera": "Keyboard shortcuts", "Cerca comando o scorciatoia...": "Search command or shortcut...",
"Comando": "Command", "Scorciatoia": "Shortcut", "Chiudi scheda": "Close tab", "✕ Chiudi": "✕ Close",
"Manuale GalileVi": "GalileVi Manual", "Cerca:": "Search:", "cerca nel manuale...": "search the manual...",
"Cerca": "Search", "Lingua:": "Language:", "Apri PDF del manuale": "Open manual PDF",
})
EN.update({"&Chiudi": "&Close", "Chiudi": "Close", "Italiano": "English"})
