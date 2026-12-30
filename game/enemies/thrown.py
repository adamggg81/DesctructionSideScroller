"""What miners throw: pickaxes and dynamite, both flying in an arc.

The game resolves what a pickaxe hits (see Game.update_thrown). Dynamite passes through bodies, and
turns into a lit TNT block where it lands (see tnt.Dynamite). These classes only move and draw them.
"""

import pygame

from ..settings import (
    GRAVITY, MAX_FALL_SPEED, MINER_FUSE_HEAD_START, MINER_THROW_HEIGHT, MINER_THROW_SPEED_X, PICKAXE_DAMAGE,
    PICKAXE_KNOCKBACK, PICKAXE_SPINS, TILE, TNT_BLAST_RADIUS, launch_speed,
)
from ..tnt import draw_dynamite, fuse_flashing, fuse_spent
from .base import PhysicsBody

HANDLE = (140, 94, 52)
HANDLE_DARK = (98, 64, 36)
IRON = (176, 184, 196)
IRON_DARK = (112, 120, 134)
SPIN_STEP = 15  # degrees between the pre-rendered angles


def throw_velocity(direction: int) -> pygame.Vector2:
    return pygame.Vector2(direction * MINER_THROW_SPEED_X, -launch_speed(MINER_THROW_HEIGHT))


class Pickaxe:
    damage = PICKAXE_DAMAGE
    knockback = PICKAXE_KNOCKBACK

    def __init__(self, rect: pygame.Rect, direction: int):
        self.rect = rect.copy()
        self.pos = pygame.Vector2(rect.topleft)
        self.vel = throw_velocity(direction)
        self.dir = direction
        self.age = 0.0
        self.alive = True

    @property
    def tip(self) -> tuple[int, int]:
        return self.rect.center

    @staticmethod
    def hurts(enemy) -> bool:
        return enemy.HIT_BY_PICKAXES

    def update(self, dt: float):
        # Under a tile a frame either way (MAX_FALL_SPEED), so it can't skip past anything.
        self.age += dt
        self.vel.y = min(self.vel.y + GRAVITY * dt, MAX_FALL_SPEED)
        self.pos += self.vel * dt
        self.rect.topleft = round(self.pos.x), round(self.pos.y)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        center = self.rect.centerx - int(offset.x), self.rect.centery - int(offset.y)
        draw_pickaxe(surface, center, -self.dir * 360 * PICKAXE_SPINS * self.age, self.dir)


class ThrownDynamite(PhysicsBody):
    """Burning from the moment it's thrown, at the same pace as TNT. Walls and ceilings stop it, and it
    drops from there. Once it has landed, `block` is the TNT block it became."""

    def __init__(self, rect: pygame.Rect, direction: int):
        self.rect = rect.copy()
        self.pos = pygame.Vector2(rect.topleft)
        self.vel = throw_velocity(direction)
        self.dir = direction
        self.on_ground = False
        self.fuse = MINER_FUSE_HEAD_START
        self.age = 0.0
        self.bumped = False   # a wall or ceiling cut its flight short
        self.block = None
        self.burst = False    # went off before it landed

    @property
    def exploded(self) -> bool:
        return self.block.exploded if self.block else self.burst

    @property
    def cell(self) -> tuple[int, int]:
        return self.rect.centerx // TILE, self.rect.centery // TILE

    def threatens(self, body: pygame.Rect) -> bool:
        """True if it has come down, or is about to, with `body` in its blast, give or take half a tile."""
        if not (self.block or self.bumped):
            return False
        x, y = (self.block or self).rect.center
        reach = TNT_BLAST_RADIUS + 1
        return (abs(body.centerx - x) < reach * TILE + body.width / 2
                and abs(body.centery - y) < reach * TILE + body.height / 2)

    def update(self, dt: float, level, blockers=()):
        self.age += dt
        self.fuse += dt
        self.burst = fuse_spent(self.fuse)
        self.apply_physics(dt, level, blockers)
        self.bumped |= bool(self.terrain_hits) or self.hit_blocker

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        center = self.rect.centerx - int(offset.x), self.rect.centery - int(offset.y)
        draw_dynamite(surface, center, self.fuse, fuse_flashing(self.fuse), -self.dir * 400 * self.age)


_PICKAXES: dict[tuple[int, int], pygame.Surface] = {}


def draw_pickaxe(surface: pygame.Surface, center, angle: float, direction: int = 1):
    """A pickaxe about one tile big, turned `angle` degrees counterclockwise from upright."""
    key = round(angle / SPIN_STEP) * SPIN_STEP % 360, direction
    if key not in _PICKAXES:
        art = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
        pygame.draw.line(art, HANDLE_DARK, (17, 6), (17, 30), 4)
        pygame.draw.line(art, HANDLE, (16, 6), (16, 30), 3)
        head = [(1, 13), (8, 5), (16, 2), (24, 5), (31, 13), (23, 9), (16, 8), (9, 9)]
        pygame.draw.polygon(art, IRON, head)
        pygame.draw.polygon(art, IRON_DARK, head, 1)
        pygame.draw.rect(art, IRON_DARK, (13, 3, 7, 7), border_radius=1)
        if direction < 0:
            art = pygame.transform.flip(art, True, False)
        _PICKAXES[key] = pygame.transform.rotate(art, key[0])
    art = _PICKAXES[key]
    surface.blit(art, art.get_rect(center=center))
