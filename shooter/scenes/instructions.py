"""Pantalla de instrucciones responsiva en porcentaje para PC y teléfono."""

from __future__ import annotations

import pygame

from .. import config
from ..ui import UIButton, UILayout, draw_overlay, draw_panel, draw_text, draw_text_fitted, wrap_text
from .base import Scene


def build_instructions() -> list[tuple[str, tuple[int, int, int]]]:
    """Genera las líneas de ayuda a partir de la configuración actual."""
    return [
        ("CONTROLES EN PC", config.CYAN),
        ("Mover: Flechas o A / D  ·  Disparar: ESPACIO  ·  Nova: SHIFT / X", config.WHITE),
        ("Pausa: P / ESC  ·  Sonido: M  ·  Táctil: T  ·  Vista Móvil: F4", config.WHITE),
        ("CONTROLES EN TELÉFONO / TÁCTIL", config.TEAL),
        ("Usa los botones < > o arrastra tu dedo por la pantalla para mover la nave.", config.WHITE),
        ("Mantén FUEGO o activa AUTO disparo. Toca NOVA cuando llegue al 100%.", config.WHITE),
        ("MEJORAS Y COMBOS", config.YELLOW),
        ("[W] Láser Triple · [R] Fuego Rápido · [S] Escudo · [+] Vida · [N] Nova", config.WHITE),
        ("Encadena bajas sin daño para multiplicar puntos hasta x5.", config.WHITE),
        (f"CAMPAÑA ({len(config.LEVELS)} NIVELES + FINAL)", config.MAGENTA),
        (
            "Supera exploradores, cazadores, meteoritos, interceptores, artilleros "
            "y derrota al Acorazado Nodriza OMEGA en el Nivel 7 para salvar la galaxia.",
            config.WHITE,
        ),
    ]


class InstructionsScene(Scene):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.background = self.assets.background("instructions_bg.jpg", size=game.screen_rect.size)
        self.lines = build_instructions()
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        btn_w = 0.68 if layout.is_compact else 0.36
        btn_h = 0.068 if layout.is_compact else 0.075
        self.buttons = [
            UIButton(
                "back", "VOLVER AL MENÚ",
                layout.box(0.5, 0.89, btn_w, btn_h),
                accent=config.CYAN,
            ),
        ]

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self.assets.background("instructions_bg.jpg", size=rect.size)
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        back_keys = (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN, pygame.K_e)
        if event.type == pygame.KEYDOWN and event.key in back_keys:
            self._go_back()
            return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "back":
            self._go_back()
            return

        # Compatibilidad con clic directo en el fondo
        if (
            event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and not getattr(event, "touch", False)
            and not any(b.rect.collidepoint(event.pos) for b in self.buttons)
        ):
            self._go_back()

    def _go_back(self) -> None:
        from .menu import MenuScene
        self.game.change_scene(MenuScene(self.game))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.background, (0, 0))
        draw_overlay(surface, (0, 0, 0, 105))
        layout = UILayout(surface.get_rect())

        margin_x = layout.w(0.04 if layout.is_compact else 0.07)
        margin_y = layout.h(0.035 if layout.is_compact else 0.05)
        panel = pygame.Rect(margin_x, margin_y, layout.width - margin_x * 2, layout.height - margin_y * 2)
        draw_panel(surface, panel)

        title_rect = draw_text_fitted(
            surface, self.assets, "CÓMO JUGAR",
            layout.font_size(config.FONT_SIZE_LARGE, min_px=22),
            config.WHITE,
            (panel.centerx, panel.top + layout.h(0.025)),
            max_width=panel.width - 28,
            anchor="midtop", bold=True,
        )

        # Ajustar tamaño de texto automáticamente para que quepa todo sin recortar
        content_left = panel.left + max(14, layout.w(0.035))
        content_width = max(120, panel.width - max(28, layout.w(0.07)))
        top_y = title_rect.bottom + max(10, layout.h(0.02))
        bottom_limit = self.buttons[0].rect.top - max(10, layout.h(0.018))
        avail_h = max(80, bottom_limit - top_y)

        base_px = layout.font_size(18 if not layout.is_compact else 16, min_px=11)
        rendered_rows: list[tuple[str, tuple[int, int, int], bool]] = []
        chosen_font = self.assets.font(base_px)
        line_step = chosen_font.get_height() + 4

        for font_px in range(base_px, 10, -1):
            body_font = self.assets.font(font_px)
            head_font = self.assets.font(font_px + 1, bold=True)
            rows: list[tuple[str, tuple[int, int, int], bool]] = []
            total_h = 0
            for text, color in self.lines:
                is_header = color != config.WHITE
                fnt = head_font if is_header else body_font
                if is_header and rows:
                    total_h += max(4, font_px // 3)
                for wrapped in wrap_text(fnt, text, content_width):
                    rows.append((wrapped, color, is_header))
                    total_h += fnt.get_height() + 3
            if total_h <= avail_h or font_px == 11:
                rendered_rows = rows
                chosen_font = body_font
                line_step = body_font.get_height() + 3
                break

        head_font = self.assets.font(chosen_font.get_height() - 1, bold=True)
        y = top_y
        for idx, (text, color, is_header) in enumerate(rendered_rows):
            if is_header and idx > 0:
                y += max(4, line_step // 4)
            if y + line_step > bottom_limit:
                break
            fnt = head_font if is_header else chosen_font
            draw_text(surface, fnt, text, color, (content_left, y), shadow=False)
            y += fnt.get_height() + 3

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=19)
