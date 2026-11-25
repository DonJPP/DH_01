"""T-ASG-01 y T-CON-01 - asignacion, disponibilidad y concurrencia."""

from __future__ import annotations

import pytest

from tests.conftest import ID_ASESOR, ID_ASESOR_AUSENTE, ID_ASESOR_OTRO


@pytest.fixture()
def caso_en_triage(actores):
    est = actores["estudiante"]
    coord = actores["coord_asesoria"]
    r = est.post(
        "/api/v1/cases",
        json={"title": "Consulta de retiro", "description": "Quiero retirar un curso."},
    )
    caso, v = r.json()["case_id"], r.json()["row_version"]
    v = est.post(f"/api/v1/cases/{caso}/submissions", version=v).json()["row_version"]
    v = coord.post(
        f"/api/v1/cases/{caso}/triage", version=v, json={"topic_id": "T-RETIRO"}
    ).json()["row_version"]
    return {"case_id": caso, "row_version": v}


def test_no_se_asigna_a_un_asesor_no_disponible(actores, caso_en_triage):
    """US-007 / RN-03."""
    caso = caso_en_triage["case_id"]
    r = actores["coord_asesoria"].post(
        f"/api/v1/cases/{caso}/assignments",
        version=caso_en_triage["row_version"],
        json={"advisor_id": ID_ASESOR_AUSENTE},
    )
    assert r.status_code == 409
    assert r.json()["error"] == "ADVISOR_UNAVAILABLE"

    estado = actores["coord_asesoria"].get(f"/api/v1/cases/{caso}").json()
    assert estado["state"] == "TRIAGE"
    assert estado["assigned_advisor_id"] is None


def test_dos_asignaciones_con_la_misma_version_solo_una_prospera(
    actores, caso_en_triage
):
    """T-CON-01 / QS-03.

    Las dos peticiones parten de la misma version leida, igual que dos
    coordinadores que abrieron la pantalla a la vez. La segunda debe fallar
    con 412 y no dejar una segunda asignacion activa.
    """
    caso = caso_en_triage["case_id"]
    version = caso_en_triage["row_version"]
    coord = actores["coord_asesoria"]

    primera = coord.post(
        f"/api/v1/cases/{caso}/assignments",
        version=version,
        json={"advisor_id": ID_ASESOR},
    )
    segunda = coord.post(
        f"/api/v1/cases/{caso}/assignments",
        version=version,
        json={"advisor_id": ID_ASESOR_OTRO},
    )

    codigos = sorted([primera.status_code, segunda.status_code])
    assert codigos == [200, 412], f"Se esperaba una exitosa y una en conflicto: {codigos}"

    vista = coord.get(f"/api/v1/cases/{caso}").json()
    assert vista["assigned_advisor_id"] == ID_ASESOR
    assert vista["state"] == "ASSIGNED"


def test_nunca_hay_dos_asignaciones_activas_para_el_mismo_caso(
    actores, caso_en_triage, app
):
    """RN-02 verificada contra la base, no contra la respuesta HTTP."""
    caso = caso_en_triage["case_id"]
    coord = actores["coord_asesoria"]
    version = caso_en_triage["row_version"]

    coord.post(
        f"/api/v1/cases/{caso}/assignments", version=version, json={"advisor_id": ID_ASESOR}
    )
    for intento in range(3):
        coord.post(
            f"/api/v1/cases/{caso}/assignments",
            version=version,
            json={"advisor_id": ID_ASESOR_OTRO},
        )

    from sqlalchemy import func, select

    from dh01.infrastructure.db import models as m

    contenedor = app.state.container
    with contenedor.uow() as uow:
        activas = uow.session.scalar(
            select(func.count())
            .select_from(m.CaseAssignmentRow)
            .where(
                m.CaseAssignmentRow.case_id == caso,
                m.CaseAssignmentRow.ended_at.is_(None),
            )
        )
    assert activas == 1


def test_la_politica_vigente_sugiere_asesor_por_programa(actores, caso_en_triage):
    """US-006: el estudiante sintetico pertenece a PROG-SIS."""
    r = actores["coord_asesoria"].get(
        f"/api/v1/cases/{caso_en_triage['case_id']}/routing-suggestion"
    )
    assert r.status_code == 200
    sugerencia = r.json()["suggestion"]
    assert sugerencia["advisor_id"] == ID_ASESOR
    assert sugerencia["policy_version"] == "POL-2026-2.1"


def test_el_caso_conserva_la_version_de_politica_con_la_que_se_enruto(
    actores, caso_en_triage
):
    """ADR-004: un cambio posterior de politica no reescribe el pasado."""
    caso = caso_en_triage["case_id"]
    actores["coord_asesoria"].post(
        f"/api/v1/cases/{caso}/assignments",
        version=caso_en_triage["row_version"],
        json={"advisor_id": ID_ASESOR},
    )
    vista = actores["coord_asesoria"].get(f"/api/v1/cases/{caso}").json()
    assert vista["policy_version"] == "POL-2026-2.1"


def test_remitir_sin_nota_de_transferencia_se_rechaza(actores, caso_asignado):
    """RN-07 / US-008."""
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/referrals",
        version=caso_asignado["row_version"],
        json={"to_target": "Bienestar Universitario", "transfer_note": "corta"},
    )
    assert r.status_code == 422


def test_al_remitir_el_asesor_saliente_pierde_acceso_a_las_notas(
    actores, caso_asignado
):
    """Decision 5 de la seccion 2, verificada de extremo a extremo."""
    caso = caso_asignado["case_id"]
    saliente = actores["asesor"]
    coord = actores["coord_asesoria"]

    saliente.post(
        f"/api/v1/cases/{caso}/notes",
        json={"content": "Observacion registrada por el asesor inicial."},
    )
    assert saliente.get(f"/api/v1/cases/{caso}/notes").status_code == 200

    r = saliente.post(
        f"/api/v1/cases/{caso}/referrals",
        version=caso_asignado["row_version"],
        json={
            "to_target": "Coordinacion de programa",
            "transfer_note": "El caso requiere revision curricular especializada.",
        },
    )
    assert r.json()["state"] == "REASSIGNED"
    v = r.json()["row_version"]

    # Ya no es el asesor asignado: pierde la lectura de notas.
    assert saliente.get(f"/api/v1/cases/{caso}/notes").status_code == 403

    # El nuevo asesor si accede a las notas previas.
    coord.post(
        f"/api/v1/cases/{caso}/assignments", version=v, json={"advisor_id": ID_ASESOR_OTRO}
    )
    entrante = actores["asesor_otro"]
    leido = entrante.get(f"/api/v1/cases/{caso}/notes")
    assert leido.status_code == 200
    assert "asesor inicial" in leido.json()[0]["content"]
