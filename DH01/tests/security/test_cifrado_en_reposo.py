"""T-SEC-02 - la nota no existe en claro fuera de la respuesta autorizada.

Abre el archivo de base de datos con sqlite3, sin pasar por la aplicacion, y
busca el texto. Tambien revisa auditoria, historial y notificaciones.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

SECRETO = "FRASE-CENTINELA-QUE-NO-DEBE-APARECER-EN-DISCO-9f2a"


@pytest.fixture()
def caso_con_nota(actores, caso_asignado):
    r = actores["asesor"].post(
        f"/api/v1/cases/{caso_asignado['case_id']}/notes",
        json={"content": f"Observacion interna. {SECRETO}"},
    )
    assert r.status_code == 201
    return caso_asignado["case_id"]


def test_la_base_de_datos_no_contiene_el_texto_de_la_nota(caso_con_nota, ruta_db):
    """SQLite corre en modo WAL: revisar solo el .db dejaria pasar el texto.

    Se fuerza un checkpoint y despues se barren los tres archivos que SQLite
    mantiene en disco.
    """
    conexion = sqlite3.connect(ruta_db)
    try:
        conexion.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        conexion.commit()
    finally:
        conexion.close()

    revisados = 0
    for sufijo in ("", "-wal", "-shm"):
        archivo = Path(str(ruta_db) + sufijo)
        if not archivo.exists():
            continue
        revisados += 1
        assert SECRETO.encode() not in archivo.read_bytes(), (
            f"El texto de la nota aparece en {archivo.name}; "
            "el cifrado en la aplicacion no se aplico."
        )
    assert revisados >= 1, "No se encontro ningun archivo de base de datos."


def test_la_columna_persistida_es_binaria_y_lleva_identificador_de_llave(
    caso_con_nota, ruta_db
):
    conexion = sqlite3.connect(ruta_db)
    try:
        filas = conexion.execute(
            "SELECT ciphertext, key_id FROM advisor_note"
        ).fetchall()
    finally:
        conexion.close()

    assert filas, "No se persistio ninguna nota."
    for ciphertext, key_id in filas:
        assert isinstance(ciphertext, bytes)
        assert SECRETO.encode() not in ciphertext
        assert key_id == "k-test"


def test_la_auditoria_registra_la_nota_pero_no_su_contenido(actores, caso_con_nota):
    eventos = actores["coord_asesoria"].get(
        f"/api/v1/cases/{caso_con_nota}/history"
    ).json()

    acciones = [e["action"] for e in eventos]
    assert "NOTE_CREATED" in acciones

    import json

    assert SECRETO not in json.dumps(eventos)


def test_las_notificaciones_no_transportan_el_texto_de_la_nota(actores, caso_con_nota):
    import json

    for actor in ("asesor", "estudiante", "coord_asesoria"):
        avisos = actores[actor].get("/api/v1/notifications").json()
        assert SECRETO not in json.dumps(avisos)


def test_el_asesor_asignado_si_recupera_el_texto_descifrado(actores, caso_con_nota):
    """Control positivo: sin esto, un cifrado roto pasaria por seguro."""
    notas = actores["asesor"].get(f"/api/v1/cases/{caso_con_nota}/notes").json()
    assert SECRETO in notas[0]["content"]


def test_sin_llave_las_notas_fallan_y_el_resto_del_sistema_sigue(
    monkeypatch, ruta_db, caso_asignado
):
    """Seccion 9: llave no disponible produce 503 solo en notas."""
    from dh01.interfaces.http.app import create_app
    from scripts.sesiones_demo import cliente_autenticado

    monkeypatch.delenv("DH01_NOTE_KEY", raising=False)
    app_sin_llave = create_app(f"sqlite:///{ruta_db}", seed=False)
    caso = caso_asignado["case_id"]

    assert app_sin_llave.state.container.cipher.key_id == "UNAVAILABLE"

    with cliente_autenticado(app_sin_llave, "ase.pmoreno") as asesor:
        r = asesor.post(
            f"/api/v1/cases/{caso}/notes", json={"content": "No deberia guardarse."}
        )
    assert r.status_code == 503
    assert r.json()["error"] == "DEPENDENCY_UNAVAILABLE"

    # El resto del caso sigue operable.
    with cliente_autenticado(app_sin_llave, "est.lrojas") as estudiante:
        vista = estudiante.get(f"/api/v1/cases/{caso}")
    assert vista.status_code == 200
