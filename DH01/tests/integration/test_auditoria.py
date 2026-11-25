"""T-AUD-01 - historial auditable (RN-08, US-017, QS-06)."""

from __future__ import annotations

from tests.conftest import ID_ASESOR


def test_cada_mutacion_aceptada_deja_un_evento(actores, caso_asignado):
    eventos = actores["coord_asesoria"].get(
        f"/api/v1/cases/{caso_asignado['case_id']}/history"
    ).json()

    acciones = [e["action"] for e in eventos]
    assert acciones == [
        "CASE_DRAFT_CREATED",
        "CASE_SUBMIT",
        "CASE_TRIAGE",
        "CASE_ASSIGNED",
        "CASE_START_WORK",
    ]


def test_cada_evento_lleva_actor_fecha_y_estado_antes_y_despues(
    actores, caso_asignado
):
    eventos = actores["coord_asesoria"].get(
        f"/api/v1/cases/{caso_asignado['case_id']}/history"
    ).json()

    for evento in eventos:
        assert evento["actor_id"]
        assert evento["actor_role"]
        assert evento["occurred_at"]
        assert "before_after" in evento

    transicion = next(e for e in eventos if e["action"] == "CASE_ASSIGNED")
    assert transicion["before_after"]["before"]["state"] == "TRIAGE"
    assert transicion["before_after"]["after"]["state"] == "ASSIGNED"
    assert transicion["before_after"]["after"]["advisor_id"] == ID_ASESOR


def test_una_peticion_rechazada_no_deja_evento_de_exito(actores, caso_asignado):
    caso = caso_asignado["case_id"]
    coord = actores["coord_asesoria"]
    antes = len(coord.get(f"/api/v1/cases/{caso}/history").json())

    actores["estudiante"].post(
        f"/api/v1/cases/{caso}/resolutions",
        version=caso_asignado["row_version"],
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    actores["coord_asesoria"].post(
        f"/api/v1/cases/{caso}/assignments",
        version=0,
        json={"advisor_id": ID_ASESOR},
    )

    assert len(coord.get(f"/api/v1/cases/{caso}/history").json()) == antes


def test_el_correlation_id_se_propaga_al_historial(actores, caso_asignado):
    caso = caso_asignado["case_id"]
    actores["asesor"].post(
        f"/api/v1/cases/{caso}/recommendations",
        headers={"X-Correlation-Id": "corr-demo-001"},
        json={"content": "Recomendacion asociada a una correlacion concreta."},
    )
    eventos = actores["coord_asesoria"].get(f"/api/v1/cases/{caso}/history").json()
    rec = next(e for e in eventos if e["action"] == "RECOMMENDATION_PUBLISHED")
    assert rec["correlation_id"] == "corr-demo-001"


def test_el_estudiante_no_consulta_el_historial(actores, caso_asignado):
    r = actores["estudiante"].get(f"/api/v1/cases/{caso_asignado['case_id']}/history")
    assert r.status_code == 403


def test_la_aplicacion_no_expone_forma_de_editar_la_auditoria():
    """RN-08: el puerto de auditoria solo anexa y consulta."""
    from dh01.infrastructure.db.repositories import SqlAuditLog

    metodos = {m for m in dir(SqlAuditLog) if not m.startswith("_")}
    assert metodos == {"record", "list_for_case"}


def test_la_auditoria_se_revierte_junto_con_la_mutacion(app, actores, caso_asignado):
    """Si la escritura de negocio falla, no queda auditoria huerfana.

    Se fuerza el fallo haciendo que el repositorio de recomendaciones estalle
    despues de que el servicio ya registro el evento de auditoria.
    """
    from sqlalchemy import func, select

    from dh01.infrastructure.db import models as m
    from dh01.infrastructure.db.repositories import SqlRecommendationRepository

    contenedor = app.state.container
    caso = caso_asignado["case_id"]

    def conteo_auditoria() -> int:
        with contenedor.uow() as uow:
            return uow.session.scalar(
                select(func.count())
                .select_from(m.AuditEventRow)
                .where(m.AuditEventRow.case_id == caso)
            )

    antes = conteo_auditoria()
    original = SqlRecommendationRepository.add

    def estallar(self, recommendation):
        original(self, recommendation)
        raise RuntimeError("fallo simulado de infraestructura antes del commit")

    SqlRecommendationRepository.add = estallar
    try:
        try:
            actores["asesor"].post(
                f"/api/v1/cases/{caso}/recommendations",
                json={"content": "Esta recomendacion no debe persistir."},
            )
        except RuntimeError:
            pass
    finally:
        SqlRecommendationRepository.add = original

    assert conteo_auditoria() == antes
