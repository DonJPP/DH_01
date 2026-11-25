"""Adaptador de cifrado AES-256-GCM (ADR-002).

Modifica ASM-03: el supuesto original decia "cifrado a nivel de registro de
base de datos". Aqui el cifrado ocurre en la aplicacion antes de persistir, de
modo que la base nunca recibe el texto en claro. Queda registrado en
docs/divergencias.md y pendiente de confirmar con Servicios de TI.

La llave se inyecta por variable de entorno. Si no esta disponible, las
operaciones sobre notas fallan con DependencyUnavailable y el resto del
sistema sigue operando (ver seccion 9 del documento de arquitectura).
"""

from __future__ import annotations

import base64
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from dh01.domain.shared.errors import DependencyUnavailable

NONCE_BYTES = 12
ENV_KEY = "DH01_NOTE_KEY"
ENV_KEY_ID = "DH01_NOTE_KEY_ID"


class AesGcmCipher:
    """Implementa el puerto de cifrado.

    El formato persistido es nonce || ciphertext. El `key_id` se guarda aparte
    en la fila para permitir rotacion sin releer todas las notas.
    """

    def __init__(self, key: bytes, key_id: str) -> None:
        if len(key) != 32:
            raise ValueError("La llave de notas debe ser de 32 bytes (AES-256).")
        self._aes = AESGCM(key)
        self._key_id = key_id

    @property
    def key_id(self) -> str:
        return self._key_id

    def encrypt(self, plaintext: str) -> tuple[bytes, str]:
        nonce = os.urandom(NONCE_BYTES)
        blob = self._aes.encrypt(nonce, plaintext.encode("utf-8"), None)
        return nonce + blob, self._key_id

    def decrypt(self, payload: bytes, key_id: str) -> str:
        if key_id != self._key_id:
            raise DependencyUnavailable(
                "La nota fue cifrada con una llave que no esta cargada.",
                detail={"key_id": key_id},
            )
        nonce, blob = payload[:NONCE_BYTES], payload[NONCE_BYTES:]
        try:
            return self._aes.decrypt(nonce, blob, None).decode("utf-8")
        except InvalidTag as exc:
            raise DependencyUnavailable(
                "La nota no pudo descifrarse; el dato puede estar alterado."
            ) from exc


class UnavailableCipher:
    """Se usa cuando no hay llave configurada.

    Mantiene el contrato del puerto pero rechaza toda operacion, de modo que
    el fallo sea explicito y probable (T-SEC-02) en vez de guardar texto plano
    por descuido.
    """

    key_id = "UNAVAILABLE"

    def encrypt(self, plaintext: str) -> tuple[bytes, str]:
        raise DependencyUnavailable(
            "La llave de cifrado de notas no esta disponible."
        )

    def decrypt(self, payload: bytes, key_id: str) -> str:
        raise DependencyUnavailable(
            "La llave de cifrado de notas no esta disponible."
        )


def build_cipher_from_env() -> AesGcmCipher | UnavailableCipher:
    raw = os.environ.get(ENV_KEY)
    if not raw:
        return UnavailableCipher()
    try:
        key = base64.b64decode(raw)
    except Exception:
        return UnavailableCipher()
    if len(key) != 32:
        return UnavailableCipher()
    return AesGcmCipher(key, os.environ.get(ENV_KEY_ID, "k1"))
