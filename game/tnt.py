"""TNT: a 1x1 explosive block. Striking it, shooting it with an arrow, catching it in a
blast or sinking it in lava lights it: it flashes TNT_FLASHES times, the way a defeated enemy's
body does, then explodes. The game resolves the blast (see Game.explode); this module burns the
fuse and draws TNT. How it rests, falls and gets pushed is in push_block.py. Lit blocks fall
and can be pushed too.
"""

import pygame

from .push_block import PushBlock
from .settings import TILE, TNT_FLASH_INTERVAL, TNT_FLASH_TIME, TNT_FLASHES
from .tiles import DYNAMITE, TNT

RED = (196, 44, 36)
RED_DARK = (130, 26, 24)
RED_LIGHT = (232, 92, 72)
BAND = (236, 224, 196)
LETTER = (32, 24, 24)
FUSE = (90, 80, 70)
SPARK = (255, 220, 90)
COLOR = RED  # debris color when it blows up


def fuse_flashing(fuse: float) -> bool:
    """True during each of the flashes, which start one interval after it's lit."""
    k, into = divmod(fuse, TNT_FLASH_INTERVAL)
    return 1 <= k <= TNT_FLASHES and into < TNT_FLASH_TIME


def fuse_spent(fuse: float) -> bool:
    return fuse >= TNT_FLASHES * TNT_FLASH_INTERVAL + TNT_FLASH_TIME


class Tnt(PushBlock):
    TILE_ID = TNT

    def __init__(self, col: int, row: int):
        super().__init__(col, row)
        self.fuse = None      # seconds since it was lit; None while unlit
        self.exploded = False

    @property
    def lit(self) -> bool:
        return self.fuse is not None

    @property
    def flashing(self) -> bool:
        return self.fuse is not None and fuse_flashing(self.fuse)

    def ignite(self) -> bool:
        """Light the fuse. Returns False if it was already burning."""
        if self.fuse is not None:
            return False
        self.fuse = 0.0
        return True

    def update(self, dt: float, level, floor_cells: set, bodies: list[pygame.Rect]) -> bool:
        """Fall if unsupported (see PushBlock.update), and burn the fuse.
        Returns True on the frame it explodes; the caller then removes it from the grid."""
        super().update(dt, level, floor_cells, bodies)
        if self.fuse is not None:
            self.fuse += dt
            self.exploded = fuse_spent(self.fuse)
        return self.exploded

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        pos = (self.rect.x - int(offset.x), self.rect.y - int(offset.y))
        art = _art()
        surface.blit(art["flash" if self.flashing else "block"], pos)
        if self.lit and not self.flashing:  # a spark fizzing on the fuse
            x, y = pos[0] + TILE // 2 + 3, pos[1] + 3
            size = 2 + int(self.fuse * 20) % 2
            pygame.draw.circle(surface, SPARK, (x, y), size)


class Dynamite(Tnt):
    """A miner's dynamite once it has landed: TNT in every way but its looks, and already burning.
    Liquid flows through its cell, since the bundle doesn't fill it."""

    TILE_ID = DYNAMITE
    HOLDS_LIQUID = False  # see OPEN_TILES in liquid.py

    def __init__(self, thrown):
        """`thrown` is the ThrownDynamite that just landed. This lines up with the nearest column, still
        loose: like any falling block it settles into the grid, or drops on if there's no floor there."""
        super().__init__(round(thrown.rect.x / TILE), (thrown.rect.bottom - 1) // TILE)
        self.in_grid = False
        self.fuse = thrown.fuse

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        center = self.rect.centerx - int(offset.x), self.rect.centery - int(offset.y)
        draw_dynamite(surface, center, self.fuse, self.flashing)


_DYNAMITE: dict[tuple[int, bool], pygame.Surface] = {}


def draw_dynamite(surface: pygame.Surface, center, fuse: float, flashing: bool, angle: float = 0.0):
    """A one-tile bundle of dynamite with a sparking fuse, turned `angle` degrees counterclockwise."""
    angle = round(angle / 15) * 15 % 360
    if (angle, flashing) not in _DYNAMITE:
        art = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        white = (255, 255, 255)
        for x in (3, 12, 21):
            pygame.draw.rect(art, white if flashing else RED, (x, 7, 8, 25), border_radius=2)
            if not flashing:
                pygame.draw.line(art, RED_LIGHT, (x + 2, 9), (x + 2, 29), 2)
                pygame.draw.line(art, RED_DARK, (x + 7, 9), (x + 7, 29), 1)
        pygame.draw.rect(art, white if flashing else BAND, (2, 16, 28, 6))
        pygame.draw.lines(art, white if flashing else FUSE, False, [(16, 7), (17, 4), (20, 2)], 2)
        _DYNAMITE[angle, flashing] = pygame.transform.rotate(art, angle)
    art = _DYNAMITE[angle, flashing]
    surface.blit(art, art.get_rect(center=center))
    if not flashing:
        spark = pygame.Vector2(5, -14).rotate(-angle) + center
        pygame.draw.circle(surface, SPARK, spark, 2 + int(fuse * 20) % 2)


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
