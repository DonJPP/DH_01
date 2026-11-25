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


def test_el_titular_edita_el_borrador_con_control_de_version(actores):
    estudiante = actores["estudiante"]
    original = {
        "title": "Consulta curricular",
        "description": "Tengo dudas sobre los prerrequisitos.",
        "topic_id": "T-PLAN",
    }
    r = estudiante.post("/api/v1/cases", json=original)
    assert r.status_code == 201
    borrador = r.json()
    ruta = f"/api/v1/cases/{borrador['case_id']}"
    version = borrador["row_version"]
    cambios = {
        "title": "Prerrequisitos de Álgebra",
        "description": "Quiero confirmar los prerrequisitos de Álgebra II.",
        "topic_id": "T-CURSOS",
    }
    assert actores["estudiante_otro"].patch(
        ruta, version=version, json=cambios
    ).status_code == 403

    r = estudiante.patch(ruta, version=version, json=cambios)
    assert r.status_code == 200
    version_nueva = r.json()["row_version"]
    assert r.headers["ETag"] == str(version_nueva)
    assert estudiante.patch(ruta, version=version, json=original).status_code == 412
    vista = estudiante.get(ruta).json()
    assert {campo: vista[campo] for campo in cambios} == cambios
    assert vista["state"] == "DRAFT"

    texto = {campo: cambios[campo] for campo in ("title", "description")}
    r = estudiante.patch(ruta, version=version_nueva, json=texto)
    assert r.status_code == 200
    assert estudiante.get(ruta).json()["topic_id"] == "T-CURSOS"
    r = estudiante.patch(
        ruta, version=r.json()["row_version"], json={**texto, "topic_id": None}
    )
    assert r.status_code == 200
    assert estudiante.get(ruta).json()["topic_id"] is None

    r = estudiante.post(f"{ruta}/submissions", version=r.json()["row_version"])
    assert r.status_code == 200
    assert r.json()["state"] == "SUBMITTED"
    assert estudiante.patch(ruta, version=r.json()["row_version"], json=original).status_code == 422
    assert estudiante.get(ruta).json()["title"] == cambios["title"]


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


def test_reapertura_del_caso_resuelto_por_coordinacion(actores, caso_asignado):
    asesor = actores["asesor"]
    central = actores["coord_asesoria"]
    ruta = f"/api/v1/cases/{caso_asignado['case_id']}"
    version = caso_asignado["row_version"]
    assert central.post(f"{ruta}/reopenings", version=version).status_code == 409
    categoria = {"resolution_category": "ORIENTACION_ENTREGADA"}
    r = asesor.post(f"{ruta}/resolutions", version=version, json=categoria)
    assert r.status_code == 200
    version_resuelta = r.json()["row_version"]
    assert asesor.post(f"{ruta}/reopenings", version=version_resuelta).status_code == 403
    assert central.post(f"{ruta}/reopenings", version=version).status_code == 412

    r = central.post(f"{ruta}/reopenings", version=version_resuelta)
    assert r.status_code == 200
    assert r.json()["state"] == "IN_PROGRESS"
    vista = actores["estudiante"].get(ruta).json()
    assert vista["state"] == "IN_PROGRESS"
    assert vista["assigned_advisor_id"] == ID_ASESOR
    reapertura = next(
        evento for evento in central.get(f"{ruta}/history").json()
        if evento["action"] == "CASE_REOPEN"
    )
    assert reapertura["before_after"] == {
        "before": {"state": "RESOLVED"},
        "after": {"state": "IN_PROGRESS"},
    }

    r = asesor.post(f"{ruta}/resolutions", version=r.json()["row_version"], json=categoria)
    assert r.status_code == 200
    r = central.post(f"{ruta}/closures", version=r.json()["row_version"])
    assert r.status_code == 200
    assert central.post(f"{ruta}/reopenings", version=r.json()["row_version"]).status_code == 409


def test_intercambio_de_informacion_persiste_y_solo_es_visible_para_participantes(
    actores, caso_asignado
):
    est = actores["estudiante"]
    asesor = actores["asesor"]
    coord = actores["coord_asesoria"]
    ruta = f"/api/v1/cases/{caso_asignado['case_id']}"
    version = caso_asignado["row_version"]
    pregunta = "¿Qué materias ya aprobó?"
    respuesta = "Ya aprobé Álgebra."

    def enviar(actor, accion, texto, con_version):
        return actor.post(f"{ruta}/{accion}", version=con_version, json={"content": texto})

    assert enviar(actores["asesor_otro"], "info-requests", pregunta, version).status_code == 403
    assert enviar(asesor, "info-requests", "   ", version).status_code == 422
    assert est.get(ruta).json()["row_version"] == version

    r = enviar(asesor, "info-requests", pregunta, version)
    assert r.status_code == 200
    assert r.json()["state"] == "MORE_INFO"
    version_pregunta = r.json()["row_version"]
    assert est.get(ruta).json()["info_messages"][0]["content"] == pregunta
    assert enviar(actores["estudiante_otro"], "info-responses", respuesta, version_pregunta).status_code == 403
    assert enviar(est, "info-responses", respuesta, version).status_code == 412
    assert enviar(est, "info-responses", "", version_pregunta).status_code == 422
    assert est.get(ruta).json()["state"] == "MORE_INFO"

    r = enviar(est, "info-responses", respuesta, version_pregunta)
    assert r.status_code == 200
    assert r.json()["state"] == "IN_PROGRESS"
    assert enviar(est, "info-responses", respuesta, version_pregunta).status_code == 412
    r = enviar(asesor, "info-requests", "¿En qué semestre?", r.json()["row_version"])
    assert r.status_code == 200
    for actor in (est, asesor):
        mensajes = actor.get(ruta).json()["info_messages"]
        assert [(m["action"], m["content"]) for m in mensajes] == [
            ("REQUEST_INFO", pregunta),
            ("PROVIDE_INFO", respuesta),
            ("REQUEST_INFO", "¿En qué semestre?"),
        ]

    assert coord.get(ruta).json()["info_messages"] == []
    assert actores["coord_programa"].get(ruta).json()["info_messages"] == []
    historial = coord.get(f"{ruta}/history").text
    assert "CASE_REQUEST_INFO" in historial and "CASE_PROVIDE_INFO" in historial
    assert pregunta not in historial and respuesta not in historial
    for actor, tipo in [(est, "CASE_INFO_REQUESTED"), (asesor, "CASE_INFO_PROVIDED")]:
        avisos = actor.get("/api/v1/notifications").json()
        assert any(aviso["type"] == tipo for aviso in avisos)
        assert all("aprob" not in aviso["summary"] for aviso in avisos)
