"""
Estrazione della mappa esatta tick-MIDI -> (x, y) da GNU LilyPond.
"""
import os
import re
import subprocess
import tempfile
import shutil
from pathlib import Path
from .repeat_parser import get_playback_map

# Versione cache: incrementare quando cambia la logica di estrazione
# (dedup, raggruppamento, SCHEME_HEADER, ecc.). Cache vecchie vengono
# invalidate automaticamente.
CACHE_VERSION = 2

SCHEME_HEADER = r"""
#(define output-port (open-output-file "/tmp/galilevi_spacetime.out"))
#(define last-system #f)
#(define system-counter 0)
#(define (calc-XY-position grob)
   (let* ((system (ly:grob-system grob))
          (x (ly:grob-relative-coordinate grob system X))
          (y (ly:grob-relative-coordinate grob system Y))
          (t (* 1536 (ly:moment-main (grob::when grob)))))
     (if (not (eq? system last-system))
         (begin
           (set! last-system system)
           (set! system-counter (+ system-counter 1))))
     (format output-port "~a ~a ~a ~a ~a\n" (grob::name grob) x y t system-counter)))
"""

def _find_lilypond():
    from PyQt6.QtCore import QSettings
    s = QSettings("LilyEditor", "LilyPondEditor")
    path = s.value("lilypond_path", "", type=str)
    if path and os.path.exists(path):
        return path
    fallback = os.path.expanduser("~/bin/lilypond-2.24.4/bin/lilypond")
    if os.path.exists(fallback):
        return fallback
    return shutil.which("lilypond")

def _modify_ly_for_dump(ly_path, output_dir):
    text = Path(ly_path).read_text(encoding="utf-8")
    pattern = re.compile(r'^(\s*\\layout\s*\{)', re.MULTILINE)
    m = None
    for candidate in pattern.finditer(text):
        line_start = text.rfind("\n", 0, candidate.start()) + 1
        line = text[line_start:candidate.start() + 1]
        if line.strip().startswith("%"):
            continue
        m = candidate
        break
    if m is None:
        raise RuntimeError("Nessun layout trovato")
    insert_pos = m.end()
    override = r"""
  \context {
    \Voice
    \override NoteHead.after-line-breaking = #calc-XY-position
  }
  \context {
    \Staff
    \override BarLine.after-line-breaking = #calc-XY-position
  }
  \context {
    \TabVoice
    \override TabNoteHead.after-line-breaking = #calc-XY-position
  }"""
    text = text[:insert_pos] + override + text[insert_pos:]
    text = SCHEME_HEADER + "\n" + text
    out_path = Path(output_dir) / Path(ly_path).name
    out_path.write_text(text, encoding="utf-8")
    return out_path

def _dedup_systems(systems):
    """Unisce sistemi con Y range identico + tick contigui.
    
    Bug del counter Scheme: su file con voci eterogenee (FABER, 4 voci),
    `after-line-breaking` può scattare più volte per lo stesso sistema
    visivo, generando 2-3 sub-sistemi con stesso y range ma tick contigui.
    FABER: 8 sistemi dump → 6 visivi (sys 2,3,4 sono lo stesso).
    """
    if len(systems) <= 1:
        return systems
    merged = [systems[0]]
    for cur in systems[1:]:
        prev = merged[-1]
        # Sub-sistemi spuri (bug counter Scheme): hanno y range IDENTICO
        # E x_min IDENTICO (stessa indentazione). Sistemi veri hanno
        # x_min diverso (cambia per armatura di chiave, barré, ecc.).
        # FABER: sys 2,3,4 → y=(-32.2,-4.2), x_min=5.8 tutti e 3.
        # Farewell-D: sys 0,1,2 → x_min=17.36, 13.40, 12.45 (diversi).
        y_same = (abs(prev["y_min"] - cur["y_min"]) < 0.5 and
                  abs(prev["y_max"] - cur["y_max"]) < 0.5)
        x_min_same = abs(prev["x_min"] - cur["x_min"]) < 0.5
        tick_gap = cur["tick_start"] - prev["tick_end"]
        if y_same and x_min_same and 0 <= tick_gap < 100:
            merged[-1] = {
                "tick_start": prev["tick_start"],
                "tick_end": cur["tick_end"],
                "x_min": min(prev["x_min"], cur["x_min"]),
                "x_max": max(prev["x_max"], cur["x_max"]),
                "y_min": min(prev["y_min"], cur["y_min"]),
                "y_max": max(prev["y_max"], cur["y_max"]),
                "events": sorted(prev["events"] + cur["events"]),
                "barlines": sorted(set(prev["barlines"]) | set(cur["barlines"])),
            }
        else:
            merged.append(cur)
    return merged


def _build_tempo_timeline(midi_path, measure_start_ticks, playback_map,
                         tick_max, tick_per_beat=384, resolution_ticks=128):
    """Costruisce [(tempo_sec, tick_visivo), ...] da MIDI + dump."""
    import mido
    try:
        mid = mido.MidiFile(midi_path)
    except Exception as e:
        print(f"[TIMELINE] MIDI errore: {e}")
        return []
    if len(measure_start_ticks) < 2:
        return []
    tick_per_measure = measure_start_ticks[1] - measure_start_ticks[0]
    if tick_per_measure <= 0:
        return []
    tempo_changes = []
    for track in mid.tracks:
        track_tick = 0
        for msg in track:
            track_tick += msg.time
            if msg.type == "set_tempo":
                tempo_changes.append((track_tick, msg.tempo))
    tempo_changes.sort()
    if not tempo_changes:
        tempo_changes = [(0, 500000)]
    segments = []
    prev_tick = 0
    prev_tempo = tempo_changes[0][1]
    for tick, tempo in tempo_changes:
        if tick > prev_tick:
            segments.append((prev_tick, tick, prev_tempo))
        prev_tick = tick
        prev_tempo = tempo
    segments.append((prev_tick, float("inf"), prev_tempo))
    def tick_to_sec(audio_tick_lp):
        audio_tick_midi = audio_tick_lp
        total = 0.0
        for start, end, tempo in segments:
            if audio_tick_midi <= start:
                break
            seg_end = audio_tick_midi if end == float("inf") else min(audio_tick_midi, end)
            seg_ticks = seg_end - start
            total += seg_ticks * tempo / 1e6 / mid.ticks_per_beat
            if audio_tick_midi <= end:
                break
        return total
    midi_ticks_max = 0
    for track in mid.tracks:
        track_total = sum(msg.time for msg in track)
        if track_total > midi_ticks_max:
            midi_ticks_max = track_total
    if midi_ticks_max <= 0:
        return []
    total_audio_ticks = int(midi_ticks_max)
    n_vis_measures = len(measure_start_ticks)
    vis_durations = []
    for m_idx in range(n_vis_measures):
        if m_idx + 1 < n_vis_measures:
            d = measure_start_ticks[m_idx + 1] - measure_start_ticks[m_idx]
        else:
            tail_d = tick_max - measure_start_ticks[m_idx]
            d = tail_d if tail_d > 0 else tick_per_measure
        vis_durations.append(d if d > 0 else tick_per_measure)

    if not playback_map:
        playback_map = list(range(n_vis_measures))

    audio_segments = []
    cur_audio_tick = 0
    for vis_idx in playback_map:
        if 0 <= vis_idx < n_vis_measures:
            v_start = measure_start_ticks[vis_idx]
            v_dur = vis_durations[vis_idx]
        else:
            clamped_idx = min(max(vis_idx, 0), n_vis_measures - 1)
            v_start = measure_start_ticks[clamped_idx]
            v_dur = tick_per_measure
        audio_segments.append((cur_audio_tick, cur_audio_tick + v_dur, v_start, v_dur))
        cur_audio_tick += v_dur

    timeline = []
    seg_idx = 0
    n_segs = len(audio_segments)
    for audio_tick in range(0, total_audio_ticks + resolution_ticks, resolution_ticks):
        tempo_sec = tick_to_sec(audio_tick)
        while seg_idx + 1 < n_segs and audio_tick >= audio_segments[seg_idx][1]:
            seg_idx += 1
        if n_segs > 0 and audio_tick < audio_segments[-1][1]:
            s_start, s_end, v_start, v_dur = audio_segments[seg_idx]
            frac = (audio_tick - s_start) / v_dur if v_dur > 0 else 0.0
            frac = max(0.0, min(1.0, frac))
            visual_tick = v_start + frac * v_dur
        else:
            if n_segs > 0:
                _, last_end, last_v_start, last_v_dur = audio_segments[-1]
                extra_ticks = max(0, audio_tick - last_end)
                visual_tick = last_v_start + last_v_dur + extra_ticks
            else:
                visual_tick = float(audio_tick)
        if visual_tick > tick_max:
            visual_tick = float(tick_max)
        timeline.append((tempo_sec, visual_tick))
    for i in range(1, len(timeline)):
        if timeline[i][1] < timeline[i-1][1]:
            timeline[i] = (timeline[i][0], timeline[i-1][1])
    return timeline


def extract_spacetime(ly_path, cache_dir=None):
    if cache_dir is None:
        cache_dir = Path.home() / ".cache" / "galilevi"
    cache_dir.mkdir(parents=True, exist_ok=True)

    lilypond = _find_lilypond()
    if not lilypond:
        raise RuntimeError("GNU LilyPond non trovato")

    tmpdir = Path(tempfile.mkdtemp())
    out_dump = Path("/tmp/galilevi_spacetime.out")
    if out_dump.exists():
        out_dump.unlink()

    try:
        mod_ly = _modify_ly_for_dump(ly_path, tmpdir)

        result = subprocess.run(
            [lilypond, "-I", "/opt/GalileVi",
             "-I", str(Path(ly_path).parent),
             "-o", str(tmpdir / "dump"),
             str(mod_ly)],
            capture_output=True, text=True, timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )

        if result.returncode != 0:
            raise RuntimeError(f"GNU LilyPond errore: {result.stderr[-500:]}")

        if not out_dump.exists():
            raise RuntimeError("File di dump non creato")

        events = []
        for line in out_dump.read_text().splitlines():
            parts = line.split()
            if len(parts) == 5:
                name, x, y, tick, sys_id = parts
                try:
                    events.append({
                        "name": name,
                        "x": float(x),
                        "y": float(y),
                        "tick": int(tick),
                        "system_id": int(sys_id),
                    })
                except ValueError:
                    continue

        if not events:
            raise RuntimeError("Nessun evento nel dump")

        # Estrai i tick unici delle BarLine (per gestire anacrusi e misure irregolari)
        barline_ticks = sorted(set(e["tick"] for e in events if e["name"] == "BarLine"))
        measure_start_ticks = [0] + barline_ticks  # prima misura inizia a 0

        events.sort(key=lambda e: e["tick"])

        systems_dict = {}
        for e in events:
            sid = e["system_id"]
            systems_dict.setdefault(sid, []).append(e)

        result_systems = []
        for sid in sorted(systems_dict.keys()):
            sys_ev = systems_dict[sid]
            sys_ev.sort(key=lambda e: e["tick"])

            x_min = min(e["x"] for e in sys_ev)
            x_max = max(e["x"] for e in sys_ev)
            y_min = min(e["y"] for e in sys_ev)
            y_max = max(e["y"] for e in sys_ev)

            note_events = [(e["tick"], e["x"], e["y"])
                           for e in sys_ev if e["name"] == "NoteHead"]
            # BarLine come punti di ancoraggio per l'interpolazione X
            # (GNU LilyPond spazia le misure uniformemente, le note otticamente)
            barline_events = sorted(set(
                (e["tick"], e["x"]) for e in sys_ev if e["name"] == "BarLine"
            ))
            by_tick = {}
            for tick, x, y in note_events:
                if tick not in by_tick or x < by_tick[tick][0]:
                    by_tick[tick] = (x, y)
            note_events = [(t, x, y) for t, (x, y) in sorted(by_tick.items())]

            result_systems.append({
                "tick_start": sys_ev[0]["tick"],
                "tick_end": sys_ev[-1]["tick"],
                "x_min": x_min,
                "x_max": x_max,
                "y_min": y_min,
                "y_max": y_max,
                "events": note_events,
                "barlines": barline_events,
            })

        tick_max = events[-1]["tick"]

        try:
            ly_text = Path(ly_path).read_text(encoding="utf-8")
            playback_map = get_playback_map(ly_text)
        except Exception as e:
            print(f"[SPACETIME] Errore playback_map: {e}")
            playback_map = []


        # v5: tabella (tempo_sec, tick_visivo) dal MIDI
        midi_path = str(Path(ly_path).with_suffix('.midi'))
        if not Path(midi_path).exists():
            midi_alt = str(Path(ly_path).with_suffix('.mid'))
            if Path(midi_alt).exists():
                midi_path = midi_alt
        tempo_timeline = []
        if Path(midi_path).exists():
            tempo_timeline = _build_tempo_timeline(
                midi_path, measure_start_ticks, playback_map, tick_max)
            print(f'[SPACETIME] tempo_timeline: {len(tempo_timeline)} punti')
        return {
            "cache_version": CACHE_VERSION,
            "systems": result_systems,
            "tick_max": tick_max,
            "playback_map": playback_map,
            "measure_start_ticks": measure_start_ticks,
            "tempo_timeline": tempo_timeline,
        }
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
