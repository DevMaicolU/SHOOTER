"""Jefe final del juego: Acorazado Nodriza OMEGA (3 fases de combate)."""

from __future__ import annotations

import math

import pygame

from .. import config
from .bullet import EnemyBullet


class OmegaBoss(pygame.sprite.Sprite):
    """Jefe final multifase con patrones de disparo progresivos."""

    def __init__(
        self,
        image: pygame.Surface,
        bounds: pygame.Rect,
        *,
        max_hp: int = 140,
        name: str = "ACORAZADO OMEGA",
        compact: bool = False,
        vertical_scale: float = 1.0,
    ) -> None:
        super().__init__()
        self.name = name
        self.bounds = bounds
        self.compact = compact
        self.vertical_scale = vertical_scale
        self.image = image
        self.mask = pygame.mask.from_surface(image)
        self.rect = image.get_rect()

        self.max_hp = max(1, max_hp)
        self.hp = self.max_hp
        self.points = 75
        self.hit_flash = 0.0
        self._entered = False
        self._age = 0.0
        self._dir = 1.0
        self._shoot_timer = 1.2
        self._announced_phase = 1
        self._phase_powerup_pending = False

        self._pos = pygame.Vector2(bounds.centerx, bounds.top - self.rect.height // 2 - 12)
        self.rect.center = (round(self._pos.x), round(self._pos.y))

    # ------------------------------------------------------------------ #
    @property
    def alive_boss(self) -> bool:
        return self.hp > 0

    @property
    def phase(self) -> int:
        ratio = self.hp / max(1, self.max_hp)
        if ratio <= 0.30:
            return 3
        if ratio <= 0.65:
            return 2
        return 1

    @property
    def cruise_y(self) -> float:
        pct = 0.22 if self.compact else 0.19
        return self.bounds.top + self.bounds.height * pct + self.rect.height * 0.25

    def set_bounds(
        self,
        bounds: pygame.Rect,
        *,
        image: pygame.Surface | None = None,
        compact: bool | None = None,
        vertical_scale: float | None = None,
    ) -> None:
        old_w = max(1, self.bounds.width)
        rx = (self._pos.x - self.bounds.left) / old_w
        self.bounds = bounds
        if compact is not None:
            self.compact = compact
        if vertical_scale is not None:
            self.vertical_scale = vertical_scale
        if image is not None:
            self.image = image
            self.mask = pygame.mask.from_surface(image)
            self.rect = image.get_rect()

        half_w = self.rect.width / 2
        self._pos.x = max(bounds.left + half_w, min(bounds.left + rx * bounds.width, bounds.right - half_w))
        if self._entered:
            self._pos.y = self.cruise_y
        self.rect.center = (round(self._pos.x), round(self._pos.y))

    # ------------------------------------------------------------------ #
    def take_damage(self, amount: int) -> bool:
        """Aplica daño al jefe. Devuelve ``True`` si ha sido derrotado."""
        if not self.alive_boss:
            return False
        prev_phase = self.phase
        self.hp = max(0, self.hp - amount)
        self.hit_flash = 0.09
        if self.phase > prev_phase:
            self._announced_phase = self.phase
            self._phase_powerup_pending = True
        return self.hp <= 0

    def pop_phase_powerup(self) -> bool:
        val = self._phase_powerup_pending
        self._phase_powerup_pending = False
        return val

    # ------------------------------------------------------------------ #
    def update(self, dt: float, player_center: tuple[int, int]) -> list[EnemyBullet]:
        """Actualiza movimiento y devuelve nuevos proyectiles disparados este frame."""
        if not self.alive_boss:
            return []

        self._age += dt
        if self.hit_flash > 0:
            self.hit_flash = max(0.0, self.hit_flash - dt)

        # Entrada suave desde el borde superior
        if not self._entered:
            self._pos.y += 120.0 * self.vertical_scale * dt
            if self._pos.y >= self.cruise_y:
                self._pos.y = self.cruise_y
                self._entered = True
            self.rect.center = (round(self._pos.x), round(self._pos.y))
            return []

        phase = self.phase
        base_speed = (105.0, 150.0, 200.0)[phase - 1] * max(0.7, self.bounds.width / config.SCREEN_WIDTH)
        self._pos.x += self._dir * base_speed * dt
        margin = max(10, self.rect.width // 2 + 8)
        if self._pos.x <= self.bounds.left + margin:
            self._pos.x = self.bounds.left + margin
            self._dir = 1.0
        elif self._pos.x >= self.bounds.right - margin:
            self._pos.x = self.bounds.right - margin
            self._dir = -1.0

        bob = math.sin(self._age * (1.8 + phase * 0.6)) * (6 + phase * 2)
        self.rect.center = (round(self._pos.x), round(self.cruise_y + bob))

        self._shoot_timer -= dt
        if self._shoot_timer > 0:
            return []

        cooldowns = (1.35, 1.15, 0.92)
        self._shoot_timer = cooldowns[phase - 1]
        return self._fire_pattern(phase, player_center)

    def _fire_pattern(self, phase: int, player_center: tuple[int, int]) -> list[EnemyBullet]:
        bullets: list[EnemyBullet] = []
        speed = config.ENEMY_BULLET_SPEED * (0.95 + 0.12 * phase) * self.vertical_scale
        left_turret = (self.rect.left + int(self.rect.width * 0.24), self.rect.bottom - 8)
        right_turret = (self.rect.left + int(self.rect.width * 0.76), self.rect.bottom - 8)
        center_gun = (self.rect.centerx, self.rect.bottom - 2)

        aim = pygame.Vector2(player_center[0] - center_gun[0], max(40, player_center[1] - center_gun[1]))
        aim = aim.normalize() if aim.length_squared() > 0 else pygame.Vector2(0, 1)

        if phase == 1:
            for turret in (left_turret, right_turret):
                bullets.append(
                    EnemyBullet(turret, pygame.Vector2(0, speed), self.bounds, color=config.ORANGE)
                )
        elif phase == 2:
            for angle in (-18, 0, 18):
                vel = aim.rotate(angle) * speed
                bullets.append(EnemyBullet(center_gun, vel, self.bounds, radius=7, color=config.MAGENTA))
        else:
            for angle in (-34, -17, 0, 17, 34):
                vel = aim.rotate(angle) * (speed * 1.05)
                bullets.append(EnemyBullet(center_gun, vel, self.bounds, radius=8, color=config.RED))

        return bullets

    # ------------------------------------------------------------------ #
    def draw(self, surface: pygame.Surface, now_ms: float) -> None:
        if not self.alive_boss:
            return
        surface.blit(self.image, self.rect)

        # Núcleo energético que cambia de color según la fase
        core_colors = {1: config.CYAN, 2: config.ORANGE, 3: config.RED}
        core_color = core_colors[self.phase]
        pulse = int(3 * math.sin(now_ms / (180 - self.phase * 35)))
        core_r = max(6, int(self.rect.height * 0.14) + pulse)
        core_pos = (self.rect.centerx, self.rect.top + int(self.rect.height * 0.48))
        pygame.draw.circle(surface, core_color, core_pos, core_r)
        pygame.draw.circle(surface, config.WHITE, core_pos, max(3, core_r // 2))

        # Destello blanco al recibir daño
        if self.hit_flash > 0:
            flash = self.mask.to_surface(setcolor=(255, 255, 255, 130), unsetcolor=(0, 0, 0, 0))
            surface.blit(flash, self.rect)
