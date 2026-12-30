"""Boulder: a 1x1 rock that rolls through the level, breaking terrain and hurting the player and
enemies, until it runs out of speed. Then it's an ordinary block that can be pushed but not broken.

Rolling: it keeps its sideways speed while it falls, and any floor it lands on just carries it.
Hitting terrain sideways turns it around, minus BOULDER_BOUNCE_LOSS of its speed, and BOULDER_FRICTION
slows it along the floor. Below BOULDER_DAMAGE_SPEED it bounces off terrain without breaking it. Boulders that meet swap speeds, like equally heavy balls: one at
rest is set rolling again, and the one that hit it stops. One that lands on another rolls along on top of it. The game resolves what it hits (see Game.roll_boulders).
It bounces off a cannon as it does off terrain. One fired from a cannon also breaks a ceiling tile, if
that's the first tile it touches.

Stopping: a solid block has to line up with the grid. So once it's down to BOULDER_CREEP_SPEED it
slows no further, but creeps on to the next column edge. There it becomes a
resting PushBlock, or drops straight down first if it's in the air.
"""

import math
import random

import pygame

from .enemies.base import PhysicsBody
from .push_block import PushBlock
from .settings import (
    BOULDER_BOUNCE_LOSS, BOULDER_CREEP_SPEED, BOULDER_DAMAGE_SPEED, BOULDER_FRICTION, BOULDER_SPEED_X, TILE,
)
from .tiles import BOULDER, EMPTY

ROCK = (128, 112, 98)
ROCK_DARK = (62, 52, 46)
ROCK_SHADE = (100, 86, 74)
ROCK_LIGHT = (164, 148, 130)
SPIN_FRAMES = 32  # pictures per full turn


class Boulder(PhysicsBody, PushBlock):
    TILE_ID = BOULDER
    HOLDS_LIQUID = False  # see OPEN_TILES in liquid.py

    def __init__(self, col: int, row: int, vel_x: float = BOULDER_SPEED_X):
        """`vel_x`: px/s it starts rolling at, negative for left. With 0 it starts as a resting
        block, and the caller must put its tile in the grid."""
        super().__init__(col, row)
        self.pos = pygame.Vector2(self.rect.topleft)
        self.vel = pygame.Vector2(vel_x, 0)
        self.on_ground = False
        self.rolling = vel_x != 0
        self.in_grid = not self.rolling
        self.bumped = False  # hit another boulder or a cannon this frame, hard enough to hear
        self.struck = None  # rect of the terrain it hit this frame, if it was faster than a creep
        self.impact_speed = 0.0  # px/s sideways it was going at when it hit that
        self.source = None  # the cannon that fired it, if one did
        self.fresh = False  # fired from a cannon, and hasn't touched a tile yet

    @classmethod
    def fired(cls, center: pygame.Vector2, velocity: pygame.Vector2, source) -> "Boulder":
        """One shot from a cannon (`source`): in the air, and not lined up with the grid."""
        boulder = cls(0, 0, velocity.x)
        boulder.rect.center = round(center.x), round(center.y)
        boulder.pos.update(boulder.rect.topleft)
        boulder.vel.update(velocity)
        boulder.col = boulder.rect.centerx // TILE
        boulder.source = source
        boulder.fresh = True
        return boulder

    @property
    def direction(self) -> int:
        return 1 if self.vel.x > 0 else -1

    @property
    def dangerous(self) -> bool:
        """Fast enough to hurt. A slower one only shoves (see Game.roll_boulders)."""
        return self.rolling and abs(self.vel.x) >= BOULDER_DAMAGE_SPEED

    def roll(self, dt: float, level, others=(), obstacles=()):
        """Move for one frame. `others` are all the boulders, which it can run into, and `obstacles` the
        rects of other things it bounces off (cannons). It passes out of one it starts inside.
        Sets `struck` and `bumped`, and turns into a resting block when it runs out of speed."""
        self.struck, self.bumped = None, False
        blockers = [b.rect for b in others if b is not self and not b.in_grid] + list(obstacles)
        direction, speed = self.direction, abs(self.vel.x)
        if self.on_ground:
            speed -= BOULDER_FRICTION * dt
        creeping = speed <= BOULDER_CREEP_SPEED
        speed = max(speed, BOULDER_CREEP_SPEED)
        self.vel.x = direction * speed
        self.impact_speed = speed

        was_on_ground, before_x, before_y = self.on_ground, *self.rect.topleft
        self.apply_physics(dt, level, blockers)
        edge = self._column_edge(before_x)
        # Judged by its height, not on_ground: that's already off if it ended up exactly over the hole
        if was_on_ground and self.rect.y == before_y and edge is not None:
            self._drop_into_hole(edge, direction, level, blockers)

        ahead = self.rect.move(direction, 0)
        if self.hit_wall and ahead.collidelist(self.terrain_hits) == -1:
            self.vel.x = direction * speed
            other = next((b for b in others if b is not self and not b.in_grid and ahead.colliderect(b.rect)
                          and not self.rect.colliderect(b.rect)), None)
            if other:
                self._bump(other, level)
            elif any(ahead.colliderect(r) and not self.rect.colliderect(r) for r in obstacles):
                if not creeping:
                    speed = max(speed * (1 - BOULDER_BOUNCE_LOSS), BOULDER_CREEP_SPEED)
                    self.bumped = True
                self.vel.x = -direction * speed
        elif self.hit_wall:
            resting = None  # a boulder at rest, if that's what it hit
            if not creeping:
                # Hit two at once, in mid-fall: the one it hit most squarely
                self.struck = max(self.terrain_hits, key=lambda r: r.clip(ahead).height)
                # `cell` too: while it's being pushed, it also fills the one it's heading for
                resting = next((b for b in others if b.in_grid and (
                    b.rect.colliderect(self.struck) or level.cell_rect(*b.cell) == self.struck)), None)
            if resting:
                self.struck = None
                self.vel.x = direction * speed
                self._bump(resting, level)
            else:
                if not creeping:
                    speed = max(speed * (1 - BOULDER_BOUNCE_LOSS), BOULDER_CREEP_SPEED)
                self.vel.x = -direction * speed
        if self.fresh:
            if not self.hit_wall:  # then the only terrain it can have bumped is overhead
                above = self.rect.move(0, -1)
                self.struck = max(self.terrain_hits, key=lambda r: r.clip(above).width, default=None)
            self.fresh = not (self.terrain_hits or level.solid_rects(self.rect.move(0, 1)))
        if abs(self.vel.x) <= BOULDER_CREEP_SPEED:
            if self.rect.x % TILE == 0:
                self._stop(self.rect.x)
            elif creeping and edge is not None:
                self._stop(edge)
        self.col = self.rect.centerx // TILE

    def _bump(self, other: "Boulder", level):
        """Hit another boulder: they swap velocities, each losing BOULDER_BOUNCE_LOSS. One at rest
        starts rolling with this one's speed, and this one is left with none, so it stops."""
        mine, theirs = self.vel.x, other.vel.x
        if (mine - theirs) * self.direction < 1:
            return  # only touching: it isn't catching up
        self.bumped = max(abs(mine), abs(theirs)) > BOULDER_CREEP_SPEED

        def after(vel_x):
            speed = max(abs(vel_x) * (1 - BOULDER_BOUNCE_LOSS), BOULDER_CREEP_SPEED)
            return math.copysign(speed, vel_x)

        if not other.rolling:
            other._start_rolling(level)
        other.vel.x = after(mine)
        self.vel.x = after(theirs) if theirs else self.direction * BOULDER_CREEP_SPEED

    def _start_rolling(self, level):
        """Leave the grid, also from halfway through a push. The caller sets the sideways speed."""
        self.on_ground = self.in_grid
        self.pos.update(self.rect.topleft)
        self.vel.update(0, 0 if self.in_grid else self.vel_y)
        if self.in_grid:
            col, row = self.cell
            level.set(col, row, EMPTY)
            if self.slide_dir:
                level.sliding = [r for r in level.sliding if r is not self.rect]
                self.slide_dir = 0
        self.in_grid = False
        self.rolling = True

    def _column_edge(self, before_x: int) -> int | None:
        """The x at which it was exactly in one column during this frame's move, if there was one."""
        x = self.rect.x
        if x > before_x:
            edge = x // TILE * TILE
            return edge if edge > before_x else None
        edge = -(-x // TILE) * TILE
        return edge if edge < before_x else None

    def _drop_into_hole(self, edge: int, direction: int, level, blockers):
        """Fall into a 1-wide hole it just rolled onto. It fits so exactly that at any real speed
        it would otherwise skip across, except now and then by luck."""
        inside = pygame.Rect(edge, self.rect.y + 1, TILE, TILE)
        beyond = edge // TILE + direction, self.rect.bottom // TILE
        if (level.is_solid(*beyond) and not level.solid_rects(inside)
                and inside.collidelist(blockers) == -1):  # a wider hole needs no help
            self.rect.topleft = inside.topleft
            self.pos.update(self.rect.topleft)
            self.on_ground = False

    def _stop(self, x: int):
        self.rect.x = x
        self.x, self.y, self.vel_y = float(x), float(self.rect.y), self.vel.y
        self.vel.update(0, 0)
        self.rolling = False  # PushBlock.update() takes over: it falls if it has to, then joins the grid

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        turn = self.rect.x / (TILE * math.pi)  # rolls without slipping, also while it's pushed
        frame = _art()[round(turn * SPIN_FRAMES) % SPIN_FRAMES]
        surface.blit(frame, (self.rect.x - int(offset.x), self.rect.y - int(offset.y)))


_ART: list | None = None


def _art() -> list[pygame.Surface]:
    """Pre-rendered pictures of one full turn clockwise. Built on first use."""
    global _ART
    if _ART is None:
        scale = 4  # drawn large, then shrunk, for smooth edges
        size = TILE * scale
        center = pygame.Vector2(size / 2, size / 2)
        rng = random.Random(11)
        rock = pygame.Surface((size, size), pygame.SRCALPHA)

        def lump(middle, radius, corners, rough):
            return [middle + pygame.Vector2(radius * rng.uniform(1 - rough, 1), 0).rotate(360 * i / corners)
                    for i in range(corners)]

        pygame.draw.polygon(rock, ROCK_DARK, lump(center, size / 2, 16, 0.05))
        pygame.draw.polygon(rock, ROCK, lump(center, size / 2 - 2 * scale, 16, 0.06))
        for angle, distance, radius, color in ((20, 7, 5, ROCK_SHADE), (140, 8, 4, ROCK_LIGHT),
                                               (215, 6, 5, ROCK_SHADE), (290, 9, 3.5, ROCK_LIGHT)):
            spot = center + pygame.Vector2(distance * scale, 0).rotate(angle)
            pygame.draw.polygon(rock, color, lump(spot, radius * scale, 7, 0.3))
        crack = [center + pygame.Vector2(x, y) * scale for x, y in ((-11, -5), (-5, -2), (-1, -6), (5, -3))]
        pygame.draw.lines(rock, ROCK_DARK, False, crack, scale + 2)

        _ART = []
        for i in range(SPIN_FRAMES):
            turned = pygame.transform.rotate(rock, -360 * i / SPIN_FRAMES)
            frame = pygame.Surface((size, size), pygame.SRCALPHA)
            frame.blit(turned, turned.get_rect(center=(size // 2, size // 2)))
            _ART.append(pygame.transform.smoothscale(frame, (TILE, TILE)))
    return _ART
