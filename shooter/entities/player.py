"""Nave del jugador con soporte táctil, escudo y mejoras de armamento."""

from __future__ import annotations

import math

import pygame

from .. import config
from .bullet import Bullet


class Player(pygame.sprite.Sprite):
    """Nave controlada por el jugador.

    El movimiento se basa en ``dt`` (segundos), por lo que la velocidad es la
    misma sin importar los FPS. Los tiempos (disparo, invulnerabilidad) se
    expresan en milisegundos del reloj *de juego* (que se detiene en pausa).
    """

    def __init__(
        self,
        image: pygame.Surface,
        bounds: pygame.Rect,
        bottom_margin: int = config.PLAYER_BOTTOM_MARGIN,
    ) -> None:
        super().__init__()
        self.image = image
        self.mask = pygame.mask.from_surface(image)
        self.bounds = bounds
        self.bottom_margin = bottom_margin
        self.rect = image.get_rect()
        self.speed = config.PLAYER_SPEED
        self.lives = config.PLAYER_LIVES
        self.shield = 0
        self.spread_timer = 0.0
        self.rapid_timer = 0.0
        self.last_hit_absorbed = False
        self._pos_x = 0.0
        self._last_shot = -config.PLAYER_SHOOT_COOLDOWN
        self._invulnerable_until = 0.0
        self.reset()

    # ------------------------------------------------------------------ #
    def reset(self) -> None:
        """Coloca la nave en el centro inferior y restaura sus vidas."""
        self.rect.midbottom = (
            self.bounds.centerx,
            self.bounds.bottom - self.bottom_margin,
        )
        self._pos_x = float(self.rect.x)
        self.lives = config.PLAYER_LIVES
        self.shield = 0
        self.spread_timer = 0.0
        self.rapid_timer = 0.0
        self.last_hit_absorbed = False
        self._last_shot = -config.PLAYER_SHOOT_COOLDOWN
        self._invulnerable_until = 0.0

    def set_bounds(
        self,
        bounds: pygame.Rect,
        *,
        image: pygame.Surface | None = None,
        bottom_margin: int | None = None,
        speed: float | None = None,
    ) -> None:
        """Adapta la nave a un nuevo viewport conservando su posición en porcentaje."""
        old_w = max(1, self.bounds.width)
        rel_cx = (self.rect.centerx - self.bounds.left) / old_w
        self.bounds = bounds
        if bottom_margin is not None:
            self.bottom_margin = bottom_margin
        if speed is not None:
            self.speed = speed
        if image is not None:
            self.image = image
            self.mask = pygame.mask.from_surface(image)
            self.rect = image.get_rect()

        target_cx = round(bounds.left + rel_cx * bounds.width)
        self.rect.midbottom = (target_cx, bounds.bottom - self.bottom_margin)
        max_x = max(bounds.left, bounds.right - self.rect.width)
        self._pos_x = float(max(bounds.left, min(self.rect.x, max_x)))
        self.rect.x = round(self._pos_x)

    # ------------------------------------------------------------------ #
    # Movimiento
    # ------------------------------------------------------------------ #
    def move(self, direction: float, dt: float) -> None:
        """Mueve horizontalmente. ``direction`` es -1 (izq.), 0 o 1 (der.)."""
        self._pos_x += direction * self.speed * dt
        max_x = max(self.bounds.left, self.bounds.right - self.rect.width)
        self._pos_x = max(float(self.bounds.left), min(self._pos_x, float(max_x)))
        self.rect.x = round(self._pos_x)

    def move_towards_x(self, target_x: float, dt: float) -> None:
        """Mueve la nave suavemente hacia ``target_x`` (arrastre táctil)."""
        diff = target_x - self.rect.centerx
        if abs(diff) <= 4.0:
            return
        max_step = self.speed * 1.35 * dt
        step = max(-max_step, min(max_step, diff))
        self._pos_x += step
        max_x = max(self.bounds.left, self.bounds.right - self.rect.width)
        self._pos_x = max(float(self.bounds.left), min(self._pos_x, float(max_x)))
        self.rect.x = round(self._pos_x)

    def handle_input(self, keys: pygame.key.ScancodeWrapper, dt: float) -> None:
        direction = 0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            direction -= 1
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            direction += 1
        if direction:
            self.move(direction, dt)

    # ------------------------------------------------------------------ #
    # Mejoras y disparo
    # ------------------------------------------------------------------ #
    def update_timers(self, dt: float) -> None:
        if self.spread_timer > 0:
            self.spread_timer = max(0.0, self.spread_timer - dt)
        if self.rapid_timer > 0:
            self.rapid_timer = max(0.0, self.rapid_timer - dt)

    def apply_powerup(self, kind: str) -> str:
        """Aplica una mejora recogida y devuelve un texto breve de confirmación."""
        if kind == "spread":
            self.spread_timer = config.SPREAD_DURATION
            return "¡LÁSER TRIPLE!"
        if kind == "rapid":
            self.rapid_timer = config.RAPID_DURATION
            return "¡FUEGO RÁPIDO!"
        if kind == "shield":
            self.shield = min(config.MAX_SHIELD_HITS, self.shield + 1)
            return f"¡ESCUDO x{self.shield}!"
        if kind == "heal":
            if self.lives < config.PLAYER_MAX_LIVES:
                self.lives += 1
                return "+1 VIDA"
            return "+15 BONUS"
        return "¡MEJORA!"

    @property
    def shoot_cooldown(self) -> float:
        factor = 0.48 if self.rapid_timer > 0 else 1.0
        return config.PLAYER_SHOOT_COOLDOWN * factor

    def can_shoot(self, now: float) -> bool:
        return now - self._last_shot >= self.shoot_cooldown

    def register_shot(self, now: float) -> None:
        self._last_shot = now

    @property
    def gun_position(self) -> tuple[int, int]:
        """Punto desde el que salen las balas (centro superior de la nave)."""
        return self.rect.midtop

    def fire_bolts(
        self,
        bullet_image: pygame.Surface,
        bullet_speed: float = config.BULLET_SPEED,
    ) -> list[Bullet]:
        """Genera los proyectiles del disparo (1 normal o 3 en abanico con Láser Triple)."""
        if self.spread_timer <= 0:
            return [Bullet(bullet_image, self.gun_position, speed=bullet_speed, bounds=self.bounds)]

        center_bullet = Bullet(bullet_image, self.gun_position, speed=bullet_speed, bounds=self.bounds)
        wing_offset_x = max(8, self.rect.width // 3)
        wing_y = self.rect.top + self.rect.height // 4
        left_vel = pygame.Vector2(0, -bullet_speed).rotate(-14)
        right_vel = pygame.Vector2(0, -bullet_speed).rotate(14)
        left_bullet = Bullet(
            bullet_image,
            (self.rect.centerx - wing_offset_x, wing_y),
            speed=bullet_speed,
            velocity=left_vel,
            bounds=self.bounds,
        )
        right_bullet = Bullet(
            bullet_image,
            (self.rect.centerx + wing_offset_x, wing_y),
            speed=bullet_speed,
            velocity=right_vel,
            bounds=self.bounds,
        )
        return [left_bullet, center_bullet, right_bullet]

    # ------------------------------------------------------------------ #
    # Daño
    # ------------------------------------------------------------------ #
    def is_invulnerable(self, now: float) -> bool:
        return now < self._invulnerable_until

    def take_hit(self, now: float) -> bool:
        """Aplica un golpe. Devuelve ``True`` si recibió impacto (escudo o casco)."""
        if self.is_invulnerable(now) or not self.alive_ship:
            return False
        if self.shield > 0:
            self.shield -= 1
            self.last_hit_absorbed = True
            self._invulnerable_until = now + 450
            return True
        self.last_hit_absorbed = False
        self.lives -= 1
        self._invulnerable_until = now + config.PLAYER_INVULNERABLE_TIME
        return True

    @property
    def alive_ship(self) -> bool:
        return self.lives > 0

    # ------------------------------------------------------------------ #
    def draw(self, surface: pygame.Surface, now: float) -> None:
        # Parpadea mientras es invulnerable.
        if self.is_invulnerable(now) and int(now / 100) % 2 == 0:
            return

        # Llama del propulsor bajo la nave
        flame_len = max(6, int((10 + 4 * math.sin(now / 45.0)) * (self.rect.height / 75.0)))
        flame_w = max(4, self.rect.width // 7)
        cx, by = self.rect.centerx, self.rect.bottom - 2
        pygame.draw.polygon(
            surface,
            config.CYAN if self.rapid_timer > 0 else config.ORANGE,
            [(cx - flame_w, by), (cx + flame_w, by), (cx, by + flame_len)],
        )
        pygame.draw.polygon(
            surface,
            config.WHITE,
            [(cx - flame_w // 2, by), (cx + flame_w // 2, by), (cx, by + flame_len // 2 + 2)],
        )

        surface.blit(self.image, self.rect)

        # Burbuja de escudo deflector
        if self.shield > 0:
            pulse = int(2 * math.sin(now / 140.0))
            radius = max(self.rect.width, self.rect.height) // 2 + 6 + pulse
            ring = pygame.Surface((radius * 2 + 6, radius * 2 + 6), pygame.SRCALPHA)
            center = (radius + 3, radius + 3)
            pygame.draw.circle(ring, (60, 230, 210, 40), center, radius)
            pygame.draw.circle(ring, (80, 240, 225, 195), center, radius, width=2)
            if self.shield >= 2:
                pygame.draw.circle(ring, (160, 255, 245, 140), center, max(2, radius - 4), width=2)
            surface.blit(ring, ring.get_rect(center=self.rect.center))
