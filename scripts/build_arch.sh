#!/bin/bash
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
FULL_VER="$(tr -d '[:space:]' < "$SRC/VERSION")"
VER="${FULL_VER%-*}"
REL="${FULL_VER##*-}"
if [ "$VER" = "$FULL_VER" ]; then REL=1; fi
WORK="$SRC/build_arch"
rm -rf "$WORK"
mkdir -p "$WORK/galilevi-$VER"
for item in main.py requirements.txt gui.ly README.md MANUALE.md MANUAL.md LICENSE VERSION splash.jpg galilevi_icon.png galilevi.desktop lilyeditor scripts; do
  cp -r "$SRC/$item" "$WORK/galilevi-$VER/"
done
find "$WORK/galilevi-$VER" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$WORK/galilevi-$VER" -name '*.pyc' -delete
find "$WORK/galilevi-$VER" -name '*.bak*' -delete
cd "$WORK"
tar -czf "galilevi-$VER.tar.gz" "galilevi-$VER"
cp "$SRC/galilevi.desktop" "$SRC/galilevi_icon.png" "$WORK/"
cat > PKGBUILD << PKG
pkgname=galilevi
pkgver=$VER
pkgrel=$REL
pkgdesc="LilyPond editor designed with particular attention to classical guitar"
arch=('any')
url="https://github.com/oiram73/galilevi"
license=('GPL-3.0-or-later')
depends=('python' 'python-pyqt6' 'python-pymupdf' 'python-pillow' 'python-mido' 'noto-fonts-emoji' 'ttf-dejavu')
optdepends=('lilypond: compile LilyPond files' 'fluidsynth: MIDI playback' 'python-rtmidi: preferred MIDI backend')
source=("galilevi-\$pkgver.tar.gz" 'galilevi.desktop' 'galilevi_icon.png')
sha256sums=('SKIP' 'SKIP' 'SKIP')
package() {
  install -d "\$pkgdir/opt/GalileVi"
  cp -r "\$srcdir/galilevi-\$pkgver/." "\$pkgdir/opt/GalileVi/"
  echo "\$pkgver-\$pkgrel" > "\$pkgdir/opt/GalileVi/VERSION"
  install -d "\$pkgdir/usr/bin"
  printf '%s\n' '#!/bin/bash' 'export GALILEVI_INSTALLED=1' 'cd /opt/GalileVi' 'exec python main.py "\$@"' > "\$pkgdir/usr/bin/galilevi"
  chmod 755 "\$pkgdir/usr/bin/galilevi"
  install -Dm644 "\$srcdir/galilevi.desktop" "\$pkgdir/usr/share/applications/galilevi.desktop"
  install -Dm644 "\$srcdir/galilevi_icon.png" "\$pkgdir/usr/share/icons/hicolor/256x256/apps/galilevi_icon.png"
}
PKG
makepkg -f --noconfirm --nodeps
cp ./*.pkg.tar.zst "$SRC/"
ls -lh "$SRC"/*.pkg.tar.zst
