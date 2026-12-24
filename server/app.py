"""Servidor HTTP JSON multihilo para autenticación, partidas y leaderboard global."""

from __future__ import annotations

import json
import logging
import socket
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .config import ServerConfig
from .repository import MySQLRepository, RepositoryError, SQLiteRepository, create_repository
from .security import SlidingWindowRateLimiter, create_access_token, verify_access_token
from .validators import ValidationError, validate_credentials, validate_run_payload

log = logging.getLogger(__name__)
MAX_BODY_BYTES = 16_384


class ShooterAPIServer(ThreadingHTTPServer):
    """Servidor HTTP con repositorio de BD, secreto HMAC y limitadores de tasa."""

    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        cfg: ServerConfig,
        repo: MySQLRepository | SQLiteRepository | None = None,
    ) -> None:
        self.cfg = cfg
        self.repo = repo or create_repository(cfg)
        self.auth_limiter = SlidingWindowRateLimiter(cfg.auth_rate_limit, window_seconds=60.0)
        self.run_limiter = SlidingWindowRateLimiter(cfg.run_rate_limit, window_seconds=60.0)
        super().__init__(server_address, _APIRequestHandler)


class _APIRequestHandler(BaseHTTPRequestHandler):
    server: ShooterAPIServer

    def log_message(self, format: str, *args: Any) -> None:
        log.info("%s - %s", self.address_string(), format % args)

    # ------------------------------------------------------------------ #
    # Utilidades HTTP seguras
    # ------------------------------------------------------------------ #
    def _client_ip(self) -> str:
        forwarded = self.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return self.client_address[0]

    def _send_json(self, status_code: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        length_str = self.headers.get("Content-Length", "0")
        try:
            length = int(length_str)
        except ValueError as exc:
            raise ValidationError("Cabecera Content-Length inválida.") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValidationError("Solicitud demasiado grande.", status_code=413)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValidationError("JSON mal formado.") from exc
        if not isinstance(data, dict):
            raise ValidationError("El cuerpo JSON debe ser un objeto.")
        return data

    def _get_auth_payload(self, *, required: bool = True) -> dict[str, Any] | None:
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            if required:
                raise RepositoryError("Inicia sesión para continuar.", status_code=401)
            return None
        token = header[7:].strip()
        payload = verify_access_token(token, self.server.cfg.api_secret)
        if payload is None:
            if required:
                raise RepositoryError("Sesión inválida o expirada. Vuelve a iniciar sesión.", status_code=401)
            return None
        return payload

    # ------------------------------------------------------------------ #
    # Rutas HTTP
    # ------------------------------------------------------------------ #
    def do_OPTIONS(self) -> None:  # noqa: N802
        self._send_json(204, {})

    def do_HEAD(self) -> None:  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if path == "/":
                self._send_json(200, {"service": "shooter-api", "status": "ok"})
                return

            if path == "/api/health":
                ok = self.server.repo.ping()
                self._send_json(200 if ok else 503, {"status": "ok" if ok else "error",
                                                     "engine": self.server.repo.engine_name})
                return

            if path == "/api/auth/me":
                auth = self._get_auth_payload(required=True)
                assert auth is not None
                stats = self.server.repo.get_user_stats(auth["uid"])
                self._send_json(200, {
                    "user": {"id": stats["user_id"], "username": stats["username"]},
                    "stats": stats,
                })
                return

            if path == "/api/leaderboard":
                qs = parse_qs(parsed.query)
                try:
                    limit = int(qs.get("limit", ["15"])[0])
                except ValueError:
                    limit = 15
                auth = self._get_auth_payload(required=False)
                uid = auth["uid"] if auth is not None else None
                board = self.server.repo.get_leaderboard(limit=limit, current_user_id=uid)
                self._send_json(200, board)
                return

            self._send_json(404, {"error": "Ruta no encontrada."})
        except (ValidationError, RepositoryError) as exc:
            self._send_json(exc.status_code, {"error": str(exc)})
        except Exception:
            log.exception("Error interno procesando GET %s", path)
            self._send_json(500, {"error": "Error interno del servidor."})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        ip = self._client_ip()
        try:
            if path in ("/api/auth/register", "/api/auth/login"):
                if not self.server.auth_limiter.allow(f"auth:{ip}"):
                    self._send_json(429, {"error": "Demasiadas peticiones. Espera un minuto."})
                    return
                body = self._read_json_body()
                username, password = validate_credentials(body.get("username"), body.get("password"))
                if path == "/api/auth/register":
                    stats = self.server.repo.register_user(username, password)
                    status = 201
                else:
                    stats = self.server.repo.authenticate_user(username, password)
                    status = 200
                token = create_access_token(stats["user_id"], stats["username"], self.server.cfg.api_secret)
                self._send_json(status, {
                    "token": token,
                    "user": {"id": stats["user_id"], "username": stats["username"]},
                    "stats": stats,
                })
                return

            if path == "/api/runs":
                if not self.server.run_limiter.allow(f"runs:{ip}"):
                    self._send_json(429, {"error": "Demasiados envíos seguidos. Intenta en unos segundos."})
                    return
                auth = self._get_auth_payload(required=True)
                assert auth is not None
                body = self._read_json_body()
                run = validate_run_payload(body)
                stats, new_best, duplicate = self.server.repo.record_run(auth["uid"], run)
                self._send_json(200 if duplicate else 201, {
                    "stats": stats,
                    "new_personal_best": new_best,
                    "duplicate": duplicate,
                })
                return

            if path == "/api/progress":
                auth = self._get_auth_payload(required=True)
                assert auth is not None
                body = self._read_json_body()
                try:
                    level = int(body.get("level", 1))
                    score = int(body.get("score", 0))
                except (TypeError, ValueError) as exc:
                    raise ValidationError("Nivel o puntuación de progreso inválidos.") from exc
                if not (1 <= level <= 20) or score < 0 or score > 500_000:
                    raise ValidationError("Valores de progreso fuera de rango.", status_code=422)
                stats = self.server.repo.save_progress(auth["uid"], level, score)
                self._send_json(200, {"stats": stats})
                return

            self._send_json(404, {"error": "Ruta no encontrada."})
        except (ValidationError, RepositoryError) as exc:
            self._send_json(exc.status_code, {"error": str(exc)})
        except Exception:
            log.exception("Error interno procesando POST %s", path)
            self._send_json(500, {"error": "Error interno del servidor."})


def create_server(
    cfg: ServerConfig,
    *,
    start_in_thread: bool = False,
) -> tuple[ShooterAPIServer, threading.Thread | None]:
    """Crea una instancia de :class:`ShooterAPIServer` (opcionalmente en un hilo)."""
    srv = ShooterAPIServer((cfg.api_host, cfg.api_port), cfg)
    thread: threading.Thread | None = None
    if start_in_thread:
        thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
    return srv, thread


def _port_is_open(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_local_server(
    base_url: str,
    *,
    cfg: ServerConfig | None = None,
) -> ShooterAPIServer | None:
    """Inicia automáticamente el servidor API en segundo plano si ``base_url`` es local.

    - Si ``base_url`` apunta a un servidor remoto/nube, no hace nada.
    - Si ya hay un servidor escuchando en ese puerto local, lo reutiliza.
    - Si MySQL está configurado en ``.env`` y responde, usa MySQL 8.0; si aún no se
      configuró MySQL, arranca automáticamente con la base local SQLite para que el
      juego funcione al instante sin configuraciones manuales.
    """
    parsed = urlparse(base_url)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost"):
        return None

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if _port_is_open("127.0.0.1", port):
        return None

    server_cfg = cfg or ServerConfig.from_env()
    server_cfg = replace(server_cfg, api_host="127.0.0.1", api_port=port)

    if server_cfg.db_engine == "mysql":
        has_pwd = bool(server_cfg.db_password and not server_cfg.db_password.startswith("CAMBIAR_"))
        mysql_ok = False
        if has_pwd:
            try:
                mysql_ok = MySQLRepository(server_cfg).ping()
            except Exception as exc:
                log.info("MySQL local no disponible todavía (%s); usando BD local automática.", exc)
        if not mysql_ok:
            server_cfg = replace(server_cfg, db_engine="sqlite")

    try:
        srv, _ = create_server(server_cfg, start_in_thread=True)
        log.info(
            "Servidor API local iniciado automáticamente en http://127.0.0.1:%d (motor: %s)",
            srv.server_port,
            srv.repo.engine_name.upper(),
        )
        return srv
    except OSError as exc:
        log.warning("No se pudo auto-iniciar el servidor local en el puerto %d: %s", port, exc)
        return None
