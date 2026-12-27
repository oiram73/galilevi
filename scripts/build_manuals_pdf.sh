#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

OPTS=(
    --pdf-engine=xelatex
    -V geometry:margin=2cm
    -V fontsize=11pt
    -V mainfont="DejaVu Sans"
    -V monofont="DejaVu Sans Mono"
)

echo "Generazione MANUALE.pdf (IT)..."
pandoc MANUALE.md -o MANUALE.pdf -V lang=it "${OPTS[@]}"

echo "Generazione MANUAL.pdf (EN)..."
pandoc MANUAL.md -o MANUAL.pdf -V lang=en "${OPTS[@]}"

ls -la MANUALE.pdf MANUAL.pdf
