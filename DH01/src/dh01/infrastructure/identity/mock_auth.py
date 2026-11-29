import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

class MockAuth:
    def __init__(self):
        self.users = json.loads(Path(__file__).with_name("usuarios.json").read_text(encoding="utf-8"))
        self.sessions = {}

    def verify(self, username, password):
        record = self.users.get(username)
        salt = bytes.fromhex(record["salt"]) if record else bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)
        expected = bytes.fromhex(record["hash"]) if record else bytes(32)
        return hmac.compare_digest(digest, expected) and record is not None

    def create(self, username):
        token = secrets.token_urlsafe(32)
        self.sessions[token] = (username, time.monotonic() + 3600)
        return token

    def resolve(self, token):
        session = self.sessions.get(token)
        if session and session[1] > time.monotonic():
            return session[0]
        self.sessions.pop(token, None)
        return None

    def revoke(self, token):
        self.sessions.pop(token, None)
