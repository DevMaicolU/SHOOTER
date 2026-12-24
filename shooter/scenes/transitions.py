"""Pantallas de transición: nivel completado y final cinematográfico de campaña."""

from __future__ import annotations

import math
import random

import pygame

from .. import config
from ..entities import ParticleSystem
from ..ui import (
    UIButton,
    UILayout,
    draw_overlay,
    draw_panel,
    draw_text,
    draw_text_fitted,
    wrap_text,
)
from .base import Scene


class LevelCompleteScene(Scene):
    """Felicita al jugador y presenta el siguiente nivel."""

    def __init__(self, game, next_level_index: int, score: int) -> None:
        super().__init__(game)
        self.next_level_index = next_level_index
        self.next_level = config.LEVELS[next_level_index]
        self.score = score
        self.background = self.assets.background(self.next_level.background, size=game.screen_rect.size)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        btn_w = 0.78 if layout.is_compact else 0.48
        btn_h = 0.078 if layout.is_compact else 0.088
        label = (
            "BATALLA FINAL · NIVEL 7"
            if self.next_level.has_boss
            else f"CONTINUAR AL NIVEL {self.next_level.number}"
        )
        accent = config.RED if self.next_level.has_boss else config.GREEN
        self.buttons = [
            UIButton("next", label, layout.box(0.5, 0.78, btn_w, btn_h), accent=accent, active=True),
        ]

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self.assets.background(self.next_level.background, size=rect.size)
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.is_confirm(event):
            self._continue()
            return
        if self.handle_buttons_event(event, self.buttons) == "next":
            self._continue()

    def _continue(self) -> None:
        from .gameplay import GameplayScene
        self.game.change_scene(GameplayScene(self.game, self.next_level_index, self.score))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.background, (0, 0))
        draw_overlay(surface, (0, 0, 0, 130))
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)
        max_w = layout.w(0.90)
        finished = self.next_level.number - 1

        draw_text_fitted(
            surface, self.assets,
            f"¡FELICIDADES, SUPERASTE EL NIVEL {finished}!",
            layout.font_size(config.FONT_SIZE_LARGE, min_px=20),
            config.GREEN,
            (cx, layout.y(0.18)),
            max_w, bold=True,
        )
        draw_text_fitted(
            surface, self.assets,
            f"Puntuación acumulada: {self.score}",
            layout.font_size(config.FONT_SIZE_MEDIUM, min_px=16),
            config.WHITE,
            (cx, layout.y(0.27)),
            max_w,
        )

        # Tarjeta de vista previa del siguiente nivel
        card = layout.box(0.5, 0.50, 0.88 if layout.is_compact else 0.72, 0.30, anchor="center")
        card_border = config.RED if self.next_level.has_boss else config.CYAN
        draw_panel(surface, card, fill=(12, 16, 40, 205), border=card_border)

        if self.next_level.has_boss:
            draw_text_fitted(
                surface, self.assets, "ALERTA DE JEFE FINAL",
                layout.font_size(18, min_px=12), config.RED,
                (card.centerx, card.top + layout.h(0.032)),
                card.width - 20, bold=True,
            )

        title_y = card.top + layout.h(0.082 if self.next_level.has_boss else 0.055)
        draw_text_fitted(
            surface, self.assets,
            f"NIVEL {self.next_level.number}: {self.next_level.name}",
            layout.font_size(26, min_px=15),
            config.YELLOW if self.next_level.has_boss else config.CYAN,
            (card.centerx, title_y),
            card.width - 24, bold=True,
        )

        desc_font = self.assets.font(layout.font_size(18, min_px=12))
        y = title_y + desc_font.get_height() + layout.h(0.022)
        for line in self.next_level.description:
            for wrapped in wrap_text(desc_font, line, card.width - 30):
                if y + desc_font.get_height() < card.bottom - 10:
                    draw_text(surface, desc_font, wrapped, config.WHITE, (card.centerx, y), anchor="midtop")
                    y += desc_font.get_height() + 4

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=20)

        draw_text_fitted(
            surface, self.assets, 'Toca el botón o presiona "ENTER" / "E"',
            layout.font_size(15, min_px=11), config.GREY,
            (cx, layout.y(0.89)), max_w,
        )


def compute_pilot_rank(score: int) -> tuple[str, tuple[int, int, int]]:
    """Calcula el rango final del piloto según la puntuación total."""
    if score >= 300:
        return ("Rango S  ·  LEYENDA GALÁCTICA", config.YELLOW)
    if score >= 180:
        return ("Rango A  ·  COMANDANTE ESTELAR", config.CYAN)
    if score >= 90:
        return ("Rango B  ·  PILOTO AS", config.GREEN)
    return ("Rango C  ·  GUARDIÁN ESPACIAL", config.WHITE)


class VictoryScene(Scene):
    """Escena final cinematográfica al derrotar al Jefe Final y completar la campaña."""

    EPILOGUE_LINES = (
        "El Acorazado Nodriza OMEGA ha colapsado en una supernova silenciosa.",
        "La flota invasora se retira y las colonias celebran tu regreso triunfal.",
        "¡La galaxia está a salvo gracias a ti, piloto!",
    )

    def __init__(self, game, score: int) -> None:
        super().__init__(game)
        self.score = score
        self.new_record = game.finish_run("victory", score, len(config.LEVELS))
        game.clear_campaign_progress()
        self.rank_label, self.rank_color = compute_pilot_rank(score)
        self.rng = random.Random(777)
        self.background = self.assets.background(config.LEVELS[-1].background, size=game.screen_rect.size)
        self.particles = ParticleSystem(self.rng)
        self._firework_timer = 0.25
        self._stars: list[list[float]] = []
        self._init_stars(game.screen_rect.size)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _init_stars(self, size: tuple[int, int]) -> None:
        w, h = size
        self._stars = [
            [self.rng.uniform(0, w), self.rng.uniform(0, h), self.rng.uniform(140, 420)]
            for _ in range(55)
        ]

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        if layout.is_compact:
            self.buttons = [
                UIButton("leaderboard", "VER LEADERBOARD", layout.box(0.5, 0.775, 0.80, 0.062),
                         accent=config.YELLOW, active=True),
                UIButton("replay", "JUGAR DE NUEVO", layout.box(0.5, 0.852, 0.80, 0.062),
                         accent=config.GREEN),
                UIButton("menu", "MENÚ PRINCIPAL", layout.box(0.5, 0.928, 0.80, 0.062),
                         accent=config.CYAN),
            ]
        else:
            self.buttons = [
                UIButton("leaderboard", "LEADERBOARD", layout.box(0.22, 0.86, 0.24, 0.080),
                         accent=config.YELLOW, active=True),
                UIButton("replay", "JUGAR DE NUEVO", layout.box(0.50, 0.86, 0.24, 0.080),
                         accent=config.GREEN),
                UIButton("menu", "MENÚ PRINCIPAL", layout.box(0.78, 0.86, 0.24, 0.080),
                         accent=config.CYAN),
            ]

    def on_enter(self) -> None:
        super().on_enter()
        self.assets.play("victory")

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self.assets.background(config.LEVELS[-1].background, size=rect.size)
        self._init_stars(rect.size)
        self._rebuild_buttons()

    def handle_event(self, event: pygame.event.Event) -> None:
        back_key = getattr(pygame, "K_AC_BACK", -1)
        if event.type == pygame.KEYDOWN and event.key in (
            pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_ESCAPE, pygame.K_e, back_key
        ):
            self._go_to_menu()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            self._replay()
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_l:
            self._open_leaderboard()
            return

        action = self.handle_buttons_event(event, self.buttons)
        if action == "replay":
            self._replay()
        elif action == "leaderboard":
            self._open_leaderboard()
        elif action == "menu":
            self._go_to_menu()

    def _replay(self) -> None:
        from .gameplay import GameplayScene
        self.game.start_new_run(level_number=1)
        self.game.change_scene(GameplayScene(self.game, level_index=0, score=0))

    def _open_leaderboard(self) -> None:
        from .leaderboard import LeaderboardScene
        self.game.change_scene(
            LeaderboardScene(self.game, return_scene_factory=lambda: self)
        )

    def _go_to_menu(self) -> None:
        from .menu import MenuScene
        self.game.change_scene(MenuScene(self.game))

    def update(self, dt: float) -> None:
        super().update(dt)
        w, h = self.game.screen.get_size()
        for star in self._stars:
            star[1] += star[2] * dt
            if star[1] > h + 16:
                star[0] = self.rng.uniform(0, w)
                star[1] = -12.0
                star[2] = self.rng.uniform(140, 420)

        self._firework_timer -= dt
        if self._firework_timer <= 0:
            self._firework_timer = self.rng.uniform(0.45, 0.9)
            fx = self.rng.uniform(w * 0.14, w * 0.86)
            fy = self.rng.uniform(h * 0.10, h * 0.34)
            col = self.rng.choice([config.YELLOW, config.CYAN, config.MAGENTA, config.GREEN, config.ORANGE])
            self.particles.explode((fx, fy), col, count=22, speed=170)

        self.particles.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(self.background, (0, 0))
        draw_overlay(surface, (4, 6, 20, 145))
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)
        max_w = layout.w(0.92)

        # Estrellas en salto hiperespacial
        for sx, sy, spd in self._stars:
            length = max(4, int(spd * 0.032))
            pygame.draw.line(surface, (190, 225, 255), (sx, sy), (sx, sy - length), 2)

        self.particles.draw(surface)

        # Encabezado final
        draw_text_fitted(
            surface, self.assets, "FINAL COMPLETADO  ·  ¡VICTORIA!",
            layout.font_size(40, min_px=21),
            config.YELLOW,
            (cx, layout.y(0.085)),
            max_w, bold=True,
        )

        # Nave triunfal flotando con propulsor brillante
        ship_size = layout.scale_size((92, 70))
        ship = self.assets.image(config.PLAYER_IMAGE, size=ship_size)
        bob_y = math.sin(self.time / 340) * max(4, layout.h(0.01))
        ship_rect = ship.get_rect(center=(cx, round(layout.y(0.215) + bob_y)))
        flame_h = max(8, int(14 + 5 * math.sin(self.time / 55)))
        pygame.draw.polygon(
            surface, config.CYAN,
            [
                (ship_rect.centerx - 8, ship_rect.bottom - 2),
                (ship_rect.centerx + 8, ship_rect.bottom - 2),
                (ship_rect.centerx, ship_rect.bottom + flame_h),
            ],
        )
        surface.blit(ship, ship_rect)

        # Panel de epílogo, rango y créditos (escalado en porcentaje)
        panel_h = 0.42 if layout.is_compact else 0.43
        panel_w = 0.90 if layout.is_compact else 0.78
        panel = layout.box(0.5, 0.53, panel_w, panel_h, anchor="center")
        draw_panel(surface, panel, fill=(10, 14, 36, 212), border=config.YELLOW)

        y = panel.top + max(10, layout.h(0.02))
        epilogue_font = self.assets.font(layout.font_size(17 if not layout.is_compact else 15, min_px=11))
        visible_lines = min(len(self.EPILOGUE_LINES), max(1, int(self.time / 550) + 1))
        for line in self.EPILOGUE_LINES[:visible_lines]:
            for wrapped in wrap_text(epilogue_font, line, panel.width - 28):
                draw_text(surface, epilogue_font, wrapped, config.WHITE, (panel.centerx, y), anchor="midtop")
                y += epilogue_font.get_height() + 3
            y += 3

        # Separador y reporte de misión
        y = max(y + 4, panel.centery + layout.h(0.015))
        draw_text_fitted(
            surface, self.assets, self.rank_label,
            layout.font_size(22, min_px=13),
            self.rank_color,
            (panel.centerx, y),
            panel.width - 24, anchor="midtop", bold=True,
        )
        y += layout.font_size(28, min_px=18)

        record_text = "¡NUEVO RÉCORD!" if self.new_record else f"Récord: {self.game.highscore}"
        draw_text_fitted(
            surface, self.assets,
            f"Puntuación final: {self.score}   ·   {record_text}",
            layout.font_size(20, min_px=12),
            config.YELLOW if self.new_record else config.WHITE,
            (panel.centerx, y),
            panel.width - 24, anchor="midtop", bold=True,
        )

        res = self.game.last_run_result
        rank_footer = (
            f"Leaderboard Global: Puesto #{res['stats']['rank']} de {res['stats']['total_players']}  ·  "
            f"{config.TITLE} v{config.VERSION}"
            if isinstance(res, dict) and isinstance(res.get("stats"), dict)
            else f"Créditos: {config.TITLE} v{config.VERSION} por {config.AUTHOR}  ·  ¡Gracias por jugar!"
        )
        draw_text_fitted(
            surface, self.assets,
            rank_footer,
            layout.font_size(14, min_px=10),
            config.TEAL if isinstance(res, dict) else config.GREY,
            (panel.centerx, panel.bottom - max(8, layout.h(0.018))),
            panel.width - 20, anchor="midbottom",
        )

        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=19)


EndingScene = VictoryScene
