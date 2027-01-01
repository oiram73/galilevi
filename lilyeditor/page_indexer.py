"""
page_indexer.py — Indice pagina -> file per progetti GNU LilyPond multi-file (\\include).

Costruisce una mappa che dice "le pagine da N a M del PDF combinato
appartengono al file X", per instradare correttamente i click (sul testo o
sulle note) verso il file sorgente giusto quando il point-and-click e'
disattivato di proposito (es. per non appesantire un progetto sincronizzato
via cloud).

Strategia: compiliamo UNA VOLTA un wrapper temporaneo in una cartella di
sistema (mai dentro il progetto), con \\pointAndClickOn forzato, e leggiamo
i link "textedit:" che GNU LilyPond genera pagina per pagina. Questi link
puntano esattamente al file sorgente che ha generato ogni nota, quindi la
mappa e' precisa al 100% e non richiede alcuna ipotesi sui titoli o sugli
header dei singoli file.

Il PDF ufficiale del progetto NON viene mai toccato: resta piccolo e
senza point-and-click. L'hash SHA-256 di tutti i file .ly raggiungibili
dal master viene salvato insieme all'indice per capire quando e' il momento
di ricostruirlo.

L'indice viene salvato in un file JSON ACCANTO al file master (es.
"Programma.ly" -> "Programma.pageindex.json"), quindi viaggia con il
progetto su qualunque dispositivo o con altri utenti in condivisione.
"""
import os
import re
import json
import hashlib
import subprocess
import shutil
import tempfile
import urllib.parse

try:
    import pymupdf as fitz
except ImportError:
    try:
        try:
            import pymupdf as fitz  # PyMuPDF >= 1.24
        except ImportError:
            import fitz  # PyMuPDF < 1.24
    except ImportError:
        fitz = None

from PyQt6.QtCore import QThread, pyqtSignal

from .compiler import _get_lilypond_cmd


# Riferimento al processo lilypond attualmente attivo (per consentire
# l'interruzione dell'indicizzazione dall'esterno).
_ACTIVE_PROCESS = None


def _kill_active_process():
    """Termina lilypond (e il suo gruppo di processi nice/ionice) se in corso."""
    global _ACTIVE_PROCESS
    if _ACTIVE_PROCESS is None:
        return
    import signal
    proc = _ACTIVE_PROCESS
    _ACTIVE_PROCESS = None
    try:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass
        try:
            proc.wait(timeout=3)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
    except Exception:
        pass



INCLUDE_RE = re.compile(r'\\include\s*"([^"]+)"')


def _index_path_for(master_path):
    base, _ext = os.path.splitext(master_path)
    return base + '.pageindex.json'


def parse_includes(master_path):
    """Elenco ordinato di (percorso_relativo, percorso_assoluto) dei file
    inclusi DIRETTAMENTE dal file master, nell'ordine in cui compaiono.
    Ignora le righe commentate con '%'. Solo i file esistenti."""
    master_dir = os.path.dirname(os.path.abspath(master_path))
    result = []
    try:
        with open(master_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith('%'):
                    continue
                code_part = line.split('%', 1)[0]
                m = INCLUDE_RE.search(code_part)
                if not m:
                    continue
                rel = m.group(1)
                abs_path = os.path.normpath(os.path.join(master_dir, rel))
                if os.path.isfile(abs_path):
                    result.append((rel, abs_path))
    except Exception:
        pass
    return result


def _all_included_files(master_path):
    """Cammina ricorsivamente tutti gli \\include a partire dal master e
    ritorna l'insieme dei percorsi assoluti dei file .ly raggiungibili
    (compreso il master stesso). Serve per l'hash chain."""
    seen = set()
    stack = [os.path.abspath(master_path)]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        for _rel, abs_path in parse_includes(current):
            if abs_path not in seen:
                stack.append(abs_path)
    return seen


def _hash_chain_of_files(paths):
    """Hash SHA-256 che cambia se uno qualsiasi dei file cambia."""
    h = hashlib.sha256()
    for p in sorted(paths):
        try:
            with open(p, 'rb') as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    h.update(chunk)
        except Exception:
            h.update(b'<unreadable>')
    return h.hexdigest()


def _copy_and_strip(master_path, dest_dir):
    """Copia il master e tutti i file inclusi (transitivamente) in
    dest_dir, MANTENENDO la struttura delle sottocartelle, rimuovendo
    \\bookOutputName e \\bookOutputSuffix da ogni file.

    Ritorna il nome file del master copiato (relativo a dest_dir).
    """
    import re as _re
    master_abs = os.path.abspath(master_path)
    master_dir = os.path.dirname(master_abs)
    master_name = os.path.basename(master_abs)

    # BFS: copia il master, poi tutti gli \include (transitivamente)
    to_process = [master_abs]
    processed = set()
    while to_process:
        current = to_process.pop(0)
        if current in processed:
            continue
        processed.add(current)
        if not os.path.isfile(current):
            continue
        try:
            with open(current, encoding="utf-8") as f:
                content = f.read()
        except Exception:
            continue

        # Calcola il path relativo rispetto a master_dir per preservare
        # la struttura delle sottocartelle
        try:
            rel = os.path.relpath(current, master_dir)
        except ValueError:
            rel = os.path.basename(current)
        dest = os.path.join(dest_dir, rel)
        dest_parent = os.path.dirname(dest)
        if dest_parent and not os.path.isdir(dest_parent):
            try:
                os.makedirs(dest_parent, exist_ok=True)
            except Exception:
                pass

        if os.path.abspath(dest) != os.path.abspath(current):
            try:
                shutil.copy2(current, dest)
            except Exception:
                pass

        # Trova tutti gli \include "X" (non commentati)
        clean = _re.sub(r"%[^\n]*", "", content)
        for m in _re.finditer(r'\\include\\s+"([^"]+)"', clean):
            inc = m.group(1)
            # Risolvi path relativo a current dir
            inc_abs = inc if os.path.isabs(inc) else os.path.join(
                os.path.dirname(current), inc)
            if os.path.isfile(inc_abs):
                to_process.append(os.path.abspath(inc_abs))

    # Ora strip \\bookOutputName / \\bookOutputSuffix da ogni file in dest_dir
    for root, dirs, files in os.walk(dest_dir):
        for fname in files:
            if not (fname.endswith(".ly") or fname.endswith(".ily")):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, encoding="utf-8") as f:
                    content = f.read()
            except Exception:
                continue
            new_content = _re.sub(
                r'\\\\bookOutputName\\s+"[^"]*"', "", content)
            new_content = _re.sub(
                r'\\\\bookOutputSuffix\\s+"[^"]*"', "", new_content)
            if new_content != content:
                try:
                    with open(fpath, "w", encoding="utf-8") as f:
                        f.write(new_content)
                except Exception:
                    pass

    return master_name
def _pick_best_wrapper_pdf(tmp_dir):
    """Tra i PDF generati dal wrapper (wrapper.pdf, wrapper-1.pdf, ...),
    sceglie quello con piu' file distinti nei link textedit (esclusi
    .ily e .ly di config). Se nessuno ha link, ritorna wrapper.pdf o
    il primo PDF trovato."""
    if fitz is None:
        return None
    candidates = []
    for fname in os.listdir(tmp_dir):
        if not fname.startswith("wrapper") or not fname.endswith(".pdf"):
            continue
        fpath = os.path.join(tmp_dir, fname)
        try:
            doc = fitz.open(fpath)
        except Exception:
            continue
        files = set()
        for page in doc:
            for link in page.get_links():
                uri = link.get('uri', '')
                if not uri.startswith('textedit:'):
                    continue
                try:
                    cleaned = urllib.parse.unquote(uri).replace(
                        'textedit://', '').replace('textedit:', '')
                    if cleaned.startswith('//'):
                        cleaned = cleaned[1:]
                    parts = cleaned.split(':')
                    nums = []
                    while parts and parts[-1].isdigit():
                        nums.insert(0, parts.pop())
                    fpath_link = ":".join(parts)
                    if fpath_link:
                        # Escludi .ily (config) dal conteggio
                        if fpath_link.endswith(".ily"):
                            continue
                        files.add(os.path.normpath(fpath_link))
                except Exception:
                    continue
        npages = len(doc)
        doc.close()
        candidates.append((len(files), npages, fname, fpath))
    if not candidates:
        return None
    # Ordina per (n_file desc, n_pagine desc, nome asc)
    candidates.sort(key=lambda x: (-x[0], -x[1], x[2]))
    best = candidates[0]
    print(f"[PAGEINDEX] scelto PDF: {best[2]} "
          f"({best[0]} file, {best[1]} pagine)")
    return best[3]


def _count_pages_from_wrapper(master_path, include_path, master_dir, log=None, stop_check=None):
    """Compila un wrapper temporaneo con P&C forzato e ritorna, per ogni
    pagina, la lista [(y_top, file_abs), ...] ordinata per y crescente.
    Ogni entry rappresenta l'inizio di un file su quella pagina: cliccando
    a y >= y_top si seleziona il file corrispondente. Cosi' pagine con
    piu' lezioni (es. Scale.ly) funzionano correttamente.
    """
    if fitz is None:
        if log:
            log("pymupdf non disponibile, impossibile leggere i link del PDF.")
        return None

    lilypond_cmd = _get_lilypond_cmd()
    if not os.path.exists(lilypond_cmd):
        if log:
            log(f"GNU LilyPond non trovato in {lilypond_cmd}")
        return None

    with tempfile.TemporaryDirectory(prefix="lily_pageindex_") as tmp:
        wrapper_path = os.path.join(tmp, "wrapper.ly")
        # Copia master + tutti gli include nella tmp dir con strip di
        # \\bookOutputName / \\bookOutputSuffix. Cosi' GNU LilyPond genera
        # wrapper.pdf (o wrapper-1.pdf, ...) invece di N PDF con nomi
        # custom.
        # Il wrapper referenzia il master originale con path assoluto,
        # e passa -I master_dir a GNU LilyPond, cosi' gli \include con
        # sottocartelle (es. "10Duo/02Duetto.ly") vengono risolti.
        master_abs = os.path.abspath(master_path)
        with open(wrapper_path, "w", encoding="utf-8") as f:
            f.write('\\version "2.24.4"\n')
            f.write('\\pointAndClickOn\n')
            f.write('pointAndClickOff = \\pointAndClickOn\n')
            f.write(f'\\include "{master_abs}"\n')

        cmd = [lilypond_cmd]
        # Master dir: per risolvere gli \include con path relativi
        # (es. "10Duo/02Duetto.ly", "gui.ly" se sta in master_dir)
        cmd.extend(['-I', os.path.dirname(master_abs)])
        # Include path utente: per risolvere "gui.ly" se sta in una
        # cartella diversa da master_dir (configurata in Impostazioni)
        if include_path:
            cmd.extend(['-I', include_path])
        cmd.extend(['--pdf', 'wrapper.ly'])

        # Priorita' bassa: la compilazione del wrapper non deve mai
        # rallentare il lavoro dell'utente. Con nice 19 il kernel da'
        # sempre precedenza a qualsiasi altra cosa stia facendo.
        full_cmd = cmd
        if shutil.which('nice'):
            full_cmd = ['nice', '-n', '19']
            if shutil.which('ionice'):
                full_cmd.extend(['ionice', '-c', '3'])
            full_cmd.extend(cmd)

        global _ACTIVE_PROCESS
        import time
        try:
            proc = subprocess.Popen(
                full_cmd,
                cwd=tmp,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception as e:
            if log:
                log(f"Errore avviando lilypond per l'indicizzazione: {e}")
            return None

        _ACTIVE_PROCESS = proc
        try:
            start_time = time.time()
            while proc.poll() is None:
                if stop_check and stop_check():
                    _kill_active_process()
                    if log:
                        log("Indicizzazione interrotta.")
                    return None
                if time.time() - start_time > 1800:
                    _kill_active_process()
                    if log:
                        log("Timeout indicizzazione (30 min), interrotta.")
                    return None
                time.sleep(0.5)
        finally:
            _ACTIVE_PROCESS = None

        # Scegli il PDF migliore (multi-book -> quello con piu' file)
        wrapper_pdf = _pick_best_wrapper_pdf(tmp)
        if wrapper_pdf is None or not os.path.exists(wrapper_pdf):
            if log:
                log("Il wrapper non ha prodotto alcun PDF.")
            return None

        # Estrai i link textedit pagina per pagina
        try:
            doc = fitz.open(wrapper_pdf)
        except Exception as e:
            if log:
                log(f"Errore aprendo il PDF temporaneo: {e}")
            return None

        results = []
        for i in range(len(doc)):
            page = doc[i]
            page_num_1based = i + 1
            try:
                links = page.get_links()
            except Exception:
                links = []
            # Raccogli (y_top, file) di ogni link textedit della pagina.
            # y_top e' la coordinata PDF (0 = alto pagina). Per ogni file
            # ci interessa la Y MINIMA (il punto in cui compare per la
            # prima volta sulla pagina).
            file_min_y = {}
            for l in links:
                uri = l.get('uri', '')
                if not uri.startswith('textedit:'):
                    continue
                try:
                    decoded = urllib.parse.unquote(uri)
                    cleaned = decoded.replace('textedit://', '').replace('textedit:', '')
                    if cleaned.startswith('//'):
                        cleaned = cleaned[1:]
                    parts = cleaned.split(':')
                    nums = []
                    while parts and parts[-1].isdigit():
                        nums.insert(0, parts.pop())
                    file_path = ":".join(parts)
                    if not file_path:
                        continue
                    file_path = os.path.normpath(file_path)
                    if not os.path.isfile(file_path):
                        continue
                    if "/share/lilypond/" in file_path:
                        continue
                    # Y top del rettangolo del link
                    rect = l.get('from')
                    if rect is None:
                        continue
                    y_top = float(rect.y0)
                    prev = file_min_y.get(file_path)
                    if prev is None or y_top < prev:
                        file_min_y[file_path] = y_top
                except Exception:
                    continue

            if file_min_y:
                # file_min_y = {path: y_top}. Vogliamo [(y_top, path), ...]
                # ordinato per y crescente (primo = in cima alla pagina).
                page_entries = sorted(
                    ((y, p) for p, y in file_min_y.items()),
                    key=lambda item: item[0]
                )
                results.append((page_num_1based, page_entries))
            else:
                results.append((page_num_1based, None))

        doc.close()
        return results


def _build_page_map(pages_and_files):
    """Da [(pagina, [(y_top, file_abs), ...] | None), ...] costruisce
    il dict {page_num_1based: [(y_top, rel_path), ...]} ordinato per y,
    riempiendo le pagine senza link con il file della pagina precedente
    (ereditarieta' del primo file)."""
    page_map = {}
    last_files = None  # lista di (y, file) del precedente file-filled
    for page_num, entries in pages_and_files:
        if entries is None:
            # Pagina senza link: eredita i file della pagina precedente
            if last_files:
                page_map[page_num] = list(last_files)
            continue
        # entries: [(y_top, file_abs), ...]
        page_map[page_num] = list(entries)
        last_files = list(entries)
    return page_map


def build_page_index(master_path, include_path=None, log=None, force=False, stop_check=None):
    """Ritorna il dict {page_num_1based: [(y_top_pdf, abs_path), ...]}
    costruendo/leggendo l'indice JSON accanto al master. La mappa permette
    di scegliere il file in base alla Y del click (pagine con piu' lezioni)."""
    master_path = os.path.abspath(master_path)
    master_dir = os.path.dirname(master_path)
    index_file = _index_path_for(master_path)

    all_files = _all_included_files(master_path)
    current_hash = _hash_chain_of_files(all_files)

    # Prova la cache
    if not force and os.path.exists(index_file):
        try:
            with open(index_file, 'r', encoding='utf-8') as f:
                cached = json.load(f)
            if cached.get('version') == 3 and cached.get('hash') == current_hash:
                cached_pages = cached.get('pages', {})
                if cached_pages:
                    if log:
                        log(f"Indice pagine in cache (hash invariato, {len(cached_pages)} pagine).")
                    result = {}
                    for k, entries in cached_pages.items():
                        page_num = int(k)
                        result[page_num] = [
                            (y, os.path.normpath(os.path.join(master_dir, rel)))
                            for y, rel in entries
                        ]
                    return result
        except Exception:
            pass

    # Ricompila
    if log:
        log(f"Indicizzo {len(all_files)} file .ly compilando il PDF combinato con point-and-click temporaneo...")
        log("(puo' richiedere 1-3 minuti)")

    pages_and_files = _count_pages_from_wrapper(
        master_path, include_path, master_dir, log=log, stop_check=stop_check
    )
    if not pages_and_files:
        if stop_check and stop_check():
            if log:
                log("Indicizzazione annullata.")
        else:
            if log:
                log("Indicizzazione fallita.")
        return {}

    page_map = _build_page_map(pages_and_files)
    if not page_map:
        if log:
            log("Indicizzazione fallita: nessun link point-and-click nel PDF temporaneo.")
        return {}
    if log:
        log(f"Indice costruito: {len(page_map)} pagine con mappa Y->file.")

    # Salva su disco
    try:
        pages_rel = {}
        for page_num, entries in page_map.items():
            rel_entries = []
            for y, abs_path in entries:
                try:
                    rel = os.path.relpath(abs_path, master_dir)
                except ValueError:
                    rel = abs_path
                rel_entries.append([float(y), rel])
            pages_rel[str(page_num)] = rel_entries

        data = {
            "version": 3,
            "hash": current_hash,
            "pages": pages_rel,
        }
        tmp_index = index_file + '.tmp'
        with open(tmp_index, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_index, index_file)
    except Exception as e:
        if log:
            log(f"Impossibile salvare l'indice pagine: {e}")

    return page_map


def file_for_page(ranges, page_num_0based):
    """page_num_0based: pagina 0-based (come la usa PyMuPDF/pdf_viewer).
    Ritorna il percorso assoluto del file, o '' se non trovato."""
    page_1based = page_num_0based + 1
    for start, end, path in ranges:
        if start <= page_1based <= end:
            return path
    return ''


class PageIndexBuilder(QThread):
    """Esegue build_page_index in un thread separato, per non bloccare
    l'interfaccia durante la compilazione del wrapper temporaneo."""
    finished_ok = pyqtSignal(list)
    progress = pyqtSignal(str)

    def __init__(self, master_path, include_path=None, force=False):
        super().__init__()
        self.master_path = master_path
        self.include_path = include_path
        self.force = force
        self._stop_requested = False

    def stop(self):
        """Richiede l'interruzione: uccide subito lilypond se in corso e
        segnala al thread di terminare alla prossima iterazione."""
        self._stop_requested = True
        _kill_active_process()

    def _should_stop(self):
        return self._stop_requested

    def run(self):
        try:
            page_map = build_page_index(
                self.master_path,
                include_path=self.include_path,
                log=self.progress.emit,
                force=self.force,
                stop_check=self._should_stop,
            )
            self.finished_ok.emit(page_map)
        except Exception as e:
            self.progress.emit(f"Errore nell'indicizzazione pagine: {e}")
            self.finished_ok.emit({})
