"""Sesiones HTTP para pruebas y evidencias con aplicaciones de demostración."""

import hashlib
import secrets

from fastapi.testclient import TestClient


def cliente_autenticado(app, sujeto: str) -> TestClient:
    """Configura una credencial efímera en esta instancia y usa el login real."""
    usuarios = app.state.auth.users
    if sujeto not in usuarios:
        raise ValueError(f"Sujeto de prueba desconocido: {sujeto}")

    password = secrets.token_urlsafe(24)
    salt = secrets.token_bytes(16)
    hash_password = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)
    original = usuarios[sujeto]
    usuarios[sujeto] = {"salt": salt.hex(), "hash": hash_password.hex()}
    cliente = TestClient(app)
    try:
        respuesta = cliente.post(
            "/api/v1/auth/login", json={"username": sujeto, "password": password}
        )
        respuesta.raise_for_status()
    except Exception:
        cliente.close()
        raise
    finally:
        usuarios[sujeto] = original
    return cliente
