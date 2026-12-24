"""Cápsulas de mejora (power-ups) que sueltan los enemigos y el jefe."""

from __future__ import annotations

import math
import random

import pygame

from .. import config

POWERUP_STYLES: dict[str, tuple[str, tuple[int, int, int], str]] = {
    "spread": ("W", config.CYAN, "¡LÁSER TRIPLE!"),
    "rapid": ("R", config.YELLOW, "¡FUEGO RÁPIDO!"),
    "shield": ("S", config.TEAL, "¡ESCUDO!"),
    "heal": ("+", config.GREEN, "+1 VIDA"),
    "nova": ("N", config.MAGENTA, "+CARGA NOVA"),
}


class PowerUp(pygame.sprite.Sprite):
    """Cápsula luminosa que cae suavemente y otorga una mejora al recogerla."""

    _surface_cache: dict[tuple[str, int], pygame.Surface] = {}

    def __init__(
        self,
        kind: str,
        position: tuple[int, int],
        bounds: pygame.Rect,
        *,
        entity_scale: float = 1.0,
        vertical_scale: float = 1.0,
        rng: random.Random | None = None,
    ) -> None:
        super().__init__()
        self.kind = kind if kind in POWERUP_STYLES else "spread"
        self.bounds = bounds
        self.size = max(24, round(34 * entity_scale))
        self.image = self._build_surface(self.kind, self.size)
        self.mask = pygame.mask.from_surface(self.image)
        self.rect = self.image.get_rect(center=position)
        self._pos = pygame.Vector2(position)
        self.speed = config.POWERUP_SPEED * vertical_scale
        self._age = (rng or random.Random()).uniform(0.0, math.tau)

    @classmethod
    def _build_surface(cls, kind: str, size: int) -> pygame.Surface:
        key = (kind, size)
        if key in cls._surface_cache:
            return cls._surface_cache[key]

        glyph, color, _ = POWERUP_STYLES[kind]
        surf = pygame.Surface((size, size), pygame.SRCALPHA)
        center = (size // 2, size // 2)
        radius = size // 2 - 2

        pygame.draw.circle(surf, (*color, 55), center, radius + 1)
        pygame.draw.circle(surf, (14, 18, 38, 225), center, max(4, radius - 2))
        pygame.draw.circle(surf, color, center, max(4, radius - 1), width=2)

        try:
            font = pygame.font.SysFont(config.FONT_MAIN, max(12, int(size * 0.52)), bold=True)
        except (pygame.error, OSError):
            font = pygame.font.Font(None, max(14, int(size * 0.62)))
        txt = font.render(glyph, True, config.WHITE)
        surf.blit(txt, txt.get_rect(center=center))

        cls._surface_cache[key] = surf
        return surf

    def set_bounds(self, bounds: pygame.Rect) -> None:
        old_w = max(1, self.bounds.width)
        old_h = max(1, self.bounds.height)
        rx = (self._pos.x - self.bounds.left) / old_w
        ry = (self._pos.y - self.bounds.top) / old_h
        self.bounds = bounds
        self._pos.update(bounds.left + rx * bounds.width, bounds.top + ry * bounds.height)
        self.rect.center = (round(self._pos.x), round(self._pos.y))

    def update(self, dt: float) -> None:
        self._age += dt * 4.0
        self._pos.y += self.speed * dt
        self._pos.x += math.sin(self._age) * 28.0 * dt
        half_w = self.rect.width / 2
        self._pos.x = max(self.bounds.left + half_w, min(self._pos.x, self.bounds.right - half_w))
        self.rect.center = (round(self._pos.x), round(self._pos.y))
        if self.rect.top > self.bounds.bottom + 10:
            self.kill()
