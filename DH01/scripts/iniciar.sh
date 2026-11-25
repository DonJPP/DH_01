#!/usr/bin/env bash
# Levanta C-API (incluye la consola web) en http://127.0.0.1:8000
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] && set -a && . ./.env && set +a
export PYTHONPATH=src

echo "Consola:        http://127.0.0.1:8000/"
echo "API navegable:  http://127.0.0.1:8000/docs"
python3 -m uvicorn dh01.interfaces.http.app:app --host 127.0.0.1 --port 8000
