"""Escenas (pantallas) del juego."""

from .auth import AuthScene
from .base import Scene
from .game_over import GameOverScene
from .gameplay import GameplayScene
from .instructions import InstructionsScene
from .leaderboard import LeaderboardScene
from .menu import MenuScene
from .splash import SplashScene
from .transitions import EndingScene, LevelCompleteScene, VictoryScene

__all__ = [
    "AuthScene",
    "EndingScene",
    "GameOverScene",
    "GameplayScene",
    "InstructionsScene",
    "LeaderboardScene",
    "LevelCompleteScene",
    "MenuScene",
    "Scene",
    "SplashScene",
    "VictoryScene",
]
