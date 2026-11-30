"""Configuracion comun de las pruebas.

Cada prueba recibe una base de datos propia en un archivo temporal y una
llave de cifrado generada al vuelo. No hay estado compartido entre pruebas,
por lo que el orden de ejecucion no las afecta.
"""

from __future__ import annotations

import base64
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from scripts.sesiones_demo import cliente_autenticado

SUJETOS = {
    "estudiante": "est.lrojas",
    "estudiante_otro": "est.jmendez",
    "asesor": "ase.pmoreno",
    "asesor_otro": "ase.rcastro",
    "asesor_ausente": "ase.ngomez",
    "coord_programa": "cop.mherrera",
    "coord_asesoria": "coa.dsalas",
    "ti": "ti.soporte",
}

ID_ASESOR = "U-ASE-001"
ID_ASESOR_OTRO = "U-ASE-002"
ID_ASESOR_AUSENTE = "U-ASE-003"


@pytest.fixture()
def llave(monkeypatch) -> str:
    valor = base64.b64encode(os.urandom(32)).decode()
    monkeypatch.setenv("DH01_NOTE_KEY", valor)
    monkeypatch.setenv("DH01_NOTE_KEY_ID", "k-test")
    return valor


@pytest.fixture()
def ruta_db(tmp_path) -> Path:
    return tmp_path / "dh01_prueba.db"


@pytest.fixture()
def contenedor(llave, ruta_db):
    from dh01.infrastructure.db.seed import seed_if_empty
    from dh01.interfaces.http.dependencies import build_container

    c = build_container(f"sqlite:///{ruta_db}")
    seed_if_empty(c)
    return c


@pytest.fixture()
def app(llave, ruta_db):
    from dh01.interfaces.http.app import create_app

    return create_app(f"sqlite:///{ruta_db}", seed=True)


@pytest.fixture()
def cliente(app) -> TestClient:
    return TestClient(app)


class Actor:
    """Cliente independiente con una sesión HTTP por actor."""

    def __init__(self, cliente: TestClient, sujeto: str) -> None:
        self._app = cliente.app
        self._c: TestClient | None = None
        self._s = sujeto

    def _enviar(self, metodo: str, ruta: str, version: int | None, kw: dict):
        if self._c is None:
            self._c = cliente_autenticado(self._app, self._s)
        cabeceras = {"If-Match": str(version)} if version is not None else {}
        cabeceras.update(kw.pop("headers", None) or {})
        return self._c.request(metodo, ruta, headers=cabeceras, **kw)

    def close(self) -> None:
        if self._c is not None:
            self._c.close()

    def get(self, ruta: str, **kw):
        return self._enviar("GET", ruta, None, kw)

    def post(self, ruta: str, *, version: int | None = None, **kw):
        return self._enviar("POST", ruta, version, kw)

    def patch(self, ruta: str, *, version: int | None = None, **kw):
        return self._enviar("PATCH", ruta, version, kw)


@pytest.fixture()
def actores(cliente):
    clientes = {nombre: Actor(cliente, sujeto) for nombre, sujeto in SUJETOS.items()}
    yield clientes
    for actor in clientes.values():
        actor.close()


@pytest.fixture()
def caso_asignado(actores):
    """Caso llevado hasta IN_PROGRESS con el asesor U-ASE-001.

    Es el punto de partida de casi todas las pruebas de notas y auditoria.
    """
    est = actores["estudiante"]
    coord = actores["coord_asesoria"]
    asesor = actores["asesor"]

    r = est.post(
        "/api/v1/cases",
        json={
            "title": "Choque de horarios",
            "description": "Dos cursos obligatorios coinciden el mismo bloque.",
        },
    )
    assert r.status_code == 201
    caso = r.json()["case_id"]
    v = r.json()["row_version"]

    v = est.post(f"/api/v1/cases/{caso}/submissions", version=v).json()["row_version"]
    v = coord.post(
        f"/api/v1/cases/{caso}/triage", version=v, json={"topic_id": "T-CURSOS"}
    ).json()["row_version"]
    v = coord.post(
        f"/api/v1/cases/{caso}/assignments", version=v, json={"advisor_id": ID_ASESOR}
    ).json()["row_version"]
    v = asesor.post(f"/api/v1/cases/{caso}/start", version=v).json()["row_version"]

    return {"case_id": caso, "row_version": v}
