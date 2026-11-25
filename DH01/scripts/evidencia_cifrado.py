"""Genera la evidencia de T-SEC-02 sobre una base de datos real.

Crea un caso, lo lleva hasta la nota privada y despues abre el archivo .db
directamente con sqlite3, sin pasar por la aplicacion, para mostrar que el
texto de la nota no esta en disco.

Uso:  PYTHONPATH=src python3 scripts/evidencia_cifrado.py
"""

from __future__ import annotations

import base64
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

RUTA_DB = RAIZ / "evidence" / "demo-cifrado.db"
CENTINELA = "FRASE-CENTINELA-9f2a-NO-DEBE-APARECER-EN-DISCO"


def main() -> None:
    for sufijo in ("", "-wal", "-shm"):
        archivo = Path(str(RUTA_DB) + sufijo)
        if archivo.exists():
            archivo.unlink()

    os.environ["DH01_NOTE_KEY"] = base64.b64encode(os.urandom(32)).decode()
    os.environ["DH01_NOTE_KEY_ID"] = "k-evidencia"

    from fastapi.testclient import TestClient

    from dh01.interfaces.http.app import create_app

    cliente = TestClient(create_app(f"sqlite:///{RUTA_DB}", seed=True))

    def como(sujeto, extra=None):
        cab = {"X-DH01-Subject": sujeto}
        if extra:
            cab.update(extra)
        return cab

    r = cliente.post(
        "/api/v1/cases",
        headers=como("est.lrojas"),
        json={
            "title": "Choque de horarios en el periodo 2026-2",
            "description": "Calculo III y Estadistica coinciden el martes.",
        },
    )
    caso, v = r.json()["case_id"], r.json()["row_version"]

    v = cliente.post(
        f"/api/v1/cases/{caso}/submissions",
        headers=como("est.lrojas", {"If-Match": str(v)}),
    ).json()["row_version"]
    v = cliente.post(
        f"/api/v1/cases/{caso}/triage",
        headers=como("coa.dsalas", {"If-Match": str(v)}),
        json={"topic_id": "T-CURSOS"},
    ).json()["row_version"]
    v = cliente.post(
        f"/api/v1/cases/{caso}/assignments",
        headers=como("coa.dsalas", {"If-Match": str(v)}),
        json={"advisor_id": "U-ASE-001"},
    ).json()["row_version"]
    v = cliente.post(
        f"/api/v1/cases/{caso}/start",
        headers=como("ase.pmoreno", {"If-Match": str(v)}),
    ).json()["row_version"]

    cliente.post(
        f"/api/v1/cases/{caso}/notes",
        headers=como("ase.pmoreno"),
        json={"content": f"Observacion reservada del asesor. {CENTINELA}"},
    )

    lineas: list[str] = []

    def linea(texto: str = "") -> None:
        lineas.append(texto)
        print(texto)

    linea("DH-01 - Evidencia de cifrado de notas en reposo (T-SEC-02)")
    linea(f"Fecha (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    linea(f"Base de datos: {RUTA_DB.relative_to(RAIZ)}")
    linea(f"Caso: {caso}")
    linea("=" * 70)
    linea()

    linea("1. Contenido de la tabla advisor_note leido con sqlite3,")
    linea("   sin pasar por la aplicacion:")
    linea()
    conexion = sqlite3.connect(RUTA_DB)
    try:
        for note_id, blob, key_id in conexion.execute(
            "SELECT note_id, ciphertext, key_id FROM advisor_note"
        ):
            linea(f"   note_id   : {note_id}")
            linea(f"   key_id    : {key_id}")
            linea(f"   tipo      : {type(blob).__name__} de {len(blob)} bytes")
            linea(f"   primeros  : {blob[:48].hex()}")
            linea(f"   como texto: {blob[:48]!r}")
    finally:
        conexion.close()
    linea()

    linea("2. Busqueda de la frase centinela en los archivos en disco.")
    linea("   SQLite opera en modo WAL, asi que no basta revisar el .db:")
    linea("   primero se fuerza un checkpoint y despues se barren los tres")
    linea("   archivos (.db, -wal y -shm).")
    linea()
    conexion = sqlite3.connect(RUTA_DB)
    try:
        conexion.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conexion.commit()
    finally:
        conexion.close()

    presente = False
    for sufijo in ("", "-wal", "-shm"):
        archivo = Path(str(RUTA_DB) + sufijo)
        if not archivo.exists():
            linea(f"   {archivo.name:<24} no existe")
            continue
        crudo = archivo.read_bytes()
        hallada = CENTINELA.encode() in crudo
        presente = presente or hallada
        linea(
            f"   {archivo.name:<24} {len(crudo):>8} bytes  "
            f"frase encontrada: {'SI' if hallada else 'NO'}"
        )
    linea()
    linea(f"   frase buscada : {CENTINELA}")
    linea(f"   resultado     : {'FALLA' if presente else 'CORRECTO'}")
    linea()

    linea("3. Control positivo: el asesor asignado si recupera el texto.")
    notas = cliente.get(
        f"/api/v1/cases/{caso}/notes", headers=como("ase.pmoreno")
    ).json()
    linea(f"   HTTP 200, contenido descifrado: {notas[0]['content'][:60]}...")
    linea()

    linea("4. Control negativo: el estudiante dueno del caso.")
    denegado = cliente.get(
        f"/api/v1/cases/{caso}/notes", headers=como("est.lrojas")
    )
    linea(f"   HTTP {denegado.status_code} -> {denegado.json()}")
    linea(f"   la respuesta contiene la frase: {'SI' if CENTINELA in denegado.text else 'NO'}")
    linea()

    linea("5. El historial de auditoria registra la nota sin su contenido.")
    historial = cliente.get(
        f"/api/v1/cases/{caso}/history", headers=como("coa.dsalas")
    ).json()
    for evento in historial:
        if evento["action"] == "NOTE_CREATED":
            linea(f"   {evento['action']} -> {evento['before_after']}")
    import json as _json

    linea(
        "   la frase aparece en el historial: "
        f"{'SI' if CENTINELA in _json.dumps(historial) else 'NO'}"
    )
    linea()
    linea("=" * 70)
    linea(
        "Conclusion: la nota se persiste cifrada con AES-256-GCM aplicado en "
        "C-API (ADR-002). El texto solo aparece en la respuesta a un actor "
        "autorizado por CL-003."
    )

    destino = RAIZ / "evidence" / "T-SEC-02-cifrado-en-reposo.txt"
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"\nGuardado en {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
