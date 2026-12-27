#!/usr/bin/env python3
r"""Esporta un file .ly in video MP4 con barra-sequencer sovrapposta.

Prototipo: usa spacetime_dump + seq_geometric + PIL + ffmpeg.
Niente Qt, niente MuseScore. Solo LilyPond + fluidsynth + ffmpeg.

Uso:
    python export_video.py input.ly output.mp4 [--fps 20] [--max-seconds 10]
"""
import sys
import os
import io
import json
import tempfile
import subprocess
from pathlib import Path

# Cerca lilyeditor in più posizioni (dev, installato, __file__)
_script_dir = Path(__file__).resolve().parent
_candidates = [
    _script_dir.parent,                           # /opt/GalileVi  o  ~/GalileVi
    Path("/opt/GalileVi"),
    Path.home() / "GalileVi",
    Path.home() / "GalileVi",
]
for _cand in _candidates:
    if _cand.is_dir() and (_cand / "lilyeditor").is_dir():
        sys.path.insert(0, str(_cand))
        break

from lilyeditor.spacetime_dump import extract_spacetime
from lilyeditor.seq_geometric import (
    extract_systems_from_pdf,
    merge_staves_into_systems,
)

import pymupdf as fitz
from PIL import Image, ImageDraw


def find_lilypond():
    p = os.path.expanduser("~/bin/lilypond-2.24.4/bin/lilypond")
    if os.path.isfile(p):
        return p
    import shutil
    return shutil.which("lilypond")


def get_audio_duration(wav_path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "json", str(wav_path)],
        capture_output=True, text=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])


def find_sys(data, tick_cur):
    for i, s in enumerate(data["systems"]):
        if s["tick_start"] <= tick_cur <= s["tick_end"]:
            return i
    last = 0
    for i, s in enumerate(data["systems"]):
        if s["tick_end"] < tick_cur:
            last = i
        else:
            break
    return last


def x_from_events(dump_sys, tick_cur):
    events = dump_sys["events"]
    if not events:
        return dump_sys["x_min"]
    if tick_cur <= events[0][0]:
        return dump_sys["x_min"]
    if tick_cur >= events[-1][0]:
        return dump_sys["x_max"]
    for j in range(len(events) - 1):
        t0, x0, _ = events[j]
        t1, x1, _ = events[j + 1]
        if t0 <= tick_cur <= t1:
            if t1 == t0:
                return x0
            frac = (tick_cur - t0) / (t1 - t0)
            return x0 + frac * (x1 - x0)
    return dump_sys["x_max"]


def compute_bar_position(tick_cur, data, pdf_systems):
    sys_idx = find_sys(data, tick_cur)
    if sys_idx >= len(pdf_systems) or sys_idx >= len(data["systems"]):
        return None
    dump_sys = data["systems"][sys_idx]
    pdf_sys = pdf_systems[sys_idx]
    x_dump = x_from_events(dump_sys, tick_cur)
    dump_w = dump_sys["x_max"] - dump_sys["x_min"]
    pdf_w = pdf_sys["x_max"] - pdf_sys["x_min"]
    scale_x = pdf_w / dump_w if dump_w > 0 else 1.0
    x_pdf = pdf_sys["x_min"] + (x_dump - dump_sys["x_min"]) * scale_x
    x_pdf = max(pdf_sys["x_min"], min(pdf_sys["x_max"], x_pdf))
    return (pdf_sys["page"], x_pdf, pdf_sys["y_top"], pdf_sys["y_bot"], sys_idx)


def render_frame_animated(page_img, pdf_sys, bar_x_pdf, y_top_pdf, y_bot_pdf,
                          render_zoom, progress, include_title,
                          target_w=1280, target_h=720, margin_pt=20):
    """progress: 0 = pagina intera, 1 = zoom sistema (lerp del crop)."""
    page_w_pt = page_img.width / render_zoom
    page_h_pt = page_img.height / render_zoom

    # Rettangolo zoom (sistema)
    if include_title:
        zy0 = 5
    else:
        zy0 = max(0, pdf_sys["y_top"] - margin_pt)
    rect_zoom = (
        max(0, pdf_sys["x_min"] - margin_pt),
        zy0,
        min(page_w_pt, pdf_sys["x_max"] + margin_pt),
        min(page_h_pt, pdf_sys["y_bot"] + margin_pt),
    )
    # Rettangolo pagina intera
    rect_full = (0, 0, page_w_pt, page_h_pt)

    p = max(0.0, min(1.0, progress))
    x0 = rect_full[0] + (rect_zoom[0] - rect_full[0]) * p
    y0 = rect_full[1] + (rect_zoom[1] - rect_full[1]) * p
    x1 = rect_full[2] + (rect_zoom[2] - rect_full[2]) * p
    y1 = rect_full[3] + (rect_zoom[3] - rect_full[3]) * p

    px_x0 = int(x0 * render_zoom)
    px_y0 = int(y0 * render_zoom)
    px_x1 = int(x1 * render_zoom)
    px_y1 = int(y1 * render_zoom)
    crop_w = px_x1 - px_x0
    crop_h = px_y1 - px_y0
    if crop_w <= 0 or crop_h <= 0:
        return None

    cropped = page_img.crop((px_x0, px_y0, px_x1, px_y1))

    scale = min(target_w / crop_w, target_h / crop_h)
    new_w = int(crop_w * scale)
    new_h = int(crop_h * scale)
    resized = cropped.resize((new_w, new_h), Image.LANCZOS)

    canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    paste_x = (target_w - new_w) // 2
    paste_y = (target_h - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y))

    bar_x = (bar_x_pdf - x0) * render_zoom * scale + paste_x
    bar_y0 = (y_top_pdf - y0) * render_zoom * scale + paste_y
    bar_y1 = (y_bot_pdf - y0) * render_zoom * scale + paste_y
    if bar_y0 > bar_y1:
        bar_y0, bar_y1 = bar_y1, bar_y0

    draw = ImageDraw.Draw(canvas)
    bar_w = max(4, target_w // 160)
    draw.rectangle([bar_x - bar_w/2, bar_y0, bar_x + bar_w/2, bar_y1],
                   fill=(220, 30, 30))
    return canvas


def render_zoomed_frame(page_img, pdf_sys, bar_x_pdf, y_top_pdf, y_bot_pdf,
                        render_zoom, target_w=1280, target_h=720, margin_pt=20,
                        include_title=False):
    """Croppa la pagina al sistema, la adatta al canvas target, disegna la barra.
    Se include_title=True, estende il crop verso l'alto per includere il titolo.
    Ritorna una nuova PIL.Image o None se il sistema è degenere.
    """
    page_w_pt = page_img.width / render_zoom
    page_h_pt = page_img.height / render_zoom

    x0_pt = max(0, pdf_sys["x_min"] - margin_pt)
    x1_pt = min(page_w_pt, pdf_sys["x_max"] + margin_pt)
    if include_title:
        y0_pt = 5
    else:
        y0_pt = max(0, pdf_sys["y_top"] - margin_pt)
    y1_pt = min(page_h_pt, pdf_sys["y_bot"] + margin_pt)

    px_x0 = int(x0_pt * render_zoom)
    px_y0 = int(y0_pt * render_zoom)
    px_x1 = int(x1_pt * render_zoom)
    px_y1 = int(y1_pt * render_zoom)

    crop_w = px_x1 - px_x0
    crop_h = px_y1 - px_y0
    if crop_w <= 0 or crop_h <= 0:
        return None

    cropped = page_img.crop((px_x0, px_y0, px_x1, px_y1))

    scale = min(target_w / crop_w, target_h / crop_h)
    new_w = int(crop_w * scale)
    new_h = int(crop_h * scale)
    resized = cropped.resize((new_w, new_h), Image.LANCZOS)

    canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    paste_x = (target_w - new_w) // 2
    paste_y = (target_h - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y))

    bar_x = (bar_x_pdf - x0_pt) * render_zoom * scale + paste_x
    bar_y0 = (y_top_pdf - y0_pt) * render_zoom * scale + paste_y
    bar_y1 = (y_bot_pdf - y0_pt) * render_zoom * scale + paste_y
    if bar_y0 > bar_y1:
        bar_y0, bar_y1 = bar_y1, bar_y0

    draw = ImageDraw.Draw(canvas)
    bar_w = max(6, target_w // 160)
    draw.rectangle([bar_x - bar_w/2, bar_y0, bar_x + bar_w/2, bar_y1],
                   fill=(220, 30, 30))
    return canvas


def render_page_image(pdf_doc, page_num, zoom, cache):
    if page_num in cache:
        return cache[page_num]
    page = pdf_doc[page_num]
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
    cache[page_num] = img
    return img


def main():
    if len(sys.argv) < 3:
        print("Uso: export_video.py INPUT.ly OUTPUT.mp4 [--fps 20] [--max-seconds 10]")
        sys.exit(1)

    ly_path = sys.argv[1]
    out_mp4 = sys.argv[2]
    fps = 20
    max_seconds = 999
    intro_seconds = 1.5
    zoom_transition = 1.0
    if "--fps" in sys.argv:
        fps = int(sys.argv[sys.argv.index("--fps") + 1])
    if "--max-seconds" in sys.argv:
        max_seconds = int(sys.argv[sys.argv.index("--max-seconds") + 1])
    if "--intro-seconds" in sys.argv:
        intro_seconds = float(sys.argv[sys.argv.index("--intro-seconds") + 1])
    if "--zoom-transition" in sys.argv:
        zoom_transition = float(sys.argv[sys.argv.index("--zoom-transition") + 1])

    lilypond_bin = find_lilypond()
    if not lilypond_bin:
        print("ERRORE: lilypond non trovato", file=sys.stderr)
        sys.exit(1)

    import shutil as _shutil
    import time as _time

    def _cleanup_old_video_tmp(max_age_hours=2):
        for base_dir in ("/var/tmp", "/tmp"):
            if not os.path.isdir(base_dir):
                continue
            now = _time.time()
            try:
                for name in os.listdir(base_dir):
                    if name.startswith("galilevi-video-"):
                        p = os.path.join(base_dir, name)
                        try:
                            age_h = (now - os.path.getmtime(p)) / 3600
                            if age_h > max_age_hours:
                                _shutil.rmtree(p, ignore_errors=True)
                        except OSError:
                            pass
            except OSError:
                pass

    _cleanup_old_video_tmp()

    # /tmp e' tmpfs (RAM, ~3GB): usa /var/tmp (disco) per i frame
    tmp_parent = "/var/tmp" if os.path.isdir("/var/tmp") else None
    tmp_dir = Path(tempfile.mkdtemp(prefix="galilevi-video-", dir=tmp_parent))
    base = Path(ly_path).stem

    def _cleanup():
        try:
            if tmp_dir.exists():
                _shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass

    import atexit
    atexit.register(_cleanup)

    # 1) Compila .ly -> PDF + MIDI
    print("[1/6] Compilazione LilyPond...")
    subprocess.run(
        [lilypond_bin, "--silent", "-o", str(tmp_dir / base), ly_path],
        capture_output=True)
    pdf_path = tmp_dir / f"{base}.pdf"
    midi_path = tmp_dir / f"{base}.midi"
    if not pdf_path.exists():
        # Prova anche .mid
        alt_midi = tmp_dir / f"{base}.mid"
        if alt_midi.exists():
            midi_path = alt_midi
        else:
            print(f"ERRORE: PDF/MIDI non generati in {tmp_dir}", file=sys.stderr)
            sys.exit(2)

    # 2) Audio WAV via fluidsynth
    print("[2/6] Audio via fluidsynth...")
    wav_path = tmp_dir / f"{base}.wav"
    sf = "/usr/share/soundfonts/FluidR3_GM.sf2"
    subprocess.run(
        ["fluidsynth", "-ni", "-T", "wav", "-F", str(wav_path), "-r", "44100",
         sf, str(midi_path)],
        capture_output=True)
    if not wav_path.exists():
        print("ERRORE: audio non generato", file=sys.stderr)
        sys.exit(3)

    durata_audio = get_audio_duration(wav_path)
    print(f"    durata audio: {durata_audio:.2f}s")

    # 3) Dump spacetime
    print("[3/6] Estrazione spacetime...")
    data = extract_spacetime(ly_path)
    print(f"    {len(data['systems'])} sistemi, tick_max={data['tick_max']}")

    # 4) Sistemi PDF
    print("[4/6] Estrazione sistemi PDF...")
    staves = extract_systems_from_pdf(str(pdf_path))
    pdf_systems = merge_staves_into_systems(staves, len(data["systems"]))
    print(f"    {len(pdf_systems)} sistemi PDF")

    # 5) Frame
    print(f"[5/6] Generazione frame (fps={fps}, max={max_seconds}s)...")
    frames_dir = tmp_dir / "frames"
    frames_dir.mkdir()
    zoom = 2.0
    page_cache = {}
    pdf_doc = fitz.open(str(pdf_path))
    tick_max = data["tick_max"]

    n_frames = min(int(durata_audio * fps), max_seconds * fps)

    for f in range(n_frames):
        t = f / fps
        tick_cur = (t / durata_audio) * tick_max if durata_audio > 0 else 0
        pos = compute_bar_position(tick_cur, data, pdf_systems)
        if pos is None:
            continue
        page, x_pdf, y_top, y_bot, sys_idx = pos
        page_img = render_page_image(pdf_doc, page, zoom, page_cache)
        pdf_sys = pdf_systems[sys_idx]

        # Calcola progress: 0 = pagina intera, 1 = zoom sistema
        if t < intro_seconds:
            progress = 0.0
        elif t < intro_seconds + zoom_transition:
            progress = (t - intro_seconds) / zoom_transition
        else:
            progress = 1.0

        img = render_frame_animated(
            page_img, pdf_sys, x_pdf, y_top, y_bot, zoom,
            progress=progress,
            include_title=(sys_idx == 0),
            target_w=1280, target_h=720, margin_pt=20)

        if img is None:
            continue

        try:
            img.save(frames_dir / f"frame_{f:05d}.png")
        except OSError as e:
            if getattr(e, "errno", None) == 28:
                print(f"ERRORE: spazio esaurito durante il salvataggio del frame {f}.", file=sys.stderr)
                print(f"  Temp dir: {tmp_dir}", file=sys.stderr)
                print(f"  Libera spazio e riprova.", file=sys.stderr)
                sys.exit(6)
            raise
        if f % 5 == 0:
            print(f"    frame {f}/{n_frames}", flush=True)

    pdf_doc.close()

    if n_frames == 0:
        print("ERRORE: nessun frame generato", file=sys.stderr)
        sys.exit(4)

    # 6) ffmpeg
    print("[6/6] ffmpeg...")
    result = subprocess.run([
        "ffmpeg", "-y",
        "-framerate", str(fps),
        "-start_number", "0",
        "-i", str(frames_dir / "frame_%05d.png"),
        "-i", str(wav_path),
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest",
        out_mp4
    ], capture_output=True, text=True)

    if result.returncode != 0:
        print("ERRORE ffmpeg (exit " + str(result.returncode) + "):", file=sys.stderr)
        print(result.stderr[-3000:], file=sys.stderr)
        sys.exit(5)

    if not Path(out_mp4).exists() or os.path.getsize(out_mp4) == 0:
        print("ERRORE: ffmpeg non ha prodotto un file valido.", file=sys.stderr)
        sys.exit(5)

    print(f"OK: {out_mp4} ({os.path.getsize(out_mp4)} byte)")


if __name__ == "__main__":
    main()
