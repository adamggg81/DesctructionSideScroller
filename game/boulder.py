"""Boulder: a 1x1 rock that rolls through the level, breaking terrain and hurting the player and
enemies, until it runs out of speed. Then it's an ordinary block that can be pushed but not broken.

Rolling: it keeps its sideways speed while it falls, and any floor it lands on just carries it.
Hitting terrain sideways turns it around, minus BOULDER_BOUNCE_LOSS of its speed, and BOULDER_FRICTION
slows it along the floor. The game resolves what it hits (see Game.roll_boulders).

Stopping: a solid block has to line up with the grid. So once it's down to BOULDER_CREEP_SPEED it
slows no further, but creeps on, harmless by now, to the next column edge. There it becomes a
resting PushBlock, or drops straight down first if it's in the air.
"""

import math
import random

import pygame

from .enemies.base import PhysicsBody
from .push_block import PushBlock
from .settings import BOULDER_BOUNCE_LOSS, BOULDER_CREEP_SPEED, BOULDER_FRICTION, BOULDER_SPEED_X, TILE
from .tiles import BOULDER

ROCK = (128, 112, 98)
ROCK_DARK = (62, 52, 46)
ROCK_SHADE = (100, 86, 74)
ROCK_LIGHT = (164, 148, 130)
SPIN_FRAMES = 32  # pictures per full turn


class Boulder(PhysicsBody, PushBlock):
    TILE_ID = BOULDER

    def __init__(self, col: int, row: int, vel_x: float = BOULDER_SPEED_X):
        """`vel_x`: px/s it starts rolling at, negative for left. With 0 it starts as a resting
        block, and the caller must put its tile in the grid."""
        super().__init__(col, row)
        self.pos = pygame.Vector2(self.rect.topleft)
        self.vel = pygame.Vector2(vel_x, 0)
        self.on_ground = False
        self.rolling = vel_x != 0
        self.in_grid = not self.rolling
        self.struck = None  # rect of the terrain it hit this frame, if it hit hard enough to do damage

    @property
    def direction(self) -> int:
        return 1 if self.vel.x > 0 else -1

    @property
    def dangerous(self) -> bool:
        return self.rolling and abs(self.vel.x) > BOULDER_CREEP_SPEED

    def roll(self, dt: float, level):
        """Move for one frame. Sets `struck`, and turns into a resting block when it runs out of speed."""
        self.struck = None
        direction, speed = self.direction, abs(self.vel.x)
        if self.on_ground:
            speed -= BOULDER_FRICTION * dt
        creeping = speed <= BOULDER_CREEP_SPEED
        speed = max(speed, BOULDER_CREEP_SPEED)
        self.vel.x = direction * speed

        was_on_ground, before_x, before_y = self.on_ground, *self.rect.topleft
        self.apply_physics(dt, level)
        edge = self._column_edge(before_x)
        # Judged by its height, not on_ground: that's already off if it ended up exactly over the hole
        if was_on_ground and self.rect.y == before_y and edge is not None:
            self._drop_into_hole(edge, direction, level)

        if self.hit_wall:
            if not creeping:
                # Hit two at once, in mid-fall: the one it hit most squarely
                self.struck = max(self.terrain_hits, key=lambda r: r.clip(self.rect.move(direction, 0)).height)
                speed = max(speed * (1 - BOULDER_BOUNCE_LOSS), BOULDER_CREEP_SPEED)
            self.vel.x = -direction * speed
        if abs(self.vel.x) <= BOULDER_CREEP_SPEED:
            if self.rect.x % TILE == 0:
                self._stop(self.rect.x)
            elif creeping and edge is not None:
                self._stop(edge)
        self.col = self.rect.centerx // TILE

    def _column_edge(self, before_x: int) -> int | None:
        """The x at which it was exactly in one column during this frame's move, if there was one."""
        x = self.rect.x
        if x > before_x:
            edge = x // TILE * TILE
            return edge if edge > before_x else None
        edge = -(-x // TILE) * TILE
        return edge if edge < before_x else None

    def _drop_into_hole(self, edge: int, direction: int, level):
        """Fall into a 1-wide hole it just rolled onto. It fits so exactly that at any real speed
        it would otherwise skip across, except now and then by luck."""
        inside = pygame.Rect(edge, self.rect.y + 1, TILE, TILE)
        beyond = edge // TILE + direction, self.rect.bottom // TILE
        if level.is_solid(*beyond) and not level.solid_rects(inside):  # a wider hole needs no help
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
