"""Pruebas de configuración, récord y flujo completo entre escenas."""

import pygame

from shooter import config
from shooter.highscore import load_highscore, save_highscore
from shooter.scenes import (
    GameOverScene,
    GameplayScene,
    InstructionsScene,
    LevelCompleteScene,
    MenuScene,
    VictoryScene,
)


def press(game, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
    game.step(1 / 60)


# --------------------------------------------------------------------------- #
# Configuración
# --------------------------------------------------------------------------- #
def test_level_assets_exist():
    for level in config.LEVELS:
        assert (config.IMAGES_DIR / level.background).is_file(), level.background
        assert level.target_kills > 0
        for spec, count in level.waves:
            assert count > 0
            assert (config.IMAGES_DIR / spec.image).is_file(), spec.image


def test_sound_files_exist():
    for filename, volume in config.SOUNDS.values():
        assert (config.SOUNDS_DIR / filename).is_file(), filename
        assert 0 <= volume <= 1


# --------------------------------------------------------------------------- #
# Récord
# --------------------------------------------------------------------------- #
def test_highscore_roundtrip(tmp_path):
    path = tmp_path / "hs.json"
    assert load_highscore(path) == 0
    assert save_highscore(15, path)
    assert load_highscore(path) == 15
    assert not save_highscore(10, path)  # no supera el récord
    assert load_highscore(path) == 15


def test_corrupt_highscore_file_is_ignored(tmp_path):
    path = tmp_path / "hs.json"
    path.write_text("esto no es json", encoding="utf-8")
    assert load_highscore(path) == 0


# --------------------------------------------------------------------------- #
# Flujo de escenas
# --------------------------------------------------------------------------- #
def test_menu_to_instructions_and_back(game):
    assert isinstance(game.scene, MenuScene)
    press(game, pygame.K_i)
    assert isinstance(game.scene, InstructionsScene)
    press(game, pygame.K_ESCAPE)
    assert isinstance(game.scene, MenuScene)


def test_start_game_and_pause(game):
    press(game, pygame.K_RETURN)
    assert isinstance(game.scene, GameplayScene)
    for _ in range(30):
        game.step(1 / 60)
    press(game, pygame.K_p)
    assert game.scene.paused
    time_before = game.scene.time
    game.step(1 / 60)
    assert game.scene.time == time_before  # el reloj se detiene en pausa
    press(game, pygame.K_p)
    assert not game.scene.paused


def test_level_complete_flow(game):
    scene = GameplayScene(game, level_index=0, score=0)
    game.change_scene(scene)
    scene.kills = config.LEVELS[0].target_kills
    scene._check_bullet_hits()
    for _ in range(90):
        game.step(1 / 60)
    assert isinstance(game.scene, LevelCompleteScene)
    press(game, pygame.K_e)
    assert isinstance(game.scene, GameplayScene)
    assert game.scene.level.number == 2


def test_last_level_leads_to_victory(game):
    last = len(config.LEVELS) - 1
    scene = GameplayScene(game, level_index=last, score=99)
    game.change_scene(scene)
    scene.kills = config.LEVELS[last].target_kills
    scene._check_bullet_hits()
    for _ in range(90):
        game.step(1 / 60)
    assert isinstance(game.scene, VictoryScene)
    assert game.highscore == 99


def test_death_leads_to_game_over_and_retry(game):
    scene = GameplayScene(game, level_index=1, score=12)
    game.change_scene(scene)
    scene.score = 20
    scene.player.lives = 0
    scene._check_player_collisions()
    for _ in range(120):
        game.step(1 / 60)
    assert isinstance(game.scene, GameOverScene)
    assert game.highscore == 20
    press(game, pygame.K_r)
    assert isinstance(game.scene, GameplayScene)
    assert game.scene.level_index == 1
    assert game.scene.score == 12  # vuelve a la puntuación de inicio del nivel


def test_long_simulation_does_not_crash(game):
    """Simula ~20 s de juego (enemigos chocando con el jugador incluidos)."""
    press(game, pygame.K_RETURN)
    for _ in range(1200):
        game.step(1 / 60)
    assert game.running


def test_mute_toggle(game):
    assert not game.assets.muted
    press(game, pygame.K_m)
    assert game.assets.muted
