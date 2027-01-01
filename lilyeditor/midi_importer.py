"""Importatore MIDI -> GNU LilyPond in Python puro (solo mido, gia' in GalileVi).

Approccio "greedy" con quantizzazione su griglia LCM(2,3,4):
- riconosce le terzine (approssimate come 8*2/3, 4*2/3)
- raggruppa le note in accordi per onset identico
- gestisce time signature, tempo, misure con | a fine battuta
- scrive in ottave assolute (c4, c5 = c')

Limiti noti: voci multiple appiattite su una sola, no legature, no dinamiche.
"""

import math
from collections import defaultdict

import mido


# Griglia di quantizzazione: 1/12 di quarto = LCM di 2, 3, 4
GRID_DIV = 12

# Nomi dei semitoni (con diesis, stile inglese)
_PITCH_NAMES = ['c', 'cis', 'd', 'dis', 'e', 'f', 'fis', 'g', 'gis', 'a', 'ais', 'b']


def _get_lcm(a, b):
    return abs(a * b) // math.gcd(a, b) if a and b else 0


def _dur_to_lily(d_ticks, tpb):
    """Converte una durata in tick in una stringa di durata GNU LilyPond."""
    if tpb <= 0:
        return '4'
    ratio = d_ticks / tpb
    # Valori comuni (in quarti)
    table = {
        4.0: '1', 3.0: '2.', 2.0: '2', 1.5: '4.',
        1.0: '4', 0.75: '8.', 0.5: '8', 0.375: '16.',
        0.25: '16', 0.1875: '32.', 0.125: '32',
    }
    for k, v in table.items():
        if abs(ratio - k) < 0.01:
            return v
    # Terzine
    if abs(ratio - 2/3) < 0.02:
        return '4*2/3'
    if abs(ratio - 1/3) < 0.02:
        return '8*2/3'
    if abs(ratio - 1/6) < 0.02:
        return '16*2/3'
    if abs(ratio - 1/12) < 0.02:
        return '32*2/3'
    # Fallback: scegli il valore piu' vicino della tabella
    best_k = min(table.keys(), key=lambda k: abs(k - ratio))
    if abs(best_k - ratio) < 0.1:
        return table[best_k]
    return '4'


def _dur_terzi_to_base(k):
    """k = durata in terzi di quarto. Ritorna la stringa base dentro \\tuplet 3/2
    (cioe' senza il fattore 2/3), oppure None se non esprimibile."""
    base = k / 2.0  # in quarti
    table = {
        0.25: '16', 0.5: '8', 0.75: '8.', 1.0: '4', 1.5: '4.',
        2.0: '2', 3.0: '2.', 4.0: '1', 6.0: '1.',
    }
    for kk, v in table.items():
        if abs(base - kk) < 0.01:
            return v
    return None


def _pitch_to_lily(midi_note):
    """Converte un numero MIDI in nome GNU LilyPond con ottava assoluta."""
    octave = midi_note // 12 - 1
    pc = midi_note % 12
    name = _PITCH_NAMES[pc]
    # GNU LilyPond: c4 = DO centrale, c' = DO un'ottava sopra
    if octave == 4:
        return name
    if octave == 5:
        return name + "'"
    if octave == 3:
        return name + ","
    if octave > 5:
        return name + "'" * (octave - 4)
    return name + "," * (4 - octave)


def _build_measure_items(chords_in_measure, tpb, measure_len, m_idx, octave_shift=1):
    """Costruisce items (chord_str, dur_ticks) per una misura, incluse pause."""
    items = []
    last_end = m_idx * measure_len
    for t, notes_in_chord in sorted(chords_in_measure):
        if t > last_end + 1:
            gap = t - last_end
            items.append(('r', gap))
        pitches = sorted([p for p, d in notes_in_chord])
        max_d = max(d for p, d in notes_in_chord)
        pitch_strs = [_pitch_to_lily(p + 12 * octave_shift) for p in pitches]
        if len(pitch_strs) == 1:
            chord_str = pitch_strs[0]
        else:
            chord_str = '<' + ' '.join(pitch_strs) + '>'
        items.append((chord_str, max_d))
        last_end = t + max_d
    measure_end = (m_idx + 1) * measure_len
    if last_end < measure_end - 1:
        gap = measure_end - last_end
        items.append(('r', gap))
    return items


def _group_tuplets(items, tpb):
    """Raggruppa items (chord_str, dur_ticks) in \\tuplet 3/2 quando possibile.
    Ritorna lista di righe gia' formattate."""
    result = []
    terzo = tpb / 3.0
    buffer = []

    def flush():
        i = 0
        while i < len(buffer):
            block = buffer[i:i+3]
            if len(block) == 3:
                out_notes = []
                ok = True
                for chord_str, dur_ticks in block:
                    k = round(dur_ticks / terzo)
                    if k <= 0:
                        ok = False
                        break
                    base = _dur_terzi_to_base(k)
                    if base is None:
                        ok = False
                        break
                    out_notes.append(chord_str + base)
                if ok:
                    result.append('    \\tuplet 3/2 { ' + ' '.join(out_notes) + ' }')
                    i += 3
                    continue
            chord_str, dur_ticks = buffer[i]
            result.append('    ' + chord_str + _dur_to_lily(dur_ticks, tpb))
            i += 1
        buffer.clear()

    for chord_str, dur_ticks in items:
        k = round(dur_ticks / terzo)
        is_frac = (k > 0
                   and abs(dur_ticks - k * terzo) < 1
                   and k % 3 != 0)
        if is_frac:
            buffer.append((chord_str, dur_ticks))
        else:
            if buffer:
                flush()
            result.append('    ' + chord_str + _dur_to_lily(dur_ticks, tpb))
    if buffer:
        flush()
    return result


def convert_midi_to_lilypond(midi_path, clef="treble_8", octave_shift=1):
    """Converte un file MIDI in codice GNU LilyPond. Ritorna una stringa.

    clef: "treble" (strumenti in suono reale), "treble_8" (chitarra, scrittura
          un'ottava sopra il suono), "bass" (basso), ecc.
    octave_shift: numero di ottave di cui alzare la scrittura (per mantenere
                  il suono identico al MIDI ma visualizzare come da tradizione).
    """
    mid = mido.MidiFile(midi_path)
    tpb = mid.ticks_per_beat or 480

    # Estrai tempo BPM e time signature
    bpm = 120
    time_num, time_den = 4, 4
    for track in mid.tracks:
        for msg in track:
            if msg.type == 'set_tempo':
                bpm = int(round(mido.tempo2bpm(msg.tempo)))
                break
            if msg.type == 'time_signature':
                time_num = msg.numerator
                time_den = msg.denominator
                break

    # Estrai note (start, dur, pitch) da tutti i track
    notes = []
    for track in mid.tracks:
        t = 0
        active = {}
        for msg in track:
            t += msg.time
            if msg.type == 'note_on' and msg.velocity > 0:
                active[msg.note] = t
            elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                if msg.note in active:
                    start = active.pop(msg.note)
                    notes.append((start, t - start, msg.note))

    if not notes:
        return '\\version "2.24.0"\n% Nessuna nota trovata nel file MIDI.\n'

    notes.sort(key=lambda x: (x[0], x[2]))

    # Quantizzazione
    grid = tpb / float(GRID_DIV)
    snapped = []
    for start, dur, pitch in notes:
        s_snap = round(start / grid) * grid
        d_snap = round(dur / grid) * grid
        if d_snap <= 0:
            d_snap = grid
        snapped.append((s_snap, d_snap, pitch))

    # Raggruppa per onset (accordi)
    chords = defaultdict(list)
    for start, dur, pitch in snapped:
        chords[start].append((pitch, dur))

    # Genera output
    out = []
    out.append('\\version "2.24.0"')
    out.append('')
    out.append('\\score {')
    out.append('  \\new Staff {')
    out.append('    \\clef "%s"' % clef)
    out.append('    \\time %d/%d' % (time_num, time_den))
    out.append('    \\tempo %d = %d' % (time_den, bpm))
    out.append('')

    measure_len = tpb * time_num * 4.0 / time_den
    measure_chords = defaultdict(list)
    for t in sorted(chords.keys()):
        m_idx = int(t // measure_len)
        measure_chords[m_idx].append((t, chords[t]))

    for m_idx in sorted(measure_chords.keys()):
        out.append('    %% Misura %d' % (m_idx + 1))
        items = _build_measure_items(measure_chords[m_idx], tpb, measure_len, m_idx, octave_shift)
        out.extend(_group_tuplets(items, tpb))
        out.append('    |')
        out.append('')

    out.append('  }')
    out.append('  \\layout {}')
    out.append('  \\midi {}')
    out.append('}')

    return '\n'.join(out)
