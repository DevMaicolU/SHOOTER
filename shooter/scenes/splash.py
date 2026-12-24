"""Pantalla de carga inicial (Splash) con animación fluida y conexión en segundo plano."""

from __future__ import annotations

import math
import threading

import pygame

from .. import config
from ..ui import Starfield, UILayout, draw_spinner, draw_text_fitted
from .base import Scene

MIN_SPLASH_SECONDS = 1.35


class SplashScene(Scene):
    """Muestra animación de bienvenida mientras valida la sesión en la nube."""

    def __init__(self, game, *, require_auth: bool = True) -> None:
        super().__init__(game)
        self.require_auth = require_auth
        self.starfield = Starfield(game.screen_rect.size, count=90, seed=108)
        self.elapsed = 0.0
        self._auth_done = not require_auth
        self._authenticated = game.api.is_authenticated
        self._status = "Iniciando sistemas..."

    def on_enter(self) -> None:
        super().on_enter()
        if self.require_auth:
            self._status = "Conectando al Ranking Global..."

            def _check_session() -> None:
                try:
                    ok = self.game.api.restore_session()
                    self._authenticated = ok
                except Exception:
                    self._authenticated = self.game.api.is_authenticated
                finally:
                    self._auth_done = True

            threading.Thread(target=_check_session, daemon=True).start()

    def on_resize(self, rect: pygame.Rect) -> None:
        self.starfield.resize(rect.size)

    def update(self, dt: float) -> None:
        super().update(dt)
        self.elapsed += dt
        self.starfield.update(dt * 1.8)

        if self.elapsed < 0.55:
            self._status = "Preparando motores..."
        elif not self._auth_done:
            self._status = "Conectando al Ranking Global..."
        else:
            self._status = "¡Listo para despegar!"

        if self._auth_done and self.elapsed >= MIN_SPLASH_SECONDS:
            if self.require_auth and not self._authenticated:
                from .auth import AuthScene
                self.game.change_scene(AuthScene(self.game))
            else:
                if self.game.api.cached_stats:
                    best = int(self.game.api.cached_stats.get("best_score", 0))
                    self.game.highscore = max(self.game.highscore, best)
                from .menu import MenuScene
                self.game.change_scene(MenuScene(self.game))

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill((7, 10, 24))
        self.starfield.draw(surface)
        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)

        # Halo energético detrás de la nave
        ship_cy = layout.y(0.36)
        pulse = int(6 * math.sin(self.time / 240.0))
        halo_r = max(36, int(min(layout.width, layout.height) * 0.11) + pulse)
        halo = pygame.Surface((halo_r * 2 + 8, halo_r * 2 + 8), pygame.SRCALPHA)
        pygame.draw.circle(halo, (60, 200, 255, 34), (halo_r + 4, halo_r + 4), halo_r)
        pygame.draw.circle(halo, (90, 220, 255, 110), (halo_r + 4, halo_r + 4), halo_r, width=2)
        surface.blit(halo, halo.get_rect(center=(cx, ship_cy)))

        # Nave con propulsor encendido
        ship_size = layout.scale_size((96, 72))
        ship = self.assets.image(config.PLAYER_IMAGE, size=ship_size)
        bob = math.sin(self.time / 280.0) * max(4, layout.h(0.01))
        ship_rect = ship.get_rect(center=(cx, round(ship_cy + bob)))
        flame_h = max(10, int(18 + 6 * math.sin(self.time / 45.0)))
        pygame.draw.polygon(
            surface, config.CYAN,
            [
                (ship_rect.centerx - 9, ship_rect.bottom - 2),
                (ship_rect.centerx + 9, ship_rect.bottom - 2),
                (ship_rect.centerx, ship_rect.bottom + flame_h),
            ],
        )
        surface.blit(ship, ship_rect)

        draw_text_fitted(
            surface, self.assets, config.TITLE,
            layout.font_size(54, min_px=34), config.WHITE,
            (cx, layout.y(0.54)), layout.w(0.88), bold=True,
        )
        draw_text_fitted(
            surface, self.assets, f"Por {config.AUTHOR}",
            layout.font_size(16, min_px=12), config.CYAN,
            (cx, layout.y(0.615)), layout.w(0.80),
        )

        # Barra de carga suave + spinner
        bar_w = layout.w(0.68 if layout.is_compact else 0.42)
        bar_h = max(8, layout.h(0.014))
        bar = pygame.Rect(0, 0, bar_w, bar_h)
        bar.center = (cx, layout.y(0.75))
        progress = min(0.92 if not self._auth_done else 1.0, self.elapsed / MIN_SPLASH_SECONDS)
        radius = bar_h // 2
        pygame.draw.rect(surface, (24, 32, 60), bar, border_radius=radius)
        fill = bar.copy()
        fill.width = max(bar_h, int(bar.width * progress))
        pygame.draw.rect(surface, config.CYAN, fill, border_radius=radius)

        draw_spinner(surface, (cx, layout.y(0.82)), max(10, layout.w(0.025 if layout.is_compact else 0.016)),
                     self.time, config.CYAN)
        draw_text_fitted(
            surface, self.assets, self._status,
            layout.font_size(15, min_px=11), config.GREY,
            (cx, layout.y(0.885)), layout.w(0.88),
        )
