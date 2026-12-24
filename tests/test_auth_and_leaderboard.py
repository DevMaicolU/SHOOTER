"""Pruebas de seguridad BD/API, autenticación, anti-trampas y Leaderboard global."""

from __future__ import annotations

import uuid
from pathlib import Path

import pygame
import pytest

from server.app import create_server
from server.config import ServerConfig
from server.repository import MySQLRepository
from server.security import (
    SlidingWindowRateLimiter,
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)
from shooter.game import Game
from shooter.network import ApiClient, ApiError
from shooter.scenes import AuthScene, GameplayScene, LeaderboardScene, MenuScene


@pytest.fixture
def live_api(tmp_path):
    """Levanta un ShooterAPIServer real en puerto efímero sobre SQLite temporal."""
    cfg = ServerConfig(
        db_engine="sqlite",
        sqlite_path=tmp_path / "server_test.db",
        api_host="127.0.0.1",
        api_port=0,
        api_secret="a" * 64,
        auth_rate_limit=25,
        run_rate_limit=40,
        password_iterations=20_000,  # más rápido en pruebas, mismo algoritmo PBKDF2-SHA256
    )
    srv, thread = create_server(cfg, start_in_thread=True)
    url = f"http://127.0.0.1:{srv.server_port}"
    yield url, tmp_path, srv
    srv.shutdown()
    srv.server_close()
    if thread is not None:
        thread.join(timeout=2.0)


def make_client(url: str, tmp_path: Path, name: str = "p1") -> ApiClient:
    return ApiClient(
        base_url=url,
        session_file=tmp_path / f"{name}_session.json",
        pending_file=tmp_path / f"{name}_pending.json",
    )


# --------------------------------------------------------------------------- #
# 1. Criptografía, tokens y esquema MySQL
# --------------------------------------------------------------------------- #
def test_password_hashing_uses_unique_salt_and_constant_time_check():
    h1 = hash_password("Secreta123", iterations=20_000)
    h2 = hash_password("Secreta123", iterations=20_000)
    assert h1.startswith("pbkdf2_sha256$20000$")
    assert h1 != h2  # sal única por cuenta
    assert "Secreta123" not in h1
    assert verify_password("Secreta123", h1) is True
    assert verify_password("OtraClave9", h1) is False
    assert verify_password("Secreta123", "hash_corrupto") is False


def test_access_token_signing_tamper_and_expiry():
    secret = "super_secreto_de_prueba_64_chars_" + "x" * 32
    tok = create_access_token(42, "PilotoX", secret, ttl_seconds=60, now=1000)
    payload = verify_access_token(tok, secret, now=1010)
    assert payload is not None
    assert payload["uid"] == 42
    assert payload["usr"] == "PilotoX"

    # Token manipulado o con otro secreto o expirado -> rechazado
    tampered = tok[:-4] + "AAAA"
    assert verify_access_token(tampered, secret, now=1010) is None
    assert verify_access_token(tok, "otro_secreto", now=1010) is None
    assert verify_access_token(tok, secret, now=1061) is None


def test_mysql_schema_and_parameterized_queries():
    schema_file = Path(__file__).resolve().parent.parent / "database" / "schema.sql"
    sql = schema_file.read_text(encoding="utf-8")
    for required in (
        "CREATE DATABASE IF NOT EXISTS shooter_db",
        "CREATE TABLE IF NOT EXISTS users",
        "CREATE TABLE IF NOT EXISTS player_stats",
        "CREATE TABLE IF NOT EXISTS game_runs",
        "FOREIGN KEY (user_id)",
        "UNIQUE KEY uq_users_username",
        "UNIQUE KEY uq_game_runs_client_id",
        "idx_leaderboard_rank",
    ):
        assert required in sql

    # Verificar que todas las consultas parametrizadas de MySQLRepository usan %s (sin f-strings)
    for attr in dir(MySQLRepository):
        if attr.startswith("SQL_"):
            query = getattr(MySQLRepository, attr)
            assert isinstance(query, str)
            assert "{" not in query and "}" not in query


# --------------------------------------------------------------------------- #
# 2. Seguridad del servidor: SQLi, fuerza bruta, rate limit y anti-trampas
# --------------------------------------------------------------------------- #
def test_sqli_and_weak_credentials_are_rejected(live_api):
    url, tmp_path, _ = live_api
    client = make_client(url, tmp_path, "sqli")

    for bad_user in ("admin' OR '1'='1", "a'; DROP TABLE users;--", "ab", "con espacios"):
        with pytest.raises(ApiError) as exc:
            client.register(bad_user, "Clave123")
        assert exc.value.status_code == 400

    for bad_pwd in ("12345", "sololetras", "12345678"):
        with pytest.raises(ApiError) as exc:
            client.register("PilotoSeguro", bad_pwd)
        assert exc.value.status_code == 400


def test_bruteforce_lockout_and_rate_limiter(live_api):
    url, tmp_path, _ = live_api
    client = make_client(url, tmp_path, "lock")
    client.register("Guardia01", "ClaveSegura1")
    client.logout()

    # 4 fallos -> 401, 5to fallo -> 423 (cuenta bloqueada)
    for _ in range(4):
        with pytest.raises(ApiError) as exc:
            client.login("Guardia01", "Incorrecta9")
        assert exc.value.status_code == 401

    with pytest.raises(ApiError) as exc:
        client.login("Guardia01", "Incorrecta9")
    assert exc.value.status_code == 423

    # Incluso con la contraseña correcta sigue bloqueada temporalmente
    with pytest.raises(ApiError) as exc:
        client.login("Guardia01", "ClaveSegura1")
    assert exc.value.status_code == 423

    # Prueba unitaria del limitador de tasa
    limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60.0)
    assert limiter.allow("ip1", now=1.0) is True
    assert limiter.allow("ip1", now=2.0) is True
    assert limiter.allow("ip1", now=3.0) is True
    assert limiter.allow("ip1", now=4.0) is False
    assert limiter.allow("ip1", now=65.0) is True


def test_anticheat_and_replay_idempotency(live_api):
    url, tmp_path, _ = live_api
    client = make_client(url, tmp_path, "ac")
    client.register("PilotoClean", "Clave123")

    # Puntuación imposible -> 422
    with pytest.raises(ApiError) as exc:
        client.submit_run({
            "client_run_id": str(uuid.uuid4()),
            "outcome": "gameover",
            "score": 999999,
            "kills": 2,
            "level_reached": 1,
            "max_combo": 1,
            "duration_seconds": 5.0,
        })
    assert exc.value.status_code == 422

    # Replay del mismo client_run_id -> idempotente (no duplica games_played)
    run_id = str(uuid.uuid4())
    valid_run = {
        "client_run_id": run_id,
        "outcome": "gameover",
        "score": 60,
        "kills": 15,
        "level_reached": 2,
        "max_combo": 3,
        "duration_seconds": 35.0,
    }
    res1 = client.submit_run(valid_run)
    assert res1["duplicate"] is False
    assert res1["stats"]["games_played"] == 1

    res2 = client.submit_run(valid_run)
    assert res2["duplicate"] is True
    assert res2["stats"]["games_played"] == 1


# --------------------------------------------------------------------------- #
# 3. Flujo completo de juego: AuthScene -> Derrota, Reinicio, Victoria -> Leaderboard
# --------------------------------------------------------------------------- #
def test_full_auth_gameplay_and_leaderboard_comparison(live_api):
    url, tmp_path, _ = live_api

    # Jugador 1: crea cuenta y gana la campaña con 360 puntos
    c1 = make_client(url, tmp_path, "p1")
    c1.register("CapitanAlfa", "Alfa1234")
    c1.submit_run({
        "client_run_id": str(uuid.uuid4()),
        "outcome": "victory",
        "score": 360,
        "kills": 140,
        "level_reached": 7,
        "max_combo": 5,
        "duration_seconds": 240.0,
    })

    # Jugador 2: abre el juego con require_auth=True -> debe empezar en AuthScene
    c2 = make_client(url, tmp_path, "p2")
    game = Game(mobile=True, require_auth=True, api_client=c2)
    assert isinstance(game.scene, AuthScene)

    # Registrar mediante los controles de AuthScene
    game.scene.mode = "register"
    game.scene.username = "PilotoBeta"
    game.scene.password = "Beta5678"
    game.scene._submit()
    assert isinstance(game.scene, MenuScene)
    assert game.api.is_authenticated
    assert game.api.username == "PilotoBeta"

    # 1) Pierde en Nivel 2
    game.start_new_run(1)
    game.update_run_progress(kills_delta=18, combo=3, level_number=2)
    game.finish_run("gameover", 55, 2, blocking=True)

    # 2) Reinicia a mitad de partida en Nivel 3
    scene = GameplayScene(game, level_index=2, score=0)
    game.change_scene(scene)
    scene.kills = 5
    scene.score = 18
    game.update_run_progress(kills_delta=5, combo=2, level_number=3)
    game.finish_run("restart", 18, 3, blocking=True)

    # 3) Gana el juego completo en Nivel 7 con 290 puntos
    game.start_new_run(1)
    game.update_run_progress(kills_delta=110, combo=4, level_number=7)
    game.finish_run("victory", 290, 7, blocking=True)

    # Verificar Leaderboard y comparación de estadísticas
    lb = c2.fetch_leaderboard(limit=10)
    assert lb["total_players"] == 2
    assert [e["username"] for e in lb["entries"]] == ["CapitanAlfa", "PilotoBeta"]

    me = lb["me"]
    assert me["rank"] == 2
    assert me["best_score"] == 290
    assert me["games_played"] == 3
    assert me["victories"] == 1
    assert me["losses"] == 1
    assert me["restarts"] == 1
    assert me["points_to_next_rank"] == 70  # 360 - 290

    # Renderizar LeaderboardScene tanto en teléfono como en PC sin errores
    lb_scene = LeaderboardScene(game)
    game.change_scene(lb_scene)
    for _ in range(15):
        game.step(1 / 60)
    game.resize_window((800, 600))
    game.step(1 / 60)

    # Restaurar pantalla 800x600 para pruebas posteriores
    pygame.display.set_mode((800, 600))


def test_auth_scene_does_not_duplicate_letters_on_keydown_plus_textinput(live_api):
    url, tmp_path, _ = live_api
    client = make_client(url, tmp_path, "typing")
    game = Game(require_auth=True, api_client=client)
    assert isinstance(game.scene, AuthScene)

    # SDL2 emite KEYDOWN (con unicode) y TEXTINPUT para la misma pulsación de tecla
    for ch in "M41C0L":
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0, unicode=ch, scancode=0))
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=ch))
        game.step(1 / 60)

    assert game.scene.username == "M41C0L"


def test_ensure_local_server_autostarts_automatically(tmp_path):
    import socket

    from server.app import ensure_local_server

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        free_port = s.getsockname()[1]

    cfg = ServerConfig(
        db_engine="mysql",
        db_password="",  # sin clave configurada -> cae automáticamente a BD local
        sqlite_path=tmp_path / "auto.db",
        api_secret="k" * 64,
        password_iterations=20_000,
    )
    url = f"http://127.0.0.1:{free_port}"
    srv = ensure_local_server(url, cfg=cfg)
    assert srv is not None
    try:
        client = make_client(url, tmp_path, "auto")
        res = client.register("AutoUser1", "Clave123")
        assert res["user"]["username"] == "AutoUser1"
        # Segunda llamada cuando ya está corriendo devuelve None
        assert ensure_local_server(url, cfg=cfg) is None
    finally:
        srv.shutdown()
        srv.server_close()


def test_per_player_level_checkpoint_persists_and_isolates_accounts(live_api, monkeypatch):
    from shooter import config as cfg_mod

    url, tmp_path, _ = live_api
    monkeypatch.setattr(cfg_mod, "PROGRESS_FILE", tmp_path / "progress.json")

    # Jugador A llega al Nivel 3 con 65 pts, pierde y vuelve al menú
    c_a = make_client(url, tmp_path, "player_a")
    c_a.register("PilotoA", "ClaveA123")
    game_a = Game(api_client=c_a)
    game_a.save_campaign_progress(2, 65, blocking=True)  # índice 2 = Nivel 3
    game_a.change_scene(MenuScene(game_a))

    play_btn = next(b for b in game_a.scene.buttons if b.action == "play")
    assert "NIVEL 3" in play_btn.label
    assert any(b.action == "new_game" for b in game_a.scene.buttons)

    # Continuar abre exactamente en el Nivel 3 con 65 pts
    game_a.scene._start_game()
    assert isinstance(game_a.scene, GameplayScene)
    assert game_a.scene.level.number == 3
    assert game_a.scene.score == 65

    # Jugador B tiene su propio progreso independiente (Nivel 1 -> "JUGAR")
    c_b = make_client(url, tmp_path, "player_b")
    c_b.register("PilotoB", "ClaveB123")
    game_b = Game(api_client=c_b)
    play_b = next(b for b in game_b.scene.buttons if b.action == "play")
    assert play_b.label == "JUGAR"
    assert not any(b.action == "new_game" for b in game_b.scene.buttons)

    # Jugador A inicia sesión en otro dispositivo (sin progress.json local) -> recupera Nivel 3 de la nube
    monkeypatch.setattr(cfg_mod, "PROGRESS_FILE", tmp_path / "other_device_progress.json")
    c_a2 = make_client(url, tmp_path, "player_a_phone2")
    c_a2.login("PilotoA", "ClaveA123")
    game_a2 = Game(api_client=c_a2)
    assert game_a2.get_saved_progress() == (2, 65)

    # Nueva partida reinicia al Nivel 1
    game_a2.scene._start_new_game()
    assert isinstance(game_a2.scene, GameplayScene)
    assert game_a2.scene.level.number == 1
    assert game_a2.scene.score == 0
