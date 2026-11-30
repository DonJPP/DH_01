#!/usr/bin/env bash
# Ejecuta la suite completa y guarda la salida fechada en evidence/.
set -euo pipefail
cd "$(dirname "$0")/.."

export PYTHONPATH=src
MARCA=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
DIRECTORIO="${DH01_EVIDENCE_DIR:-evidence}"
mkdir -p "$DIRECTORIO"
SALIDA="$DIRECTORIO/resultado-pruebas.txt"

{
  echo "DH-01 - Ejecucion de la suite de pruebas"
  echo "Fecha (UTC): $MARCA"
  echo "Python:      $(python3 --version 2>&1)"
  echo "Comando:     python3 -m pytest tests -v"
  echo "Equipo:      Donald Pimienta Perez, Orlando Palma Merino, Julian Porto Rangel"
  echo "------------------------------------------------------------------"
} > "$SALIDA"

ESTADO=0
python3 -m pytest tests -v --tb=short >> "$SALIDA" 2>&1 || ESTADO=$?
echo "Resultado guardado en $SALIDA"
tail -3 "$SALIDA"
exit "$ESTADO"
