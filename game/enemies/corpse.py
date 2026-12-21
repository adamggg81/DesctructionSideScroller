"""What a defeated enemy leaves behind: a body that crumples, flashes, then explodes."""

import pygame

from ..settings import (
    CORPSE_CRUMPLE_TIME, CORPSE_FLASH_INTERVAL, CORPSE_FLASH_TIME, CORPSE_FLASHES,
    CORPSE_FRICTION, TILE,
)
from .base import PhysicsBody, approach


class Corpse(PhysicsBody):
    """Falls to the floor, flashes CORPSE_FLASHES times once it lands, then explodes.

    Subclasses provide draw(). The game handles the blast itself when update() returns True.
    """

    HEIGHT = 12  # px: a crumpled body lies low on the floor

    def __init__(self, enemy):
        self.rect = pygame.Rect(0, 0, enemy.rect.width, self.HEIGHT)
        self.rect.midbottom = enemy.rect.midbottom
        self.pos = pygame.Vector2(self.rect.topleft)
        self.vel = pygame.Vector2(enemy.vel)
        self.facing = enemy.facing
        self.on_ground = False
        self.hit_wall = False
        self.age = 0.0          # since death: drives the crumple animation
        self.fuse = None        # since landing: drives the flashes; None while still falling
        self.exploded = False

    @property
    def crumpling(self) -> bool:
        return self.age < CORPSE_CRUMPLE_TIME

    @property
    def flashing(self) -> bool:
        """True during each of the flashes, which start one interval after landing."""
        if self.fuse is None:
            return False
        k, into = divmod(self.fuse, CORPSE_FLASH_INTERVAL)
        return 1 <= k <= CORPSE_FLASHES and into < CORPSE_FLASH_TIME

    @property
    def cell(self) -> tuple[int, int]:
        """The grid cell the body lies in; the blast hits the 8 cells around it."""
        return self.rect.centerx // TILE, (self.rect.bottom - 1) // TILE

    def update(self, dt: float, level) -> bool:
        """Returns True on the frame the body explodes."""
        self.age += dt
        if self.on_ground:
            self.vel.x = approach(self.vel.x, 0.0, CORPSE_FRICTION * dt)
        self.apply_physics(dt, level)
        if self.fuse is None and self.on_ground:
            self.fuse = 0.0
        if self.fuse is not None:
            self.fuse += dt
            if self.fuse >= CORPSE_FLASHES * CORPSE_FLASH_INTERVAL + CORPSE_FLASH_TIME:
                self.exploded = True
        return self.exploded

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        pygame.draw.rect(surface, (255, 255, 255) if self.flashing else (120, 40, 40), r)
