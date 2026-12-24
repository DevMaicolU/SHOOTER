"""HUD responsivo en porcentaje: puntuación, combo, vidas, escudo, mejoras y progreso/jefe."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from .. import config
from ..assets import AssetManager
from .layout import UILayout
from .widgets import draw_panel, draw_text, draw_text_fitted

if TYPE_CHECKING:
    from ..entities.boss import OmegaBoss


class HUD:
    def __init__(self, assets: AssetManager) -> None:
        self.assets = assets

    def draw(
        self,
        surface: pygame.Surface,
        *,
        score: int,
        lives: int,
        level: config.LevelConfig,
        kills: int,
        highscore: int,
        damaged: bool = False,
        shield: int = 0,
        combo_multiplier: int = 1,
        nova_charge: int = 0,
        active_effects: dict[str, float] | None = None,
        boss: OmegaBoss | None = None,
        top_buttons_width: int = 0,
    ) -> None:
        layout = UILayout(surface.get_rect())
        if layout.is_compact:
            self._draw_compact(
                surface, layout,
                score=score, lives=lives, level=level, kills=kills, highscore=highscore,
                damaged=damaged, shield=shield, combo_multiplier=combo_multiplier,
                nova_charge=nova_charge, active_effects=active_effects or {},
                boss=boss, top_buttons_width=top_buttons_width,
            )
        else:
            self._draw_wide(
                surface, layout,
                score=score, lives=lives, level=level, kills=kills, highscore=highscore,
                damaged=damaged, shield=shield, combo_multiplier=combo_multiplier,
                nova_charge=nova_charge, active_effects=active_effects or {},
                boss=boss, top_buttons_width=top_buttons_width,
            )

    # ------------------------------------------------------------------ #
    # Diseño compacto (teléfono vertical / pantallas estrechas)
    # ------------------------------------------------------------------ #
    def _draw_compact(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        *,
        score: int,
        lives: int,
        level: config.LevelConfig,
        kills: int,
        highscore: int,
        damaged: bool,
        shield: int,
        combo_multiplier: int,
        nova_charge: int,
        active_effects: dict[str, float],
        boss: OmegaBoss | None,
        top_buttons_width: int,
    ) -> None:
        left_x = layout.x(0.03)
        row1_y = layout.y(0.016)
        right_limit = layout.width - top_buttons_width - layout.w(0.02)

        # Fila 1 izquierda: Puntuación + Combo + Récord
        score_text = f"Pts: {score}"
        if combo_multiplier > 1:
            score_text += f"  x{combo_multiplier}"
        score_rect = draw_text_fitted(
            surface, self.assets, score_text,
            layout.font_size(22, min_px=13),
            config.CYAN if combo_multiplier > 1 else config.WHITE,
            (left_x, row1_y),
            max_width=max(80, int(layout.width * 0.44)),
            anchor="topleft", bold=True,
        )
        draw_text_fitted(
            surface, self.assets, f"Récord: {max(score, highscore)}",
            layout.font_size(14, min_px=11),
            config.YELLOW,
            (left_x, score_rect.bottom + 1),
            max_width=max(70, int(layout.width * 0.40)),
            anchor="topleft",
        )

        # Fila 1 centro-derecha (a la izquierda de botones táctiles superiores): Vidas y Escudo
        icon_w = max(18, round(24 * layout.ui_scale))
        icon_h = max(14, round(18 * layout.ui_scale))
        life_icon = self.assets.image(config.PLAYER_IMAGE, size=(icon_w, icon_h))
        life_badge = f"x{lives}"
        font_life = self.assets.font(layout.font_size(17, min_px=12), bold=True)
        badge_w = font_life.size(life_badge)[0]
        badge_x = max(score_rect.right + 8, right_limit - badge_w)
        draw_text(surface, font_life, life_badge, config.RED if damaged else config.WHITE,
                  (badge_x, row1_y + 2), anchor="topleft")
        surface.blit(life_icon, (badge_x - icon_w - 4, row1_y + 2))

        if shield > 0:
            draw_text(
                surface,
                self.assets.font(layout.font_size(13, min_px=10), bold=True),
                f"ESC x{shield}",
                config.TEAL,
                (right_limit, score_rect.bottom + 1),
                anchor="topright",
            )
        elif damaged:
            draw_text(
                surface,
                self.assets.font(layout.font_size(13, min_px=10), bold=True),
                "¡Daño!",
                config.RED,
                (right_limit, score_rect.bottom + 1),
                anchor="topright",
            )

        # Fila 2: Barra de progreso o salud del Jefe (86% del ancho)
        bar_y = max(score_rect.bottom + layout.h(0.026), layout.y(0.082))
        bar_h = max(11, layout.h(0.017))
        bar = pygame.Rect(0, 0, layout.w(0.86), bar_h)
        bar.midtop = (layout.x(0.5), bar_y)
        self._draw_progress_or_boss_bar(surface, layout, bar, level, kills, boss)

        # Fila 3: Píldoras de mejoras activas / Nova lista
        self._draw_effect_pills(
            surface, layout,
            center_x=layout.x(0.5),
            top_y=bar.bottom + layout.font_size(18, min_px=14),
            active_effects=active_effects,
            nova_charge=nova_charge,
            show_nova_pill=False,  # en móvil ya se ve en el botón táctil NOVA
        )

    # ------------------------------------------------------------------ #
    # Diseño amplio (PC / pantallas horizontales)
    # ------------------------------------------------------------------ #
    def _draw_wide(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        *,
        score: int,
        lives: int,
        level: config.LevelConfig,
        kills: int,
        highscore: int,
        damaged: bool,
        shield: int,
        combo_multiplier: int,
        nova_charge: int,
        active_effects: dict[str, float],
        boss: OmegaBoss | None,
        top_buttons_width: int,
    ) -> None:
        left_x = layout.x(0.025)
        top_y = layout.y(0.02)

        # Izquierda: Puntos, Combo, Récord
        score_text = f"Puntos: {score}"
        if combo_multiplier > 1:
            score_text += f"  x{combo_multiplier}"
        font_score = self.assets.font(layout.font_size(config.FONT_SIZE_MEDIUM, min_px=16), bold=True)
        font_small = self.assets.font(layout.font_size(config.FONT_SIZE_SMALL, min_px=12))

        score_rect = draw_text(
            surface, font_score, score_text,
            config.CYAN if combo_multiplier > 1 else config.WHITE,
            (left_x, top_y),
        )
        draw_text(
            surface, font_small, f"Récord: {max(score, highscore)}",
            config.YELLOW, (left_x, score_rect.bottom + 2),
        )

        # Centro: Barra de progreso o Jefe (34% del ancho)
        bar_w = layout.w(0.34)
        bar_h = max(12, layout.h(0.023))
        bar = pygame.Rect(0, 0, bar_w, bar_h)
        bar.midtop = (layout.x(0.5), layout.y(0.032))
        self._draw_progress_or_boss_bar(surface, layout, bar, level, kills, boss)

        # Píldoras debajo de la barra central
        self._draw_effect_pills(
            surface, layout,
            center_x=layout.x(0.5),
            top_y=bar.bottom + layout.font_size(22, min_px=16),
            active_effects=active_effects,
            nova_charge=nova_charge,
            show_nova_pill=True,
        )

        # Derecha (a la izquierda de botones superiores): iconos de vidas y escudo
        right_edge = layout.width - top_buttons_width - layout.w(0.015)
        icon_w = max(20, round(28 * layout.ui_scale))
        icon_h = max(15, round(21 * layout.ui_scale))
        life_icon = self.assets.image(config.PLAYER_IMAGE, size=(icon_w, icon_h))
        step = icon_w + 5

        max_icons = max(1, (right_edge - bar.right - 16) // step)
        if lives <= max_icons:
            for i in range(lives):
                surface.blit(life_icon, (right_edge - (i + 1) * step, top_y + 2))
        else:
            badge = f"x{lives}"
            b_rect = draw_text(surface, font_score, badge, config.WHITE,
                               (right_edge, top_y), anchor="topright")
            surface.blit(life_icon, (b_rect.left - icon_w - 6, top_y + 4))

        status_y = top_y + icon_h + 8
        if damaged:
            draw_text(surface, font_small, "¡Daño!", config.RED, (right_edge, status_y), anchor="topright")
        elif shield > 0:
            draw_text(surface, font_small, f"Escudo: {shield}", config.TEAL,
                      (right_edge, status_y), anchor="topright")

    # ------------------------------------------------------------------ #
    # Helpers comunes
    # ------------------------------------------------------------------ #
    def _draw_progress_or_boss_bar(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        bar: pygame.Rect,
        level: config.LevelConfig,
        kills: int,
        boss: OmegaBoss | None,
    ) -> None:
        radius = max(4, bar.height // 2)
        if boss is not None and boss.alive_boss:
            progress = max(0.0, min(1.0, boss.hp / max(1, boss.max_hp)))
            fill_color = (
                config.RED if boss.phase == 3 else (config.ORANGE if boss.phase == 2 else config.MAGENTA)
            )
            label = f"{boss.name}  ·  Fase {boss.phase}  ({boss.hp}/{boss.max_hp})"
            label_color = config.YELLOW if boss.phase == 3 else config.WHITE
        else:
            progress = min(1.0, kills / max(1, level.target_kills))
            fill_color = config.GREEN
            label = f"Nivel {level.number}: {level.name}  ·  {kills}/{level.target_kills}"
            label_color = config.WHITE

        pygame.draw.rect(surface, (28, 28, 52), bar, border_radius=radius)
        fill = bar.copy()
        fill.width = int(bar.width * progress)
        if fill.width > 0:
            pygame.draw.rect(surface, fill_color, fill, border_radius=radius)
        pygame.draw.rect(surface, config.WHITE, bar, width=2, border_radius=radius)

        draw_text_fitted(
            surface, self.assets, label,
            layout.font_size(17, min_px=11),
            label_color,
            (bar.centerx, bar.bottom + 3),
            max_width=min(layout.w(0.92), max(bar.width + 60, layout.w(0.46))),
            anchor="midtop",
            bold=boss is not None,
        )

    def _draw_effect_pills(
        self,
        surface: pygame.Surface,
        layout: UILayout,
        *,
        center_x: int,
        top_y: int,
        active_effects: dict[str, float],
        nova_charge: int,
        show_nova_pill: bool,
    ) -> None:
        pills: list[tuple[str, tuple[int, int, int]]] = []
        if active_effects.get("spread", 0.0) > 0:
            pills.append((f"TRIPLE {active_effects['spread']:.0f}s", config.CYAN))
        if active_effects.get("rapid", 0.0) > 0:
            pills.append((f"RÁPIDO {active_effects['rapid']:.0f}s", config.YELLOW))
        if show_nova_pill:
            if nova_charge >= 100:
                pills.append(("NOVA LISTA [SHIFT]", config.MAGENTA))
            elif nova_charge > 0:
                pills.append((f"NOVA {nova_charge}%", config.PURPLE))

        if not pills:
            return

        font = self.assets.font(layout.font_size(13, min_px=10), bold=True)
        pad_x = 8
        pill_h = font.get_height() + 6
        gap = 6
        widths = [font.size(text)[0] + pad_x * 2 for text, _ in pills]
        total_w = sum(widths) + gap * (len(pills) - 1)
        x = center_x - total_w // 2
        for (text, color), pw in zip(pills, widths, strict=True):
            rect = pygame.Rect(x, top_y, pw, pill_h)
            draw_panel(surface, rect, fill=(14, 18, 42, 185), border=color, radius=7)
            draw_text(surface, font, text, color, rect.center, anchor="center", shadow=False)
            x += pw + gap
