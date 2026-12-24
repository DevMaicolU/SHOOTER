"""Sistema de partículas, ondas de choque Nova y textos flotantes de combate."""

from __future__ import annotations

import random
from dataclasses import dataclass

import pygame

from .. import config


@dataclass
class Particle:
    pos: pygame.Vector2
    vel: pygame.Vector2
    color: tuple[int, int, int]
    radius: float
    life: float
    max_life: float


@dataclass
class Shockwave:
    center: pygame.Vector2
    radius: float
    max_radius: float
    color: tuple[int, int, int]
    life: float
    max_life: float


@dataclass
class FloatingPopup:
    pos: pygame.Vector2
    text: str
    color: tuple[int, int, int]
    life: float
    max_life: float


class ParticleSystem:
    """Gestiona partículas, ondas Nova y avisos flotantes que se desvanecen."""

    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.particles: list[Particle] = []
        self.shockwaves: list[Shockwave] = []
        self.popups: list[FloatingPopup] = []
        self._popup_fonts: dict[int, pygame.font.Font] = {}

    def explode(
        self,
        position: tuple[float, float],
        color: tuple[int, int, int],
        count: int = 18,
        speed: float = 180.0,
    ) -> None:
        for _ in range(count):
            direction = pygame.Vector2(1, 0).rotate(self.rng.uniform(0, 360))
            life = self.rng.uniform(0.35, 0.8)
            self.particles.append(Particle(
                pos=pygame.Vector2(position),
                vel=direction * self.rng.uniform(speed * 0.3, speed),
                color=color,
                radius=self.rng.uniform(2, 4.5),
                life=life,
                max_life=life,
            ))

    def trigger_shockwave(
        self,
        center: tuple[float, float],
        max_radius: float,
        color: tuple[int, int, int] = config.MAGENTA,
        duration: float = 0.55,
    ) -> None:
        self.shockwaves.append(Shockwave(
            center=pygame.Vector2(center),
            radius=12.0,
            max_radius=max_radius,
            color=color,
            life=duration,
            max_life=duration,
        ))

    def add_popup(
        self,
        position: tuple[float, float],
        text: str,
        color: tuple[int, int, int] = config.YELLOW,
        duration: float = 0.95,
    ) -> None:
        self.popups.append(FloatingPopup(
            pos=pygame.Vector2(position),
            text=text,
            color=color,
            life=duration,
            max_life=duration,
        ))

    def update(self, dt: float) -> None:
        alive_p: list[Particle] = []
        for p in self.particles:
            p.life -= dt
            if p.life > 0:
                p.pos += p.vel * dt
                p.vel *= 0.96
                alive_p.append(p)
        self.particles = alive_p

        alive_w: list[Shockwave] = []
        for w in self.shockwaves:
            w.life -= dt
            if w.life > 0:
                progress = 1.0 - (w.life / w.max_life)
                w.radius = 12.0 + (w.max_radius - 12.0) * progress
                alive_w.append(w)
        self.shockwaves = alive_w

        alive_pop: list[FloatingPopup] = []
        for pop in self.popups:
            pop.life -= dt
            if pop.life > 0:
                pop.pos.y -= 42.0 * dt
                alive_pop.append(pop)
        self.popups = alive_pop

    def draw(self, surface: pygame.Surface) -> None:
        for p in self.particles:
            t = p.life / p.max_life
            color = (int(p.color[0] * t), int(p.color[1] * t), int(p.color[2] * t))
            pygame.draw.circle(
                surface, color, (round(p.pos.x), round(p.pos.y)), max(1, round(p.radius * t))
            )

        for w in self.shockwaves:
            t = w.life / w.max_life
            r = int(w.radius)
            if r > 2:
                width = max(2, int(8 * t))
                ring_color = (int(w.color[0] * t), int(w.color[1] * t), int(w.color[2] * t))
                pygame.draw.circle(surface, ring_color, (int(w.center.x), int(w.center.y)), r, width)

        if self.popups:
            font_px = max(16, min(42, surface.get_width() // 34))
            popup_font = self._popup_fonts.get(font_px)
            if popup_font is None:
                try:
                    popup_font = pygame.font.SysFont(config.FONT_MAIN, font_px, bold=True)
                except (pygame.error, OSError):
                    popup_font = pygame.font.Font(None, font_px + 4)
                self._popup_fonts[font_px] = popup_font
            for pop in self.popups:
                t = pop.life / pop.max_life
                rendered = popup_font.render(pop.text, True, pop.color)
                rendered.set_alpha(max(40, int(255 * t)))
                rect = rendered.get_rect(center=(round(pop.pos.x), round(pop.pos.y)))
                surface.blit(rendered, rect)

    def __len__(self) -> int:
        return len(self.particles)
