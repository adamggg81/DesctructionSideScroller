"""Zombie: slow, relentless, and doesn't care about ledges while it's chasing you."""

import math
import random

import pygame

from ..settings import MAX_DT, TILE, ZOMBIE_ACCEL, ZOMBIE_MEMORY, ZOMBIE_SPEED, ZOMBIE_WANDER_SPEED
from .base import Enemy, approach
from .corpse import Corpse

SKIN = (96, 150, 80)
SHIRT = (70, 70, 110)
PANTS = (60, 50, 40)
WHITE = (255, 255, 255)


class Zombie(Enemy):
    WIDTH_TILES = 1
    HEIGHT_TILES = 2
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    STOMPABLE = True
    COLOR = SKIN

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.memory = 0.0                      # > 0 while chasing
        self.facing = random.choice((-1, 1))
        self.bridge: pygame.Rect | None = None  # one it guards: while idle, it turns back at the ends
        self.wander_timer = random.uniform(1, 3)
        self.wandering = False
        self.anim = random.uniform(0, 10)

    @property
    def chasing(self) -> bool:
        return self.memory > 0

    def think(self, dt, level, player):
        self.track(dt, player)
        self.walk(self.chase(player) if self.chasing else self.idle(dt, level), dt)

    def track(self, dt: float, player):
        """Notices the player within range; remembers briefly after."""
        if self.notices(player):
            self.memory = ZOMBIE_MEMORY
        else:
            self.memory = max(0.0, self.memory - dt)

    def face(self, player):
        dx = player.rect.centerx - self.rect.centerx
        if abs(dx) > 4:
            self.facing = 1 if dx > 0 else -1

    def chase(self, player) -> float:
        """Speed to walk at: straight at the player, ledges or not."""
        self.face(player)
        return self.facing * ZOMBIE_SPEED

    def idle(self, dt: float, level) -> float:
        """Speed to walk at while shuffling around a little, turning at walls and ledges."""
        self.wander_timer -= dt
        if self.wander_timer <= 0:
            self.wandering = not self.wandering
            self.wander_timer = random.uniform(1, 3)
            if self.wandering and random.random() < 0.5:
                self.facing = -self.facing
        if self.hit_wall:
            self.facing = -self.facing
        if self.bridge:  # only within a tile of it: if a chase led it farther off, it wanders as usual
            x, (left, right) = self.rect.centerx, (self.bridge.left, self.bridge.right)
            if left - TILE < x < left + TILE // 2:
                self.facing = 1
            elif right - TILE // 2 < x < right + TILE:
                self.facing = -1
        if self.wandering and self.ledge_ahead(level, self.facing):
            if self.hit_wall or self.ledge_ahead(level, -self.facing):
                self.wandering = False  # no room to walk either way: stand still for now
            else:
                self.facing = -self.facing
        # Don't let leftover speed from a chase carry it over the edge. A hard knockback
        # (faster than it can walk) still does.
        if 0 < abs(self.vel.x) <= ZOMBIE_SPEED + 1 and self.ledge_ahead(level, 1 if self.vel.x > 0 else -1):
            self.vel.x = 0.0
        return self.facing * ZOMBIE_WANDER_SPEED if self.wandering else 0.0

    def walk(self, target: float, dt: float):
        self.vel.x = approach(self.vel.x, target, ZOMBIE_ACCEL * dt)
        if abs(self.vel.x) > 1:
            self.anim += dt * abs(self.vel.x) / 12

    def ledge_ahead(self, level, direction: int) -> bool:
        """True if it's standing on terrain and there's no floor just ahead in `direction`.
        Any drop counts, even one tile: that's how deep a spike pit is."""
        if not level.solid_rects(self.rect.move(0, 1)):
            return False  # in the air, swimming, or on another enemy's head
        look = math.ceil(ZOMBIE_SPEED * MAX_DT)  # at least one frame's movement
        x = self.rect.right - 1 + look if direction > 0 else self.rect.left - look
        return not level.is_solid(x // TILE, self.rect.bottom // TILE)

    def make_corpse(self):
        return ZombieCorpse(self)

    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0
        skin = WHITE if flash else SKIN
        shirt = WHITE if flash else SHIRT
        walking = abs(self.vel.x) > 1
        bob = int(self.anim) % 2 if walking else 0

        # Legs, shirt, head
        step = (3 if int(self.anim) % 2 else -3) if walking else 0
        pygame.draw.rect(surface, PANTS, (r.x + 7 + step, r.bottom - 18, 7, 18))
        pygame.draw.rect(surface, PANTS, (r.right - 14 - step, r.bottom - 18, 7, 18))
        pygame.draw.rect(surface, shirt, (r.x + 4, r.y + 22 + bob, r.width - 8, 26), border_radius=4)
        head = pygame.Rect(r.x + 4, r.y + 2 + bob, r.width - 8, 22)
        pygame.draw.rect(surface, skin, head, border_radius=6)

        # Eyes look the way it's facing; red while chasing
        eye = (230, 40, 40) if self.chasing else (30, 30, 30)
        ex = r.centerx + self.facing * 5
        pygame.draw.rect(surface, eye, (ex - 2, head.y + 7, 4, 4))
        pygame.draw.rect(surface, eye, (ex - 2 - self.facing * 8, head.y + 7, 4, 4))

        # Arms stretched forward
        arm_y = r.y + 26 + bob
        arm_x = r.centerx if self.facing > 0 else r.centerx - 22
        pygame.draw.rect(surface, skin, (arm_x, arm_y, 22, 6), border_radius=3)


class ZombieCorpse(Corpse):
    """Slumps to its knees, then lies face down on the floor, facing the way it fell."""

    SKIN, SHIRT, PANTS = SKIN, SHIRT, PANTS

    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.flashing
        skin = WHITE if flash else self.SKIN
        shirt = WHITE if flash else self.SHIRT
        pants = WHITE if flash else self.PANTS
        f = self.facing

        if self.crumpling:
            # Kneeling, head drooped forward, arms hanging
            pygame.draw.rect(surface, pants, (r.x + 3, r.bottom - 10, r.width - 6, 10), border_radius=3)
            pygame.draw.rect(surface, shirt, (r.x + 5 + f * 2, r.bottom - 30, r.width - 10, 22), border_radius=4)
            head = pygame.Rect(0, 0, r.width - 10, 18)
            head.midbottom = (r.centerx + f * 6, r.bottom - 26)
            pygame.draw.rect(surface, skin, head, border_radius=6)
            pygame.draw.rect(surface, skin, (r.centerx + f * 8 - 3, r.bottom - 26, 6, 18), border_radius=3)
            return

        # Lying flat: measure along the body from the feet (u=0) to the top of the head (u=40)
        left = r.centerx - 20

        def part(u0, u1, top, height, color, radius=3):
            x = left + u0 if f > 0 else left + 40 - u1
            pygame.draw.rect(surface, color, (x, r.bottom - top, u1 - u0, height), border_radius=radius)

        part(0, 13, 7, 6, pants)
        part(10, 28, 11, 11, shirt, 4)
        part(18, 36, 4, 4, skin, 2)     # arm flopped forward along the floor
        part(26, 40, 13, 12, skin, 5)   # head
        if not flash:
            part(31, 35, 8, 2, (30, 30, 30), 0)  # closed eye
