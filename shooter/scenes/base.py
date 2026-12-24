"""Clase base para todas las escenas (pantallas) del juego."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from ..ui import UIButton, UILayout, extract_pointer_event

if TYPE_CHECKING:
    from ..game import Game


class Scene:
    """Una pantalla del juego: menú, partida, game over...

    El bucle principal llama, en cada frame, a :meth:`handle_event` por cada
    evento, luego a :meth:`update` y finalmente a :meth:`draw`.
    """

    def __init__(self, game: Game) -> None:
        self.game = game
        self.assets = game.assets
        self.time = 0.0  # milisegundos transcurridos en esta escena
        self._pressed_button: dict[tuple[str, int], str] = {}

    def on_enter(self) -> None:
        """Se ejecuta una vez cuando la escena pasa a ser la activa."""
        self._pressed_button.clear()

    def on_resize(self, rect: pygame.Rect) -> None:
        """Se ejecuta cuando cambia el tamaño u orientación de la pantalla."""

    def handle_event(self, event: pygame.event.Event) -> None:
        """Procesa un evento de pygame."""

    def update(self, dt: float) -> None:
        """Actualiza la lógica. ``dt`` está en segundos."""
        self.time += dt * 1000

    def draw(self, surface: pygame.Surface) -> None:
        """Dibuja la escena."""

    @property
    def layout(self) -> UILayout:
        return UILayout(self.game.screen_rect)

    def handle_buttons_event(
        self,
        event: pygame.event.Event,
        buttons: list[UIButton],
    ) -> str | None:
        """Gestiona pulsación/toque y hover en una lista de ``UIButton``.

        Devuelve ``button.action`` cuando se completa un toque/clic sobre un botón.
        """
        if event.type == pygame.MOUSEMOTION and not getattr(event, "touch", False):
            for btn in buttons:
                btn.hovered = btn.rect.collidepoint(event.pos)

        parsed = extract_pointer_event(event, self.game.screen.get_size())
        if parsed is None:
            return None

        kind, pid, pos, _ = parsed
        if kind == "down":
            for btn in buttons:
                if btn.rect.collidepoint(pos):
                    btn.pressed = True
                    self._pressed_button[pid] = btn.action
                    return None
        elif kind == "move":
            target = self._pressed_button.get(pid)
            if target is not None:
                for btn in buttons:
                    if btn.action == target:
                        btn.pressed = btn.rect.collidepoint(pos)
        elif kind == "up":
            target = self._pressed_button.pop(pid, None)
            for btn in buttons:
                btn.pressed = False
            if target is not None:
                for btn in buttons:
                    if btn.action == target and btn.rect.collidepoint(pos):
                        return btn.action
        return None

    @staticmethod
    def is_confirm(event: pygame.event.Event) -> bool:
        """``True`` si el evento es ENTER, E o ESPACIO."""
        return event.type == pygame.KEYDOWN and event.key in (
            pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_e, pygame.K_SPACE,
        )
