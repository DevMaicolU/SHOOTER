"""Utilidades para dibujar texto, botones táctiles y paneles de interfaz."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from .. import config
from ..assets import AssetManager
from .layout import UILayout

Color = tuple[int, int, int] | str


def draw_text(
    surface: pygame.Surface,
    font: pygame.font.Font,
    text: str,
    color: Color,
    position: tuple[int, int],
    anchor: str = "topleft",
    shadow: bool = True,
) -> pygame.Rect:
    """Dibuja ``text`` anclado en ``position`` y devuelve su rectángulo.

    ``anchor`` puede ser cualquier atributo de ``pygame.Rect``
    (``"center"``, ``"midtop"``, ``"topright"``...).
    """
    rendered = font.render(text, True, color)
    rect = rendered.get_rect(**{anchor: position})
    if shadow:
        shadow_surf = font.render(text, True, config.BLACK)
        surface.blit(shadow_surf, rect.move(2, 2))
    surface.blit(rendered, rect)
    return rect


def fit_font(
    assets: AssetManager,
    text: str,
    base_size: int,
    max_width: int,
    *,
    bold: bool = False,
    name: str = config.FONT_MAIN,
    min_size: int = 11,
) -> pygame.font.Font:
    """Devuelve la fuente más grande (<= ``base_size``) en la que cabe ``text``."""
    size = max(min_size, base_size)
    max_w = max(20, max_width)
    while size > min_size:
        font = assets.font(size, name=name, bold=bold)
        if font.size(text)[0] <= max_w:
            return font
        size -= 2
    return assets.font(min_size, name=name, bold=bold)


def draw_text_fitted(
    surface: pygame.Surface,
    assets: AssetManager,
    text: str,
    base_size: int,
    color: Color,
    position: tuple[int, int],
    max_width: int,
    *,
    anchor: str = "center",
    bold: bool = False,
    name: str = config.FONT_MAIN,
    shadow: bool = True,
    min_size: int = 11,
) -> pygame.Rect:
    """Dibuja texto reduciendo el tamaño de fuente si supera ``max_width``."""
    font = fit_font(assets, text, base_size, max_width, bold=bold, name=name, min_size=min_size)
    return draw_text(surface, font, text, color, position, anchor=anchor, shadow=shadow)


def wrap_text(font: pygame.font.Font, text: str, max_width: int) -> list[str]:
    """Divide un párrafo en líneas que no superen ``max_width`` píxeles."""
    if not text:
        return [""]
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if not current or font.size(candidate)[0] <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_overlay(surface: pygame.Surface, color: tuple[int, int, int, int] = config.DARK_OVERLAY) -> None:
    """Oscurece toda la pantalla con una capa semitransparente."""
    overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
    overlay.fill(color)
    surface.blit(overlay, (0, 0))


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fill: tuple[int, int, int, int] = (10, 15, 35, 200),
    border: tuple[int, int, int] = config.CYAN,
    radius: int = 14,
) -> None:
    """Dibuja un panel redondeado semitransparente."""
    if rect.width <= 0 or rect.height <= 0:
        return
    panel = pygame.Surface(rect.size, pygame.SRCALPHA)
    r = min(radius, rect.width // 2, rect.height // 2)
    pygame.draw.rect(panel, fill, panel.get_rect(), border_radius=r)
    pygame.draw.rect(panel, border, panel.get_rect(), width=2, border_radius=r)
    surface.blit(panel, rect)


def blink(time_ms: int, period_ms: int = 900) -> bool:
    """Devuelve ``True`` la mitad del periodo (para textos parpadeantes)."""
    return (time_ms % period_ms) < period_ms * 0.6


@dataclass
class UIButton:
    """Botón interactivo reutilizable para ratón y pantalla táctil."""

    action: str
    label: str
    rect: pygame.Rect
    accent: tuple[int, int, int] = config.CYAN
    active: bool = False
    pressed: bool = False
    hovered: bool = False

    def draw(
        self,
        surface: pygame.Surface,
        assets: AssetManager,
        layout: UILayout,
        *,
        base_font_size: int = 22,
    ) -> None:
        if self.rect.width <= 0 or self.rect.height <= 0:
            return
        if self.pressed:
            fill = (
                min(255, self.accent[0] // 2 + 25),
                min(255, self.accent[1] // 2 + 25),
                min(255, self.accent[2] // 2 + 25),
                235,
            )
            border = config.WHITE
        elif self.active:
            fill = (self.accent[0] // 3, self.accent[1] // 3, self.accent[2] // 3, 215)
            border = self.accent
        elif self.hovered:
            fill = (25, 38, 72, 225)
            border = config.YELLOW
        else:
            fill = (14, 20, 44, 195)
            border = self.accent

        radius = max(8, min(16, self.rect.height // 3))
        draw_panel(surface, self.rect, fill=fill, border=border, radius=radius)

        text_color = config.WHITE if not self.hovered else config.YELLOW
        draw_text_fitted(
            surface,
            assets,
            self.label,
            layout.font_size(base_font_size, min_px=12),
            text_color,
            self.rect.center,
            max_width=max(20, self.rect.width - 14),
            anchor="center",
            bold=True,
            shadow=True,
        )
