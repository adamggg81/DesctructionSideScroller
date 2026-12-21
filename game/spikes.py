"""Spikes: 1x1-tile hazards mounted on floors and ceilings. They aren't solid. Only the
points hurt: a body is hurt and knocked back when it moves into a spike from the tip side
(dropping onto a floor spike, jumping up into a ceiling spike). Walking into one from the
side is harmless. A falling spike hurts whatever it touches, from any side. The game
resolves the hits (see Game.update_spikes); this module moves, places and draws spikes.

Floor spikes sit in pits that level generation digs into the floor (Level.spike_pits).

A spike holds on to the tile it's mounted on: the one below a floor spike, the one above a
ceiling spike. Once that tile is destroyed the spike falls, still dangerous, until it lands
on a new floor. It lands point up and from then on is a floor spike. A floor spike can also
rest on top of another floor spike, and falls if that one does.
"""

import pygame

from .settings import (
    GRAVITY, MAX_FALL_SPEED, SPIKE_CEILING_KNOCK_DOWN, SPIKE_HIT_HEIGHT, SPIKE_HIT_WIDTH,
    SPIKE_KNOCKBACK, SPIKE_MAX_RUN, SPIKE_SPACING, TILE,
)

FLOOR, CEILING = "floor", "ceiling"

STEEL = (176, 180, 190)
STEEL_LIGHT = (226, 230, 238)
STEEL_DARK = (78, 80, 92)
TIP = (168, 40, 36)
BASE = (64, 60, 64)

CEILING_DROP = 2     # open cells needed below a ceiling spike, so it hangs over open space


class Spike:
    def __init__(self, col: int, row: int, mount: str):
        self.mount = mount
        self.rect = pygame.Rect(col * TILE, row * TILE, TILE, TILE)
        self.y = float(self.rect.y)
        self.vel_y = 0.0
        self.falling = False

    @property
    def points_up(self) -> bool:
        return self.mount == FLOOR

    @property
    def cell(self) -> tuple[int, int]:
        return self.rect.x // TILE, self.rect.y // TILE

    @property
    def hitbox(self) -> pygame.Rect:
        """The part that hurts: SPIKE_HIT_WIDTH wide, reaching SPIKE_HIT_HEIGHT from the base
        toward the tips. While falling it's the whole cell's height, since it's moving."""
        box = pygame.Rect(0, 0, SPIKE_HIT_WIDTH, TILE if self.falling else SPIKE_HIT_HEIGHT)
        if self.points_up:
            box.midbottom = self.rect.midbottom
        else:
            box.midtop = self.rect.midtop
        return box

    @property
    def knockback(self) -> tuple[float, float]:
        """(sideways speed, vertical velocity) for whatever it hurts: away from the tips."""
        return SPIKE_KNOCKBACK[0], (-SPIKE_KNOCKBACK[1] if self.points_up else SPIKE_CEILING_KNOCK_DOWN)

    def hurts(self, body: pygame.Rect, prev: pygame.Rect) -> bool:
        """True if `body` (now) touches the spike, having come in from the tip side: it was
        wholly beyond the hitbox's tip edge at `prev` (where it was last frame). Anything
        already overlapping, or coming in from the side, is safe. Falling spikes always hurt."""
        box = self.hitbox
        if not body.colliderect(box):
            return False
        if self.falling:
            return True
        if self.points_up:
            return prev.bottom <= box.top
        return prev.top >= box.bottom

    def anchored(self, level, settled: set) -> bool:
        """Still held up by the tile it's mounted on (or, for a floor spike, a spike below it)."""
        col, row = self.cell
        if self.mount == CEILING:
            return level.is_solid(col, row - 1)
        return level.is_solid(col, row + 1) or (col, row + 1) in settled

    def update(self, dt: float, level, settled: set):
        """`settled` holds the cells of every spike that isn't falling; this keeps it current."""
        if not self.falling:
            if self.anchored(level, settled):
                return
            settled.discard(self.cell)
            self.falling = True
            self.vel_y = 0.0
        # MAX_FALL_SPEED * MAX_DT is under a tile, so checking the cell at the bottom edge
        # after each step can't skip past a floor.
        self.vel_y = min(self.vel_y + GRAVITY * dt, MAX_FALL_SPEED)
        self.y += self.vel_y * dt
        self.rect.y = round(self.y)
        col, row = self.rect.x // TILE, (self.rect.bottom - 1) // TILE
        if level.is_solid(col, row) or (col, row) in settled:
            self.rect.bottom = row * TILE
            self.y = float(self.rect.y)
            self.vel_y = 0.0
            self.falling = False
            self.mount = FLOOR
            settled.add(self.cell)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        art = _art()
        surface.blit(art[self.points_up], (self.rect.x - int(offset.x), self.rect.y - int(offset.y)))


def place_spikes(level, rng, ceiling_runs: int, keep_clear=()) -> list[Spike]:
    """A floor spike in every cell of the level's spike pits, plus `ceiling_runs` groups of up
    to SPIKE_MAX_RUN ceiling spikes side by side. Ceiling groups stay SPIKE_SPACING tiles from
    each other and from the pits, outside every rect in `keep_clear`, and need CEILING_DROP
    open cells below them.
    """
    spikes = [Spike(col, row, FLOOR) for col, row in level.spike_pits]
    taken = list(level.spike_pits)

    def fits(col, row):
        cell = level.cell_rect(col, row)
        return (not level.is_solid(col, row) and level.is_solid(col, row - 1)
                and not any(level.is_solid(col, row + k) for k in range(1, CEILING_DROP + 1))
                and not any(cell.colliderect(r) for r in keep_clear))

    def far_enough(col, row):
        return all(max(abs(col - c), abs(row - r)) > SPIKE_SPACING for c, r in taken)

    spots = [(c, r) for r in range(1, level.rows - 1) for c in range(1, level.cols - 1) if fits(c, r)]
    rng.shuffle(spots)
    placed = 0
    for col, row in spots:
        if placed >= ceiling_runs:
            break
        if not far_enough(col, row):
            continue
        length = rng.randint(1, SPIKE_MAX_RUN)
        run = [col]
        while len(run) < length and fits(run[-1] + 1, row):
            run.append(run[-1] + 1)
        spikes += [Spike(c, row, CEILING) for c in run]
        taken.extend((c, row) for c in run)
        placed += 1
    return spikes


_ART: dict | None = None


def _art() -> dict:
    """Pre-rendered spike tiles, keyed by points_up. Built on first use."""
    global _ART
    if _ART is None:
        up = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        base_h, n = 4, 3
        floor_y = TILE - base_h
        w = TILE / n
        for i in range(n):
            x0, x1 = i * w + 1, (i + 1) * w - 1
            mid = (x0 + x1) / 2
            tip = (mid, floor_y - 22)
            pygame.draw.polygon(up, STEEL, [(x0, floor_y), (x1, floor_y), tip])
            pygame.draw.polygon(up, STEEL_LIGHT, [(x0, floor_y), (mid, floor_y), tip])  # lit side
            pygame.draw.polygon(up, TIP, [(mid - 2, floor_y - 17), (mid + 2, floor_y - 17), tip])
            pygame.draw.polygon(up, STEEL_DARK, [(x0, floor_y), (x1, floor_y), tip], 1)
        pygame.draw.rect(up, BASE, (0, floor_y, TILE, base_h))
        pygame.draw.line(up, STEEL_DARK, (0, floor_y), (TILE - 1, floor_y))
        _ART = {True: up, False: pygame.transform.flip(up, False, True)}
    return _ART
