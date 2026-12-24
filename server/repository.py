"""Repositorios de base de datos seguros (MySQL 8.0 en producción y SQLite para pruebas).

Todas las consultas utilizan sentencias parametrizadas (%s en MySQL, ? en SQLite)
y transacciones atómicas para evitar inyección SQL y condiciones de carrera.
"""

from __future__ import annotations

import sqlite3
import ssl
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import ServerConfig
from .security import hash_password, verify_password
from .validators import ValidatedRun

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 5


class RepositoryError(Exception):
    """Error controlado del repositorio con código HTTP sugerido."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


class ConflictError(RepositoryError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=409)


class AuthError(RepositoryError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=401)


class AuthLockedError(RepositoryError):
    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=423)


def _format_stats_row(
    *,
    user_id: int,
    username: str,
    best_score: int,
    total_score: int,
    games_played: int,
    victories: int,
    losses: int,
    restarts: int,
    total_kills: int,
    highest_level: int,
    best_combo: int,
    current_level: int = 1,
    current_score: int = 0,
    rank: int | None = None,
    total_players: int | None = None,
    points_to_next_rank: int | None = None,
) -> dict[str, Any]:
    win_rate = round((victories / games_played) * 100.0, 1) if games_played > 0 else 0.0
    data: dict[str, Any] = {
        "user_id": int(user_id),
        "username": str(username),
        "best_score": int(best_score),
        "total_score": int(total_score),
        "games_played": int(games_played),
        "victories": int(victories),
        "losses": int(losses),
        "restarts": int(restarts),
        "total_kills": int(total_kills),
        "highest_level": int(highest_level),
        "best_combo": int(best_combo),
        "current_level": max(1, int(current_level)),
        "current_score": max(0, int(current_score)),
        "win_rate": win_rate,
    }
    if rank is not None:
        data["rank"] = int(rank)
    if total_players is not None:
        data["total_players"] = int(total_players)
    if points_to_next_rank is not None:
        data["points_to_next_rank"] = int(points_to_next_rank)
    return data


# =========================================================================== #
# 1. Repositorio MySQL 8.0 (Producción / Local MySQL80 / Cloud MySQL)
# =========================================================================== #
class MySQLRepository:
    """Almacenamiento principal sobre MySQL 8.0 mediante PyMySQL parametrizado."""

    engine_name = "mysql"

    SQL_INSERT_USER = (
        "INSERT INTO users (username, password_hash) VALUES (%s, %s)"
    )
    SQL_INIT_STATS = (
        "INSERT INTO player_stats (user_id) VALUES (%s)"
    )
    SQL_SELECT_USER_BY_NAME = (
        "SELECT id, username, password_hash, failed_attempts, locked_until "
        "FROM users WHERE username = %s"
    )
    SQL_RESET_LOGIN = (
        "UPDATE users SET failed_attempts = 0, locked_until = NULL, "
        "last_login_at = UTC_TIMESTAMP() WHERE id = %s"
    )
    SQL_INCREMENT_FAIL = (
        "UPDATE users SET failed_attempts = %s, locked_until = %s WHERE id = %s"
    )
    SQL_CHECK_RUN_EXISTS = (
        "SELECT 1 FROM game_runs WHERE client_run_id = %s LIMIT 1"
    )
    SQL_INSERT_RUN = (
        "INSERT INTO game_runs "
        "(user_id, client_run_id, outcome, score, kills, level_reached, max_combo, duration_seconds) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
    )
    SQL_UPDATE_STATS = (
        "UPDATE player_stats SET "
        "best_score = GREATEST(best_score, %s), "
        "total_score = total_score + %s, "
        "games_played = games_played + 1, "
        "victories = victories + %s, "
        "losses = losses + %s, "
        "restarts = restarts + %s, "
        "total_kills = total_kills + %s, "
        "highest_level = GREATEST(highest_level, %s), "
        "best_combo = GREATEST(best_combo, %s) "
        "WHERE user_id = %s"
    )
    SQL_GET_USER_STATS = (
        "SELECT u.id, u.username, s.best_score, s.total_score, s.games_played, "
        "s.victories, s.losses, s.restarts, s.total_kills, s.highest_level, "
        "s.best_combo, s.current_level, s.current_score, s.updated_at "
        "FROM users u JOIN player_stats s ON s.user_id = u.id WHERE u.id = %s"
    )
    SQL_UPDATE_PROGRESS = (
        "UPDATE player_stats SET current_level = %s, current_score = %s WHERE user_id = %s"
    )
    SQL_COUNT_PLAYERS = "SELECT COUNT(*) FROM player_stats"
    SQL_GET_RANK = (
        "SELECT COUNT(*) + 1 FROM player_stats "
        "WHERE best_score > %s "
        "OR (best_score = %s AND victories > %s) "
        "OR (best_score = %s AND victories = %s AND updated_at < %s)"
    )
    SQL_NEXT_SCORE_ABOVE = (
        "SELECT MIN(best_score) FROM player_stats WHERE best_score > %s"
    )
    SQL_TOP_LEADERBOARD = (
        "SELECT u.id, u.username, s.best_score, s.total_score, s.games_played, "
        "s.victories, s.losses, s.restarts, s.total_kills, s.highest_level, s.best_combo "
        "FROM player_stats s JOIN users u ON u.id = s.user_id "
        "ORDER BY s.best_score DESC, s.victories DESC, s.updated_at ASC "
        "LIMIT %s"
    )

    def __init__(self, cfg: ServerConfig) -> None:
        self.cfg = cfg
        self._schema_checked = False

    def _ensure_progress_columns(self, conn) -> None:
        if self._schema_checked:
            return
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = 'player_stats'",
                (self.cfg.db_name,),
            )
            cols = {row[0] for row in cur.fetchall()}
            if "current_level" not in cols:
                cur.execute(
                    "ALTER TABLE player_stats "
                    "ADD COLUMN current_level TINYINT UNSIGNED NOT NULL DEFAULT 1"
                )
            if "current_score" not in cols:
                cur.execute(
                    "ALTER TABLE player_stats "
                    "ADD COLUMN current_score INT UNSIGNED NOT NULL DEFAULT 0"
                )
        conn.commit()
        self._schema_checked = True

    def _connect(self):
        import pymysql

        kwargs: dict[str, Any] = {
            "host": self.cfg.db_host,
            "port": self.cfg.db_port,
            "user": self.cfg.db_user,
            "password": self.cfg.db_password,
            "database": self.cfg.db_name,
            "charset": "utf8mb4",
            "autocommit": False,
            "connect_timeout": 5,
            "read_timeout": 10,
            "write_timeout": 10,
        }
        if self.cfg.db_ssl:
            ctx = ssl.create_default_context()
            if not self.cfg.db_ssl_verify:
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
            kwargs["ssl"] = ctx
        conn = pymysql.connect(**kwargs)
        if not self._schema_checked:
            self._ensure_progress_columns(conn)
        return conn

    def ping(self) -> bool:
        conn = self._connect()
        try:
            self._ensure_progress_columns(conn)
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return cur.fetchone() == (1,)
        finally:
            conn.close()

    def save_progress(self, user_id: int, level: int, score: int) -> dict[str, Any]:
        safe_level = max(1, min(20, int(level)))
        safe_score = max(0, int(score))
        conn = self._connect()
        try:
            self._ensure_progress_columns(conn)
            with conn.cursor() as cur:
                cur.execute(self.SQL_UPDATE_PROGRESS, (safe_level, safe_score, user_id))
            conn.commit()
            return self.get_user_stats(user_id)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def register_user(self, username: str, password: str) -> dict[str, Any]:
        import pymysql

        pw_hash = hash_password(password, iterations=self.cfg.password_iterations)
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                cur.execute(self.SQL_INSERT_USER, (username, pw_hash))
                user_id = int(cur.lastrowid)
                cur.execute(self.SQL_INIT_STATS, (user_id,))
            conn.commit()
            return self.get_user_stats(user_id)
        except pymysql.err.IntegrityError as exc:
            conn.rollback()
            if exc.args and exc.args[0] == 1062:
                raise ConflictError("Ese nombre de usuario ya está en uso.") from exc
            raise RepositoryError("No se pudo registrar la cuenta.", status_code=400) from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def authenticate_user(self, username: str, password: str) -> dict[str, Any]:
        conn = self._connect()
        try:
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            with conn.cursor() as cur:
                cur.execute(self.SQL_SELECT_USER_BY_NAME, (username,))
                row = cur.fetchone()
                if row is None:
                    raise AuthError("Usuario o contraseña incorrectos.")

                user_id, _uname, pw_hash, failed_attempts, locked_until = row
                if locked_until is not None and locked_until > now_utc:
                    raise AuthLockedError(
                        "Cuenta bloqueada temporalmente por varios intentos fallidos (5 min)."
                    )

                if not verify_password(password, pw_hash):
                    new_fails = int(failed_attempts) + 1
                    lock_time = (
                        now_utc + timedelta(minutes=LOCKOUT_MINUTES)
                        if new_fails >= MAX_FAILED_ATTEMPTS
                        else None
                    )
                    cur.execute(self.SQL_INCREMENT_FAIL, (new_fails, lock_time, user_id))
                    conn.commit()
                    if lock_time is not None:
                        raise AuthLockedError(
                            "Demasiados intentos fallidos. Cuenta bloqueada 5 minutos."
                        )
                    raise AuthError("Usuario o contraseña incorrectos.")

                cur.execute(self.SQL_RESET_LOGIN, (user_id,))
            conn.commit()
            return self.get_user_stats(int(user_id))
        finally:
            conn.close()

    def record_run(self, user_id: int, run: ValidatedRun) -> tuple[dict[str, Any], bool, bool]:
        """Guarda una partida. Devuelve ``(stats_con_rank, nuevo_record, duplicada)``."""
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                cur.execute(self.SQL_CHECK_RUN_EXISTS, (run.client_run_id,))
                if cur.fetchone() is not None:
                    stats = self._fetch_user_stats_cursor(cur, user_id)
                    return stats, False, True

                cur.execute(self.SQL_GET_USER_STATS, (user_id,))
                prev_row = cur.fetchone()
                if prev_row is None:
                    raise AuthError("Sesión inválida o usuario inexistente.")
                prev_best = int(prev_row[2])

                cur.execute(
                    self.SQL_INSERT_RUN,
                    (
                        user_id,
                        run.client_run_id,
                        run.outcome,
                        run.score,
                        run.kills,
                        run.level_reached,
                        run.max_combo,
                        run.duration_seconds,
                    ),
                )
                cur.execute(
                    self.SQL_UPDATE_STATS,
                    (
                        run.score,
                        run.score,
                        1 if run.outcome == "victory" else 0,
                        1 if run.outcome == "gameover" else 0,
                        1 if run.outcome == "restart" else 0,
                        run.kills,
                        run.level_reached,
                        run.max_combo,
                        user_id,
                    ),
                )
                conn.commit()
                stats = self._fetch_user_stats_cursor(cur, user_id)
                return stats, run.score > prev_best, False
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_user_stats(self, user_id: int) -> dict[str, Any]:
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                return self._fetch_user_stats_cursor(cur, user_id)
        finally:
            conn.close()

    def _fetch_user_stats_cursor(self, cur, user_id: int) -> dict[str, Any]:
        cur.execute(self.SQL_GET_USER_STATS, (user_id,))
        row = cur.fetchone()
        if row is None:
            raise AuthError("Usuario no encontrado.")
        (
            uid, uname, best_score, total_score, games_played,
            victories, losses, restarts, total_kills, highest_level,
            best_combo, current_level, current_score, updated_at,
        ) = row
        cur.execute(self.SQL_COUNT_PLAYERS)
        total_players = int(cur.fetchone()[0])
        cur.execute(
            self.SQL_GET_RANK,
            (best_score, best_score, victories, best_score, victories, updated_at),
        )
        rank = int(cur.fetchone()[0])
        cur.execute(self.SQL_NEXT_SCORE_ABOVE, (best_score,))
        next_above = cur.fetchone()[0]
        gap = max(0, int(next_above) - int(best_score)) if next_above is not None else 0

        return _format_stats_row(
            user_id=uid,
            username=uname,
            best_score=best_score,
            total_score=total_score,
            games_played=games_played,
            victories=victories,
            losses=losses,
            restarts=restarts,
            total_kills=total_kills,
            highest_level=highest_level,
            best_combo=best_combo,
            current_level=current_level,
            current_score=current_score,
            rank=rank,
            total_players=total_players,
            points_to_next_rank=gap,
        )

    def get_leaderboard(
        self,
        *,
        limit: int = 15,
        current_user_id: int | None = None,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(50, int(limit)))
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                cur.execute(self.SQL_COUNT_PLAYERS)
                total_players = int(cur.fetchone()[0])
                cur.execute(self.SQL_TOP_LEADERBOARD, (safe_limit,))
                rows = cur.fetchall()
                entries = [
                    _format_stats_row(
                        user_id=r[0],
                        username=r[1],
                        best_score=r[2],
                        total_score=r[3],
                        games_played=r[4],
                        victories=r[5],
                        losses=r[6],
                        restarts=r[7],
                        total_kills=r[8],
                        highest_level=r[9],
                        best_combo=r[10],
                        rank=idx + 1,
                    )
                    for idx, r in enumerate(rows)
                ]
                me = self._fetch_user_stats_cursor(cur, current_user_id) if current_user_id else None
                return {
                    "entries": entries,
                    "total_players": total_players,
                    "me": me,
                }
        finally:
            conn.close()


# =========================================================================== #
# 2. Repositorio SQLite (Pruebas automáticas y modo demo local sin MySQL)
# =========================================================================== #
class SQLiteRepository:
    """Espejo compatible en SQLite para pruebas automáticas y pruebas locales rápidas."""

    engine_name = "sqlite"

    def __init__(self, cfg: ServerConfig) -> None:
        self.cfg = cfg
        self.db_path: Path = cfg.sqlite_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS users (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                        password_hash TEXT NOT NULL,
                        failed_attempts INTEGER NOT NULL DEFAULT 0,
                        locked_until TEXT NULL DEFAULT NULL,
                        created_at TEXT NOT NULL DEFAULT (datetime('now')),
                        last_login_at TEXT NULL DEFAULT NULL
                    );
                    CREATE TABLE IF NOT EXISTS player_stats (
                        user_id INTEGER PRIMARY KEY,
                        best_score INTEGER NOT NULL DEFAULT 0,
                        total_score INTEGER NOT NULL DEFAULT 0,
                        games_played INTEGER NOT NULL DEFAULT 0,
                        victories INTEGER NOT NULL DEFAULT 0,
                        losses INTEGER NOT NULL DEFAULT 0,
                        restarts INTEGER NOT NULL DEFAULT 0,
                        total_kills INTEGER NOT NULL DEFAULT 0,
                        highest_level INTEGER NOT NULL DEFAULT 1,
                        best_combo INTEGER NOT NULL DEFAULT 1,
                        current_level INTEGER NOT NULL DEFAULT 1,
                        current_score INTEGER NOT NULL DEFAULT 0,
                        updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    );
                    CREATE TABLE IF NOT EXISTS game_runs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user_id INTEGER NOT NULL,
                        client_run_id TEXT NOT NULL UNIQUE,
                        outcome TEXT NOT NULL CHECK (outcome IN ('victory', 'gameover', 'restart')),
                        score INTEGER NOT NULL,
                        kills INTEGER NOT NULL DEFAULT 0,
                        level_reached INTEGER NOT NULL DEFAULT 1,
                        max_combo INTEGER NOT NULL DEFAULT 1,
                        duration_seconds REAL NOT NULL DEFAULT 0,
                        played_at TEXT NOT NULL DEFAULT (datetime('now')),
                        FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
                    );
                    """
                )
                conn.commit()
                # Migración suave si la tabla SQLite ya existía sin estas columnas
                cols = {r[1] for r in conn.execute("PRAGMA table_info(player_stats)").fetchall()}
                if "current_level" not in cols:
                    conn.execute(
                        "ALTER TABLE player_stats ADD COLUMN current_level INTEGER NOT NULL DEFAULT 1"
                    )
                if "current_score" not in cols:
                    conn.execute(
                        "ALTER TABLE player_stats ADD COLUMN current_score INTEGER NOT NULL DEFAULT 0"
                    )
                conn.commit()
            finally:
                conn.close()

    def save_progress(self, user_id: int, level: int, score: int) -> dict[str, Any]:
        safe_level = max(1, min(20, int(level)))
        safe_score = max(0, int(score))
        with self._lock:
            conn = self._connect()
            try:
                conn.execute(
                    "UPDATE player_stats SET current_level = ?, current_score = ? WHERE user_id = ?",
                    (safe_level, safe_score, user_id),
                )
                conn.commit()
                return self._fetch_user_stats_conn(conn, user_id)
            finally:
                conn.close()

    def ping(self) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                return conn.execute("SELECT 1").fetchone() == (1,)
            finally:
                conn.close()

    def register_user(self, username: str, password: str) -> dict[str, Any]:
        pw_hash = hash_password(password, iterations=self.cfg.password_iterations)
        with self._lock:
            conn = self._connect()
            try:
                cur = conn.execute(
                    "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                    (username, pw_hash),
                )
                user_id = int(cur.lastrowid)
                conn.execute("INSERT INTO player_stats (user_id) VALUES (?)", (user_id,))
                conn.commit()
                return self._fetch_user_stats_conn(conn, user_id)
            except sqlite3.IntegrityError as exc:
                conn.rollback()
                raise ConflictError("Ese nombre de usuario ya está en uso.") from exc
            finally:
                conn.close()

    def authenticate_user(self, username: str, password: str) -> dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
                row = conn.execute(
                    "SELECT id, username, password_hash, failed_attempts, locked_until "
                    "FROM users WHERE username = ?",
                    (username,),
                ).fetchone()
                if row is None:
                    raise AuthError("Usuario o contraseña incorrectos.")

                user_id, _uname, pw_hash, failed_attempts, locked_until_str = row
                if locked_until_str:
                    locked_until = datetime.fromisoformat(locked_until_str)
                    if locked_until > now_utc:
                        raise AuthLockedError(
                            "Cuenta bloqueada temporalmente por varios intentos fallidos (5 min)."
                        )

                if not verify_password(password, pw_hash):
                    new_fails = int(failed_attempts) + 1
                    lock_str = (
                        (now_utc + timedelta(minutes=LOCKOUT_MINUTES)).isoformat(sep=" ", timespec="seconds")
                        if new_fails >= MAX_FAILED_ATTEMPTS
                        else None
                    )
                    conn.execute(
                        "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                        (new_fails, lock_str, user_id),
                    )
                    conn.commit()
                    if lock_str is not None:
                        raise AuthLockedError(
                            "Demasiados intentos fallidos. Cuenta bloqueada 5 minutos."
                        )
                    raise AuthError("Usuario o contraseña incorrectos.")

                conn.execute(
                    "UPDATE users SET failed_attempts = 0, locked_until = NULL, "
                    "last_login_at = datetime('now') WHERE id = ?",
                    (user_id,),
                )
                conn.commit()
                return self._fetch_user_stats_conn(conn, int(user_id))
            finally:
                conn.close()

    def record_run(self, user_id: int, run: ValidatedRun) -> tuple[dict[str, Any], bool, bool]:
        with self._lock:
            conn = self._connect()
            try:
                exists = conn.execute(
                    "SELECT 1 FROM game_runs WHERE client_run_id = ? LIMIT 1",
                    (run.client_run_id,),
                ).fetchone()
                if exists is not None:
                    return self._fetch_user_stats_conn(conn, user_id), False, True

                prev = conn.execute(
                    "SELECT best_score FROM player_stats WHERE user_id = ?",
                    (user_id,),
                ).fetchone()
                if prev is None:
                    raise AuthError("Sesión inválida o usuario inexistente.")
                prev_best = int(prev[0])

                conn.execute(
                    "INSERT INTO game_runs "
                    "(user_id, client_run_id, outcome, score, kills, level_reached, "
                    "max_combo, duration_seconds) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        user_id,
                        run.client_run_id,
                        run.outcome,
                        run.score,
                        run.kills,
                        run.level_reached,
                        run.max_combo,
                        run.duration_seconds,
                    ),
                )
                conn.execute(
                    "UPDATE player_stats SET "
                    "best_score = MAX(best_score, ?), "
                    "total_score = total_score + ?, "
                    "games_played = games_played + 1, "
                    "victories = victories + ?, "
                    "losses = losses + ?, "
                    "restarts = restarts + ?, "
                    "total_kills = total_kills + ?, "
                    "highest_level = MAX(highest_level, ?), "
                    "best_combo = MAX(best_combo, ?), "
                    "updated_at = datetime('now') "
                    "WHERE user_id = ?",
                    (
                        run.score,
                        run.score,
                        1 if run.outcome == "victory" else 0,
                        1 if run.outcome == "gameover" else 0,
                        1 if run.outcome == "restart" else 0,
                        run.kills,
                        run.level_reached,
                        run.max_combo,
                        user_id,
                    ),
                )
                conn.commit()
                stats = self._fetch_user_stats_conn(conn, user_id)
                return stats, run.score > prev_best, False
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def get_user_stats(self, user_id: int) -> dict[str, Any]:
        with self._lock:
            conn = self._connect()
            try:
                return self._fetch_user_stats_conn(conn, user_id)
            finally:
                conn.close()

    def _fetch_user_stats_conn(self, conn: sqlite3.Connection, user_id: int) -> dict[str, Any]:
        row = conn.execute(
            "SELECT u.id, u.username, s.best_score, s.total_score, s.games_played, "
            "s.victories, s.losses, s.restarts, s.total_kills, s.highest_level, "
            "s.best_combo, s.current_level, s.current_score, s.updated_at "
            "FROM users u JOIN player_stats s ON s.user_id = u.id WHERE u.id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            raise AuthError("Usuario no encontrado.")
        (
            uid, uname, best_score, total_score, games_played,
            victories, losses, restarts, total_kills, highest_level,
            best_combo, current_level, current_score, updated_at,
        ) = row
        total_players = int(conn.execute("SELECT COUNT(*) FROM player_stats").fetchone()[0])
        rank = int(
            conn.execute(
                "SELECT COUNT(*) + 1 FROM player_stats "
                "WHERE best_score > ? "
                "OR (best_score = ? AND victories > ?) "
                "OR (best_score = ? AND victories = ? AND updated_at < ?)",
                (best_score, best_score, victories, best_score, victories, updated_at),
            ).fetchone()[0]
        )
        next_above = conn.execute(
            "SELECT MIN(best_score) FROM player_stats WHERE best_score > ?",
            (best_score,),
        ).fetchone()[0]
        gap = max(0, int(next_above) - int(best_score)) if next_above is not None else 0

        return _format_stats_row(
            user_id=uid,
            username=uname,
            best_score=best_score,
            total_score=total_score,
            games_played=games_played,
            victories=victories,
            losses=losses,
            restarts=restarts,
            total_kills=total_kills,
            highest_level=highest_level,
            best_combo=best_combo,
            current_level=current_level,
            current_score=current_score,
            rank=rank,
            total_players=total_players,
            points_to_next_rank=gap,
        )

    def get_leaderboard(
        self,
        *,
        limit: int = 15,
        current_user_id: int | None = None,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(50, int(limit)))
        with self._lock:
            conn = self._connect()
            try:
                total_players = int(conn.execute("SELECT COUNT(*) FROM player_stats").fetchone()[0])
                rows = conn.execute(
                    "SELECT u.id, u.username, s.best_score, s.total_score, s.games_played, "
                    "s.victories, s.losses, s.restarts, s.total_kills, s.highest_level, s.best_combo "
                    "FROM player_stats s JOIN users u ON u.id = s.user_id "
                    "ORDER BY s.best_score DESC, s.victories DESC, s.updated_at ASC "
                    "LIMIT ?",
                    (safe_limit,),
                ).fetchall()
                entries = [
                    _format_stats_row(
                        user_id=r[0],
                        username=r[1],
                        best_score=r[2],
                        total_score=r[3],
                        games_played=r[4],
                        victories=r[5],
                        losses=r[6],
                        restarts=r[7],
                        total_kills=r[8],
                        highest_level=r[9],
                        best_combo=r[10],
                        rank=idx + 1,
                    )
                    for idx, r in enumerate(rows)
                ]
                me = self._fetch_user_stats_conn(conn, current_user_id) if current_user_id else None
                return {
                    "entries": entries,
                    "total_players": total_players,
                    "me": me,
                }
            finally:
                conn.close()


def create_repository(cfg: ServerConfig) -> MySQLRepository | SQLiteRepository:
    if cfg.db_engine == "sqlite":
        return SQLiteRepository(cfg)
    return MySQLRepository(cfg)
