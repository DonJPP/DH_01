"""Construccion de la aplicacion FastAPI.

Es el contenedor C-API de la vista V-CONT. Monta los routers, registra el
traductor de errores de dominio y sirve la interfaz minima de demostracion.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse
from dh01.infrastructure.identity.mock_auth import MockAuth
from dh01.interfaces.http.auth import router as auth_router
from fastapi.staticfiles import StaticFiles

from dh01.domain.shared.errors import DomainError
from dh01.interfaces.http.dependencies import build_container
from dh01.interfaces.http.errors import domain_error_handler
from dh01.interfaces.http.routers import router

WEB_DIR = Path(__file__).resolve().parents[1] / "web"


def create_app(db_url: str | None = None, *, seed: bool | None = None) -> FastAPI:
    app = FastAPI(
        title="DH-01 - Sistema de Gestion de Casos de Asesoria Academica",
        version="0.3.0",
        description=(
            "Incremento de la Evaluacion 3. Datos sinteticos unicamente. "
            "Identidad, SIS y correo son adaptadores simulados."
        ),
    )

    container = build_container(db_url)
    app.state.container = container
    app.state.auth = MockAuth()
    app.include_router(auth_router)

    should_seed = (
        seed
        if seed is not None
        else os.environ.get("DH01_SEED", "1") not in {"0", "false", "False"}
    )
    if should_seed:
        from dh01.infrastructure.db.seed import seed_if_empty

        seed_if_empty(container)

    app.add_exception_handler(DomainError, domain_error_handler)
    app.include_router(router)

    @app.get("/health", tags=["operacion"])
    def health() -> dict:
        from dh01.infrastructure.crypto.aes_gcm import UnavailableCipher

        return {
            "status": "ok",
            "note_encryption": not isinstance(container.cipher, UnavailableCipher),
            "sis_available": container.sis_client.available,
            "mail_available": container.mail_gateway.available,
        }

    if WEB_DIR.exists():
        app.mount(
            "/static",
            StaticFiles(directory=str(WEB_DIR / "static")),
            name="static",
        )

        @app.get("/", include_in_schema=False)
        def index(request: Request):
            if not app.state.auth.resolve(request.cookies.get("dh01_session")):
                return RedirectResponse("/login", status_code=303)
            return FileResponse(str(WEB_DIR / "index.html"), headers={"Cache-Control": "no-store"})

        @app.get("/login", include_in_schema=False)
        def login_page():
            return FileResponse(str(WEB_DIR / "login.html"), headers={"Cache-Control": "no-store"})

    return app


app = create_app()
