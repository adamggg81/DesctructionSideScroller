"""Tile pictures, built lazily and cached by a key that Level works out per cell.

A solid tile's look depends on which of its 8 neighbours are open: sides that face open space
get a dark rim, corners that stick out into open space are rounded off, and the top face can
carry grass or moss. An open cell draws the cave backdrop plus whatever reaches into it from
its neighbours: fillets (curved fill-ins where a floor meets a wall), grass blades poking up
from the tile below and vines hanging from the tile above.

Buried details (fossils, rocks, soil bands) are bigger pictures cut into tiles, drawn under the rims
so that digging into one breaks it off cleanly.

Roots and ivy span several tiles. Level says where each strand crosses a tile's edges, and they're
drawn over a copy of the plain picture, so the slow per-pixel work isn't repeated for every strand.

Everything here is cosmetic: collision still uses whole square tiles.
"""

import math
import random
from dataclasses import dataclass
from typing import Callable

import pygame

from .settings import (
    CAVE_BG, METAL_CORNER_RADIUS, TILE, TILE_CORNER_RADIUS, TILE_FILLET_RADIUS, TILE_OUTLINE,
)
from .tiles import COPPER, CRYSTAL, DIRT, EMPTY, GOLD, GRASS, METAL, MOSS, STONE, TILE_TYPES, WOOD

# Neighbour bits in a solid tile's mask (set = that neighbour is solid)
N, S, W, E, NW, NE, SW, SE = (1 << i for i in range(8))
NEIGHBOURS = ((0, -1, N), (0, 1, S), (-1, 0, W), (1, 0, E),
              (-1, -1, NW), (1, -1, NE), (-1, 1, SW), (1, 1, SE))

GROWTH_VARIANTS = 4           # root and ivy shape variations
ROOT_CROSSINGS = (11, 16, 21)  # px along a tile's edge where a root can cross it
IVY_DEPTH = 4                 # px inside the tile's face that ivy stems run

BASE_VARIANTS = 3   # texture variations per destructible tile type...
DIRT_VARIANTS = 10  # ...except dirt, which there's the most of
# The dirt textures to pick from. Ordinary ones (0-4) come up more, as the others are easier to spot repeating
DIRT_PICKS = (0, 1, 2, 3, 4) * 3 + (5, 6, 7, 8, 9)
EMPTY_VARIANTS = 4  # backdrop variations (also pick grass and vine layouts)

RIM = {DIRT: (82, 54, 32), STONE: (70, 70, 80), WOOD: (69, 48, 30), METAL: (56, 64, 80)}
HIGHLIGHT = {DIRT: (162, 118, 80), STONE: (150, 150, 160), WOOD: (176, 148, 111), METAL: (206, 218, 234)}

GRASS_LIGHT, GRASS_MID, GRASS_DARK = (128, 196, 72), (82, 152, 52), (48, 104, 40)
MOSS_LIGHT, MOSS_MID, MOSS_DARK = (118, 156, 80), (84, 124, 60), (58, 92, 46)
VINE, VINE_DARK, LEAF = (66, 132, 50), (40, 88, 36), (102, 174, 66)
ROOT, ROOT_LIGHT, ROOT_DARK = (112, 76, 46), (146, 106, 70), (70, 46, 28)
BONE, BONE_LIGHT, BONE_DARK = (184, 158, 120), (206, 184, 146), (92, 62, 40)
ROCK, ROCK_LIGHT, ROCK_DARK = (112, 94, 80), (138, 120, 104), (78, 58, 44)
SOIL_BAND = (84, 54, 34, 120)

ORE_COLORS = {  # base, light, dark
    COPPER: ((196, 116, 64), (240, 172, 112), (116, 62, 36)),
    GOLD: ((232, 190, 56), (255, 244, 160), (150, 108, 28)),
    CRYSTAL: ((168, 108, 232), (230, 200, 255), (88, 48, 140)),
}


class TileArt:
    def __init__(self):
        self.base = {t: [_base_texture(t, v) for v in range(DIRT_VARIANTS if t == DIRT else BASE_VARIANTS)] for t in TILE_TYPES}
        self.backdrop = [_backdrop(v) for v in range(EMPTY_VARIANTS)]
        self.buried = [_buried_pictures(detail, i) for i, detail in enumerate(BURIED)]
        self.cache = {}

    def get(self, key) -> pygame.Surface:
        surf = self.cache.get(key)
        if surf is None:
            *plain, growth = key
            if growth:
                surf = self.get((*plain, ())).copy()
                _draw_growth(surf, growth, key[0] == EMPTY, key[0] != EMPTY and key[4])
            else:
                surf = self._empty(*plain[1:]) if key[0] == EMPTY else self._solid(*plain)
            self.cache[key] = surf
        return surf

    # ------------------------------------------------------------ solid tiles
    def _solid(self, tile, variant, ore, mask, top_flora, buried):
        surf = self.base[tile][variant].copy()
        if ore:
            _draw_ore(surf, ore, variant)
        if buried:
            kind, mirrored, col, row = buried
            surf.blit(self.buried[kind][mirrored], (0, 0), (col * TILE, row * TILE, TILE, TILE))
        if mask == 0xFF:
            return surf

        def solid(bit):
            return bool(mask & bit)

        open_n, open_s, open_w, open_e = (not solid(b) for b in (N, S, W, E))
        radius = METAL_CORNER_RADIUS if tile == METAL else TILE_CORNER_RADIUS
        # (center, is it a top corner) for each rounded corner
        corners = []
        for open_a, open_b, cx, cy, top in ((open_n, open_w, radius, radius, True),
                                            (open_n, open_e, TILE - radius, radius, True),
                                            (open_s, open_w, radius, TILE - radius, False),
                                            (open_s, open_e, TILE - radius, TILE - radius, False)):
            if open_a and open_b:
                corners.append((cx, cy, top))

        # A rim stops short where a fillet in the open neighbour carries the edge round the corner
        r = TILE_FILLET_RADIUS

        def span(side_open, lo_ok, hi_ok):
            return side_open, (r if lo_ok else 0), (TILE - r if hi_ok else TILE)

        rim_n = span(open_n, solid(NW) and solid(W), solid(NE) and solid(E))
        rim_s = span(open_s, solid(SW) and solid(W), solid(SE) and solid(E))
        rim_w = span(open_w, solid(NW) and solid(N), solid(SW) and solid(S))
        rim_e = span(open_e, solid(NE) and solid(N), solid(SE) and solid(S))

        rng = random.Random(variant * 31 + top_flora)
        depth = [0] * TILE  # foliage depth per column
        if top_flora == GRASS:
            depth = [rng.uniform(4, 7) for _ in range(TILE)]
        elif top_flora == MOSS:
            depth, patch = [], rng.uniform(2, 4)
            for _ in range(TILE):
                if rng.random() < 0.12:
                    patch = 0 if patch and rng.random() < 0.4 else rng.uniform(2, 4)
                depth.append(patch)
        light, mid, dark = (GRASS_LIGHT, GRASS_MID, GRASS_DARK) if top_flora == GRASS else (
            MOSS_LIGHT, MOSS_MID, MOSS_DARK)

        bg = self.backdrop[variant % EMPTY_VARIANTS]
        rim, highlight = RIM[tile], HIGHLIGHT[tile]
        inf = float("inf")
        for y in range(TILE):
            py = y + 0.5
            for x in range(TILE):
                px = x + 0.5
                d = d_top = inf
                in_corner = False
                for cx, cy, top in corners:
                    if (px < cx if cx < TILE / 2 else px > cx) and (py < cy if cy < TILE / 2 else py > cy):
                        in_corner = True
                        d = radius - math.hypot(px - cx, py - cy)
                        if top:
                            d_top = d
                        break
                if in_corner and d < 0:
                    surf.set_at((x, y), bg.get_at((x, y)))
                    continue
                if not in_corner:
                    rim_d = inf
                    for (is_open, lo, hi), dist, along in ((rim_n, py, px), (rim_s, TILE - py, px),
                                                           (rim_w, px, py), (rim_e, TILE - px, py)):
                        if is_open and lo <= along <= hi:
                            rim_d = min(rim_d, dist)
                    d = rim_d
                    if open_n:
                        d_top = py
                if top_flora and d_top < depth[x]:
                    color = light if d_top < 1.5 else dark if d_top > depth[x] - 1.2 else mid
                    surf.set_at((x, y), color)
                elif d < TILE_OUTLINE:
                    surf.set_at((x, y), rim)
                elif d_top < TILE_OUTLINE + 1.5 and d_top == d:
                    surf.set_at((x, y), highlight)
        return surf

    # ------------------------------------------------------------- open cells
    def _empty(self, variant, fillets, grass_below, blade_trim, vine_above):
        surf = self.backdrop[variant].copy()
        rng = random.Random(variant * 7 + grass_below)
        if grass_below:
            trim_left, trim_right = blade_trim
            lo = TILE_CORNER_RADIUS * 0.7 if trim_left else 0
            hi = TILE - TILE_CORNER_RADIUS * 0.7 if trim_right else TILE
            if grass_below == GRASS:
                for x in range(1, TILE, 2):
                    if lo <= x <= hi and rng.random() < 0.8:
                        h = rng.randint(2, 7)
                        lean = rng.choice((-1, 0, 0, 1))
                        color = rng.choice((GRASS_LIGHT, GRASS_MID, GRASS_MID))
                        pygame.draw.line(surf, color, (x, TILE - 1), (x + lean, TILE - h))
            else:  # moss: a few soft bumps
                for _ in range(rng.randint(2, 4)):
                    x = rng.uniform(lo + 2, hi - 2)
                    pygame.draw.ellipse(surf, MOSS_MID, (x - 3, TILE - 3, 6, 4))

        # Fillets go over the grass blades. On a grassy floor the bottom ones are grassy slopes.
        r = TILE_FILLET_RADIUS
        for i, (tile, cx, cy) in enumerate(zip(fillets, (r, TILE - r, r, TILE - r), (r, r, TILE - r, TILE - r))):
            if not tile:
                continue
            x0 = 0 if cx < TILE / 2 else TILE - r
            y0 = 0 if cy < TILE / 2 else TILE - r
            grassy = i >= 2 and grass_below
            if grassy:
                light, mid, _ = (GRASS_LIGHT, GRASS_MID, GRASS_DARK) if grass_below == GRASS else (
                    MOSS_LIGHT, MOSS_MID, MOSS_DARK)
            texture = self.base[tile][0]
            for y in range(y0, y0 + r):
                for x in range(x0, x0 + r):
                    dist = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                    if dist <= r:
                        continue
                    if grassy:
                        color = light if dist - r < 1.5 else mid
                    else:
                        color = RIM[tile] if dist - r < TILE_OUTLINE else texture.get_at((x, y))
                    surf.set_at((x, y), color)

        if vine_above:
            _draw_vine(surf, rng, variant)
        return surf


# ------------------------------------------------------------------ painting
def _base_texture(tile, variant) -> pygame.Surface:
    rng = random.Random(tile * 100 + variant)
    surf = pygame.Surface((TILE, TILE))
    if tile == DIRT:
        surf.fill(TILE_TYPES[DIRT].color)
        # Variants 0-4 are ordinary dirt, from speckled to nearly bare. The rest each have something extra.
        for _ in range(6 if variant in (3, 4) else 14):
            shade = rng.choice(((110, 74, 46), (156, 112, 74)))
            surf.fill(shade, (rng.randrange(TILE - 3), rng.randrange(TILE - 3), 3, 3))
        pebbles = rng.randint(0, 2)
        if variant == 5:  # gravel
            pebbles = 9
        elif variant == 6:  # clods of darker soil
            for _ in range(3):
                x, y, w = rng.randrange(6, TILE - 8), rng.randrange(6, TILE - 7), rng.randint(8, 12)
                pygame.draw.ellipse(surf, (116, 78, 48), (x - w // 2 + 2, y - 3, w, 7))
                pygame.draw.ellipse(surf, (124, 84, 52), (x - w // 2 + 3, y - 3, w - 3, 4))
        elif variant == 7:  # a dry crack
            x, y = rng.randint(6, 9), rng.randint(10, 22)
            points = [(x, y)]
            for _ in range(4):
                points.append((points[-1][0] + 4, max(4, min(TILE - 5, points[-1][1] + rng.randint(-4, 4)))))
            fork = points[2]
            pygame.draw.lines(surf, (92, 62, 38), False, points)
            pygame.draw.line(surf, (92, 62, 38), fork, (fork[0] + 3, fork[1] + (6 if fork[1] < TILE / 2 else -6)))
        elif variant == 8:  # sandy flecks
            for _ in range(34):
                spot = rng.gauss(TILE / 2, 6), rng.gauss(TILE / 2, 5)
                if all(1 <= v < TILE - 2 for v in spot):
                    surf.fill((170, 130, 88), (*spot, rng.randint(1, 2), 1))
        elif variant == 9:  # one bigger stone
            x, y = rng.randrange(10, TILE - 10), rng.randrange(10, TILE - 10)
            pygame.draw.ellipse(surf, (88, 62, 42), (x - 6, y - 4, 13, 10))
            pygame.draw.ellipse(surf, (118, 102, 90), (x - 6, y - 4, 12, 8))
            pygame.draw.ellipse(surf, (144, 128, 114), (x - 4, y - 3, 6, 3))
        for _ in range(pebbles):
            x, y = rng.randrange(5, TILE - 5), rng.randrange(5, TILE - 5)
            pygame.draw.ellipse(surf, (112, 100, 92), (x - 3, y - 2, 6, 4))
            surf.set_at((x - 1, y - 1), (150, 140, 130))
    elif tile == STONE:
        surf.fill(TILE_TYPES[STONE].color)
        for _ in range(4):
            surf.fill((136, 136, 146), (rng.randrange(TILE - 8), rng.randrange(TILE - 6), 8, 5))
        for _ in range(2):  # cracks
            x, y = rng.randrange(4, TILE - 12), rng.randrange(4, TILE - 8)
            pygame.draw.line(surf, (88, 88, 96), (x, y), (x + rng.randint(6, 10), y + rng.randint(-6, 6)), 2)
        pygame.draw.rect(surf, (90, 90, 98), surf.get_rect(), 1)
    elif tile == WOOD:  # two planks, each with grain, a nail at both ends and sometimes a knot
        height = TILE // 2
        for top in (0, height):
            shade = rng.randint(-8, 8)
            surf.fill([c + shade for c in TILE_TYPES[WOOD].color], (0, top, TILE, height))
            pygame.draw.line(surf, (165, 137, 102), (0, top), (TILE - 1, top))
            for y in (top + 4, top + 8, top + 11):  # grain
                x = rng.randrange(0, 10)
                while x < TILE:
                    length = rng.randint(6, 14)
                    pygame.draw.line(surf, (118, 91, 63), (x, y), (min(x + length, TILE - 1), y))
                    x += length + rng.randint(3, 8)
            if rng.random() < 0.4:
                x = rng.randrange(9, TILE - 9)
                pygame.draw.ellipse(surf, (90, 66, 44), (x - 4, top + 5, 8, 6))
                pygame.draw.ellipse(surf, (123, 95, 67), (x - 2, top + 7, 4, 2))
            for x in (3, TILE - 5):
                surf.fill((66, 51, 39), (x, top + 7, 2, 2))
            pygame.draw.line(surf, (79, 57, 38), (0, top + height - 1), (TILE - 1, top + height - 1))
        pygame.draw.line(surf, (79, 57, 38), (TILE - 1, 0), (TILE - 1, TILE - 1))
    else:  # metal: bevelled steel plate with rivets, so it's obviously unbreakable
        surf.fill((122, 138, 158))
        pygame.draw.line(surf, (196, 210, 228), (0, 0), (TILE - 1, 0), 2)
        pygame.draw.line(surf, (196, 210, 228), (0, 0), (0, TILE - 1), 2)
        pygame.draw.line(surf, (66, 76, 92), (0, TILE - 1), (TILE - 1, TILE - 1), 2)
        pygame.draw.line(surf, (66, 76, 92), (TILE - 1, 0), (TILE - 1, TILE - 1), 2)
        pygame.draw.line(surf, (150, 166, 186), (8, TILE - 8), (TILE - 8, 8), 3)
        for x, y in ((6, 6), (TILE - 7, 6), (6, TILE - 7), (TILE - 7, TILE - 7)):
            pygame.draw.circle(surf, (70, 80, 96), (x, y), 3)
            pygame.draw.circle(surf, (210, 220, 235), (x - 1, y - 1), 1)
    return surf


def _backdrop(variant) -> pygame.Surface:
    rng = random.Random(1000 + variant)
    surf = pygame.Surface((TILE, TILE))
    surf.fill(CAVE_BG)
    for _ in range(6):
        shade = rng.choice(((34, 24, 20), (52, 38, 30)))
        surf.fill(shade, (rng.randrange(TILE - 4), rng.randrange(TILE - 4), 4, 3))
    return surf


def _draw_ore(surf, ore, variant):
    base, light, dark = ORE_COLORS[ore]
    rng = random.Random(ore * 10 + variant)
    if ore == CRYSTAL:
        for _ in range(rng.randint(2, 3)):  # shards: long thin diamonds
            cx, cy = rng.uniform(10, TILE - 10), rng.uniform(12, TILE - 9)
            angle = rng.uniform(-0.8, 0.8) - math.pi / 2
            length, width = rng.uniform(5, 8), rng.uniform(2, 3)
            dx, dy = math.cos(angle), math.sin(angle)
            pts = [(cx + dx * length, cy + dy * length), (cx - dy * width, cy + dx * width),
                   (cx - dx * length * 0.5, cy - dy * length * 0.5), (cx + dy * width, cy - dx * width)]
            pygame.draw.polygon(surf, base, pts)
            pygame.draw.polygon(surf, dark, pts, 1)
            pygame.draw.line(surf, light, (cx, cy), pts[0])
    else:
        for _ in range(rng.randint(3, 5)):  # nuggets
            x, y = rng.randrange(6, TILE - 6), rng.randrange(6, TILE - 6)
            size = rng.randint(2, 3)
            pygame.draw.circle(surf, dark, (x, y), size + 1)
            pygame.draw.circle(surf, base, (x, y), size)
            surf.set_at((x - 1, y - 1), light)


def _draw_vine(surf, rng, variant):
    x0 = 5 + variant * 6 + rng.randint(0, 4)
    length = rng.randint(12, TILE - 2)
    phase = rng.uniform(0, math.tau)
    points = [(x0 + math.sin(phase + y * 0.35) * 2, y) for y in range(length)]
    pygame.draw.lines(surf, VINE_DARK, False, [(x + 1, y) for x, y in points], 1)
    pygame.draw.lines(surf, VINE, False, points, 1)
    for y in range(4, length, 6):  # leaves alternate sides
        x = points[y][0]
        side = 1 if (y // 6) % 2 else -1
        pygame.draw.ellipse(surf, LEAF, (x + (1 if side > 0 else -5), y - 1, 4, 3))


# ------------------------------------------------------------ roots and ivy
def _draw_growth(surf, growth, is_open, under_grass):
    variant, roots, ivy = growth
    rng = random.Random(variant)
    if is_open:
        for root in roots:
            _draw_root_stub(surf, rng, *root)
    elif roots:
        _draw_roots(surf, rng, roots, under_grass)
    for side, lo, hi, v in ivy:
        _draw_ivy(surf, is_open, side, lo, hi, v)


def _edge_point(side, along):
    """Where a root crosses a side of the tile, and the direction into the tile from there."""
    return {N: ((along, 0), (0, 1)), S: ((along, TILE), (0, -1)),
            W: ((0, along), (1, 0)), E: ((TILE, along), (-1, 0))}[side]


def _curve(p0, d0, p1, d1, steps=14):
    """A smooth curve from p0, heading along d0, to p1, arriving from the d1 side."""
    a = (p0[0] + d0[0] * 12, p0[1] + d0[1] * 12)
    b = (p1[0] + d1[0] * 12, p1[1] + d1[1] * 12)
    points = []
    for i in range(steps + 1):
        t = i / steps
        k = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
        points.append(tuple(k[0] * p0[j] + k[1] * a[j] + k[2] * b[j] + k[3] * p1[j] for j in (0, 1)))
    return points


def _stroke(surf, points, w0, w1):
    """A root along `points`, its width going from w0 to w1, shaded below and lit on top."""
    def widths():
        for i, (x, y) in enumerate(points):
            yield x, y, w0 + (w1 - w0) * i / max(1, len(points) - 1)

    def blob(x, y, w, color):
        w = max(1, round(w))
        surf.fill(color, (math.floor(x - w / 2), math.floor(y - w / 2), w, w))

    dense = []
    spots = list(widths())
    for (x0, y0, a), (x1, y1, b) in zip(spots, spots[1:]):
        n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0))))
        dense += [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, a + (b - a) * i / n) for i in range(n + 1)]
    for x, y, w in dense:
        blob(x + 1, y + 1, w, ROOT_DARK)
    for x, y, w in dense:
        blob(x, y, w, ROOT)
    for x, y, w in dense:
        if w >= 2.5:
            blob(x - 1, y - 1, 1, ROOT_LIGHT)


def _draw_roots(surf, rng, roots, under_grass):
    def width(thick):
        return 4 if thick else 2

    ends = []
    for side, along, thick in roots:
        point, heading = _edge_point(side, along)
        if side == N and under_grass:
            point = (along, 6)  # starts below the grass
        ends.append((point, heading, width(thick)))
    p0, d0, w0 = ends[0]
    if len(ends) == 1:  # the tip
        p1 = (TILE / 2 + rng.uniform(-5, 5), TILE / 2 + rng.uniform(-2, 6))
        main, w1 = _curve(p0, d0, p1, (0, 0)), 1
    else:
        p1, d1, w1 = ends[1]
        main = _curve(p0, d0, p1, d1)
    for _ in range(rng.randint(1, 3)):  # hair roots
        x, y = main[rng.randrange(3, len(main) - 2)]
        side, length = rng.choice((-1, 1)), rng.uniform(5, 9)
        hair = [(x, y), (x + side * length * 0.6, y + length * 0.3), (x + side * length, y + length * 0.9)]
        _stroke(surf, hair, 1, 1)
    for point, heading, w in ends[2:]:  # side branches leave from the middle of the main root
        _stroke(surf, _curve(point, heading, main[len(main) // 2], (0, 0)), w, w)
    _stroke(surf, main, w0, w1)


def _draw_root_stub(surf, rng, side, along, thick):
    """The frayed end of a root that was dug through, sticking out into the open cell."""
    (x, y), (dx, dy) = _edge_point(side, along)
    for _ in range(3 if thick else 2):
        length, spread = rng.uniform(4, 9), rng.uniform(-3, 3)
        tip = (x + dx * length + dy * spread, y + dy * length + dx * spread + abs(dx) * 2)  # sideways ones droop
        _stroke(surf, [(x, y), (x + dx * length / 2, y + dy * length / 2), tip], 2 if thick else 1, 1)


def _draw_ivy(surf, is_open, side, lo, hi, variant):
    """Ivy along one face of a tile. The open cell outside that face draws the same strand, shifted over
    by a tile, so leaves can hang past the edge."""
    rng = random.Random(variant * 13 + side)
    start = 0 if lo else rng.randint(2, 5)
    end = TILE if hi else rng.randint(18, 26)
    sway = rng.choice((-1.5, 1.5))
    shift = TILE if is_open else 0

    def at(along, depth):  # depth: px inside the face, negative outside
        if side == W:
            return depth + shift, along
        if side == E:
            return TILE - 1 - depth - shift, along
        return along, TILE - 1 - depth - shift

    # Level with IVY_DEPTH at both ends of the tile, so strands meet
    stem = [at(t, IVY_DEPTH + sway * math.sin(t * math.tau / TILE)) for t in range(start, end + 1, 2)]
    pygame.draw.lines(surf, VINE_DARK, False, [(x + 1, y + 1) for x, y in stem], 1)
    pygame.draw.lines(surf, VINE, False, stem, 1)
    out = rng.choice((True, False))
    for t in range(4, TILE - 2, 5):  # clear of the tile's ends, where the next tile would cut leaves off
        if start <= t <= end:
            depth = IVY_DEPTH + (-rng.uniform(3, 6) if out else rng.uniform(2, 4))
            x, y = (round(v) for v in at(t, depth))
            color = rng.choice((LEAF, LEAF, VINE, GRASS_MID))
            pygame.draw.polygon(surf, VINE_DARK, [(x - 3, y - 1), (x, y - 3), (x + 3, y - 1), (x, y + 4)])
            pygame.draw.polygon(surf, color, [(x - 2, y - 1), (x, y - 2), (x + 2, y - 1), (x, y + 2)])
            out = not out


# --------------------------------------------------------- buried details
def _buried_pictures(detail, seed) -> tuple[pygame.Surface, pygame.Surface]:
    """A detail's whole picture, and its mirror image."""
    w, h = detail.size
    surf = pygame.Surface((w * TILE, h * TILE), pygame.SRCALPHA)
    detail.paint(surf, random.Random(5000 + seed))
    return surf, pygame.transform.flip(surf, True, False)


def _set_in_dirt(surf, color):
    """Put a dark outline behind everything painted so far, so it looks pressed into the dirt."""
    outline = pygame.mask.from_surface(surf).to_surface(setcolor=color, unsetcolor=(0, 0, 0, 0))
    painted = surf.copy()
    for offset in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
        surf.blit(outline, offset)
    surf.blit(painted, (0, 0))


def _paint_ammonite(surf, rng):
    cx, cy = surf.get_width() / 2, surf.get_height() / 2
    turns, steps = 2.6, 240
    for i in range(steps + 1):  # from the middle outwards, so each coil overlaps the one inside it
        t = i / steps
        angle, r = t * turns * math.tau, 2 + 17 * t
        x, y = cx + math.cos(angle) * r, cy + math.sin(angle) * r
        size = 1.5 + 3.5 * t
        pygame.draw.circle(surf, BONE, (x, y), size)
        if i % 8 == 0 and t > 0.25:  # ribs across the shell
            dx, dy = math.cos(angle), math.sin(angle)
            pygame.draw.line(surf, BONE_DARK, (x - dx * size * 0.5, y - dy * size * 0.5), (x + dx * size, y + dy * size))
    for i in range(0, steps, 2):  # the groove between the coils
        t = i / steps
        angle, r = t * turns * math.tau, 2 + 17 * t - (1.5 + 3.5 * t)
        if t > 0.35:
            surf.set_at((round(cx + math.cos(angle) * r), round(cy + math.sin(angle) * r)), BONE_DARK)
    _set_in_dirt(surf, BONE_DARK)


def _paint_skeleton(surf, rng):
    """A small long-tailed reptile lying on its side."""
    def spine(t):
        return 24 + t * 64, 24 - math.sin(t * math.pi * 1.3) * 7 + t * 8

    for i in range(6):  # ribs
        x, y = spine(0.14 + i * 0.07)
        length = (13, 17, 19, 18, 15, 10)[i]
        pygame.draw.lines(surf, BONE, False, [(x, y), (x + 3, y + length * 0.45), (x + 1, y + length * 0.8), (x - 3, y + length)], 2)
    for t, reach in ((0.1, -3), (0.62, 4)):  # legs
        x, y = spine(t)
        pygame.draw.lines(surf, BONE, False, [(x, y), (x + reach, y + 13), (x + reach - 5, y + 23)], 2)
        for toe in (-5, -2, 1):
            pygame.draw.line(surf, BONE, (x + reach - 5, y + 23), (x + reach - 5 + toe, y + 27))
    for i in range(17):  # vertebrae, smaller towards the tail
        t = i / 16
        x, y = spine(t)
        size = 4 if t < 0.6 else 3 if t < 0.85 else 2
        surf.fill(BONE_LIGHT if i % 2 else BONE, (round(x - size / 2), round(y - size / 2), size, size))
    pygame.draw.ellipse(surf, BONE, (11, 16, 16, 11))  # skull and jaws
    pygame.draw.polygon(surf, BONE, [(14, 18), (4, 24), (5, 27), (18, 26)])
    pygame.draw.line(surf, BONE, (8, 31), (21, 27), 2)
    _set_in_dirt(surf, BONE_DARK)
    pygame.draw.circle(surf, BONE_DARK, (18, 21), 2)


def _paint_bone(surf, rng):
    a, b = (14, 20), (50, 12)
    pygame.draw.line(surf, BONE, a, b, 5)
    for x, y, side in ((*a, -1), (*b, 1)):  # knobs at both ends
        pygame.draw.circle(surf, BONE, (x + side, y - 3), 4)
        pygame.draw.circle(surf, BONE, (x + side * 2, y + 3), 4)
    pygame.draw.line(surf, BONE_LIGHT, (a[0] + 4, a[1] - 3), (b[0] - 4, b[1] - 1))
    _set_in_dirt(surf, BONE_DARK)


def _paint_rocks(surf, rng):
    """A few rounded rocks, browner and rougher than stone tiles and smoother than boulders."""
    w, h = surf.get_size()
    big = h * 0.3
    spots = [(w * 0.42, h * 0.45, big), (w * 0.72, h * 0.64, big * 0.62), (w * 0.2, h * 0.74, big * 0.45),
             (w * 0.7, h * 0.25, big * 0.35)]
    for x, y, r in spots:
        points = [(x + math.cos(a) * r * 1.2 * k, y + math.sin(a) * r * 0.9 * k)
                  for i in range(9) for a, k in ((i * math.tau / 9, rng.uniform(0.85, 1.08)),)]
        pygame.draw.polygon(surf, ROCK, points)
        lit = [(x + (px - x) * 0.8, y + (py - y) * 0.8) for px, py in points[4:8]]  # upper left
        pygame.draw.lines(surf, ROCK_LIGHT, False, lit, 2)
        for _ in range(int(r / 3)):
            surf.fill(ROCK_DARK, (round(x + rng.uniform(-0.5, 0.6) * r), round(y + rng.uniform(-0.1, 0.5) * r), 2, 1))
    _set_in_dirt(surf, ROCK_DARK)


def _paint_band(surf, rng):
    """Wavy streaks of darker soil, thinning out at both ends."""
    w = surf.get_width()
    for middle, thickness, lo, hi in ((11, 8, 0.0, 0.85), (23, 5, 0.2, 1.0)):
        phase = rng.uniform(0, math.tau)
        for x in range(int(w * lo), int(w * hi)):
            t = (x - w * lo) / (w * (hi - lo))
            half = thickness / 2 * max(0.0, math.sin(t * math.pi)) ** 0.6 + rng.uniform(-0.5, 0.5)
            y = middle + math.sin(x * 0.06 + phase) * 3
            if half > 0.5:
                surf.fill(SOIL_BAND, (x, round(y - half), 1, round(half * 2)))


def _patch_spots(surf, rng, count, margin):
    """Random places in an oval patch, thickest in the middle."""
    w, h = surf.get_size()
    for _ in range(count):
        angle, reach = rng.uniform(0, math.tau), rng.random() ** 0.7
        yield (w / 2 + math.cos(angle) * reach * (w / 2 - margin), h / 2 + math.sin(angle) * reach * (h / 2 - margin))


def _paint_moss(surf, rng):
    """Soft tufts, shaded below and lit on top, with dirt showing through at the edges."""
    area = surf.get_width() * surf.get_height() / TILE ** 2
    tufts = [(x, y, rng.uniform(2, 4)) for x, y in _patch_spots(surf, rng, round(22 * area), 5)]
    for x, y, r in tufts:
        pygame.draw.circle(surf, MOSS_DARK, (x, y + 1), r)
    for x, y, r in tufts:
        pygame.draw.circle(surf, MOSS_MID, (x, y), r - 0.5)
    for x, y, r in tufts:
        surf.fill(MOSS_LIGHT, (round(x - r / 2), round(y - r / 2), rng.randint(1, 2), 1))


def _paint_clover(surf, rng):
    """Three-leafed clovers, and a white flower or two."""
    area = surf.get_width() * surf.get_height() / TILE ** 2
    spots = []
    for x, y in _patch_spots(surf, rng, round(60 * area), 6):
        if all(math.hypot(x - a, y - b) > 6 for a, b in spots):
            spots.append((round(x), round(y)))
    for x, y in spots:  # dark leaves underneath fill the patch out
        pygame.draw.circle(surf, GRASS_DARK, (x + 1, y + 2), 4)
    for i, (x, y) in enumerate(sorted(spots, key=lambda spot: spot[1])):
        color = rng.choice((GRASS_MID, GRASS_MID, (100, 172, 62)))
        for dx, dy in ((-2, 1), (2, 1), (0, -2)):
            pygame.draw.circle(surf, color, (x + dx, y + dy), 2)
        surf.set_at((x, y), GRASS_LIGHT)
        if i % 6 == 3:
            pygame.draw.circle(surf, (232, 232, 214), (x + 3, y - 3), 2)
            surf.set_at((x + 3, y - 3), (236, 206, 110))


@dataclass(frozen=True)
class BuriedDetail:
    size: tuple      # tiles wide, tiles high
    paint: Callable  # draws it on a transparent surface of that size
    weight: float    # how common it is next to the others
    keep_clear: bool = False  # thick vines go round it
    green: bool = False       # a moss or clover patch: these have their own amount and spacing


BURIED = (
    BuriedDetail((2, 2), _paint_ammonite, 1, keep_clear=True),
    BuriedDetail((3, 2), _paint_skeleton, 1.5, keep_clear=True),
    BuriedDetail((2, 1), _paint_bone, 1.3, keep_clear=True),
    BuriedDetail((2, 2), _paint_rocks, 1.5),
    BuriedDetail((3, 2), _paint_rocks, 1.5),
    BuriedDetail((4, 1), _paint_band, 2),
    BuriedDetail((5, 1), _paint_band, 2),
    BuriedDetail((1, 1), _paint_moss, 1, green=True),
    BuriedDetail((2, 1), _paint_moss, 1, green=True),
    BuriedDetail((2, 2), _paint_moss, 0.8, green=True),
    BuriedDetail((1, 1), _paint_clover, 1, green=True),
    BuriedDetail((2, 1), _paint_clover, 1, green=True),
    BuriedDetail((2, 2), _paint_clover, 0.6, green=True),
)
