"""Bucle principal, soporte responsivo/móvil, sesión de cuenta y gestor de escenas."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import pygame

from . import config
from .assets import AssetManager
from .highscore import load_highscore, save_highscore
from .network import ApiClient, ApiError
from .scenes import AuthScene, MenuScene, Scene, SplashScene
from .ui import UILayout, draw_text

log = logging.getLogger(__name__)


@dataclass
class RunTracker:
    """Rastrea una partida completa a través de niveles para registrarla en el Leaderboard."""

    client_run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    started_at: float = field(default_factory=time.monotonic)
    play_time: float = 0.0
    kills: int = 0
    max_combo: int = 1
    highest_level: int = 1
    submitted: bool = False


class Game:
    """Inicializa pygame, mantiene la escena activa y ejecuta el bucle."""

    def __init__(
        self,
        size: tuple[int, int] | None = None,
        *,
        mobile: bool = False,
        require_auth: bool = False,
        show_splash: bool = False,
        api_client: ApiClient | None = None,
    ) -> None:
        pygame.init()
        is_dummy = os.environ.get("SDL_VIDEODRIVER") == "dummy"
        self.is_android = "ANDROID_ARGUMENT" in os.environ
        if is_dummy:
            self._display_flags = 0
        elif self.is_android:
            self._display_flags = pygame.FULLSCREEN
        else:
            self._display_flags = pygame.RESIZABLE

        if self.is_android and size is None:
            # SDL2 acepta `(0, 0)` en algunos backends de escritorio para
            # pedir la resolución actual, pero el backend Android de pygame
            # puede abortar el proceso nativo antes de que Python muestre un
            # traceback. Obtén una resolución válida y conserva un fallback
            # pequeño para dispositivos/backends que aún no reportan Info().
            try:
                display_info = pygame.display.Info()
                detected_size = (
                    int(getattr(display_info, "current_w", 0)),
                    int(getattr(display_info, "current_h", 0)),
                )
            except pygame.error:
                detected_size = (0, 0)
            initial_size = (
                detected_size
                if detected_size[0] > 0 and detected_size[1] > 0
                else config.MOBILE_SCREEN_SIZE
            )
        elif mobile:
            initial_size = config.MOBILE_SCREEN_SIZE
        else:
            initial_size = size or config.SCREEN_SIZE

        try:
            self.screen = pygame.display.set_mode(initial_size, self._display_flags)
        except pygame.error:
            if not self.is_android:
                raise
            # Some devices reject the reported mode while the Android
            # surface is being attached. Retry once with a known-valid
            # portrait surface instead of terminating during bootstrap.
            self.screen = pygame.display.set_mode(config.MOBILE_SCREEN_SIZE, self._display_flags)

        try:
            pygame.display.set_caption(f"{config.TITLE} v{config.VERSION}")
        except pygame.error:
            pass
        self.clock = pygame.time.Clock()

        self.assets = AssetManager()
        # Do not decode every sound before the first frame. On Android this
        # used to make the bootstrap stay on `Loading...` and exit on devices
        # whose SDL_mixer/codec was not ready yet. Sounds are cached lazily by
        # AssetManager when gameplay actually uses them.
        if not self.is_android:
            try:
                pygame.display.set_icon(self.assets.image(config.PLAYER_IMAGE))
            except pygame.error:
                pass

        self.api = api_client or ApiClient()
        self.require_auth = require_auth
        self.current_run: RunTracker | None = None
        self.last_run_result: dict[str, Any] | None = None
        self.last_run_error: str | None = None

        self.highscore = load_highscore()
        self.running = True
        self.show_fps = False
        self.touch_mode = "auto"  # "auto" | "on" | "off"
        self.touch_detected = mobile or self.is_android
        self.is_mobile_view = mobile or self.is_android or UILayout(self.screen_rect).is_portrait

        # Transición suave (fade-in) al cambiar de pantalla
        self._fade_alpha = 0.0
        self._fade_surf: pygame.Surface | None = None

        if show_splash:
            self.scene: Scene = SplashScene(self, require_auth=require_auth)
        elif require_auth and not self.api.restore_session():
            self.scene = AuthScene(self)
        else:
            if self.api.cached_stats:
                self.highscore = max(self.highscore, int(self.api.cached_stats.get("best_score", 0)))
            self.scene = MenuScene(self)
        self.scene.on_enter()

    # ------------------------------------------------------------------ #
    # Progreso guardado por jugador (checkpoint de nivel al volver al menú)
    # ------------------------------------------------------------------ #
    def _progress_key(self) -> str:
        return self.api.username.lower() if self.api.is_authenticated and self.api.username else "__guest__"

    def _read_progress_store(self) -> dict[str, dict[str, int]]:
        try:
            data = json.loads(config.PROGRESS_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return {}

    def _write_progress_store(self, store: dict[str, dict[str, int]]) -> None:
        try:
            config.PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
            config.PROGRESS_FILE.write_text(json.dumps(store, indent=2), encoding="utf-8")
        except OSError as exc:
            log.warning("No se pudo guardar el progreso de nivel: %s", exc)

    def get_saved_progress(self) -> tuple[int, int]:
        """Devuelve ``(level_index, score)`` guardado para el jugador actual."""
        max_idx = len(config.LEVELS) - 1
        key = self._progress_key()
        store = self._read_progress_store()
        local = store.get(key)
        if isinstance(local, dict):
            lvl = max(1, min(len(config.LEVELS), int(local.get("level", 1))))
            score = max(0, int(local.get("score", 0)))
            return (min(max_idx, lvl - 1), score)

        # Si inició sesión en otro dispositivo, recuperar el nivel desde la nube
        stats = self.api.cached_stats
        if self.api.is_authenticated and isinstance(stats, dict):
            lvl = max(1, min(len(config.LEVELS), int(stats.get("current_level", 1))))
            score = max(0, int(stats.get("current_score", 0)))
            return (min(max_idx, lvl - 1), score)
        return (0, 0)

    def save_campaign_progress(self, level_index: int, score: int, *, blocking: bool = False) -> None:
        """Guarda el nivel actual del jugador para poder continuar desde el menú."""
        lvl_num = max(1, min(len(config.LEVELS), level_index + 1))
        safe_score = max(0, int(score))
        store = self._read_progress_store()
        store[self._progress_key()] = {"level": lvl_num, "score": safe_score}
        self._write_progress_store(store)
        if self.api.is_authenticated:
            if blocking:
                try:
                    self.api.save_progress(lvl_num, safe_score)
                except ApiError:
                    pass
            else:
                self.api.save_progress_async(lvl_num, safe_score)

    def clear_campaign_progress(self, *, blocking: bool = False) -> None:
        """Reinicia el checkpoint del jugador al Nivel 1 (al ganar o iniciar nueva partida)."""
        self.save_campaign_progress(0, 0, blocking=blocking)

    # ------------------------------------------------------------------ #
    # Seguimiento de partidas y envío al Leaderboard MySQL/API
    # ------------------------------------------------------------------ #
    def start_new_run(self, level_number: int = 1) -> RunTracker:
        self.current_run = RunTracker(highest_level=max(1, level_number))
        self.last_run_result = None
        self.last_run_error = None
        return self.current_run

    def update_run_progress(
        self,
        kills_delta: int = 0,
        combo: int = 1,
        level_number: int = 1,
        dt: float = 0.0,
    ) -> None:
        if self.current_run is None or self.current_run.submitted:
            self.start_new_run(level_number)
        assert self.current_run is not None
        self.current_run.kills += max(0, kills_delta)
        self.current_run.max_combo = max(self.current_run.max_combo, min(5, max(1, combo)))
        self.current_run.highest_level = max(self.current_run.highest_level, level_number)
        self.current_run.play_time += max(0.0, dt)

    def finish_run(
        self,
        outcome: str,
        score: int,
        level_reached: int,
        *,
        blocking: bool = False,
    ) -> bool:
        """Registra la puntuación local y envía la partida al Leaderboard si hay cuenta activa.

        Devuelve ``True`` si es nuevo récord local.
        """
        is_local_record = self.submit_score(score)
        if self.current_run is None:
            self.current_run = RunTracker(highest_level=level_reached)
        if self.current_run.submitted:
            return is_local_record

        self.current_run.submitted = True
        self.current_run.highest_level = max(self.current_run.highest_level, level_reached)
        if not self.api.is_authenticated:
            return is_local_record

        duration = max(0.5, self.current_run.play_time, time.monotonic() - self.current_run.started_at)
        payload = {
            "client_run_id": self.current_run.client_run_id,
            "outcome": outcome,
            "score": int(max(0, score)),
            "kills": int(max(0, self.current_run.kills)),
            "level_reached": int(max(1, min(len(config.LEVELS), self.current_run.highest_level))),
            "max_combo": int(max(1, min(5, self.current_run.max_combo))),
            "duration_seconds": round(duration, 2),
        }

        def _on_done(result: dict[str, Any] | None, err: str | None) -> None:
            self.last_run_result = result
            self.last_run_error = err

        if blocking:
            try:
                res = self.api.submit_run(payload)
                _on_done(res, None)
            except ApiError as exc:
                _on_done(None, str(exc))
        else:
            self.api.submit_run_async(payload, callback=_on_done)
        return is_local_record

    # ------------------------------------------------------------------ #
    @property
    def screen_rect(self) -> pygame.Rect:
        return self.screen.get_rect()

    @property
    def layout(self) -> UILayout:
        return UILayout(self.screen_rect)

    @property
    def touch_controls_enabled(self) -> bool:
        """Indica si deben mostrarse los controles táctiles en partida."""
        if self.touch_mode == "on":
            return True
        if self.touch_mode == "off":
            return False
        return (
            self.touch_detected
            or self.layout.is_compact
            or sys.platform == "emscripten"
        )

    def cycle_touch_mode(self) -> str:
        order = ("auto", "on", "off")
        idx = (order.index(self.touch_mode) + 1) % len(order) if self.touch_mode in order else 0
        self.touch_mode = order[idx]
        self.scene.on_resize(self.screen_rect)
        return self.touch_mode

    def toggle_touch_controls(self) -> bool:
        """Activa o desactiva directamente los controles táctiles."""
        self.touch_mode = "off" if self.touch_controls_enabled else "on"
        self.scene.on_resize(self.screen_rect)
        return self.touch_controls_enabled

    def resize_window(self, size: tuple[int, int]) -> None:
        w = max(config.MIN_SCREEN_WIDTH, int(size[0]))
        h = max(config.MIN_SCREEN_HEIGHT, int(size[1]))
        if (w, h) != self.screen.get_size():
            self.screen = pygame.display.set_mode((w, h), self._display_flags)
        self.is_mobile_view = UILayout(self.screen_rect).is_portrait
        self.scene.on_resize(self.screen_rect)

    def toggle_mobile_window(self) -> None:
        """Alterna entre vista vertical de teléfono y vista PC."""
        target = config.SCREEN_SIZE if self.layout.is_portrait else config.MOBILE_SCREEN_SIZE
        self.resize_window(target)

    def change_scene(self, scene: Scene) -> None:
        self.scene = scene
        self._fade_alpha = 210.0
        scene.on_enter()

    def submit_score(self, score: int) -> bool:
        """Registra una puntuación final. Devuelve ``True`` si es nuevo récord."""
        is_record = save_highscore(score)
        self.highscore = max(self.highscore, score)
        return is_record

    def quit(self) -> None:
        self.running = False

    # ------------------------------------------------------------------ #
    def _handle_global_event(self, event: pygame.event.Event) -> bool:
        """Eventos comunes a todas las escenas. ``True`` si se consumió."""
        if event.type == pygame.QUIT:
            self.quit()
            return True

        if event.type == pygame.FINGERDOWN:
            self.touch_detected = True
            return False

        if event.type == pygame.VIDEORESIZE:
            self.resize_window((event.w, event.h))
            return True

        win_size_changed = getattr(pygame, "WINDOWSIZECHANGED", None)
        if win_size_changed is not None and event.type == win_size_changed:
            self.resize_window((event.x, event.y))
            return True

        # No robar atajos de letras (M / T) mientras el usuario escribe en AuthScene
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F3:
                self.show_fps = not self.show_fps
                return True
            if event.key == pygame.K_F4:
                self.toggle_mobile_window()
                return True
            if not isinstance(self.scene, AuthScene):
                if event.key == pygame.K_m:
                    self.assets.toggle_mute()
                    return True
                if event.key == pygame.K_t:
                    self.toggle_touch_controls()
                    return True
        return False

    def _draw_overlays(self) -> None:
        if self._fade_alpha > 1.0:
            size = self.screen.get_size()
            if self._fade_surf is None or self._fade_surf.get_size() != size:
                self._fade_surf = pygame.Surface(size)
                self._fade_surf.fill(config.BLACK)
            self._fade_surf.set_alpha(int(self._fade_alpha))
            self.screen.blit(self._fade_surf, (0, 0))

        layout = self.layout
        debug_font = self.assets.font(layout.font_size(16, min_px=11))
        bottom = layout.height - max(6, layout.h(0.012))
        if self.assets.muted and not self.touch_controls_enabled:
            draw_text(
                self.screen, debug_font, "Sonido: OFF (M)", config.GREY,
                (layout.width - 10, bottom), "bottomright",
            )
        if self.show_fps:
            draw_text(
                self.screen, debug_font, f"FPS: {self.clock.get_fps():.0f}",
                config.GREEN, (10, bottom), "bottomleft",
            )

    def step(self, dt: float) -> None:
        """Ejecuta un frame completo (útil también para pruebas automáticas)."""
        for event in pygame.event.get():
            if not self._handle_global_event(event):
                self.scene.handle_event(event)
        self.scene.update(dt)
        if self._fade_alpha > 0.0:
            self._fade_alpha = max(0.0, self._fade_alpha - 950.0 * dt)
        self.scene.draw(self.screen)
        self._draw_overlays()
        pygame.display.flip()

    async def run_async(self) -> None:
        """Bucle principal asíncrono compatible con escritorio y pygbag (web/móvil)."""
        try:
            while self.running:
                dt = min(self.clock.tick(config.FPS) / 1000, config.MAX_DT)
                self.step(dt)
                await asyncio.sleep(0)
        finally:
            pygame.quit()

    def run(self) -> None:
        if self.is_android:
            self._run_sync()
            return
        try:
            asyncio.run(self.run_async())
        except RuntimeError as exc:
            # A caller may already own an asyncio loop (for example an
            # interactive desktop host). Fall back only for that condition;
            # do not hide an unrelated runtime bug from the game loop.
            if "asyncio.run() cannot be called" not in str(exc) and "already running" not in str(exc):
                raise
            self._run_sync()

    def _run_sync(self) -> None:
        """Bucle SDL directo para Android y hosts sin un event loop asyncio."""
        try:
            while self.running:
                dt = min(self.clock.tick(config.FPS) / 1000, config.MAX_DT)
                self.step(dt)
        finally:
            pygame.quit()


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SHOOTER — Juego arcade de naves para PC y teléfono.")
    parser.add_argument(
        "--mobile",
        action="store_true",
        help="Abre el juego en formato vertical de teléfono con controles táctiles activos.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Omite la pantalla inicial de inicio de sesión (modo práctica sin ranking).",
    )
    return parser.parse_args(argv if argv is not None else [])


def _try_start_local_server(api_url: str):
    """Arranca el servidor API local automáticamente solo si la URL es localhost."""
    if "ANDROID_ARGUMENT" in os.environ:
        return None
    if not api_url.startswith(("http://127.0.0.1", "http://localhost")):
        return None
    try:
        from server.app import ensure_local_server
        return ensure_local_server(api_url)
    except Exception as exc:
        log.debug("Auto-arranque del servidor local omitido: %s", exc)
        return None


async def async_main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    args = _parse_args(argv)
    api = ApiClient()
    embedded = None if args.offline else _try_start_local_server(api.base_url)
    try:
        game = Game(
            mobile=args.mobile,
            require_auth=not args.offline,
            show_splash=True,
            api_client=api,
        )
        if game.is_android:
            game.run()
        else:
            await game.run_async()
    finally:
        if embedded is not None:
            embedded.shutdown()
            embedded.server_close()


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    api = ApiClient()
    embedded = None if args.offline else _try_start_local_server(api.base_url)
    try:
        Game(
            mobile=args.mobile,
            require_auth=not args.offline,
            show_splash=True,
            api_client=api,
        ).run()
    finally:
        if embedded is not None:
            embedded.shutdown()
            embedded.server_close()
