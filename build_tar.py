import os, tarfile, re, hashlib
import sys
import subprocess

INCLUDE = [
    "main.py", "requirements.txt", "gui.ly", "README.md",
    "VERSION", "splash.jpg", "galilevi_icon.png",
    "MANUALE.md", "MANUAL.md",
    "MANUALE.pdf", "MANUAL.pdf",
    "lilyeditor/",
    "scripts/lytk_export.py",
    "scripts/musicxml_import.py",
    "scripts/export_audio.py",
    "scripts/export_video.py",
]
ALLOWED_EXTS = (".py", ".ly", ".txt", ".md", ".jpg", ".png", ".pdf")

def should_exclude_file(path):
    if re.search(r"\.bak$|\.bak_|\.bak\d|\.before|\.broken|\.mess_", path):
        return True
    if path.endswith(".pyc") or path.endswith(".pyo"):
        return True
    ext = os.path.splitext(path)[1].lower()
    if not ext:
        return True
    return ext not in ALLOWED_EXTS

def should_exclude_dir(name):
    return name in ("__pycache__", ".git", "venv", "env", "node_modules")

base = os.getcwd()
# Leggi la versione completa da VERSION (es. "1.0.5-21")
# e usa solo la parte pkgver (prima del '-') per il nome del tar
try:
    with open(os.path.join(base, "VERSION"), encoding="utf-8") as _vf:
        _full_ver = _vf.read().strip()
except Exception:
    _full_ver = "1.0.5"

# Genera automaticamente lo splash screen prima di creare il tar
try:
    splash_script = os.path.join(base, "scripts", "make_splash.py")
    if os.path.exists(splash_script):
        subprocess.run([sys.executable, splash_script], check=True)
except Exception as e:
    print(f"ATTENZIONE: Impossibile generare lo splash screen: {e}")
    # Non blocchiamo la build, ma avvisiamo

_pkgver = _full_ver.split("-")[0] or "1.0.5"

arc_prefix = f"galilevi-{_pkgver}"
files = []
for item in INCLUDE:
    full = os.path.join(base, item)
    if not os.path.exists(full):
        continue
    if os.path.isfile(full):
        if not should_exclude_file(item):
            files.append((full, os.path.join(arc_prefix, item)))
    else:
        for root, dirs, fnames in os.walk(full):
            dirs[:] = [d for d in dirs if not should_exclude_dir(d)]
            for fn in fnames:
                ff = os.path.join(root, fn)
                rel = os.path.relpath(ff, base)
                if not should_exclude_file(rel):
                    files.append((ff, os.path.join(arc_prefix, rel)))

print(f"File da includere: {len(files)}")
out = os.path.join(base, f"galilevi-{_pkgver}.tar.gz")
with tarfile.open(out, "w:gz") as tar:
    for full, arc in files:
        tar.add(full, arcname=arc)
print(f"✓ Creato: {out} ({os.path.getsize(out)} byte)")

h = hashlib.sha256()
with open(out, "rb") as f:
    for chunk in iter(lambda: f.read(65536), b""):
        h.update(chunk)
sha = h.hexdigest()
print(f"  SHA256: {sha}")
with open("/tmp/galilevi_sha.txt", "w") as f:
    f.write(sha)
