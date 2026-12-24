"""Pantalla de instrucciones visual con tarjetas y badges de mejoras para PC y móvil."""

from __future__ import annotations

import pygame

from .. import config
from ..ui import (
    Starfield,
    UIButton,
    UILayout,
    draw_overlay,
    draw_panel,
    draw_text,
    draw_text_fitted,
    wrap_text,
)
from .base import Scene

POWERUP_LEGEND = (
    ("W", config.CYAN, "Láser Triple"),
    ("R", config.YELLOW, "Fuego Rápido"),
    ("S", config.TEAL, "Escudo"),
    ("+", config.GREEN, "+1 Vida"),
    ("N", config.MAGENTA, "Carga Nova"),
)


class InstructionsScene(Scene):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.background = self.assets.background("instructions_bg.jpg", size=game.screen_rect.size)
        self.starfield = Starfield(game.screen_rect.size, count=45, seed=19)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        btn_w = 0.72 if layout.is_compact else 0.34
        btn_h = 0.065 if layout.is_compact else 0.072
        self.buttons = [
            UIButton(
                "back", "VOLVER AL MENÚ",
                layout.box(0.5, 0.905, btn_w, btn_h),
                accent=config.CYAN, active=True,
            ),
        ]

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self.assets.background("instructions_bg.jpg", size=rect.size)
        self.starfield.resize(rect.size)
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        back_key = getattr(pygame, "K_AC_BACK", -1)
        back_keys = (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN, pygame.K_e, back_key)
        if event.type == pygame.KEYDOWN and event.key in back_keys:
            self._go_back()
            return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "back":
            self._go_back()

    def _go_back(self) -> None:
        from .menu import MenuScene
        self.game.change_scene(MenuScene(self.game))

    def update(self, dt: float) -> None:
        super().update(dt)
        self.starfield.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.background, (0, 0))
        draw_overlay(surface, (6, 10, 26, 150))
        self.starfield.draw(surface)
        layout = UILayout(surface.get_rect())
        compact = layout.is_compact
        cx = layout.x(0.5)

        draw_text_fitted(
            surface, self.assets, "CÓMO JUGAR",
            layout.font_size(34, min_px=22), config.WHITE,
            (cx, layout.y(0.068)), layout.w(0.88), bold=True,
        )

        card_w = 0.92 if compact else 0.84
        # Tarjeta 1: Controles
        c1 = layout.box(0.5, 0.225, card_w, 0.19, anchor="center")
        draw_panel(surface, c1, fill=(12, 18, 42, 220), border=config.CYAN, radius=14)
        controls_lines = (
            [
                "Mueve tu nave con < > o arrastrando el dedo por la pantalla.",
                "Mantén FUEGO o activa AUTO disparo. Toca NOVA al llegar al 100%.",
            ]
            if compact
            else [
                "PC: Flechas o A / D para mover · ESPACIO para disparar · SHIFT / X para Nova.",
                "Teléfono: Botones < > o arrastrar dedo · FUEGO / AUTO · NOVA al 100%.",
            ]
        )
        self._draw_card_text(surface, layout, c1, "CONTROLES", config.CYAN, controls_lines)

        # Tarjeta 2: Mejoras con iconos visuales
        c2 = layout.box(0.5, 0.445, card_w, 0.20, anchor="center")
        draw_panel(surface, c2, fill=(12, 18, 42, 220), border=config.YELLOW, radius=14)
        self._draw_powerup_card(surface, layout, c2)

        # Tarjeta 3: Combos, Nova y Campaña
        c3 = layout.box(0.5, 0.685, card_w, 0.23, anchor="center")
        draw_panel(surface, c3, fill=(12, 18, 42, 220), border=config.MAGENTA, radius=14)
        mission_lines = [
            "Encadena bajas seguidas sin recibir daño para multiplicar puntos hasta x5.",
            f"Supera los {len(config.LEVELS)} niveles y derrota al Acorazado Nodriza OMEGA.",
            "Tu puntuación y estadísticas se guardan automáticamente en el Ranking Global.",
        ]
        self._draw_card_text(surface, layout, c3, "MISIÓN Y RANKING", config.MAGENTA, mission_lines)

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=19)

    def _draw_card_text(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        rect: pygame.Rect,
        title: str,
        title_color: tuple[int, int, int],
        lines: list[str],
    ) -> None:
        pad_x = max(14, layout.w(0.028))
        title_rect = draw_text_fitted(
            surface, self.assets, title,
            layout.font_size(17, min_px=12), title_color,
            (rect.left + pad_x, rect.top + max(10, layout.h(0.016))),
            max_width=rect.width - pad_x * 2, anchor="topleft", bold=True, shadow=False,
        )
        font = self.assets.font(layout.font_size(15 if not layout.is_compact else 13, min_px=10))
        y = title_rect.bottom + max(6, layout.h(0.01))
        for line in lines:
            for wrapped in wrap_text(font, line, rect.width - pad_x * 2):
                if y + font.get_height() <= rect.bottom - 8:
                    draw_text(surface, font, wrapped, config.WHITE, (rect.left + pad_x, y), shadow=False)
                    y += font.get_height() + 3

    def _draw_powerup_card(self, surface: pygame.Surface, layout: UILayout, rect: pygame.Rect) -> None:
        pad_x = max(14, layout.w(0.028))
        title_rect = draw_text_fitted(
            surface, self.assets, "MEJORAS EN COMBATE",
            layout.font_size(17, min_px=12), config.YELLOW,
            (rect.left + pad_x, rect.top + max(10, layout.h(0.016))),
            max_width=rect.width - pad_x * 2, anchor="topleft", bold=True, shadow=False,
        )

        n = len(POWERUP_LEGEND)
        col_w = (rect.width - pad_x * 2) / n
        badge_r = max(11, min(18, int(min(col_w * 0.28, rect.height * 0.22))))
        badge_y = title_rect.bottom + max(14, int((rect.bottom - title_rect.bottom) * 0.34))
        glyph_font = self.assets.font(max(11, int(badge_r * 1.15)), bold=True)

        for idx, (glyph, color, label) in enumerate(POWERUP_LEGEND):
            bx = round(rect.left + pad_x + col_w * (idx + 0.5))
            pygame.draw.circle(surface, (18, 24, 48), (bx, badge_y), badge_r)
            pygame.draw.circle(surface, color, (bx, badge_y), badge_r, width=2)
            draw_text(surface, glyph_font, glyph, config.WHITE, (bx, badge_y), anchor="center", shadow=False)
            draw_text_fitted(
                surface, self.assets, label,
                layout.font_size(13, min_px=9), config.WHITE,
                (bx, badge_y + badge_r + 6),
                max_width=max(36, int(col_w - 6)), anchor="midtop", shadow=False, min_size=9,
            )
