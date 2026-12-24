"""Pruebas unitarias de las entidades del juego."""

import random

import pygame

from shooter import config
from shooter.entities import Bullet, Enemy, ParticleSystem, Player


def make_surface(w=20, h=20):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill((255, 255, 255, 255))
    return s


# --------------------------------------------------------------------------- #
# Jugador
# --------------------------------------------------------------------------- #
def test_player_starts_centered_at_bottom(bounds):
    player = Player(make_surface(100, 75), bounds)
    assert player.rect.centerx == bounds.centerx
    assert player.rect.bottom == bounds.bottom - config.PLAYER_BOTTOM_MARGIN
    assert player.lives == config.PLAYER_LIVES


def test_player_cannot_leave_screen(bounds):
    player = Player(make_surface(100, 75), bounds)
    player.move(-1, 10)  # muchísimo hacia la izquierda
    assert player.rect.left == bounds.left
    player.move(1, 10)
    assert player.rect.right == bounds.right


def test_player_movement_is_frame_rate_independent(bounds):
    a = Player(make_surface(), bounds)
    b = Player(make_surface(), bounds)
    a.move(1, 0.5)
    for _ in range(30):
        b.move(1, 0.5 / 30)
    assert abs(a.rect.x - b.rect.x) <= 1


def test_player_shoot_cooldown(bounds):
    player = Player(make_surface(), bounds)
    assert player.can_shoot(0)
    player.register_shot(0)
    assert not player.can_shoot(config.PLAYER_SHOOT_COOLDOWN - 1)
    assert player.can_shoot(config.PLAYER_SHOOT_COOLDOWN)


def test_player_invulnerability_after_hit(bounds):
    player = Player(make_surface(), bounds)
    assert player.take_hit(1000)
    assert player.lives == config.PLAYER_LIVES - 1
    assert not player.take_hit(1001)  # invulnerable
    assert player.lives == config.PLAYER_LIVES - 1
    assert player.take_hit(1000 + config.PLAYER_INVULNERABLE_TIME)
    assert player.lives == config.PLAYER_LIVES - 2


def test_player_dies_when_out_of_lives(bounds):
    player = Player(make_surface(), bounds)
    t = 0
    while player.alive_ship:
        player.take_hit(t)
        t += config.PLAYER_INVULNERABLE_TIME
    assert player.lives == 0
    assert not player.take_hit(t)


# --------------------------------------------------------------------------- #
# Balas
# --------------------------------------------------------------------------- #
def test_bullet_moves_up_and_dies_offscreen():
    group = pygame.sprite.Group()
    bullet = Bullet(make_surface(9, 37), (400, 100), speed=500)
    group.add(bullet)
    bullet.update(0.1)
    assert bullet.rect.bottom == 50
    bullet.update(1.0)
    assert not bullet.alive()
    assert len(group) == 0


# --------------------------------------------------------------------------- #
# Enemigos
# --------------------------------------------------------------------------- #
def test_enemy_spawns_above_screen_inside_horizontal_bounds(bounds):
    rng = random.Random(1)
    for _ in range(50):
        enemy = Enemy(make_surface(44, 44), config.ENEMY_SCOUT, bounds, rng)
        assert enemy.rect.bottom <= bounds.top
        assert bounds.left <= enemy.rect.left and enemy.rect.right <= bounds.right


def test_enemy_respawns_after_leaving_screen(bounds):
    enemy = Enemy(make_surface(44, 44), config.ENEMY_SCOUT, bounds, random.Random(2))
    enemy.pos.y = bounds.bottom + 10
    enemy.update(0.0)
    assert enemy.rect.bottom <= bounds.top


def test_enemy_drift_stays_in_bounds(bounds):
    enemy = Enemy(make_surface(44, 44), config.ENEMY_HUNTER, bounds, random.Random(3))
    for _ in range(600):
        enemy.update(1 / 60)
        assert bounds.left <= enemy.pos.x <= bounds.right - 44


def test_rotating_enemy_updates_mask(bounds):
    enemy = Enemy(make_surface(52, 52), config.METEOR, bounds, random.Random(4))
    enemy.update(0.5)
    assert enemy.angle != 0
    assert enemy.mask.get_size() == enemy.image.get_size()


# --------------------------------------------------------------------------- #
# Partículas
# --------------------------------------------------------------------------- #
def test_particles_expire():
    ps = ParticleSystem(random.Random(0))
    ps.explode((100, 100), (255, 0, 0), count=20)
    assert len(ps) == 20
    ps.update(2.0)
    assert len(ps) == 0
