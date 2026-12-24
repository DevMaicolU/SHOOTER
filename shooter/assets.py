"""Carga y caché de recursos (imágenes, sonidos y fuentes).

Cada recurso se carga **una sola vez** y se reutiliza. Si un archivo falta o
está dañado el juego no se cierra: se usa un recurso de reemplazo y se avisa
por consola.
"""

from __future__ import annotations

import logging
import math
import os
import random
from pathlib import Path

import pygame

from . import config

log = logging.getLogger(__name__)


class _SilentSound:
    """Sonido nulo usado cuando el audio no está disponible."""

    def play(self, *args, **kwargs) -> None:  # noqa: D401 - interfaz de pygame
        return None

    def set_volume(self, *args, **kwargs) -> None:
        return None


def _placeholder_surface(size: tuple[int, int], name: str) -> pygame.Surface:
    """Genera una imagen de reemplazo cuando no se puede cargar un archivo."""
    surface = pygame.Surface(size, pygame.SRCALPHA)
    lower = name.lower()
    if "meteor_heavy" in lower:
        _draw_procedural_meteor(surface, rock=(70, 52, 48), border=(255, 120, 40), lava=True)
    elif "meteor" in lower:
        _draw_procedural_meteor(surface)
    elif "enemy_3" in lower:
        _draw_procedural_ship(surface, (145, 50, 215), (90, 235, 255))
    elif "enemy_4" in lower:
        _draw_procedural_ship(surface, (180, 45, 55), (255, 165, 55))
    elif "boss" in lower:
        _draw_procedural_boss(surface)
    elif "background" in lower:
        _draw_procedural_space(surface)
    else:
        surface.fill((255, 0, 255, 255))  # Magenta: "falta textura"
    return surface


def _draw_procedural_meteor(
    surface: pygame.Surface,
    rock: tuple[int, int, int] = (120, 95, 75),
    border: tuple[int, int, int] = (80, 60, 45),
    lava: bool = False,
) -> None:
    """Dibuja un meteorito irregular con cráteres."""
    w, h = surface.get_size()
    cx, cy, radius = w / 2, h / 2, min(w, h) / 2 - 1
    rng = random.Random(42 if not lava else 99)
    points = []
    steps = 14
    for i in range(steps):
        angle = i / steps * 360
        r = radius * rng.uniform(0.78, 1.0)
        vec = pygame.Vector2(r, 0).rotate(angle)
        points.append((cx + vec.x, cy + vec.y))
    pygame.draw.polygon(surface, rock, points)
    pygame.draw.polygon(surface, border, points, 2)
    if lava:
        pygame.draw.line(surface, (255, 130, 35), (cx - radius * 0.4, cy - radius * 0.2), (cx, cy), 3)
        pygame.draw.line(surface, (255, 130, 35), (cx, cy), (cx + radius * 0.45, cy + radius * 0.25), 3)
    for _ in range(4):
        crater_r = rng.uniform(radius * 0.12, radius * 0.25)
        offset = pygame.Vector2(rng.uniform(0, radius * 0.5), 0).rotate(rng.uniform(0, 360))
        pygame.draw.circle(surface, (90, 70, 55), (cx + offset.x, cy + offset.y), crater_r)


def _draw_procedural_ship(
    surface: pygame.Surface,
    hull: tuple[int, int, int],
    core: tuple[int, int, int],
) -> None:
    w, h = surface.get_size()
    pts = [(w * 0.5, h * 0.92), (w * 0.1, h * 0.25), (w * 0.5, h * 0.08), (w * 0.9, h * 0.25)]
    pygame.draw.polygon(surface, hull, pts)
    pygame.draw.polygon(surface, core, pts, 2)
    pygame.draw.circle(surface, core, (int(w * 0.5), int(h * 0.45)), max(3, min(w, h) // 6))


def _draw_procedural_boss(surface: pygame.Surface) -> None:
    w, h = surface.get_size()
    pts = [
        (w * 0.5, h * 0.95),
        (w * 0.04, h * 0.48),
        (w * 0.12, h * 0.16),
        (w * 0.88, h * 0.16),
        (w * 0.96, h * 0.48),
    ]
    pygame.draw.polygon(surface, (70, 45, 110), pts)
    pygame.draw.polygon(surface, config.MAGENTA, pts, 3)
    pygame.draw.circle(surface, config.CYAN, (int(w * 0.5), int(h * 0.48)), max(8, min(w, h) // 5))


def _draw_procedural_space(surface: pygame.Surface) -> None:
    w, h = surface.get_size()
    surface.fill((12, 10, 32))
    rng = random.Random(101)
    for _ in range(max(40, (w * h) // 3500)):
        pygame.draw.circle(surface, config.WHITE, (rng.randint(0, w - 1), rng.randint(0, h - 1)), 1)


class AssetManager:
    """Administra la carga perezosa y en caché de todos los recursos."""

    def __init__(
        self,
        images_dir: Path = config.IMAGES_DIR,
        sounds_dir: Path = config.SOUNDS_DIR,
    ) -> None:
        self.images_dir = images_dir
        self.sounds_dir = sounds_dir
        self._images: dict[tuple, pygame.Surface] = {}
        self._sounds: dict[str, pygame.mixer.Sound | _SilentSound] = {}
        self._fonts: dict[tuple[str, int, bool], pygame.font.Font] = {}
        # SDL_mixer se inicializa bajo demanda. En Android el dispositivo de
        # audio puede no estar listo durante el bootstrap y una inicialización
        # temprana deja la aplicación en `Loading...` en algunos teléfonos.
        self.audio_enabled = False
        self._mixer_attempted = False
        self.muted = False

    # ------------------------------------------------------------------ #
    # Imágenes
    # ------------------------------------------------------------------ #
    def image(
        self,
        name: str,
        size: tuple[int, int] | None = None,
        alpha: bool = True,
    ) -> pygame.Surface:
        """Devuelve la imagen ``name`` (opcionalmente escalada a ``size``)."""
        key = (name, size, alpha)
        if key in self._images:
            return self._images[key]

        try:
            surface = pygame.image.load(str(self.images_dir / name))
        except (pygame.error, FileNotFoundError, OSError) as exc:
            log.warning("No se pudo cargar la imagen '%s': %s", name, exc)
            surface = _placeholder_surface(size or (48, 48), name)

        if pygame.display.get_surface() is not None:
            surface = surface.convert_alpha() if alpha else surface.convert()

        if size is not None and surface.get_size() != size:
            surface = pygame.transform.smoothscale(surface, size)

        self._images[key] = surface
        return surface

    def background(self, name: str, size: tuple[int, int] | None = None) -> pygame.Surface:
        """Imagen de fondo ajustada con recorte proporcional (aspect-fill) a ``size``."""
        target_w, target_h = size or config.SCREEN_SIZE
        target_w = max(1, target_w)
        target_h = max(1, target_h)
        key = ("bg_cover", name, (target_w, target_h))
        if key in self._images:
            return self._images[key]

        raw = self.image(name, size=None, alpha=False)
        raw_w, raw_h = raw.get_size()
        scale = max(target_w / max(1, raw_w), target_h / max(1, raw_h))
        scaled_w = max(target_w, math.ceil(raw_w * scale))
        scaled_h = max(target_h, math.ceil(raw_h * scale))
        scaled = pygame.transform.smoothscale(raw, (scaled_w, scaled_h))

        crop_x = max(0, (scaled_w - target_w) // 2)
        crop_y = max(0, (scaled_h - target_h) // 2)
        cropped = scaled.subsurface(pygame.Rect(crop_x, crop_y, target_w, target_h)).copy()
        if pygame.display.get_surface() is not None:
            cropped = cropped.convert()

        self._images[key] = cropped
        return cropped

    # ------------------------------------------------------------------ #
    # Sonidos
    # ------------------------------------------------------------------ #
    @staticmethod
    def _init_mixer() -> bool:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            return True
        except pygame.error as exc:
            log.warning("Audio deshabilitado: %s", exc)
            return False

    def sound(self, key: str) -> pygame.mixer.Sound | _SilentSound:
        """Devuelve el sonido registrado en ``config.SOUNDS`` con la clave ``key``."""
        if key in self._sounds:
            return self._sounds[key]

        snd: pygame.mixer.Sound | _SilentSound = _SilentSound()
        if not self._mixer_attempted:
            self._mixer_attempted = True
            self.audio_enabled = self._init_mixer()
        if self.audio_enabled and key in config.SOUNDS:
            filename, volume = config.SOUNDS[key]
            try:
                snd = pygame.mixer.Sound(str(self.sounds_dir / filename))
                snd.set_volume(volume)
            except (pygame.error, FileNotFoundError, OSError) as exc:
                log.warning("No se pudo cargar el sonido '%s': %s", filename, exc)
                snd = _SilentSound()

        self._sounds[key] = snd
        return snd

    def play(self, key: str) -> None:
        """Reproduce un sonido respetando el modo silencio."""
        if not self.muted:
            self.sound(key).play()

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        return self.muted

    def preload_sounds(self) -> None:
        for key in config.SOUNDS:
            self.sound(key)

    # ------------------------------------------------------------------ #
    # Fuentes (con respaldo seguro para Android / Roboto / FreeSans)
    # ------------------------------------------------------------------ #
    def font(self, size: int, name: str = config.FONT_MAIN, bold: bool = False) -> pygame.font.Font:
        key = (name, size, bold)
        if key not in self._fonts:
            loaded: pygame.font.Font | None = None
            if "ANDROID_ARGUMENT" in os.environ:
                candidates = (
                    ("/system/fonts/Roboto-Bold.ttf", "/system/fonts/DroidSans-Bold.ttf")
                    if bold
                    else ("/system/fonts/Roboto-Regular.ttf", "/system/fonts/DroidSans.ttf")
                )
                for font_path in candidates:
                    if Path(font_path).is_file():
                        try:
                            loaded = pygame.font.Font(font_path, size)
                            break
                        except (pygame.error, OSError):
                            pass
            if loaded is None:
                try:
                    loaded = pygame.font.SysFont(name, size, bold=bold)
                except (pygame.error, OSError):
                    loaded = pygame.font.Font(None, size)
            self._fonts[key] = loaded
        return self._fonts[key]
