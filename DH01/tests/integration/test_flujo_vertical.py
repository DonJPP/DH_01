"""T-FUN-01 - el vertical slice completo de extremo a extremo.

Recorre el flujo que la seccion 12 del documento de arquitectura prometio:
envio, clasificacion, asignacion, atencion, nota privada, recomendacion y
vista del estudiante.
"""

from __future__ import annotations

from tests.conftest import ID_ASESOR


def test_el_caso_recorre_el_ciclo_completo(actores):
    est = actores["estudiante"]
    coord = actores["coord_asesoria"]
    asesor = actores["asesor"]

    r = est.post(
        "/api/v1/cases",
        json={
            "title": "Orientacion para el plan de estudios",
            "description": "Quiero adelantar materias sin afectar los prerrequisitos.",
        },
    )
    assert r.status_code == 201
    caso, v = r.json()["case_id"], r.json()["row_version"]
    assert r.json()["state"] == "DRAFT"

    r = est.post(f"/api/v1/cases/{caso}/submissions", version=v)
    assert r.json()["state"] == "SUBMITTED"
    v = r.json()["row_version"]

    r = coord.post(f"/api/v1/cases/{caso}/triage", version=v, json={"topic_id": "T-PLAN"})
    assert r.json()["state"] == "TRIAGE"
    v = r.json()["row_version"]

    r = coord.post(
        f"/api/v1/cases/{caso}/assignments", version=v, json={"advisor_id": ID_ASESOR}
    )
    assert r.status_code == 200
    assert r.json()["state"] == "ASSIGNED"
    assert r.json()["advisor_id"] == ID_ASESOR
    v = r.json()["row_version"]

    r = asesor.post(f"/api/v1/cases/{caso}/start", version=v)
    assert r.json()["state"] == "IN_PROGRESS"
    v = r.json()["row_version"]

    assert asesor.post(
        f"/api/v1/cases/{caso}/notes",
        json={"content": "Revisar historial antes de autorizar la sobrecarga."},
    ).status_code == 201

    assert asesor.post(
        f"/api/v1/cases/{caso}/recommendations",
        json={"content": "Adelante Algoritmos II; Bases de Datos exige un prerrequisito."},
    ).status_code == 201

    r = asesor.post(
        f"/api/v1/cases/{caso}/resolutions",
        version=v,
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.json()["state"] == "RESOLVED"
    v = r.json()["row_version"]

    r = coord.post(f"/api/v1/cases/{caso}/closures", version=v)
    assert r.json()["state"] == "CLOSED"


def test_la_vista_del_estudiante_muestra_la_recomendacion_y_nunca_la_nota(
    actores, caso_asignado
):
    caso = caso_asignado["case_id"]
    asesor = actores["asesor"]
    est = actores["estudiante"]

    asesor.post(
        f"/api/v1/cases/{caso}/notes",
        json={"content": "Dato sensible que el estudiante no debe ver jamas."},
    )
    asesor.post(
        f"/api/v1/cases/{caso}/recommendations",
        json={"content": "Matricule el curso en la jornada de la tarde."},
    )

    vista = est.get(f"/api/v1/cases/{caso}").json()

    assert len(vista["recommendations"]) == 1
    assert "tarde" in vista["recommendations"][0]["content"]

    # La respuesta completa, serializada, no puede contener la nota.
    import json

    crudo = json.dumps(vista)
    assert "Dato sensible" not in crudo
    assert "notes" not in vista


def test_no_se_puede_enviar_una_solicitud_sin_descripcion(actores):
    r = actores["estudiante"].post(
        "/api/v1/cases", json={"title": "Solo titulo", "description": "   "}
    )
    # Pydantic y el dominio comparten el mismo limite; cualquiera de los dos
    # rechaza la peticion antes de crear nada.
    assert r.status_code == 422


def test_una_transicion_no_definida_se_rechaza_y_el_caso_no_cambia(actores):
    """T-LIFE-01 por HTTP: SUBMITTED -> RESOLVED no existe en V-STATE."""
    est = actores["estudiante"]
    asesor = actores["asesor"]

    r = est.post(
        "/api/v1/cases",
        json={"title": "Caso de prueba", "description": "Descripcion suficiente."},
    )
    caso, v = r.json()["case_id"], r.json()["row_version"]
    v = est.post(f"/api/v1/cases/{caso}/submissions", version=v).json()["row_version"]

    r = asesor.post(
        f"/api/v1/cases/{caso}/resolutions",
        version=v,
        json={"resolution_category": "ORIENTACION_ENTREGADA"},
    )
    assert r.status_code in (403, 409)

    estado = actores["coord_asesoria"].get(f"/api/v1/cases/{caso}").json()
    assert estado["state"] == "SUBMITTED"
    assert estado["row_version"] == v


def test_resolver_sin_categoria_falla(actores, caso_asignado):
    """RN-11."""
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/resolutions",
        version=caso_asignado["row_version"],
        json={"resolution_category": "CATEGORIA_INVENTADA"},
    )
    assert r.status_code == 422
    assert r.json()["error"] == "VALIDATION_FAILED"
