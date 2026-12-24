"""Asistente seguro para inicializar MySQL 8.0, crear usuario restringido y generar .env.

Uso:
    python scripts/setup_mysql.py
"""

from __future__ import annotations

import getpass
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"
ENV_PATH = BASE_DIR / ".env"


def _split_sql_statements(sql_text: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    for raw_line in sql_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("--"):
            continue
        current.append(raw_line)
        if line.endswith(";"):
            stmt = "\n".join(current).strip().rstrip(";").strip()
            if stmt:
                statements.append(stmt)
            current = []
    if current:
        stmt = "\n".join(current).strip().rstrip(";").strip()
        if stmt:
            statements.append(stmt)
    return statements


def main() -> None:
    try:
        import pymysql
    except ImportError:
        print("Error: instala las dependencias del servidor primero:")
        print("    pip install -r requirements-server.txt")
        sys.exit(1)

    print("=== Configuración Segura de MySQL 8.0 para SHOOTER ===")
    host = input("Host MySQL [127.0.0.1]: ").strip() or "127.0.0.1"
    port_raw = input("Puerto MySQL [3306]: ").strip() or "3306"
    port = int(port_raw)
    admin_user = input("Usuario administrador MySQL [root]: ").strip() or "root"
    admin_password = getpass.getpass(f"Contraseña de '{admin_user}' (oculta): ")
    app_user = input("Usuario restringido para el API [shooter_app]: ").strip() or "shooter_app"
    app_host = input("Host permitido para usuario API [localhost o %] [%]: ").strip() or "%"
    use_ssl = input("¿Usar SSL/TLS para MySQL en la nube? [s/N]: ").strip().lower() == "s"

    ssl_kwargs = {"ssl": {"ssl": {}}} if use_ssl else {}
    app_password = secrets.token_urlsafe(24)
    api_secret = secrets.token_hex(32)

    print("\n1. Conectando a MySQL y aplicando database/schema.sql...")
    conn = pymysql.connect(
        host=host,
        port=port,
        user=admin_user,
        password=admin_password,
        charset="utf8mb4",
        autocommit=True,
        **ssl_kwargs,
    )
    try:
        statements = _split_sql_statements(SCHEMA_PATH.read_text(encoding="utf-8"))
        with conn.cursor() as cur:
            for stmt in statements:
                cur.execute(stmt)

            print(f"2. Creando usuario de mínimos privilegios '{app_user}'@'{app_host}'...")
            cur.execute(
                "CREATE USER IF NOT EXISTS %s@%s IDENTIFIED BY %s",
                (app_user, app_host, app_password),
            )
            cur.execute(
                "ALTER USER %s@%s IDENTIFIED BY %s",
                (app_user, app_host, app_password),
            )
            cur.execute("REVOKE ALL PRIVILEGES, GRANT OPTION FROM %s@%s", (app_user, app_host))
            cur.execute(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON shooter_db.* TO %s@%s",
                (app_user, app_host),
            )
            cur.execute("FLUSH PRIVILEGES")
    finally:
        conn.close()

    print("3. Verificando conexión con el usuario restringido...")
    verify_conn = pymysql.connect(
        host=host,
        port=port,
        user=app_user,
        password=app_password,
        database="shooter_db",
        charset="utf8mb4",
        **ssl_kwargs,
    )
    try:
        with verify_conn.cursor() as cur:
            cur.execute("SELECT 1")
            assert cur.fetchone() == (1,)
    finally:
        verify_conn.close()

    env_content = (
        "# Generado automáticamente por scripts/setup_mysql.py\n"
        "SHOOTER_ENV=development\n"
        "SHOOTER_DB_ENGINE=mysql\n"
        f"DB_HOST={host}\n"
        f"DB_PORT={port}\n"
        "DB_NAME=shooter_db\n"
        f"DB_USER={app_user}\n"
        f"DB_PASSWORD={app_password}\n"
        f"DB_SSL={'true' if use_ssl else 'false'}\n"
        "SHOOTER_API_HOST=0.0.0.0\n"
        "SHOOTER_API_PORT=8000\n"
        f"SHOOTER_API_SECRET={api_secret}\n"
        "SHOOTER_API_URL=http://127.0.0.1:8000\n"
    )
    ENV_PATH.write_text(env_content, encoding="utf-8")
    print(f"\nListo. Base de datos 'shooter_db' creada y credenciales guardadas en: {ENV_PATH}")
    print("Inicia el servidor API con:  python -m server")


if __name__ == "__main__":
    main()
