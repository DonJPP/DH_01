"""T-SEC-03 - el servidor ignora lo que el cliente declara sobre si mismo.

RN-10: el rol, el dueno y el estado no se aceptan del navegador. Estas
pruebas envian esos campos a proposito y comprueban que no cambian nada.
"""

from __future__ import annotations

from tests.conftest import ID_ASESOR
from scripts.sesiones_demo import cliente_autenticado


def test_declarar_un_rol_en_el_cuerpo_no_otorga_permisos(actores, caso_asignado):
    r = actores["estudiante"].get(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes",
        headers={"X-Role": "ADVISING_COORDINATOR"},
    )
    assert r.status_code == 403


def test_enviar_otro_dueno_no_cambia_el_propietario_del_caso(actores, cliente):
    r = actores["estudiante"].post(
        "/api/v1/cases",
        json={
            "title": "Solicitud con dueno falsificado",
            "description": "El cuerpo intenta declarar otro propietario.",
            "opened_by": "U-EST-002",
            "student_id": "U-EST-002",
            "state": "RESOLVED",
        },
    )
    assert r.status_code == 201
    assert r.json()["state"] == "DRAFT"

    caso = r.json()["case_id"]
    # El caso pertenece a quien lo creo, no a quien dice el cuerpo.
    assert actores["estudiante_otro"].get(f"/api/v1/cases/{caso}").status_code == 403
    assert actores["estudiante"].get(f"/api/v1/cases/{caso}").status_code == 200


def test_un_sujeto_inexistente_no_obtiene_sesion(cliente):
    r = cliente.post(
        "/api/v1/auth/login", json={"username": "no.existe", "password": "prueba"}
    )
    assert r.status_code == 401
    assert "dh01_session" not in r.cookies


def test_la_cabecera_anterior_no_autentica_al_usuario(cliente):
    r = cliente.get("/api/v1/cases", headers={"X-DH01-Subject": "est.lrojas"})
    assert r.status_code == 403


def test_el_cierre_de_sesion_revoca_el_acceso(app):
    with cliente_autenticado(app, "est.lrojas") as estudiante:
        assert estudiante.get("/api/v1/me").json()["role"] == "STUDENT"
        assert estudiante.post("/api/v1/auth/logout").status_code == 200
        assert estudiante.get("/api/v1/me").status_code == 403


def test_una_version_obsoleta_se_rechaza_con_412(actores, caso_asignado):
    caso = caso_asignado["case_id"]
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso}/resolutions",
        version=0,
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.status_code == 412
    assert r.json()["error"] == "VERSION_CONFLICT"


def test_un_if_match_no_numerico_se_rechaza(actores, caso_asignado):
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/resolutions",
        headers={"If-Match": "ultima"},
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.status_code == 422


def test_el_estudiante_no_puede_asignarse_un_asesor(actores, caso_asignado):
    r = actores["estudiante"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/assignments",
        version=caso_asignado["row_version"],
        json={"advisor_id": ID_ASESOR},
    )
    assert r.status_code == 403


def test_los_mensajes_de_error_no_revelan_datos_de_otros_casos(actores, caso_asignado):
    r = actores["estudiante_otro"].get(f"/api/v1/cases/{caso_asignado['case_id']}")
    assert r.status_code == 403
    cuerpo = r.text
    assert "Choque de horarios" not in cuerpo
    assert "U-EST-001" not in cuerpo
