"""T-SEC-01 - matriz de acceso a notas, por HTTP y sin pasar por la interfaz.

Es la prueba que respalda QS-01. Incluye controles negativos (quienes deben
ser rechazados) y positivos (quienes deben poder), porque una matriz que solo
niega se cumpliria tambien con un endpoint roto.
"""

from __future__ import annotations

import pytest

from dh01.infrastructure.db.models import StudentProfileCacheRow, UserAccountRow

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


def test_el_coordinador_de_programa_solo_consulta_casos_de_su_programa(
    actores, caso_asignado
):
    ajeno = actores["estudiante_otro"].post(
        "/api/v1/cases",
        json={"title": "Consulta de otro programa", "description": "Necesito orientacion curricular."},
    )
    assert ajeno.status_code == 201
    caso_ajeno = ajeno.json()["case_id"]
    caso_propio = caso_asignado["case_id"]
    programa = actores["coord_programa"]
    cola = "/api/v1/cases"

    for filtro, visibles in (
        ("", {caso_propio}),
        ("?state=IN_PROGRESS", {caso_propio}),
        ("?state=DRAFT", set()),
    ):
        respuesta = programa.get(cola + filtro)
        assert respuesta.status_code == 200
        assert {caso["case_id"] for caso in respuesta.json()} == visibles

    assert programa.get(f"{cola}/{caso_propio}").status_code == 200
    respuesta = programa.get(f"{cola}/{caso_ajeno}", params={"program_id": "PROG-IND"})
    assert respuesta.status_code == 403
    assert "Consulta de otro programa" not in respuesta.text
    assert programa.get(f"{cola}?program_id=PROG-IND").json()[0]["case_id"] == caso_propio

    for rol in ("coord_asesoria", "ti"):
        respuesta = actores[rol].get(cola)
        assert respuesta.status_code == 200
        assert {caso["case_id"] for caso in respuesta.json()} == {caso_propio, caso_ajeno}
        assert actores[rol].get(f"{cola}/{caso_ajeno}").status_code == 200

    assert programa.get(f"{cola}/{caso_propio}/notes").status_code == 403
    assert programa.get(f"{cola}/{caso_propio}/history").status_code == 403
    assert programa.get("/api/v1/reports/workload").status_code == 403


@pytest.mark.parametrize("falta", ["programa_coordinador", "perfil_estudiante"])
def test_el_coordinador_no_ve_casos_si_no_se_puede_comprobar_el_programa(
    app, actores, caso_asignado, falta
):
    ruta = "/api/v1/cases"
    caso = caso_asignado["case_id"]
    perfil = actores["estudiante"].get(f"{ruta}/{caso}").json()
    with app.state.container.session_factory.begin() as session:
        if falta == "programa_coordinador":
            session.get(UserAccountRow, "U-COP-001").program_id = None
        else:
            session.delete(session.get(StudentProfileCacheRow, perfil["student_id"]))

    programa = actores["coord_programa"]
    respuesta = programa.get(ruta)
    assert respuesta.status_code == 200
    assert respuesta.json() == []
    assert programa.get(f"{ruta}/{caso}").status_code == 403


@pytest.mark.parametrize(
    "estudiante, estado, esperado",
    [
        ("estudiante", "ASSIGNED", 200),
        ("estudiante", "IN_PROGRESS", 200),
        ("estudiante_otro", "IN_PROGRESS", 403),
        ("estudiante", "TRIAGE", 409),
    ],
)
def test_remision_por_coordinador_de_programa(actores, estudiante, estado, esperado):
    alumno = actores[estudiante]
    central = actores["coord_asesoria"]
    programa = actores["coord_programa"]
    asesor = actores["asesor"]
    caso = alumno.post(
        "/api/v1/cases",
        json={"title": "Orientacion", "description": "Consulta sobre el plan de estudios."},
    ).json()
    ruta = f"/api/v1/cases/{caso['case_id']}"
    caso = alumno.post(f"{ruta}/submissions", version=caso["row_version"]).json()
    caso = central.post(
        f"{ruta}/triage", version=caso["row_version"], json={"topic_id": "T-PLAN"}
    ).json()
    if estado != "TRIAGE":
        caso = central.post(
            f"{ruta}/assignments", version=caso["row_version"], json={"advisor_id": "U-ASE-001"}
        ).json()
    if estado == "IN_PROGRESS":
        caso = asesor.post(f"{ruta}/start", version=caso["row_version"]).json()
    assert caso["state"] == estado

    respuesta = programa.post(
        f"{ruta}/referrals",
        version=caso["row_version"],
        json={
            "to_target": "Asesoria especializada",
            "transfer_note": "El estudiante requiere orientacion curricular especifica.",
        },
    )
    assert respuesta.status_code == esperado
    assert programa.get(f"{ruta}/notes").status_code == 403
    vista = alumno.get(ruta).json()
    if esperado != 200:
        assert vista["state"] == estado
        assert vista["row_version"] == caso["row_version"]
        return

    assert vista["state"] == "REASSIGNED"
    assert vista["assigned_advisor_id"] is None
    assert asesor.get(f"{ruta}/notes").status_code == 403
    historial = central.get(f"{ruta}/history").json()
    assert any(
        evento["action"] == "CASE_REFERRED" and evento["actor_id"] == "U-COP-001"
        for evento in historial
    )


def test_el_coordinador_de_programa_no_puede_documentar_ni_asignar(actores, caso_asignado):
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
