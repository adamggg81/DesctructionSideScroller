"""Fire: burning tiles. Each one chars, spreads to the flammable tiles touching it, and breaks
once it has burned for FIRE_BURN_TIME.

Lava lights the tiles it touches, and blasts light some of those around them (see Game.update_fire
and Game.explode). Every tile burns with some heat, and lights its neighbours with one less. At 0 it still burns, but
doesn't spread, so a fire never gets more than FIRE_HEAT tiles from where it started.

This keeps track of what's burning and draws it. The game breaks the tiles that burn out (see
Game.update_fire). Anything else that removes or replaces a burning tile puts it out.
"""

import math
import random

import pygame

from .settings import (
    FIRE_BLAST_CHANCE, FIRE_BURN_TIME, FIRE_CATCH_TIME, FIRE_GRACE, FIRE_HEAT, FIRE_SPREAD_CHANCE_DOWN,
    FIRE_SPREAD_CHANCE_SIDE, FIRE_SPREAD_CHANCE_UP, FIRE_SPREAD_INTERVAL, FIRE_WARNING_TIME, TILE,
)
from .tiles import TILE_TYPES

SPREAD = ((0, -1, FIRE_SPREAD_CHANCE_UP), (-1, 0, FIRE_SPREAD_CHANCE_SIDE), (1, 0, FIRE_SPREAD_CHANCE_SIDE),
          (0, 1, FIRE_SPREAD_CHANCE_DOWN))

CHAR_COLOR = (75, 60, 55)    # a burnt-out tile's colors are multiplied by this (255 is no change)
CHAR_SHADES = 12
ASH_COLOR = (62, 50, 44)     # debris when it breaks
FLAME_COLORS = ((214, 62, 18, 150), (250, 140, 30, 185), (255, 226, 110, 225))  # outside to inside
CRACK_COLOR = (255, 130, 40)
FLAME_RISE = 14              # px that flames reach above a tile with open space over it
FLAME_FRAMES = 12            # frames in the loop
FLAME_FPS = 14
FLAME_VARIANTS = 3
FLAME_SIZES = 4              # flames grow through these over FIRE_CATCH_TIME. At the last, the tile burns what touches it
DYING_SIZE = 1               # they sink back to this size for the last FIRE_WARNING_TIME, baring the cracks


class Burning:
    def __init__(self, heat: int):
        self.heat = heat
        self.age = 0.0
        self.until_spread = random.uniform(0.5, 1.0) * FIRE_SPREAD_INTERVAL  # so tiles don't act in step
        self.variant = random.randrange(FLAME_VARIANTS)
        self.phase = random.randrange(FLAME_FRAMES)


class Fire:
    def __init__(self, level):
        self.level = level
        self.burning: dict[tuple[int, int], Burning] = {}

    def flammable(self, col: int, row: int) -> bool:
        tile = self.level.get(col, row)
        return tile in TILE_TYPES and TILE_TYPES[tile].flammable

    def ignite(self, col: int, row: int, heat: int = FIRE_HEAT) -> bool:
        """Set a tile on fire. Returns False if it can't burn or already is burning."""
        if (col, row) in self.burning or not self.flammable(col, row):
            return False
        self.burning[col, row] = Burning(heat)
        return True

    def ignite_around(self, cell: tuple[int, int], r: int):
        """A blast reaching `r` tiles from `cell` may light each tile of the ring just outside it. The
        ring's corners only touch the blast diagonally, so they're spared."""
        col, row = cell
        for along in range(-r, r + 1):
            for dc, dr in ((along, -r - 1), (along, r + 1), (-r - 1, along), (r + 1, along)):
                if random.random() < FIRE_BLAST_CHANCE:
                    self.ignite(col + dc, row + dr)

    def touching(self, rect: pygame.Rect, reach: int = 1) -> tuple[int, int] | None:
        """A burning tile within `reach` px of any side of `rect` (1 is touching), or None. Ones diagonal to it don't
        count, nor ones it only overlaps by FIRE_GRACE px, nor ones still catching (FIRE_CATCH_TIME)."""
        if not self.burning:
            return None
        trim_x, trim_y = (min(FIRE_GRACE, (size - 1) // 2) for size in rect.size)  # always leaves some of a small body
        for near in (rect.inflate(-2 * trim_x, 2 * reach), rect.inflate(2 * reach, -2 * trim_y)):  # above and below, then left and right
            for row in range(near.top // TILE, (near.bottom - 1) // TILE + 1):
                for col in range(near.left // TILE, (near.right - 1) // TILE + 1):
                    tile = self.burning.get((col, row))
                    if tile and tile.age >= FIRE_CATCH_TIME and self.flammable(col, row):
                        return col, row
        return None

    def update(self, dt: float) -> list[tuple[int, int]]:
        """Burn and spread. Returns the tiles that burned out, for the caller to break."""
        spent = []
        for (col, row), tile in list(self.burning.items()):  # a copy: spreading adds to it
            if not self.flammable(col, row):  # dug out, blown up or turned to something else
                del self.burning[col, row]
                continue
            tile.age += dt
            tile.until_spread -= dt
            if tile.until_spread <= 0:
                tile.until_spread += FIRE_SPREAD_INTERVAL
                if tile.heat > 0:
                    for dc, dr, chance in SPREAD:
                        if random.random() < chance:
                            self.ignite(col + dc, row + dr, tile.heat - 1)
            if tile.age >= FIRE_BURN_TIME:
                del self.burning[col, row]
                spent.append((col, row))
        return spent

    # ----------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        """Draw over the level's tiles, which are cached pictures and know nothing about fire."""
        if not self.burning:
            return
        art = _art()
        ox, oy = int(offset.x), int(offset.y)
        view = surface.get_rect().inflate(TILE * 2, TILE * 2)
        seen = [(cell, tile, (cell[0] * TILE - ox, cell[1] * TILE - oy)) for cell, tile in self.burning.items()
                if view.collidepoint(cell[0] * TILE - ox, cell[1] * TILE - oy) and self.flammable(*cell)]
        for _, tile, pos in seen:
            burnt = min(1.0, tile.age / FIRE_BURN_TIME)
            surface.blit(art["char"][round(burnt * (CHAR_SHADES - 1))], pos, special_flags=pygame.BLEND_RGB_MULT)
            if FIRE_BURN_TIME - tile.age < FIRE_WARNING_TIME:
                surface.blit(art["cracks"][tile.variant], pos)
        for (col, row), tile, (x, y) in seen:  # after all the charring, as flames reach into the cell above
            frame = (int(tile.age * FLAME_FPS) + tile.phase) % FLAME_FRAMES
            size = FLAME_SIZES - 1
            if tile.age < FIRE_CATCH_TIME:
                size = int(tile.age / FIRE_CATCH_TIME * size)
            if FIRE_BURN_TIME - tile.age < FIRE_WARNING_TIME:
                size = min(size, DYING_SIZE)
            flames = art["flames"][tile.variant][size][frame]
            if self.level.is_solid(col, row - 1):  # nowhere to rise: only the part on the tile itself
                surface.blit(flames, (x, y), (0, FLAME_RISE, TILE, TILE))
            else:
                surface.blit(flames, (x, y - FLAME_RISE))


_ART: dict | None = None


def _art() -> dict:
    global _ART
    if _ART is None:
        shades = []
        for i in range(CHAR_SHADES):
            shade = pygame.Surface((TILE, TILE))
            shade.fill([round(255 + (c - 255) * i / (CHAR_SHADES - 1)) for c in CHAR_COLOR])
            shades.append(shade)
        _ART = {
            "char": shades,
            "cracks": [_cracks(random.Random(v)) for v in range(FLAME_VARIANTS)],
            "flames": [[[_flames(v, (size + 1) / FLAME_SIZES, frame / FLAME_FRAMES) for frame in range(FLAME_FRAMES)]
                        for size in range(FLAME_SIZES)] for v in range(FLAME_VARIANTS)],
        }
    return _ART


def _cracks(rng: random.Random) -> pygame.Surface:
    """Glowing cracks across a tile that's about to break."""
    surf = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    for _ in range(3):
        x, y = rng.randint(4, TILE - 5), 2
        points = [(x, y)]
        while y < TILE - 6:
            x = max(2, min(TILE - 3, x + rng.randint(-7, 7)))
            y += rng.randint(5, 9)
            points.append((x, min(y, TILE - 3)))
        pygame.draw.lines(surf, CRACK_COLOR, False, points, 2)
    return surf


def _flames(variant: int, size: float, t: float) -> pygame.Surface:
    """One frame of a tile's flames, `t` (0-1) of the way through a loop. A few tongues of different
    heights, each swaying and flickering a whole number of times per loop so it repeats smoothly."""
    rng = random.Random(variant * 17)
    height = TILE + FLAME_RISE
    surf = pygame.Surface((TILE, height), pygame.SRCALPHA)
    tongues = []
    for i in range(3):
        x = 6 + i * 10 + rng.uniform(-1.5, 1.5)
        tall = rng.uniform(0.5, 0.85) * height * size
        tongues.append((x, tall, rng.uniform(0, math.tau), rng.choice((1, 2)), rng.uniform(0, math.tau)))
    for layer, color in enumerate(FLAME_COLORS):
        scale = (1.0, 0.68, 0.36)[layer]
        for x, tall, phase, speed, sway in tongues:
            h = tall * scale * (1 + 0.16 * math.sin(math.tau * t * speed + phase))
            half = 5.5 * (1.0, 0.72, 0.42)[layer]
            lean = 3.5 * math.sin(math.tau * t + sway) * scale
            points = []
            for k in range(7):  # up the left side: widest low down, narrowing to a point
                up = k / 6
                points.append((x - half * math.cos(up * math.pi / 2) ** 0.8 + lean * up * up, height - h * up))
            for k in range(5, -1, -1):
                up = k / 6
                points.append((x + half * math.cos(up * math.pi / 2) ** 0.8 + lean * up * up, height - h * up))
            pygame.draw.polygon(surf, color, points)
    return surf
