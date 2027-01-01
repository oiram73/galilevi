"""
Parser GNU LilyPond basato su python-ly.

Estrae da un file .ly una lista di eventi musicali con:
  - posizione (line, col)
  - voce di appartenenza (es. "PartPZeroVoiceOne")
  - misura (calcolata dai PipeSymbol)
  - beat all'interno della misura
  - timestamp assoluto (in beat, dall'inizio della voce)
  - durata in beat (dalla Length)
  - tipo: 'note', 'rest'

Serve per la sincronizzazione precisa con il MIDI.
"""

import ly.lex


DURATION_TO_BEATS = {
    "1": 4.0,
    "2": 2.0,
    "4": 1.0,
    "8": 0.5,
    "16": 0.25,
    "32": 0.125,
    "64": 0.0625,
    "128": 0.03125,
}


def _duration_to_beats(length_str):
    """Converte '4.' o '4' in beat. Il punto aggiunge meta' del valore."""
    if not length_str:
        return 1.0
    s = str(length_str)
    dots = s.count(".")
    num = s.replace(".", "")
    base = DURATION_TO_BEATS.get(num, 1.0)
    result = base
    add = base / 2.0
    for _ in range(dots):
        result += add
        add /= 2.0
    return result


def parse_file(path):
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    return parse_text(text)


def parse_text(text):
    s = ly.lex.state("lilypond")
    import bisect
    _line_starts = [0]
    for _i, _c in enumerate(text):
        if _c == "\n":
            _line_starts.append(_i + 1)

    # Riferimento mutabile a "ultima durata esplicita" (usato per
    # l'ereditarieta' delle durate implicite, come fa GNU LilyPond).
    nonlocal_last = {"v": 1.0}

    events = []
    current_voice = None
    brace_depth = 0
    voice_depth = None
    tuplet_multiplier = 1.0
    tuplet_depth = None
    expect_tuplet_fraction = False
    current_measure = 1
    beat_in_measure = 0.0
    timestamp = 0.0
    measure_beats = 4.0
    expect_time_fraction = False
    pending = None
    pending_name = None
    last_command = None
    in_chord = False
    chord_pitches = []
    last_duration = 1.0   # ultima durata esplicita vista (per ereditarieta')

    def _flush_pending():
        nonlocal pending, beat_in_measure, timestamp, current_measure
        if pending is None:
            return
        pending["measure_beats"] = measure_beats
        events.append(pending)
        dur = pending["duration"]
        eps = 1e-9
        beat_in_measure += dur
        timestamp += dur
        while measure_beats > 0 and beat_in_measure >= measure_beats - eps:
            beat_in_measure -= measure_beats
            if abs(beat_in_measure) <= eps:
                beat_in_measure = 0.0
            current_measure += 1
        pending = None

    for tok in s.tokens(text):
        pos = tok.pos
        _ln_idx = bisect.bisect_right(_line_starts, pos) - 1
        line = _ln_idx + 1
        col = pos - _line_starts[_ln_idx] + 1
        tok_name = type(tok).__name__
        tok_str = str(tok)

        if isinstance(tok, (ly.lex.Space, ly.lex.Comment)):
            continue

        # Name: candidato nome voce
        if tok_name == "Name":
            pending_name = tok_str
            continue

        # SequentialStart / SimultaneousStart: apre un blocco
        if tok_name in ("SequentialStart", "SimultaneousStart"):
            brace_depth += 1
            # Se avevamo un tuplet in attesa, lo attiviamo a questa profondità
            if expect_tuplet_fraction is False and tuplet_multiplier != 1.0 and tuplet_depth is None:
                tuplet_depth = brace_depth
            
            if pending_name:
                _flush_pending()
                current_voice = pending_name
                voice_depth = brace_depth
                current_measure = 1
                beat_in_measure = 0.0
                timestamp = 0.0
                pending_name = None
            continue

        if tok_name == "OpenBracket":
            brace_depth += 1
            continue

        if tok_name in ("SequentialEnd", "SimultaneousEnd", "CloseBracket"):
            _flush_pending()
            brace_depth -= 1
            if voice_depth is not None and brace_depth < voice_depth:
                current_voice = None
                voice_depth = None
            if tuplet_depth is not None and brace_depth < tuplet_depth:
                tuplet_multiplier = 1.0
                tuplet_depth = None
            continue

        # Pipe: fine misura
        if tok_name in ("PipeSymbol", "BarLine"):
            _flush_pending()
            events.append({
                "kind": "barline",
                "measure": current_measure,
                "timestamp": float(timestamp),
                "line": line,
                "col": col,
                "voice": current_voice,
            })
            if abs(beat_in_measure) > 1e-9:
                current_measure += 1
            beat_in_measure = 0.0
            continue

        # Indicazione di tempo: \time N/D
        if tok_name == "Command" and tok_str == "\\time":
            _flush_pending()
            expect_time_fraction = True
            continue

        # Tuplet: \tuplet o \times
        if tok_name == "Command" and tok_str in ("\\tuplet", "\\times"):
            expect_tuplet_fraction = True
            continue

        if expect_tuplet_fraction:
            if tok_name == "Fraction":
                parts = tok_str.split("/", 1)
                if len(parts) == 2:
                    try:
                        num = int(parts[0].strip())
                        den = int(parts[1].strip())
                        if num > 0 and den > 0:
                            # Il moltiplicatore è den/num (es. 3/2 -> 2/3)
                            tuplet_multiplier = den / num
                    except ValueError:
                        pass
            expect_tuplet_fraction = False
            continue

        if expect_time_fraction:
            if tok_name == "Fraction":
                parts = tok_str.split("/", 1)
                if len(parts) == 2:
                    try:
                        num = int(parts[0].strip())
                        den = int(parts[1].strip())
                        if num > 0 and den > 0:
                            measure_beats = num * (4.0 / den)
                    except ValueError:
                        pass
            expect_time_fraction = False
            if tok_name == "Fraction":
                continue

        # Comandi da ricordare per filtrare \key c, \relative c
        if tok_name in ("PitchCommand", "Clef"):
            last_command = tok_str
            continue

        if tok_name == "KeySignatureMode":
            last_command = None
            continue

        # ChordStart: apre un accordo <...>
        if tok_name == "ChordStart":
            _flush_pending()
            in_chord = True
            chord_pitches = []
            continue

        # ChordEnd: chiude l'accordo
        if tok_name == "ChordEnd":
            if in_chord and chord_pitches:
                _flush_pending()
                first = chord_pitches[0]
                pending = {
                    "line": first["line"],
                    "col": first["col"],
                    "voice": current_voice,
                    "measure": current_measure,
                    "beat_in_measure": beat_in_measure,
                    "timestamp": timestamp,
                    "duration": nonlocal_last["v"],
                    "kind": "note",
                    "text": first["text"],
                    "pitches": [p["text"] for p in chord_pitches],
                    "chord_positions": [(p["line"], p["col"])
                                        for p in chord_pitches],
                }
            in_chord = False
            chord_pitches = []
            continue

        # Length: aggiorna la durata del pending e la memora come
        # "ultima durata esplicita" (per ereditarieta' nelle note
        # successive senza Length).
        if tok_name == "Length":
            beats = _duration_to_beats(tok_str) * tuplet_multiplier
            if pending is not None:
                pending["duration"] = beats
                pending["_base"] = beats
                pending["_dots"] = 0
            nonlocal_last["v"] = beats
            continue

        # Dot: punto di valore sul pending (aggiunge meta' della durata
        # base corrente). Token separato da Length in python-ly.
        if tok_name == "Dot":
            if pending is not None:
                pending["_dots"] = pending.get("_dots", 0) + 1
                base = pending.get("_base", pending["duration"])
                add = base / (2.0 ** pending["_dots"])
                pending["duration"] += add
            continue

        # Scaling '*N': moltiplica la durata dell'evento corrente.
        # Usato da R1*3, R2.*4 (multi-measure rest) e simili.
        if tok_name == "Scaling":
            import re as _re_sc
            m_sc = _re_sc.match(r"\*(\d+)", tok_str)
            if m_sc and pending is not None:
                mult = int(m_sc.group(1))
                pending["duration"] *= mult
            continue

        # Octave: appendi al testo della nota pending
        if tok_name == "Octave":
            if in_chord and chord_pitches:
                chord_pitches[-1]["text"] += tok_str
            elif pending is not None:
                pending["text"] += tok_str
            continue

        # Note
        if tok_name == "Note":
            if pos > 0 and text[pos - 1] == '\\':
                continue
            # Filtra note di \key e \relative
            if last_command in ("\\key", "\\relative"):
                last_command = None
                continue

            # Se siamo dentro un accordo, accumula e basta
            if in_chord:
                chord_pitches.append(
                    {"text": tok_str, "line": line, "col": col})
                continue

            _flush_pending()
            pending = {
                "line": line,
                "col": col,
                "voice": current_voice,
                "measure": current_measure,
                "beat_in_measure": beat_in_measure,
                "timestamp": timestamp,
                "duration": nonlocal_last["v"],
                "kind": "note",
                "text": tok_str,
            }
            last_command = None
            continue

        # Pausa
        if tok_name in ("Rest", "Spacer"):
            _flush_pending()
            pending = {
                "line": line,
                "col": col,
                "voice": current_voice,
                "measure": current_measure,
                "beat_in_measure": beat_in_measure,
                "timestamp": timestamp,
                "duration": nonlocal_last["v"],
                "kind": "rest",
                "text": tok_str,
            }
            last_command = None
            continue

    _flush_pending()
    return events


def measure_at_line(text, line):
    """Ritorna il numero di misura (1-based) corrispondente alla riga
    data, contando i bar check '|' nel testo (fuori da commenti e
    stringhe) fino a quella riga inclusa. Gestisce i blocchi
    multi-voce << ... >> separati da \\.
    Ritorna None se nessun bar check e' presente prima della riga:
    il chiamante deve fare fallback su parse_text()."""
    bars = 0
    cur_line = 1
    in_str = False
    in_comment = False
    stack = []

    i = 0
    n = len(text)
    while i < n and cur_line <= line:
        if in_comment:
            if text[i] == "\n":
                in_comment = False
                cur_line += 1
            i += 1
            continue
        if in_str:
            if text[i] == "\\":
                i += 2
                continue
            if text[i] == '"':
                in_str = False
            i += 1
            continue
        if text[i] == "%":
            in_comment = True
            i += 1
            continue
        if text[i] == '"':
            in_str = True
            i += 1
            continue

        if text[i:i+2] == "<<":
            stack.append({
                "bars_before": bars,
                "voice_bars": 0,
                "first_voice_bars": None,
            })
            i += 2
            continue
        if text[i:i+2] == ">>":
            if stack:
                b = stack.pop()
                fvb = (b["first_voice_bars"]
                       if b["first_voice_bars"] is not None
                       else b["voice_bars"])
                bars = b["bars_before"] + fvb
            i += 2
            continue
        if text[i:i+2] == "\\\\":
            if stack:
                b = stack[-1]
                if b["first_voice_bars"] is None:
                    b["first_voice_bars"] = b["voice_bars"]
                bars = b["bars_before"]
                b["voice_bars"] = 0
            i += 2
            continue

        if text[i] == "|":
            bars += 1
            if stack:
                stack[-1]["voice_bars"] += 1
            i += 1
            continue

        if text[i] == "\n":
            cur_line += 1
        i += 1

    if bars == 0:
        return None
    return bars + 1


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "pr.ly"
    events = parse_file(path)
    print(f"Eventi totali: {len(events)}")
    voices = {}
    for e in events:
        voices.setdefault(e["voice"], []).append(e)
    for v, evs in voices.items():
        print(f"  voce '{v}': {len(evs)} eventi, "
              f"ultimo timestamp={evs[-1]['timestamp']:.2f} beat")
