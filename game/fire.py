"""Fire: burning tiles. Each one chars, spreads to the flammable tiles touching it, and breaks
once it has burned for FIRE_BURN_TIME.

Lava lights the tiles it touches, and blasts light some of those around them (see Game.update_fire
and Game.explode). Every tile burns with some heat, and lights its neighbours with one less. At 0 it still burns, but
doesn't spread, so a fire never gets more than FIRE_HEAT tiles from where it started.

Moving water puts tiles out, but still water doesn't, so the walls and floor of a pool can burn
through and pour it onto the fire. The floor gives way as soon as it has caught, if the water has
somewhere to go. A tile that was put out stays scorched.

This keeps track of what's burning and draws it. The game breaks the tiles that burn out (see
Game.update_fire). Anything else that removes or replaces a burning tile puts it out.
"""

import functools
import math
import random

import pygame

from .settings import (
    FIRE_BLAST_CHANCE, FIRE_BURN_TIME, FIRE_CATCH_TIME, FIRE_GRACE, FIRE_HEAT, FIRE_RELIGHT_DELAY,
    FIRE_SPREAD_CHANCE_DOWN, FIRE_SPREAD_CHANCE_SIDE, FIRE_SPREAD_CHANCE_UP, FIRE_SPREAD_INTERVAL,
    FIRE_WARNING_TIME, FIRE_WATER_MIN, FIRE_WATER_USED, TILE, TILE_CORNER_RADIUS,
    TILE_FILLET_RADIUS, TILE_OUTLINE,
)
from .tile_art import RIM
from .tiles import FLORA_TOP_MASK, TILE_TYPES

SPREAD = ((0, -1, FIRE_SPREAD_CHANCE_UP), (-1, 0, FIRE_SPREAD_CHANCE_SIDE), (1, 0, FIRE_SPREAD_CHANCE_SIDE),
          (0, 1, FIRE_SPREAD_CHANCE_DOWN))

CHAR_COLOR = (100, 86, 80)   # a burnt-out tile's colors are multiplied by this (255 is no change), except its rim's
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


SIDES = ((0, -1), (-1, 0), (1, 0), (0, 1))


class Burning:
    def __init__(self, heat: int, burnt: float = 0.0):
        self.heat = heat
        self.age = 0.0      # s since it was lit
        self.burnt = burnt  # s it has burned in all, counting before it was last put out
        self.giving_way = False  # True if it breaks as soon as it has caught (see Fire.holds_back_pool)
        self.until_spread = random.uniform(0.5, 1.0) * FIRE_SPREAD_INTERVAL  # so tiles don't act in step
        self.variant = random.randrange(FLAME_VARIANTS)
        self.phase = random.randrange(FLAME_FRAMES)

    @property
    def breaking_soon(self) -> bool:
        return self.giving_way or FIRE_BURN_TIME - self.burnt < FIRE_WARNING_TIME


class Scorched:
    """A tile that was put out."""
    def __init__(self, burnt: float):
        self.burnt = burnt
        self.wait = FIRE_RELIGHT_DELAY  # s until it can catch again


class Fire:
    def __init__(self, level):
        self.level = level
        self.scorched: dict[tuple[int, int], Scorched] = {}
        self.put_out: list[tuple[int, int]] = []  # tiles that water put out this frame
        self.burning: dict[tuple[int, int], Burning] = {}

    def flammable(self, col: int, row: int) -> bool:
        tile = self.level.get(col, row)
        return tile in TILE_TYPES and TILE_TYPES[tile].flammable

    def ignite(self, col: int, row: int, heat: int = FIRE_HEAT, side: tuple[int, int] | None = None) -> bool:
        """Set a tile on fire. Returns False if it can't burn, already is burning, or is too wet.
        `side` is the one that something other than fire lights it from, e.g. (0, -1) for its top:
        any water there stops it, even still water."""
        cell = col, row
        if cell in self.burning or not self.flammable(col, row):
            return False
        if side and self.level.water.covering(col, row, side, FIRE_WATER_MIN) or self.dousing(cell):
            return False
        burnt, old = 0.0, self.scorched.get(cell)
        if old:
            if old.wait > 0:
                return False
            # However burnt it is, it still gives a full warning before it breaks
            burnt = min(old.burnt, max(0.0, FIRE_BURN_TIME - max(FIRE_CATCH_TIME, FIRE_WARNING_TIME)))
            del self.scorched[cell]
        self.burning[cell] = Burning(heat, burnt)
        return True

    def sounds(self) -> list[tuple[pygame.Vector2, float]]:
        """Where each burning tile is, and how strongly it crackles: more as it catches."""
        return [(pygame.Vector2((col + 0.5) * TILE, (row + 0.5) * TILE), min(1.0, tile.age / max(FIRE_CATCH_TIME, 0.01)))
                for (col, row), tile in self.burning.items()]

    def dousing(self, cell: tuple[int, int]) -> list[int]:
        """The cells of moving water against a tile, if there's enough on any one side to put it out."""
        water = self.level.water
        if not water.touched:
            return []  # every pool is still
        return next(filter(None, (water.covering(*cell, side, FIRE_WATER_MIN, moving=True) for side in SIDES)), [])

    def holds_back_pool(self, col: int, row: int) -> bool:
        """True for a tile with water on top and somewhere for it to go: a dry opening under or beside the
        tile. Without one, the water would only drop onto whatever is burning below, and put it out."""
        water = self.level.water
        return bool(water.covering(col, row, (0, -1), FIRE_WATER_MIN)) and any(
            not self.level.is_solid(col + dc, row + dr) and not water.covering(col, row, (dc, dr), FIRE_WATER_MIN)
            for dc, dr in ((0, 1), (-1, 0), (1, 0)))

    def ignite_around(self, cell: tuple[int, int], r: int):
        """A blast reaching `r` tiles from `cell` may light each tile of the ring just outside it. The
        ring's corners only touch the blast diagonally, so they're spared."""
        col, row = cell
        for along in range(-r, r + 1):
            for (dc, dr), side in (((along, -r - 1), (0, 1)), ((along, r + 1), (0, -1)),
                                   ((-r - 1, along), (1, 0)), ((r + 1, along), (-1, 0))):  # the side facing the blast
                if random.random() < FIRE_BLAST_CHANCE:
                    self.ignite(col + dc, row + dr, side=side)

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
        """Burn, spread and get put out. Returns the tiles that burned out, for the caller to break."""
        spent = []
        self.put_out.clear()
        for cell, old in list(self.scorched.items()):
            old.wait -= dt
            if not self.flammable(*cell):
                del self.scorched[cell]
        for (col, row), tile in list(self.burning.items()):  # a copy: spreading adds to it
            if not self.flammable(col, row):  # dug out, blown up or turned to something else
                del self.burning[col, row]
                continue
            wet = self.dousing((col, row))
            if wet:
                self.level.water.take(wet, FIRE_WATER_USED)
                del self.burning[col, row]
                self.scorched[col, row] = Scorched(tile.burnt)
                self.put_out.append((col, row))
                continue
            tile.age += dt
            tile.burnt += dt
            tile.until_spread -= dt
            if tile.until_spread <= 0:
                tile.until_spread += FIRE_SPREAD_INTERVAL
                if tile.heat > 0:
                    for dc, dr, chance in SPREAD:
                        if random.random() < chance:
                            self.ignite(col + dc, row + dr, tile.heat - 1)
            tile.giving_way = self.holds_back_pool(col, row)
            if tile.burnt >= FIRE_BURN_TIME or (tile.giving_way and tile.age >= FIRE_CATCH_TIME):
                del self.burning[col, row]
                spent.append((col, row))
        return spent

    # ----------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        """Draw over the level's tiles, which are cached pictures and know nothing about fire."""
        if not self.burning and not self.scorched:
            return
        art = _art()
        ox, oy = int(offset.x), int(offset.y)
        view = surface.get_rect().inflate(TILE * 2, TILE * 2)
        seen = [(cell, tile, (cell[0] * TILE - ox, cell[1] * TILE - oy))
                for cell, tile in [*self.burning.items(), *self.scorched.items()]
                if view.collidepoint(cell[0] * TILE - ox, cell[1] * TILE - oy) and self.flammable(*cell)]
        for cell, tile, pos in seen:
            corners = self._rounded_corners(*cell)
            burnt = min(1.0, tile.burnt / FIRE_BURN_TIME)
            shade = round(burnt * (CHAR_SHADES - 1))
            key, picture = self.level.picture(*cell)
            surface.blit(_char(shade, corners, key, picture), pos, special_flags=pygame.BLEND_RGB_MULT)
            for dx, dy in self._fillets(*cell):
                x = pos[0] + (TILE if dx > 0 else -TILE_FILLET_RADIUS)
                y = pos[1] + (0 if dy < 0 else TILE - TILE_FILLET_RADIUS)
                surface.blit(_char_fillet(shade, dx, dy), (x, y), special_flags=pygame.BLEND_RGB_MULT)
            if isinstance(tile, Burning) and tile.breaking_soon:
                surface.blit(_cracks(tile.variant, corners), pos)
        for (col, row), tile, (x, y) in seen:  # after all the charring, as flames reach into the cell above
            if isinstance(tile, Scorched):
                continue
            frame = (int(tile.age * FLAME_FPS) + tile.phase) % FLAME_FRAMES
            size = FLAME_SIZES - 1
            if tile.age < FIRE_CATCH_TIME:
                size = int(tile.age / FIRE_CATCH_TIME * size)
            if tile.breaking_soon:
                size = min(size, DYING_SIZE)
            flames = art["flames"][tile.variant][size][frame]
            if self.level.is_solid(col, row - 1) or self.level.water.covering(col, row, (0, -1), FIRE_WATER_MIN):
                # Nowhere to rise: only the part on the tile itself
                surface.blit(flames, (x, y), (0, FLAME_RISE, TILE, TILE))
            else:
                surface.blit(flames, (x, y - FLAME_RISE))

    def _rounded_corners(self, col: int, row: int) -> tuple[tuple[int, int], ...]:
        """The corners of a tile that are drawn rounded off (see TileArt), e.g. (-1, 1) for the bottom
        left: those with an open cell on both sides."""
        def is_open(c, r):
            return self.level.get(c, r) not in TILE_TYPES
        return tuple((dx, dy) for dx in (-1, 1) for dy in (-1, 1) if is_open(col + dx, row) and is_open(col, row + dy))

    def _fillets(self, col: int, row: int) -> list[tuple[int, int]]:
        """The curved fill-ins of a tile's color that TileArt draws in the open cells beside it, e.g.
        (1, -1) for the one at the top of the cell to its right. Grassy ones aren't its color."""
        level = self.level

        def solid(c, r):
            return level.get(c, r) in TILE_TYPES
        return [(dx, dy) for dx in (-1, 1) if not solid(col + dx, row) for dy in (-1, 1)
                if solid(col, row + dy) and solid(col + dx, row + dy)
                and not (dy > 0 and level.flora[row + 1][col + dx] & FLORA_TOP_MASK)]


_ART: dict | None = None


def _art() -> dict:
    global _ART
    if _ART is None:
        _ART = {
            "flames": [[[_flames(v, (size + 1) / FLAME_SIZES, frame / FLAME_FRAMES) for frame in range(FLAME_FRAMES)]
                        for size in range(FLAME_SIZES)] for v in range(FLAME_VARIANTS)],
        }
    return _ART


def _clear_corners(surf: pygame.Surface, corners, color):
    """Fill the part of a tile's picture outside its rounded corners, where the cave or water shows."""
    r = TILE_CORNER_RADIUS
    for dx, dy in corners:
        for y in range(r):
            for x in range(r):
                if math.hypot(x + 0.5 - r, y + 0.5 - r) > r:
                    surf.set_at((x if dx < 0 else TILE - 1 - x, y if dy < 0 else TILE - 1 - y), color)


def _char_color(shade: int) -> list[int]:
    return [round(255 + (c - 255) * shade / (CHAR_SHADES - 1)) for c in CHAR_COLOR]


_CHAR: dict[tuple, pygame.Surface] = {}


def _char(shade: int, corners: tuple, key: tuple, picture: pygame.Surface) -> pygame.Surface:
    """What the colors of the tile with this picture are multiplied by. Its rounded corners are left
    alone, and so is its rim: any darker, it would look like a black gap around the tile."""
    if (shade, key) not in _CHAR:
        surf = pygame.Surface((TILE, TILE))
        surf.fill(_char_color(shade))
        _clear_corners(surf, corners, (255, 255, 255))
        rim = RIM[key[0]]
        for y in range(TILE):
            for x in range(TILE):
                if picture.get_at((x, y))[:3] == rim:
                    surf.set_at((x, y), (255, 255, 255))
        _CHAR[shade, key] = surf
    return _CHAR[shade, key]


@functools.cache
def _char_fillet(shade: int, dx: int, dy: int) -> pygame.Surface:
    """The same for a fill-in beside the tile (see Fire._fillets), leaving its rim and the cave alone."""
    r = TILE_FILLET_RADIUS
    surf = pygame.Surface((r, r))
    surf.fill((255, 255, 255))
    cx, cy = (r if dx > 0 else 0), (r if dy < 0 else 0)
    for y in range(r):
        for x in range(r):
            if math.hypot(x + 0.5 - cx, y + 0.5 - cy) >= r + TILE_OUTLINE:
                surf.set_at((x, y), _char_color(shade))
    return surf


@functools.cache
def _cracks(variant: int, corners: tuple) -> pygame.Surface:
    """Glowing cracks across a tile that's about to break."""
    rng = random.Random(variant)
    surf = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    for _ in range(3):
        x, y = rng.randint(4, TILE - 5), 2
        points = [(x, y)]
        while y < TILE - 6:
            x = max(2, min(TILE - 3, x + rng.randint(-7, 7)))
            y += rng.randint(5, 9)
            points.append((x, min(y, TILE - 3)))
        pygame.draw.lines(surf, CRACK_COLOR, False, points, 2)
    _clear_corners(surf, corners, (0, 0, 0, 0))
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
