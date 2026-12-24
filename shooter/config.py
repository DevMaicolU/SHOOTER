"""Configuración global del juego: constantes, rutas, colores y niveles.

Todo valor "mágico" del juego vive aquí para poder ajustar la jugabilidad
sin tocar la lógica.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------- #
# Información general
# --------------------------------------------------------------------------- #
TITLE = "SHOOTER"
AUTHOR = "Maicol"
VERSION = "3.2.0"

# --------------------------------------------------------------------------- #
# Rutas (compatibles con PyInstaller)
# --------------------------------------------------------------------------- #
if getattr(sys, "frozen", False):  # Ejecutable generado con PyInstaller
    BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    DATA_DIR = Path(sys.executable).parent / "data"
elif "ANDROID_PRIVATE" in os.environ:  # APK Android (almacenamiento privado escribible)
    BASE_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = Path(os.environ["ANDROID_PRIVATE"]) / "data"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    DATA_DIR = BASE_DIR / "data"

ASSETS_DIR = BASE_DIR / "assets"
IMAGES_DIR = ASSETS_DIR / "images"
SOUNDS_DIR = ASSETS_DIR / "sounds"
HIGHSCORE_FILE = DATA_DIR / "highscore.json"
SESSION_FILE = DATA_DIR / "session.json"
PENDING_RUNS_FILE = DATA_DIR / "pending_runs.json"
PROGRESS_FILE = DATA_DIR / "progress.json"
DEFAULT_API_URL = "https://shooter-5bn7.onrender.com"

# --------------------------------------------------------------------------- #
# Pantalla
# --------------------------------------------------------------------------- #
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 600
SCREEN_SIZE = (SCREEN_WIDTH, SCREEN_HEIGHT)
MOBILE_SCREEN_SIZE = (412, 780)
MIN_SCREEN_WIDTH = 320
MIN_SCREEN_HEIGHT = 480
FPS = 60
MAX_DT = 1 / 20  # Evita "saltos" grandes si la ventana se congela

# --------------------------------------------------------------------------- #
# Colores
# --------------------------------------------------------------------------- #
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
RED = (230, 60, 60)
GREEN = (80, 220, 120)
YELLOW = (255, 210, 70)
CYAN = (90, 200, 255)
ORANGE = (255, 145, 50)
MAGENTA = (225, 90, 255)
PURPLE = (150, 80, 255)
TEAL = (60, 230, 210)
GREY = (160, 160, 170)
DARK_OVERLAY = (0, 0, 0, 160)

# --------------------------------------------------------------------------- #
# Fuentes
# --------------------------------------------------------------------------- #
FONT_MAIN = "arial"
FONT_ALT = "times new roman"
FONT_SIZE_TITLE = 56
FONT_SIZE_LARGE = 36
FONT_SIZE_MEDIUM = 28
FONT_SIZE_SMALL = 20

# --------------------------------------------------------------------------- #
# Jugador
# --------------------------------------------------------------------------- #
PLAYER_IMAGE = "player.png"
PLAYER_SPEED = 320.0             # píxeles / segundo
PLAYER_LIVES = 5
PLAYER_MAX_LIVES = 6
PLAYER_SHOOT_COOLDOWN = 200      # milisegundos entre disparos
PLAYER_INVULNERABLE_TIME = 1200  # milisegundos de invulnerabilidad tras un golpe
PLAYER_BOTTOM_MARGIN = 10

# --------------------------------------------------------------------------- #
# Balas, mejoras y habilidades
# --------------------------------------------------------------------------- #
BULLET_IMAGE = "bullet.png"
BULLET_SPEED = 520.0             # píxeles / segundo
ENEMY_BULLET_SPEED = 270.0       # píxeles / segundo

POWERUP_DROP_CHANCE = 0.20
POWERUP_SPEED = 125.0
SPREAD_DURATION = 10.0           # segundos de láser triple
RAPID_DURATION = 9.0             # segundos de fuego rápido
MAX_SHIELD_HITS = 2
NOVA_CHARGE_PER_KILL = 10        # 100 = Nova lista
NOVA_BOSS_DAMAGE = 20
COMBO_TIMEOUT = 2.8              # segundos antes de perder el multiplicador

# --------------------------------------------------------------------------- #
# Sonidos  (clave lógica -> (archivo, volumen))
# --------------------------------------------------------------------------- #
SOUNDS = {
    "shoot": ("shoot.mp3", 0.35),
    "explosion": ("explosion.mp3", 0.55),
    "player_hit": ("player_hit.mp3", 0.7),
    "player_explosion": ("player_explosion.wav", 0.8),
    "game_over": ("game_over.mp3", 0.8),
    "powerup": ("powerup.wav", 0.5),
    "nova": ("nova.wav", 0.65),
    "boss_hit": ("boss_hit.wav", 0.45),
    "victory": ("victory.wav", 0.65),
}

# --------------------------------------------------------------------------- #
# Jefe final
# --------------------------------------------------------------------------- #
BOSS_IMAGE = "boss_omega.png"


# --------------------------------------------------------------------------- #
# Enemigos y niveles
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class EnemySpec:
    """Describe un tipo de enemigo."""

    image: str
    size: tuple[int, int]
    speed: tuple[float, float]          # rango de velocidad vertical (px/s)
    drift: float = 0.0                  # velocidad horizontal máxima (px/s)
    rotation_speed: float = 0.0         # grados / segundo (0 = sin rotación)
    points: int = 1
    particle_color: tuple[int, int, int] = YELLOW
    hp: int = 1
    wave_amplitude: float = 0.0         # px/s oscilación sinusoidal horizontal
    wave_frequency: float = 3.0         # rad/s
    shoot_interval: float = 0.0         # segundos entre disparos enemigos (0 = no dispara)


@dataclass(frozen=True)
class LevelConfig:
    """Describe un nivel: fondo, enemigos y objetivo."""

    number: int
    name: str
    background: str
    target_kills: int
    waves: tuple[tuple[EnemySpec, int], ...]   # (tipo de enemigo, cantidad)
    background_speed: float = 30.0
    difficulty_ramp: float = 0.6               # +60 % de velocidad al final
    description: tuple[str, ...] = field(default_factory=tuple)
    has_boss: bool = False
    boss_hp: int = 0
    boss_name: str = "ACORAZADO OMEGA"


ENEMY_SCOUT = EnemySpec(
    image="enemy_1.png", size=(44, 44), speed=(110, 160), points=1,
    particle_color=(255, 170, 60),
)
ENEMY_HUNTER = EnemySpec(
    image="enemy_2.png", size=(44, 44), speed=(130, 190), drift=70, points=2,
    particle_color=(120, 200, 255),
)
METEOR = EnemySpec(
    image="meteor.png", size=(52, 52), speed=(150, 240), drift=40,
    rotation_speed=90, points=3, particle_color=(190, 150, 110),
)
ENEMY_INTERCEPTOR = EnemySpec(
    image="enemy_3.png", size=(46, 46), speed=(150, 215),
    wave_amplitude=150.0, wave_frequency=3.4, points=3,
    particle_color=MAGENTA,
)
ENEMY_GUNSHIP = EnemySpec(
    image="enemy_4.png", size=(54, 54), speed=(85, 130), drift=55.0,
    hp=2, shoot_interval=2.4, points=5, particle_color=ORANGE,
)
METEOR_HEAVY = EnemySpec(
    image="meteor_heavy.png", size=(64, 64), speed=(115, 175), drift=35.0,
    rotation_speed=55.0, hp=3, points=6, particle_color=ORANGE,
)

LEVELS: tuple[LevelConfig, ...] = (
    LevelConfig(
        number=1,
        name="Patrulla de exploradores",
        background="background_1.jpg",
        target_kills=12,
        waves=((ENEMY_SCOUT, 8),),
        description=("Destruye 12 naves exploradoras.",),
    ),
    LevelConfig(
        number=2,
        name="Escuadrón cazador",
        background="background_2.jpg",
        target_kills=20,
        waves=((ENEMY_SCOUT, 5), (ENEMY_HUNTER, 7)),
        background_speed=45.0,
        description=("Los cazadores se mueven en zigzag.", "Destruye 20 naves enemigas."),
    ),
    LevelConfig(
        number=3,
        name="Lluvia de meteoritos",
        background="background_1.jpg",
        target_kills=26,
        waves=((ENEMY_HUNTER, 6), (METEOR, 7)),
        background_speed=65.0,
        difficulty_ramp=0.75,
        description=("¡Cuidado con los meteoritos!", "Destruye 26 objetivos."),
    ),
    LevelConfig(
        number=4,
        name="Emboscada fantasma",
        background="background_3.png",
        target_kills=32,
        waves=((ENEMY_INTERCEPTOR, 6), (ENEMY_HUNTER, 5), (METEOR, 4)),
        background_speed=75.0,
        difficulty_ramp=0.75,
        description=("Interceptores con vuelo ondulante.", "Recoge mejoras y logra 32 bajas."),
    ),
    LevelConfig(
        number=5,
        name="Flota de asalto",
        background="background_2.jpg",
        target_kills=36,
        waves=((ENEMY_GUNSHIP, 4), (ENEMY_INTERCEPTOR, 5), (ENEMY_SCOUT, 5)),
        background_speed=80.0,
        difficulty_ramp=0.8,
        description=(
            "¡Los artilleros disparan plasma y resisten 2 golpes!",
            "Destruye 36 objetivos.",
        ),
    ),
    LevelConfig(
        number=6,
        name="Tormenta del núcleo",
        background="background_3.png",
        target_kills=42,
        waves=((ENEMY_GUNSHIP, 5), (METEOR_HEAVY, 3), (ENEMY_INTERCEPTOR, 6)),
        background_speed=95.0,
        difficulty_ramp=0.85,
        description=(
            "Asteroides volcánicos blindados y fuego cruzado.",
            "Supera la defensa élite: 42 objetivos.",
        ),
    ),
    LevelConfig(
        number=7,
        name="Acorazado Nodriza OMEGA",
        background="background_3.png",
        target_kills=1,
        waves=((ENEMY_SCOUT, 3), (ENEMY_INTERCEPTOR, 2)),
        background_speed=110.0,
        difficulty_ramp=0.4,
        description=(
            "¡LA BATALLA FINAL POR LA GALAXIA!",
            "Destruye al Acorazado Nodriza OMEGA.",
        ),
        has_boss=True,
        boss_hp=140,
        boss_name="ACORAZADO OMEGA",
    ),
)
