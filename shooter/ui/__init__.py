"""Componentes de interfaz: layout porcentual, controles táctiles, textos, HUD y fondos."""

from .background import ScrollingBackground
from .hud import HUD
from .layout import UILayout
from .starfield import Starfield, draw_spinner
from .touch import GameplayTouchOverlay, extract_pointer_event
from .widgets import (
    UIButton,
    blink,
    draw_overlay,
    draw_panel,
    draw_text,
    draw_text_fitted,
    fit_font,
    wrap_text,
)

__all__ = [
    "GameplayTouchOverlay",
    "HUD",
    "ScrollingBackground",
    "Starfield",
    "UIButton",
    "UILayout",
    "blink",
    "draw_overlay",
    "draw_panel",
    "draw_spinner",
    "draw_text",
    "draw_text_fitted",
    "extract_pointer_event",
    "fit_font",
    "wrap_text",
]
