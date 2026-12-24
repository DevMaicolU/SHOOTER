"""Fondo con desplazamiento vertical continuo (efecto de avance)."""

from __future__ import annotations

import pygame


class ScrollingBackground:
    """Desplaza el fondo hacia abajo sin cortes visibles.

    Se construye una "tira" con la imagen original y su reflejo vertical, de
    modo que la unión entre copias siempre coincide.
    """

    def __init__(self, image: pygame.Surface, speed: float = 30.0) -> None:
        width, height = image.get_size()
        self.strip = pygame.Surface((width, height * 2)).convert() \
            if pygame.display.get_surface() else pygame.Surface((width, height * 2))
        self.strip.blit(image, (0, 0))
        self.strip.blit(pygame.transform.flip(image, False, True), (0, height))
        self.strip_height = height * 2
        self.speed = speed
        self.offset = 0.0

    def update(self, dt: float) -> None:
        self.offset = (self.offset + self.speed * dt) % self.strip_height

    def draw(self, surface: pygame.Surface) -> None:
        y = round(self.offset)
        surface.blit(self.strip, (0, y))
        surface.blit(self.strip, (0, y - self.strip_height))
