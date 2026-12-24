"""Escena principal de juego: niveles, mejoras, combos, Nova, Jefe Final y controles táctiles."""

from __future__ import annotations

import random

import pygame

from .. import config
from ..entities import (
    Enemy,
    EnemyBullet,
    OmegaBoss,
    ParticleSystem,
    Player,
    PowerUp,
)
from ..ui import (
    HUD,
    GameplayTouchOverlay,
    ScrollingBackground,
    UIButton,
    UILayout,
    draw_overlay,
    draw_text_fitted,
)
from .base import Scene

DEATH_DELAY = 1.4           # segundos entre la explosión del jugador y el Game Over
LEVEL_CLEAR_DELAY = 1.0     # segundos mostrando "¡Nivel completado!"
DAMAGE_FLASH_TIME = 0.25    # segundos del destello rojo/cian al recibir impacto
BOSS_INTRO_TIME = 2.6       # segundos mostrando alerta de Jefe Final


class GameplayScene(Scene):
    """Ejecuta un nivel definido en :data:`config.LEVELS`."""

    def __init__(
        self,
        game,
        level_index: int = 0,
        score: int = 0,
        rng: random.Random | None = None,
    ) -> None:
        super().__init__(game)
        self.level_index = level_index
        self.level = config.LEVELS[level_index]
        self.start_score = score
        self.score = score
        self.kills = 0
        self.rng = rng or random.Random()
        self.game.save_campaign_progress(level_index, score)

        self.bounds = game.screen_rect
        self._layout = UILayout(self.bounds)
        self.background = self._build_background(self.bounds.size)

        self.touch = GameplayTouchOverlay(self._layout)
        self.player = self._create_player()
        self.bullet_image = self._scaled_bullet_image()
        self.bullets: pygame.sprite.Group = pygame.sprite.Group()
        self.enemy_bullets: pygame.sprite.Group = pygame.sprite.Group()
        self.enemies: pygame.sprite.Group = pygame.sprite.Group()
        self.powerups: pygame.sprite.Group = pygame.sprite.Group()
        self.particles = ParticleSystem(self.rng)
        self.hud = HUD(self.assets)

        self.boss: OmegaBoss | None = self._create_boss() if self.level.has_boss else None
        self.boss_alert_timer = BOSS_INTRO_TIME if self.level.has_boss else 0.0

        self.combo_count = 0
        self.combo_timer = 0.0
        self.nova_charge = 0

        self.paused = False
        self.damage_flash = 0.0
        self.shield_flash = 0.0
        self.death_timer: float | None = None
        self.clear_timer: float | None = None

        self.pause_buttons: list[UIButton] = []
        self._rebuild_pause_buttons()
        self._spawn_enemies()

    # ------------------------------------------------------------------ #
    # Preparación y escalado responsivo
    # ------------------------------------------------------------------ #
    def _build_background(self, size: tuple[int, int]) -> ScrollingBackground:
        bg_surf = self.assets.background(self.level.background, size=size)
        return ScrollingBackground(bg_surf, self.level.background_speed)

    def _player_bottom_margin(self) -> int:
        if self.game.touch_controls_enabled:
            return self.touch.deck_rect.height + max(8, self._layout.h(0.015))
        if self.bounds.size == config.SCREEN_SIZE:
            return config.PLAYER_BOTTOM_MARGIN
        return max(10, self._layout.h(0.02))

    def _scaled_player_image(self) -> pygame.Surface:
        raw = self.assets.image(config.PLAYER_IMAGE)
        if self._layout.entity_scale == 1.0:
            return raw
        return self.assets.image(config.PLAYER_IMAGE, size=self._layout.scale_size(raw.get_size()))

    def _scaled_bullet_image(self) -> pygame.Surface:
        raw = self.assets.image(config.BULLET_IMAGE)
        if self._layout.entity_scale == 1.0:
            return raw
        return self.assets.image(config.BULLET_IMAGE, size=self._layout.scale_size(raw.get_size()))

    def _scaled_boss_image(self) -> pygame.Surface:
        target_w = max(120, self._layout.w(0.56 if self._layout.is_compact else 0.32))
        target_h = max(65, round(target_w * 130 / 240))
        return self.assets.image(config.BOSS_IMAGE, size=(target_w, target_h))

    def _create_player(self) -> Player:
        player = Player(
            self._scaled_player_image(),
            self.bounds,
            bottom_margin=self._player_bottom_margin(),
        )
        player.speed = config.PLAYER_SPEED * self._layout.horizontal_speed_scale
        return player

    def _create_boss(self) -> OmegaBoss:
        return OmegaBoss(
            self._scaled_boss_image(),
            self.bounds,
            max_hp=self.level.boss_hp,
            name=self.level.boss_name,
            compact=self._layout.is_compact,
            vertical_scale=self._layout.vertical_speed_scale,
        )

    def _spawn_enemies(self) -> None:
        for spec, count in self.level.waves:
            scaled_size = self._layout.scale_size(spec.size)
            image = self.assets.image(spec.image, size=scaled_size)
            for _ in range(count):
                self.enemies.add(Enemy(
                    image,
                    spec,
                    self.bounds,
                    self.rng,
                    vertical_scale=self._layout.vertical_speed_scale,
                    horizontal_scale=self._layout.horizontal_speed_scale,
                ))

    def _rebuild_pause_buttons(self) -> None:
        layout = self._layout
        btn_w = 0.72 if layout.is_compact else 0.40
        btn_h = 0.072 if layout.is_compact else 0.08
        mute_label = "Sonido: OFF" if self.assets.muted else "Sonido: ON"
        self.pause_buttons = [
            UIButton("resume", "CONTINUAR", layout.box(0.5, 0.44, btn_w, btn_h), accent=config.GREEN),
            UIButton("restart", "REINICIAR NIVEL", layout.box(0.5, 0.54, btn_w, btn_h), accent=config.CYAN),
            UIButton("mute", mute_label, layout.box(0.5, 0.64, btn_w, btn_h), accent=config.YELLOW),
            UIButton("menu", "VOLVER AL MENÚ", layout.box(0.5, 0.74, btn_w, btn_h), accent=config.RED),
        ]

    def on_enter(self) -> None:
        super().on_enter()
        self.touch.reset_pointers()

    def on_resize(self, rect: pygame.Rect) -> None:
        self.bounds = rect
        self._layout = UILayout(rect)
        self.background = self._build_background(rect.size)
        self.touch.rebuild(self._layout)
        self.touch.reset_pointers()
        self._rebuild_pause_buttons()

        self.bullet_image = self._scaled_bullet_image()
        self.player.set_bounds(
            rect,
            image=self._scaled_player_image(),
            bottom_margin=self._player_bottom_margin(),
            speed=config.PLAYER_SPEED * self._layout.horizontal_speed_scale,
        )
        for enemy in self.enemies:
            img = self.assets.image(enemy.spec.image, size=self._layout.scale_size(enemy.spec.size))
            enemy.set_bounds(
                rect,
                image=img,
                vertical_scale=self._layout.vertical_speed_scale,
                horizontal_scale=self._layout.horizontal_speed_scale,
            )
        for pu in self.powerups:
            pu.set_bounds(rect)
        if self.boss is not None:
            self.boss.set_bounds(
                rect,
                image=self._scaled_boss_image(),
                compact=self._layout.is_compact,
                vertical_scale=self._layout.vertical_speed_scale,
            )

    # ------------------------------------------------------------------ #
    # Propiedades
    # ------------------------------------------------------------------ #
    @property
    def difficulty(self) -> float:
        """Multiplicador de velocidad que crece a medida que avanza el nivel."""
        if self.boss is not None and self.boss.alive_boss:
            progress = 1.0 - (self.boss.hp / max(1, self.boss.max_hp))
        else:
            progress = min(1.0, self.kills / max(1, self.level.target_kills))
        return 1.0 + self.level.difficulty_ramp * progress

    @property
    def combo_multiplier(self) -> int:
        return min(5, 1 + self.combo_count // 4)

    @property
    def finished(self) -> bool:
        return self.death_timer is not None or self.clear_timer is not None

    # ------------------------------------------------------------------ #
    # Eventos
    # ------------------------------------------------------------------ #
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN:
            back_key = getattr(pygame, "K_AC_BACK", -1)
            if event.key in (pygame.K_ESCAPE, pygame.K_p, back_key) and not self.finished:
                self._toggle_pause()
                return
            if self.paused:
                if event.key == pygame.K_q:
                    self._go_to_menu()
                elif event.key == pygame.K_r:
                    self._restart_level()
                return
            if event.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_x, pygame.K_b) and not self.finished:
                self.activate_nova()
                return
        elif (
            event.type in (
                getattr(pygame, "WINDOWFOCUSLOST", -1),
                getattr(pygame, "APP_WILLENTERBACKGROUND", -1),
            )
            and not self.finished
        ):
            self.paused = True
            self.touch.reset_pointers()
            return

        if self.paused:
            action = self.handle_buttons_event(event, self.pause_buttons)
            if action == "resume":
                self._toggle_pause()
            elif action == "restart":
                self._restart_level()
            elif action == "mute":
                self.assets.toggle_mute()
                self._rebuild_pause_buttons()
            elif action == "menu":
                self._go_to_menu()
            return

        if not self.finished:
            self.touch.handle_event(event, show_controls=self.game.touch_controls_enabled)

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.touch.reset_pointers()
        self._rebuild_pause_buttons()

    def _restart_level(self) -> None:
        if self.kills > 0 or self.score > self.start_score:
            self.game.finish_run("restart", self.score, self.level.number)
        self.game.start_new_run(level_number=self.level.number)
        self.game.change_scene(GameplayScene(self.game, self.level_index, self.start_score))

    def _go_to_menu(self) -> None:
        if self.kills > 0 or self.score > self.start_score:
            self.game.finish_run("restart", self.score, self.level.number)
        from .menu import MenuScene
        self.game.change_scene(MenuScene(self.game))

    # ------------------------------------------------------------------ #
    # Lógica
    # ------------------------------------------------------------------ #
    def update(self, dt: float) -> None:
        if self.touch.consume_pause_trigger() and not self.finished:
            self._toggle_pause()
            return
        if self.touch.consume_mute_trigger():
            self.assets.toggle_mute()
            self._rebuild_pause_buttons()
        if self.touch.consume_touch_toggle():
            self.game.toggle_touch_controls()
        if self.touch.consume_nova_trigger() and not self.paused and not self.finished:
            self.activate_nova()

        if self.paused:
            return
        super().update(dt)
        self.game.update_run_progress(
            kills_delta=0,
            combo=self.combo_multiplier,
            level_number=self.level.number,
            dt=dt,
        )

        self.background.update(dt)
        self.particles.update(dt)
        self.damage_flash = max(0.0, self.damage_flash - dt)
        self.shield_flash = max(0.0, self.shield_flash - dt)
        if self.boss_alert_timer > 0:
            self.boss_alert_timer = max(0.0, self.boss_alert_timer - dt)

        if self.combo_timer > 0:
            self.combo_timer = max(0.0, self.combo_timer - dt)
            if self.combo_timer == 0.0:
                self.combo_count = 0

        if self._update_end_timers(dt):
            return

        self.player.update_timers(dt)
        self._handle_player_input(dt)
        self.bullets.update(dt)
        self.enemy_bullets.update(dt)
        self.powerups.update(dt)
        self.enemies.update(dt, self.difficulty)

        # Disparos de enemigos artilleros
        eb_speed = config.ENEMY_BULLET_SPEED * self._layout.vertical_speed_scale
        for enemy in self.enemies:
            shot_pos = enemy.pop_shot()
            if shot_pos is not None:
                self.enemy_bullets.add(
                    EnemyBullet(shot_pos, pygame.Vector2(0, eb_speed), self.bounds, color=config.ORANGE)
                )

        # Actualización del Jefe Final
        if self.boss is not None and self.boss.alive_boss:
            for bolt in self.boss.update(dt, self.player.rect.center):
                self.enemy_bullets.add(bolt)

        self._check_bullet_hits()
        self._check_powerup_pickups()
        self._check_player_collisions()

    def _update_end_timers(self, dt: float) -> bool:
        """Gestiona las transiciones al terminar el nivel. ``True`` si terminó."""
        if self.death_timer is not None:
            self.death_timer -= dt
            self.enemies.update(dt, self.difficulty)
            self.enemy_bullets.update(dt)
            if self.death_timer <= 0:
                from .game_over import GameOverScene
                self.game.change_scene(GameOverScene(
                    self.game, self.level_index, self.start_score, self.score))
            return True

        if self.clear_timer is not None:
            self.clear_timer -= dt
            self.bullets.update(dt)
            if self.clear_timer <= 0:
                self._go_to_next_level()
            return True
        return False

    def _handle_player_input(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        key_dir = 0.0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            key_dir -= 1.0
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            key_dir += 1.0

        touch_dir = self.touch.move_direction
        drag_x = self.touch.drag_target_x

        if key_dir:
            self.player.move(key_dir, dt)
        elif touch_dir:
            self.player.move(touch_dir, dt)
        elif drag_x is not None:
            self.player.move_towards_x(drag_x, dt)

        wants_fire = bool(keys[pygame.K_SPACE]) or self.touch.firing
        if wants_fire and self.player.can_shoot(self.time):
            self.player.register_shot(self.time)
            bullet_speed = config.BULLET_SPEED * self._layout.vertical_speed_scale
            for bolt in self.player.fire_bolts(self.bullet_image, bullet_speed=bullet_speed):
                self.bullets.add(bolt)
            self.assets.play("shoot")

    # ------------------------------------------------------------------ #
    # Combate, mejoras, Nova y Jefe
    # ------------------------------------------------------------------ #
    def _maybe_spawn_powerup(self, pos: tuple[int, int], *, force: bool = False) -> None:
        if not force and self.rng.random() > config.POWERUP_DROP_CHANCE:
            return
        weights = [
            ("spread", 30),
            ("rapid", 26),
            ("shield", 22),
            ("nova", 14),
            ("heal", 8 if self.player.lives < config.PLAYER_MAX_LIVES else 2),
        ]
        kinds, probs = zip(*weights, strict=True)
        kind = self.rng.choices(kinds, weights=probs, k=1)[0]
        self.powerups.add(PowerUp(
            kind,
            pos,
            self.bounds,
            entity_scale=self._layout.entity_scale,
            vertical_scale=self._layout.vertical_speed_scale,
            rng=self.rng,
        ))

    def _on_enemy_destroyed(self, enemy: Enemy) -> None:
        self.combo_count += 1
        self.combo_timer = config.COMBO_TIMEOUT
        mult = self.combo_multiplier
        gained = enemy.points * mult
        self.score += gained
        if not self.level.has_boss:
            self.kills += 1
        self.game.update_run_progress(
            kills_delta=1,
            combo=mult,
            level_number=self.level.number,
        )

        prev_nova = self.nova_charge
        self.nova_charge = min(100, self.nova_charge + config.NOVA_CHARGE_PER_KILL)
        if prev_nova < 100 <= self.nova_charge:
            self.particles.add_popup(self.player.rect.midtop, "¡NOVA LISTA!", config.MAGENTA)

        self.particles.explode(enemy.rect.center, enemy.spec.particle_color)
        if mult > 1 or enemy.max_hp > 1:
            label = f"+{gained} x{mult}" if mult > 1 else f"+{gained}"
            self.particles.add_popup(enemy.rect.center, label, config.YELLOW)
        self.assets.play("explosion")
        self._maybe_spawn_powerup(enemy.rect.center)
        enemy.respawn()

    def _damage_boss(self, amount: int) -> None:
        if self.boss is None or not self.boss.alive_boss:
            return
        defeated = self.boss.take_damage(amount)
        self.particles.explode(
            (self.boss.rect.centerx + self.rng.randint(-30, 30), self.boss.rect.bottom - 14),
            config.CYAN,
            count=8,
            speed=140,
        )
        if self.boss.pop_phase_powerup():
            self.particles.add_popup(
                self.boss.rect.center, f"¡FASE {self.boss.phase}!", config.ORANGE, duration=1.3
            )
            self._maybe_spawn_powerup(self.boss.rect.midbottom, force=True)

        if defeated:
            self.score += self.boss.points
            self.kills = self.level.target_kills
            self.game.update_run_progress(
                kills_delta=1,
                combo=self.combo_multiplier,
                level_number=self.level.number,
            )
            self.enemy_bullets.empty()
            self.particles.trigger_shockwave(
                self.boss.rect.center,
                max(self.bounds.width, self.bounds.height) * 0.6,
                config.YELLOW,
                duration=0.8,
            )
            for col in (config.YELLOW, config.ORANGE, config.MAGENTA, config.CYAN):
                offset = (self.rng.randint(-50, 50), self.rng.randint(-25, 25))
                pos = (self.boss.rect.centerx + offset[0], self.boss.rect.centery + offset[1])
                self.particles.explode(pos, col, count=36, speed=280)
            self.assets.play("player_explosion")
            self.clear_timer = LEVEL_CLEAR_DELAY
        else:
            self.assets.play("boss_hit")

    def activate_nova(self) -> bool:
        """Desata la Nova de Plasma si la carga llegó al 100%."""
        if self.nova_charge < 100 or self.finished:
            return False
        self.nova_charge = 0
        self.assets.play("nova")
        self.particles.trigger_shockwave(
            self.player.rect.center,
            max(self.bounds.width, self.bounds.height) * 0.9,
            config.MAGENTA,
        )
        self.enemy_bullets.empty()

        for enemy in list(self.enemies):
            if enemy.rect.bottom >= self.bounds.top:
                if enemy.damage(3):
                    self._on_enemy_destroyed(enemy)
                else:
                    self.particles.explode(enemy.rect.center, config.MAGENTA, count=10)

        if self.boss is not None and self.boss.alive_boss:
            self._damage_boss(config.NOVA_BOSS_DAMAGE)

        if self.kills >= self.level.target_kills and self.clear_timer is None:
            self.clear_timer = LEVEL_CLEAR_DELAY
        return True

    def _check_bullet_hits(self) -> None:
        hits = pygame.sprite.groupcollide(
            self.enemies, self.bullets, False, True, pygame.sprite.collide_mask
        )
        for enemy, hit_bullets in hits.items():
            destroyed = False
            for _ in hit_bullets:
                if enemy.damage(1):
                    destroyed = True
                    break
            if destroyed:
                self._on_enemy_destroyed(enemy)
            else:
                self.particles.explode(enemy.rect.center, config.WHITE, count=6, speed=110)
                self.assets.play("boss_hit")

        if self.boss is not None and self.boss.alive_boss:
            boss_hits = pygame.sprite.spritecollide(
                self.boss, self.bullets, True, pygame.sprite.collide_mask
            )
            if boss_hits:
                self._damage_boss(len(boss_hits))

        if self.kills >= self.level.target_kills and self.clear_timer is None:
            self.clear_timer = LEVEL_CLEAR_DELAY

    def _check_powerup_pickups(self) -> None:
        collected = pygame.sprite.spritecollide(self.player, self.powerups, True)
        for pu in collected:
            self.assets.play("powerup")
            if pu.kind == "nova":
                self.nova_charge = min(100, self.nova_charge + 50)
                label = "¡NOVA LISTA!" if self.nova_charge >= 100 else "+50% NOVA"
                color = config.MAGENTA
            else:
                prev_lives = self.player.lives
                label = self.player.apply_powerup(pu.kind)
                if pu.kind == "heal" and self.player.lives == prev_lives:
                    self.score += 15
                color = config.TEAL if pu.kind == "shield" else config.GREEN
            self.particles.add_popup(self.player.rect.midtop, label, color)

    def _apply_player_damage(self) -> None:
        if not self.player.take_hit(self.time):
            return
        if self.player.last_hit_absorbed:
            self.shield_flash = DAMAGE_FLASH_TIME
            self.particles.explode(self.player.rect.center, config.TEAL, count=18, speed=180)
            self.particles.add_popup(self.player.rect.midtop, "¡ESCUDO!", config.TEAL)
            self.assets.play("powerup")
        else:
            self.combo_count = 0
            self.combo_timer = 0.0
            self.damage_flash = DAMAGE_FLASH_TIME
            self.assets.play("player_hit")

    def _check_player_collisions(self) -> None:
        if self.clear_timer is not None:
            return  # El nivel ya se completó en este frame

        collided = pygame.sprite.spritecollide(
            self.player, self.enemies, False, pygame.sprite.collide_mask
        )
        for enemy in collided:
            self.particles.explode(enemy.rect.center, enemy.spec.particle_color, count=10)
            enemy.respawn()
            self._apply_player_damage()

        bullet_hits = pygame.sprite.spritecollide(
            self.player, self.enemy_bullets, True, pygame.sprite.collide_mask
        )
        for bolt in bullet_hits:
            self.particles.explode(bolt.rect.center, config.ORANGE, count=8, speed=120)
            self._apply_player_damage()

        if not self.player.alive_ship and self.death_timer is None:
            self.death_timer = DEATH_DELAY
            self.particles.explode(self.player.rect.center, config.YELLOW, count=60, speed=260)
            self.particles.explode(self.player.rect.center, config.RED, count=40, speed=180)
            self.assets.play("player_explosion")
            self.assets.play("game_over")

    def _go_to_next_level(self) -> None:
        next_index = self.level_index + 1
        if next_index < len(config.LEVELS):
            from .transitions import LevelCompleteScene
            self.game.change_scene(LevelCompleteScene(self.game, next_index, self.score))
        else:
            from .transitions import VictoryScene
            self.game.change_scene(VictoryScene(self.game, self.score))

    # ------------------------------------------------------------------ #
    # Dibujo
    # ------------------------------------------------------------------ #
    def draw(self, surface: pygame.Surface) -> None:
        layout = UILayout(surface.get_rect())
        self.background.draw(surface)

        self.powerups.draw(surface)
        self.enemies.draw(surface)
        for enemy in self.enemies:
            enemy.draw_health_bar(surface)

        if self.boss is not None and self.boss.alive_boss:
            self.boss.draw(surface, self.time)

        self.bullets.draw(surface)
        self.enemy_bullets.draw(surface)
        if self.player.alive_ship:
            self.player.draw(surface, self.time)
        self.particles.draw(surface)

        if self.damage_flash > 0:
            alpha = int(120 * self.damage_flash / DAMAGE_FLASH_TIME)
            draw_overlay(surface, (255, 0, 0, alpha))
        elif self.shield_flash > 0:
            alpha = int(95 * self.shield_flash / DAMAGE_FLASH_TIME)
            draw_overlay(surface, (60, 230, 210, alpha))

        self.hud.draw(
            surface,
            score=self.score,
            lives=self.player.lives,
            level=self.level,
            kills=min(self.kills, self.level.target_kills),
            highscore=self.game.highscore,
            damaged=self.damage_flash > 0,
            shield=self.player.shield,
            combo_multiplier=self.combo_multiplier,
            nova_charge=self.nova_charge,
            active_effects={
                "spread": self.player.spread_timer,
                "rapid": self.player.rapid_timer,
            },
            boss=self.boss,
            top_buttons_width=self.touch.top_buttons_width,
        )

        self.touch.draw(
            surface,
            self.assets,
            show_controls=self.game.touch_controls_enabled,
            muted=self.assets.muted,
            nova_charge=self.nova_charge,
            now_ms=self.time,
        )

        # Alerta dramática al entrar al nivel del Jefe Final
        if self.boss_alert_timer > 0 and not self.finished:
            if int(self.time / 220) % 2 == 0:
                draw_text_fitted(
                    surface, self.assets,
                    f"ALERTA: {self.level.boss_name} DETECTADO",
                    layout.font_size(28, min_px=15),
                    config.RED,
                    layout.pos(0.5, 0.45),
                    max_width=layout.w(0.90),
                    bold=True,
                )

        if self.clear_timer is not None:
            banner = "¡JEFE FINAL DERROTADO!" if self.level.has_boss else "¡NIVEL COMPLETADO!"
            draw_text_fitted(
                surface, self.assets, banner,
                layout.font_size(config.FONT_SIZE_TITLE, min_px=26),
                config.YELLOW if self.level.has_boss else config.GREEN,
                layout.pos(0.5, 0.46),
                max_width=layout.w(0.92),
                bold=True,
            )

        if self.paused:
            draw_overlay(surface)
            draw_text_fitted(
                surface, self.assets, "PAUSA",
                layout.font_size(config.FONT_SIZE_TITLE, min_px=30),
                config.WHITE,
                layout.pos(0.5, 0.28),
                max_width=layout.w(0.85),
                bold=True,
            )
            for btn in self.pause_buttons:
                btn.draw(surface, self.assets, layout, base_font_size=20)
            draw_text_fitted(
                surface, self.assets, "[P / ESC] Continuar  ·  [R] Reiniciar  ·  [Q] Menú",
                layout.font_size(15, min_px=11),
                config.GREY,
                layout.pos(0.5, 0.85),
                max_width=layout.w(0.90),
            )
