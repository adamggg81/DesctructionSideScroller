"""Grid-based cave level: tile types, procedural generation, collision queries, drawing."""

import math
import random

import pygame

from .big_vines import BigVines
from .liquid import LAVA, WATER, Liquid, contacts
from .settings import (
    BURIED_DETAILS, BURIED_REPEAT_SPACING, BURIED_SPACING,
    CHASM_BRIDGE, CHASM_DEPTH, CHASM_LAVA_DIFFICULTY, CHASM_LIQUID_DEPTH, CHASM_POOL_SPACING, CHASM_SAFE_RADIUS,
    CHASM_SPACING, CHASM_WIDTH, CHASMS, DIFFICULTY, GOLD_SHARE, GRASS_CHANCE,
    GREEN_PATCHES, GREEN_REPEAT_SPACING, GREEN_SPACING, IVY_CHANCE, IVY_LENGTH, LAVA_POCKET_DEPTH, LAVA_POCKET_ROCK, LAVA_POCKET_WIDTH, LAVA_POCKETS_MAX,
    LAVA_POCKETS_MIN, LAVA_POOL_DEPTH,
    LAVA_POOL_SPACING, LAVA_POOL_WIDTH, LAVA_POOLS, LAVA_SAFE_RADIUS, LAVA_STONE_MIN,
    LEVEL_COLS, LEVEL_ROOMS_H, LEVEL_ROOMS_W, LEVEL_ROWS, MOSS_CHANCE, ORE_VEINS,
    ROOT_BRANCH_CHANCE, ROOT_CHANCE, ROOT_LENGTH,
    SPIKE_PIT_MAX_WIDTH, SPIKE_PITS, SPIKE_SAFE_RADIUS, SPIKE_SPACING, TILE, TNT_BURIED, TNT_ON_FLOOR,
    TNT_SAFE_RADIUS, TNT_SPACING, VINE_CHANCE, WATER_POOL_DEPTH, WATER_POOL_SPACING, WATER_POOL_WIDTH, WATER_POOLS,
    WATER_SAFE_RADIUS, WOOD_CLUMP_HEIGHT, WOOD_CLUMP_WIDTH, WOOD_PERCENT,
)
from .tile_art import (
    BASE_VARIANTS, BURIED, DIRT_PICKS, EMPTY_VARIANTS, GROWTH_VARIANTS, NEIGHBOURS, ROOT_CROSSINGS, E, N, S, TileArt, W,
)
from .tiles import (  # noqa: F401  (tile ids and TILE_TYPES are imported from here by other modules)
    COPPER, CRYSTAL, DIRT, EMPTY, FLORA_IVY_E, FLORA_IVY_S, FLORA_IVY_W, FLORA_TOP_MASK, FLORA_VINE, GOLD, GRASS, METAL, MOSS, NO_ORE, STONE,
    TILE_TYPES, TNT, WOOD, TileType,
)

# Generation shape, in tiles
TUNNEL_HEIGHT = 4      # side tunnels: room for a 2-tall player to hop 1-tile steps
STAIR_RISE = 2         # each staircase step is one full jump high
STAIR_HEADROOM = 5     # open rows above each step: 2 (player) + 2 (jump) + 1 spare
EXIT_W, EXIT_H = 2, 3  # exit door size, in tiles (wide, tall)
ROOT_THICK = 4         # a thick root's bits in Level.roots are the N, S, W, E side bits shifted by this
ROOT_STEPS = ((0, 1, S, N), (-1, 0, W, E), (1, 0, E, W))  # ways a root grows: step, side it leaves by, side it enters by
IVY_SIDES = ((FLORA_IVY_W, W, -1, 0), (FLORA_IVY_E, E, 1, 0), (FLORA_IVY_S, S, 0, 1))  # flag, side, step out of that side
PIT_HEADROOM = 3       # open rows above a spike pit or pool and its lips, so it can be jumped over


class Level:
    def __init__(self, seed: int | None = None, difficulty: int = DIFFICULTY):
        self.difficulty = difficulty
        self.seed = seed if seed is not None else random.randrange(1_000_000)
        self.cols = LEVEL_COLS
        self.rows = LEVEL_ROWS
        self.pixel_width = self.cols * TILE
        self.pixel_height = self.rows * TILE
        self.grid = [[DIRT] * self.cols for _ in range(self.rows)]
        self.spawn = pygame.Vector2()
        self.test_name = None      # set on hand-made test levels (see test_levels.py)
        self.ceiling_spikes = []   # test levels only; generated levels' are scattered by the game
        self.enemy_spawns = None   # test levels only: (marker letter, cell) for each enemy
        self.mole_tunnels = set()  # cells dug out by any mole: moles can cling above them, and hear you in them
        self._generate(random.Random(self.seed))
        self._decorate(random.Random(self.seed ^ 0x5EED))  # own stream: decoration never shifts the layout
        self._keys = [[None] * self.cols for _ in range(self.rows)]  # cached art key per cell
        self._art = _shared_art()
        self._fill_liquids()

    @classmethod
    def from_layout(cls, layout) -> "Level":
        """A hand-made test level from a parsed test_levels.Layout, instead of a generated one."""
        level = cls.__new__(cls)
        level.seed = 0
        level.test_name = layout.name
        level.grid = layout.grid
        level.rows, level.cols = len(layout.grid), len(layout.grid[0])
        level.pixel_width = level.cols * TILE
        level.pixel_height = level.rows * TILE
        col, row = layout.spawn
        level.spawn = pygame.Vector2(col * TILE, (row - 1) * TILE)
        level.exit_cell = layout.exit_cell
        level.spike_pits = layout.spike_pits
        level.ceiling_spikes = layout.ceiling_spikes
        level.tnt_cells = layout.tnt_cells
        level.boulder_spawns = layout.boulders
        level.chasms = []
        level.enemy_spawns = layout.enemies
        level.mole_tunnels = set()
        level.rooms, level.links, level.stair_steps = [], [], set()
        veins = ORE_VEINS * level.cols * level.rows // (LEVEL_COLS * LEVEL_ROWS)  # same density
        level.water_tiles = layout.water_tiles
        level.lava_tiles = layout.lava_tiles
        level._decorate(random.Random(0x5EED), veins)
        level._keys = [[None] * level.cols for _ in range(level.rows)]
        level._art = _shared_art()
        level._fill_liquids()
        return level

    def _fill_liquids(self):
        self.water = Liquid(self, WATER, self.water_tiles)
        self.lava = Liquid(self, LAVA, self.lava_tiles)
        # What gets simulated and drawn. Nothing creates lava later, so a level without any skips it
        self.liquids = (self.water, self.lava) if self.lava_tiles else (self.water,)

    def cool_lava(self, occupied: list[pygame.Rect]) -> list[tuple[int, int]]:
        """Turn lava to stone where it meets water, so the two never mix. The lava's whole tile
        becomes stone, using up any water in it too. A tile that something in `occupied` is in
        stays open: there, the lava touching the water just fizzles away.

        Returns the new stone tiles."""
        if self.lava not in self.liquids:
            return []
        water, lava, stone = self.water, self.lava, []
        for w, k in contacts(water, lava):
            wet, hot = water.amount[w], lava.amount[k]
            if wet <= 0 or hot <= 0:
                continue  # already used up by another contact
            if min(wet, hot) < LAVA_STONE_MIN:
                if wet < LAVA_STONE_MIN:
                    water.remove(w)
                if hot < LAVA_STONE_MIN:
                    lava.remove(k)
                continue
            cell = lava.tile_of(k)
            if self.cell_rect(*cell).collidelist(occupied) != -1:
                lava.remove(k)
                continue
            for liquid in self.liquids:
                liquid.remove_tile(*cell)
            self.set(*cell, STONE)
            self.mole_tunnels.discard(cell)
            stone.append(cell)
        return stone

    def liquid_depth(self, rect: pygame.Rect) -> float:
        """Px of water or lava, whichever is deeper, above the bottom of `rect`."""
        return max(liquid.sense(rect)[0] for liquid in self.liquids)

    # Live rects of TNT and boulders sliding between cells; the game keeps this current. A sliding
    # block's tile is already in the cell it's heading for, so this covers the part still behind.
    sliding: list[pygame.Rect] = []

    # ------------------------------------------------------------------ access
    def in_bounds(self, col: int, row: int) -> bool:
        return 0 <= col < self.cols and 0 <= row < self.rows

    def get(self, col: int, row: int) -> int:
        """Tile id at a cell. Outside the level counts as metal (an unbreakable wall)."""
        if not self.in_bounds(col, row):
            return METAL
        return self.grid[row][col]

    def set(self, col: int, row: int, tile: int, move_liquids: bool = True):
        """Change a tile. `move_liquids=False` leaves water and lava to the caller (see Liquid.block_moved)."""
        if self.in_bounds(col, row) and self.grid[row][col] != tile:
            self.grid[row][col] = tile
            if tile == EMPTY:
                self.ore[row][col] = self.flora[row][col] = self.roots[row][col] = 0
                self.buried[row][col] = None
                self.big_vines.cut(col, row)
            self._invalidate(col, row)
            if move_liquids:
                for liquid in self.liquids:
                    liquid.tile_changed(col, row)

    def clear_flora(self, col: int, row: int):
        """Remove the foliage on a tile, e.g. a vine that would hang over a ceiling spike."""
        if self.in_bounds(col, row) and self.flora[row][col]:
            self.flora[row][col] = 0
            self._invalidate(col, row)

    def _invalidate(self, col: int, row: int):
        """A cell's art depends on its 8 neighbours, so a change redraws the 3x3 around it."""
        for r in range(max(0, row - 1), min(self.rows, row + 2)):
            for c in range(max(0, col - 1), min(self.cols, col + 2)):
                self._keys[r][c] = None

    def is_solid(self, col: int, row: int) -> bool:
        return self.get(col, row) != EMPTY

    def can_stand(self, col: int, floor_row: int, height: int = 2) -> bool:
        """True if (col, floor_row) is solid with `height` open cells above it."""
        return self.is_solid(col, floor_row) and not any(
            self.is_solid(col, floor_row - k) for k in range(1, height + 1))

    def is_solid_at(self, x: float, y: float) -> bool:
        return self.is_solid(int(x // TILE), int(y // TILE))

    @staticmethod
    def cell_rect(col: int, row: int) -> pygame.Rect:
        return pygame.Rect(col * TILE, row * TILE, TILE, TILE)

    def solid_rects(self, rect: pygame.Rect) -> list[pygame.Rect]:
        """Rects of everything solid overlapping `rect`: cells, and blocks sliding between cells."""
        hits = []
        for row in range(rect.top // TILE, (rect.bottom - 1) // TILE + 1):
            for col in range(rect.left // TILE, (rect.right - 1) // TILE + 1):
                if self.is_solid(col, row):
                    hits.append(self.cell_rect(col, row))
        hits += [r for r in self.sliding if rect.colliderect(r)]
        return hits

    # -------------------------------------------------------------- generation
    def _generate(self, rng: random.Random):
        cols, rows, g = self.cols, self.rows, self.grid

        # 1. Solid rock: dirt with stone patches (more common deeper) and metal veins
        for _ in range(cols * rows // 80):
            y = rows * rng.random() ** 0.7
            self._fill_blob(rng.uniform(0, cols), y, rng.uniform(1.5, 4.0), STONE)
        for _ in range(cols * rows // 400):
            self._fill_blob(rng.uniform(0, cols), rng.uniform(0, rows), rng.uniform(0.8, 2.0), METAL)

        # 2. A lattice of cave rooms, roughly one per ROOM_SPACING. Each node is (center col, floor row).
        nx, ny = LEVEL_ROOMS_W, LEVEL_ROOMS_H
        cell_w, cell_h = cols / nx, rows / ny
        nodes = {}
        for i in range(nx):
            for j in range(ny):
                x = int((i + 0.5) * cell_w + rng.uniform(-0.2, 0.2) * cell_w)
                floor = int((j + 0.5) * cell_h + rng.uniform(-2, 3))
                nodes[(i, j)] = (x, floor)

        self.rooms = list(nodes.values())

        # 3. Random maze over the lattice so every room is reachable, plus a few loops
        edges = set()
        visited, stack = {(0, 0)}, [(0, 0)]
        while stack:
            i, j = stack[-1]
            options = [n for n in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1))
                       if n in nodes and n not in visited]
            if not options:
                stack.pop()
                continue
            nxt = rng.choice(options)
            edges.add(frozenset(((i, j), nxt)))
            visited.add(nxt)
            stack.append(nxt)
        for (i, j) in nodes:
            for n in ((i + 1, j), (i, j + 1)):
                if n in nodes and rng.random() < 0.2:
                    edges.add(frozenset(((i, j), n)))

        # 4. Carve in an order that keeps every passage walkable where they overlap:
        #    side caves, rooms, tunnels, then restore tunnel floors, then staircases last.
        for _ in range(cols * rows // 1500):
            x, y = rng.uniform(4, cols - 4), rng.uniform(4, rows - 4)
            angle = rng.uniform(0, math.tau)
            for _ in range(rng.randint(10, 30)):
                angle += rng.uniform(-0.5, 0.5)
                x += math.cos(angle)
                y += math.sin(angle) * 0.5
                self._fill_blob(x, y, rng.choice((1.0, 1.4)), EMPTY)

        for x, floor in nodes.values():
            self._carve_room(rng, x, floor)

        floors, stairs = [], []
        self.links = []  # (room a, room b, "tunnel" or "stairs"), handy for tests and later features
        for edge in sorted(edges, key=sorted):
            a, b = sorted(edge)  # left-then-right, or top-then-bottom
            if a[1] == b[1]:
                floors += self._carve_tunnel(rng, nodes[a], nodes[b])
                self.links.append((nodes[a], nodes[b], "tunnel"))
            else:
                steps, (x_from, x_to, floor) = self._plan_stairs(rng, nodes[a], nodes[b])
                floors += self._flat_tunnel(x_from, x_to, floor)
                stairs.append(steps)
                self.links.append((nodes[a], nodes[b], "stairs"))

        for col, row in floors:  # side caves or other carving may have dug holes in them
            g[row][col] = g[row][col] or DIRT

        for steps in stairs:
            for col, floor in steps:
                for row in range(floor - STAIR_HEADROOM, floor):
                    self._carve(col, row)
        for steps in stairs:  # placed last so nothing erases a step
            for col, floor in steps:
                g[floor][col] = g[floor][col] or DIRT
        self.stair_steps = {cell for steps in stairs for cell in steps}

        # 5. Unbreakable border all around
        for row in range(rows):
            g[row][0] = g[row][cols - 1] = METAL
        for col in range(cols):
            g[0][col] = g[rows - 1][col] = METAL

        # Player starts on the floor of the top-left room
        x, floor = nodes[(0, 0)]
        spawn_col = x
        for col in sorted(range(x - 4, x + 5), key=lambda c: abs(c - x)):
            if self.is_solid(col, floor) and not self.is_solid(col, floor - 1) and not self.is_solid(col, floor - 2):
                spawn_col = col
                break
        g[floor][spawn_col] = DIRT
        g[floor - 1][spawn_col] = g[floor - 2][spawn_col] = EMPTY
        self.spawn = pygame.Vector2(spawn_col * TILE, (floor - 2) * TILE)

        self.exit_cell = self._place_exit(rng, nodes, nodes[(0, 0)])
        self.spike_pits = self._carve_pits(rng, (spawn_col, floor))
        self.tnt_cells = self._place_tnt(rng, (spawn_col, floor))
        self.boulder_spawns = []  # (cell, direction): test levels only: in random ones, cannons fire them
        # Each on its own stream, and last: pools never shift anything else in the layout
        start, pools = (spawn_col, floor), []
        self.water_tiles = self._carve_pools(random.Random(self.seed ^ 0xF100D), start, pools, WATER_POOLS,
                                             WATER_POOL_WIDTH, WATER_POOL_DEPTH, WATER_POOL_SPACING, WATER_SAFE_RADIUS)
        chasm_lava = self._carve_chasms(random.Random(self.seed ^ 0xC4A5), start, pools)
        self.lava_tiles = self._carve_pools(random.Random(self.seed ^ 0x1A7A), start, pools,
                                            round(LAVA_POOLS.at(self.difficulty)),
                                            LAVA_POOL_WIDTH, LAVA_POOL_DEPTH, LAVA_POOL_SPACING, LAVA_SAFE_RADIUS,
                                            prefer_deep=True)
        self.lava_tiles += self._bury_lava(random.Random(self.seed ^ 0xB0B1), start, pools)
        self.lava_tiles += chasm_lava
        self._place_wood(random.Random(self.seed ^ 0x300D))

    def _decorate(self, rng: random.Random, veins: int = ORE_VEINS):
        """Cosmetic only: mineral deposits inside destructible tiles, roots and buried things in the dirt,
        and grass, moss, vines and ivy on faces that are open at the start. Faces opened later by digging stay bare."""
        cols, rows, g = self.cols, self.rows, self.grid
        self.ore = [[NO_ORE] * cols for _ in range(rows)]
        self.flora = [[0] * cols for _ in range(rows)]

        for _ in range(veins):
            cx, cy = rng.uniform(1, cols - 1), rng.uniform(1, rows - 1)
            depth = cy / rows  # copper near the top, crystals deep down, gold anywhere
            ore = rng.choices((COPPER, GOLD, CRYSTAL), weights=(1.2 - depth, GOLD_SHARE, 1.6 * depth * depth))[0]
            radius = rng.uniform(0.6, 1.5)
            for row in range(int(cy - radius), int(cy + radius) + 1):
                for col in range(int(cx - radius), int(cx + radius) + 1):
                    if not (1 <= col < cols - 1 and 1 <= row < rows - 1):
                        continue
                    tile = g[row][col]
                    if tile not in (DIRT, STONE):
                        continue
                    if (col + 0.5 - cx) ** 2 + (row + 0.5 - cy) ** 2 <= radius * radius:
                        self.ore[row][col] = ore

        for row in range(1, rows - 1):
            for col in range(1, cols - 1):
                tile = g[row][col]
                if tile not in (DIRT, STONE):
                    continue
                if g[row - 1][col] == EMPTY:
                    if tile == DIRT and rng.random() < GRASS_CHANCE:
                        self.flora[row][col] = GRASS
                    elif tile == STONE and rng.random() < MOSS_CHANCE:
                        self.flora[row][col] = MOSS
                if g[row + 1][col] == EMPTY and rng.random() < VINE_CHANCE:
                    self.flora[row][col] |= FLORA_VINE
        self._grow_roots(rng)
        self._grow_ivy(rng)
        self._bury_details(rng)
        self.big_vines = BigVines(self, rng)

    def _grow_roots(self, rng: random.Random):
        """Roots wander down from grassy tiles through plain dirt. `roots` holds the sides each tile's
        root crosses, so the tiles on both sides of an edge draw it joined up."""
        self.roots = [[0] * self.cols for _ in range(self.rows)]

        def free(col, row):  # ore tiles are left alone, so the ore stays easy to spot
            return (1 <= col < self.cols - 1 and 1 <= row < self.rows - 1 and self.grid[row][col] == DIRT
                    and not self.ore[row][col] and not self.roots[row][col])

        for row in range(1, self.rows - 1):
            for col in range(1, self.cols - 1):
                if (self.flora[row][col] & FLORA_TOP_MASK != GRASS or not free(col, row)
                        or not free(col, row + 1) or rng.random() >= ROOT_CHANCE):
                    continue
                self.roots[row][col] = N | N << ROOT_THICK
                tips = [(col, row, rng.randint(*ROOT_LENGTH) - 1, True)]  # cell, tiles left to grow, thick?
                while tips:
                    c, r, left, thick = tips.pop()
                    ways = [way for way in ROOT_STEPS if free(c + way[0], r + way[1])]
                    if left <= 0 or not ways:
                        continue
                    way = rng.choices(ways, weights=[3 if w[1] else 1 for w in ways])[0]
                    for i, (dc, dr, leave, enter) in enumerate([way] + [w for w in ways if w is not way]):
                        if i and (left < 2 or rng.random() >= ROOT_BRANCH_CHANCE):
                            continue
                        wide = thick and not i and left > 2
                        self.roots[r][c] |= leave | (leave << ROOT_THICK if wide else 0)
                        self.roots[r + dr][c + dc] |= enter | (enter << ROOT_THICK if wide else 0)
                        tips.append((c + dc, r + dr, left // 2 if i else left - 1, wide))

    def _bury_details(self, rng: random.Random):
        """Fossils, rocks and the like, then moss and clover, in patches of plain dirt big enough for the whole thing. `buried`
        holds which piece of which one each tile shows: (index in BURIED, mirrored, column, row)."""
        self.buried = [[None] * self.cols for _ in range(self.rows)]
        placed = []  # (kind, x, y) of the middle of each
        self._scatter_details(rng, placed, False, BURIED_DETAILS, BURIED_SPACING, BURIED_REPEAT_SPACING)
        self._scatter_details(rng, placed, True, GREEN_PATCHES, GREEN_SPACING, GREEN_REPEAT_SPACING)

    def _scatter_details(self, rng, placed: list, green: bool, amount: int, spacing: int, repeat_spacing: int):
        kinds = [i for i, detail in enumerate(BURIED) if detail.green == green]

        def plain(col, row):
            return (self.grid[row][col] == DIRT
                    and not (self.ore[row][col] or self.roots[row][col] or self.flora[row][col]))

        count = round(amount * self.cols * self.rows / (LEVEL_COLS * LEVEL_ROWS))  # same density in test levels
        for _ in range(count):
            kind = rng.choices(kinds, weights=[BURIED[i].weight for i in kinds])[0]
            w, h = BURIED[kind].size
            if w > self.cols - 2 or h > self.rows - 2:
                continue
            for _ in range(40):  # tries to find a spot
                col, row = rng.randint(1, self.cols - 1 - w), rng.randint(1, self.rows - 1 - h)
                x, y = col + w / 2, row + h / 2
                if not all(plain(c, r) for r in range(row, row + h) for c in range(col, col + w)):
                    continue
                if any(abs(x - px) < (w + BURIED[k].size[0]) / 2 + gap and abs(y - py) < (h + BURIED[k].size[1]) / 2 + gap
                       for k, px, py in placed
                       for gap in (repeat_spacing if k == kind else spacing,)):
                    continue
                mirrored = rng.random() < 0.5
                for r in range(h):
                    for c in range(w):
                        self.buried[row + r][col + c] = (kind, mirrored, c, r)
                placed.append((kind, x, y))
                break

    def _grow_ivy(self, rng: random.Random):
        """Ivy creeps down walls, round under overhangs and along ceilings."""
        lava = set(self.lava_tiles)
        step = {flag: (dc, dr) for flag, _, dc, dr in IVY_SIDES}

        def bare(col, row, flag):  # can ivy grow on this face?
            dc, dr = step[flag]
            return (1 <= col < self.cols - 1 and 1 <= row < self.rows - 1 and self.grid[row][col] in (DIRT, STONE)
                    and self.grid[row + dr][col + dc] == EMPTY and (col + dc, row + dr) not in lava
                    and not self.flora[row][col] & flag)

        for row in range(1, self.rows - 1):
            for col in range(1, self.cols - 1):
                if self.grid[row][col] != DIRT:
                    continue
                for flag in step:
                    if not bare(col, row, flag):
                        continue
                    if flag != FLORA_IVY_S and bare(col, row - 1, flag):
                        continue  # partway down a wall: strands start at the top
                    if rng.random() >= (IVY_CHANCE / 3 if flag == FLORA_IVY_S else IVY_CHANCE):
                        continue  # every ceiling tile is a possible start, so each is less likely
                    c, r, face = col, row, flag
                    along = -1 if flag == FLORA_IVY_E else 1 if flag == FLORA_IVY_W else rng.choice((-1, 1))
                    for _ in range(rng.randint(*IVY_LENGTH)):
                        self.flora[r][c] |= face
                        if face == FLORA_IVY_S:
                            c += along
                        elif bare(c, r, FLORA_IVY_S):  # the foot of an overhang: carry on underneath
                            face = FLORA_IVY_S
                        else:
                            r += 1
                        if not bare(c, r, face):
                            break

    def _carve_pits(self, rng, start) -> list[tuple[int, int]]:
        """Dig spike pits into flat stretches of floor: 1 tile deep and 1 to SPIKE_PIT_MAX_WIDTH
        wide, with a solid lip on each side, a solid bottom and PIT_HEADROOM open rows above,
        so they can be jumped. Never on a staircase, near the player's start or at the exit.

        Returns the pit cells; the game puts a floor spike in each.
        """
        start_col, start_floor = start
        door_col, door_top = self.exit_cell
        door_floor = door_top + EXIT_H

        def fits(left, width, floor):
            if max(abs(left - start_col), abs(floor - start_floor)) <= SPIKE_SAFE_RADIUS:
                return False
            if floor == door_floor and left - 2 <= door_col + EXIT_W and door_col - 2 <= left + width:
                return False
            for col in range(left - 1, left + width + 1):  # the pit and both lips
                if (not self.is_solid(col, floor) or (col, floor) in self.stair_steps
                        or any(self.is_solid(col, floor - k) for k in range(1, PIT_HEADROOM + 1))):
                    return False
            return all(self.is_solid(col, floor + 1) for col in range(left, left + width))

        spots = [(c, r) for r in range(2, self.rows - 2) for c in range(2, self.cols - 2 - SPIKE_PIT_MAX_WIDTH)]
        rng.shuffle(spots)
        cells, taken = [], []
        for col, floor in spots:
            if len(taken) >= SPIKE_PITS:
                break
            width = rng.randint(1, SPIKE_PIT_MAX_WIDTH)
            if not fits(col, width, floor) or any(
                    max(abs(col - c), abs(floor - r)) <= SPIKE_SPACING for c, r in taken):
                continue
            taken.append((col, floor))
            for c in range(col, col + width):
                self._carve(c, floor)
                cells.append((c, floor))
        return cells

    def _carve_pools(self, rng, start, pools: list[pygame.Rect], count: int, widths, depths, spacing: int,
                     safe_radius: int, prefer_deep: bool = False) -> list[tuple[int, int]]:
        """Dig pools into flat stretches of floor. The lips, sides and bottom are all solid, so
        the liquid stays put, and destructible, so any of them can be broken to let it out.
        Never on a staircase, near the player's start or at the exit.

        `pools` are those dug so far, in tiles, to keep `spacing` from; new ones are added to it.
        `prefer_deep` makes a pool likelier the lower down the level it is.

        Returns the tiles to fill.
        """
        start_col, start_floor = start
        door_col, door_top = self.exit_cell
        door_floor = door_top + EXIT_H

        def breakable(col, row):
            tile = self.get(col, row)
            return tile in TILE_TYPES and TILE_TYPES[tile].destructible and (col, row) not in self.stair_steps

        def fits(left, width, floor, depth):
            if max(abs(left - start_col), abs(floor - start_floor)) <= safe_radius:
                return False
            if floor == door_floor and left - 2 <= door_col + EXIT_W and door_col - 2 <= left + width:
                return False
            cols = range(left - 1, left + width + 1)  # the pool and both sides
            return (all(self.get(c, floor - k) == EMPTY for k in range(1, PIT_HEADROOM + 1) for c in cols)
                    and all(breakable(c, floor + k) for k in range(depth + 1) for c in cols))

        spots = [(c, r) for r in range(2, self.rows - 2) for c in range(2, self.cols - 2)
                 if self.grid[r][c] != EMPTY and self.grid[r - 1][c] == EMPTY]
        rng.shuffle(spots)
        if prefer_deep:  # a weighted shuffle: a spot twice as far down is twice as likely to come first
            spots.sort(key=lambda spot: rng.random() ** (1 / spot[1]), reverse=True)
        tiles, dug = [], 0
        for col, floor in spots:
            if dug >= count:
                break
            width, depth = rng.randint(*widths), rng.randint(*depths)
            rect = pygame.Rect(col, floor, width, depth)
            if (rect.inflate(spacing * 2, spacing * 2).collidelist(pools) != -1
                    or not fits(col, width, floor, depth)):
                continue
            pools.append(rect)
            dug += 1
            for c in range(col, col + width):
                for r in range(floor, floor + depth):
                    self._carve(c, r)
                    tiles.append((c, r))
        return tiles

    def _carve_chasms(self, rng, start, pools: list[pygame.Rect]) -> list[tuple[int, int]]:
        """Dig chasms into the cave floors and lay a wooden bridge across each, level with the ground at
        both ends. The floor between may be a tile higher or lower. The walls and bottom are solid rock.
        The top planks run a tile into the ground at each end, with a wooden post on them to hold enemies in.
        Never on a staircase, near the player's start or at the exit.

        Spikes, water and lava take turns at the bottom. `pools` are those dug so far, in tiles, to keep
        CHASM_POOL_SPACING from; the chasms are added to it. Sets self.chasms, their rects in tiles with the
        bridge, and adds to spike_pits and water_tiles.

        Returns the tiles to fill with lava.
        """
        start_col, start_floor = start
        door = pygame.Rect(*self.exit_cell, EXIT_W, EXIT_H + 1).inflate(4, 4)
        rock, pits, water = (DIRT, STONE), set(self.spike_pits), list(pools)

        def fits(area):
            floor, cols = area.top, range(area.left - 1, area.right + 1)
            if (max(abs(area.centerx - start_col) - area.width // 2, abs(floor - start_floor)) <= CHASM_SAFE_RADIUS
                    or area.colliderect(door)
                    or area.inflate(CHASM_POOL_SPACING * 2, CHASM_POOL_SPACING * 2).collidelist(water) != -1
                    or area.inflate(CHASM_SPACING * 2, CHASM_SPACING * 2).collidelist(self.chasms) != -1):
                return False
            for col in cols:
                if any((col, floor + k) in self.stair_steps or (col, floor + k) in pits for k in (-1, 0, 1)):
                    return False
                if any(self.get(col, floor - k) != EMPTY for k in range(2, PIT_HEADROOM + 1)):
                    return False
                if col in (cols[0], cols[-1]):  # the ground at each end, and the wall under it
                    if self.get(col, floor - 1) != EMPTY or any(
                            self.get(col, row) not in rock for row in range(floor, area.bottom + 1)):
                        return False
                elif (any(self.get(col, floor + k) not in (EMPTY, *rock) for k in (-1, 0))
                        or any(self.get(col, row) not in (*rock, TNT) for row in range(floor + 1, area.bottom))
                        or self.get(col, area.bottom) not in rock):
                    return False
            return True

        self.chasms, lava = [], []
        kinds = ["spikes", "water", "lava"]
        rng.shuffle(kinds)
        sizes = [(w, d) for w in range(CHASM_WIDTH[0], CHASM_WIDTH[1] + 1)
                 for d in range(CHASM_DEPTH[0], CHASM_DEPTH[1] + 1)]
        spots = [(c, r) for r in range(4, self.rows - 2) for c in range(2, self.cols - 2)
                 if self.grid[r][c] != EMPTY and self.grid[r - 1][c] == EMPTY]  # the ground left of the bridge
        rng.shuffle(spots)
        for col, floor in spots:
            if len(self.chasms) >= CHASMS:
                break
            rng.shuffle(sizes)
            area = next(filter(fits, (pygame.Rect(col + 1, floor, *size) for size in sizes)), None)
            if not area:
                continue
            kind, instead = kinds[len(self.chasms) % len(kinds)], rng.choice(("spikes", "water"))
            if kind == "lava" and self.difficulty < CHASM_LAVA_DIFFICULTY:
                kind = instead  # picked either way, so the chasms are in the same places at every difficulty
            self.chasms.append(area)
            pools.append(area)
            self.tnt_cells = [cell for cell in self.tnt_cells if not area.collidepoint(cell)]  # any buried here
            for c in range(area.left, area.right):
                self._carve(c, floor - 1)
                for r in range(floor, area.bottom):
                    self.grid[r][c] = WOOD if r < floor + CHASM_BRIDGE else EMPTY
                if kind == "spikes":
                    self.spike_pits.append((c, area.bottom - 1))
                else:
                    (self.water_tiles if kind == "water" else lava).extend(
                        (c, r) for r in range(area.bottom - CHASM_LIQUID_DEPTH, area.bottom))
            for c in (area.left - 1, area.right):
                self.grid[floor][c] = self.grid[floor - 1][c] = WOOD
        return lava

    def _bury_lava(self, rng, start, pools: list[pygame.Rect]) -> list[tuple[int, int]]:
        """Hollow out pockets for lava inside solid rock, with at least LAVA_POCKET_ROCK tiles of dirt
        or stone all around, so nothing gets out until something digs in. `pools` are the pools dug
        so far, in tiles, to keep LAVA_POOL_SPACING from; the pockets are added to it.

        Returns the tiles to fill.
        """
        edge = LAVA_POCKET_ROCK
        spots = [(c, r) for r in range(edge + 1, self.rows - edge - 1) for c in range(edge + 1, self.cols - edge - 1)
                 if self.grid[r][c] in (DIRT, STONE)]
        rng.shuffle(spots)
        fewest, most = (round(ramp.at(self.difficulty)) for ramp in (LAVA_POCKETS_MIN, LAVA_POCKETS_MAX))
        count, tiles, dug = rng.randint(fewest, most), [], 0
        for col, row in spots:
            if dug >= count:
                break
            rect = pygame.Rect(col, row, rng.randint(*LAVA_POCKET_WIDTH), rng.randint(*LAVA_POCKET_DEPTH))
            block = rect.inflate(edge * 2, edge * 2)
            if (rect.inflate(LAVA_SAFE_RADIUS * 2, LAVA_SAFE_RADIUS * 2).collidepoint(start)
                    or rect.inflate(LAVA_POOL_SPACING * 2, LAVA_POOL_SPACING * 2).collidelist(pools) != -1
                    or not all(self.get(c, r) in (DIRT, STONE) for r in range(block.top, block.bottom)
                               for c in range(block.left, block.right))):
                continue
            pools.append(rect)
            dug += 1
            for c in range(rect.left, rect.right):
                for r in range(rect.top, rect.bottom):
                    if r == rect.bottom - 1 and c in (rect.left, rect.right - 1) and rng.random() < 0.5:
                        continue  # a bottom corner left in, so they aren't all plain boxes
                    self._carve(c, r)
                    tiles.append((c, r))
        return tiles

    def _place_wood(self, rng):
        """Turn clumps of dirt and stone into wood until WOOD_PERCENT of them are. It only swaps solid
        tiles for solid tiles, so the caves keep their shape. None goes right beside lava."""
        rock = [(c, r) for r in range(1, self.rows - 1) for c in range(1, self.cols - 1)
                if self.grid[r][c] in (DIRT, STONE)]
        by_lava = {(c + dc, r + dr) for c, r in self.lava_tiles for dc in (-1, 0, 1) for dr in (-1, 0, 1)}
        left = round(len(rock) * WOOD_PERCENT / 100)
        rng.shuffle(rock)
        for col, row in rock:  # the middle of each clump
            if left <= 0:
                break
            half_w, half_h = rng.uniform(*WOOD_CLUMP_WIDTH) / 2, rng.uniform(*WOOD_CLUMP_HEIGHT) / 2
            for r in range(row - math.ceil(half_h), row + math.ceil(half_h) + 1):
                for c in range(col - math.ceil(half_w), col + math.ceil(half_w) + 1):
                    if (left > 0 and self.get(c, r) in (DIRT, STONE) and (c, r) not in by_lava
                            and ((c - col) / half_w) ** 2 + ((r - row) / half_h) ** 2 <= 1):
                        self.grid[r][c] = WOOD
                        left -= 1

    def _place_tnt(self, rng, start) -> list[tuple[int, int]]:
        """Put TNT_BURIED blocks inside dirt (every neighbour dirt, so none shows until dug
        out) and TNT_ON_FLOOR blocks standing on cave floors with 2 open rows above them.
        All stay TNT_SPACING tiles apart and outside TNT_SAFE_RADIUS of the player's start.
        Floor TNT also keeps clear of stair steps (a block on a step makes it too tall to
        climb), spike pits and the exit door.

        Returns the cells; the game makes a Tnt for each.
        """
        g = self.grid
        start_col, start_floor = start
        door_col, door_top = self.exit_cell
        door_floor = door_top + EXIT_H

        def buried(col, row):
            return all(g[row + dr][col + dc] == DIRT for dr in (-1, 0, 1) for dc in (-1, 0, 1))

        def on_floor(col, row):
            if g[row][col] != EMPTY or not self.is_solid(col, row + 1) or (col, row + 1) in self.stair_steps:
                return False
            if self.is_solid(col, row - 1) or self.is_solid(col, row - 2):
                return False
            if row + 1 == door_floor and door_col - 2 <= col <= door_col + EXIT_W + 1:
                return False
            return all(max(abs(col - c), abs(row - r)) > TNT_SPACING for c, r in self.spike_pits)

        cells = []

        def scatter(count, fits):
            spots = [(c, r) for r in range(2, self.rows - 2) for c in range(2, self.cols - 2)]
            rng.shuffle(spots)
            placed = 0
            for col, row in spots:
                if placed >= count:
                    break
                if (max(abs(col - start_col), abs(row - start_floor)) <= TNT_SAFE_RADIUS or not fits(col, row)
                        or any(max(abs(col - c), abs(row - r)) <= TNT_SPACING for c, r in cells)):
                    continue
                g[row][col] = TNT
                cells.append((col, row))
                placed += 1

        scatter(TNT_BURIED, buried)
        scatter(TNT_ON_FLOOR, on_floor)
        return cells

    def _place_exit(self, rng, nodes, start) -> tuple[int, int]:
        """Pick a room among the farthest from the start and stand a door on its floor.

        Returns the door's top-left cell. The door is EXIT_W x EXIT_H cells with open space in
        front of it, and stands on metal so its floor can never be broken.
        """
        sx, sf = start
        far = sorted(nodes.values(), key=lambda n: (n[0] - sx) ** 2 + (n[1] - sf) ** 2, reverse=True)
        x, floor = rng.choice(far[:max(1, len(far) // 4)])

        def fits(col):
            return all(self.is_solid(col + dc, floor) and
                       not any(self.is_solid(col + dc, floor - k) for k in range(1, EXIT_H + 1))
                       for dc in range(EXIT_W))

        cols = sorted(range(x - 4, x + 4), key=lambda c: abs(c - x))
        col = next((c for c in cols if fits(c)), x)
        for dc in range(EXIT_W):  # make sure it fits even if carving left the room ragged
            self.grid[floor][col + dc] = METAL
            for k in range(1, EXIT_H + 1):
                self._carve(col + dc, floor - k)
        return col, floor - EXIT_H

    def _carve(self, col: int, row: int):
        if 1 <= col < self.cols - 1 and 1 <= row < self.rows - 1:
            self.grid[row][col] = EMPTY

    def _carve_room(self, rng, x: int, floor: int):
        width, height = rng.randint(9, 13), rng.randint(4, 6)
        left = x - width // 2
        for col in range(left, left + width):
            extra = rng.choice((0, 0, 1))  # slightly uneven ceiling
            for row in range(floor - height - extra, floor):
                self._carve(col, row)

    def _carve_tunnel(self, rng, a, b) -> list[tuple[int, int]]:
        """Winding horizontal tunnel; the floor changes by at most 1 tile per column.

        Returns the floor cells so they can be restored if something else digs them out.
        """
        (x0, floor), (x1, target) = a, b
        floors = []
        for x in range(x0, x1 + 1):
            remaining = x1 - x
            diff = target - floor
            if diff and (abs(diff) >= remaining or rng.random() < 0.3):
                floor += 1 if diff > 0 else -1
            elif remaining > 4 and rng.random() < 0.08:
                floor += rng.choice((-1, 1))
            floor = max(TUNNEL_HEIGHT + 1, min(self.rows - 2, floor))
            for row in range(floor - TUNNEL_HEIGHT, floor):
                self._carve(x, row)
            floors.append((x, floor))
        return floors

    def _flat_tunnel(self, x_from: int, x_to: int, floor: int) -> list[tuple[int, int]]:
        floors = []
        for x in range(min(x_from, x_to), max(x_from, x_to) + 1):
            for row in range(floor - TUNNEL_HEIGHT, floor):
                self._carve(x, row)
            floors.append((x, floor))
        return floors

    def _plan_stairs(self, rng, a, b):
        """Steep staircase from room a (above) down to room b: 1 column across, 2 rows down per step.

        The foot of the stairs lands exactly on room b's floor, so no passage ever runs back
        underneath the steps. A flat landing at the top joins room a to the first step.
        Returns the step cells (col, floor row) and the landing tunnel (x_from, x_to, floor).
        """
        (x0, top_floor), (x1, bottom_floor) = a, b
        steps = math.ceil((bottom_floor - top_floor) / STAIR_RISE)
        options = []
        for direction in (1, -1):
            start = x1 - direction * steps  # landing column just above the first step
            if 3 <= start <= self.cols - 4:
                options.append((abs(start - x0) + rng.random() * 4, direction, start))
        _, direction, start = min(options)
        floor = top_floor
        col = start
        cells = []
        for _ in range(steps):
            col += direction
            floor = min(floor + STAIR_RISE, bottom_floor)
            cells.append((col, floor))
        return cells, (x0, start, top_floor)

    def _fill_blob(self, cx, cy, radius, tile):
        r = math.ceil(radius)
        for row in range(int(cy) - r, int(cy) + r + 1):
            for col in range(int(cx) - r, int(cx) + r + 1):
                if not (1 <= col < self.cols - 1 and 1 <= row < self.rows - 1):
                    continue
                if (col + 0.5 - cx) ** 2 + (row + 0.5 - cy) ** 2 <= radius * radius:
                    self.grid[row][col] = tile

    # ----------------------------------------------------------------- drawing
    def _variant(self, col: int, row: int) -> int:
        """A stable pseudo-random number per cell, for picking texture variations."""
        h = (col * 374761393 + row * 668265263 + self.seed * 2246822519) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
        return h ^ (h >> 16)

    def _cell_key(self, col: int, row: int) -> tuple:
        """Everything a cell's picture depends on; equal keys share one cached surface."""
        tile = self.grid[row][col]

        def solid(c, r):  # TNT is a free-standing block: tiles keep their edges and grass beside it
            return self.get(c, r) in TILE_TYPES

        if tile in TILE_TYPES:  # a TNT cell draws as open cave, behind the block
            mask = 0
            for dc, dr, bit in NEIGHBOURS:
                if solid(col + dc, row + dr):
                    mask |= bit
            top = self.flora[row][col] & FLORA_TOP_MASK if not mask & 1 else 0
            variant = 0 if tile == METAL else self._variant(col, row) % BASE_VARIANTS
            if tile == DIRT:
                variant = DIRT_PICKS[self._variant(col, row) % len(DIRT_PICKS)]
            return tile, variant, self.ore[row][col], mask, top, self.buried[row][col], self._growth(col, row)

        n, s, w, e = solid(col, row - 1), solid(col, row + 1), solid(col - 1, row), solid(col + 1, row)
        left, right = self.get(col - 1, row), self.get(col + 1, row)
        fillets = (left if n and w and solid(col - 1, row - 1) else 0,
                   right if n and e and solid(col + 1, row - 1) else 0,
                   left if s and w and solid(col - 1, row + 1) else 0,
                   right if s and e and solid(col + 1, row + 1) else 0)
        grass, trim = 0, (False, False)
        if s and row + 1 < self.rows:
            grass = self.flora[row + 1][col] & FLORA_TOP_MASK
            if grass:  # the tile below has a rounded corner where its side is open too
                trim = (not solid(col - 1, row + 1), not solid(col + 1, row + 1))
        vine = n and row > 0 and bool(self.flora[row - 1][col] & FLORA_VINE)
        return (EMPTY, self._variant(col, row) % EMPTY_VARIANTS, fillets, grass, trim, vine,
                self._growth_reaching_in(col, row))

    def _growth(self, col: int, row: int) -> tuple:
        """The roots and ivy on a solid tile, for its art key: () for none, else
        (variation, ((side, crossing, thick), ...), (ivy strand, ...))."""
        roots = self.roots[row][col]
        crossings = tuple((side, self._root_crossing(col, row, side), bool(roots & side << ROOT_THICK))
                          for side in (N, S, W, E) if roots & side)
        ivy = tuple(filter(None, (self._ivy_strand(col, row, flag) for flag, *_ in IVY_SIDES)))
        if not crossings and not ivy:
            return ()
        return (self._variant(col, row) % GROWTH_VARIANTS if crossings else 0), crossings, ivy

    def _growth_reaching_in(self, col: int, row: int) -> tuple:
        """The same for an open cell: cut ends of roots that ran through it before it was dug out, and
        the leaves of ivy on the tiles around it."""
        stubs = []
        for dc, dr, side, back in ((0, -1, N, S), (0, 1, S, N), (-1, 0, W, E), (1, 0, E, W)):
            c, r = col + dc, row + dr
            if not self.in_bounds(c, r) or not self.roots[r][c] & back:
                continue
            if side == S and self.flora[r][c] & FLORA_TOP_MASK:
                continue  # not cut: this is where the root starts, under the grass
            stubs.append((side, self._root_crossing(c, r, back), bool(self.roots[r][c] & back << ROOT_THICK)))
        ivy = tuple(filter(None, (self._ivy_strand(col - dc, row - dr, flag) for flag, _, dc, dr in IVY_SIDES)))
        if not stubs and not ivy:
            return ()
        return (self._variant(col, row) % GROWTH_VARIANTS if stubs else 0), tuple(stubs), ivy

    def _root_crossing(self, col: int, row: int, side: int) -> int:
        """How far along an edge a root crosses it. Both tiles sharing the edge get the same answer."""
        x = col * 2 + (side == E) - (side == W)
        y = row * 2 + (side == S) - (side == N)
        return ROOT_CROSSINGS[self._variant(x, y) % len(ROOT_CROSSINGS)]

    def _ivy_strand(self, col: int, row: int, flag: int) -> tuple | None:
        """(side, joined at its top or left end, joined at its bottom or right end, variation) for the ivy
        on one face of a tile, or None if there's none showing."""
        def showing(c, r, f):
            if not self.in_bounds(c, r) or not self.flora[r][c] & f:
                return False
            dc, dr = next((dc, dr) for other, _, dc, dr in IVY_SIDES if other == f)
            return self.get(c + dc, r + dr) not in TILE_TYPES

        if not showing(col, row, flag):
            return None
        if flag == FLORA_IVY_S:  # a strand also joins the one round the corner of its own tile
            lo = showing(col - 1, row, flag) or showing(col, row, FLORA_IVY_W)
            hi = showing(col + 1, row, flag) or showing(col, row, FLORA_IVY_E)
        else:
            lo = showing(col, row - 1, flag)
            hi = showing(col, row + 1, flag) or showing(col, row, FLORA_IVY_S)
        side = next(side for other, side, *_ in IVY_SIDES if other == flag)
        return side, lo, hi, self._variant(col, row) % GROWTH_VARIANTS

    def picture(self, col: int, row: int) -> tuple[tuple, pygame.Surface]:
        """A cell's cached picture, and the key it's cached by."""
        key = self._keys[row][col]
        if key is None:
            key = self._keys[row][col] = self._cell_key(col, row)
        return key, self._art.get(key)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2, show_grid=False):
        ox, oy = int(offset.x), int(offset.y)
        c0 = max(0, ox // TILE)
        c1 = min(self.cols - 1, (ox + surface.get_width()) // TILE)
        r0 = max(0, oy // TILE)
        r1 = min(self.rows - 1, (oy + surface.get_height()) // TILE)
        art = self._art
        for row in range(r0, r1 + 1):
            keys = self._keys[row]
            y = row * TILE - oy
            for col in range(c0, c1 + 1):
                key = keys[col]
                if key is None:
                    key = keys[col] = self._cell_key(col, row)
                surface.blit(art.get(key), (col * TILE - ox, y))
        self.big_vines.draw(surface, ox, oy, range(c0, c1 + 1), range(r0, r1 + 1))

        if show_grid:
            color = (255, 255, 255, 40)
            grid = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
            for col in range(c0, c1 + 2):
                pygame.draw.line(grid, color, (col * TILE - ox, 0), (col * TILE - ox, surface.get_height()))
            for row in range(r0, r1 + 2):
                pygame.draw.line(grid, color, (0, row * TILE - oy), (surface.get_width(), row * TILE - oy))
            surface.blit(grid, (0, 0))


_ART = None


def _shared_art() -> TileArt:
    """One art cache for the whole run: the pictures don't depend on the level."""
    global _ART
    if _ART is None:
        _ART = TileArt()
    return _ART
