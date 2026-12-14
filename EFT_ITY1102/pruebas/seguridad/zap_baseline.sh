#!/usr/bin/env bash
# Escaneo pasivo con OWASP ZAP (baseline) contra la API o el frontend desplegados. Requiere Docker.
#
#   bash EFT_ITY1102/pruebas/seguridad/zap_baseline.sh http://IP            # API (Swagger, /health, dashboard)
#   bash EFT_ITY1102/pruebas/seguridad/zap_baseline.sh http://IP:3000 web   # frontend
#
# El modo baseline solo navega y observa (no ataca): es seguro contra el despliegue de la demo. El informe HTML y el
# resumen quedan en resultados/zap-<nombre>.html y .md. Las reglas WARN/FAIL se revisan en el informe de testing.
set -euo pipefail
cd "$(dirname "$0")"
URL=${1:?Uso: zap_baseline.sh <URL> [nombre]}; NOMBRE=${2:-api}
mkdir -p resultados && chmod 777 resultados
docker run --rm -v "$PWD/resultados:/zap/wrk:rw" -t zaproxy/zap-stable zap-baseline.py \
  -t "$URL" -r "zap-$NOMBRE.html" -w "zap-$NOMBRE.md" -I || true   # -I: no falla por advertencias; se revisan en el informe
echo "Informe: EFT_ITY1102/pruebas/seguridad/resultados/zap-$NOMBRE.html"
