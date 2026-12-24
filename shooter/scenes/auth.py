"""Pantalla limpia y fluida de inicio de sesión / registro (estilo app moderna)."""

from __future__ import annotations

import threading
from typing import Any

import pygame

from .. import config
from ..network import ApiError
from ..ui import (
    ScrollingBackground,
    Starfield,
    UIButton,
    UILayout,
    draw_panel,
    draw_spinner,
    draw_text,
    draw_text_fitted,
    extract_pointer_event,
)
from .base import Scene

KEYPAD_ROWS_ALPHA = (
    ("Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"),
    ("A", "S", "D", "F", "G", "H", "J", "K", "L", "_"),
    ("Z", "X", "C", "V", "B", "N", "M", "123", "DEL"),
)
KEYPAD_ROWS_NUM = (
    ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
    ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j"),
    ("k", "l", "m", "n", "o", "p", "q", "ABC", "DEL"),
)


class AuthScene(Scene):
    """Login y creación de cuenta minimalista, sin bloqueos y adaptado a PC y teléfono."""

    def __init__(self, game, *, initial_mode: str = "login") -> None:
        super().__init__(game)
        self.mode = initial_mode if initial_mode in ("login", "register") else "login"
        self.background = self._build_background(game.screen_rect.size)
        self.starfield = Starfield(game.screen_rect.size, count=50, seed=31)

        self.username = ""
        self.password = ""
        self.active_field = "username"  # "username" | "password"
        self.show_password = False
        self.show_keypad = False
        self.keypad_numeric = False
        self._text_input_active = False

        self.submitting = False
        self._pending_auth_result: tuple[dict[str, Any] | None, str | None] | None = None
        self.status_message = ""
        self.status_color = config.GREY

        # Superficies en caché para evitar asignaciones de memoria por frame (60 FPS fluidos)
        self._overlay_surf: pygame.Surface | None = None
        self._card_rect = pygame.Rect(0, 0, 0, 0)
        self._seg_bg_rect = pygame.Rect(0, 0, 0, 0)
        self.username_rect = pygame.Rect(0, 0, 0, 0)
        self.password_rect = pygame.Rect(0, 0, 0, 0)
        self._eye_rect = pygame.Rect(0, 0, 0, 0)
        self._offline_rect = pygame.Rect(0, 0, 0, 0)
        self._keypad_link_rect = pygame.Rect(0, 0, 0, 0)
        self._offline_hover = False

        self.buttons: list[UIButton] = []
        self.keypad_buttons: list[UIButton] = []
        self._rebuild_ui()

    def _build_background(self, size: tuple[int, int]) -> ScrollingBackground:
        return ScrollingBackground(self.assets.background(config.LEVELS[0].background, size=size), 14)

    def _build_overlay(self, size: tuple[int, int]) -> pygame.Surface:
        surf = pygame.Surface(size, pygame.SRCALPHA)
        surf.fill((6, 10, 24, 175))
        return surf

    def on_enter(self) -> None:
        super().on_enter()
        try:
            pygame.key.set_repeat(360, 42)
        except pygame.error:
            pass
        self._enable_text_input()

    def _leave_scene(self, next_scene: Scene) -> None:
        self._disable_text_input()
        try:
            pygame.key.set_repeat(0)
        except pygame.error:
            pass
        self.game.change_scene(next_scene)

    def _enable_text_input(self) -> None:
        try:
            pygame.key.start_text_input()
            self._text_input_active = True
            rect = self.password_rect if self.active_field == "password" else self.username_rect
            if rect.width > 0:
                pygame.key.set_text_input_rect(rect)
        except (pygame.error, AttributeError):
            self._text_input_active = False
            if self.game.is_android and not self.show_keypad:
                self.show_keypad = True
                self._rebuild_ui()

    def _disable_text_input(self) -> None:
        self._text_input_active = False
        try:
            pygame.key.stop_text_input()
        except (pygame.error, AttributeError):
            pass

    # ------------------------------------------------------------------ #
    # Maquetación limpia en porcentaje (estilo app moderna)
    # ------------------------------------------------------------------ #
    def _rebuild_ui(self) -> None:
        layout = self.layout
        compact = layout.is_compact
        self._overlay_surf = self._build_overlay((layout.width, layout.height))

        shift_y = -0.10 if self.show_keypad else 0.0
        card_w = 0.88 if compact else 0.52
        card_h = 0.52 if compact else 0.58
        card_cy = (0.53 if compact else 0.55) + shift_y
        self._card_rect = layout.box(0.5, card_cy, card_w, card_h, anchor="center")

        inner_w = card_w - (0.08 if compact else 0.07)
        seg_h = 0.056 if compact else 0.066
        seg_y = self._card_rect.top / layout.height + (0.062 if compact else 0.072)
        self._seg_bg_rect = layout.box(0.5, seg_y, inner_w, seg_h, anchor="center")

        tab_w = (inner_w - 0.014) / 2
        tab_h = seg_h - 0.008
        field_h = 0.060 if compact else 0.074

        user_y = seg_y + (0.115 if compact else 0.128)
        pwd_y = user_y + (0.112 if compact else 0.128)
        btn_y = pwd_y + (0.122 if compact else 0.136)

        self.username_rect = layout.box(0.5, user_y, inner_w, field_h, anchor="center")
        self.password_rect = layout.box(0.5, pwd_y, inner_w, field_h, anchor="center")

        # Botón "Ver/Ocultar" integrado dentro del borde derecho del campo Contraseña
        eye_w = max(56, int(self.password_rect.width * (0.24 if compact else 0.20)))
        eye_h = max(24, self.password_rect.height - 10)
        self._eye_rect = pygame.Rect(
            self.password_rect.right - eye_w - 5,
            self.password_rect.centery - eye_h // 2,
            eye_w,
            eye_h,
        )

        if self.submitting:
            submit_label = "Conectando..."
        elif self.mode == "login":
            submit_label = "Iniciar sesión"
        else:
            submit_label = "Crear cuenta"

        self.buttons = [
            UIButton(
                "tab_login", "Iniciar sesión",
                layout.box(0.5 - tab_w / 2 - 0.004, seg_y, tab_w, tab_h),
                accent=config.CYAN if self.mode == "login" else (40, 52, 80),
                active=self.mode == "login",
            ),
            UIButton(
                "tab_register", "Crear cuenta",
                layout.box(0.5 + tab_w / 2 + 0.004, seg_y, tab_w, tab_h),
                accent=config.GREEN if self.mode == "register" else (40, 52, 80),
                active=self.mode == "register",
            ),
            UIButton(
                "submit", submit_label,
                layout.box(0.5, btn_y, inner_w, field_h * 1.04),
                accent=config.GREEN if self.mode == "register" else config.CYAN,
                active=not self.submitting,
            ),
        ]

        self._rebuild_keypad(layout)

    def _rebuild_keypad(self, layout: UILayout) -> None:
        self.keypad_buttons = []
        if not self.show_keypad:
            return
        rows = KEYPAD_ROWS_NUM if self.keypad_numeric else KEYPAD_ROWS_ALPHA
        top_y = 0.725
        row_h = 0.074
        gap_y = 0.012
        for r_idx, row in enumerate(rows):
            n = len(row)
            key_w = (0.94 - (n - 1) * 0.008) / n
            y = top_y + r_idx * (row_h + gap_y) + row_h / 2
            for c_idx, key in enumerate(row):
                x = 0.03 + c_idx * (key_w + 0.008) + key_w / 2
                if key == "DEL":
                    accent = config.RED
                elif key in ("123", "ABC"):
                    accent = config.YELLOW
                else:
                    accent = config.CYAN
                self.keypad_buttons.append(
                    UIButton(f"key:{key}", key, layout.box(x, y, key_w, row_h), accent=accent)
                )

    def on_resize(self, rect: pygame.Rect) -> None:
        self.background = self._build_background(rect.size)
        self.starfield.resize(rect.size)
        self._rebuild_ui()

    # ------------------------------------------------------------------ #
    # Entrada de texto y eventos
    # ------------------------------------------------------------------ #
    def _append_char(self, text: str) -> None:
        if self.submitting:
            return
        if self.active_field == "username":
            for ch in text:
                if (ch.isalnum() or ch == "_") and len(self.username) < 20:
                    self.username += ch
        elif self.active_field == "password":
            for ch in text:
                if ch.isprintable() and len(self.password) < 72:
                    self.password += ch

    def _backspace(self) -> None:
        if self.submitting:
            return
        if self.active_field == "username":
            self.username = self.username[:-1]
        elif self.active_field == "password":
            self.password = self.password[:-1]

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.TEXTINPUT:
            self._append_char(event.text)
            return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_BACKSPACE:
                self._backspace()
                return
            if event.key == pygame.K_TAB:
                self.active_field = "password" if self.active_field == "username" else "username"
                self._enable_text_input()
                return
            if event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                if self.active_field == "username" and not self.password:
                    self.active_field = "password"
                    self._enable_text_input()
                else:
                    self._submit(blocking=False)
                return
            if event.key in (pygame.K_ESCAPE, getattr(pygame, "K_AC_BACK", -1)):
                if self.show_keypad:
                    self.show_keypad = False
                    self._rebuild_ui()
                else:
                    self._enter_offline()
                return
            if not self._text_input_active and event.unicode and event.unicode.isprintable():
                self._append_char(event.unicode)
                return

        if event.type == pygame.MOUSEMOTION and not getattr(event, "touch", False):
            self._offline_hover = self._offline_rect.collidepoint(event.pos)

        parsed = extract_pointer_event(event, self.game.screen.get_size())
        if parsed is not None and parsed[0] == "down":
            pos = parsed[2]
            if self._eye_rect.collidepoint(pos):
                self.show_password = not self.show_password
                return
            if self.username_rect.collidepoint(pos):
                self.active_field = "username"
                self._enable_text_input()
                return
            if self.password_rect.collidepoint(pos):
                self.active_field = "password"
                self._enable_text_input()
                return
            if self._offline_rect.inflate(16, 12).collidepoint(pos):
                self._enter_offline()
                return
            if self._keypad_link_rect.width > 0 and self._keypad_link_rect.inflate(16, 12).collidepoint(pos):
                self.show_keypad = not self.show_keypad
                self._rebuild_ui()
                return

        action = self.handle_buttons_event(event, self.buttons + self.keypad_buttons)
        if action is None:
            return
        if action == "tab_login" and not self.submitting:
            self.mode = "login"
            self.status_message = ""
            self._rebuild_ui()
        elif action == "tab_register" and not self.submitting:
            self.mode = "register"
            self.status_message = "Clave: mín. 6 caracteres con letra y número."
            self.status_color = config.GREY
            self._rebuild_ui()
        elif action == "submit":
            self._submit(blocking=False)
        elif action.startswith("key:"):
            key = action[4:]
            if key == "DEL":
                self._backspace()
            elif key == "123":
                self.keypad_numeric = True
                self._rebuild_ui()
            elif key == "ABC":
                self.keypad_numeric = False
                self._rebuild_ui()
            else:
                self._append_char(key)

    def _submit(self, *, blocking: bool = True) -> None:
        if self.submitting:
            return
        username = self.username.strip()
        password = self.password
        if not username:
            self.active_field = "username"
            self.status_message = "Escribe tu nombre de usuario."
            self.status_color = config.ORANGE
            return
        if not password:
            self.active_field = "password"
            self.status_message = "Escribe tu contraseña."
            self.status_color = config.ORANGE
            return

        if blocking:
            try:
                res = (
                    self.game.api.register(username, password)
                    if self.mode == "register"
                    else self.game.api.login(username, password)
                )
            except ApiError as exc:
                self.status_message = str(exc)
                self.status_color = config.RED
                return
            self._complete_login(res)
            return

        # Envío en segundo plano para no congelar jamás los 60 FPS de la interfaz
        self.submitting = True
        self.status_message = ""
        self._rebuild_ui()
        mode = self.mode

        def _worker() -> None:
            try:
                res = (
                    self.game.api.register(username, password)
                    if mode == "register"
                    else self.game.api.login(username, password)
                )
                self._pending_auth_result = (res, None)
            except ApiError as exc:
                self._pending_auth_result = (None, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _complete_login(self, res: dict[str, Any]) -> None:
        stats = res.get("stats", {})
        if isinstance(stats, dict) and stats.get("best_score", 0) > self.game.highscore:
            self.game.highscore = int(stats["best_score"])
        from .menu import MenuScene
        self._leave_scene(MenuScene(self.game))

    def _enter_offline(self) -> None:
        from .menu import MenuScene
        self._leave_scene(MenuScene(self.game))

    # ------------------------------------------------------------------ #
    # Actualización y dibujo (60 FPS fluidos)
    # ------------------------------------------------------------------ #
    def update(self, dt: float) -> None:
        super().update(dt)
        self.background.update(dt)
        self.starfield.update(dt)

        if self._pending_auth_result is not None:
            res, err = self._pending_auth_result
            self._pending_auth_result = None
            self.submitting = False
            if err is not None or res is None:
                self.status_message = err or "No se pudo iniciar sesión."
                self.status_color = config.RED
                self._rebuild_ui()
            else:
                self._complete_login(res)

    def draw(self, surface: pygame.Surface) -> None:
        self.background.draw(surface)
        if self._overlay_surf is not None:
            surface.blit(self._overlay_surf, (0, 0))
        self.starfield.draw(surface)

        layout = UILayout(surface.get_rect())
        cx = layout.x(0.5)

        if not self.show_keypad:
            # Emblema de nave + título limpio arriba de la tarjeta
            ship_size = layout.scale_size((56, 42))
            ship = self.assets.image(config.PLAYER_IMAGE, size=ship_size)
            surface.blit(ship, ship.get_rect(center=(cx, layout.y(0.095))))

            draw_text_fitted(
                surface, self.assets, config.TITLE,
                layout.font_size(34, min_px=24), config.WHITE,
                (cx, layout.y(0.165)), layout.w(0.85), bold=True,
            )
            sub = (
                "Inicia sesión para guardar tu récord"
                if self.mode == "login"
                else "Crea tu cuenta de piloto"
            )
            draw_text_fitted(
                surface, self.assets, sub,
                layout.font_size(15, min_px=11), config.GREY,
                (cx, layout.y(0.215)), layout.w(0.86),
            )

        # Tarjeta principal
        draw_panel(surface, self._card_rect, fill=(13, 18, 38, 232), border=(55, 85, 130), radius=18)

        # Fondo del selector de pestañas
        draw_panel(surface, self._seg_bg_rect, fill=(8, 12, 26, 220), border=(40, 60, 95), radius=12)

        # Botones (pestañas + CTA principal)
        for btn in self.buttons:
            btn.draw(surface, self.assets, layout, base_font_size=18 if layout.is_compact else 19)

        # Campos de texto
        self._draw_input_box(
            surface, layout, self.username_rect, "Usuario", self.username,
            focused=self.active_field == "username", placeholder="Tu nombre de usuario",
        )
        pwd_placeholder = (
            "Mín. 6 chars (letra + número)" if self.mode == "register" else "Tu contraseña"
        )
        masked = self.password if self.show_password else ("•" * len(self.password))
        self._draw_input_box(
            surface, layout, self.password_rect, "Contraseña", masked,
            focused=self.active_field == "password", placeholder=pwd_placeholder,
            right_padding=self._eye_rect.width + 12,
        )

        # Botón inline Ver / Ocultar dentro del campo contraseña
        eye_border = config.CYAN if self.show_password else (70, 95, 135)
        draw_panel(surface, self._eye_rect, fill=(22, 32, 62, 230), border=eye_border, radius=8)
        eye_font = self.assets.font(layout.font_size(13, min_px=10), bold=True)
        draw_text(
            surface, eye_font, "Ocultar" if self.show_password else "Ver",
            config.WHITE, self._eye_rect.center, anchor="center", shadow=False,
        )

        # Mensaje de error / ayuda o spinner animado mientras conecta
        msg_y = (self.password_rect.bottom + self.buttons[-1].rect.top) // 2
        if self.submitting:
            draw_spinner(surface, (cx - 58, msg_y), 9, self.time, config.CYAN)
            draw_text_fitted(
                surface, self.assets, "Conectando...",
                layout.font_size(14, min_px=11), config.CYAN,
                (cx + 12, msg_y), self._card_rect.width - 60, anchor="center", shadow=False,
            )
        elif self.status_message:
            draw_text_fitted(
                surface, self.assets, self.status_message,
                layout.font_size(14, min_px=10), self.status_color,
                (cx, msg_y), self._card_rect.width - 24, anchor="center", shadow=False,
            )

        # Enlaces sutiles en la parte inferior (sin cajas pesadas)
        footer_y = min(layout.y(0.90), self._card_rect.bottom + max(24, layout.h(0.05)))
        if not self.show_keypad:
            link_font = self.assets.font(layout.font_size(15, min_px=12))
            link_col = config.WHITE if self._offline_hover else config.GREY
            self._offline_rect = draw_text(
                surface, link_font, "Continuar sin cuenta",
                link_col, (cx, footer_y), anchor="center", shadow=False,
            )

            # En teléfono/táctil mostrar enlace discreto para abrir el teclado en pantalla
            if layout.is_compact or self.game.touch_detected:
                kp_font = self.assets.font(layout.font_size(13, min_px=11))
                self._keypad_link_rect = draw_text(
                    surface, kp_font, "Abrir teclado en pantalla",
                    config.CYAN, (cx, footer_y + link_font.get_height() + 12),
                    anchor="center", shadow=False,
                )
            else:
                self._keypad_link_rect = pygame.Rect(0, 0, 0, 0)
        else:
            self._offline_rect = pygame.Rect(0, 0, 0, 0)
            kp_bg = pygame.Rect(0, layout.y(0.70), layout.width, layout.height - layout.y(0.70))
            draw_panel(surface, kp_bg, fill=(8, 12, 28, 240), border=config.CYAN, radius=8)
            kp_close_font = self.assets.font(layout.font_size(13, min_px=11), bold=True)
            self._keypad_link_rect = draw_text(
                surface, kp_close_font, "Ocultar teclado",
                config.YELLOW, (cx, layout.y(0.675)), anchor="center", shadow=False,
            )
            for kbtn in self.keypad_buttons:
                kbtn.draw(surface, self.assets, layout, base_font_size=16)

    def _draw_input_box(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        rect: pygame.Rect,
        label: str,
        value: str,
        *,
        focused: bool,
        placeholder: str,
        right_padding: int = 12,
    ) -> None:
        label_font = self.assets.font(layout.font_size(14, min_px=11), bold=True)
        draw_text(
            surface, label_font, label,
            config.WHITE if focused else config.GREY,
            (rect.left + 2, rect.top - label_font.get_height() - 4),
            shadow=False,
        )
        border = config.CYAN if focused else (58, 76, 112)
        fill = (20, 29, 58, 245) if focused else (11, 16, 34, 230)
        draw_panel(surface, rect, fill=fill, border=border, radius=10)

        cursor = "|" if (focused and not self.submitting and int(self.time / 480) % 2 == 0) else ""
        shown = (value + cursor) if (value or focused) else placeholder
        color = config.WHITE if (value or focused) else (112, 120, 142)

        text_font = self.assets.font(layout.font_size(17, min_px=12))
        max_w = max(40, rect.width - 14 - right_padding)
        # Si el texto es largo, mostrar el final (como un input real de app)
        display_text = shown
        while len(display_text) > 1 and text_font.size(display_text)[0] > max_w:
            display_text = display_text[1:]

        draw_text(
            surface, text_font, display_text, color,
            (rect.left + 12, rect.centery), anchor="midleft", shadow=False,
        )
