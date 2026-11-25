#!/usr/bin/env bash
# Levanta C-WORKER: entrega del outbox y refresco del cache del SIS.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] && set -a && . ./.env && set +a
export PYTHONPATH=src

python3 -m dh01.worker.main "${@:---interval 10}"
