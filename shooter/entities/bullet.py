"""Proyectiles del jugador y de los enemigos/jefe."""

from __future__ import annotations

import math

import pygame

from .. import config


class Bullet(pygame.sprite.Sprite):
    """Bala del jugador (recta o en abanico para láser triple)."""

    def __init__(
        self,
        image: pygame.Surface,
        position: tuple[int, int],
        speed: float = config.BULLET_SPEED,
        velocity: pygame.Vector2 | None = None,
        bounds: pygame.Rect | None = None,
    ) -> None:
        super().__init__()
        self.speed = speed
        self.bounds = bounds
        if velocity is not None:
            angle = -math.degrees(math.atan2(velocity.x, -velocity.y))
            self.image = pygame.transform.rotate(image, angle) if abs(angle) > 1.0 else image
            self.velocity = pygame.Vector2(velocity)
        else:
            self.image = image
            self.velocity = pygame.Vector2(0.0, -speed)

        self.mask = pygame.mask.from_surface(self.image)
        self.rect = self.image.get_rect(midbottom=position)
        self._pos_x = float(self.rect.x)
        self._pos_y = float(self.rect.y)

    def update(self, dt: float) -> None:
        self._pos_x += self.velocity.x * dt
        self._pos_y += self.velocity.y * dt
        self.rect.x = round(self._pos_x)
        self.rect.y = round(self._pos_y)

        if self.rect.bottom < 0:
            self.kill()
            return
        if self.bounds is not None and (
            self.rect.right < self.bounds.left - 40 or self.rect.left > self.bounds.right + 40
        ):
            self.kill()


class EnemyBullet(pygame.sprite.Sprite):
    """Proyectil de plasma disparado por artilleros y el jefe final."""

    _cache: dict[tuple[int, tuple[int, int, int]], pygame.Surface] = {}

    def __init__(
        self,
        position: tuple[int, int],
        velocity: pygame.Vector2,
        bounds: pygame.Rect,
        *,
        radius: int = 7,
        color: tuple[int, int, int] = config.ORANGE,
    ) -> None:
        super().__init__()
        self.bounds = bounds
        self.velocity = pygame.Vector2(velocity)
        self.image = self._get_surface(max(4, radius), color)
        self.mask = pygame.mask.from_surface(self.image)
        self.rect = self.image.get_rect(center=position)
        self._pos = pygame.Vector2(position)

    @classmethod
    def _get_surface(cls, radius: int, color: tuple[int, int, int]) -> pygame.Surface:
        key = (radius, color)
        if key not in cls._cache:
            size = radius * 2 + 4
            surf = pygame.Surface((size, size), pygame.SRCALPHA)
            center = (size // 2, size // 2)
            pygame.draw.circle(surf, (*color, 110), center, radius + 1)
            pygame.draw.circle(surf, color, center, max(2, radius - 1))
            pygame.draw.circle(surf, config.WHITE, center, max(1, radius // 2))
            cls._cache[key] = surf
        return cls._cache[key]

    def update(self, dt: float) -> None:
        self._pos += self.velocity * dt
        self.rect.center = (round(self._pos.x), round(self._pos.y))
        if not self.bounds.inflate(80, 80).colliderect(self.rect):
            self.kill()
