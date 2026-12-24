"""Fondo animado de estrellas con paralaje y spinner de carga reutilizable."""

from __future__ import annotations

import math
import random

import pygame

from .. import config


class Starfield:
    """Campo de estrellas en 3 capas de profundidad con brillo sutil."""

    def __init__(self, size: tuple[int, int], *, count: int = 75, seed: int = 42) -> None:
        self.rng = random.Random(seed)
        self.width = max(1, size[0])
        self.height = max(1, size[1])
        self.count = count
        self.stars: list[list[float]] = []
        self._populate()

    def _populate(self) -> None:
        self.stars = []
        for _ in range(self.count):
            layer = self.rng.choice((1, 1, 2, 2, 3))
            speed = {1: 18.0, 2: 42.0, 3: 85.0}[layer]
            radius = {1: 1.0, 2: 1.6, 3: 2.3}[layer]
            phase = self.rng.uniform(0.0, math.tau)
            self.stars.append([
                self.rng.uniform(0, self.width),
                self.rng.uniform(0, self.height),
                speed,
                radius,
                phase,
            ])

    def resize(self, size: tuple[int, int]) -> None:
        self.width = max(1, size[0])
        self.height = max(1, size[1])
        self._populate()

    def update(self, dt: float) -> None:
        for s in self.stars:
            s[1] += s[2] * dt
            s[4] += dt * 3.2
            if s[1] > self.height + 4:
                s[0] = self.rng.uniform(0, self.width)
                s[1] = -4.0

    def draw(self, surface: pygame.Surface) -> None:
        for x, y, _spd, rad, phase in self.stars:
            twinkle = 0.65 + 0.35 * math.sin(phase)
            c = int(165 + 90 * twinkle)
            color = (int(c * 0.85), int(c * 0.93), min(255, c))
            pygame.draw.circle(surface, color, (round(x), round(y)), max(1, round(rad)))


def draw_spinner(
    surface: pygame.Surface,
    center: tuple[int, int],
    radius: int,
    now_ms: float,
    color: tuple[int, int, int] = config.CYAN,
) -> None:
    """Dibuja un indicador circular de carga animado y fluido."""
    r = max(8, radius)
    rect = pygame.Rect(center[0] - r, center[1] - r, r * 2, r * 2)
    pygame.draw.circle(surface, (35, 50, 82), center, r, width=3)
    start = -now_ms / 180.0
    end = start + math.pi * 1.15
    pygame.draw.arc(surface, color, rect, start, end, width=3)
