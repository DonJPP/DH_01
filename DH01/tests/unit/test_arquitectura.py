"""T-ARCH-01 - reglas de dependencia entre capas.

Esta prueba es la que mantiene honesta a la arquitectura: si alguien importa
SQLAlchemy dentro del dominio, falla aqui y no en una revision manual.

Las reglas son las de ADR-001:
  domain        -> no importa nada de la aplicacion, infraestructura, HTTP ni SQL
  application   -> no importa FastAPI
  interfaces    -> es la unica capa que puede nombrar FastAPI
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "dh01"

PROHIBIDO_EN_DOMINIO = ("sqlalchemy", "fastapi", "pydantic", "dh01.infrastructure",
                        "dh01.interfaces", "dh01.application")
PROHIBIDO_EN_APLICACION = ("fastapi",)


def importaciones(archivo: Path) -> list[str]:
    arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    nombres: list[str] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Import):
            nombres.extend(alias.name for alias in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.append(nodo.module)
    return nombres


def archivos(capa: str) -> list[Path]:
    return sorted((SRC / capa).rglob("*.py"))


@pytest.mark.parametrize("archivo", archivos("domain"), ids=lambda p: p.name)
def test_el_dominio_no_depende_de_frameworks_ni_de_otras_capas(archivo):
    encontrados = [
        imp
        for imp in importaciones(archivo)
        if any(imp.startswith(pref) for pref in PROHIBIDO_EN_DOMINIO)
    ]
    assert not encontrados, (
        f"{archivo.relative_to(SRC)} importa {encontrados}; el dominio debe "
        "permanecer independiente de frameworks y de las demas capas."
    )


@pytest.mark.parametrize("archivo", archivos("application"), ids=lambda p: p.name)
def test_la_aplicacion_no_depende_del_framework_web(archivo):
    encontrados = [
        imp
        for imp in importaciones(archivo)
        if any(imp.startswith(pref) for pref in PROHIBIDO_EN_APLICACION)
    ]
    assert not encontrados, (
        f"{archivo.relative_to(SRC)} importa {encontrados}; FastAPI solo puede "
        "aparecer en la capa de interfaces."
    )


def test_los_modulos_de_v_comp_existen_como_paquetes():
    """La estructura de carpetas debe corresponder a la vista de componentes."""
    esperados = [
        "domain/case", "domain/assignment", "domain/notes", "domain/followup",
        "application/cases", "application/assignment", "application/notes",
        "application/followup", "application/notifications", "application/reports",
        "application/authz",
        "infrastructure/db", "infrastructure/crypto", "infrastructure/sis",
        "infrastructure/identity", "infrastructure/mail",
        "interfaces/http", "worker",
    ]
    faltantes = [ruta for ruta in esperados if not (SRC / ruta).is_dir()]
    assert not faltantes, f"Faltan paquetes declarados en V-COMP: {faltantes}"
