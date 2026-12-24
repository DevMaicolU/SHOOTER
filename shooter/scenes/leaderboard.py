"""Pantalla de Leaderboard Global y comparación de estadísticas del piloto."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pygame

from .. import config
from ..ui import (
    ScrollingBackground,
    Starfield,
    UIButton,
    UILayout,
    draw_overlay,
    draw_panel,
    draw_spinner,
    draw_text,
    draw_text_fitted,
)
from .base import Scene


class LeaderboardScene(Scene):
    """Muestra el Top Global desde MySQL/API y las estadísticas comparativas del jugador."""

    def __init__(
        self,
        game,
        *,
        return_scene_factory: Callable[[], Scene] | None = None,
    ) -> None:
        super().__init__(game)
        self.return_scene_factory = return_scene_factory
        self.background = ScrollingBackground(
            self.assets.background(config.LEVELS[-1].background, size=game.screen_rect.size), 16
        )
        self.starfield = Starfield(game.screen_rect.size, count=45, seed=53)
        self.entries: list[dict[str, Any]] = []
        self.me: dict[str, Any] | None = game.api.cached_stats
        self.total_players = 0
        self.loading = True
        self.error_msg: str | None = None
        self.scroll_offset = 0

        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        compact = layout.is_compact
        btn_h = 0.062 if compact else 0.068

        self.buttons = [
            UIButton(
                "refresh", "ACTUALIZAR",
                layout.box(0.84 if compact else 0.87, 0.075, 0.26 if compact else 0.18, 0.052),
                accent=config.CYAN,
            ),
            UIButton(
                "scroll_up", "▲",
                layout.box(0.92, 0.25, 0.09 if compact else 0.055, 0.052),
                accent=config.GREY,
            ),
            UIButton(
                "scroll_down", "▼",
                layout.box(0.92, 0.56, 0.09 if compact else 0.055, 0.052),
                accent=config.GREY,
            ),
        ]

        if not self.game.api.is_authenticated:
            self.buttons.extend([
                UIButton(
                    "login", "INICIAR SESIÓN",
                    layout.box(0.32 if not compact else 0.5, 0.84 if compact else 0.91,
                               0.72 if compact else 0.30, btn_h),
                    accent=config.GREEN, active=True,
                ),
                UIButton(
                    "back", "VOLVER",
                    layout.box(0.68 if not compact else 0.5, 0.925 if compact else 0.91,
                               0.72 if compact else 0.28, btn_h),
                    accent=config.CYAN,
                ),
            ])
        else:
            self.buttons.append(
                UIButton(
                    "back", "VOLVER",
                    layout.box(0.5, 0.92, 0.72 if compact else 0.34, btn_h),
                    accent=config.CYAN,
                )
            )

    def on_enter(self) -> None:
        super().on_enter()
        self.refresh()

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = ScrollingBackground(
            self.assets.background(config.LEVELS[-1].background, size=rect.size), 16
        )
        self.starfield.resize(rect.size)
        self._rebuild_buttons()

    def refresh(self) -> None:
        self.loading = True
        self.error_msg = None

        def _done(data: dict[str, Any] | None, err: str | None) -> None:
            self.loading = False
            if err is not None or data is None:
                self.error_msg = err or "No se pudo cargar el Leaderboard."
                return
            self.entries = list(data.get("entries", []))
            self.total_players = int(data.get("total_players", len(self.entries)))
            if isinstance(data.get("me"), dict):
                self.me = data["me"]

        self.game.api.fetch_leaderboard_async(_done, limit=25)

    # ------------------------------------------------------------------ #
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            back_key = getattr(pygame, "K_AC_BACK", -1)
            if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, back_key):
                self._go_back()
                return
            if event.key == pygame.K_UP:
                self.scroll_offset = max(0, self.scroll_offset - 1)
                return
            if event.key == pygame.K_DOWN:
                self._scroll_down()
                return
            if event.key == pygame.K_r:
                self.refresh()
                return

        if event.type == pygame.MOUSEWHEEL:
            if event.y > 0:
                self.scroll_offset = max(0, self.scroll_offset - 1)
            elif event.y < 0:
                self._scroll_down()
            return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "back":
            self._go_back()
        elif action == "refresh":
            self.refresh()
        elif action == "scroll_up":
            self.scroll_offset = max(0, self.scroll_offset - 1)
        elif action == "scroll_down":
            self._scroll_down()
        elif action == "login":
            from .auth import AuthScene
            self.game.change_scene(AuthScene(self.game))

    def _scroll_down(self) -> None:
        max_scroll = max(0, len(self.entries) - 6)
        self.scroll_offset = min(max_scroll, self.scroll_offset + 1)

    def _go_back(self) -> None:
        if self.return_scene_factory is not None:
            self.game.change_scene(self.return_scene_factory())
        else:
            from .menu import MenuScene
            self.game.change_scene(MenuScene(self.game))

    # ------------------------------------------------------------------ #
    def update(self, dt: float) -> None:
        super().update(dt)
        self.background.update(dt)
        self.starfield.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self.background.draw(surface)
        draw_overlay(surface, (4, 8, 22, 155))
        self.starfield.draw(surface)
        layout = UILayout(surface.get_rect())
        compact = layout.is_compact

        # Encabezado
        draw_text_fitted(
            surface, self.assets, "LEADERBOARD GLOBAL",
            layout.font_size(32, min_px=19), config.YELLOW,
            (layout.x(0.04 if compact else 0.05), layout.y(0.055)),
            max_width=layout.w(0.64), anchor="midleft", bold=True,
        )
        subtitle = (
            f"Pilotos registrados: {self.total_players}"
            if not self.loading and not self.error_msg
            else ("Actualizando clasificación..." if self.loading else "Sin conexión al servidor")
        )
        draw_text_fitted(
            surface, self.assets, subtitle,
            layout.font_size(14, min_px=10), config.GREY,
            (layout.x(0.04 if compact else 0.05), layout.y(0.105)),
            max_width=layout.w(0.75), anchor="midleft",
        )

        # Panel de tabla global
        table_rect = layout.box(0.46, 0.39, 0.84 if compact else 0.82, 0.48, anchor="center")
        draw_panel(surface, table_rect, fill=(10, 15, 36, 215), border=config.CYAN)
        self._draw_table(surface, layout, table_rect)

        # Panel de estadísticas y comparación del jugador
        stats_cy = 0.725 if (compact and not self.game.api.is_authenticated) else 0.745
        stats_h = 0.14 if (compact and not self.game.api.is_authenticated) else 0.19
        stats_rect = layout.box(0.5, stats_cy, 0.92 if compact else 0.88, stats_h, anchor="center")
        draw_panel(surface, stats_rect, fill=(12, 22, 46, 225), border=config.TEAL)
        self._draw_my_stats(surface, layout, stats_rect)

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=17 if compact else 18)

    def _draw_table(self, surface: pygame.Surface, layout: UILayout, rect: pygame.Rect) -> None:
        compact = layout.is_compact
        pad = max(10, layout.w(0.02))
        inner_l = rect.left + pad
        inner_w = rect.width - pad * 2
        header_y = rect.top + max(10, layout.h(0.018))

        if compact:
            cols = [("#", 0.0), ("Piloto", 0.13), ("Mejor", 0.56), ("Vict", 0.75), ("Nv", 0.90)]
        else:
            cols = [
                ("#", 0.0), ("Piloto", 0.09), ("Mejor Pts", 0.38),
                ("Victorias", 0.54), ("Partidas", 0.67), ("Bajas", 0.79), ("Nivel", 0.90),
            ]

        head_font = self.assets.font(layout.font_size(15 if not compact else 13, min_px=10), bold=True)
        for title, frac in cols:
            draw_text(surface, head_font, title, config.CYAN, (inner_l + int(inner_w * frac), header_y),
                      shadow=False)

        div_y = header_y + head_font.get_height() + 5
        pygame.draw.line(surface, (60, 110, 160), (inner_l, div_y), (inner_l + inner_w, div_y), 1)

        if self.loading and not self.entries:
            draw_spinner(surface, (rect.centerx, rect.centery - 18), 16, self.time, config.CYAN)
            draw_text_fitted(
                surface, self.assets, "Cargando ranking global...",
                layout.font_size(16, min_px=12), config.WHITE,
                (rect.centerx, rect.centery + 18), inner_w,
            )
            return

        if self.error_msg and not self.entries:
            draw_text_fitted(
                surface, self.assets, self.error_msg,
                layout.font_size(15, min_px=11), config.ORANGE,
                rect.center, inner_w,
            )
            return

        if not self.entries:
            draw_text_fitted(
                surface, self.assets, "Aún no hay puntuaciones registradas. ¡Sé el primero!",
                layout.font_size(16, min_px=12), config.GREY,
                rect.center, inner_w,
            )
            return

        row_font = self.assets.font(layout.font_size(15 if not compact else 13, min_px=10))
        row_h = max(row_font.get_height() + 10, layout.h(0.044))
        visible_rows = max(1, (rect.bottom - div_y - 10) // row_h)
        current_user = (self.game.api.username or "").lower()

        y = div_y + 6
        for entry in self.entries[self.scroll_offset : self.scroll_offset + visible_rows]:
            rank = int(entry.get("rank", 0))
            uname = str(entry.get("username", ""))
            is_me = bool(current_user and uname.lower() == current_user)
            row_rect = pygame.Rect(inner_l - 4, y - 2, inner_w + 8, row_h - 3)

            if is_me:
                draw_panel(surface, row_rect, fill=(20, 62, 74, 190), border=config.TEAL, radius=6)
            elif rank <= 3:
                tint = {1: (72, 58, 16, 120), 2: (45, 58, 76, 110), 3: (68, 38, 22, 110)}[rank]
                row_bg = pygame.Surface(row_rect.size, pygame.SRCALPHA)
                row_bg.fill(tint)
                surface.blit(row_bg, row_rect.topleft)

            rank_color = {1: config.YELLOW, 2: config.CYAN, 3: config.ORANGE}.get(rank, config.WHITE)
            text_color = config.TEAL if is_me else config.WHITE

            if compact:
                values = [
                    (f"#{rank}", rank_color),
                    (uname[:13], text_color),
                    (str(entry.get("best_score", 0)), config.YELLOW if rank == 1 else text_color),
                    (str(entry.get("victories", 0)), config.GREEN),
                    (f"N{entry.get('highest_level', 1)}", config.GREY),
                ]
            else:
                values = [
                    (f"#{rank}", rank_color),
                    (uname[:16], text_color),
                    (str(entry.get("best_score", 0)), config.YELLOW if rank == 1 else text_color),
                    (str(entry.get("victories", 0)), config.GREEN),
                    (str(entry.get("games_played", 0)), text_color),
                    (str(entry.get("total_kills", 0)), text_color),
                    (f"Nv.{entry.get('highest_level', 1)}", config.CYAN),
                ]

            for (val, col), (_, frac) in zip(values, cols, strict=True):
                draw_text(
                    surface, row_font, val, col,
                    (inner_l + int(inner_w * frac), y + 2), shadow=False,
                )
            y += row_h

    def _draw_my_stats(self, surface: pygame.Surface, layout: UILayout, rect: pygame.Rect) -> None:
        if not self.game.api.is_authenticated or self.me is None:
            draw_text_fitted(
                surface, self.assets,
                "Inicia sesión o crea una cuenta para guardar tus estadísticas y comparar tu puesto.",
                layout.font_size(15, min_px=11), config.GREY,
                rect.center, rect.width - 24,
            )
            return

        rank = self.me.get("rank")
        total = self.me.get("total_players", self.total_players)
        rank_txt = f"Puesto #{rank} de {total}" if rank else "Sin puesto aún"
        header = f"TUS ESTADÍSTICAS  ·  {self.me.get('username', '')}  ({rank_txt})"
        draw_text_fitted(
            surface, self.assets, header,
            layout.font_size(17, min_px=11), config.TEAL,
            (rect.centerx, rect.top + max(8, layout.h(0.015))),
            rect.width - 20, anchor="midtop", bold=True,
        )

        line1 = (
            f"Mejor: {self.me.get('best_score', 0)} pts   ·   "
            f"Partidas: {self.me.get('games_played', 0)}   ·   "
            f"Victorias: {self.me.get('victories', 0)} ({self.me.get('win_rate', 0)}%)"
        )
        line2 = (
            f"Derrotas: {self.me.get('losses', 0)}   ·   "
            f"Reinicios: {self.me.get('restarts', 0)}   ·   "
            f"Bajas: {self.me.get('total_kills', 0)}   ·   "
            f"Combo Máx: x{self.me.get('best_combo', 1)}"
        )
        draw_text_fitted(
            surface, self.assets, line1,
            layout.font_size(15, min_px=10), config.WHITE,
            (rect.centerx, rect.centery - max(2, layout.h(0.008))),
            rect.width - 20, anchor="center",
        )
        draw_text_fitted(
            surface, self.assets, line2,
            layout.font_size(14, min_px=10), config.GREY,
            (rect.centerx, rect.centery + max(14, layout.h(0.028))),
            rect.width - 20, anchor="center",
        )

        gap = int(self.me.get("points_to_next_rank", 0))
        cmp_text = (
            "¡Eres el #1 del Leaderboard Global!"
            if rank == 1 and self.me.get("best_score", 0) > 0
            else (
                f"Te faltan {gap} pts para superar al siguiente puesto"
                if gap > 0
                else "¡Juega una partida para subir en la tabla!"
            )
        )
        draw_text_fitted(
            surface, self.assets, cmp_text,
            layout.font_size(14, min_px=10), config.YELLOW,
            (rect.centerx, rect.bottom - max(7, layout.h(0.014))),
            rect.width - 20, anchor="midbottom", bold=True,
        )
