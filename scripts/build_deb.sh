#!/bin/bash
# Build .deb per Debian/Ubuntu/Linux Mint da sorgenti GalileVi
set -e

SRC="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${SRC}/build_deb"
PKG_NAME="galilevi"
MAINTAINER="Mario Moles"
DESCRIPTION_SHORT="Editor LilyPond avanzato con visualizzatore PDF e MIDI"

# 1) Verifica VERSION e dpkg-deb
if [ ! -f "${SRC}/VERSION" ]; then
    echo "[!] VERSION non trovato in ${SRC}"
    exit 1
fi
FULL_VER=$(cat "${SRC}/VERSION" | tr -d '[:space:]')
# Debian: il trattino separa versione upstream da revisione Debian
# "1.0.5-22" -> "1.0.5-22" (va bene cosi', e' gia' nel formato)
DEB_VER="${FULL_VER}"
echo "[i] VERSION = ${FULL_VER}  ->  deb = ${DEB_VER}"

if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "[!] dpkg-deb non installato. Su Arch/Manjaro:"
    echo "    sudo pacman -S dpkg"
    exit 1
fi

# 2) Pulisci e crea struttura
rm -rf "${OUT}"
mkdir -p "${OUT}/${PKG_NAME}/DEBIAN"
mkdir -p "${OUT}/${PKG_NAME}/opt/GalileVi"
mkdir -p "${OUT}/${PKG_NAME}/usr/bin"
mkdir -p "${OUT}/${PKG_NAME}/usr/share/applications"
mkdir -p "${OUT}/${PKG_NAME}/usr/share/icons/hicolor/256x256/apps"

# 3) Copia i file dell'app
echo "[i] Copio file in /opt/GalileVi/"
for item in main.py requirements.txt gui.ly README.md MANUALE.md MANUAL.md LICENSE VERSION splash.jpg galilevi_icon.png galilevi.desktop lilyeditor/ scripts/; do
    if [ -e "${SRC}/${item}" ]; then
        cp -r "${SRC}/${item}" "${OUT}/${PKG_NAME}/opt/GalileVi/"
    fi
done
# Rimuovi backup e cache
find "${OUT}/${PKG_NAME}/opt/GalileVi" -name "*.bak*" -delete
find "${OUT}/${PKG_NAME}/opt/GalileVi" -name "*.before*" -delete
find "${OUT}/${PKG_NAME}/opt/GalileVi" -name "*.bak_*" -delete
find "${OUT}/${PKG_NAME}/opt/GalileVi" -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
find "${OUT}/${PKG_NAME}/opt/GalileVi" -name "*.pyc" -delete
# Dentro lilyeditor/ tieni SOLO i .py (elimina ogni backup custom)
find "${OUT}/${PKG_NAME}/opt/GalileVi/lilyeditor" -type f ! -name "*.py" -delete

# Forza VERSION completa in /opt
echo "${DEB_VER}" > "${OUT}/${PKG_NAME}/opt/GalileVi/VERSION"

# 4) Calcola dimensione installata (in KB)
INSTALLED_KB=$(du -sk "${OUT}/${PKG_NAME}" | awk '{print $1}')

# 5) DEBIAN/control
cat > "${OUT}/${PKG_NAME}/DEBIAN/control" << EOF
Package: ${PKG_NAME}
Version: ${DEB_VER}
Section: sound
Priority: optional
Architecture: all
Installed-Size: ${INSTALLED_KB}
Depends: python3, python3-pyqt6, python3-fitz | python3-pymupdf, python3-mido, python3-pil, fonts-noto-color-emoji, fonts-dejavu-core
Recommends: lilypond, fluidsynth, python3-rtmidi
Suggests: timidity
Maintainer: ${MAINTAINER}
Homepage: https://github.com/oiram73/galilevi
Description: ${DESCRIPTION_SHORT}
 GalileVi e' un editor musicale avanzato per LilyPond, progettato per
 la chitarra classica. Include:
  - Editor con syntax highlighting e numeri di riga
  - Wizard multi-parte (stile Frescobaldi)
  - Visualizzatore PDF con Point&Click
  - Riproduttore MIDI integrato
  - Inserimento veloce di diteggiature/corde/barre
  - Sposta nota a voce X con posizionamento metrico
EOF

# 6) Launcher /usr/bin/galilevi
cat > "${OUT}/${PKG_NAME}/usr/bin/galilevi" << 'EOF'
#!/bin/bash
export GALILEVI_INSTALLED=1
cd /opt/GalileVi || exit 1
exec python3 main.py "$@"
EOF
chmod 755 "${OUT}/${PKG_NAME}/usr/bin/galilevi"

# 7) Desktop entry
cat > "${OUT}/${PKG_NAME}/usr/share/applications/galilevi.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=GalileVi
GenericName=LilyPond Editor
Comment=Editor musicale avanzato per LilyPond
Exec=galilevi %F
Icon=galilevi_icon
Terminal=false
Categories=AudioVideo;Audio;Music;Editor;
MimeType=text/x-lilypond;
StartupNotify=true
EOF

# 8) Icona
if [ -f "${SRC}/galilevi_icon.png" ]; then
    cp "${SRC}/galilevi_icon.png" \
       "${OUT}/${PKG_NAME}/usr/share/icons/hicolor/256x256/apps/galilevi_icon.png"
fi

# 9) postinst: aggiorna cache icone/desktop
cat > "${OUT}/${PKG_NAME}/DEBIAN/postinst" << 'EOF'
#!/bin/bash
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
echo ""
echo "GalileVi installato. Avvialo con: galilevi"
echo "Se mancano dipendenze Python, esegui:"
echo "  sudo apt install python3-pyqt6 python3-fitz python3-mido"
echo ""
exit 0
EOF
chmod 755 "${OUT}/${PKG_NAME}/DEBIAN/postinst"

# 10) postrm: rimuovi cache residui
cat > "${OUT}/${PKG_NAME}/DEBIAN/postrm" << 'EOF'
#!/bin/bash
set -e
if [ "$1" = "purge" ]; then
    rm -rf /opt/GalileVi/__pycache__ 2>/dev/null || true
fi
exit 0
EOF
chmod 755 "${OUT}/${PKG_NAME}/DEBIAN/postrm"

# 11) Build .deb
DEB_FILE="${SRC}/galilevi_${DEB_VER}_all.deb"
rm -f "${DEB_FILE}"
dpkg-deb --build --root-owner-group \
    "${OUT}/${PKG_NAME}" \
    "${DEB_FILE}"

echo ""
echo "==================================================="
echo "  Pacchetto: ${DEB_FILE}"
echo "  Dimensione: $(du -h "${DEB_FILE}" | awk '{print $1}')"
echo "==================================================="
echo ""
echo "Installazione su Debian/Mint/Ubuntu:"
echo "  sudo apt install ${DEB_FILE}"
echo "  # oppure:"
echo "  sudo dpkg -i ${DEB_FILE}"
echo "  sudo apt-get install -f   # per risolvere le dipendenze"
echo ""

# Riepilogo contenuto
echo "Contenuto:"
dpkg-deb -c "${DEB_FILE}" | awk '{print $NF}' | head -25
