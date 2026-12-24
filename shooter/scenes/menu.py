"""Pantalla de inicio (menú principal) responsiva con cuenta y acceso al Leaderboard."""

from __future__ import annotations

import math

import pygame

from .. import config
from ..ui import ScrollingBackground, UIButton, UILayout, draw_panel, draw_text_fitted
from .base import Scene


class MenuScene(Scene):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.background = self._build_background(game.screen_rect.size)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _build_background(self, size: tuple[int, int]) -> ScrollingBackground:
        return ScrollingBackground(self.assets.background(config.LEVELS[0].background, size=size), 22)

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        compact = layout.is_compact
        btn_w = 0.80 if compact else 0.46
        btn_h = 0.064 if compact else 0.072
        half_gap = 0.02 if compact else 0.015
        pair_w = (btn_w - half_gap) / 2
        left_x = 0.5 - (pair_w / 2 + half_gap / 2)
        right_x = 0.5 + (pair_w / 2 + half_gap / 2)

        touch_label = f"Táctil: {self.game.touch_mode.upper()}"
        view_label = "Vista: PC" if layout.is_portrait else "Vista: Teléfono"
        mute_label = "Sonido: OFF" if self.assets.muted else "Sonido: ON"
        acct_label = "CERRAR SESIÓN" if self.game.api.is_authenticated else "INICIAR SESIÓN"

        self.buttons = [
            UIButton(
                "account", acct_label,
                layout.box(0.84 if compact else 0.87, 0.045, 0.28 if compact else 0.20, 0.048),
                accent=config.TEAL if not self.game.api.is_authenticated else config.ORANGE,
            ),
            UIButton(
                "play", "JUGAR CAMPAÑA",
                layout.box(0.5, 0.48, btn_w, btn_h),
                accent=config.GREEN, active=True,
            ),
            UIButton(
                "leaderboard", "LEADERBOARD & STATS",
                layout.box(0.5, 0.562, btn_w, btn_h),
                accent=config.YELLOW,
            ),
            UIButton(
                "instructions", "CÓMO JUGAR",
                layout.box(0.5, 0.642, btn_w, btn_h * 0.94),
                accent=config.CYAN,
            ),
            UIButton(
                "touch", touch_label,
                layout.box(left_x, 0.722, pair_w, btn_h * 0.90),
                accent=config.TEAL, active=self.game.touch_controls_enabled,
            ),
            UIButton(
                "view", view_label,
                layout.box(right_x, 0.722, pair_w, btn_h * 0.90),
                accent=config.PURPLE, active=layout.is_portrait,
            ),
            UIButton(
                "mute", mute_label,
                layout.box(left_x, 0.798, pair_w, btn_h * 0.86),
                accent=config.YELLOW, active=not self.assets.muted,
            ),
            UIButton(
                "quit", "SALIR",
                layout.box(right_x, 0.798, pair_w, btn_h * 0.86),
                accent=config.RED,
            ),
        ]

    # ------------------------------------------------------------------ #
    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self._build_background(rect.size)
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.is_confirm(event):
            self._start_game()
            return
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_i:
                self._open_instructions()
                return
            if event.key == pygame.K_l:
                self._open_leaderboard()
                return
            if event.key == pygame.K_ESCAPE:
                self.game.quit()
                return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "play":
            self._start_game()
        elif action == "leaderboard":
            self._open_leaderboard()
        elif action == "instructions":
            self._open_instructions()
        elif action == "account":
            self._handle_account_button()
        elif action == "touch":
            self.game.cycle_touch_mode()
            self._rebuild_buttons()
        elif action == "view":
            self.game.toggle_mobile_window()
        elif action == "mute":
            self.assets.toggle_mute()
            self._rebuild_buttons()
        elif action == "quit":
            self.game.quit()

    def _start_game(self) -> None:
        from .gameplay import GameplayScene
        self.game.start_new_run(level_number=1)
        self.game.change_scene(GameplayScene(self.game, level_index=0, score=0))

    def _open_instructions(self) -> None:
        from .instructions import InstructionsScene
        self.game.change_scene(InstructionsScene(self.game))

    def _open_leaderboard(self) -> None:
        from .leaderboard import LeaderboardScene
        self.game.change_scene(LeaderboardScene(self.game, return_scene_factory=lambda: MenuScene(self.game)))

    def _handle_account_button(self) -> None:
        from .auth import AuthScene
        if self.game.api.is_authenticated:
            self.game.api.logout()
        self.game.change_scene(AuthScene(self.game))

    # ------------------------------------------------------------------ #
    def update(self, dt: float) -> None:
        super().update(dt)
        self.background.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self.background.draw(surface)
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)
        max_w = layout.w(0.90)

        # Barra superior con estado de cuenta
        pill = layout.box(0.35 if layout.is_compact else 0.36, 0.045,
                          0.64 if layout.is_compact else 0.66, 0.048, anchor="center")
        draw_panel(surface, pill, fill=(12, 18, 42, 195),
                   border=config.TEAL if self.game.api.is_authenticated else config.GREY, radius=8)
        if self.game.api.is_authenticated:
            stats = self.game.api.cached_stats or {}
            best = max(self.game.highscore, int(stats.get("best_score", 0)))
            rank = stats.get("rank")
            rank_str = f" · #{rank}" if rank else ""
            acct_text = f"Piloto: {self.game.api.username}{rank_str} · Mejor: {best}"
            acct_col = config.TEAL
        else:
            acct_text = "Modo local (Inicia sesión para guardar en Leaderboard)"
            acct_col = config.GREY
        draw_text_fitted(
            surface, self.assets, acct_text,
            layout.font_size(14, min_px=10), acct_col,
            pill.center, max_width=pill.width - 12, anchor="center", bold=True, shadow=False,
        )

        draw_text_fitted(
            surface, self.assets, "BIENVENIDO A",
            layout.font_size(24, min_px=14), config.WHITE,
            (cx, layout.y(0.115)), max_w, bold=True,
        )
        draw_text_fitted(
            surface, self.assets, config.TITLE,
            layout.font_size(config.FONT_SIZE_TITLE, min_px=34), config.CYAN,
            (cx, layout.y(0.19)), max_w, bold=True,
        )
        draw_text_fitted(
            surface, self.assets,
            f"{len(config.LEVELS)} Niveles  ·  Jefe Final OMEGA  ·  Leaderboard MySQL",
            layout.font_size(15, min_px=11), config.GREY,
            (cx, layout.y(0.252)), max_w,
        )

        # Nave flotando con escala proporcional
        ship_size = layout.scale_size((92, 70))
        ship = self.assets.image(config.PLAYER_IMAGE, size=ship_size)
        bob = math.sin(self.time / 380) * max(4, layout.h(0.011))
        ship_rect = ship.get_rect(center=(cx, round(layout.y(0.355) + bob)))
        surface.blit(ship, ship_rect)

        for btn in self.buttons:
            font_sz = 14 if btn.action == "account" else (18 if layout.is_compact else 19)
            btn.draw(surface, self.assets, layout, base_font_size=font_sz)

        draw_text_fitted(
            surface, self.assets, f"Récord local: {self.game.highscore}",
            layout.font_size(21, min_px=14), config.YELLOW,
            (cx, layout.y(0.895)), max_w, bold=True,
        )
        draw_text_fitted(
            surface, self.assets,
            f"Hecho por {config.AUTHOR}  ·  v{config.VERSION}  ·  [L] Ranking · [F4] Móvil",
            layout.font_size(14, min_px=10), config.GREY,
            (cx, layout.y(0.955)), max_w,
        )
