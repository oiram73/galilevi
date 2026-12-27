#!/usr/bin/env python3
r"""Importa un file MusicXML in LilyPond usando musicxml2ly.

Uso:
    python musicxml_import.py input.musicxml output.ly [--lilypond-bin PATH]
"""
import sys
import os
import re
import shutil
import subprocess
import tempfile


def find_musicxml2ly(lilypond_bin=None):
    """Trova musicxml2ly preferendo quello accanto a lilypond."""
    if lilypond_bin and os.path.isfile(lilypond_bin):
        cand = os.path.join(os.path.dirname(lilypond_bin), "musicxml2ly")
        if os.path.isfile(cand):
            return cand
    which = shutil.which("musicxml2ly")
    if which:
        return which
    for cand in [
        os.path.expanduser("~/bin/lilypond-2.24.4/bin/musicxml2ly"),
        "/usr/bin/musicxml2ly",
        "/usr/local/bin/musicxml2ly",
    ]:
        if os.path.isfile(cand):
            return cand
    return None


def get_lilypond_version(lilypond_bin):
    """Estrae '2.24.4' da path tipo '/home/.../lilypond-2.24.4/bin/lilypond'."""
    if not lilypond_bin:
        return None
    m = re.search(r'lilypond-(\d+\.\d+(?:\.\d+)?)', lilypond_bin)
    if m:
        return m.group(1)
    return None


def downgrade_version_in_ly(ly_path, target_version):
    """Riscrive \\version "..." nel file .ly con la versione target."""
    with open(ly_path, "r", encoding="utf-8") as f:
        content = f.read()
    new_content = re.sub(r'\\version\s+"[^"]+"',
                         '\\\\version "' + target_version + '"',
                         content, count=1)
    if new_content != content:
        with open(ly_path, "w", encoding="utf-8") as f:
            f.write(new_content)
        return True
    return False



def _move_header_to_score(filepath):
    import re
    with open(filepath, 'r', encoding='utf-8') as f:
        text = f.read()
    
    m = re.search(r'^\\header\s*\{', text, re.MULTILINE)
    if not m:
        return
    start = m.start()
    bo = text.index('{', start)
    depth = 1
    pos = bo + 1
    while pos < len(text) and depth > 0:
        if text[pos] == '{': depth += 1
        elif text[pos] == '}': depth -= 1
        pos += 1
    end = pos
    
    header_text = text[start:end]
    text = text[:start] + text[end:]
    
    m_score = re.search(r'\\score\s*\{', text)
    if not m_score:
        return
    bo_score = text.index('{', m_score.start())
    
    indented = '\n  ' + header_text.replace('\n', '\n  ') + '\n'
    text = text[:bo_score+1] + indented + text[bo_score+1:]
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)


def _inject_guitar_setup(filepath):
    import re
    with open(filepath, 'r', encoding='utf-8') as f:
        text = f.read()
    
    if '\\include "gui.ly"' not in text:
        m_ver = re.search(r'(\\version\s+"[^"]+")', text)
        if m_ver:
            text = text[:m_ver.end()] + '\n\\include "gui.ly"' + text[m_ver.end():]
            
    if 'dita = {' not in text:
        dita_block = r"""dita = {
  \override StringNumber.add-stem-support = ##t
  \override StrokeFinger.avoid-slur = #'outside
  \override StrokeFinger.add-stem-support = ##t
  \override StrokeFinger.font-size = #0
  \override StringNumber.staff-padding = #'1.5
  \override Staff.OttavaBracket.dash-period = #0.2
  \override StringNumber.bound-details.down.padding = #2
  \override Accidental.extra-offset = #'(0.25 . 0)
  \override Fingering.extra-offset = #'(0.25 . 0)
  \override Glissando.extra-offset = #'(-0.25 . 0)
  \override Glissando.bound-details.right.padding = #1.5
  \override Glissando.minimum-length = #5
  \override Glissando.springs-and-rods = #ly:spanner::set-spacing-rods
  \override Glissando.thickness = #2
  \override Score.Arpeggio.X-offset = #'-1.5
}"""
        m_var = re.search(r'^[a-zA-Z_]\w*\s*=', text, re.MULTILINE)
        if m_var:
            text = text[:m_var.start()] + dita_block + '\n\n' + text[m_var.start():]
        else:
            text += '\n\n' + dita_block
            
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)

def main():
    if len(sys.argv) < 3:
        print("Uso: musicxml_import.py INPUT.musicxml OUTPUT.ly [--lilypond-bin PATH]",
              file=sys.stderr)
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]
    lilypond_bin = None
    if "--lilypond-bin" in sys.argv:
        idx = sys.argv.index("--lilypond-bin")
        if idx + 1 < len(sys.argv):
            lilypond_bin = sys.argv[idx + 1]

    if not os.path.isfile(input_path):
        print(f"File non trovato: {input_path}", file=sys.stderr)
        sys.exit(1)

    musicxml2ly = find_musicxml2ly(lilypond_bin)
    if not musicxml2ly:
        print("musicxml2ly non trovato.", file=sys.stderr)
        sys.exit(2)

    print(f"musicxml2ly: {musicxml2ly}")

    target_version = get_lilypond_version(lilypond_bin)
    if target_version:
        print(f"lilypond version: {target_version}")

    tmp_dir = tempfile.mkdtemp(prefix="musicxml2ly-")
    base = os.path.splitext(os.path.basename(output_path))[0]
    tmp_output = os.path.join(tmp_dir, base + ".ly")

    cmd = [musicxml2ly, "-o", tmp_output, input_path]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        print("Timeout: musicxml2ly > 120 secondi.", file=sys.stderr)
        sys.exit(3)

    if result.stdout:
        print(result.stdout, end="")
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)

    if result.returncode != 0:
        print(f"musicxml2ly fallito (exit {result.returncode}).", file=sys.stderr)
        sys.exit(4)

    if not os.path.isfile(tmp_output):
        print("musicxml2ly non ha prodotto il file .ly atteso.", file=sys.stderr)
        sys.exit(5)

    if target_version:
        downgrade_version_in_ly(tmp_output, target_version)

    shutil.move(tmp_output, output_path)
    _move_header_to_score(output_path)
    _inject_guitar_setup(output_path)
    print(f"OK: {output_path}")


if __name__ == "__main__":
    main()
