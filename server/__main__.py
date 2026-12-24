"""Punto de entrada para ejecutar el servidor API: ``python -m server``."""

from __future__ import annotations

import logging
import socket

from .app import create_server
from .config import ServerConfig

log = logging.getLogger("shooter.server")


def _detect_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    cfg = ServerConfig.from_env()
    srv, _ = create_server(cfg, start_in_thread=False)

    lan_ip = _detect_lan_ip()
    log.info("Motor de base de datos: %s", srv.repo.engine_name.upper())
    try:
        if srv.repo.ping():
            log.info("Conexión a la base de datos verificada correctamente.")
    except Exception as exc:
        log.warning("Aviso al comprobar la base de datos (%s). Revisa .env o ejecuta setup_mysql.py.", exc)

    log.info("Servidor API SHOOTER escuchando en http://%s:%d", cfg.api_host, srv.server_port)
    log.info("  -> Desde este PC:         http://127.0.0.1:%d", srv.server_port)
    log.info("  -> Desde tu teléfono LAN: http://%s:%d", lan_ip, srv.server_port)

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        log.info("Deteniendo servidor API...")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
