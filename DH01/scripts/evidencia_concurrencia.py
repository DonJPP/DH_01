"""Genera la evidencia de T-CON-01 / QS-03 con peticiones realmente paralelas.

La prueba automatizada del mismo escenario es secuencial y por eso demuestra
el bloqueo optimista, pero no una carrera. Aqui se lanzan dos sesiones de coordinacion
desde hilos distintos, sincronizados con una barrera, repitiendo el escenario
varias veces.

Uso:  PYTHONPATH=src python3 scripts/evidencia_concurrencia.py
"""

from __future__ import annotations

import base64
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

DIRECTORIO = Path(os.environ.get("DH01_EVIDENCE_DIR", RAIZ / "evidence"))
RUTA_DB = DIRECTORIO / "demo-concurrencia.db"
REPETICIONES = 10


def preparar_caso(estudiante, coordinador) -> tuple[str, int]:
    r = estudiante.post(
        "/api/v1/cases",
        json={
            "title": "Solicitud para prueba de concurrencia",
            "description": "Caso usado para disputar la asignacion entre coordinadores.",
        },
    )
    caso, v = r.json()["case_id"], r.json()["row_version"]
    v = estudiante.post(
        f"/api/v1/cases/{caso}/submissions",
        headers={"If-Match": str(v)},
    ).json()["row_version"]
    v = coordinador.post(
        f"/api/v1/cases/{caso}/triage",
        headers={"If-Match": str(v)},
        json={"topic_id": "T-CURSOS"},
    ).json()["row_version"]
    return caso, v


def main() -> None:
    DIRECTORIO.mkdir(parents=True, exist_ok=True)
    for sufijo in ("", "-wal", "-shm"):
        archivo = Path(str(RUTA_DB) + sufijo)
        if archivo.exists():
            archivo.unlink()

    os.environ["DH01_NOTE_KEY"] = base64.b64encode(os.urandom(32)).decode()

    from sesiones_demo import cliente_autenticado
    from sqlalchemy import func, select

    from dh01.infrastructure.db import models as m
    from dh01.interfaces.http.app import create_app

    app = create_app(f"sqlite:///{RUTA_DB}", seed=True)
    estudiante = cliente_autenticado(app, "est.lrojas")
    coordinadores = {
        etiqueta: cliente_autenticado(app, "coa.dsalas") for etiqueta in ("A", "B")
    }
    contenedor = app.state.container

    lineas: list[str] = []

    def linea(texto: str = "") -> None:
        lineas.append(texto)
        print(texto)

    linea("DH-01 - Evidencia de asignacion concurrente (T-CON-01 / QS-03)")
    linea(f"Fecha (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    linea(f"Repeticiones: {REPETICIONES}")
    linea(
        "Escenario: dos sesiones de coordinacion leen la misma version del caso y "
        "asignan a asesores distintos al mismo tiempo."
    )
    linea("=" * 74)
    linea()
    linea(f"{'#':>3}  {'coordinador A':<16} {'coordinador B':<16} {'activas':>8}  veredicto")
    linea("-" * 74)

    resumen = {"una_gana": 0, "anomalias": 0}

    for intento in range(1, REPETICIONES + 1):
        caso, version = preparar_caso(estudiante, coordinadores["A"])
        barrera = threading.Barrier(2)
        salidas: dict[str, int] = {}

        def asignar(etiqueta: str, asesor: str) -> None:
            barrera.wait()
            respuesta = coordinadores[etiqueta].post(
                f"/api/v1/cases/{caso}/assignments",
                headers={"If-Match": str(version)},
                json={"advisor_id": asesor},
            )
            salidas[etiqueta] = respuesta.status_code

        hilos = [
            threading.Thread(target=asignar, args=("A", "U-ASE-001")),
            threading.Thread(target=asignar, args=("B", "U-ASE-002")),
        ]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        with contenedor.uow() as uow:
            activas = uow.session.scalar(
                select(func.count())
                .select_from(m.CaseAssignmentRow)
                .where(
                    m.CaseAssignmentRow.case_id == caso,
                    m.CaseAssignmentRow.ended_at.is_(None),
                )
            )

        exitos = sum(1 for c in salidas.values() for _ in [0] if c == 200)
        correcto = exitos == 1 and activas == 1
        if correcto:
            resumen["una_gana"] += 1
        else:
            resumen["anomalias"] += 1

        linea(
            f"{intento:>3}  HTTP {salidas.get('A', 0):<11} HTTP {salidas.get('B', 0):<11}"
            f" {activas:>8}  {'correcto' if correcto else 'ANOMALIA'}"
        )

    linea("-" * 74)
    linea()
    linea(f"Repeticiones con exactamente una asignacion ganadora: {resumen['una_gana']}/{REPETICIONES}")
    linea(f"Anomalias (dos exitos o dos asignaciones activas):    {resumen['anomalias']}")
    linea()
    linea("Mecanismos que producen este resultado:")
    linea("  1. Bloqueo optimista: el UPDATE del caso lleva row_version en el")
    linea("     WHERE, de modo que el perdedor afecta cero filas y recibe 412.")
    linea("  2. Indice unico parcial ux_case_assignment_active sobre")
    linea("     case_assignment(case_id) donde ended_at IS NULL, que impide una")
    linea("     segunda asignacion activa aunque la aplicacion fallara.")
    linea()
    linea(
        "Limitacion declarada: SQLite serializa las escrituras, por lo que "
        "este ejercicio no reproduce la concurrencia real de PostgreSQL. "
        "Ver docs/divergencias.md, entrada D-02."
    )

    destino = DIRECTORIO / "T-CON-01-asignacion-concurrente.txt"
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"\nGuardado en {destino}")


if __name__ == "__main__":
    main()
