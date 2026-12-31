"""Tile pictures, built lazily and cached by a key that Level works out per cell.

A solid tile's look depends on which of its 8 neighbours are open: sides that face open space
get a dark rim, corners that stick out into open space are rounded off, and the top face can
carry grass or moss. An open cell draws the cave backdrop plus whatever reaches into it from
its neighbours: fillets (curved fill-ins where a floor meets a wall), grass blades poking up
from the tile below and vines hanging from the tile above.

Everything here is cosmetic: collision still uses whole square tiles.
"""

import math
import random

import pygame

from .settings import (
    CAVE_BG, METAL_CORNER_RADIUS, TILE, TILE_CORNER_RADIUS, TILE_FILLET_RADIUS, TILE_OUTLINE,
)
from .tiles import COPPER, CRYSTAL, DIRT, EMPTY, GOLD, GRASS, METAL, MOSS, STONE, TILE_TYPES, WOOD

# Neighbour bits in a solid tile's mask (set = that neighbour is solid)
N, S, W, E, NW, NE, SW, SE = (1 << i for i in range(8))
NEIGHBOURS = ((0, -1, N), (0, 1, S), (-1, 0, W), (1, 0, E),
              (-1, -1, NW), (1, -1, NE), (-1, 1, SW), (1, 1, SE))

BASE_VARIANTS = 3   # texture variations per destructible tile type
EMPTY_VARIANTS = 4  # backdrop variations (also pick grass and vine layouts)

RIM = {DIRT: (82, 54, 32), STONE: (70, 70, 80), WOOD: (69, 48, 30), METAL: (56, 64, 80)}
HIGHLIGHT = {DIRT: (162, 118, 80), STONE: (150, 150, 160), WOOD: (176, 148, 111), METAL: (206, 218, 234)}

GRASS_LIGHT, GRASS_MID, GRASS_DARK = (128, 196, 72), (82, 152, 52), (48, 104, 40)
MOSS_LIGHT, MOSS_MID, MOSS_DARK = (118, 156, 80), (84, 124, 60), (58, 92, 46)
VINE, VINE_DARK, LEAF = (66, 132, 50), (40, 88, 36), (102, 174, 66)

ORE_COLORS = {  # base, light, dark
    COPPER: ((196, 116, 64), (240, 172, 112), (116, 62, 36)),
    GOLD: ((232, 190, 56), (255, 244, 160), (150, 108, 28)),
    CRYSTAL: ((168, 108, 232), (230, 200, 255), (88, 48, 140)),
}


class TileArt:
    def __init__(self):
        self.base = {t: [_base_texture(t, v) for v in range(BASE_VARIANTS)] for t in TILE_TYPES}
        self.backdrop = [_backdrop(v) for v in range(EMPTY_VARIANTS)]
        self.cache = {}

    def get(self, key) -> pygame.Surface:
        surf = self.cache.get(key)
        if surf is None:
            surf = self.cache[key] = self._empty(*key[1:]) if key[0] == EMPTY else self._solid(*key)
        return surf

    # ------------------------------------------------------------ solid tiles
    def _solid(self, tile, variant, ore, mask, top_flora):
        surf = self.base[tile][variant].copy()
        if ore:
            _draw_ore(surf, ore, variant)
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
        for _ in range(14):
            shade = rng.choice(((110, 74, 46), (156, 112, 74)))
            surf.fill(shade, (rng.randrange(TILE - 3), rng.randrange(TILE - 3), 3, 3))
        for _ in range(rng.randint(0, 2)):  # a pebble or two
            x, y = rng.randrange(5, TILE - 5), rng.randrange(5, TILE - 5)
            pygame.draw.ellipse(surf, (112, 100, 92), (x - 3, y - 2, 6, 4))
            surf.set_at((x - 1, y - 1), (150, 140, 130))
        pygame.draw.rect(surf, (100, 68, 42), surf.get_rect(), 1)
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
