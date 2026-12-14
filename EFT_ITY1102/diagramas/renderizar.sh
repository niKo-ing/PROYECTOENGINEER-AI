#!/usr/bin/env bash
# Renderiza los .puml a png/ y svg/. Usa plantuml.jar si existe (PLANTUML_JAR) o la imagen oficial de Docker.
set -euo pipefail
cd "$(dirname "$0")"
for formato in png svg; do
  if [[ -n "${PLANTUML_JAR:-}" ]]; then
    java -jar "$PLANTUML_JAR" "-t$formato" -o "$formato" ./*.puml
  else
    docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/data" -w /data plantuml/plantuml:1.2025.4 "-t$formato" -o "$formato" '*.puml'
  fi
done
ls -1 png
