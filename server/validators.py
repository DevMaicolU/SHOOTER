"""Validación estricta de credenciales y reglas anti-trampas para partidas."""

from __future__ import annotations

import re
from dataclasses import dataclass

USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")
RUN_ID_RE = re.compile(r"^[0-9a-fA-F-]{16,36}$")
VALID_OUTCOMES = frozenset({"victory", "gameover", "restart"})


class ValidationError(ValueError):
    """Error de validación de entrada del cliente (HTTP 400 / 422)."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedRun:
    client_run_id: str
    outcome: str
    score: int
    kills: int
    level_reached: int
    max_combo: int
    duration_seconds: float


def validate_credentials(username: object, password: object) -> tuple[str, str]:
    """Valida usuario y contraseña de forma segura contra inyecciones y claves débiles."""
    if not isinstance(username, str) or not isinstance(password, str):
        raise ValidationError("Usuario y contraseña deben ser texto.")

    clean_user = username.strip()
    if not USERNAME_RE.match(clean_user):
        raise ValidationError(
            "El usuario debe tener entre 3 y 20 caracteres (solo letras, números y guion bajo)."
        )

    if len(password) < 6 or len(password) > 72:
        raise ValidationError("La contraseña debe tener entre 6 y 72 caracteres.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValidationError("La contraseña debe incluir al menos una letra y un número.")

    return clean_user, password


def validate_run_payload(data: object, *, max_levels: int = 7) -> ValidatedRun:
    """Valida una partida enviada y rechaza puntuaciones alteradas o imposibles."""
    if not isinstance(data, dict):
        raise ValidationError("Formato de partida inválido.")

    run_id = data.get("client_run_id")
    if not isinstance(run_id, str) or not RUN_ID_RE.match(run_id):
        raise ValidationError("Identificador de partida inválido.")

    outcome = data.get("outcome")
    if not isinstance(outcome, str) or outcome not in VALID_OUTCOMES:
        raise ValidationError("Resultado de partida inválido.")

    try:
        score = int(data.get("score", -1))
        kills = int(data.get("kills", -1))
        level_reached = int(data.get("level_reached", 0))
        max_combo = int(data.get("max_combo", 1))
        duration = float(data.get("duration_seconds", 0.0))
    except (TypeError, ValueError) as exc:
        raise ValidationError("Los valores numéricos de la partida son inválidos.") from exc

    if score < 0 or kills < 0 or kills > 2000:
        raise ValidationError("Puntuación o bajas fuera de rango.", status_code=422)
    if level_reached < 1 or level_reached > max_levels:
        raise ValidationError("Nivel alcanzado fuera de rango.", status_code=422)
    if outcome == "victory" and level_reached != max_levels:
        raise ValidationError("Una victoria completa requiere superar el nivel final.", status_code=422)
    if max_combo < 1 or max_combo > 5:
        raise ValidationError("Multiplicador de combo inválido.", status_code=422)
    if duration < 0.1 or duration > 14_400.0:
        raise ValidationError("Duración de partida inválida.", status_code=422)

    # Cota anti-trampas basada en física del juego: máx ~30 pts/baja + jefe + bonus
    max_plausible_score = kills * 35 + level_reached * 120 + (150 if outcome == "victory" else 60)
    if score > max_plausible_score:
        raise ValidationError(
            "Puntuación rechazada por validación anti-trampas.",
            status_code=422,
        )
    if score > 150 and kills < 10 and duration < 2.0:
        raise ValidationError(
            "Duración inconsistente con la puntuación enviada.",
            status_code=422,
        )

    return ValidatedRun(
        client_run_id=run_id,
        outcome=outcome,
        score=score,
        kills=kills,
        level_reached=level_reached,
        max_combo=max_combo,
        duration_seconds=round(duration, 2),
    )
