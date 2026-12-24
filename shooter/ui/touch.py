"""Controles táctiles multitouch y adaptación de puntero para teléfono y PC."""

from __future__ import annotations

import pygame

from .. import config
from ..assets import AssetManager
from .layout import UILayout
from .widgets import draw_panel, draw_text_fitted

PointerId = tuple[str, int]
PointerEvent = tuple[str, PointerId, tuple[int, int], bool]


def extract_pointer_event(
    event: pygame.event.Event,
    surface_size: tuple[int, int],
) -> PointerEvent | None:
    """Normaliza eventos táctiles (FINGER*) y de ratón (MOUSE*) a píxeles.

    Devuelve ``(kind, pointer_id, (x, y), is_touch)`` donde ``kind`` es
    ``"down"``, ``"move"`` o ``"up"``. Ignora eventos sintéticos de ratón
    generados por SDL2 desde pantalla táctil (``event.touch == True``) para
    evitar dobles pulsaciones.
    """
    w, h = max(1, surface_size[0]), max(1, surface_size[1])

    if event.type == pygame.FINGERDOWN:
        pos = (int(event.x * w), int(event.y * h))
        return ("down", ("finger", int(event.finger_id)), pos, True)
    if event.type == pygame.FINGERMOTION:
        pos = (int(event.x * w), int(event.y * h))
        return ("move", ("finger", int(event.finger_id)), pos, True)
    if event.type == pygame.FINGERUP:
        pos = (int(event.x * w), int(event.y * h))
        return ("up", ("finger", int(event.finger_id)), pos, True)

    if getattr(event, "touch", False):
        return None

    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        return ("down", ("mouse", 0), event.pos, False)
    if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
        return ("up", ("mouse", 0), event.pos, False)
    if event.type == pygame.MOUSEMOTION and event.buttons[0]:
        return ("move", ("mouse", 0), event.pos, False)
    return None


class GameplayTouchOverlay:
    """Controles táctiles en pantalla escalados en porcentaje para la partida.

    - Barra superior (siempre accesible con clic o toque): Pausa, Sonido, Táctil.
    - Panel inferior (visible en modo táctil / teléfono):
      - Izquierda: botones ``<`` y ``>`` con deslizamiento continuo entre ellos.
      - Zona de juego: arrastrar el dedo horizontalmente guía la nave.
      - Derecha: ``DISPARO``, interruptor ``AUTO`` y botón ``NOVA`` especial.
    """

    def __init__(self, layout: UILayout) -> None:
        self.layout = layout
        self.auto_fire = False
        self._pointers: dict[PointerId, tuple[str, tuple[int, int]]] = {}

        # Disparadores puntuales consumidos por GameplayScene
        self._nova_triggered = False
        self._pause_triggered = False
        self._mute_triggered = False
        self._touch_toggle_triggered = False

        # Rectángulos calculados en porcentaje
        self.pause_rect = pygame.Rect(0, 0, 0, 0)
        self.mute_rect = pygame.Rect(0, 0, 0, 0)
        self.touch_rect = pygame.Rect(0, 0, 0, 0)

        self.deck_rect = pygame.Rect(0, 0, 0, 0)
        self.left_rect = pygame.Rect(0, 0, 0, 0)
        self.right_rect = pygame.Rect(0, 0, 0, 0)
        self.fire_rect = pygame.Rect(0, 0, 0, 0)
        self.auto_rect = pygame.Rect(0, 0, 0, 0)
        self.nova_rect = pygame.Rect(0, 0, 0, 0)

        self.rebuild(layout)

    # ------------------------------------------------------------------ #
    # Maquetación porcentual
    # ------------------------------------------------------------------ #
    def rebuild(self, layout: UILayout) -> None:
        self.layout = layout
        w, h = layout.width, layout.height

        # Botones de utilidad arriba a la derecha (siempre accesibles)
        btn_h = max(30, min(44, layout.h(0.055 if layout.is_compact else 0.062)))
        btn_w = max(34, min(48, layout.w(0.095 if layout.is_compact else 0.055)))
        gap = max(5, layout.w(0.012))
        margin_r = max(8, layout.w(0.02))
        top_y = max(8, layout.y(0.016))

        self.pause_rect = pygame.Rect(w - margin_r - btn_w, top_y, btn_w, btn_h)
        self.mute_rect = pygame.Rect(self.pause_rect.left - gap - btn_w, top_y, btn_w, btn_h)
        self.touch_rect = pygame.Rect(self.mute_rect.left - gap - btn_w, top_y, btn_w, btn_h)

        # Panel inferior de controles táctiles (17% de altura)
        deck_h = max(92, layout.h(0.175 if layout.is_compact else 0.165))
        self.deck_rect = pygame.Rect(0, h - deck_h, w, deck_h)

        if layout.is_compact:
            self.left_rect = layout.box(0.13, 0.912, 0.185, 0.115, anchor="center")
            self.right_rect = layout.box(0.34, 0.912, 0.185, 0.115, anchor="center")
            self.nova_rect = layout.box(0.615, 0.875, 0.165, 0.058, anchor="center")
            self.auto_rect = layout.box(0.615, 0.945, 0.165, 0.056, anchor="center")
            self.fire_rect = layout.box(0.855, 0.910, 0.215, 0.125, anchor="center")
        else:
            self.left_rect = layout.box(0.085, 0.915, 0.11, 0.11, anchor="center")
            self.right_rect = layout.box(0.215, 0.915, 0.11, 0.11, anchor="center")
            self.nova_rect = layout.box(0.755, 0.880, 0.11, 0.055, anchor="center")
            self.auto_rect = layout.box(0.755, 0.945, 0.11, 0.052, anchor="center")
            self.fire_rect = layout.box(0.905, 0.915, 0.135, 0.12, anchor="center")

    @property
    def top_buttons_left(self) -> int:
        return self.touch_rect.left

    @property
    def top_buttons_width(self) -> int:
        return self.layout.width - self.touch_rect.left + max(8, self.layout.w(0.015))

    def reset_pointers(self) -> None:
        self._pointers.clear()
        self._nova_triggered = False
        self._pause_triggered = False
        self._mute_triggered = False
        self._touch_toggle_triggered = False

    # ------------------------------------------------------------------ #
    # Eventos
    # ------------------------------------------------------------------ #
    def handle_event(self, event: pygame.event.Event, show_controls: bool) -> bool:
        """Procesa un evento táctil o de ratón. Devuelve ``True`` si fue consumido."""
        parsed = extract_pointer_event(event, (self.layout.width, self.layout.height))
        if parsed is None:
            return False

        kind, pid, pos, is_touch = parsed

        if kind == "down":
            if self.pause_rect.collidepoint(pos):
                self._pause_triggered = True
                return True
            if self.mute_rect.collidepoint(pos):
                self._mute_triggered = True
                return True
            if self.touch_rect.collidepoint(pos):
                self._touch_toggle_triggered = True
                return True

            if not show_controls:
                return False

            if self.left_rect.collidepoint(pos):
                self._pointers[pid] = ("left", pos)
                return True
            if self.right_rect.collidepoint(pos):
                self._pointers[pid] = ("right", pos)
                return True
            if self.fire_rect.collidepoint(pos):
                self._pointers[pid] = ("fire", pos)
                return True
            if self.auto_rect.collidepoint(pos):
                self.auto_fire = not self.auto_fire
                self._pointers[pid] = ("auto", pos)
                return True
            if self.nova_rect.collidepoint(pos):
                self._nova_triggered = True
                self._pointers[pid] = ("nova", pos)
                return True

            # Arrastre directo en la zona jugable (táctil o clic sostenido)
            play_top = self.layout.y(0.14 if self.layout.is_compact else 0.12)
            if play_top <= pos[1] <= self.deck_rect.top and (is_touch or show_controls):
                self._pointers[pid] = ("drag", pos)
                return True
            return False

        if kind == "move":
            if pid not in self._pointers:
                return False
            role, _ = self._pointers[pid]
            if role in ("left", "right"):
                if self.left_rect.collidepoint(pos):
                    self._pointers[pid] = ("left", pos)
                elif self.right_rect.collidepoint(pos):
                    self._pointers[pid] = ("right", pos)
                else:
                    # Permite deslizar ligeramente fuera del borde entre botones
                    mid = (self.left_rect.right + self.right_rect.left) // 2
                    dpad_zone = self.left_rect.union(self.right_rect).inflate(28, 28)
                    if dpad_zone.collidepoint(pos):
                        self._pointers[pid] = ("left" if pos[0] < mid else "right", pos)
                    else:
                        self._pointers[pid] = ("none", pos)
                return True
            if role == "drag":
                self._pointers[pid] = ("drag", pos)
                return True
            if role == "fire":
                if self.fire_rect.inflate(24, 24).collidepoint(pos):
                    self._pointers[pid] = ("fire", pos)
                else:
                    self._pointers[pid] = ("none", pos)
                return True
            return True

        if kind == "up":
            return self._pointers.pop(pid, None) is not None

        return False

    # ------------------------------------------------------------------ #
    # Consultas de estado por frame
    # ------------------------------------------------------------------ #
    @property
    def move_direction(self) -> float:
        left = any(role == "left" for role, _ in self._pointers.values())
        right = any(role == "right" for role, _ in self._pointers.values())
        if left and not right:
            return -1.0
        if right and not left:
            return 1.0
        return 0.0

    @property
    def drag_target_x(self) -> float | None:
        for role, pos in self._pointers.values():
            if role == "drag":
                return float(pos[0])
        return None

    @property
    def firing(self) -> bool:
        held = any(role == "fire" for role, _ in self._pointers.values())
        return held or self.auto_fire

    def consume_nova_trigger(self) -> bool:
        val = self._nova_triggered
        self._nova_triggered = False
        return val

    def consume_pause_trigger(self) -> bool:
        val = self._pause_triggered
        self._pause_triggered = False
        return val

    def consume_mute_trigger(self) -> bool:
        val = self._mute_triggered
        self._mute_triggered = False
        return val

    def consume_touch_toggle(self) -> bool:
        val = self._touch_toggle_triggered
        self._touch_toggle_triggered = False
        return val

    # ------------------------------------------------------------------ #
    # Dibujo
    # ------------------------------------------------------------------ #
    def draw(
        self,
        surface: pygame.Surface,
        assets: AssetManager,
        *,
        show_controls: bool,
        muted: bool,
        nova_charge: int,
        now_ms: float,
    ) -> None:
        # 1. Botones superiores de utilidad (siempre visibles y clicables)
        self._draw_pill(surface, assets, self.pause_rect, "||", config.CYAN, active=False)
        self._draw_pill(
            surface,
            assets,
            self.mute_rect,
            "OFF" if muted else "ON",
            config.GREY if muted else config.YELLOW,
            active=not muted,
            sublabel="SND",
        )
        self._draw_pill(
            surface,
            assets,
            self.touch_rect,
            "TAC",
            config.GREEN if show_controls else config.GREY,
            active=show_controls,
        )

        if not show_controls:
            return

        # 2. Fondo semitransparente de la barra de controles táctiles
        deck_surf = pygame.Surface(self.deck_rect.size, pygame.SRCALPHA)
        deck_surf.fill((8, 12, 28, 135))
        pygame.draw.line(deck_surf, (70, 150, 210, 140), (0, 0), (self.deck_rect.width, 0), 2)
        surface.blit(deck_surf, self.deck_rect.topleft)

        left_pressed = any(role == "left" for role, _ in self._pointers.values())
        right_pressed = any(role == "right" for role, _ in self._pointers.values())
        fire_pressed = any(role == "fire" for role, _ in self._pointers.values())

        # Botones de dirección
        self._draw_control_pad(surface, assets, self.left_rect, "<", config.CYAN, pressed=left_pressed)
        self._draw_control_pad(surface, assets, self.right_rect, ">", config.CYAN, pressed=right_pressed)

        # Botón NOVA especial
        nova_ready = nova_charge >= 100
        pulse = nova_ready and (int(now_ms / 180) % 2 == 0)
        nova_border = config.YELLOW if pulse else (config.MAGENTA if nova_ready else config.PURPLE)
        nova_label = "NOVA!" if nova_ready else f"NOVA {nova_charge}%"
        self._draw_nova_button(
            surface, assets, self.nova_rect, nova_label, nova_charge, nova_border, nova_ready,
        )

        # Interruptor AUTO disparo
        auto_color = config.GREEN if self.auto_fire else config.GREY
        auto_label = "AUTO: ON" if self.auto_fire else "AUTO"
        self._draw_control_pad(
            surface, assets, self.auto_rect, auto_label, auto_color,
            pressed=self.auto_fire, base_font=15,
        )

        # Botón principal DISPARO
        self._draw_control_pad(
            surface, assets, self.fire_rect, "FUEGO", config.ORANGE,
            pressed=fire_pressed, base_font=20,
        )

    def _draw_pill(
        self,
        surface: pygame.Surface,
        assets: AssetManager,
        rect: pygame.Rect,
        label: str,
        color: tuple[int, int, int],
        *,
        active: bool,
        sublabel: str | None = None,
    ) -> None:
        fill = (20, 34, 62, 195) if active else (12, 16, 34, 165)
        draw_panel(surface, rect, fill=fill, border=color, radius=8)
        text = f"{sublabel}" if (sublabel and rect.width < 36) else label
        draw_text_fitted(
            surface,
            assets,
            text,
            self.layout.font_size(14, min_px=10),
            color if active else config.WHITE,
            rect.center,
            max_width=max(16, rect.width - 6),
            anchor="center",
            bold=True,
            shadow=False,
            min_size=9,
        )

    def _draw_control_pad(
        self,
        surface: pygame.Surface,
        assets: AssetManager,
        rect: pygame.Rect,
        label: str,
        accent: tuple[int, int, int],
        *,
        pressed: bool,
        base_font: int = 26,
    ) -> None:
        fill = (
            min(255, accent[0] // 2 + 20),
            min(255, accent[1] // 2 + 20),
            min(255, accent[2] // 2 + 20),
            215,
        ) if pressed else (16, 24, 50, 175)
        border = config.WHITE if pressed else accent
        draw_panel(surface, rect, fill=fill, border=border, radius=14)
        draw_text_fitted(
            surface,
            assets,
            label,
            self.layout.font_size(base_font, min_px=12),
            config.WHITE,
            rect.center,
            max_width=max(18, rect.width - 10),
            anchor="center",
            bold=True,
            shadow=True,
            min_size=10,
        )

    def _draw_nova_button(
        self,
        surface: pygame.Surface,
        assets: AssetManager,
        rect: pygame.Rect,
        label: str,
        charge: int,
        border: tuple[int, int, int],
        ready: bool,
    ) -> None:
        fill = (70, 24, 105, 220) if ready else (22, 18, 46, 180)
        draw_panel(surface, rect, fill=fill, border=border, radius=10)
        if not ready and charge > 0:
            inner = rect.inflate(-4, -4)
            inner.width = max(2, int(inner.width * min(100, charge) / 100))
            bar = pygame.Surface(inner.size, pygame.SRCALPHA)
            bar.fill((150, 70, 245, 110))
            surface.blit(bar, inner.topleft)
        draw_text_fitted(
            surface,
            assets,
            label,
            self.layout.font_size(14, min_px=10),
            config.YELLOW if ready else config.WHITE,
            rect.center,
            max_width=max(18, rect.width - 8),
            anchor="center",
            bold=True,
            shadow=True,
            min_size=9,
        )
