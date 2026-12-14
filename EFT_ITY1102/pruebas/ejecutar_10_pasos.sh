#!/usr/bin/env bash
# Ejecuta el proceso de testeo de 10 pasos (EFT ITY1102) y deja la evidencia en EFT_ITY1102/pruebas/resultados/<fecha>/.
#
#   bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh                      # pasos locales (sin AWS)
#   bash EFT_ITY1102/pruebas/ejecutar_10_pasos.sh http://IP LLAVE      # + funcionales, carga, escaneo y monitoreo en AWS
#
# Con la URL se leen GRAFANA_URL y GRAFANA_PASSWORD de EP3_ITY1102/infra/.salida/estado.env si existe.
# Los pasos 1 a 3 (objetivos, plan y entorno) están documentados en PLAN_10_PASOS.md; este script ejecuta del 4 al 10.
set -uo pipefail
cd "$(dirname "$0")/../.."
API=${1:-}; LLAVE=${2:-}
PY=${PYTHON:-.venv/bin/python}
FECHA=$(date +%Y-%m-%d_%H%M)
OUT=EFT_ITY1102/pruebas/resultados/$FECHA; mkdir -p "$OUT"
RESUMEN=$OUT/RESUMEN.md
export DATABASE_URL=${DATABASE_URL:-sqlite:///./dev_test.db} PYTHONPATH=.
FALLAS=0

linea() { printf '| %s | %s | %s | %s |\n' "$1" "$2" "$3" "$4" >> "$RESUMEN"; }
pytest_paso() {  # pytest_paso <n> <nombre> <archivo-xml> <rutas...>
  local n=$1 nombre=$2 xml=$3; shift 3
  echo "== Paso $n: $nombre"
  "$PY" -m pytest "$@" -q -p no:cacheprovider --junitxml="$OUT/$xml" > "$OUT/${xml%.xml}.txt" 2>&1; local rc=$?
  local res; res=$(tail -1 "$OUT/${xml%.xml}.txt" | sed 's/=//g; s/^ *//; s/ *$//')
  [ $rc = 0 ] && linea "$n" "$nombre" "✔ $res" "\`${xml%.xml}.txt\`, \`$xml\`" || { linea "$n" "$nombre" "✘ $res" "\`${xml%.xml}.txt\`"; FALLAS=$((FALLAS+1)); }
}

{
  echo "# Proceso de testeo en 10 pasos · $(date '+%Y-%m-%d %H:%M %Z')"
  echo
  echo "Commit \`$(git rev-parse --short HEAD 2>/dev/null || echo '?')\` · objetivo: ${API:-solo pruebas locales}"
  echo
  echo "| Paso | Qué se prueba | Resultado | Evidencia |"
  echo "|---|---|---|---|"
  echo "| 1 | Objetivos y criterios de aceptación | ✔ definidos | \`PLAN_10_PASOS.md\` §1 |"
  echo "| 2 | Plan, niveles y herramientas | ✔ definidos | \`PLAN_10_PASOS.md\` §2 |"
  echo "| 3 | Entorno y datos de prueba | ✔ SQLite aislada, pares reservados, sin red | \`PLAN_10_PASOS.md\` §3 |"
} > "$RESUMEN"

pytest_paso 4 "Pruebas unitarias (características, modelo, autenticación, métricas)" unitarias.xml \
  tests/modelo_ml/test_features_and_model.py tests/auth tests/test_prometheus_metrics.py
pytest_paso 5 "Pruebas de integración (API → cola → worker → modelo → BD; eventos SNS)" integracion.xml \
  tests/modelo_ml/test_api_messaging.py tests/test_eventos.py

echo "== Paso 6: funcionales de punta a punta"
if [ -n "$API" ]; then
  [ -f EP3_ITY1102/infra/.salida/estado.env ] && . EP3_ITY1102/infra/.salida/estado.env
  WEB_URL=${WEB:-${API%/}:3000}
  GRAFANA_URL=${GRAFANA:-} GRAFANA_PASSWORD=${GRAFANA_PASSWORD:-} bash EP3_ITY1102/infra/verificar_defensa.sh "$API" "$WEB_URL" > "$OUT/funcionales.txt" 2>&1 \
    && linea 6 "Funcionales E2E en AWS (API, modelo, frontend, Grafana)" "✔ $(grep -c '✔' "$OUT/funcionales.txt") verificaciones" "\`funcionales.txt\`" \
    || { linea 6 "Funcionales E2E en AWS" "✘ $(grep -c '✘' "$OUT/funcionales.txt") fallaron" "\`funcionales.txt\`"; FALLAS=$((FALLAS+1)); }
else
  linea 6 "Funcionales E2E" "omitido (sin URL); local: colección Postman \`EP3_ITY1102/api-pruebas\`" "—"
fi

echo "== Paso 7: validación del modelo"
"$PY" EFT_ITY1102/pruebas/evaluar_modelo.py --salida "$OUT/evaluacion-modelo.md" > /dev/null 2>&1 \
  && linea 7 "Validación del modelo (F1, precisión, línea base, latencia, robustez)" "✔ 5/5 criterios" "\`evaluacion-modelo.md\`" \
  || { linea 7 "Validación del modelo" "✘ algún criterio no se cumple" "\`evaluacion-modelo.md\`"; FALLAS=$((FALLAS+1)); }

echo "== Paso 8: rendimiento y escalabilidad"
if [ -n "$API" ] && [ -x .venv/bin/locust ]; then
  # una llave por usuario virtual (el límite de tasa es por llave): las 40 de estado.env o la indicada
  ML_API_KEYS=${API_KEYS:-$LLAVE} .venv/bin/locust -f EP3_ITY1102/pruebas/locustfile.py --headless -u "${USUARIOS:-50}" -r 5 -t "${SEGUNDOS:-60}s" --host "$API" \
    --csv "$OUT/carga" --html "$OUT/carga.html" --only-summary > "$OUT/carga.txt" 2>&1
  RES=$(python3 -c "import csv;r=[x for x in csv.DictReader(open('$OUT/carga_stats.csv')) if x['Name']=='Aggregated'][0];n=int(r['Request Count']);f=int(r['Failure Count']);print(('OK' if f<=0.01*n else 'FALLA'), f\"{n} solicitudes, {f} fallos, {float(r['Requests/s']):.0f} req/s, p50 {r['50%']} ms, p95 {r['95%']} ms\")")
  case $RES in
    OK*) linea 8 "Rendimiento con Locust (${USUARIOS:-50} usuarios, ${SEGUNDOS:-60} s; aceptación: ≤ 1 % de fallos)" "✔ ${RES#OK }" "\`carga.html\`, \`carga_stats.csv\`" ;;
    *)   linea 8 "Rendimiento con Locust (${USUARIOS:-50} usuarios, ${SEGUNDOS:-60} s)" "✘ ${RES#FALLA }" "\`carga.html\`"; FALLAS=$((FALLAS+1)) ;;
  esac
else
  linea 8 "Rendimiento" "omitido (sin URL o sin locust); mediciones previas en \`EP3_ITY1102/pruebas/resultados/\`" "—"
fi

pytest_paso 9 "Seguridad: pruebas de la API (auth, roles, 429, 422, SQLi, prompt injection, cabeceras)" seguridad.xml tests/seguridad
.venv/bin/bandit -r app ml -q > "$OUT/bandit.txt" 2>&1; .venv/bin/bandit -r app ml --severity-level high -q > /dev/null 2>&1 \
  && linea 9 "Seguridad: análisis estático (bandit)" "✔ 0 altas; $(grep -c '>> Issue' "$OUT/bandit.txt") bajas/medias revisadas" "\`bandit.txt\`" \
  || { linea 9 "Seguridad: análisis estático (bandit)" "✘ hallazgos altos" "\`bandit.txt\`"; FALLAS=$((FALLAS+1)); }
.venv/bin/pip-audit --skip-editable > "$OUT/pip-audit.txt" 2>&1 \
  && linea 9 "Seguridad: dependencias (pip-audit)" "✔ sin vulnerabilidades conocidas" "\`pip-audit.txt\`" \
  || { linea 9 "Seguridad: dependencias (pip-audit)" "✘ $(grep -c PYSEC\\\|GHSA\\\|CVE "$OUT/pip-audit.txt") vulnerabilidades" "\`pip-audit.txt\`"; FALLAS=$((FALLAS+1)); }
if [ -n "$API" ]; then
  "$PY" EFT_ITY1102/pruebas/seguridad/escaneo_dinamico.py "$API" ${LLAVE:+--llave "$LLAVE"} --salida "$OUT/escaneo-dinamico.md" > /dev/null 2>&1 \
    && linea 9 "Seguridad: escaneo dinámico de la API desplegada" "✔ $(sed -n 3p "$OUT/escaneo-dinamico.md" | sed 's/.*· //')" "\`escaneo-dinamico.md\`" \
    || { linea 9 "Seguridad: escaneo dinámico" "✘ hallazgos altos" "\`escaneo-dinamico.md\`"; FALLAS=$((FALLAS+1)); }
fi

pytest_paso 10 "Regresión completa (suite entera, igual que el CI)" regresion.xml tests
if [ -n "$API" ] && grep -q 'Prometheus lee' "$OUT/funcionales.txt" 2>/dev/null; then
  linea 10 "Monitoreo en producción (Prometheus + Grafana + alertas)" "✔ $(grep 'Prometheus lee' "$OUT/funcionales.txt" | sed 's/.*✔[^ ]* //')" "Grafana :3001"
fi

{ echo; [ $FALLAS = 0 ] && echo "**Resultado: todos los pasos ejecutados pasan.**" || echo "**Resultado: $FALLAS paso(s) con fallas.**"; } >> "$RESUMEN"
cat "$RESUMEN"
exit $([ $FALLAS = 0 ] && echo 0 || echo 1)
