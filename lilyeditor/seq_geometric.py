"""
Sincronizzazione geometrica per la barra-sequencer (v2).

Approccio:
  1. Estrai i sistemi (pentagrammi) dal PDF usando le linee orizzontali.
     Per ogni sistema, calcola Y_top, Y_bot (solo le 5 linee + 1 spazio)
     e X_min, X_max (dalle note).
  2. Calcola il numero totale di battute dal MIDI (durata / durata battuta).
  3. Distribuisci le battute in proporzione alla larghezza X di ogni sistema.
  4. sync(elapsed): mappa il tempo alla battuta, poi alla X interpolata.
"""
import re
from pathlib import Path

import pymupdf as fitz


_LY_FILE_CACHE = {}


def _read_ly_line(path, line_no):
    """Legge una riga specifica di un .ly (con cache)."""
    # Decodifica URL encoding (%20 = spazio, %23 = #, ecc.)
    from urllib.parse import unquote
    path = unquote(path)
    if path not in _LY_FILE_CACHE:
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                _LY_FILE_CACHE[path] = f.readlines()
        except Exception:
            _LY_FILE_CACHE[path] = []
    lines = _LY_FILE_CACHE[path]
    if 0 < line_no <= len(lines):
        return lines[line_no - 1]
    return None


def _is_note_link(uri):
    """True se il link textedit punta a una NOTA (non a un comando o spazio)."""
    if not uri.startswith("textedit:"):
        return False
    try:
        body = uri[len("textedit://"):]
        parts = body.rsplit(":", 3)
        if len(parts) != 4:
            return False
        path, line_s, col_s, _suffix = parts
        line = int(line_s)
        col = int(col_s)
    except (ValueError, IndexError):
        return False

    line_text = _read_ly_line(path, line)
    if line_text is None or col - 1 >= len(line_text) or col < 1:
        return False
    ch = line_text[col - 1]

    # Scarta spazi (link verso \tempo, \clef, header, \paper)
    if not ch.strip():
        return False
    # Scarta comandi (preceduti da '\')
    if col >= 2 and line_text[col - 2] == "\\":
        return False
    return True

def extract_systems_from_pdf(pdf_path):
    """Estrae i sistemi visivi (pentagrammi) dal PDF.
    Cache su disco: ~/.cache/galilevi/<basename>.geometric.json
    Invalidata se mtime del PDF cambia.
    """
    import os as _os
    import json as _json
    cache_dir = _os.path.expanduser("~/.cache/galilevi")
    _os.makedirs(cache_dir, exist_ok=True)
    base = _os.path.basename(pdf_path).rsplit(".", 1)[0]
    cache_path = _os.path.join(cache_dir, base + ".geometric.json")
    try:
        pdf_mtime = _os.path.getmtime(pdf_path)
    except Exception:
        pdf_mtime = 0
    try:
        if _os.path.exists(cache_path):
            with open(cache_path, "r", encoding="utf-8") as f:
                cached = _json.load(f)
            if cached.get("mtime") == pdf_mtime and cached.get("systems"):
                return cached["systems"]
    except Exception:
        pass
    doc = fitz.open(pdf_path)
    systems = []
    
    import time as _sleep_t
    for page_num, page in enumerate(doc):
        if page_num > 0 and page_num % 3 == 0:
            _sleep_t.sleep(0.01)
        drawings = page.get_drawings()
        h_lines = []
        
        # 1. Raccogli linee orizzontali (pentagrammi)
        for d in drawings:
            for item in d["items"]:
                if item[0] == "l":
                    p1, p2 = item[1], item[2]
                    x1, y1, x2, y2 = p1.x, p1.y, p2.x, p2.y
                    if abs(y1 - y2) < 0.5 and abs(x1 - x2) > 100:
                        h_lines.append((min(x1,x2), y1, max(x1,x2)))
                elif item[0] == "re":
                    rect = item[1]
                    if rect.height < 1 and rect.width > 100:
                        h_lines.append((rect.x0, rect.y0, rect.x1))
        
        # 2. Raggruppa linee orizzontali in pentagrammi (5 linee, gap < 8)
        h_lines.sort(key=lambda l: l[1])
        staves = []
        current = []
        for line in h_lines:
            if not current:
                current.append(line)
            else:
                if line[1] - current[-1][1] < 8:
                    current.append(line)
                else:
                    if len(current) >= 4:
                        staves.append(current)
                    current = [line]
        if len(current) >= 4:
            staves.append(current)
        
        # 3. Per ogni pentagramma, crea il sistema con Y delle linee e X dalle note
        page_notes = []
        all_page_links = []  # senza filtro, per fallback
        for link in page.get_links():
            uri = link.get("uri", "")
            if not uri.startswith("textedit:"):
                continue
            rect = link["from"]
            if rect.width < 15 and rect.height < 15:
                all_page_links.append((rect.x0, rect.y0))
                if _is_note_link(uri):
                    page_notes.append((rect.x0, rect.y0))
        
        for staff in staves:
            ys = [l[1] for l in staff]
            y_top_line = min(ys)
            y_bot_line = max(ys)
            space = (y_bot_line - y_top_line) / 4.0  # 5 linee = 4 spazi
            y_top = y_top_line - space  # 1 spazio sopra
            y_bot = y_bot_line + space  # 1 spazio sotto
            
            # Note dentro questo pentagramma
            sys_notes = [n for n in page_notes if y_top_line - 5 <= n[1] <= y_bot_line + 5]
            # Fallback: se _is_note_link ha scartato TUTTI i link (es.
            # voci con solo \rest / \deadNotesOn / \mark), usa tutti
            # i link testedit come coordinate. Evita di perdere staves
            # multi-voce (FABER SUITE: voci II/III/IV solo pause).
            if not sys_notes:
                sys_notes_all = [n for n in all_page_links
                                 if y_top_line - 5 <= n[1] <= y_bot_line + 5]
                if not sys_notes_all:
                    continue
                sys_notes = sys_notes_all
            
            x_min = min(n[0] for n in sys_notes)
            x_max = max(n[0] for n in sys_notes)
            
            # Fallback "sospetto": se il filtro _is_note_link ha scartato
            # link validi piu' a sinistra (es. comando \clef o \global
            # prima della prima nota), la x_min filtrata risulta "troppo
            # a destra". Usa il minimo di TUTTI i link del sistema.
            sys_all = [n for n in all_page_links
                       if y_top_line - 5 <= n[1] <= y_bot_line + 5]
            if sys_all:
                all_min_x = min(n[0] for n in sys_all)
                if x_min > all_min_x + 80:
                    x_min = all_min_x
            
            # x_min_note: prima testa di nota vera (Emmentaler).
            x_min_note = None
            try:
                raw = page.get_text("rawdict")
                y_lo_note = y_top_line - 25
                y_hi_note = y_bot_line + 25
                for block in raw.get("blocks", []):
                    for ln in block.get("lines", []):
                        for span in ln.get("spans", []):
                            if "Emmentaler" not in span.get("font", ""):
                                continue
                            for ch in span.get("chars", []):
                                c = ch.get("c", "")
                                if c not in ('\x00', '\x01'):
                                    continue
                                bbox = ch.get("bbox", (0, 0, 0, 0))
                                cx = bbox[0]
                                cy = (bbox[1] + bbox[3]) / 2
                                if y_lo_note <= cy <= y_hi_note:
                                    if x_min_note is None or cx < x_min_note:
                                        x_min_note = cx
            except Exception:
                pass

            # line_x_min = bordo sinistro delle 5 linee del pentagramma.
            # Usato da merge_staves_into_systems per raggruppare per sistema.
            line_x_min = min(l[0] for l in staff)

            systems.append({
                "page": page_num,
                "y_top": y_top,
                "y_bot": y_bot,
                "x_min": x_min,
                "x_max": x_max,
                "x_min_note": x_min_note,
                "line_x_min": line_x_min,
            })
    
    # Ordina per pagina e Y
    systems.sort(key=lambda s: (s["page"], s["y_top"]))
    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            _json.dump({"mtime": pdf_mtime, "systems": systems}, f)
    except Exception:
        pass
    return systems




def _group_staves_by_y(staves, gap_y=40.0):
    if not staves:
        return []
    s_sorted = sorted(staves, key=lambda x: (x.get("page", 0), x.get("y_top", 0)))
    groups, cur, cur_page, cur_y_bot = [], [], None, None
    for st in s_sorted:
        pg = st.get("page", 0)
        y_top, y_bot = st.get("y_top", 0), st.get("y_bot", 0)
        if not cur or pg != cur_page or (y_top - cur_y_bot) > gap_y:
            if cur: groups.append(cur)
            cur = [st]; cur_page = pg
        else:
            cur.append(st)
        cur_y_bot = y_bot
    if cur: groups.append(cur)
    merged = []
    for g in groups:
        _xns = [s.get("x_min_note") for s in g if s.get("x_min_note")]
        merged.append({
            "page": g[0]["page"],
            "y_top": min(s["y_top"] for s in g),
            "y_bot": max(s["y_bot"] for s in g),
            "x_min": min(s["x_min"] for s in g),
            "x_max": max(s["x_max"] for s in g),
            "x_min_note": min(_xns) if _xns else None,
        })
    return merged


def merge_staves_into_systems(staves, n_systems):
    """Unisce gli staves (pentagrammi/tablature) in sistemi visivi.
    
    Se il PDF ha 30 staves ma il dump ha 15 sistemi, unisce 2 staves
    per sistema (Staff + TabStaff nello stesso sistema).
    """
    if n_systems <= 0 or not staves:
        return staves
    n_staves = len(staves)
    if n_staves == n_systems:
        return staves
    if n_staves > n_systems * 1.5:
        grouped_y = _group_staves_by_y(staves, gap_y=40.0)
        if len(grouped_y) == n_systems:
            return grouped_y
    staves_per_system = n_staves // n_systems
    if staves_per_system < 1:
        staves_per_system = 1
    merged = []
    for i in range(n_systems):
        start = i * staves_per_system
        end = start + staves_per_system
        if start >= len(staves):
            break
        group = staves[start:end]
        merged.append({
            "page": group[0]["page"],
            "y_top": min(s["y_top"] for s in group),
            "y_bot": max(s["y_bot"] for s in group),
            "x_min": min(s["x_min"] for s in group),
            "x_max": max(s["x_max"] for s in group),
        })
    return merged


def get_tempo_info(ly_path):
    """Estrae il tempo (BPM) e i beat per misura dal file .ly.

    Ritorna dict con:
      'bpm': quarti al minuto (unità coerente per i calcoli interni)
      'beats_per_measure': quarti per misura (per la barra-sequencer)
      'duration_per_measure': secondi per misura
      'time_num', 'time_den': dal \\time
      'n_beats': battiti per misura (unità del battito)
      'beat_unit_den': denominatore del battito
      'tempo_num', 'tempo_den': unità del \\tempo originale
    """
    text = Path(ly_path).read_text(encoding="utf-8")

    # \\tempo X = N, con X eventualmente puntato (4., 2., 8.)
    bpm = 120.0
    tempo_num, tempo_den = 4, 4
    m = re.search(r"\\tempo\s+(\d+)(\.?)(?:\s*/\s*(\d+))?\s*=\s*(\d+)", text)
    if m:
        num = int(m.group(1))   # valore della nota (4, 2, 8, ...)
        dotted = bool(m.group(2))
        val = float(m.group(4))
        # 1 unità (num) = (4.0/num) quarti. Se puntata, *1.5.
        unit_in_quarti = (4.0 / num) * (1.5 if dotted else 1.0)
        bpm = val * unit_in_quarti
        tempo_num = num
        tempo_den = m.group(3) if m.group(3) else 4

    # \\time N/D
    time_num, time_den = 4, 4
    m = re.search(r"\\time\s+(\d+)/(\d+)", text)
    if m:
        time_num = int(m.group(1))
        time_den = int(m.group(2))

    # beats_per_measure in quarti (per barra-sequencer)
    beats_per_measure = time_num * (4.0 / time_den)

    # n_beats e beat_unit_den (battito per il display)
    if time_den == 4:
        n_beats = time_num
        beat_unit_den = 4
    elif time_den == 2:
        n_beats = time_num
        beat_unit_den = 2
    elif time_den == 1:
        n_beats = time_num
        beat_unit_den = 1
    elif time_den in (8, 16):
        if time_num % 3 == 0:
            n_beats = time_num // 3
            beat_unit_den = 8
        else:
            n_beats = time_num
            beat_unit_den = time_den
    else:
        n_beats = time_num
        beat_unit_den = time_den

    duration_per_measure = (beats_per_measure / bpm) * 60.0 if bpm else 0.0
    return {
        "bpm": bpm,
        "beats_per_measure": beats_per_measure,
        "duration_per_measure": duration_per_measure,
        "time_num": time_num,
        "time_den": time_den,
        "n_beats": n_beats,
        "beat_unit_den": beat_unit_den,
        "tempo_num": tempo_num,
        "tempo_den": tempo_den,
    }



def compute_measure_distribution(systems, total_measures):
    """Distribuisce `total_measures` sui sistemi in proporzione alla larghezza X.
    
    Ritorna lista di dict: { 'start_measure': float, 'end_measure': float }
    (in float, per interpolazione).
    """
    if not systems:
        return []
    
    widths = [max(1.0, s["x_max"] - s["x_min"]) for s in systems]
    total_width = sum(widths)
    
    result = []
    cumulative = 0.0
    for i, w in enumerate(widths):
        start = cumulative
        end = cumulative + (w / total_width) * total_measures
        cumulative = end
        result.append({"start_measure": start, "end_measure": end})
    
    return result


def sync_geometric(elapsed, total_time, systems, tempo_info, distribution):
    """Dato il tempo trascorso, ritorna (page, x, y_top, y_bot) della barra.
    
    Se total_time <= 0 o systems è vuoto, ritorna None.
    """
    if not systems or total_time <= 0 or not distribution:
        return None
    
    progress = max(0.0, min(1.0, elapsed / total_time))
    total_measures = distribution[-1]["end_measure"] if distribution else 0
    current_measure = progress * total_measures
    
    # Trova il sistema che contiene questa misura
    sys_idx = 0
    for i, d in enumerate(distribution):
        if d["start_measure"] <= current_measure < d["end_measure"]:
            sys_idx = i
            break
    else:
        sys_idx = len(distribution) - 1
    
    s = systems[sys_idx]
    d = distribution[sys_idx]
    
    # Interpolazione dentro il sistema
    local_range = d["end_measure"] - d["start_measure"]
    if local_range <= 0:
        local_t = 0.0
    else:
        local_t = (current_measure - d["start_measure"]) / local_range
    local_t = max(0.0, min(1.0, local_t))
    
    x = s["x_min"] + local_t * (s["x_max"] - s["x_min"])
    
    return (s["page"], x, s["y_top"], s["y_bot"])
