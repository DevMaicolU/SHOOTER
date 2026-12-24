"""Sistema de maquetación y escalado responsivo basado en porcentajes.

Permite adaptar fuentes, paneles, botones, HUD y sprites a cualquier relación
de aspecto: PC panorámico, ventana estándar (800×600) o teléfono vertical.
"""

from __future__ import annotations

import pygame

from .. import config


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class UILayout:
    """Convierte coordenadas en porcentaje (0.0 .. 1.0) a píxeles del viewport."""

    def __init__(self, rect: pygame.Rect) -> None:
        self.rect = rect
        self.width = max(1, rect.width)
        self.height = max(1, rect.height)

    @property
    def is_portrait(self) -> bool:
        return self.height > self.width * 1.02

    @property
    def is_compact(self) -> bool:
        """``True`` en pantallas de teléfono o ventanas estrechas/bajas."""
        return self.is_portrait or self.width < 640 or self.height < 500

    # ------------------------------------------------------------------ #
    # Porcentajes -> píxeles
    # ------------------------------------------------------------------ #
    def x(self, pct: float) -> int:
        return round(self.rect.left + self.width * pct)

    def y(self, pct: float) -> int:
        return round(self.rect.top + self.height * pct)

    def w(self, pct: float) -> int:
        return max(1, round(self.width * pct))

    def h(self, pct: float) -> int:
        return max(1, round(self.height * pct))

    def pos(self, px: float, py: float) -> tuple[int, int]:
        return (self.x(px), self.y(py))

    def box(
        self,
        px: float,
        py: float,
        pw: float,
        ph: float,
        anchor: str = "center",
    ) -> pygame.Rect:
        """Crea un rectángulo con posición y tamaño en porcentaje del viewport."""
        rect = pygame.Rect(0, 0, self.w(pw), self.h(ph))
        setattr(rect, anchor, self.pos(px, py))
        return rect

    # ------------------------------------------------------------------ #
    # Factores de escala
    # ------------------------------------------------------------------ #
    @property
    def ui_scale(self) -> float:
        """Escala para textos, botones e iconos de interfaz (soporta 1080p/QHD)."""
        if (self.width, self.height) == config.SCREEN_SIZE:
            return 1.0
        if self.is_compact:
            return _clamp(min(self.width, self.height) / 500.0, 0.58, 3.2)
        return _clamp(min(self.width / config.SCREEN_WIDTH, self.height / config.SCREEN_HEIGHT), 0.7, 3.0)

    @property
    def entity_scale(self) -> float:
        """Escala proporcional para nave, enemigos, proyectiles y jefe."""
        if (self.width, self.height) == config.SCREEN_SIZE:
            return 1.0
        return _clamp(min(self.width / 680.0, self.height / 600.0), 0.58, 2.8)

    @property
    def horizontal_speed_scale(self) -> float:
        if self.width == config.SCREEN_WIDTH:
            return 1.0
        return _clamp(self.width / config.SCREEN_WIDTH, 0.68, 2.8)

    @property
    def vertical_speed_scale(self) -> float:
        if self.height == config.SCREEN_HEIGHT:
            return 1.0
        return _clamp(self.height / config.SCREEN_HEIGHT, 0.75, 3.8)

    def font_size(self, base: int, min_px: int = 12) -> int:
        return max(min_px, round(base * self.ui_scale))

    def scale_size(self, size: tuple[int, int]) -> tuple[int, int]:
        s = self.entity_scale
        return (max(4, round(size[0] * s)), max(4, round(size[1] * s)))
