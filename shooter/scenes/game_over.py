"""Pantalla de Game Over responsiva con guardado en Leaderboard y acceso al ranking."""

from __future__ import annotations

import pygame

from .. import config
from ..ui import UIButton, UILayout, blink, draw_panel, draw_text_fitted
from .base import Scene


class GameOverScene(Scene):
    """Muestra la puntuación final, guarda el intento en MySQL/API y ofrece reintentar."""

    def __init__(self, game, level_index: int, level_start_score: int, final_score: int) -> None:
        super().__init__(game)
        self.level_index = level_index
        self.level_start_score = level_start_score
        self.final_score = final_score
        level = config.LEVELS[level_index]
        self.new_record = game.finish_run("gameover", final_score, level.number)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        level = config.LEVELS[self.level_index]
        btn_w = 0.80 if layout.is_compact else 0.48
        btn_h = 0.068 if layout.is_compact else 0.076
        self.buttons = [
            UIButton(
                "retry", f"REINTENTAR NIVEL {level.number}",
                layout.box(0.5, 0.635, btn_w, btn_h),
                accent=config.GREEN, active=True,
            ),
            UIButton(
                "leaderboard", "VER LEADERBOARD",
                layout.box(0.5, 0.725, btn_w, btn_h),
                accent=config.YELLOW,
            ),
            UIButton(
                "menu", "VOLVER AL MENÚ",
                layout.box(0.5, 0.815, btn_w, btn_h),
                accent=config.CYAN,
            ),
        ]

    def on_resize(self, rect: pygame.Rect) -> None:
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            back_key = getattr(pygame, "K_AC_BACK", -1)
            if event.key == pygame.K_r:
                self._retry()
                return
            if event.key == pygame.K_l:
                self._open_leaderboard()
                return
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, back_key):
                self._go_to_menu()
                return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "retry":
            self._retry()
        elif action == "leaderboard":
            self._open_leaderboard()
        elif action == "menu":
            self._go_to_menu()

    def _retry(self) -> None:
        from .gameplay import GameplayScene
        self.game.start_new_run(level_number=config.LEVELS[self.level_index].number)
        self.game.change_scene(GameplayScene(self.game, self.level_index, self.level_start_score))

    def _open_leaderboard(self) -> None:
        from .leaderboard import LeaderboardScene
        self.game.change_scene(
            LeaderboardScene(self.game, return_scene_factory=lambda: self)
        )

    def _go_to_menu(self) -> None:
        from .menu import MenuScene
        self.game.change_scene(MenuScene(self.game))

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((8, 6, 16))
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)
        max_w = layout.w(0.90)
        level = config.LEVELS[self.level_index]

        draw_text_fitted(
            surface, self.assets, "GAME OVER",
            layout.font_size(config.FONT_SIZE_TITLE, min_px=34),
            config.RED, (cx, layout.y(0.165)), max_w, bold=True,
        )

        card = layout.box(0.5, 0.405, 0.86 if layout.is_compact else 0.60, 0.27, anchor="center")
        draw_panel(surface, card, fill=(18, 12, 28, 220), border=config.RED)

        draw_text_fitted(
            surface, self.assets, f"Caíste en el Nivel {level.number}: {level.name}",
            layout.font_size(17, min_px=12), config.GREY,
            (card.centerx, card.top + layout.h(0.036)), card.width - 20,
        )
        draw_text_fitted(
            surface, self.assets, f"Puntuación: {self.final_score}",
            layout.font_size(config.FONT_SIZE_MEDIUM, min_px=18), config.WHITE,
            (card.centerx, card.top + layout.h(0.105)), card.width - 20, bold=True,
        )

        if self.new_record:
            if blink(int(self.time)):
                draw_text_fitted(
                    surface, self.assets, "¡NUEVO RÉCORD!",
                    layout.font_size(22, min_px=14), config.YELLOW,
                    (card.centerx, card.top + layout.h(0.168)), card.width - 20, bold=True,
                )
        else:
            draw_text_fitted(
                surface, self.assets, f"Récord: {self.game.highscore}",
                layout.font_size(20, min_px=14), config.YELLOW,
                (card.centerx, card.top + layout.h(0.168)), card.width - 20,
            )

        # Estado de sincronización con MySQL/Leaderboard
        if self.game.api.is_authenticated:
            res = self.game.last_run_result
            if isinstance(res, dict) and isinstance(res.get("stats"), dict):
                st = res["stats"]
                sync_txt = (
                    f"Guardado en Leaderboard  ·  Puesto #{st.get('rank', '?')} "
                    f"de {st.get('total_players', '?')}"
                )
                sync_col = config.TEAL
            elif self.game.last_run_error:
                sync_txt = "Sin conexión: partida en cola para sincronizar"
                sync_col = config.ORANGE
            else:
                sync_txt = "Guardando estadísticas en el Leaderboard..."
                sync_col = config.GREY
            draw_text_fitted(
                surface, self.assets, sync_txt,
                layout.font_size(14, min_px=10), sync_col,
                (card.centerx, card.bottom - layout.h(0.032)), card.width - 18,
            )

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=19)

        draw_text_fitted(
            surface, self.assets, "[R] Reintentar  ·  [L] Leaderboard  ·  [ENTER] Menú",
            layout.font_size(14, min_px=10), config.GREY,
            (cx, layout.y(0.915)), max_w,
        )
