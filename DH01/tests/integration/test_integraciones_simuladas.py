"""T-INT-01, T-INT-02 y T-CONTRACT-01 - comportamiento ante fallos externos.

Son las pruebas que respaldan RN-09: una caida de X-SIS o de X-MAIL no
deshace una operacion ya confirmada.
"""

from __future__ import annotations

import pytest

from dh01.domain.shared.errors import DependencyUnavailable
from dh01.worker.outbox_dispatcher import dispatch_pending, refresh_sis_cache


# --------------------------------------------------------------- X-SIS

def test_con_el_sis_caido_el_caso_sigue_operable_y_el_perfil_queda_marcado(
    app, actores, caso_asignado
):
    """T-INT-01 / QS-04."""
    contenedor = app.state.container
    contenedor.sis_client.available = False

    resultado = refresh_sis_cache(contenedor)
    assert resultado["marked_stale"] >= 1

    vista = actores["asesor"].get(f"/api/v1/cases/{caso_asignado['case_id']}").json()
    assert vista["student_profile"] is not None
    assert vista["student_profile"]["stale"] is True
    assert vista["student_profile"]["fetched_at"]

    # El caso no se bloquea por la caida.
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes",
        json={"content": "La atencion continua pese a la caida del SIS."},
    )
    assert r.status_code == 201


def test_al_restablecerse_el_sis_el_cache_se_actualiza(app):
    contenedor = app.state.container
    contenedor.sis_client.available = False
    refresh_sis_cache(contenedor)

    contenedor.sis_client.available = True
    contenedor.sis_client.seed(
        {
            "studentId": "U-EST-001",
            "programId": "PROG-SIS",
            "sourceRevision": 20,
            "academicSummary": {"creditsApproved": 102, "currentTerm": "2026-2"},
        }
    )
    resultado = refresh_sis_cache(contenedor, student_ids=["U-EST-001"])
    assert resultado["refreshed"] == 1

    from dh01.infrastructure.db import models as m

    # Se lee dentro de la sesion: las filas quedan desacopladas al cerrarla.
    with contenedor.uow() as uow:
        fila = uow.session.get(m.StudentProfileCacheRow, "U-EST-001")
        assert fila.stale is False
        assert fila.source_revision == 20


def test_una_revision_mas_antigua_se_descarta(app):
    """ADR-006: el cache no retrocede."""
    contenedor = app.state.container
    contenedor.sis_client.seed(
        {
            "studentId": "U-EST-001",
            "programId": "PROG-SIS",
            "sourceRevision": 2,
            "academicSummary": {"creditsApproved": 10, "currentTerm": "2025-1"},
        }
    )
    resultado = refresh_sis_cache(contenedor, student_ids=["U-EST-001"])
    assert resultado["skipped_older"] == 1

    from dh01.infrastructure.db import models as m

    with contenedor.uow() as uow:
        fila = uow.session.get(m.StudentProfileCacheRow, "U-EST-001")
        assert fila.source_revision == 17


@pytest.mark.parametrize(
    "respuesta,motivo",
    [
        ({"studentId": "U-EST-001"}, "faltan campos del contrato"),
        (
            {
                "studentId": "OTRO",
                "programId": "PROG-SIS",
                "sourceRevision": 30,
                "academicSummary": {},
            },
            "identificador distinto al solicitado",
        ),
        (
            {
                "studentId": "U-EST-001",
                "programId": "PROG-SIS",
                "sourceRevision": "no-es-entero",
                "academicSummary": {},
            },
            "tipo invalido en sourceRevision",
        ),
    ],
)
def test_el_adaptador_rechaza_respuestas_que_no_cumplen_el_contrato(
    app, respuesta, motivo
):
    """T-CONTRACT-01."""
    contenedor = app.state.container
    # Se fuerza la respuesta cruda bajo el identificador consultado para
    # comprobar que el adaptador valida y no confia en el mock.
    contenedor.sis_client._data["U-EST-001"] = respuesta

    with pytest.raises(DependencyUnavailable):
        contenedor.sis_client.fetch("U-EST-001")


# --------------------------------------------------------------- X-MAIL

def test_el_correo_sale_por_el_outbox_y_no_dentro_de_la_transaccion(
    app, actores, caso_asignado
):
    """ADR-005: al asignar se encola, no se envia."""
    contenedor = app.state.container
    assert contenedor.mail_gateway.sent == []

    reporte = dispatch_pending(contenedor)
    assert reporte.delivered >= 1
    tipos = {m.event_type for m in contenedor.mail_gateway.sent}
    assert "CaseAssigned" in tipos


def test_con_el_correo_caido_el_caso_se_resuelve_igual(app, actores, caso_asignado):
    """T-INT-02 / RN-09."""
    contenedor = app.state.container
    contenedor.mail_gateway.available = False

    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/resolutions",
        version=caso_asignado["row_version"],
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.status_code == 200
    assert r.json()["state"] == "RESOLVED"

    reporte = dispatch_pending(contenedor)
    assert reporte.delivered == 0
    assert reporte.retried >= 1
    assert contenedor.mail_gateway.sent == []

    # La bandeja interna si funciono: no depende del proveedor externo.
    avisos = actores["estudiante"].get("/api/v1/notifications").json()
    assert any(a["type"] == "CASE_RESOLVED" for a in avisos)


def test_la_entrega_pendiente_se_recupera_al_volver_el_proveedor(
    app, actores, caso_asignado
):
    from datetime import datetime, timedelta, timezone

    contenedor = app.state.container
    contenedor.mail_gateway.available = False
    dispatch_pending(contenedor)

    contenedor.mail_gateway.available = True
    futuro = datetime.now(timezone.utc) + timedelta(hours=1)
    reporte = dispatch_pending(contenedor, now=futuro)

    assert reporte.delivered >= 1
    assert contenedor.mail_gateway.sent


def test_los_reintentos_agotados_dejan_la_entrega_retenida(app, caso_asignado):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from dh01.infrastructure.db import models as m
    from dh01.worker.outbox_dispatcher import MAX_ATTEMPTS

    contenedor = app.state.container
    contenedor.mail_gateway.available = False

    momento = datetime.now(timezone.utc)
    for _ in range(MAX_ATTEMPTS + 1):
        dispatch_pending(contenedor, now=momento)
        momento += timedelta(hours=1)

    with contenedor.uow() as uow:
        estados = [
            fila.state for fila in uow.session.scalars(select(m.DeliveryRow))
        ]
    assert "FAILED_HELD" in estados


def test_el_evento_de_correo_no_transporta_texto_de_notas(app, actores, caso_asignado):
    import json

    from sqlalchemy import select

    from dh01.infrastructure.db import models as m

    contenedor = app.state.container
    secreto = "TEXTO-RESERVADO-DE-LA-NOTA"
    actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes",
        json={"content": f"Nota interna. {secreto}"},
    )
    actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/resolutions",
        version=caso_asignado["row_version"],
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )

    with contenedor.uow() as uow:
        cargas = [
            json.dumps(fila.payload)
            for fila in uow.session.scalars(select(m.OutboxEventRow))
        ]
    assert cargas
    assert all(secreto not in carga for carga in cargas)
