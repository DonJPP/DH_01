"""Transcripcion del vertical slice completo, peticion por peticion.

Sirve como guion de la demostracion y como evidencia de T-FUN-01, T-ASG-01,
T-LIFE-01 y T-SEC-01: cada paso muestra el actor, el metodo, la ruta, el
codigo de respuesta y lo esencial del cuerpo.

Uso:  PYTHONPATH=src python3 scripts/evidencia_flujo.py
"""

from __future__ import annotations

import base64
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

DIRECTORIO = Path(os.environ.get("DH01_EVIDENCE_DIR", RAIZ / "evidence"))
RUTA_DB = DIRECTORIO / "demo-flujo.db"

NOMBRES = {
    "est.lrojas": "Laura Rojas (estudiante)",
    "est.jmendez": "Julian Mendez (otro estudiante)",
    "ase.pmoreno": "Patricia Moreno (asesora asignada)",
    "ase.rcastro": "Ricardo Castro (asesor sin relacion)",
    "cop.mherrera": "Marcela Herrera (coord. de programa)",
    "coa.dsalas": "Diego Salas (coord. de asesoria)",
    "ti.soporte": "Mesa de Servicios TI",
}

lineas: list[str] = []


def linea(texto: str = "") -> None:
    lineas.append(texto)
    print(texto)


def titulo(texto: str) -> None:
    linea()
    linea(texto)
    linea("-" * len(texto))


def main() -> None:
    DIRECTORIO.mkdir(parents=True, exist_ok=True)
    for sufijo in ("", "-wal", "-shm"):
        archivo = Path(str(RUTA_DB) + sufijo)
        if archivo.exists():
            archivo.unlink()

    os.environ["DH01_NOTE_KEY"] = base64.b64encode(os.urandom(32)).decode()
    os.environ["DH01_NOTE_KEY_ID"] = "k1"

    from sesiones_demo import cliente_autenticado

    from dh01.interfaces.http.app import create_app
    from dh01.worker.outbox_dispatcher import dispatch_pending

    app = create_app(f"sqlite:///{RUTA_DB}", seed=True)
    clientes = {sujeto: cliente_autenticado(app, sujeto) for sujeto in NOMBRES}
    contenedor = app.state.container
    estado = {"version": None}

    def llamar(sujeto, metodo, ruta, *, version=None, cuerpo=None, nota=""):
        cab = {}
        if version is not None:
            cab["If-Match"] = str(version)
        r = clientes[sujeto].request(metodo, ruta, headers=cab, json=cuerpo)

        linea(f"  {NOMBRES.get(sujeto, sujeto)}")
        etiqueta = f"  {metodo} {ruta}"
        if version is not None:
            etiqueta += f"   [If-Match: {version}]"
        linea(etiqueta)
        try:
            datos = r.json()
        except Exception:
            datos = r.text
        resumen = json.dumps(datos, ensure_ascii=False)
        if len(resumen) > 220:
            resumen = resumen[:217] + "..."
        linea(f"  -> HTTP {r.status_code}  {resumen}")
        if nota:
            linea(f"     {nota}")
        linea()

        if isinstance(datos, dict) and "row_version" in datos:
            estado["version"] = datos["row_version"]
        return datos

    linea("DH-01 - Transcripcion del vertical slice")
    linea(f"Fecha (UTC): {datetime.now(timezone.utc).isoformat(timespec='seconds')}")
    linea("Equipo: Donald Pimienta Perez, Orlando Palma Merino, Julian Porto Rangel")
    linea("=" * 78)

    titulo("1. El estudiante crea la solicitud y la envia (US-001)")
    creado = llamar(
        "est.lrojas",
        "POST",
        "/api/v1/cases",
        cuerpo={
            "title": "Choque de horarios en el periodo 2026-2",
            "description": (
                "Calculo III y Estadistica coinciden el martes. Quiero saber "
                "que alternativas tengo sin atrasar mi plan de estudios."
            ),
        },
        nota="El dueno del caso sale de la sesion, no del cuerpo (RN-10).",
    )
    caso = creado["case_id"]
    llamar("est.lrojas", "POST", f"/api/v1/cases/{caso}/submissions",
           version=estado["version"], nota="DRAFT -> SUBMITTED.")

    titulo("2. La coordinacion clasifica y consulta la politica de ruteo (US-005, US-006)")
    llamar("coa.dsalas", "POST", f"/api/v1/cases/{caso}/triage",
           version=estado["version"], cuerpo={"topic_id": "T-CURSOS"},
           nota="SUBMITTED -> TRIAGE.")
    version_triage = estado["version"]
    llamar("coa.dsalas", "GET", f"/api/v1/cases/{caso}/routing-suggestion",
           nota="La sugerencia proviene de la politica versionada (ADR-004).")

    titulo("3. No se asigna a un asesor marcado como no disponible (US-007, RN-03)")
    llamar("coa.dsalas", "POST", f"/api/v1/cases/{caso}/assignments",
           version=version_triage, cuerpo={"advisor_id": "U-ASE-003"},
           nota="Nelson Gomez esta ausente: 409 ADVISOR_UNAVAILABLE y el caso no cambia.")
    estado["version"] = version_triage

    titulo("4. Asignacion valida y conflicto de version (QS-03)")
    llamar("coa.dsalas", "POST", f"/api/v1/cases/{caso}/assignments",
           version=version_triage, cuerpo={"advisor_id": "U-ASE-001"},
           nota="TRIAGE -> ASSIGNED. Se abre la unica asignacion activa.")
    version_asignado = estado["version"]
    llamar("coa.dsalas", "POST", f"/api/v1/cases/{caso}/assignments",
           version=version_triage, cuerpo={"advisor_id": "U-ASE-002"},
           nota="Segundo coordinador con la version anterior: 412 VERSION_CONFLICT.")
    estado["version"] = version_asignado

    titulo("5. El asesor inicia la atencion y documenta (US-009, US-010)")
    llamar("ase.pmoreno", "POST", f"/api/v1/cases/{caso}/start",
           version=version_asignado, nota="ASSIGNED -> IN_PROGRESS.")
    version_curso = estado["version"]
    llamar("ase.pmoreno", "POST", f"/api/v1/cases/{caso}/notes",
           cuerpo={"content": "El estudiante muestra sobrecarga. Revisar prerrequisitos."},
           nota="La nota se cifra en C-API antes de persistir (ADR-002).")
    llamar("ase.pmoreno", "POST", f"/api/v1/cases/{caso}/recommendations",
           cuerpo={"content": "Inscriba Calculo III en la tarde y aplace Estadistica."},
           nota="Entidad distinta de la nota, visible para el estudiante.")
    estado["version"] = version_curso

    titulo("6. Matriz de acceso a la nota privada (CL-003, QS-01, T-SEC-01)")
    for sujeto, esperado in [
        ("est.lrojas", "denegado: es el dueno del caso, pero la nota no le corresponde"),
        ("est.jmendez", "denegado: otro estudiante"),
        ("ase.rcastro", "denegado: asesor sin relacion con el caso"),
        ("cop.mherrera", "denegado: coordinador de programa"),
        ("ti.soporte", "denegado: Servicios de TI"),
        ("ase.pmoreno", "permitido: asesora asignada"),
        ("coa.dsalas", "permitido: coordinador de asesoria"),
    ]:
        llamar(sujeto, "GET", f"/api/v1/cases/{caso}/notes", nota=esperado)

    titulo("7. Lo que ve el estudiante (US-004, US-010)")
    vista = llamar("est.lrojas", "GET", f"/api/v1/cases/{caso}",
                   nota="Estado, asesor y recomendaciones. Sin campo de notas.")
    linea(f"  Claves de la respuesta: {sorted(vista.keys())}")
    linea(f"  Contiene la palabra 'sobrecarga': "
          f"{'SI' if 'sobrecarga' in json.dumps(vista) else 'NO'}")
    linea()

    titulo("8. Resolucion con categoria y cierre (US-012, RN-11)")
    llamar("ase.pmoreno", "POST", f"/api/v1/cases/{caso}/resolutions",
           version=version_curso, cuerpo={"resolution_category": "CATEGORIA_QUE_NO_EXISTE"},
           nota="422: la categoria debe pertenecer al catalogo.")
    estado["version"] = version_curso
    llamar("ase.pmoreno", "POST", f"/api/v1/cases/{caso}/resolutions",
           version=version_curso, cuerpo={"resolution_category": "ORIENTACION_ENTREGADA"},
           nota="IN_PROGRESS -> RESOLVED.")
    llamar("coa.dsalas", "POST", f"/api/v1/cases/{caso}/closures",
           version=estado["version"], nota="RESOLVED -> CLOSED.")

    titulo("9. Historial de auditoria (US-017, QS-06)")
    historial = llamar("coa.dsalas", "GET", f"/api/v1/cases/{caso}/history",
                       nota="Un evento por mutacion aceptada, en orden.")
    for evento in historial:
        linea(f"    {evento['occurred_at'][:19]}  {evento['action']:<26} "
              f"{evento['actor_role']:<22} {json.dumps(evento['before_after'], ensure_ascii=False)}")
    linea()
    linea(f"  El historial contiene texto de la nota: "
          f"{'SI' if 'sobrecarga' in json.dumps(historial) else 'NO'}")
    linea()
    llamar("est.lrojas", "GET", f"/api/v1/cases/{caso}/history",
           nota="El estudiante no consulta el historial.")

    titulo("10. Bandeja interna y entrega de correo por el worker (ADR-005)")
    llamar("ase.pmoreno", "GET", "/api/v1/notifications",
           nota="Aviso interno escrito en la misma transaccion de la asignacion.")
    llamar("est.lrojas", "GET", "/api/v1/notifications",
           nota="Avisos del estudiante: recomendacion publicada y caso resuelto.")

    linea("  Worker: entrega de los eventos acumulados en el outbox")
    reporte = dispatch_pending(contenedor)
    linea(f"  -> reclamadas={reporte.claimed} enviadas={reporte.delivered} "
          f"reintento={reporte.retried} retenidas={reporte.exhausted}")
    for enviado in contenedor.mail_gateway.sent:
        linea(f"     X-MAIL <- {enviado.event_type} para {enviado.destination}")
    linea()

    titulo("11. Reportes operativos (US-015, US-016)")
    llamar("coa.dsalas", "GET", "/api/v1/reports/workload")
    llamar("coa.dsalas", "GET", "/api/v1/reports/demand")
    llamar("est.lrojas", "GET", "/api/v1/reports/workload",
           nota="El estudiante no accede a los reportes.")

    linea("=" * 78)
    linea("Fin de la transcripcion.")

    destino = DIRECTORIO / "T-FUN-01-transcripcion-del-flujo.txt"
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    print(f"\nGuardado en {destino}")


if __name__ == "__main__":
    main()
