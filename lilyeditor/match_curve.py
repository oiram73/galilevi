"""Match curve: (t_sec, page, x, y_top, y_bot) per la barra.

Costruisce una curva di allineamento tra gli eventi del dump (tick) e i
momenti visivi del PDF (cluster di link textedit per x). Bypassa il
counter Scheme (inaffidabile su file multi-voce) usando match proporzionale
tra dump_events e moments_pdf.
"""
import bisect
import pymupdf as fitz


def _extract_barlines(doc):
    """Estrae barlines dal PDF. Ritorna [(page, x, y_top, y_bot)] esclusi MULTI."""
    barlines = []
    for pnum, page in enumerate(doc):
        v_lines = []
        for d in page.get_drawings():
            for item in d["items"]:
                if item[0] == "l":
                    p1, p2 = item[1], item[2]
                    if abs(p1.x - p2.x) < 0.5 and abs(p1.y - p2.y) > 15:
                        v_lines.append((p1.x, min(p1.y, p2.y), max(p1.y, p2.y)))
        v_lines.sort(key=lambda v: (v[0], v[1]))
        groups = []
        cur = []
        for v in v_lines:
            if not cur:
                cur = [v]
                continue
            if abs(v[0] - cur[-1][0]) < 2:
                cur.append(v)
            else:
                groups.append(cur)
                cur = [v]
        if cur:
            groups.append(cur)
        for g in groups:
            x_avg = sum(v[0] for v in g) / len(g)
            y_top = min(v[1] for v in g)
            y_bot = max(v[2] for v in g)
            if y_bot - y_top < 250:  # escludi bracket multi-sistema
                barlines.append((pnum, x_avg, y_top, y_bot))
    return barlines


def _group_systems(barlines, y_gap=60.0):
    """Raggruppa barlines in sistemi visivi. Ritorna [(page, y_min, y_max)]."""
    barlines = sorted(barlines, key=lambda b: (b[0], b[2]))
    sistemi = []
    cur = []
    for b in barlines:
        if not cur:
            cur = [b]
            continue
        if b[0] == cur[-1][0] and abs(b[2] - cur[-1][2]) < y_gap:
            cur.append(b)
        else:
            sistemi.append(cur)
            cur = [b]
    if cur:
        sistemi.append(cur)
    return [
        (s[0][0], min(b[2] for b in s), max(b[3] for b in s))
        for s in sistemi
    ]


def _extract_moments(doc, sistemi, x_gap=5.0):
    """Estrae momenti visivi: cluster di link textedit per x, dentro ogni sistema."""
    all_links = []
    for pnum, page in enumerate(doc):
        for link in page.get_links():
            uri = link.get("uri", "")
            if not uri.startswith("textedit:"):
                continue
            rect = link["from"]
            if rect.width < 15 and rect.height < 15:
                all_links.append((pnum, rect.x0, rect.y0))

    moments = []
    for pnum, y_min, y_max in sistemi:
        notes = [l for l in all_links
                 if l[0] == pnum and y_min <= l[2] <= y_max]
        notes.sort(key=lambda l: l[1])
        cur_x = None
        for l in notes:
            if cur_x is None or l[1] - cur_x > x_gap:
                moments.append((pnum, l[1], y_min, y_max))
                cur_x = l[1]
    return moments


def _tick_to_sec_fn(timeline):
    """Ritorna funzione tick -> tempo_sec usando la timeline."""
    if not timeline:
        return lambda t: 0.0
    ticks = [tl[1] for tl in timeline]
    times = [tl[0] for tl in timeline]

    def convert(tick):
        idx = bisect.bisect_left(ticks, tick)
        if idx <= 0:
            return times[0]
        if idx >= len(ticks):
            return times[-1]
        t0, tk0 = timeline[idx - 1]
        t1, tk1 = timeline[idx]
        if tk1 == tk0:
            return t0
        frac = (tick - tk0) / (tk1 - tk0)
        return t0 + frac * (t1 - t0)

    return convert


def build_match_curve(pdf_path, dump_data, n_staves=None):
    """Costruisce [(t_sec, page, x, y_top, y_bot), ...].

    Ritorna [] se non ci sono abbastanza dati (fallback al calcolo attuale).
    """
    timeline = dump_data.get("tempo_timeline", [])
    if not timeline:
        return []

    # Bypass match_curve se c'e' una ripetizione: la curva 1:1 tra momenti
    # PDF visivi e eventi dump coprirebbe solo la prima passata, lasciando
    # la barra ferma sull'ultima misura a meta' playback. Il ramo repeat
    # in _compute_from_spacetime gestisce correttamente audio->visivo.
    playback_map = dump_data.get("playback_map", [])
    if playback_map:
        is_identity = all(playback_map[i] == i for i in range(len(playback_map)))
        if not is_identity:
            print(f"[MATCH_CURVE] repeat rilevato (playback_map len={len(playback_map)}), "
                  f"skip -> ramo repeat in _compute_from_spacetime")
            return []
    dump_events = []
    for s in dump_data.get("systems", []):
        for e in s.get("events", []):
            dump_events.append(e)
    dump_events.sort(key=lambda e: (e[0], e[1]))
    if not dump_events:
        return []

    try:
        doc = fitz.open(pdf_path)
    except Exception as e:
        print(f"[MATCH_CURVE] PDF errore: {e}")
        return []

    try:
        barlines = _extract_barlines(doc)
        if len(barlines) < 5:
            print(f"[MATCH_CURVE] poche barlines ({len(barlines)}), skip")
            return []
        sistemi = _group_systems(barlines)
        moments_pdf = _extract_moments(doc, sistemi)
    finally:
        doc.close()

    if not moments_pdf:
        print("[MATCH_CURVE] nessun momento PDF, skip")
        return []

    # GUARDIA multi-voce: match proporzionale affidabile solo con >=2
    # staves per sistema (FABER 4 voci). Su 1 voce (Farewell-D, A Fancy)
    # introduce errori: fallback al vecchio calcolo barlines/tick.
    if n_staves and len(sistemi) > 0:
        staves_per_sys = n_staves / len(sistemi)
        if staves_per_sys < 1.5:
            print(f"[MATCH_CURVE] single-voce ({staves_per_sys:.1f} staves/sys), skip")
            return []

    tick_to_sec = _tick_to_sec_fn(timeline)
    n_pdf = len(moments_pdf)
    n_dump = len(dump_events)

    # Match inverso: per ogni momento PDF (159 univoci), trova l'evento
    # dump proporzionale. 159 punti (no doppioni), fluido.
    match_curve = []
    for m, moment in enumerate(moments_pdf):
        if n_pdf > 1:
            k = int(m * (n_dump - 1) / (n_pdf - 1))
        else:
            k = 0
        k = min(max(k, 0), n_dump - 1)
        tick = dump_events[k][0]
        t_sec = tick_to_sec(tick)
        page, x, y_top, y_bot = moment
        match_curve.append((t_sec, page, x, y_top, y_bot))

    # Punto finale: se l'ultimo t < durata totale, aggiungi punto a t=durata
    if match_curve and timeline:
        total_time = timeline[-1][0]
        last = match_curve[-1]
        if last[0] < total_time - 0.05:
            match_curve.append((total_time, last[1], last[2], last[3], last[4]))

    print(f"[MATCH_CURVE] {len(match_curve)} punti, "
          f"{n_pdf} momenti PDF, {n_dump} eventi dump, "
          f"{len(sistemi)} sistemi")
    return match_curve
