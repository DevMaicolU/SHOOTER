"""Persistencia del récord (puntuación máxima) en un archivo JSON."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from . import config

log = logging.getLogger(__name__)


def load_highscore(path: Path = config.HIGHSCORE_FILE) -> int:
    """Lee el récord guardado. Devuelve 0 si no existe o está dañado."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return max(0, int(data.get("highscore", 0)))
    except FileNotFoundError:
        return 0
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        log.warning("Archivo de récord inválido (%s): %s", path, exc)
        return 0


def save_highscore(score: int, path: Path = config.HIGHSCORE_FILE) -> bool:
    """Guarda ``score`` si supera el récord actual. Devuelve ``True`` si es nuevo récord."""
    if score <= load_highscore(path):
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"highscore": int(score)}, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("No se pudo guardar el récord: %s", exc)
    return True
