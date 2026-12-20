"""The player: running, jumping, grid collision and strike targeting."""

import pygame

from .settings import (
    AIR_ACCEL, ALIGN_ASSIST, COYOTE_TIME, FRICTION, GRAVITY, GROUND_ACCEL,
    JUMP_BUFFER, JUMP_CUT, JUMP_SPEED, MAX_FALL_SPEED, PLAYER_COLOR,
    PLAYER_H_TILES, PLAYER_W_TILES, RUN_SPEED, STRIKE_SHOW_TIME, TILE,
)

DIRECTIONS = {
    "left": pygame.Vector2(-1, 0),
    "right": pygame.Vector2(1, 0),
    "up": pygame.Vector2(0, -1),
    "down": pygame.Vector2(0, 1),
}


def approach(value: float, target: float, step: float) -> float:
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


class Player:
    WIDTH = TILE * PLAYER_W_TILES
    HEIGHT = TILE * PLAYER_H_TILES

    def __init__(self, spawn: pygame.Vector2):
        self.rect = pygame.Rect(0, 0, self.WIDTH, self.HEIGHT)
        self.respawn(spawn)

    def respawn(self, spawn: pygame.Vector2):
        self.pos = pygame.Vector2(spawn)
        self.vel = pygame.Vector2()
        self.rect.topleft = (round(self.pos.x), round(self.pos.y))
        self.on_ground = False
        self.facing = 1
        self.coyote = 0.0
        self.jump_buffer = 0.0
        self.move = 0
        self.strike_dir = "right"
        self.strike_timer = 0.0

    # ------------------------------------------------------------------ input
    def press_jump(self):
        self.jump_buffer = JUMP_BUFFER

    def release_jump(self):
        if self.vel.y < 0:
            self.vel.y *= JUMP_CUT

    # ----------------------------------------------------------------- update
    def update(self, dt: float, move: int, level):
        self.move = move
        if move:
            self.facing = move
            accel = GROUND_ACCEL if self.on_ground else AIR_ACCEL
            self.vel.x = approach(self.vel.x, move * RUN_SPEED, accel * dt)
        elif self.on_ground:
            self.vel.x = approach(self.vel.x, 0, FRICTION * dt)

        self.coyote = COYOTE_TIME if self.on_ground else max(0.0, self.coyote - dt)
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        if self.jump_buffer > 0 and self.coyote > 0:
            self.vel.y = -JUMP_SPEED
            self.jump_buffer = self.coyote = 0.0

        self.vel.y = min(self.vel.y + GRAVITY * dt, MAX_FALL_SPEED)

        self._move_x(self.vel.x * dt, level)
        self._move_y(self.vel.y * dt, level)
        self.on_ground = bool(level.solid_rects(self.rect.move(0, 1)))
        self.strike_timer = max(0.0, self.strike_timer - dt)

    def _move_x(self, dx: float, level):
        self.pos.x += dx
        self.rect.x = round(self.pos.x)
        hits = level.solid_rects(self.rect)
        if not hits:
            return
        # Slightly off the grid? Slide vertically into a gap (tunnels, ledges).
        nudged = self._try_nudge(level, vertical=True)
        if nudged:
            return
        if dx > 0:
            self.rect.right = min(h.left for h in hits)
        elif dx < 0:
            self.rect.left = max(h.right for h in hits)
        self.pos.x = self.rect.x
        self.vel.x = 0

    def _move_y(self, dy: float, level):
        self.pos.y += dy
        self.rect.y = round(self.pos.y)
        hits = level.solid_rects(self.rect)
        if not hits:
            return
        # Going up into a shaft, or standing still over a 1-wide hole: slide into it.
        if dy < 0 or not self.move:
            if self._try_nudge(level, vertical=False):
                return
        if dy > 0:
            self.rect.bottom = min(h.top for h in hits)
        elif dy < 0:
            self.rect.top = max(h.bottom for h in hits)
        self.pos.y = self.rect.y
        self.vel.y = 0

    def _try_nudge(self, level, vertical: bool) -> bool:
        """Shift up to ALIGN_ASSIST px on the other axis to find a free spot."""
        for d in range(1, ALIGN_ASSIST + 1):
            for step in (-d, d):
                test = self.rect.move(0, step) if vertical else self.rect.move(step, 0)
                if not level.solid_rects(test):
                    self.rect = test
                    if vertical:
                        self.pos.y = test.y
                    else:
                        self.pos.x = test.x
                    return True
        return False

    # ----------------------------------------------------------------- strike
    def start_strike(self, direction: str):
        self.strike_dir = direction
        self.strike_timer = STRIKE_SHOW_TIME

    def strike_targets(self, direction: str) -> list[tuple[int, int]]:
        """Grid cells a strike checks, in priority order. The first solid one is hit."""
        r = self.rect
        if direction == "up":
            return [(r.centerx // TILE, r.top // TILE - 1)]
        if direction == "down":
            return [(r.centerx // TILE, (r.bottom - 1) // TILE + 1)]
        col = (r.right - 1) // TILE + 1 if direction == "right" else r.left // TILE - 1
        # Lowest row first, so two strikes clear a 2-high walkway
        return [(col, row) for row in range((r.bottom - 1) // TILE, r.top // TILE - 1, -1)]

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        body = r.inflate(-4, -2)
        pygame.draw.rect(surface, PLAYER_COLOR, body, border_radius=7)
        pygame.draw.rect(surface, (30, 90, 130), body, 2, border_radius=7)
        visor_x = r.centerx - 7 + self.facing * 4
        pygame.draw.rect(surface, (20, 30, 50), (visor_x, r.y + 10, 14, 8), border_radius=3)

        if self.strike_timer > 0:
            d = DIRECTIONS[self.strike_dir]
            start = pygame.Vector2(r.center) + d * 8
            end = start + d * (TILE * 0.9)
            pygame.draw.line(surface, (220, 225, 235), start, end, 5)
            pygame.draw.line(surface, (120, 80, 40), start - d * 6, start, 7)
