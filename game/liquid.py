"""Liquids: pools that pour out when the tiles around them break, and the currents that makes.

A Liquid simulates and draws all of one kind of liquid in a level. Its LiquidType says how fast
and thick it is, and its colors. WATER and LAVA are the two kinds.

The level is divided into small square liquid cells (WATER_CELLS_PER_TILE across a tile), each
holding an amount from 0 (dry) to 1 (full). Every step, liquid drops into the cell below it if
there's room, and otherwise evens out with cells a short way along its row. Pressure is
approximated: liquid joined below the surface slowly shares its level (_share_levels), so a pool
drains through a submerged hole until both sides match. Thin films left on a floor evaporate.

Only `active` cells are simulated: ones that just changed, and their neighbours. Still liquid
costs nothing until Level.set() reports a changed tile next to it (tile_changed).

Cells have no velocity of their own, so `flow` keeps a fading record of the liquid that moved
sideways through each one. sense() turns that into the depth and speed around a body.
"""

import functools
import math
import random
from dataclasses import dataclass

import pygame

from .settings import (
    LAVA_BURN_MIN, LAVA_COLOR_DEEP, LAVA_COLOR_SHALLOW, LAVA_FLOW_REACH, LAVA_STEPS_PER_SECOND, LAVA_SURFACE_COLOR,
    METAL_CORNER_RADIUS, TILE, TILE_CORNER_RADIUS, TILE_FILLET_RADIUS, TILE_OUTLINE, WATER_CELL_BUDGET,
    WATER_CELLS_PER_TILE, WATER_COLOR_DEEP, WATER_COLOR_SHALLOW, WATER_EVAPORATE, WATER_FLOW_REACH,
    WATER_FLOW_SMOOTHING, WATER_STEPS_PER_SECOND, WATER_SURFACE_COLOR, WATER_THIN,
)
from .tiles import BOULDER, DYNAMITE, EMPTY, FLORA_TOP_MASK, GRASS, METAL, TILE_TYPES, TNT

N = WATER_CELLS_PER_TILE
CELL = TILE // N        # px
# Liquid flows freely past boulders and dynamite: neither fills its cell, so keeping it out would leave dark gaps around them
OPEN_TILES = (EMPTY, BOULDER, DYNAMITE)
FULL = 0.9              # a cell this full holds up the liquid above it
LEVEL_EPS = 0.005       # neighbours closer than this count as level, so liquid comes to rest
TRACE = 0.003           # less than this is dropped
VISIBLE = 0.06          # less than this isn't drawn
SURFACE_FILL = 0.5      # how full a new pool's top row of cells is: the surface sits just below the lip
PRESSED = 0.7           # a cell this full under a ceiling, joined to higher liquid, is drawn full
SHARE_EVERY = 3         # steps between passes that even out joined bodies of liquid
SHARE_RATE = 0.25       # most of a cell that one column gives or takes per pass
SHARE_EPS = 0.3         # cells of height difference left alone
FLOW_TRACE = 0.002      # recorded flow weaker than this is forgotten
CEILING_SEARCH = 8 * N  # cells looked along under a ceiling for higher liquid
SPLASH_FALL = 6         # cells liquid must fall before it splashes on landing
SPLASH_CHANCE = 0.25    # per landing cell per step
SHADES = 16             # cells of depth over which the color goes from shallow to deep


@dataclass(frozen=True)
class LiquidType:
    steps_per_second: float  # simulation speed: falling liquid drops one cell per step
    flow_reach: int          # cells: how far along it evens out in one step. Lower is thicker
    color_shallow: tuple     # red, green, blue, opacity (0-255)
    color_deep: tuple
    surface_color: tuple
    splash_colors: tuple     # of the droplets thrown up where it lands
    glows: bool = False      # falls stay as bright and opaque as the surface, and open sides are bright too


WATER = LiquidType(WATER_STEPS_PER_SECOND, WATER_FLOW_REACH, WATER_COLOR_SHALLOW, WATER_COLOR_DEEP,
                   WATER_SURFACE_COLOR, ((120, 185, 230), (90, 160, 220), (190, 230, 250)))
LAVA = LiquidType(LAVA_STEPS_PER_SECOND, LAVA_FLOW_REACH, LAVA_COLOR_SHALLOW, LAVA_COLOR_DEEP,
                  LAVA_SURFACE_COLOR, ((255, 120, 20), (255, 190, 60), (215, 55, 15)), glows=True)


class Liquid:
    def __init__(self, level, kind: LiquidType, tiles):
        """Fills `tiles`, a list of (col, row) cells."""
        self.level = level
        self.kind = kind
        self._shades = [tuple(round(s + (d - s) * i / (SHADES - 1)) for s, d in zip(kind.color_shallow, kind.color_deep))
                        for i in range(SHADES)]
        self._pouring = kind.color_shallow  # falling liquid
        if not kind.glows:
            self._pouring = (*kind.color_shallow[:3], kind.color_shallow[3] * 3 // 4)  # thinner
        self.width = level.cols * N
        self.solid = bytearray()  # per liquid cell; the level's border keeps neighbours in range
        for row in level.grid:
            self.solid += b"".join((b"\0" if tile in OPEN_TILES else b"\1") * N for tile in row) * N
        self.amount = [0.0] * len(self.solid)
        self.active: set[int] = set()
        self.touched: set[int] = set()  # every cell that was active this frame
        self.falling: dict[int, int] = {}  # cell -> how many cells its liquid has fallen so far
        # cell -> amount moved x cells travelled (right is positive), fading over WATER_FLOW_SMOOTHING
        self.flow: dict[int, float] = {}
        self.splashes: list[tuple[int, int]] = []  # world positions where liquid landed this frame
        self.time = 0.0
        self._pending = 0.0
        self._left_to_right = False
        self._steps = 0
        self._overlay = None

        tiles = set(tiles)
        for col, row in tiles:
            for k in self._tile_cells(col, row):
                at_top = k // self.width == row * N and (col, row - 1) not in tiles
                self.amount[k] = SURFACE_FILL if at_top else 1.0
                self.active.add(k)

    def _tile_cells(self, col: int, row: int) -> list[int]:
        first = row * N * self.width + col * N
        return [first + r * self.width + c for r in range(N) for c in range(N)]

    # -------------------------------------------------------------- simulation
    def tile_changed(self, col: int, row: int):
        """A tile was broken or placed: let the liquid around it react."""
        cells = self._tile_cells(col, row)
        filled = self.level.grid[row][col] not in OPEN_TILES
        for k in cells:
            self.solid[k] = filled
        if filled:
            for k in cells:
                self._push_up(k)
        for k in cells:
            self.active.update((k, k - 1, k + 1, k - self.width))

    def block_moved(self, before: pygame.Rect, now: pygame.Rect):
        """A solid block slid sideways. Only liquid cells it covers completely are solid; the block
        is drawn over the ones it partly covers, so no gap shows around it."""
        old, new = self._covered(before), self._covered(now)
        for k in old - new:
            self.solid[k] = 0
        for k in new - old:
            self.solid[k] = 1
        for k in new - old:
            self._push_up(k)
        for k in old ^ new:
            self.active.update((k, k - 1, k + 1, k - self.width))

    def _covered(self, rect: pygame.Rect) -> set[int]:
        """The liquid cells lying wholly inside `rect`."""
        return {r * self.width + c for r in range(-(-rect.top // CELL), rect.bottom // CELL)
                for c in range(-(-rect.left // CELL), rect.right // CELL)}

    def _push_up(self, k: int):
        """Move the liquid in a cell that just became solid (TNT moving into a pool) to the
        first room above it. Lost if there is none."""
        rest, self.amount[k] = self.amount[k], 0.0
        top = k // self.width // N * N * self.width + k % self.width  # the tile's top cell
        k = top - self.width
        while rest > 0 and k >= 0 and not self.solid[k]:
            moved = min(rest, 1.0 - self.amount[k])
            self.amount[k] += moved
            rest -= moved
            self.active.add(k)
            k -= self.width

    def update(self, dt: float):
        self.time += dt
        self.splashes.clear()
        self.touched = set(self.active)
        if self.flow:
            fade = math.exp(-dt / WATER_FLOW_SMOOTHING)
            self.flow = {k: f * fade for k, f in self.flow.items() if abs(f) > FLOW_TRACE}
        if not self.active:
            self._pending = 0.0
            return
        self._pending += dt * self.kind.steps_per_second
        while self._pending >= 1 and self.active:
            # A step over budget uses up the time of several, so a flood slows down
            # instead of dragging the frame rate down with it
            self._pending -= max(1.0, len(self.active) / WATER_CELL_BUDGET)
            self._step()
            self.touched |= self.active

    def remove(self, k: int):
        """Empty a cell, and let the liquid around it react."""
        self.amount[k] = 0.0
        self.active.update((k, k - 1, k + 1, k - self.width))

    def remove_tile(self, col: int, row: int):
        for k in self._tile_cells(col, row):
            self.remove(k)

    def tile_of(self, k: int) -> tuple[int, int]:
        return k % self.width // N, k // self.width // N

    def _step(self):
        amount, solid, width, flow = self.amount, self.solid, self.width, self.flow
        falling, still_falling = self.falling, {}
        evaporate = WATER_EVAPORATE / self.kind.steps_per_second
        reach = random.randint(1, self.kind.flow_reach)
        # Bottom row first, so a falling column moves as one. Sweeping each row the other way
        # every step keeps the flow from favoring a side.
        self._left_to_right = not self._left_to_right
        if self._left_to_right:
            order = sorted(self.active, key=lambda k: k - 2 * (k % width), reverse=True)
        else:
            order = sorted(self.active, reverse=True)

        changed = set()
        for k in order:
            a = before = amount[k]
            if a <= 0:
                continue
            below = k + width
            if not solid[below]:
                room = 1.0 - amount[below]
                if room > 0.001:
                    moved = min(a, room)
                    amount[below] += moved
                    a -= moved
                    changed.add(below)
                    fallen = falling.get(k, 0) + 1
                    under = below + width
                    if not solid[under] and amount[under] < FULL:
                        still_falling[below] = fallen
                    elif fallen >= SPLASH_FALL and random.random() < SPLASH_CHANCE:
                        self.splashes.append((below % width * CELL + CELL // 2, below // width * CELL))
            if a > 0 and (solid[below] or amount[below] >= FULL):
                limit = a - LEVEL_EPS
                lower = [n for n in (self._reach(k, -1, reach), self._reach(k, 1, reach)) if amount[n] < limit]
                if not lower:  # level at that distance, but maybe not right beside it
                    lower = [n for n in (k - 1, k + 1) if not solid[n] and amount[n] < limit]
                if lower:
                    a = (a + sum(amount[n] for n in lower)) / (len(lower) + 1)
                    for n in lower:
                        moved = (a - amount[n]) * (n - k) / 2  # half credited to each end
                        flow[k] = flow.get(k, 0.0) + moved
                        flow[n] = flow.get(n, 0.0) + moved
                        amount[n] = a
                    changed.update(lower)
                if solid[below] and a < WATER_THIN and amount[k - width] <= 0:
                    a -= evaporate
            if a < TRACE:
                a = 0.0
            amount[k] = a
            if a != before:
                changed.add(k)

        self.falling = still_falling
        self._steps += 1
        if not changed or self._steps % SHARE_EVERY == 0:  # always once more before coming to rest
            changed |= self._share_levels(order)
        self.active = changed.copy()
        for k in changed:
            self.active.update((k - 1, k + 1))
            above = k - width
            self.active.add(above)
            if amount[k] < 1.0:  # room here: everything stacked on top moves down together
                while amount[above] > 0:
                    above -= width
                    if above in self.active:
                        break
                    self.active.add(above)

    def _share_levels(self, seeds: list[int]) -> set[int]:
        """Move a little liquid from the highest surfaces to the lowest in each body of joined
        full cells that includes any of `seeds`. Returns the cells that changed."""
        amount, solid, width, falling = self.amount, self.solid, self.width, self.falling
        changed, seen = set(), set()
        for seed in seeds:
            if amount[seed] < FULL and not solid[seed]:
                seed += width  # often only the surface is still active: start from the full cell under it
            if seed in seen or amount[seed] < FULL or seed in falling:
                continue
            seen.add(seed)
            stack, surfaces = [seed], []  # surfaces: (height in cells, full cell under it)
            body, transfers = [], []
            while stack:
                k = stack.pop()
                body.append(k)
                above = k - width
                if not solid[above] and amount[above] < FULL:
                    surfaces.append((amount[k] + amount[above] - k // width, k))
                for n in (k - 1, k + 1, above, k + width):
                    if n not in seen and amount[n] >= FULL and n not in falling:
                        seen.add(n)
                        stack.append(n)
            surfaces.sort()
            for i in range(len(surfaces) // 2):
                (low, to), (high, source) = surfaces[i], surfaces[-1 - i]
                if high - low <= SHARE_EPS:
                    break
                if amount[source - width] > 0:
                    source -= width
                to -= width
                moved = min(SHARE_RATE, (high - low) / 2, amount[source], 1.0 - amount[to])
                amount[source] -= moved
                amount[to] += moved
                changed.update((source, to))
                transfers.append((source % width, to % width, moved))
            if transfers:
                self._record_shared(body, transfers)
        return changed

    def _record_shared(self, body: list[int], transfers: list[tuple[int, int, float]]):
        """Credit the flow of liquid that _share_levels moved straight from one column to another.
        Really it would have passed through every column between, so spread it over their cells:
        a pool draining through a submerged hole then runs fast in the hole, where it's narrow."""
        steps = {}  # column -> change in the flow passing through, going right
        for start, end, moved in transfers:
            low, high, signed = (start, end, moved) if start < end else (end, start, -moved)
            steps[low] = steps.get(low, 0.0) + signed
            steps[high] = steps.get(high, 0.0) - signed
        columns = {}
        for k in body:
            columns.setdefault(k % self.width, []).append(k)
        passing = 0.0
        for c in range(min(steps), max(steps)):
            passing += steps.get(c, 0.0)
            cells = columns.get(c, ())
            for k in cells:
                self.flow[k] = self.flow.get(k, 0.0) + passing / len(cells)

    def _reach(self, k: int, step: int, distance: int) -> int:
        """The cell up to `distance` away along the row that liquid in `k` evens out with. It
        goes through liquid, but no further than the first dry cell, drop or wall, so a
        spreading edge moves one cell per step while the liquid behind it levels quickly."""
        amount, solid, width = self.amount, self.solid, self.width
        n = k
        for _ in range(distance):
            if solid[n + step]:
                break
            n += step
            if amount[n] < VISIBLE or (not solid[n + width] and amount[n + width] < FULL):
                break
        return n

    # ----------------------------------------------------------------- sensing
    def sense(self, rect: pygame.Rect) -> tuple[float, float]:
        """The liquid a body is standing in: (px of liquid above its feet, sideways speed in px/s).

        Depth is measured up from the bottom of `rect` to the first gap and averaged over its
        width. Liquid that's falling past doesn't count."""
        amount, width = self.amount, self.width
        first, last = rect.left // CELL, (rect.right - 1) // CELL
        bottom_row, top_row = (rect.bottom - 1) // CELL, rect.top // CELL
        if first < 0 or last >= width or top_row < 1 or (bottom_row + 1) * width > len(amount):
            return 0.0, 0.0
        depth = volume = moving = 0.0
        for c in range(first, last + 1):
            surface = rect.bottom  # y of the top of the liquid in this column
            for r in range(bottom_row, top_row - 1, -1):
                k = r * width + c
                a = amount[k]
                if a < VISIBLE or self.falling.get(k, 0) > 2:
                    break
                volume += a
                moving += self.flow.get(k, 0.0)
                if amount[k - width] < VISIBLE:
                    surface = min(surface, (r + 1 - a) * CELL)
                    break
                surface = r * CELL
            depth += rect.bottom - max(surface, rect.top)
        if not volume:
            return 0.0, 0.0
        return depth / (last - first + 1), moving / volume * CELL / WATER_FLOW_SMOOTHING

    def take(self, cells: list[int], total: float):
        """Use up `total` cells' worth of the liquid in `cells`, or all of it if there's less."""
        for i, k in enumerate(cells):
            taken = min(self.amount[k], total / (len(cells) - i))  # an even share of what's left to take
            self.amount[k] -= taken
            total -= taken
            self.active.update((k, k - 1, k + 1, k - self.width))

    def covering(self, col: int, row: int, side: tuple[int, int], least: float, moving: bool = False) -> list[int]:
        """The liquid cells at least `least` full against one side of a tile, if they cover half of it
        or more; otherwise none. `side` is (0, -1) for its top, (1, 0) for its right, and so on.
        `moving` counts only liquid that moved this frame, or is right beside some that did."""
        dc, dr = side
        first = (row + dr) * N * self.width + (col + dc) * N  # top left cell of the tile on that side
        if dc:
            edge = first + (N - 1 if dc < 0 else 0)
            cells = range(edge, edge + N * self.width, self.width)
        else:
            edge = first + ((N - 1) * self.width if dr < 0 else 0)
            cells = range(edge, edge + N)
            if dr > 0:
                least = max(least, FULL)  # liquid under a tile only touches it when its cell is full
        found = [k for k in cells if self.amount[k] >= least and not (moving and k not in self.touched)]
        return found if len(found) * 2 >= N else []

    def touching_tiles(self, least: float) -> set[tuple[int, int]]:
        """The solid cells against liquid at least `least` full, near anything that just moved. Liquid
        under a tile touches it only once its own cell is full."""
        amount, solid, width = self.amount, self.solid, self.width
        found = set()
        for k in self.touched:
            a = amount[k]
            if a >= least:
                if solid[k - 1]:
                    found.add(k - 1)
                if solid[k + 1]:
                    found.add(k + 1)
                if solid[k + width]:
                    found.add(k + width)
                if a >= FULL and solid[k - width]:
                    found.add(k - width)
        return {self.tile_of(n) for n in found}

    def burns(self, rect: pygame.Rect) -> bool:
        return self.touches(rect, LAVA_BURN_MIN)

    def touches(self, rect: pygame.Rect, least: float = VISIBLE) -> bool:
        """True if `rect` is in any cell at least `least` full, down to the liquid's surface.
        Unlike in sense(), falling liquid counts."""
        for r in range(max(0, rect.top // CELL), min(len(self.amount) // self.width, (rect.bottom - 1) // CELL + 1)):
            for c in range(max(0, rect.left // CELL), min(self.width, (rect.right - 1) // CELL + 1)):
                a = self.amount[r * self.width + c]
                if a >= least and rect.bottom > (r + 1 - a) * CELL:
                    return True
        return False

    # ----------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        """Draw the liquid on screen, over whatever is in it."""
        amount, solid, width = self.amount, self.solid, self.width
        ox, oy = int(offset.x), int(offset.y)
        c0, c1 = max(1, ox // CELL), min(width - 1, (ox + surface.get_width()) // CELL + 1)
        r1 = min(len(amount) // width - 1, (oy + surface.get_height()) // CELL + 1)
        r0 = max(1, oy // CELL)
        if self._overlay is None or self._overlay.get_size() != surface.get_size():
            self._overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        overlay = self._overlay
        drawn = None  # screen area with liquid in it

        depth = {}  # column -> cells of liquid above, for the row being drawn
        for r in range(max(1, r0 - SHADES), r1):  # start above the screen to know how deep its top row is
            first = r * width
            row = amount[first + c0:first + c1]
            if not depth and not any(row):
                continue
            y = r * CELL - oy
            if self.kind.glows and depth:
                self._limit_depth(depth, first - width)
            above, depth = depth, {}
            run = None  # (first column, end column, color) of full cells drawn as one rectangle
            for c, a in enumerate(row, c0):
                k = first + c
                gap = a < VISIBLE
                if gap and (c not in above or solid[k] or solid[k + width] or amount[k + width] < VISIBLE):
                    continue  # dry, and not just a one-cell break in falling liquid
                d = above.get(c, -1) + 1
                if d == 0 and a >= PRESSED and solid[k - width]:
                    d = self._depth_under_ceiling(k, c, above)
                depth[c] = d
                if r < r0:
                    continue
                x = c * CELL - ox
                dry_below = not solid[k + width] and amount[k + width] < VISIBLE
                if gap or dry_below or self.falling.get(k, 0) > 2:
                    overlay.fill(self._pouring, (x, y, CELL, CELL))
                elif d > 0:
                    color = self._shades[min(d, SHADES - 1)]
                    if run and run[1] == c and run[2] == color:
                        run = (run[0], c + 1, color)
                    else:
                        self._fill_run(overlay, run, ox, y)
                        run = (c, c + 1, color)
                else:
                    self._draw_surface_cell(overlay, k, a, x, y)
            self._fill_run(overlay, run, ox, y)
            if depth and r >= r0:
                left, right = min(depth), max(depth) + 1
                area = pygame.Rect(left * CELL - ox, y - 2, (right - left) * CELL, CELL + 2)
                drawn = area if drawn is None else drawn.union(area)

        if drawn:
            drawn.inflate_ip(TILE_CORNER_RADIUS * 2, TILE_CORNER_RADIUS * 2)  # room to reach into the tiles
            self._cover_edges(overlay, drawn, ox, oy)
            drawn = drawn.clip(overlay.get_rect())
            surface.blit(overlay, drawn, drawn)
            overlay.fill((0, 0, 0, 0), drawn)  # ready for the next frame

    def erase_uncovered(self, image: pygame.Surface, left: int, top: int):
        """Clear the parts of `image` that have none of this liquid over them, with its top left
        corner at world position (left, top)."""
        width, height = self.width, len(self.amount) // self.width
        area = image.get_bounding_rect().move(left, top)
        for r in range(area.top // CELL, (area.bottom - 1) // CELL + 1):
            for c in range(area.left // CELL, (area.right - 1) // CELL + 1):
                if not (0 <= r < height and 0 <= c < width and self.amount[r * width + c] >= VISIBLE):
                    image.fill((0, 0, 0, 0), (c * CELL - left, r * CELL - top, CELL, CELL))

    def _limit_depth(self, depth: dict, first: int):
        """Make each cell of a row at most one deeper than the cells beside it, counting open air as
        the surface. Depth then grows inward from every open side, so a fall isn't dark all the way
        down, nor is the pool under it. `depth` is by column; `first` is the row's first cell."""
        columns = sorted(depth)
        for step, order in ((-1, columns), (1, columns[::-1])):
            for c in order:
                beside = depth.get(c + step)
                if beside is None:
                    if self.solid[first + c + step]:
                        continue
                    beside = -1
                depth[c] = min(depth[c], beside + 1)

    def _depth_under_ceiling(self, k: int, c: int, above: dict) -> int:
        """Depth for a cell right under solid tiles: that of the nearest open liquid along its
        row, if that stands higher than the ceiling. 0 if not."""
        for step in (-1, 1):
            for i in range(1, CEILING_SEARCH + 1):
                n = k + step * i
                if self.solid[n] or self.amount[n] < PRESSED:
                    break
                if not self.solid[n - self.width]:
                    if c + step * i in above:
                        return above[c + step * i] + 1
                    break
        return 0

    def _cover_edges(self, overlay, drawn: pygame.Rect, ox: int, oy: int):
        """Carry the liquid up to the terrain itself. Tile art has a dark rim along open faces and
        rounds off corners that stick out, which both look like a gap next to liquid. This repeats
        the liquid beside them over the rim and into the corner. Grass has no rim, so it's left alone."""
        level = self.level

        def solid(c, r):  # as in the tile art, tiles keep their edges beside TNT
            return level.get(c, r) in TILE_TYPES

        for row in range((drawn.top + oy) // TILE, (drawn.bottom - 1 + oy) // TILE + 1):
            for col in range((drawn.left + ox) // TILE, (drawn.right - 1 + ox) // TILE + 1):
                tile = level.get(col, row)
                if tile not in TILE_TYPES:
                    continue
                open_x = [side for side in (-1, 1) if not solid(col + side, row)]
                open_y = [side for side in (-1, 1) if not solid(col, row + side)]
                if not open_x and not open_y:
                    continue
                radius = METAL_CORNER_RADIUS if tile == METAL else TILE_CORNER_RADIUS
                grassy = level.flora[row][col] & FLORA_TOP_MASK == GRASS
                left, top = col * TILE - ox, row * TILE - oy

                def trim(dx, dy, beside_open):
                    """Length at one end of a face with no straight rim: a rounded corner or a fillet."""
                    if beside_open:
                        return radius
                    return TILE_FILLET_RADIUS if solid(col + dx, row + dy) else 0

                for dy in open_y:
                    if dy < 0 and grassy:
                        continue
                    lo, hi = trim(-1, dy, -1 in open_x), trim(1, dy, 1 in open_x)
                    y = top if dy < 0 else top + TILE - TILE_OUTLINE
                    self._repeat(overlay, pygame.Rect(left + lo, y, TILE - lo - hi, TILE_OUTLINE), 0, dy)
                for dx in open_x:
                    lo, hi = trim(dx, -1, -1 in open_y), trim(dx, 1, 1 in open_y)
                    x = left if dx < 0 else left + TILE - TILE_OUTLINE
                    self._repeat(overlay, pygame.Rect(x, top + lo, TILE_OUTLINE, TILE - lo - hi), dx, 0)
                    for dy in open_y:
                        self._fill_corner(overlay, col, row, dx, dy, left, top,
                                          _corner_cuts(radius, 0 if dy < 0 and grassy else TILE_OUTLINE))

    @staticmethod
    def _repeat(overlay, area: pygame.Rect, dx: int, dy: int):
        """Copy the strip of liquid next to `area`, on its (dx, dy) side, into it."""
        overlay.blit(overlay, area, area.move(dx * TILE_OUTLINE, dy * TILE_OUTLINE), pygame.BLEND_RGBA_MAX)

    def _fill_corner(self, overlay, col, row, dx, dy, left, top, cuts):
        """Fill a rounded corner, row by row, with the pixel beside it. `cuts` has each row's width.
        With TNT beside it, it's filled column by column with the pixel above or below instead."""
        if self._block_in(col + dx, row):
            y = top - 1 if dy < 0 else top + TILE
            if 0 <= y < overlay.get_height():
                for i, cut in enumerate(cuts):  # a corner is symmetric, so its rows serve as columns
                    x = left + i if dx < 0 else left + TILE - 1 - i
                    if 0 <= x < overlay.get_width():
                        color = overlay.get_at((x, y))
                        if color.a:
                            overlay.fill(color, (x, top if dy < 0 else top + TILE - cut, 1, cut))
            return
        beside = left - 1 if dx < 0 else left + TILE
        if not 0 <= beside < overlay.get_width():
            return
        if dy > 0 and not self._block_in(col, row + 1):  # liquid falling past a bottom corner doesn't cling to it
            under = (row + 1) * N * self.width + col * N + (0 if dx < 0 else N - 1)
            if self.amount[under] < VISIBLE:
                return
        for i, cut in enumerate(cuts):
            y = top + i if dy < 0 else top + TILE - 1 - i
            if 0 <= y < overlay.get_height():
                color = overlay.get_at((beside, y))
                if color.a:
                    overlay.fill(color, (left if dx < 0 else left + TILE - cut, y, cut, 1))

    def _block_in(self, col: int, row: int) -> bool:
        """TNT is in a cell, or a block still sliding out of it."""
        level = self.level
        return level.get(col, row) == TNT or level.cell_rect(col, row).collidelist(level.sliding) != -1

    @staticmethod
    def _fill_run(overlay, run, ox: int, y: int):
        if run:
            overlay.fill(run[2], (run[0] * CELL - ox, y, (run[1] - run[0]) * CELL, CELL))

    def _draw_surface_cell(self, overlay, k: int, a: float, x: int, y: int):
        """A cell with nothing above it: its top slopes to meet its neighbours', with a bright
        line along it. Open pools also ripple gently."""
        amount, width = self.amount, self.width

        def edge(n):
            if self.solid[n]:
                return a
            return 1.0 if amount[n - width] >= VISIBLE else (a + amount[n]) / 2

        column = k % width
        bottom = y + CELL
        tops = []
        for n, side in ((k - 1, column), (k + 1, column + 1)):
            top = bottom - edge(n) * CELL
            if amount[k + width] >= FULL:
                top += math.sin(self.time * 2.2 + side * 0.55)
            tops.append(round(min(top, bottom - 1)))
        left, right = tops
        end = x + CELL - 1
        pygame.draw.polygon(overlay, self._shades[0], ((x, left), (end, right), (end, bottom - 1), (x, bottom - 1)))
        pygame.draw.line(overlay, self.kind.surface_color, (x, left), (end, right), 2)


def contacts(water: Liquid, lava: Liquid) -> list[tuple[int, int]]:
    """(water cell, lava cell) for each place the two touch or overlap, near anything that just
    moved. One lying on top of the other touches it only once the lower cell is full: until then
    there's a gap, and it drops in."""
    wet, hot, width = water.amount, lava.amount, water.width
    pairs = set()
    for k in water.touched | lava.touched:
        for a, b, mine_is_water in ((wet, hot, True), (hot, wet, False)):
            if a[k] <= 0:
                continue
            for n in (k, k - 1, k + 1, k - width, k + width):
                if b[n] <= 0 or (n == k - width and a[k] < FULL) or (n == k + width and b[n] < FULL):
                    continue
                pairs.add((k, n) if mine_is_water else (n, k))
    return sorted(pairs)


@functools.cache
def _corner_cuts(radius: int, rim: int) -> tuple[int, ...]:
    """Pixels open in each row of a rounded corner, outermost row first, counting `rim` px of the
    tile's outline as open too (matches TileArt._solid)."""
    return tuple(sum(math.hypot(x + 0.5 - radius, y + 0.5 - radius) > radius - rim for x in range(radius))
                 for y in range(radius))
