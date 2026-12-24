"""Configuración del servidor API y carga segura de variables desde .env."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_ENV_PATH = BASE_DIR / ".env"
DEFAULT_SQLITE_PATH = BASE_DIR / "data" / "local_server.db"
DEFAULT_LOCAL_SECRET_PATH = BASE_DIR / "data" / "local_api_secret.key"


def _load_or_create_local_secret(path: Path = DEFAULT_LOCAL_SECRET_PATH) -> str:
    try:
        if path.is_file():
            existing = path.read_text(encoding="utf-8").strip()
            if len(existing) >= 32:
                return existing
        path.parent.mkdir(parents=True, exist_ok=True)
        generated = secrets.token_hex(32)
        path.write_text(generated, encoding="utf-8")
        return generated
    except OSError:
        return secrets.token_hex(32)


def load_dotenv(path: Path = DEFAULT_ENV_PATH) -> dict[str, str]:
    """Lee pares CLAVE=VALOR de un archivo .env sin sobrescribir variables ya exportadas."""
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            loaded[key] = value
            os.environ.setdefault(key, value)
    return loaded


@dataclass(frozen=True)
class ServerConfig:
    """Parámetros de conexión MySQL/SQLite y ajustes del servidor HTTP."""

    env: str = "development"
    db_engine: str = "mysql"  # "mysql" | "sqlite"
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "shooter_db"
    db_user: str = "shooter_app"
    db_password: str = ""
    db_ssl: bool = False
    db_ssl_verify: bool = True
    sqlite_path: Path = DEFAULT_SQLITE_PATH
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_secret: str = ""
    auth_rate_limit: int = 12
    run_rate_limit: int = 30
    password_iterations: int = 600_000

    @classmethod
    def from_env(cls, env_path: Path = DEFAULT_ENV_PATH) -> ServerConfig:
        load_dotenv(env_path)
        env_name = os.environ.get("SHOOTER_ENV", "development").strip().lower()
        secret = os.environ.get("SHOOTER_API_SECRET", "").strip()
        if not secret or secret.startswith("CAMBIAR_"):
            if env_name == "production":
                raise RuntimeError(
                    "SHOOTER_API_SECRET es obligatorio en producción (define un secreto aleatorio en .env)."
                )
            secret = _load_or_create_local_secret()

        return cls(
            env=env_name,
            db_engine=os.environ.get("SHOOTER_DB_ENGINE", "mysql").strip().lower(),
            db_host=os.environ.get("DB_HOST", "127.0.0.1").strip(),
            db_port=int(os.environ.get("DB_PORT", "3306")),
            db_name=os.environ.get("DB_NAME", "shooter_db").strip(),
            db_user=os.environ.get("DB_USER", "shooter_app").strip(),
            db_password=os.environ.get("DB_PASSWORD", ""),
            db_ssl=os.environ.get("DB_SSL", "false").strip().lower() in ("1", "true", "yes", "s"),
            db_ssl_verify=os.environ.get("DB_SSL_VERIFY", "true").strip().lower() not in ("0", "false", "no"),
            sqlite_path=Path(os.environ.get("SHOOTER_SQLITE_PATH", str(DEFAULT_SQLITE_PATH))),
            api_host=os.environ.get("SHOOTER_API_HOST", "0.0.0.0").strip(),
            api_port=int(os.environ.get("PORT") or os.environ.get("SHOOTER_API_PORT", "8000")),
            api_secret=secret,
        )
