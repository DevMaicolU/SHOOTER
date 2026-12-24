"""Pruebas de soporte móvil/táctil, escala en porcentaje, mejoras, Jefe Final y final."""

import random

import pygame

from shooter import config
from shooter.entities import Enemy, EnemyBullet, OmegaBoss, Player
from shooter.scenes import (
    EndingScene,
    GameOverScene,
    GameplayScene,
    InstructionsScene,
    LevelCompleteScene,
    MenuScene,
    VictoryScene,
)
from shooter.ui import UILayout, extract_pointer_event


def make_surface(w=32, h=32):
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((255, 255, 255, 255))
    return surf


def tap_normalized(game, x_px: int, y_px: int, finger_id: int = 1) -> None:
    """Simula un toque táctil (FINGERDOWN + FINGERUP) en coordenadas en píxeles."""
    w, h = game.screen.get_size()
    nx, ny = x_px / w, y_px / h
    pygame.event.post(pygame.event.Event(
        pygame.FINGERDOWN, touch_id=1, finger_id=finger_id, x=nx, y=ny, dx=0.0, dy=0.0, pressure=1.0
    ))
    game.step(1 / 60)
    pygame.event.post(pygame.event.Event(
        pygame.FINGERUP, touch_id=1, finger_id=finger_id, x=nx, y=ny, dx=0.0, dy=0.0, pressure=0.0
    ))
    game.step(1 / 60)


# --------------------------------------------------------------------------- #
# Escalado responsivo en porcentaje y vista móvil
# --------------------------------------------------------------------------- #
def test_ui_layout_percentage_desktop_and_phone():
    desktop = UILayout(pygame.Rect(0, 0, 800, 600))
    assert not desktop.is_portrait
    assert not desktop.is_compact
    assert desktop.ui_scale == 1.0
    assert desktop.entity_scale == 1.0
    assert desktop.pos(0.5, 0.25) == (400, 150)

    phone = UILayout(pygame.Rect(0, 0, 412, 780))
    assert phone.is_portrait
    assert phone.is_compact
    assert 0.58 <= phone.ui_scale <= 1.0
    assert 0.58 <= phone.entity_scale < 1.0
    box = phone.box(0.5, 0.5, 0.8, 0.1, anchor="center")
    assert box.width == round(412 * 0.8)
    assert box.height == round(780 * 0.1)
    assert box.center == (206, 390)


def test_resize_and_mobile_toggle_across_all_scenes(game):
    assert not game.layout.is_portrait
    game.toggle_mobile_window()
    assert game.screen.get_size() == config.MOBILE_SCREEN_SIZE
    assert game.layout.is_portrait
    assert game.touch_controls_enabled

    scenes = [
        MenuScene(game),
        InstructionsScene(game),
        GameplayScene(game, level_index=0, score=0),
        GameplayScene(game, level_index=len(config.LEVELS) - 1, score=220),
        LevelCompleteScene(game, next_level_index=len(config.LEVELS) - 1, score=220),
        GameOverScene(game, level_index=2, level_start_score=50, final_score=80),
        VictoryScene(game, score=320),
    ]
    for scene in scenes:
        game.change_scene(scene)
        game.step(1 / 60)
        game.resize_window((360, 640))
        game.step(1 / 60)
        game.resize_window((1024, 640))
        game.step(1 / 60)

    game.resize_window(config.SCREEN_SIZE)


# --------------------------------------------------------------------------- #
# Controles táctiles (FINGER*) y deduplicación SDL2
# --------------------------------------------------------------------------- #
def test_synthetic_touch_mouse_event_is_ignored():
    ev = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(100, 100), button=1, touch=True)
    assert extract_pointer_event(ev, (800, 600)) is None

    real_mouse = pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(100, 100), button=1, touch=False)
    parsed = extract_pointer_event(real_mouse, (800, 600))
    assert parsed == ("down", ("mouse", 0), (100, 100), False)


def test_touch_controls_navigate_menu_and_drive_gameplay(game):
    # En menú, tocar el botón "JUGAR CAMPAÑA" inicia la partida y activa detección táctil
    play_btn = next(b for b in game.scene.buttons if b.action == "play")
    tap_normalized(game, play_btn.rect.centerx, play_btn.rect.centery)
    assert game.touch_detected is True
    assert game.touch_controls_enabled is True
    assert isinstance(game.scene, GameplayScene)

    scene = game.scene
    w, h = game.screen.get_size()

    # Pulsar botón táctil derecha (< / >) mueve la nave hacia la derecha
    x_before = scene.player.rect.centerx
    rx, ry = scene.touch.right_rect.center
    pygame.event.post(pygame.event.Event(
        pygame.FINGERDOWN, touch_id=1, finger_id=2, x=rx / w, y=ry / h, dx=0.0, dy=0.0, pressure=1.0
    ))
    for _ in range(10):
        game.step(1 / 60)
    assert scene.player.rect.centerx > x_before
    pygame.event.post(pygame.event.Event(
        pygame.FINGERUP, touch_id=1, finger_id=2, x=rx / w, y=ry / h, dx=0.0, dy=0.0, pressure=0.0
    ))
    game.step(1 / 60)

    # Tocar interruptor AUTO activa auto-disparo y dispara balas
    ax, ay = scene.touch.auto_rect.center
    tap_normalized(game, ax, ay, finger_id=3)
    assert scene.touch.auto_fire is True
    for _ in range(5):
        game.step(1 / 60)
    assert len(scene.bullets) >= 1

    # Tocar botón pausa superior pausa el juego
    px, py = scene.touch.pause_rect.center
    tap_normalized(game, px, py, finger_id=4)
    assert scene.paused is True


# --------------------------------------------------------------------------- #
# Nuevas mecánicas: mejoras, multi-HP, Nova, 7 niveles, Jefe Final y Ending
# --------------------------------------------------------------------------- #
def test_campaign_has_at_least_seven_levels_with_final_boss():
    assert len(config.LEVELS) >= 7
    assert config.LEVELS[-1].has_boss is True
    assert config.LEVELS[-1].boss_hp > 0
    assert (config.IMAGES_DIR / config.BOSS_IMAGE).is_file()
    assert EndingScene is VictoryScene


def test_player_powerups_spread_rapid_shield_and_heal(bounds):
    player = Player(make_surface(60, 45), bounds)
    bullet_img = make_surface(8, 24)

    # Normal dispara 1 bala; con Láser Triple dispara 3
    assert len(player.fire_bolts(bullet_img)) == 1
    player.apply_powerup("spread")
    assert len(player.fire_bolts(bullet_img)) == 3

    # Fuego Rápido reduce el enfriamiento
    normal_cd = config.PLAYER_SHOOT_COOLDOWN
    player.apply_powerup("rapid")
    assert player.shoot_cooldown < normal_cd

    # Escudo absorbe impacto sin perder vidas
    lives_before = player.lives
    player.apply_powerup("shield")
    assert player.shield == 1
    assert player.take_hit(1000) is True
    assert player.last_hit_absorbed is True
    assert player.lives == lives_before
    assert player.shield == 0

    # Curación restaura una vida (hasta el máximo)
    player.lives = 3
    player.apply_powerup("heal")
    assert player.lives == 4


def test_gunship_multi_hp_and_enemy_shots(bounds):
    rng = random.Random(5)
    gunship = Enemy(make_surface(54, 54), config.ENEMY_GUNSHIP, bounds, rng)
    assert gunship.max_hp == 2
    assert gunship.damage(1) is False
    assert gunship.hp == 1
    assert gunship.damage(1) is True

    # Posicionar dentro de pantalla y avanzar hasta que dispare
    gunship.respawn()
    gunship.pos.y = 80
    fired = False
    for _ in range(300):
        gunship.update(1 / 60)
        if gunship.pop_shot() is not None:
            fired = True
            break
    assert fired


def test_boss_phases_nova_and_ending_transition(game):
    last_idx = len(config.LEVELS) - 1
    scene = GameplayScene(game, level_index=last_idx, score=150)
    game.change_scene(scene)
    assert isinstance(scene.boss, OmegaBoss)
    assert scene.boss.phase == 1

    # Añadir bala enemiga y activar Nova al 100%
    scene.enemy_bullets.add(EnemyBullet((400, 200), pygame.Vector2(0, 200), scene.bounds))
    scene.nova_charge = 100
    hp_before = scene.boss.hp
    assert scene.activate_nova() is True
    assert len(scene.enemy_bullets) == 0
    assert scene.boss.hp == hp_before - config.NOVA_BOSS_DAMAGE

    # Comprobar transición de fases 1 -> 2 -> 3 y derrota del jefe
    scene.boss.hp = int(scene.boss.max_hp * 0.5)
    assert scene.boss.phase == 2
    scene.boss.hp = int(scene.boss.max_hp * 0.2)
    assert scene.boss.phase == 3

    scene.boss.hp = 1
    scene._damage_boss(5)
    assert not scene.boss.alive_boss
    for _ in range(90):
        game.step(1 / 60)
    assert isinstance(game.scene, VictoryScene)
    assert game.scene.score == 150 + scene.boss.points

    # Probar botón táctil "JUGAR DE NUEVO" en el final
    replay_btn = next(b for b in game.scene.buttons if b.action == "replay")
    tap_normalized(game, replay_btn.rect.centerx, replay_btn.rect.centery, finger_id=9)
    assert isinstance(game.scene, GameplayScene)
    assert game.scene.level_index == 0


def test_splash_screen_and_clean_production_menu(game):
    from shooter.scenes import SplashScene

    splash = SplashScene(game, require_auth=False)
    game.change_scene(splash)
    assert isinstance(game.scene, SplashScene)
    for _ in range(100):
        game.step(1 / 60)
    assert isinstance(game.scene, MenuScene)
    actions = {b.action for b in game.scene.buttons}
    assert "play" in actions and "leaderboard" in actions and "instructions" in actions
    assert "touch" not in actions and "view" not in actions


def test_android_entrypoint_uses_a_valid_display_and_sync_loop(game, monkeypatch, tmp_path):
    """Regresión para el cierre nativo durante la pantalla `Loading...`."""
    from shooter.game import Game
    from shooter.network import ApiClient

    monkeypatch.setenv("ANDROID_ARGUMENT", "1")
    monkeypatch.setenv("ANDROID_PRIVATE", str(tmp_path / "android-private"))
    android_game = Game(
        show_splash=True,
        api_client=ApiClient(
            session_file=tmp_path / "session.json",
            pending_file=tmp_path / "pending.json",
        ),
    )

    assert android_game.is_android
    assert android_game.screen.get_width() > 0
    assert android_game.screen.get_height() > 0

    # No bloquea la prueba: verifica que Android selecciona el bucle SDL
    # síncrono y que finaliza correctamente cuando se solicita salir.
    android_game.quit()
    android_game.run()


def test_high_dpi_android_1080p_scaling_and_apk_recipes(game):
    from pathlib import Path

    from shooter.ui import GameplayTouchOverlay

    # Verificar escala porcentual real en pantalla Android 1080x2400
    hd_layout = UILayout(pygame.Rect(0, 0, 1080, 2400))
    assert hd_layout.is_portrait and hd_layout.is_compact
    assert hd_layout.ui_scale > 2.0
    touch = GameplayTouchOverlay(hd_layout)
    assert touch.pause_rect.width >= 100
    assert touch.pause_rect.height >= 100

    game.resize_window((1080, 2400))
    boss_scene = GameplayScene(game, level_index=len(config.LEVELS) - 1, score=100)
    game.change_scene(boss_scene)
    game.step(1 / 60)
    assert boss_scene.boss is not None
    assert boss_scene.boss.rect.width >= 550
    game.resize_window(config.SCREEN_SIZE)

    # Verificar receta local pygame 2.1.3 y buildozer.spec consistentes
    root = Path(__file__).resolve().parent.parent
    recipe_txt = (root / "p4a_recipes" / "pygame" / "__init__.py").read_text(encoding="utf-8")
    spec_txt = (root / "buildozer.spec").read_text(encoding="utf-8")
    assert 'version = "2.1.3"' in recipe_txt
    assert "p4a.branch = v2024.01.21" in spec_txt
    assert "p4a.local_recipes" in spec_txt
