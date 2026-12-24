"""Configuración común de pytest: pygame sin ventana ni audio reales."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pygame  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def pygame_session():
    pygame.init()
    pygame.display.set_mode((800, 600))
    yield
    pygame.quit()


@pytest.fixture
def bounds() -> pygame.Rect:
    return pygame.Rect(0, 0, 800, 600)


@pytest.fixture
def game(tmp_path, monkeypatch):
    """Instancia de ``Game`` que guarda el récord en una carpeta temporal."""
    from shooter import config, highscore
    from shooter import game as game_module

    hs_file = tmp_path / "highscore.json"
    monkeypatch.setattr(config, "HIGHSCORE_FILE", hs_file)
    monkeypatch.setattr(config, "SESSION_FILE", tmp_path / "session.json")
    monkeypatch.setattr(config, "PENDING_RUNS_FILE", tmp_path / "pending_runs.json")
    monkeypatch.setattr(config, "PROGRESS_FILE", tmp_path / "progress.json")
    monkeypatch.setattr(game_module, "load_highscore", lambda: highscore.load_highscore(hs_file))
    monkeypatch.setattr(game_module, "save_highscore", lambda s: highscore.save_highscore(s, hs_file))
    from shooter.network import ApiClient
    g = game_module.Game(api_client=ApiClient(
        session_file=tmp_path / "session.json",
        pending_file=tmp_path / "pending_runs.json",
    ))
    yield g
    # Re-inicializa la pantalla para las siguientes pruebas
    pygame.init()
    pygame.display.set_mode((800, 600))
