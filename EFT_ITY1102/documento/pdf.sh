#!/usr/bin/env bash
# Imprime el informe arc42 de la EFT (HTML → PDF con Chrome/Chromium headless) y muestra cuántas páginas tiene.
#   bash EFT_ITY1102/documento/pdf.sh
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
CHROME=$(command -v chromium || command -v chromium-browser || command -v google-chrome)
SALIDA="$DIR/EFT_Equipo1_Estefania_Tapia_Espinoza.pdf"
"$CHROME" --headless=new --no-sandbox --no-pdf-header-footer --print-to-pdf="$SALIDA" "file://$DIR/EFT_ITY1102.html" 2>/dev/null
echo "$(basename "$SALIDA"): $(pdfinfo "$SALIDA" | awk '/^Pages/ {print $2}') páginas"
