"""TNT: a 1x1 explosive block. Striking it, shooting it with an arrow, catching it in a
blast or sinking it in lava lights it: it flashes TNT_FLASHES times, the way a defeated enemy's
body does, then explodes. The game resolves the blast (see Game.explode); this module moves and
draws TNT.

A resting block sits in the level grid as the TNT tile, so it's solid like terrain. If
what's under it is dug out it leaves the grid and falls (it isn't solid while falling) until
it lands on a new floor, then goes back into the grid. A block falling onto a body rests on
its head instead of dropping through it, and a block never re-enters the grid while a body
overlaps its cell, so nobody gets stuck inside one. Lit blocks fall too.

The player can push a resting block (see Game.push_tnt). It slides one whole cell at a time:
its tile moves to the next cell at once, so nothing else can enter, and its rect follows
smoothly. A slide always finishes, so a block only ever rests or falls lined up with the grid.
"""

import pygame

from .settings import GRAVITY, MAX_FALL_SPEED, TILE, TNT_FLASH_INTERVAL, TNT_FLASH_TIME, TNT_FLASHES
from .tiles import EMPTY, TNT

RED = (196, 44, 36)
RED_DARK = (130, 26, 24)
RED_LIGHT = (232, 92, 72)
BAND = (236, 224, 196)
LETTER = (32, 24, 24)
FUSE = (90, 80, 70)
SPARK = (255, 220, 90)
COLOR = RED  # debris color when it blows up


class Tnt:
    def __init__(self, col: int, row: int):
        self.rect = pygame.Rect(col * TILE, row * TILE, TILE, TILE)
        self.col = col        # its column; while sliding, the one it's heading for
        self.x = float(self.rect.x)
        self.slide_dir = 0    # -1 or 1 while sliding to a new cell
        self.y = float(self.rect.y)
        self.vel_y = 0.0
        self.in_grid = True   # resting in its cell as a solid TNT tile
        self.fuse = None      # seconds since it was lit; None while unlit
        self.exploded = False

    @property
    def cell(self) -> tuple[int, int]:
        """The cell it occupies: the one it's heading for while it slides, or the one holding
        its bottom edge while it falls."""
        return self.col, (self.rect.bottom - 1) // TILE

    @property
    def lit(self) -> bool:
        return self.fuse is not None

    @property
    def flashing(self) -> bool:
        """True during each of the flashes, which start one interval after it's lit."""
        if self.fuse is None:
            return False
        k, into = divmod(self.fuse, TNT_FLASH_INTERVAL)
        return 1 <= k <= TNT_FLASHES and into < TNT_FLASH_TIME

    def ignite(self) -> bool:
        """Light the fuse. Returns False if it was already burning."""
        if self.fuse is not None:
            return False
        self.fuse = 0.0
        return True

    def supported(self, level, floor_cells) -> bool:
        col, row = self.cell
        return level.is_solid(col, row + 1) or (col, row + 1) in floor_cells

    def start_slide(self, direction: int, level):
        """Claim the next cell over, which the caller has checked is clear."""
        col, row = self.cell
        level.set(col, row, EMPTY, move_liquids=False)  # slide() moves the liquids, as the block gets there
        self.col += direction
        level.set(self.col, row, TNT, move_liquids=False)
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
        for liquid in level.liquids:
            liquid.block_moved(before, self.rect)
        return max(0.0, left_over)

    def update(self, dt: float, level, floor_cells: set, bodies: list[pygame.Rect]) -> bool:
        """Fall if unsupported, burn the fuse. `floor_cells` are extra cells it can land on
        (resting spikes); `bodies` are rects it rests on rather than falling through.
        Returns True on the frame it explodes; the caller then removes it from the grid."""
        col, row = self.cell
        if self.in_grid and not self.slide_dir and not self.supported(level, floor_cells):
            level.set(col, row, EMPTY)
            self.in_grid = False
            self.vel_y = 0.0

        if not self.in_grid:
            self._fall(dt, level, floor_cells, bodies)

        if self.fuse is not None:
            self.fuse += dt
            if self.fuse >= TNT_FLASHES * TNT_FLASH_INTERVAL + TNT_FLASH_TIME:
                self.exploded = True
        return self.exploded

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
            level.set(col, row, TNT)
            self.in_grid = True

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        pos = (self.rect.x - int(offset.x), self.rect.y - int(offset.y))
        art = _art()
        surface.blit(art["flash" if self.flashing else "block"], pos)
        if self.lit and not self.flashing:  # a spark fizzing on the fuse
            x, y = pos[0] + TILE // 2 + 3, pos[1] + 3
            size = 2 + int(self.fuse * 20) % 2
            pygame.draw.circle(surface, SPARK, (x, y), size)


_ART: dict | None = None


def _art() -> dict:
    """Pre-rendered block, plain and flashing white. Built on first use (needs pygame.font)."""
    global _ART
    if _ART is None:
        block = pygame.Surface((TILE, TILE))
        block.fill(RED)
        for x in range(4, TILE, 8):  # sticks of dynamite
            pygame.draw.line(block, RED_LIGHT, (x, 1), (x, TILE - 2), 2)
            pygame.draw.line(block, RED_DARK, (x + 5, 1), (x + 5, TILE - 2), 1)
        band = pygame.Rect(0, TILE // 2 - 6, TILE, 12)
        block.fill(BAND, band)
        font = pygame.font.Font(None, 15)
        font.set_bold(True)
        label = font.render("TNT", True, LETTER)
        block.blit(label, label.get_rect(center=band.center))
        pygame.draw.line(block, FUSE, (TILE // 2, 0), (TILE // 2 + 3, 3), 2)
        pygame.draw.rect(block, RED_DARK, block.get_rect(), 2)
        flash = pygame.Surface((TILE, TILE))
        flash.fill((255, 255, 255))  # solid white, like a flashing corpse
        _ART = {"block": block, "flash": flash}
    return _ART
