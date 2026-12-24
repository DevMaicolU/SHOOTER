"""Cliente HTTP JSON puro (stdlib) para cuentas, partidas y leaderboard global.

No depende de drivers C ni de credenciales MySQL: seguro para empaquetar en APK.
"""

from __future__ import annotations

import json
import logging
import os
import ssl
import threading
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger(__name__)
MAX_PENDING_RUNS = 30


class ApiError(Exception):
    """Error legible para mostrar al jugador en pantalla."""

    def __init__(self, message: str, *, status_code: int = 0) -> None:
        super().__init__(message)
        self.status_code = status_code


def _build_ssl_context() -> ssl.SSLContext | None:
    """Usa el paquete de certificados ``certifi`` en Android APK si está disponible."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return None


def _read_env_api_url() -> str | None:
    env_url = os.environ.get("SHOOTER_API_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")
    env_file = config.BASE_DIR / ".env"
    if env_file.is_file():
        try:
            for raw in env_file.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line.startswith("SHOOTER_API_URL="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val.rstrip("/")
        except OSError:
            pass
    return None


class ApiClient:
    """Administra la sesión del jugador, envío de partidas y consultas del ranking."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        session_file: Path = config.SESSION_FILE,
        pending_file: Path = config.PENDING_RUNS_FILE,
        timeout: float = 30.0,
    ) -> None:
        self.session_file = session_file
        self.pending_file = pending_file
        self.timeout = timeout
        self._lock = threading.Lock()

        self.token: str | None = None
        self.user_id: int | None = None
        self.username: str | None = None
        self.cached_stats: dict[str, Any] | None = None

        saved_url = self._load_saved_session()
        resolved = base_url or _read_env_api_url() or saved_url or config.DEFAULT_API_URL
        self.base_url = resolved.rstrip("/")

    # ------------------------------------------------------------------ #
    @property
    def is_authenticated(self) -> bool:
        return bool(self.token and self.username)

    def set_base_url(self, url: str) -> None:
        clean = url.strip().rstrip("/")
        if clean and not clean.startswith(("http://", "https://")):
            clean = f"http://{clean}"
        if clean:
            self.base_url = clean
            self._save_session()

    # ------------------------------------------------------------------ #
    # Persistencia local de sesión y cola offline
    # ------------------------------------------------------------------ #
    def _load_saved_session(self) -> str | None:
        try:
            data = json.loads(self.session_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self.token = data.get("token")
                self.user_id = data.get("user_id")
                self.username = data.get("username")
                stats = data.get("stats")
                self.cached_stats = stats if isinstance(stats, dict) else None
                saved_url = data.get("api_url")
                return str(saved_url).rstrip("/") if saved_url else None
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            pass
        return None

    def _save_session(self) -> None:
        try:
            self.session_file.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "token": self.token,
                "user_id": self.user_id,
                "username": self.username,
                "stats": self.cached_stats,
                "api_url": self.base_url,
            }
            self.session_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        except OSError as exc:
            log.warning("No se pudo guardar la sesión local: %s", exc)

    def _load_pending_runs(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.pending_file.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return []

    def _save_pending_runs(self, runs: list[dict[str, Any]]) -> None:
        try:
            self.pending_file.parent.mkdir(parents=True, exist_ok=True)
            self.pending_file.write_text(
                json.dumps(runs[-MAX_PENDING_RUNS:], indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            log.warning("No se pudo guardar cola de partidas offline: %s", exc)

    def _enqueue_pending_run(self, run_payload: dict[str, Any]) -> None:
        with self._lock:
            runs = self._load_pending_runs()
            rid = run_payload.get("client_run_id")
            if not any(r.get("client_run_id") == rid for r in runs):
                runs.append(run_payload)
                self._save_pending_runs(runs)

    # ------------------------------------------------------------------ #
    # Transporte HTTP JSON (stdlib)
    # ------------------------------------------------------------------ #
    def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        auth: bool = False,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {"Accept": "application/json"}
        data_bytes: bytes | None = None
        if payload is not None:
            data_bytes = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if auth and self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
        ssl_ctx = _build_ssl_context() if url.startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ssl_ctx) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            msg = f"Error del servidor (HTTP {exc.code})."
            try:
                err_body = json.loads(exc.read().decode("utf-8"))
                if isinstance(err_body, dict) and err_body.get("error"):
                    msg = str(err_body["error"])
            except Exception:
                pass
            raise ApiError(msg, status_code=exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(
                f"No se pudo conectar al servidor ({self.base_url}). Verifica que esté encendido.",
                status_code=0,
            ) from exc

    # ------------------------------------------------------------------ #
    # Autenticación
    # ------------------------------------------------------------------ #
    def register(self, username: str, password: str) -> dict[str, Any]:
        res = self._request("POST", "/api/auth/register", {"username": username, "password": password})
        self._apply_auth_response(res)
        return res

    def login(self, username: str, password: str) -> dict[str, Any]:
        res = self._request("POST", "/api/auth/login", {"username": username, "password": password})
        self._apply_auth_response(res)
        self.flush_pending_runs()
        return res

    def _apply_auth_response(self, res: dict[str, Any]) -> None:
        user = res.get("user", {})
        self.token = str(res.get("token", "")) or None
        self.user_id = int(user["id"]) if "id" in user else None
        self.username = str(user["username"]) if "username" in user else None
        stats = res.get("stats")
        self.cached_stats = stats if isinstance(stats, dict) else None
        self._save_session()

    def restore_session(self) -> bool:
        """Valida la sesión guardada contra el servidor si hay conexión."""
        if not self.is_authenticated:
            return False
        try:
            res = self._request("GET", "/api/auth/me", auth=True)
            user = res.get("user", {})
            self.user_id = int(user.get("id", self.user_id or 0)) or self.user_id
            self.username = str(user.get("username", self.username or "")) or self.username
            stats = res.get("stats")
            if isinstance(stats, dict):
                self.cached_stats = stats
            self._save_session()
            self.flush_pending_runs()
            return True
        except ApiError as exc:
            if exc.status_code == 401:
                self.logout()
                return False
            # Si el servidor está momentáneamente caído, conservamos sesión local
            return True

    def logout(self) -> None:
        self.token = None
        self.user_id = None
        self.username = None
        self.cached_stats = None
        try:
            if self.session_file.exists():
                self.session_file.unlink()
        except OSError:
            pass

    # ------------------------------------------------------------------ #
    # Envío de partidas y Leaderboard
    # ------------------------------------------------------------------ #
    def submit_run(self, run_payload: dict[str, Any]) -> dict[str, Any]:
        if not self.is_authenticated:
            raise ApiError("Inicia sesión para guardar tu puntuación en el Leaderboard.", status_code=401)
        try:
            res = self._request("POST", "/api/runs", run_payload, auth=True)
            stats = res.get("stats")
            if isinstance(stats, dict):
                self.cached_stats = stats
                self._save_session()
            self.flush_pending_runs()
            return res
        except ApiError as exc:
            if exc.status_code == 0:
                self._enqueue_pending_run(run_payload)
            raise

    def flush_pending_runs(self) -> int:
        """Reintenta enviar partidas guardadas offline. Devuelve cuántas se sincronizaron."""
        if not self.is_authenticated:
            return 0
        with self._lock:
            pending = self._load_pending_runs()
        if not pending:
            return 0

        remaining: list[dict[str, Any]] = []
        sent = 0
        for item in pending:
            try:
                res = self._request("POST", "/api/runs", item, auth=True)
                stats = res.get("stats")
                if isinstance(stats, dict):
                    self.cached_stats = stats
                sent += 1
            except ApiError as exc:
                if exc.status_code == 0:
                    remaining.append(item)
                # Errores 4xx permanentes se descartan para no bloquear la cola
        with self._lock:
            self._save_pending_runs(remaining)
        if sent:
            self._save_session()
        return sent

    def submit_run_async(
        self,
        run_payload: dict[str, Any],
        callback: Callable[[dict[str, Any] | None, str | None], None] | None = None,
    ) -> threading.Thread:
        def _worker() -> None:
            try:
                result = self.submit_run(run_payload)
                if callback:
                    callback(result, None)
            except ApiError as exc:
                if callback:
                    callback(None, str(exc))

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return thread

    def fetch_leaderboard(self, *, limit: int = 20) -> dict[str, Any]:
        self.flush_pending_runs()
        res = self._request("GET", f"/api/leaderboard?limit={int(limit)}", auth=self.is_authenticated)
        me = res.get("me")
        if isinstance(me, dict):
            self.cached_stats = me
            self._save_session()
        return res

    def fetch_leaderboard_async(
        self,
        callback: Callable[[dict[str, Any] | None, str | None], None],
        *,
        limit: int = 20,
    ) -> threading.Thread:
        def _worker() -> None:
            try:
                data = self.fetch_leaderboard(limit=limit)
                callback(data, None)
            except ApiError as exc:
                callback(None, str(exc))

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        return thread

    def save_progress(self, level: int, score: int) -> dict[str, Any] | None:
        """Guarda el nivel actual del jugador en el servidor (checkpoint)."""
        if not self.is_authenticated:
            return None
        res = self._request(
            "POST",
            "/api/progress",
            {"level": max(1, int(level)), "score": max(0, int(score))},
            auth=True,
        )
        stats = res.get("stats")
        if isinstance(stats, dict):
            self.cached_stats = stats
            self._save_session()
        return res

    def save_progress_async(self, level: int, score: int) -> None:
        if not self.is_authenticated:
            return
        if isinstance(self.cached_stats, dict):
            self.cached_stats["current_level"] = max(1, int(level))
            self.cached_stats["current_score"] = max(0, int(score))
            self._save_session()

        def _worker() -> None:
            try:
                self.save_progress(level, score)
            except ApiError:
                pass

        threading.Thread(target=_worker, daemon=True).start()
