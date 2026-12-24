"""Enemigos genéricos configurables mediante :class:`EnemySpec`.

Una sola clase soporta exploradores, cazadores en zigzag, meteoritos
giratorios, interceptores sinusoidales, artilleros blindados que disparan
plasma y asteroides volcánicos multi-vida.
"""

from __future__ import annotations

import math
import random

import pygame

from .. import config
from ..config import EnemySpec


class Enemy(pygame.sprite.Sprite):
    """Enemigo que cae desde arriba y reaparece al salir de la pantalla."""

    def __init__(
        self,
        image: pygame.Surface,
        spec: EnemySpec,
        bounds: pygame.Rect,
        rng: random.Random | None = None,
        *,
        vertical_scale: float = 1.0,
        horizontal_scale: float = 1.0,
    ) -> None:
        super().__init__()
        self.spec = spec
        self.bounds = bounds
        self.rng = rng or random.Random()
        self.vertical_scale = vertical_scale
        self.horizontal_scale = horizontal_scale

        self.base_image = image
        self.image = image
        self.mask = pygame.mask.from_surface(image)
        self.rect = image.get_rect()
        self.points = spec.points
        self.max_hp = max(1, spec.hp)
        self.hp = self.max_hp
        self.hit_flash = 0.0

        self.pos = pygame.Vector2()
        self.velocity = pygame.Vector2()
        self.angle = 0.0
        self._age = 0.0
        self._phase = self.rng.uniform(0.0, math.tau)
        self._shoot_timer = self._next_shoot_delay()
        self._pending_shot: tuple[int, int] | None = None

        self.respawn(initial=True)

    # ------------------------------------------------------------------ #
    def _next_shoot_delay(self) -> float:
        if self.spec.shoot_interval <= 0:
            return 0.0
        return self.rng.uniform(self.spec.shoot_interval * 0.7, self.spec.shoot_interval * 1.3)

    def respawn(self, initial: bool = False) -> None:
        """Coloca el enemigo en una posición aleatoria sobre la pantalla."""
        width, height = self.base_image.get_size()
        max_x = max(self.bounds.left, self.bounds.right - width)
        x = self.rng.uniform(self.bounds.left, max_x)
        # Al inicio se escalonan más para que no lleguen todos a la vez.
        top_offset = self.bounds.height * (0.8 if initial else 0.3)
        y = self.rng.uniform(self.bounds.top - height - top_offset, self.bounds.top - height)
        self.pos.update(x, y)

        self.velocity.y = self.rng.uniform(*self.spec.speed) * self.vertical_scale
        self.velocity.x = (
            self.rng.uniform(-self.spec.drift, self.spec.drift) * self.horizontal_scale
            if self.spec.drift
            else 0.0
        )
        self.hp = self.max_hp
        self.hit_flash = 0.0
        self._age = 0.0
        self._phase = self.rng.uniform(0.0, math.tau)
        self._shoot_timer = self._next_shoot_delay()
        self._pending_shot = None
        self.rect.center = (round(x + width / 2), round(y + height / 2))

    def set_bounds(
        self,
        bounds: pygame.Rect,
        *,
        image: pygame.Surface | None = None,
        vertical_scale: float | None = None,
        horizontal_scale: float | None = None,
    ) -> None:
        """Adapta el enemigo al redimensionar la ventana manteniendo su posición relativa."""
        old_w = max(1, self.bounds.width)
        old_h = max(1, self.bounds.height)
        rx = (self.pos.x - self.bounds.left) / old_w
        ry = (self.pos.y - self.bounds.top) / old_h

        self.bounds = bounds
        if vertical_scale is not None:
            self.vertical_scale = vertical_scale
        if horizontal_scale is not None:
            self.horizontal_scale = horizontal_scale
        if image is not None:
            self.base_image = image
            self.image = image
            self.mask = pygame.mask.from_surface(image)
            self.rect = image.get_rect()

        width = self.base_image.get_width()
        max_x = max(bounds.left, bounds.right - width)
        self.pos.x = max(float(bounds.left), min(bounds.left + rx * bounds.width, float(max_x)))
        self.pos.y = bounds.top + ry * bounds.height
        self.rect.center = (
            round(self.pos.x + width / 2),
            round(self.pos.y + self.base_image.get_height() / 2),
        )

    # ------------------------------------------------------------------ #
    def damage(self, amount: int = 1) -> bool:
        """Resta vida al enemigo. Devuelve ``True`` si fue destruido."""
        self.hp -= amount
        self.hit_flash = 0.12
        return self.hp <= 0

    def pop_shot(self) -> tuple[int, int] | None:
        """Devuelve la posición del disparo pendiente del enemigo (si corresponde)."""
        pos = self._pending_shot
        self._pending_shot = None
        return pos

    # ------------------------------------------------------------------ #
    def update(self, dt: float, speed_multiplier: float = 1.0) -> None:
        self._age += dt
        if self.hit_flash > 0:
            self.hit_flash = max(0.0, self.hit_flash - dt)

        self.pos += self.velocity * dt * speed_multiplier

        # Movimiento sinusoidal para interceptores
        if self.spec.wave_amplitude:
            wave_vx = (
                math.cos(self._age * self.spec.wave_frequency + self._phase)
                * self.spec.wave_amplitude
                * self.horizontal_scale
            )
            self.pos.x += wave_vx * dt

        # Rebote en los bordes laterales (zigzag).
        width = self.base_image.get_width()
        max_x = max(self.bounds.left, self.bounds.right - width)
        if self.pos.x < self.bounds.left or self.pos.x > max_x:
            self.velocity.x *= -1
            self.pos.x = max(float(self.bounds.left), min(self.pos.x, float(max_x)))

        if self.spec.rotation_speed:
            self._rotate(dt)

        self.rect.center = (
            round(self.pos.x + width / 2),
            round(self.pos.y + self.base_image.get_height() / 2),
        )

        # Disparo enemigo (artilleros) una vez dentro de la pantalla
        if self.spec.shoot_interval > 0 and self.rect.top >= self.bounds.top + 8:
            self._shoot_timer -= dt * max(1.0, speed_multiplier * 0.85)
            if self._shoot_timer <= 0:
                self._shoot_timer = self._next_shoot_delay()
                if self.rect.bottom < self.bounds.bottom - 90:
                    self._pending_shot = self.rect.midbottom

        if self.rect.top > self.bounds.bottom:
            self.respawn()

    def _rotate(self, dt: float) -> None:
        self.angle = (self.angle + self.spec.rotation_speed * dt) % 360
        self.image = pygame.transform.rotate(self.base_image, self.angle)
        self.mask = pygame.mask.from_surface(self.image)
        self.rect = self.image.get_rect()

    def draw_health_bar(self, surface: pygame.Surface) -> None:
        """Muestra una mini barra de vida en enemigos blindados dañados."""
        if self.max_hp <= 1 or self.hp >= self.max_hp or self.hp <= 0:
            return
        bar_w = max(24, self.rect.width - 6)
        bar = pygame.Rect(0, 0, bar_w, 5)
        bar.midbottom = (self.rect.centerx, self.rect.top - 3)
        pygame.draw.rect(surface, (30, 30, 45), bar, border_radius=2)
        fill = bar.copy()
        fill.width = max(2, int(bar.width * self.hp / self.max_hp))
        pygame.draw.rect(surface, config.ORANGE, fill, border_radius=2)
