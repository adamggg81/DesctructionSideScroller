"""Thick leafy vines lying across the front of the dirt and stone, several tiles long.

Each is one smooth curve, kept as a row of closely spaced points, so it isn't tied to the tile grid.
Digging out a tile removes the points inside it, which leaves ragged ends either side. They're drawn
over the finished tiles, with a shadow, one tile-sized picture at a time. Cosmetic only: nothing
collides with them or climbs them.
"""

import math
import random

import pygame

from .settings import (
    BIG_VINE_LENGTH, BIG_VINE_SPACING, BIG_VINES, LEVEL_COLS, LEVEL_ROWS, TILE,
)
from .tile_art import BURIED
from .tiles import DIRT, EMPTY, STONE

STEP = 2            # px between points
WIDTH = 6           # px, at the root end
TIP_WIDTH = 2
CLEARANCE = 9       # px kept clear either side of the stem, so it doesn't hang over the cave
LEAF_GAP = (9, 15)  # px along the stem from one leaf to the next
LEAF_SIZE = (9, 14)  # px. A leaf must reach less than a tile from the stem
SHADOW_OFFSET = (3, 4)
SHADOW_ALPHA = 95

STEM, STEM_LIGHT, STEM_DARK = (62, 128, 44), (122, 184, 78), (26, 58, 26)
LEAF_COLORS = ((74, 158, 52), (96, 180, 62), (54, 130, 48))
LEAF_VEIN = (150, 208, 104)


class Vine:
    def __init__(self, points, rng):
        self.points = points
        self.alive = [True] * len(points)
        last = len(points) - 1
        self.widths = [WIDTH + (TIP_WIDTH - WIDTH) * (i / last) ** 1.5 for i in range(last + 1)]
        self.leaves = {}  # point index: (direction in radians, length, color)
        i, side = 5, rng.choice((-1, 1))
        while i < last:
            size = rng.uniform(*LEAF_SIZE) * (1 - 0.35 * i / last)
            lean = self.heading(i) + side * rng.uniform(0.7, 1.3)
            self.leaves[i] = lean, size, rng.choice(LEAF_COLORS)
            side = -side
            i += round(rng.uniform(*LEAF_GAP) / STEP)
        self.leaves[last] = self.heading(last), LEAF_SIZE[0], LEAF_COLORS[1]

    def heading(self, i) -> float:
        (x0, y0), (x1, y1) = self.points[max(0, i - 1)], self.points[min(len(self.points) - 1, i + 1)]
        return math.atan2(y1 - y0, x1 - x0)


class BigVines:
    def __init__(self, level, rng: random.Random):
        self.level = level
        self.vines: list[Vine] = []
        self.cells = {}     # cell: [(vine, point index)] for the points in it
        self.pictures = {}  # cell: its picture, or None if no vine shows there
        self.torn = []      # cells dug out with a vine on them, for the game to burst leaves from
        self._grow(rng)

    # ------------------------------------------------------------- growing
    def _grow(self, rng):
        level = self.level
        cols, rows = level.cols, level.rows
        count = round(BIG_VINES * cols * rows / (LEVEL_COLS * LEVEL_ROWS))  # same density in test levels
        starts = [(col, row, dx, dy) for row in range(1, rows - 1) for col in range(1, cols - 1)
                  if level.grid[row][col] == DIRT
                  for dx, dy in ((0, -1), (-1, 0), (1, 0)) if level.grid[row + dy][col + dx] == EMPTY]
        rng.shuffle(starts)
        roots, taken = [], set()
        for col, row, dx, dy in starts:
            if len(self.vines) >= count:
                break
            if any(math.hypot(col - c, row - r) < BIG_VINE_SPACING for c, r in roots):
                continue
            # Just inside the open face, heading into the dirt
            x = (col + 0.5) * TILE + dx * (TILE / 2 - 5)
            y = (row + 0.5) * TILE + dy * (TILE / 2 - 5)
            points = max((self._wander(rng, x, y, -dx, -dy, taken) for _ in range(10)), key=len)
            if len(points) * STEP < BIG_VINE_LENGTH[0] * TILE:
                continue
            roots.append((col, row))
            vine = Vine(points, rng)
            self.vines.append(vine)
            for i, (px, py) in enumerate(points):
                cell = int(px // TILE), int(py // TILE)
                self.cells.setdefault(cell, []).append((vine, i))
                taken.update((cell[0] + c, cell[1] + r) for c in (-1, 0, 1) for r in (-1, 0, 1))

    def _wander(self, rng, x, y, dx, dy, taken) -> list[tuple[float, float]]:
        """One possible vine: long lazy waves sideways and a little down, until something's in the way."""
        angle = math.atan2(dy, dx)
        across = dx or rng.choice((-1, 1))
        slope, swing = rng.uniform(-0.1, 0.8), rng.uniform(0.4, 0.9)
        wave, phase = rng.uniform(35, 65), rng.uniform(0, math.tau)
        points = []
        for i in range(int(rng.uniform(*BIG_VINE_LENGTH) * TILE / STEP)):
            s = i * STEP
            down = slope + swing * math.sin(s / wave + phase)
            goal = math.atan2(math.sin(down), math.cos(down) * across)
            turn = (goal - angle + math.pi) % math.tau - math.pi
            angle += max(-0.09, min(0.09, turn))
            ux, uy = math.cos(angle), math.sin(angle)
            spots = [(x, y)]
            if s > CLEARANCE * 2:  # it starts at an open face, so it can't be clear of one yet
                spots += [(x - uy * CLEARANCE, y + ux * CLEARANCE), (x + uy * CLEARANCE, y - ux * CLEARANCE),
                          (x + ux * CLEARANCE, y + uy * CLEARANCE)]
            if not all(self._fits(int(px // TILE), int(py // TILE), taken) for px, py in spots):
                break
            points.append((x, y))
            x, y = x + ux * STEP, y + uy * STEP
        return points

    def _fits(self, col, row, taken) -> bool:
        level = self.level
        if not (1 <= col < level.cols - 1 and 1 <= row < level.rows - 1) or (col, row) in taken:
            return False
        buried = level.buried[row][col]
        return (level.grid[row][col] in (DIRT, STONE) and not level.ore[row][col]
                and not (buried and BURIED[buried[0]].keep_clear))

    # ------------------------------------------------------------- digging
    def cut(self, col: int, row: int):
        """A tile was dug out: the vine on it goes too."""
        points = self.cells.pop((col, row), None)
        if not points:
            return
        for vine, i in points:
            vine.alive[i] = False
        self.torn.append((col, row))
        # Leaves reach into the next tile, and so can the ragged end of a point beside this one
        for r in range(row - 2, row + 3):
            for c in range(col - 2, col + 3):
                self.pictures.pop((c, r), None)

    def take_torn(self) -> list[tuple[int, int]]:
        torn, self.torn = self.torn, []
        return torn

    # ------------------------------------------------------------- drawing
    def draw(self, surface, ox, oy, cols: range, rows: range):
        for row in rows:
            for col in cols:
                cell = col, row
                if cell not in self.pictures:
                    self.pictures[cell] = self._picture(col, row)
                picture = self.pictures[cell]
                if picture is not None:
                    surface.blit(picture, (col * TILE - ox, row * TILE - oy))

    def _picture(self, col, row) -> pygame.Surface | None:
        """The part of every nearby vine that shows in one cell, or None."""
        near = [point for r in range(row - 1, row + 2) for c in range(col - 1, col + 2)
                for point in self.cells.get((c, r), ())]
        if not near:
            return None
        surf = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        left, top = col * TILE, row * TILE
        if self.level.is_solid(col, row):  # nothing close behind an open cell to cast a shadow on
            shadow = surf.copy()
            self._paint(shadow, near, left - SHADOW_OFFSET[0], top - SHADOW_OFFSET[1], shadow=True)
            shadow.set_alpha(SHADOW_ALPHA)
            surf.blit(shadow, (0, 0))
        self._paint(surf, near, left, top)
        return surf if surf.get_bounding_rect() else None

    @staticmethod
    def _paint(surf, near, left, top, shadow=False):
        # Each layer covers the whole vine before the next starts, so neighbouring cells match up
        def dots(grow, color, shift=0.0):
            for vine, i in near:
                x, y = vine.points[i]
                pygame.draw.circle(surf, color, (x - left + shift, y - top + shift), vine.widths[i] / 2 + grow)

        black = (0, 0, 0)
        ends = [(vine, i, step) for vine, i in near for step in (-1, 1)
                if 0 <= i + step < len(vine.points) and not vine.alive[i + step]]
        for vine, i, step in ends:  # torn fibres
            x, y = vine.points[i][0] - left, vine.points[i][1] - top
            angle = vine.heading(i) + (math.pi if step < 0 else 0)
            rng = random.Random(i)
            for spread in (-0.5, 0, 0.5):
                a, length = angle + spread + rng.uniform(-0.2, 0.2), rng.uniform(5, 9)
                tip = x + math.cos(a) * length, y + math.sin(a) * length
                pygame.draw.line(surf, black if shadow else STEM_DARK, (x, y), tip, 3)
                if not shadow:
                    pygame.draw.line(surf, STEM_LIGHT, (x, y), tip)
        dots(1, black if shadow else STEM_DARK)
        if not shadow:
            dots(0, STEM)
            for vine, i in near:
                x, y = vine.points[i]
                w = vine.widths[i]
                if i % 7 < 5:  # a broken highlight, for a twisted look
                    surf.fill(STEM_LIGHT, (round(x - left - w / 4), round(y - top - w / 3), max(1, round(w / 4)), 1))
        for vine, i in near:
            if i in vine.leaves:
                x, y = vine.points[i]
                _paint_leaf(surf, x - left, y - top, *vine.leaves[i], shadow)


def _paint_leaf(surf, x, y, angle, size, color, shadow):
    ux, uy = math.cos(angle), math.sin(angle)

    def at(along, across):
        return x + ux * along - uy * across, y + uy * along + ux * across

    def outline(grow):  # heart-shaped, on a short stalk
        half = size * 0.38 + grow
        return [at(4 - grow, 0), at(3 - grow, half * 0.7), at(3 + size * 0.25, half), at(3 + size * 0.6, half * 0.7),
                at(3 + size + grow, 0), at(3 + size * 0.6, -half * 0.7), at(3 + size * 0.25, -half), at(3 - grow, -half * 0.7)]

    pygame.draw.polygon(surf, (0, 0, 0) if shadow else STEM_DARK, outline(1))
    if not shadow:
        pygame.draw.polygon(surf, color, outline(0))
        pygame.draw.line(surf, LEAF_VEIN, at(4, 0), at(size * 0.8, 0))
