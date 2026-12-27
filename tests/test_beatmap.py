"""
Test standalone di _build_beat_map (senza Qt).

Uso:
    python3 tests/test_beatmap.py FILE.pdf [FILE.ly] [ZOOM]

Matching eventi <-> link per LINEA + COLONNA (offset noto).
"""
import sys
import os

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(_HERE))

import pymupdf as fitz
from lilyeditor.ly_parser import parse_file


def is_note_link(file_path, line_0, col_1):
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
    except Exception:
        return True
    if not (0 <= line_0 < len(lines)):
        return True
    line = lines[line_0]
    col = col_1 - 1
    if col < 0 or col >= len(line):
        return False
    ch = line[col]
    if ch == '\\':
        return False
    if ch != '<':
        lt = line.rfind('<', 0, col)
        gt = line.find('>', col)
        if lt != -1 and gt != -1 and lt < col < gt:
            return False
    if ch.isalpha() and ch.lower() in 'abcdefg':
        i = col
        while i > 0 and line[i-1] not in ' \t{([\n\r':
            i -= 1
        if i < len(line) and line[i] == '\\':
            return False
        prev = line[:i].rstrip()
        if prev:
            w = prev.split()[-1]
            if w in ('\\key', '\\clef', '\\time', '\\tempo',
                     '\\mark', '\\bar'):
                return False
        return True
    return True


def extract_links(pdf_path, zoom=2.0):
    doc = fitz.open(pdf_path)
    zmat = fitz.Matrix(zoom, zoom)
    out = []
    for pg_idx in range(len(doc)):
        for link in doc[pg_idx].get_links():
            uri = link.get('uri', '')
            if not uri.startswith('textedit:'):
                continue
            rect = link['from'] * zmat
            uri_clean = uri.replace('textedit://', '').replace('textedit:', '')
            parts = uri_clean.split(':')
            nums = []
            while parts and parts[-1].isdigit():
                nums.insert(0, parts.pop())
            if not nums:
                continue
            file_path = ":".join(parts)
            if file_path.startswith("//"):
                file_path = file_path[1:]
            if 'titling' in file_path:
                continue
            line_0 = max(0, int(nums[0]) - 1)
            col_1 = int(nums[1]) if len(nums) > 1 else 1
            if not is_note_link(file_path, line_0, col_1):
                continue
            out.append({
                'page': pg_idx,
                'line': line_0,
                'col': col_1,
                'rect': fitz.Rect(rect.x0, rect.y0, rect.x1, rect.y1),
                'file': file_path,
            })
    doc.close()
    return out


def extract_noteheads(pdf_path, zoom=2.0):
    doc = fitz.open(pdf_path)
    nh = []
    for pg_idx in range(len(doc)):
        raw = doc[pg_idx].get_text("rawdict")
        for blk in raw.get('blocks', []):
            if blk.get('type') != 0:
                continue
            for ln in blk.get('lines', []):
                for sp in ln.get('spans', []):
                    if 'Emmentaler' not in sp.get('font', ''):
                        continue
                    for ch in sp.get('chars', []):
                        c = ch.get('c', '')
                        code = ord(c) if len(c) == 1 else -1
                        if code not in (0, 2):
                            continue
                        bb = ch['bbox']
                        nh.append({
                            'page': pg_idx,
                            'x': (bb[0] + bb[2]) / 2.0 * zoom,
                            'y': (bb[1] + bb[3]) / 2.0 * zoom,
                        })
    doc.close()
    return nh


def match_by_col(events, links):
    """Match eventi <-> link per (line, col) con offset noto (diff=1).

    Ritorna lista di dict con evento + link abbinato.
    Scarta eventi senza link e link extra (beam, tie, ...)."""
    # Indicizza link per (line, col)
    link_index = {}
    for l in links:
        key = (l['line'], l['col'])
        link_index.setdefault(key, []).append(l)

    matched = []
    unmatched_ev = []
    used_links = set()

    for ev in events:
        ev_line = ev['line'] - 1
        ev_col = ev['col']
        # Cerca link con col = ev_col - 1 nella stessa linea
        found = None
        for offset in (1, 0, -1, 2, -2):
            key = (ev_line, ev_col - offset)
            cands = link_index.get(key, [])
            for c in cands:
                cid = (c['line'], c['col'], c['rect'].x0)
                if cid not in used_links:
                    found = c
                    used_links.add(cid)
                    break
            if found:
                break
        if found:
            matched.append({'ev': ev, 'lk': found})
        else:
            unmatched_ev.append(ev)

    # Link rimasti (non usati) = extra (beam, tie, ...)
    extra_links = []
    for l in links:
        cid = (l['line'], l['col'], l['rect'].x0)
        if cid not in used_links:
            extra_links.append(l)

    return matched, unmatched_ev, extra_links


def main():
    if len(sys.argv) < 2:
        print("Uso: python3 tests/test_beatmap.py FILE.pdf [FILE.ly] [ZOOM]")
        sys.exit(1)
    pdf = sys.argv[1]
    ly = sys.argv[2] if len(sys.argv) >= 3 else os.path.splitext(pdf)[0] + ".ly"
    zoom = float(sys.argv[3]) if len(sys.argv) >= 4 else 2.0
    if not os.path.exists(pdf):
        print(f"ERRORE: {pdf} non esiste"); sys.exit(1)
    if not os.path.exists(ly):
        print(f"ERRORE: {ly} non esiste"); sys.exit(1)

    events = parse_file(ly)
    links = extract_links(pdf, zoom)
    noteheads = extract_noteheads(pdf, zoom)

    print(f"PDF:  {pdf}")
    print(f"LY:   {ly}")
    print(f"Zoom: {zoom}")
    print(f"Eventi parser: {len(events)}")
    print(f"Link textedit (filtrati): {len(links)}")
    print(f"Noteheads:     {len(noteheads)}")
    print()

    matched, unmatched_ev, extra_links = match_by_col(events, links)

    print(f"Match (line+col): {len(matched)}")
    print(f"Eventi senza link: {len(unmatched_ev)}")
    print(f"Link extra (beam/tie/ecc.): {len(extra_links)}")

    if unmatched_ev:
        print()
        print("=== Eventi senza link ===")
        for ev in unmatched_ev[:10]:
            print(f"  L{ev['line']} col={ev['col']} {ev['kind']} "
                  f"{ev['text']} t={ev['timestamp']}")

    if extra_links:
        print()
        print("=== Link extra (esclusi dal match) ===")
        try:
            with open(ly, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            for l in extra_links[:10]:
                ch = '?'
                if 0 <= l['line'] < len(lines):
                    txt = lines[l['line']]
                    if 0 <= l['col']-1 < len(txt):
                        ch = txt[l['col']-1]
                print(f"  L{l['line']+1} col={l['col']} "
                      f"x={l['rect'].x0:.1f} char='{ch}'")
        except Exception:
            pass

    print()
    print("=== Distanze link -> notehead più vicino (matching riuscito) ===")
    distances = []
    for m in matched:
        lk = m['lk']
        ev = m['ev']
        best = None; best_d = 1e9
        for nh in noteheads:
            if nh['page'] != lk['page']:
                continue
            dx = nh['x'] - lk['rect'].x0
            dy = nh['y'] - (lk['rect'].y0 + lk['rect'].y1) / 2
            d = dx*dx + dy*dy
            if d < best_d:
                best_d = d; best = nh
        m['nh'] = best
        m['dist'] = best_d ** 0.5
        if best:
            distances.append(m['dist'])

    if distances:
        import statistics
        print(f"  n={len(distances)}  min={min(distances):.1f}  "
              f"max={max(distances):.1f}  "
              f"media={statistics.mean(distances):.1f}  "
              f"mediana={statistics.median(distances):.1f}")

    print()
    print("=== Primi 15 match (line, col) ===")
    for m in matched[:15]:
        ev = m['ev']; lk = m['lk']; nh = m.get('nh')
        nh_str = (f"nh x={nh['x']:>7.1f} d={m['dist']:>5.1f}"
                  if nh else "no nh")
        print(f"  L{ev['line']:>3} ev(col={ev['col']:>3} "
              f"t={ev['timestamp']:>5.2f} {ev['text']:>6}) "
              f"<-> lk(col={lk['col']:>3} x={lk['rect'].x0:>7.1f})  {nh_str}")


if __name__ == "__main__":
    main()
