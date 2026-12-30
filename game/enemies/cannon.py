"""Cannon: a 2x2 gun that never moves, and fires boulders toward the player at a random angle.

The barrel swings to the next shot's angle right after firing, and the fuse burns for the last
moment before the shot, so you can see where it's going to go. The game makes the boulder
(see Game.fire_boulder). It starts inside the cannon's own 2x2 tiles, which are always open, so
one with its muzzle against a wall can't fire into the rock.
"""

import math
import random

import pygame

from ..settings import (
    CANNON_ANGLES, CANNON_BOULDER_MAX_SPEED_UP, CANNON_BOULDER_SPEED_X, CANNON_FIRE_INTERVAL, CANNON_FUSE_TIME,
    CANNON_HEALTH, CANNON_RANGE, CANNON_RECOIL_TIME, CANNON_TURN_SPEED, CANNON_VARIED_SHOTS, TILE,
)
from .base import Enemy, approach

IRON = (74, 80, 94)
IRON_DARK = (30, 32, 40)
IRON_LIGHT = (122, 130, 148)
BORE = (14, 14, 18)
WOOD = (126, 82, 46)
WOOD_DARK = (64, 40, 24)
CRACK = (240, 150, 60)
FUSE_COLORS = ((255, 240, 160), (255, 190, 70), (255, 255, 255))
SIZE = 2 * TILE
MUZZLE = 30        # px from the middle of the cannon to the end of the barrel
SHOT_START = 14    # px from the middle to where the boulder starts: it's still all inside the 2x2 tiles
ANGLE_STEP = 3     # degrees between the pre-drawn barrel pictures
RECOIL_KICK = 7    # px the barrel jerks back


class Cannon(Enemy):
    WIDTH_TILES = 2
    HEIGHT_TILES = 2
    MAX_HEALTH = CANNON_HEALTH
    HIT_BY_ARROWS = False
    HIT_BY_PICKAXES = False
    STOPS_ARROWS = True
    HIT_BY_BOULDERS = False
    COLOR = IRON

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.shots_fired = 0
        self.angle = self.pick_angle()  # the next shot's, in degrees above horizontal
        self.barrel = float(self.aim)  # where the barrel points: 0 is right, 90 up, 180 left
        # s until the next shot. Random at first, so several cannons don't fire in step
        self.timer = CANNON_FUSE_TIME + random.uniform(0.2, 0.6) * CANNON_FIRE_INTERVAL
        self.recoil = 0.0  # > 0 just after a shot, while the barrel stays put

    @property
    def aim(self) -> float:
        return self.angle if self.facing > 0 else 180 - self.angle

    @property
    def fuse_lit(self) -> bool:
        return self.timer < CANNON_FUSE_TIME

    def think(self, dt, level, player):
        dx = player.rect.centerx - self.rect.centerx
        if dx:
            self.facing = 1 if dx > 0 else -1
        self.recoil = max(0.0, self.recoil - dt)
        if self.recoil <= 0:
            self.barrel = approach(self.barrel, self.aim, CANNON_TURN_SPEED * dt)
        self.timer = max(0.0, self.timer - dt)
        if player.dead or self.center.distance_to(player.rect.center) > CANNON_RANGE * TILE:
            self.timer = max(self.timer, CANNON_FUSE_TIME)  # loaded, but it waits to light the fuse
        elif self.timer <= 0 and self.barrel == self.aim:
            self.fire()

    def fire(self):
        out = pygame.Vector2(1, 0).rotate(-self.barrel)
        # Always the same speed sideways; the angle sets how fast it goes up
        up = min(CANNON_BOULDER_SPEED_X * math.tan(math.radians(self.angle)), CANNON_BOULDER_MAX_SPEED_UP)
        velocity = pygame.Vector2(self.facing * CANNON_BOULDER_SPEED_X, -up)
        self.shots.append((self.center + out * SHOT_START, velocity))
        self.noise = "cannon"
        self.recoil = CANNON_RECOIL_TIME
        self.timer = CANNON_FIRE_INTERVAL
        self.shots_fired += 1
        self.angle = self.pick_angle()

    def pick_angle(self) -> float:
        if self.shots_fired < CANNON_VARIED_SHOTS:
            return random.choice(CANNON_ANGLES)
        return random.choice((min(CANNON_ANGLES), max(CANNON_ANGLES)))

    def move(self, dt, level, blockers):
        """Nothing shifts it: no knockback, no current. It only drops if the floor under it goes."""
        self.vel.update(0, max(0.0, self.vel.y))
        self.apply_physics(dt, level, blockers)

    # ---------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        x, y = self.rect.x - int(offset.x), self.rect.y - int(offset.y)
        out = pygame.Vector2(1, 0).rotate(-self.barrel)
        kick = -out * RECOIL_KICK * self.recoil / CANNON_RECOIL_TIME
        damaged = self.health < self.MAX_HEALTH
        image = pygame.Surface((SIZE, SIZE), pygame.SRCALPHA)
        image.blit(_barrel(round(self.barrel / ANGLE_STEP) * ANGLE_STEP, damaged), (round(kick.x), round(kick.y)))
        image.blit(_carriage(), (0, 0))
        if self.hurt_timer > 0:
            image = pygame.mask.from_surface(image).to_surface(setcolor=(255, 255, 255), unsetcolor=(0, 0, 0, 0))
        surface.blit(image, (x, y))
        if self.fuse_lit and self.timer > 0 and self.recoil <= 0:
            burning = self.timer / CANNON_FUSE_TIME  # the spark creeps down to the barrel
            up = out.rotate(-90 if out.x >= 0 else 90)
            spark = pygame.Vector2(x + TILE, y + TILE) - out * 12 + up * (13 + 9 * burning)
            pygame.draw.line(surface, WOOD_DARK, spark, spark - up * 9 * burning, 2)
            pygame.draw.circle(surface, random.choice(FUSE_COLORS), spark, random.randint(2, 5))


_BARRELS: dict[tuple[int, bool], pygame.Surface] = {}
_CARRIAGE: pygame.Surface | None = None
_SCALE = 4  # drawn large, then shrunk, for smooth edges


def _barrel(angle: int, damaged: bool) -> pygame.Surface:
    """The barrel pointing at `angle`, turned about the middle of the 2x2 tiles. Drawn on first use."""
    key = angle, damaged
    if key not in _BARRELS:
        big = pygame.Surface((SIZE * _SCALE, SIZE * _SCALE), pygame.SRCALPHA)
        middle = pygame.Vector2(TILE, TILE)
        flip = -1 if angle > 90 else 1  # keeps the light on its upper side

        def at(along, across):
            """A point on the barrel: px toward the muzzle, and px toward its lower side."""
            return (middle + pygame.Vector2(along, across * flip).rotate(-angle)) * _SCALE

        def shape(color, *points):
            pygame.draw.polygon(big, color, [at(*p) for p in points])

        pygame.draw.circle(big, IRON_DARK, at(-21, 0), 5 * _SCALE)
        pygame.draw.circle(big, IRON_DARK, at(-8, 0), 15 * _SCALE)
        shape(IRON_DARK, (-8, -15), (24, -12), (24, 12), (-8, 15))
        pygame.draw.circle(big, IRON, at(-8, 0), 13 * _SCALE)
        shape(IRON, (-8, -13), (24, -10), (24, 10), (-8, 13))
        shape(IRON_LIGHT, (-10, -10), (22, -8), (22, -5), (-10, -6))
        shape(IRON_DARK, (4, -14), (8, -14), (8, 14), (4, 14))
        shape(IRON_DARK, (21, -16), (MUZZLE, -16), (MUZZLE, 16), (21, 16))
        shape(IRON, (23, -14), (28, -14), (28, 14), (23, 14))
        shape(BORE, (28, -12), (MUZZLE, -12), (MUZZLE, 12), (28, 12))
        if damaged:
            crack = [at(*p) for p in ((-4, -13), (-1, -6), (-6, -1), (1, 4), (-2, 10))]
            pygame.draw.lines(big, BORE, False, crack, 4 * _SCALE)
            pygame.draw.lines(big, CRACK, False, crack, _SCALE + 2)
        _BARRELS[key] = pygame.transform.smoothscale(big, (SIZE, SIZE))
    return _BARRELS[key]


def _carriage() -> pygame.Surface:
    """The wooden mount and wheels, in front of the barrel."""
    global _CARRIAGE
    if _CARRIAGE is None:
        big = pygame.Surface((SIZE * _SCALE, SIZE * _SCALE), pygame.SRCALPHA)

        def shape(color, *points):
            pygame.draw.polygon(big, color, [(x * _SCALE, y * _SCALE) for x, y in points])

        def disc(color, x, y, radius):
            pygame.draw.circle(big, color, (x * _SCALE, y * _SCALE), radius * _SCALE)

        shape(WOOD_DARK, (6, 58), (12, 44), (25, 32), (39, 32), (52, 44), (58, 58))
        shape(WOOD, (9, 56), (14, 46), (26, 34), (38, 34), (50, 46), (55, 56))
        disc(IRON_DARK, 32, 35, 6)
        disc(IRON_LIGHT, 32, 35, 3)
        for x in (14, 50):
            disc(WOOD_DARK, x, 54, 10)
            disc(WOOD, x, 54, 7.5)
            for spoke in range(4):
                arm = pygame.Vector2(8, 0).rotate(45 * spoke + 22)
                hub = pygame.Vector2(x, 54)
                pygame.draw.line(big, WOOD_DARK, (hub - arm) * _SCALE, (hub + arm) * _SCALE, 2 * _SCALE)
            disc(IRON_DARK, x, 54, 3)
        _CARRIAGE = pygame.transform.smoothscale(big, (SIZE, SIZE))
    return _CARRIAGE
