"""Pantalla de inicio (menú principal) pulida y lista para PC y APK móvil."""

from __future__ import annotations

import math

import pygame

from .. import config
from ..ui import ScrollingBackground, Starfield, UIButton, UILayout, draw_panel, draw_text_fitted
from .base import Scene


class MenuScene(Scene):
    def __init__(self, game) -> None:
        super().__init__(game)
        self.background = self._build_background(game.screen_rect.size)
        self.starfield = Starfield(game.screen_rect.size, count=65, seed=7)
        self.buttons: list[UIButton] = []
        self._rebuild_buttons()

    def _build_background(self, size: tuple[int, int]) -> ScrollingBackground:
        return ScrollingBackground(self.assets.background(config.LEVELS[0].background, size=size), 18)

    def _rebuild_buttons(self) -> None:
        layout = self.layout
        compact = layout.is_compact
        btn_w = 0.80 if compact else 0.44
        btn_h = 0.070 if compact else 0.078
        half_gap = 0.02 if compact else 0.016
        pair_w = (btn_w - half_gap) / 2
        left_x = 0.5 - (pair_w / 2 + half_gap / 2)
        right_x = 0.5 + (pair_w / 2 + half_gap / 2)

        mute_label = "Sonido: OFF" if self.assets.muted else "Sonido: ON"
        acct_label = "Cerrar sesión" if self.game.api.is_authenticated else "Iniciar sesión"
        saved_idx, _saved_score = self.game.get_saved_progress()
        has_saved = saved_idx > 0

        self.buttons = [
            UIButton(
                "account", acct_label,
                layout.box(0.84 if compact else 0.87, 0.052, 0.28 if compact else 0.20, 0.048),
                accent=config.TEAL if not self.game.api.is_authenticated else config.ORANGE,
            ),
        ]

        if has_saved:
            saved_lvl = config.LEVELS[saved_idx].number
            self.buttons.extend([
                UIButton(
                    "play", f"CONTINUAR · NIVEL {saved_lvl}",
                    layout.box(0.5, 0.505, btn_w, btn_h * 1.05),
                    accent=config.GREEN, active=True,
                ),
                UIButton(
                    "new_game", "NUEVA PARTIDA",
                    layout.box(0.5, 0.592, btn_w, btn_h * 0.88),
                    accent=config.TEAL,
                ),
                UIButton(
                    "leaderboard", "RANKING GLOBAL",
                    layout.box(0.5, 0.675, btn_w, btn_h * 0.92),
                    accent=config.YELLOW,
                ),
                UIButton(
                    "instructions", "CÓMO JUGAR",
                    layout.box(0.5, 0.755, btn_w, btn_h * 0.90),
                    accent=config.CYAN,
                ),
            ])
            bottom_y = 0.835
        else:
            self.buttons.extend([
                UIButton(
                    "play", "JUGAR",
                    layout.box(0.5, 0.535, btn_w, btn_h * 1.08),
                    accent=config.GREEN, active=True,
                ),
                UIButton(
                    "leaderboard", "RANKING GLOBAL",
                    layout.box(0.5, 0.635, btn_w, btn_h),
                    accent=config.YELLOW,
                ),
                UIButton(
                    "instructions", "CÓMO JUGAR",
                    layout.box(0.5, 0.728, btn_w, btn_h),
                    accent=config.CYAN,
                ),
            ])
            bottom_y = 0.822

        if self.game.is_android:
            self.buttons.append(
                UIButton(
                    "mute", mute_label,
                    layout.box(0.5, bottom_y, btn_w, btn_h * 0.88),
                    accent=config.YELLOW, active=not self.assets.muted,
                )
            )
        else:
            self.buttons.extend([
                UIButton(
                    "mute", mute_label,
                    layout.box(left_x, bottom_y, pair_w, btn_h * 0.88),
                    accent=config.YELLOW, active=not self.assets.muted,
                ),
                UIButton(
                    "quit", "SALIR",
                    layout.box(right_x, bottom_y, pair_w, btn_h * 0.88),
                    accent=config.RED,
                ),
            ])

    # ------------------------------------------------------------------ #
    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self._build_background(rect.size)
        self.starfield.resize(rect.size)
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
        elif action == "new_game":
            self._start_new_game()
        elif action == "leaderboard":
            self._open_leaderboard()
        elif action == "instructions":
            self._open_instructions()
        elif action == "account":
            self._handle_account_button()
        elif action == "mute":
            self.assets.toggle_mute()
            self._rebuild_buttons()
        elif action == "quit":
            self.game.quit()

    def _start_game(self) -> None:
        from .gameplay import GameplayScene
        saved_idx, saved_score = self.game.get_saved_progress()
        self.game.start_new_run(level_number=config.LEVELS[saved_idx].number)
        self.game.change_scene(GameplayScene(self.game, level_index=saved_idx, score=saved_score))

    def _start_new_game(self) -> None:
        from .gameplay import GameplayScene
        self.game.clear_campaign_progress()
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
        self.starfield.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        self.background.draw(surface)
        self.starfield.draw(surface)
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)
        max_w = layout.w(0.90)

        # Barra superior limpia con perfil del piloto
        pill = layout.box(
            0.35 if layout.is_compact else 0.36, 0.052,
            0.64 if layout.is_compact else 0.66, 0.048, anchor="center",
        )
        draw_panel(
            surface, pill, fill=(12, 18, 42, 200),
            border=config.TEAL if self.game.api.is_authenticated else (70, 85, 115), radius=10,
        )
        if self.game.api.is_authenticated:
            stats = self.game.api.cached_stats or {}
            best = max(self.game.highscore, int(stats.get("best_score", 0)))
            rank = stats.get("rank")
            rank_str = f"  ·  #{rank}" if rank else ""
            acct_text = f"Piloto: {self.game.api.username}{rank_str}  ·  Mejor: {best}"
            acct_col = config.TEAL
        else:
            acct_text = f"Sin cuenta  ·  Récord: {self.game.highscore}"
            acct_col = config.GREY
        draw_text_fitted(
            surface, self.assets, acct_text,
            layout.font_size(14, min_px=10), acct_col,
            pill.center, max_width=pill.width - 14, anchor="center", bold=True, shadow=False,
        )

        # Título principal con subtítulo limpio
        draw_text_fitted(
            surface, self.assets, config.TITLE,
            layout.font_size(60, min_px=38), config.CYAN,
            (cx, layout.y(0.185)), max_w, bold=True,
        )
        draw_text_fitted(
            surface, self.assets,
            f"{len(config.LEVELS)} Niveles  ·  Jefe Final OMEGA  ·  Ranking Global",
            layout.font_size(15, min_px=11), config.GREY,
            (cx, layout.y(0.252)), max_w,
        )

        # Nave flotando con aura sutil y propulsor animado
        ship_cy = layout.y(0.375)
        bob = math.sin(self.time / 340.0) * max(5, layout.h(0.012))
        ship_size = layout.scale_size((96, 72))
        ship = self.assets.image(config.PLAYER_IMAGE, size=ship_size)
        ship_rect = ship.get_rect(center=(cx, round(ship_cy + bob)))

        aura_r = max(32, ship_rect.width // 2 + 12 + int(3 * math.sin(self.time / 280.0)))
        aura = pygame.Surface((aura_r * 2 + 4, aura_r * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(aura, (70, 200, 255, 28), (aura_r + 2, aura_r + 2), aura_r)
        surface.blit(aura, aura.get_rect(center=ship_rect.center))

        flame_h = max(8, int(14 + 5 * math.sin(self.time / 50.0)))
        flame_w = max(5, ship_rect.width // 10)
        pygame.draw.polygon(
            surface, config.CYAN,
            [
                (ship_rect.centerx - flame_w, ship_rect.bottom - 2),
                (ship_rect.centerx + flame_w, ship_rect.bottom - 2),
                (ship_rect.centerx, ship_rect.bottom + flame_h),
            ],
        )
        surface.blit(ship, ship_rect)

        for btn in self.buttons:
            font_sz = 14 if btn.action == "account" else (21 if btn.action == "play" else 18)
            btn.draw(surface, self.assets, layout, base_font_size=font_sz)

        draw_text_fitted(
            surface, self.assets,
            f"Hecho por {config.AUTHOR}  ·  v{config.VERSION}",
            layout.font_size(14, min_px=10), config.GREY,
            (cx, layout.y(0.945)), max_w,
        )
