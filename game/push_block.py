"""PushBlock: a solid 1x1 block that rests in the level grid, falls and can be pushed. TNT and
stopped boulders are both one.

A resting block sits in the level grid as its own tile (TILE_ID), so it's solid like terrain. If
what's under it is dug out it leaves the grid and falls (it isn't solid while falling) until
it lands on a new floor, then goes back into the grid. A block falling onto a body rests on
its head instead of dropping through it, and a block never re-enters the grid while a body
overlaps its cell, so nobody gets stuck inside one.

The player can push a resting block (see Game.push_blocks). It slides one whole cell at a time:
its tile moves to the next cell at once, so nothing else can enter, and its rect follows
smoothly. A slide always finishes, so a block only ever rests or falls lined up with the grid.
"""

import pygame

from .settings import GRAVITY, MAX_FALL_SPEED, TILE
from .tiles import EMPTY


class PushBlock:
    TILE_ID = EMPTY  # subclasses: the tile it is in the grid while it rests
    lit = False      # only TNT burns
    HOLDS_LIQUID = True  # water and lava can't get into its cell

    def __init__(self, col: int, row: int):
        self.rect = pygame.Rect(col * TILE, row * TILE, TILE, TILE)
        self.col = col        # its column; while sliding, the one it's heading for
        self.x = float(self.rect.x)
        self.slide_dir = 0    # -1 or 1 while sliding to a new cell
        self.y = float(self.rect.y)
        self.vel_y = 0.0
        self.in_grid = True   # resting in its cell as a solid tile

    @property
    def cell(self) -> tuple[int, int]:
        """The cell it occupies: the one it's heading for while it slides, or the one holding
        its bottom edge while it falls."""
        return self.col, (self.rect.bottom - 1) // TILE

    @property
    def loose(self) -> bool:
        """Moving, so it isn't (only) where its tile in the grid says."""
        return bool(self.slide_dir) or not self.in_grid

    def supported(self, level, floor_cells) -> bool:
        col, row = self.cell
        return level.is_solid(col, row + 1) or (col, row + 1) in floor_cells

    def start_slide(self, direction: int, level):
        """Claim the next cell over, which the caller has checked is clear."""
        col, row = self.cell
        level.set(col, row, EMPTY, move_liquids=False)  # slide() moves the liquids, as the block gets there
        self.col += direction
        level.set(self.col, row, self.TILE_ID, move_liquids=False)
        self.slide_dir = direction

    def slide(self, distance: float, level) -> float:
        """Move toward the claimed cell. Returns the distance left over once it gets there."""
        target = self.col * TILE
        left_over = distance - abs(target - self.x)
        if left_over >= 0:
            self.x = float(target)
            self.slide_dir = 0
        else:
            self.x += self.slide_dir * distance
        before = self.rect.copy()
        self.rect.x = round(self.x)
        if self.HOLDS_LIQUID:
            for liquid in level.liquids:
                liquid.block_moved(before, self.rect)
        return max(0.0, left_over)

    def update(self, dt: float, level, floor_cells: set, bodies: list[pygame.Rect]) -> bool:
        """Fall if unsupported. `floor_cells` are extra cells it can land on (resting spikes);
        `bodies` are rects it rests on rather than falling through.
        Returns True on the frame it explodes, which only TNT does."""
        col, row = self.cell
        if self.in_grid and not self.slide_dir and not self.supported(level, floor_cells):
            level.set(col, row, EMPTY)
            self.in_grid = False
            self.vel_y = 0.0

        if not self.in_grid:
            self._fall(dt, level, floor_cells, bodies)
        return False

    def _fall(self, dt, level, floor_cells, bodies):
        prev_bottom = self.rect.bottom
        # MAX_FALL_SPEED * MAX_DT is under a tile, so checking the cell at the bottom edge
        # after each step can't skip past a floor.
        self.vel_y = min(self.vel_y + GRAVITY * dt, MAX_FALL_SPEED)
        self.y += self.vel_y * dt
        self.rect.y = round(self.y)
        col, row = self.cell
        if level.is_solid(col, row) or (col, row) in floor_cells:
            self.rect.bottom = row * TILE
            self.vel_y = 0.0
        for body in bodies:
            if body.colliderect(self.rect) and prev_bottom <= body.top:
                self.rect.bottom = body.top
                self.vel_y = 0.0
        self.y = float(self.rect.y)

        col, row = self.cell
        if (self.rect.y % TILE == 0 and self.supported(level, floor_cells) and level.get(col, row) == EMPTY
                and self.rect.collidelist(bodies) == -1):
            level.set(col, row, self.TILE_ID)
            self.in_grid = True
