#!/usr/bin/env python3
r"""Esporta un file .ly in audio (OGG/MP3/WAV).

Pipeline:
- OGG:  lilypond -> midi -> fluidsynth -T oga -> .ogg
- MP3:  lilypond -> midi -> fluidsynth -T wav -> ffmpeg -> .mp3
- WAV:  lilypond -> midi -> fluidsynth -T wav -> .wav

Uso:
    python export_audio.py input.ly output.ogg|.mp3|.wav \
        [--lilypond-bin PATH] [--soundfont PATH] [--bitrate 192]
"""
import sys
import os
import re
import shutil
import subprocess
import tempfile


def find_binary(name):
    p = shutil.which(name)
    return p if p else None


def find_soundfont(preferred=None):
    """Trova un soundfont (preferito, poi default di sistema)."""
    if preferred and os.path.isfile(preferred):
        return preferred
    candidates = [
        "/usr/share/soundfonts/FluidR3_GM.sf2",
        "/usr/share/soundfonts/FluidR3_GS.sf2",
        "/usr/share/sounds/sf2/FluidR3_GM.sf2",
        "/usr/share/sounds/sf3/default-GM.sf3",
        "/usr/share/fluidsynth/FluidR3_GM.sf2",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    # Scansione veloce in /usr/share/soundfonts
    for base in ["/usr/share/soundfonts", "/usr/share/sounds/sf2"]:
        if os.path.isdir(base):
            for fn in sorted(os.listdir(base)):
                if fn.endswith(".sf2") or fn.endswith(".sf3"):
                    return os.path.join(base, fn)
    return None


NOISE_PREFIXES = (
    "ALSA lib",
    "Jack:",
    "card)",
    "Invalid field card",
    "Cannot open device",
    "(snd_",
    "ALSA:",
    "FluidSynth runtime version",
    "Copyright (C)",
    "Distributed under the",
    "SoundFont(R) is",
    "Rendering audio to file",
)


def _is_noise(line):
    stripped = line.lstrip()
    return any(stripped.startswith(p) for p in NOISE_PREFIXES)


def _print_filtered(text, stream):
    if not text:
        return
    for line in text.splitlines(keepends=True):
        if not _is_noise(line):
            stream.write(line)


def run(cmd, timeout=300):
    print(" ".join(cmd), file=sys.stderr)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"Timeout: {cmd[0]} > {timeout}s", file=sys.stderr)
        return None
    _print_filtered(r.stdout, sys.stderr)
    _print_filtered(r.stderr, sys.stderr)
    return r.returncode


def get_midi_duration(midi_path):
    """Durata del MIDI in secondi via ffprobe (o 0 se non disponibile)."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(midi_path)],
            capture_output=True, text=True, timeout=10)
        return float(r.stdout.strip() or 0)
    except Exception:
        return 0.0


def run_with_time_progress(cmd, total_seconds, pct_from, pct_to, label="",
                            emit_every=0.5):
    """Esegue cmd in Popen con 'creep' progress: la % sale di step regolari
    nel tempo (indipendente dalla velocita' del tool), capped a pct_to - 1.
    """
    import time as _time
    print(" ".join(str(c) for c in cmd), file=sys.stderr)
    try:
        proc = subprocess.Popen(
            [str(c) for c in cmd],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except Exception as e:
        print(f"Errore avvio {cmd[0]}: {e}", file=sys.stderr)
        return 1

    # Step per secondo: distribuisce il range su ~8 secondi target (tipico
    # per fluidsynth su 3-5 min di musica). Se il tool e' piu' veloce,
    # si ferma al cap; se e' piu' lento, resta al cap fino alla fine.
    span = max(1, pct_to - pct_from)
    target_seconds = 4.0
    step_pct = max(1, int(span / target_seconds / 2))  # 2 update/sec
    pct = pct_from
    cap = max(pct_from + 1, pct_to - 1)

    t0 = _time.time()
    last_emit = 0.0
    while proc.poll() is None:
        elapsed = _time.time() - t0
        if elapsed - last_emit >= 0.5:
            if pct < cap:
                pct = min(cap, pct + step_pct)
                print(f"PROGRESS:{pct}", flush=True)
                if label:
                    print(f"    {label}: {pct}%", file=sys.stderr)
            last_emit = elapsed
        _time.sleep(0.1)

    try:
        out, err = proc.communicate(timeout=5)
        _print_filtered(out, sys.stderr)
        _print_filtered(err, sys.stderr)
    except Exception:
        pass

    return proc.returncode


def run_ffmpeg_with_progress(cmd, total_seconds, pct_from, pct_to):
    """Esegue ffmpeg e parsa 'time=HH:MM:SS.SS' per emettere PROGRESS."""
    print(" ".join(str(c) for c in cmd), file=sys.stderr)
    try:
        proc = subprocess.Popen(
            [str(c) for c in cmd],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except Exception as e:
        print(f"Errore avvio ffmpeg: {e}", file=sys.stderr)
        return 1

    import time as _time
    span = max(0.1, pct_to - pct_from)
    time_re = re.compile(r"time=(\d+):(\d+):(\d+\.\d+)")
    t0 = _time.time()
    last_emit = 0.0
    if proc.stderr:
        for line in proc.stderr:
            m = time_re.search(line)
            if m and total_seconds > 0:
                h, mm, ss = m.groups()
                sec = int(h)*3600 + int(mm)*60 + float(ss)
                frac = min(0.99, sec / total_seconds)
                pct = int(pct_from + frac * span)
                print(f"PROGRESS:{pct}", flush=True)
            elif total_seconds <= 0:
                # Fallback: creep ogni 0.5s
                elapsed = _time.time() - t0
                if elapsed - last_emit >= 0.5:
                    pct = min(pct_to - 1,
                              pct_from + int(elapsed * 3))
                    print(f"PROGRESS:{pct}", flush=True)
                    last_emit = elapsed

    proc.wait()
    try:
        out, err = proc.communicate(timeout=2)
        _print_filtered(out, sys.stderr)
        if err:
            _print_filtered(err, sys.stderr)
    except Exception:
        pass
    return proc.returncode


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    input_ly = sys.argv[1]
    output = sys.argv[2]
    lilypond_bin = None
    soundfont = None
    bitrate = 192

    if "--lilypond-bin" in sys.argv:
        i = sys.argv.index("--lilypond-bin")
        if i + 1 < len(sys.argv):
            lilypond_bin = sys.argv[i + 1]
    if "--soundfont" in sys.argv:
        i = sys.argv.index("--soundfont")
        if i + 1 < len(sys.argv):
            soundfont = sys.argv[i + 1]
    if "--bitrate" in sys.argv:
        i = sys.argv.index("--bitrate")
        if i + 1 < len(sys.argv):
            try:
                bitrate = int(sys.argv[i + 1])
            except ValueError:
                pass

    if not os.path.isfile(input_ly):
        print(f"File non trovato: {input_ly}", file=sys.stderr)
        sys.exit(1)

    ext = os.path.splitext(output)[1].lower()
    if ext not in (".ogg", ".mp3", ".wav"):
        print(f"Estensione non supportata: {ext} (usa .ogg, .mp3 o .wav)", file=sys.stderr)
        sys.exit(1)

    # Trova lilypond
    if not lilypond_bin or not os.path.isfile(lilypond_bin):
        lilypond_bin = find_binary("lilypond")
    if not lilypond_bin:
        print("lilypond non trovato. Configura in Impostazioni -> LilyPond.", file=sys.stderr)
        sys.exit(2)

    # Trova fluidsynth
    fluidsynth = find_binary("fluidsynth")
    if not fluidsynth:
        print("fluidsynth non trovato. Installa con: pacman -S fluidsynth", file=sys.stderr)
        sys.exit(3)

    # Trova soundfont
    soundfont = find_soundfont(soundfont)
    if not soundfont:
        print("SoundFont (.sf2/.sf3) non trovato in /usr/share/soundfonts.", file=sys.stderr)
        print("Installa con: pacman -S soundfont-fluid", file=sys.stderr)
        sys.exit(4)

    # ffmpeg solo se serve (MP3)
    ffmpeg = None
    if ext == ".mp3":
        ffmpeg = find_binary("ffmpeg")
        if not ffmpeg:
            print("ffmpeg non trovato (necessario per MP3).", file=sys.stderr)
            sys.exit(5)

    print(f"lilypond:    {lilypond_bin}")
    print(f"fluidsynth:  {fluidsynth}")
    print(f"soundfont:   {soundfont}")
    if ffmpeg:
        print(f"ffmpeg:      {ffmpeg}")

    import shutil as _shutil
    import atexit

    tmp_parent = "/var/tmp" if os.path.isdir("/var/tmp") else None
    tmp_dir = tempfile.mkdtemp(prefix="galilevi-audio-", dir=tmp_parent)
    base = os.path.splitext(os.path.basename(input_ly))[0]
    midi_path = os.path.join(tmp_dir, base + ".midi")

    def _cleanup_audio():
        try:
            if os.path.isdir(tmp_dir):
                _shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass
    atexit.register(_cleanup_audio)

    # 1) Compila in MIDI
    print("==> 1/3: lilypond -> MIDI")
    rc = run([lilypond_bin, "--silent", "-o", os.path.join(tmp_dir, base), input_ly])
    if rc != 0 or not os.path.isfile(midi_path):
        # LilyPond a volte produce .mid invece di .midi
        alt = os.path.join(tmp_dir, base + ".mid")
        if os.path.isfile(alt):
            midi_path = alt
        else:
            print("LilyPond non ha prodotto il MIDI.", file=sys.stderr)
            sys.exit(6)

    # Durata MIDI per stimare progress
    print("PROGRESS:10", flush=True)
    midi_dur = get_midi_duration(midi_path)
    print(f"    durata MIDI: {midi_dur:.2f}s", file=sys.stderr)

    # 2) fluidsynth (progress temporale)
    if ext == ".ogg":
        print("==> 2/3: fluidsynth -> OGG (1 step)")
        rc = run_with_time_progress(
            [fluidsynth, "-ni", "-T", "oga", "-F", output, "-r", "44100",
             soundfont, midi_path],
            total_seconds=midi_dur, pct_from=15, pct_to=95,
            label="fluidsynth")
        if rc != 0 or not os.path.isfile(output):
            print("fluidsynth fallito (OGG).", file=sys.stderr)
            sys.exit(7)
    elif ext == ".wav":
        print("==> 2/3: fluidsynth -> WAV (1 step)")
        rc = run_with_time_progress(
            [fluidsynth, "-ni", "-T", "wav", "-F", output, "-r", "44100",
             soundfont, midi_path],
            total_seconds=midi_dur, pct_from=15, pct_to=95,
            label="fluidsynth")
        if rc != 0 or not os.path.isfile(output):
            print("fluidsynth fallito (WAV).", file=sys.stderr)
            sys.exit(7)
    else:  # MP3
        print("==> 2/3: fluidsynth -> WAV (temporaneo)")
        tmp_wav = os.path.join(tmp_dir, base + ".wav")
        rc = run_with_time_progress(
            [fluidsynth, "-ni", "-T", "wav", "-F", tmp_wav, "-r", "44100",
             soundfont, midi_path],
            total_seconds=midi_dur, pct_from=15, pct_to=75,
            label="fluidsynth")
        if rc != 0 or not os.path.isfile(tmp_wav):
            print("fluidsynth fallito (WAV temporaneo).", file=sys.stderr)
            sys.exit(7)

        print("==> 3/3: ffmpeg -> MP3")
        rc = run_ffmpeg_with_progress(
            [ffmpeg, "-y", "-i", tmp_wav, "-codec:a", "libmp3lame",
             "-b:a", f"{bitrate}k", output],
            total_seconds=midi_dur, pct_from=75, pct_to=95)
        if rc != 0 or not os.path.isfile(output):
            print("ffmpeg fallito (MP3).", file=sys.stderr)
            sys.exit(8)

    # Smooth finish: interpola dal pct corrente a 100 in 3 step (0.3s)
    import time as _t
    last_pct = 90  # fallback se non l'ultimo emesso
    # Il prossimo PROGRESS:100 finale lo emette il main_window come
    # "completato" dopo QTimer.singleShot(1500). Qui facciamo piccoli step.
    for step in (95, 98, 100):
        print(f"PROGRESS:{step}", flush=True)
        _t.sleep(0.1)

    size = os.path.getsize(output)
    print(f"OK: {output} ({size} byte)")


if __name__ == "__main__":
    main()
