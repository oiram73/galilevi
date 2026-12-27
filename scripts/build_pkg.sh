#!/bin/zsh
set -e

SRC=~/GalileVi
PKG=~/galilevi-pkg

# 1) Leggi versione (es. "1.0.9-1")
FULL_VER=$(cat "$SRC/VERSION" | tr -d '[:space:]')
PKGVER=${FULL_VER%%-*}
PKGREL=${FULL_VER##*-}

if [ "$PKGVER" = "$PKGREL" ]; then
    echo "[ERR] VERSION non ha il suffisso -N (es. 1.0.9-1): $FULL_VER"
    exit 1
fi
echo "[i] VERSION=$FULL_VER -> pkgver=$PKGVER pkgrel=$PKGREL"

# 2) Rigenera tar (con splash in automatico)
cd "$SRC"
echo "[i] Eseguo build_tar.py..."
/usr/bin/python3 build_tar.py

TAR="$SRC/galilevi-${PKGVER}.tar.gz"
if [ ! -f "$TAR" ]; then
    echo "[ERR] Tar non trovato: $TAR"
    exit 1
fi
TAR_SHA=$(sha256sum "$TAR" | awk '{print $1}')
echo "[i] SHA256 tar: $TAR_SHA"

# 3) Copia in ~/galilevi-pkg
cp -f "$TAR" "$PKG/"

# 4) Aggiorna PKGBUILD (pkgver, pkgrel, source, sha256sums)
cd "$PKG"
python3 - "$PKGVER" "$PKGREL" "$TAR_SHA" <<'PYEOF'
import re, sys
from pathlib import Path

pkgver, pkgrel, tar_sha = sys.argv[1], sys.argv[2], sys.argv[3]
p = Path("PKGBUILD")
txt = p.read_text()

# pkgver e pkgrel
txt = re.sub(r"^pkgver=.*$", f"pkgver={pkgver}", txt, flags=re.M)
txt = re.sub(r"^pkgrel=.*$", f"pkgrel={pkgrel}", txt, flags=re.M)

# source: sostituisce SOLO la stringa tra virgolette "galilevi-X.Y.Z.tar.gz"
txt = re.sub(r'galilevi-[\d.]+\.tar\.gz',
             f'galilevi-{pkgver}.tar.gz', txt)

# sha256sums: primo = tar_sha, altri = SKIP (file locali)
def repl(m):
    whole = m.group(0)
    body = whole[len("sha256sums=("):-1]
    items = re.findall(r"'([^']*)'", body)
    if not items:
        items = [tar_sha, "SKIP", "SKIP"]
    else:
        items[0] = tar_sha
        for i in range(1, len(items)):
            items[i] = "SKIP"
    return "sha256sums=(" + " ".join(f"'{x}'" for x in items) + ")"

txt = re.sub(r"sha256sums=\([^)]*\)", repl, txt, flags=re.DOTALL)
p.write_text(txt)
print("[OK] PKGBUILD aggiornato")
PYEOF

echo "[i] Verifica PKGBUILD:"
grep -E "^pkgver=|^pkgrel=|^sha256sums=" PKGBUILD

# 5) makepkg -f (pulizia preventiva)
rm -rf pkg src
rm -f ./*.pkg.tar.zst
echo "[i] makepkg -f..."
makepkg -f

PKG_FILE="galilevi-${PKGVER}-${PKGREL}-any.pkg.tar.zst"
if [ ! -f "$PKG_FILE" ]; then
    echo "[ERR] Pacchetto non creato: $PKG_FILE"
    exit 1
fi

# 6) Riepilogo
echo
echo "========================================="
echo "Pacchetto: $PKG/$PKG_FILE"
echo "SHA256: $(sha256sum "$PKG_FILE" | awk '{print $1}')"
echo
echo "Installa con:"
echo "  sudo pacman -U $PKG/$PKG_FILE"
echo "========================================="
