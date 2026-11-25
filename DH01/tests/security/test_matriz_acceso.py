"""T-SEC-01 - matriz de acceso a notas, por HTTP y sin pasar por la interfaz.

Es la prueba que respalda QS-01. Incluye controles negativos (quienes deben
ser rechazados) y positivos (quienes deben poder), porque una matriz que solo
niega se cumpliria tambien con un endpoint roto.
"""

from __future__ import annotations

import pytest

TEXTO_NOTA = "Contenido reservado de la sesion de asesoria del 12 de octubre."

NEGATIVOS = [
    ("estudiante", "el dueno del caso"),
    ("estudiante_otro", "otro estudiante"),
    ("asesor_otro", "un asesor sin relacion con el caso"),
    ("coord_programa", "el coordinador de programa"),
    ("ti", "servicios de TI"),
]

POSITIVOS = [
    ("asesor", "el asesor asignado"),
    ("coord_asesoria", "el coordinador de asesoria"),
]


@pytest.fixture()
def caso_con_nota(actores, caso_asignado):
    actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes",
        json={"content": TEXTO_NOTA},
    )
    return caso_asignado["case_id"]


@pytest.mark.parametrize("actor,descripcion", NEGATIVOS, ids=[a for a, _ in NEGATIVOS])
def test_la_lectura_de_notas_se_deniega(actores, caso_con_nota, actor, descripcion):
    r = actores[actor].get(f"/api/v1/cases/{caso_con_nota}/notes")
    assert r.status_code == 403, f"No deberia leer notas: {descripcion}"
    assert TEXTO_NOTA not in r.text
    assert "content" not in r.json()


@pytest.mark.parametrize("actor,descripcion", POSITIVOS, ids=[a for a, _ in POSITIVOS])
def test_la_lectura_de_notas_se_permite(actores, caso_con_nota, actor, descripcion):
    r = actores[actor].get(f"/api/v1/cases/{caso_con_nota}/notes")
    assert r.status_code == 200, f"Deberia leer notas: {descripcion}"
    assert r.json()[0]["content"] == TEXTO_NOTA


def test_sin_identidad_no_se_lee_nada(cliente, caso_con_nota):
    r = cliente.get(f"/api/v1/cases/{caso_con_nota}/notes")
    assert r.status_code == 403
    assert TEXTO_NOTA not in r.text


def test_una_denegacion_no_escribe_nada(actores, caso_con_nota, app):
    """QS-01: tras un intento denegado no debe quedar rastro de escritura."""
    from sqlalchemy import func, select

    from dh01.infrastructure.db import models as m

    contenedor = app.state.container

    def conteos():
        with contenedor.uow() as uow:
            return (
                uow.session.scalar(select(func.count()).select_from(m.AdvisorNoteRow)),
                uow.session.scalar(select(func.count()).select_from(m.AuditEventRow)),
            )

    antes = conteos()

    actores["estudiante"].get(f"/api/v1/cases/{caso_con_nota}/notes")
    actores["estudiante"].post(
        f"/api/v1/cases/{caso_con_nota}/notes", json={"content": "Intento no autorizado."}
    )
    actores["asesor_otro"].post(
        f"/api/v1/cases/{caso_con_nota}/recommendations",
        json={"content": "Recomendacion de un asesor sin relacion con el caso."},
    )

    assert conteos() == antes


def test_el_estudiante_no_ve_los_casos_de_otro_estudiante(actores, caso_asignado):
    mios = actores["estudiante_otro"].get("/api/v1/cases").json()
    assert all(c["case_id"] != caso_asignado["case_id"] for c in mios)

    r = actores["estudiante_otro"].get(f"/api/v1/cases/{caso_asignado['case_id']}")
    assert r.status_code == 403


def test_solo_la_coordinacion_consulta_los_reportes(actores):
    assert actores["coord_asesoria"].get("/api/v1/reports/workload").status_code == 200
    assert actores["ti"].get("/api/v1/reports/workload").status_code == 200
    assert actores["estudiante"].get("/api/v1/reports/workload").status_code == 403
    assert actores["asesor"].get("/api/v1/reports/workload").status_code == 403


# ---------------------------------------------------------------------------
# Limitaciones conocidas
#
# Las pruebas de abajo NO describen el comportamiento deseado: fijan el que hay
# hoy y lo rotulan. Existen para que, el dia que el defecto se corrija, fallen y
# obliguen a actualizar docs/divergencias.md en lugar de que el cambio pase
# inadvertido. Ver divergencia D-11 y riesgo R-014.
# ---------------------------------------------------------------------------


def test_limitacion_conocida_el_coordinador_de_programa_ve_casos_de_otros_programas(
    actores, caso_asignado
):
    """D-11 parte B: la lectura no esta acotada al programa del coordinador.

    Marcela Herrera coordina PROG-SIS. El caso pertenece a una estudiante de
    PROG-SIS, pero la autorizacion no comprueba el programa en ningun momento:
    concede la lectura a cualquier coordinador de programa.

    La Vision y Alcance dice "monitorear su situacion dentro de los programas"
    y el Stakeholder Register dice "los estudiantes de su programa academico".
    El codigo es hoy mas permisivo que el requisito.
    """
    r = actores["coord_programa"].get(f"/api/v1/cases/{caso_asignado['case_id']}")
    assert r.status_code == 200, (
        "Si esta prueba falla, probablemente se acoto la lectura por programa. "
        "Es la correccion esperada: actualice D-11 y R-014 y elimine esta prueba."
    )

    # Lo que el defecto NO alcanza, y debe seguir siendo cierto:
    assert actores["coord_programa"].get(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes"
    ).status_code == 403
    assert actores["coord_programa"].get(
        f"/api/v1/cases/{caso_asignado['case_id']}/history"
    ).status_code == 403
    assert actores["coord_programa"].get("/api/v1/reports/workload").status_code == 403


def test_limitacion_conocida_el_coordinador_de_programa_no_puede_remitir(
    actores, caso_asignado
):
    """D-11 parte A: US-008 no esta habilitada para este rol.

    La Vision le asigna "remitir estudiantes" como prioridad del sistema y el
    diagrama de casos de uso de la Evaluacion 2 se lo dibuja. La capacidad de
    remision existe y esta probada, pero solo para el asesor asignado y el
    coordinador de asesoria.
    """
    r = actores["coord_programa"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/referrals",
        version=caso_asignado["row_version"],
        json={
            "to_target": "Asesoria especializada",
            "transfer_note": "El estudiante requiere orientacion curricular especifica.",
        },
    )
    assert r.status_code == 403, (
        "Si esta prueba falla, se habilito la remision para el coordinador de "
        "programa. Actualice D-11 y la matriz de trazabilidad de US-008."
    )


def test_el_coordinador_de_programa_no_escribe_nada(actores, caso_asignado):
    """Frontera del defecto: sea cual sea su visibilidad, no muta el sistema."""
    caso = caso_asignado["case_id"]
    pc = actores["coord_programa"]

    assert pc.post(
        f"/api/v1/cases/{caso}/notes", json={"content": "Intento de escritura."}
    ).status_code == 403
    assert pc.post(
        f"/api/v1/cases/{caso}/recommendations", json={"content": "Intento de escritura."}
    ).status_code == 403
    assert pc.post(
        f"/api/v1/cases/{caso}/assignments",
        version=caso_asignado["row_version"],
        json={"advisor_id": "U-ASE-002"},
    ).status_code == 403
