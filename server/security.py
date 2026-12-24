"""Primitivas criptográficas y de seguridad: hashing PBKDF2, tokens firmados y rate limit."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import threading
import time
from collections import deque

DEFAULT_PBKDF2_ITERATIONS = 600_000
TOKEN_TTL_SECONDS = 14 * 24 * 3600  # 14 días


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


# --------------------------------------------------------------------------- #
# Contraseñas (PBKDF2-HMAC-SHA256 con sal aleatoria + comparación constante)
# --------------------------------------------------------------------------- #
def hash_password(password: str, iterations: int = DEFAULT_PBKDF2_ITERATIONS) -> str:
    """Devuelve un hash seguro en formato ``pbkdf2_sha256$<iters>$<salt>$<digest>``."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña contra su hash en tiempo constante."""
    try:
        scheme, iter_str, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        if iterations < 10_000:
            return False
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(digest_b64)
    except (ValueError, TypeError):
        return False

    computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(computed, expected)


# --------------------------------------------------------------------------- #
# Tokens firmados HMAC-SHA256 (sin confiar jamás en un user_id del cliente)
# --------------------------------------------------------------------------- #
def create_access_token(
    user_id: int,
    username: str,
    secret: str,
    *,
    ttl_seconds: int = TOKEN_TTL_SECONDS,
    now: float | None = None,
) -> str:
    issued_at = int(time.time() if now is None else now)
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "SHT"}, separators=(",", ":")).encode())
    payload_obj = {
        "uid": int(user_id),
        "usr": username,
        "iat": issued_at,
        "exp": issued_at + int(ttl_seconds),
    }
    payload = _b64url_encode(json.dumps(payload_obj, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_encode(sig)}"


def verify_access_token(token: str, secret: str, *, now: float | None = None) -> dict | None:
    """Valida firma HMAC y expiración del token. Devuelve el payload o ``None``."""
    try:
        header, payload_b64, sig_b64 = token.split(".", 2)
        signing_input = f"{header}.{payload_b64}".encode("ascii")
        expected_sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(provided_sig, expected_sig):
            return None
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        if not isinstance(payload, dict):
            return None
        current = time.time() if now is None else now
        if int(payload.get("exp", 0)) <= current:
            return None
        if not isinstance(payload.get("uid"), int) or not isinstance(payload.get("usr"), str):
            return None
        return payload
    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return None


# --------------------------------------------------------------------------- #
# Limitador de tasa (ventana deslizante en memoria por IP / acción)
# --------------------------------------------------------------------------- #
class SlidingWindowRateLimiter:
    """Protege endpoints sensibles contra fuerza bruta y spam de peticiones."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        self.max_requests = max(1, max_requests)
        self.window_seconds = max(1.0, window_seconds)
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str, *, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                return False
            bucket.append(ts)
            return True
