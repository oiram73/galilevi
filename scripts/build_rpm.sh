#!/bin/bash
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
FULL_VER="$(tr -d '[:space:]' < "$SRC/VERSION")"
VER="${FULL_VER%-*}"
REL="${FULL_VER##*-}"
if [ "$VER" = "$FULL_VER" ]; then REL=1; fi
WORK="$SRC/build_rpm"
rm -rf "$WORK"
mkdir -p "$WORK"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
mkdir -p "$WORK/stage/opt/GalileVi" "$WORK/stage/usr/bin" "$WORK/stage/usr/share/applications" "$WORK/stage/usr/share/icons/hicolor/256x256/apps"
for item in main.py requirements.txt gui.ly README.md MANUALE.md MANUAL.md LICENSE VERSION splash.jpg galilevi_icon.png galilevi.desktop lilyeditor scripts; do
  cp -r "$SRC/$item" "$WORK/stage/opt/GalileVi/"
done
mkdir -p "$WORK/stage/opt/GalileVi/vendor" "$WORK/vendor_dl"
python3 -m pip download --no-deps --dest "$WORK/vendor_dl" "mido>=1.3"
python3 -c "import glob,zipfile,sys; zipfile.ZipFile(glob.glob(sys.argv[1])[0]).extractall(sys.argv[2])" "$WORK/vendor_dl/mido-*.whl" "$WORK/stage/opt/GalileVi/vendor"
find "$WORK/stage/opt/GalileVi" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true
find "$WORK/stage/opt/GalileVi" -name '*.pyc' -delete
find "$WORK/stage/opt/GalileVi" -name '*.bak*' -delete
printf '%s
' '#!/bin/bash' 'export GALILEVI_INSTALLED=1' 'export PYTHONPATH=/opt/GalileVi/vendor' 'cd /opt/GalileVi || exit 1' 'exec python3 main.py "$@"' > "$WORK/stage/usr/bin/galilevi"
chmod 755 "$WORK/stage/usr/bin/galilevi"
cp "$SRC/galilevi.desktop" "$WORK/stage/usr/share/applications/galilevi.desktop"
cp "$SRC/galilevi_icon.png" "$WORK/stage/usr/share/icons/hicolor/256x256/apps/galilevi_icon.png"
cat > "$WORK/SPECS/galilevi.spec" << SPEC
Name: galilevi
Version: $VER
Release: $REL%{?dist}
Summary: LilyPond editor designed with particular attention to classical guitar
License: GPL-3.0-or-later
URL: https://github.com/oiram73/galilevi
BuildArch: noarch
Requires: python3
Requires: (python3dist(pyqt6) or python313-PyQt6 or python314-PyQt6)
Requires: (python3dist(pymupdf) or python313-PyMuPDF or python314-PyMuPDF)
Requires: (python3dist(pillow) or python313-Pillow or python314-Pillow)
Recommends: lilypond, fluidsynth, google-noto-color-emoji-fonts, dejavu-sans-fonts
%description
GalileVi is a free LilyPond editor with PDF point-and-click, MIDI playback,
bar-sequencer and fingering tools.
%install
mkdir -p %{buildroot}
cp -a $WORK/stage/. %{buildroot}/
%files
/opt/GalileVi
/usr/bin/galilevi
/usr/share/applications/galilevi.desktop
/usr/share/icons/hicolor/256x256/apps/galilevi_icon.png
%changelog
* Sun Dec 27 2026 Mario Moles - $VER-$REL
- GalileVi $FULL_VER
SPEC
rpmbuild --define "_topdir $WORK" -bb "$WORK/SPECS/galilevi.spec"
find "$WORK/RPMS" -name '*.rpm' -exec cp {} "$SRC/" \;
ls -lh "$SRC"/*.rpm
