#!/usr/bin/env bash
# Prepara el entorno de la demostracion: dependencias y llave de cifrado.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m pip install --quiet -r requirements.txt

if [ ! -f .env ]; then
  LLAVE=$(python3 -c "import base64, os; print(base64.b64encode(os.urandom(32)).decode())")
  cat > .env <<ENV
# Llave de cifrado de notas (AES-256-GCM). Generada localmente para la demo.
# En un entorno real la inyecta el operador como secreto, nunca se versiona.
DH01_NOTE_KEY=$LLAVE
DH01_NOTE_KEY_ID=k1
DH01_DB_PATH=dh01.db
ENV
  echo "Archivo .env creado con una llave nueva."
else
  echo "Archivo .env ya existe; se conserva."
fi

echo "Entorno listo. Ejecute scripts/iniciar.sh"
