"""Zombie: slow, relentless, and doesn't care about ledges while it's chasing you."""

import math
import random

import pygame

from ..settings import MAX_DT, TILE, ZOMBIE_ACCEL, ZOMBIE_MEMORY, ZOMBIE_SPEED, ZOMBIE_WANDER_SPEED
from .base import Enemy, approach
from .corpse import Corpse

SKIN = (96, 150, 80)
SHIRT = (70, 70, 110)
PANTS = (88, 74, 58)
SKIN_DARK, SKIN_LIGHT = (64, 108, 58), (124, 176, 98)
SHIRT_DARK, SHIRT_LIGHT = (48, 48, 80), (92, 92, 134)
PANTS_DARK = (64, 53, 42)
HAIR = (92, 82, 70)
SOCKET = (34, 44, 30)
MOUTH = (62, 24, 26)
BONE = (214, 208, 180)
BLOOD = (118, 34, 34)
BOOT = (78, 56, 38)
EYE_IDLE, EYE_CHASING = (206, 204, 140), (255, 50, 40)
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
        f, cx = self.facing, r.centerx
        walking = abs(self.vel.x) > 1
        bob = int(self.anim) % 2 if walking else 0
        step = (3 if int(self.anim) % 2 else -3) if walking else 0
        top = r.y + bob

        def box(color, x0, y, width, height, **corners):
            """A rect starting `x0` px in front of its middle (behind, if negative), whichever way it faces."""
            x = cx + x0 if f > 0 else cx - x0 - width
            pygame.draw.rect(surface, WHITE if flash else color, (x, y, width, height), **corners)

        def shape(color, points):
            pygame.draw.polygon(surface, WHITE if flash else color, [(cx + f * x, y) for x, y in points])

        # Far arm, behind the body and a little higher
        sway = 1 if math.sin(self.anim * 1.5) > 0 else -1
        self._draw_arm(box, top + 22 - sway, 0, SKIN_DARK, SHIRT_DARK)

        # Legs: the back one still has its boot, the front one is a torn trouser leg and a bare foot
        box(PANTS_DARK, -9 - step, r.bottom - 18, 7, 14)
        box(BOOT, -9 - step, r.bottom - 6, 9, 6, border_radius=2)
        box(SKIN, 3 + step, r.bottom - 9, 5, 9)
        box(SKIN, 3 + step, r.bottom - 3, 8, 3)
        box(PANTS, 2 + step, r.bottom - 18, 7, 10)
        shape(PANTS, [(2 + step, r.bottom - 9), (5 + step, r.bottom - 9), (3 + step, r.bottom - 4)])
        shape(PANTS, [(6 + step, r.bottom - 9), (9 + step, r.bottom - 9), (8 + step, r.bottom - 6)])

        # Shirt with a ragged hem, and a hole in it down to the ribs
        box(SHIRT, -11, top + 22, 22, 22, border_radius=4)
        for x, drop in ((-11, 6), (-6, 3), (-1, 6), (5, 4)):
            shape(SHIRT, [(x, top + 42), (x + 6, top + 42), (x + 3, top + 43 + drop)])
        box(SHIRT_DARK, -11, top + 25, 3, 17)
        box(SHIRT_LIGHT, -5, top + 23, 9, 1)  # collar
        box(MOUTH, -5, top + 33, 9, 8, border_radius=2)
        for y in (34, 37, 40):
            box(BONE, -4, top + y, 7, 1)
        box(BLOOD, 5, top + 35, 3, 5)
        box(BLOOD, 6, top + 40, 1, 3)

        # Head: sunken eyes, hanging jaw, a stitched gash and what's left of its hair
        box(SKIN, -11, top + 3, 22, 18, border_radius=6)
        box(SKIN, -4, top + 17, 14, 6, border_radius=2)   # jaw
        box(SKIN_DARK, -11, top + 9, 3, 8)                # shaded back of the head
        box(SKIN_DARK, -7, top + 12, 2, 4)                # ear
        box(SKIN_LIGHT, 1, top + 5, 7, 1)
        for x in (-3, 4):
            box(SOCKET, x, top + 8, 6, 6, border_radius=2)
        box(SKIN_DARK, 3, top + 14, 2, 2)                 # nose
        box(MOUTH, 0, top + 17, 9, 4)
        for x in (1, 6):
            box(BONE, x, top + 17, 2, 2)
        box(BONE, 4, top + 19, 2, 2)
        box(BLOOD, -7, top + 6, 5, 1)
        for x in (-6, -4):
            box(HAIR, x, top + 5, 1, 3)
        shape(HAIR, [(-11, top + 10), (-11, top + 5), (-8, top + 1), (-5, top + 3), (-3, top), (0, top + 3),
                     (3, top + 1), (4, top + 4), (-6, top + 5), (-9, top + 10)])

        # Eyes look the way it's facing; red while chasing. They show even while it flashes.
        eye = EYE_CHASING if self.chasing else SOCKET if flash else EYE_IDLE
        for x in (0, 6):
            pygame.draw.rect(surface, eye, (cx + x if f > 0 else cx - x - 3, top + 10, 3, 3))

        # Near arm, over everything
        self._draw_arm(box, top + 27 + sway, -5, SKIN, SHIRT_LIGHT)

    def _draw_arm(self, box, y: int, shoulder: int, skin, sleeve):
        """An arm stretched forward from `shoulder`, with a torn sleeve and clawing fingers."""
        reach = 22 - shoulder
        box(skin, shoulder, y, reach - 3, 5, border_radius=2)
        box(skin, 17, y - 1, 3, 6)            # hand
        for finger, length in ((-1, 3), (1, 4), (4, 3)):
            box(skin, 19, y + finger, length, 1)
        box(sleeve, shoulder, y - 1, 11, 7, border_radius=2)
        box(sleeve, shoulder + 10, y, 2, 2)   # frayed cuff
        box(sleeve, shoulder + 10, y + 4, 3, 1)


class ZombieCorpse(Corpse):
    """Slumps to its knees, then lies face down on the floor, facing the way it fell."""

    SKIN, SHIRT, PANTS = SKIN, SHIRT, PANTS

    def draw(self, surface, offset):
        self.draw_body(surface, offset)
        self.draw_details(surface, offset)

    def draw_details(self, surface, offset):
        """What tells this body from a miner's, drawn over it."""
        if self.flashing:
            return  # all white
        x, bottom, f = self.rect.centerx - int(offset.x), self.rect.bottom - int(offset.y), self.facing

        def box(color, x0, up, width, height, **corners):
            left = x + x0 if f > 0 else x - x0 - width
            pygame.draw.rect(surface, color, (left, bottom - up, width, height), **corners)

        if self.crumpling:
            box(SHIRT_DARK, -9, 28, 3, 17)
            box(MOUTH, -4, 21, 7, 8, border_radius=2)          # ribs through the shirt
            for up in (20, 17, 14):
                box(BONE, -3, up, 5, 1)
            box(HAIR, -5, 44, 16, 4, border_radius=2)          # hair, bowed face below it
            box(HAIR, -5, 42, 4, 8)
            box(SOCKET, 10, 36, 5, 3)
            box(MOUTH, 9, 30, 6, 2)
        else:
            box(BOOT, -21, 8, 5, 8, border_radius=2)
            box(SHIRT_DARK, -10, 3, 16, 2)
            box(MOUTH, -6, 9, 8, 4, border_radius=1)
            for x0 in (-5, -2, 1):
                box(BONE, x0, 9, 1, 4)
            box(HAIR, 8, 14, 11, 3, border_radius=1)
            box(HAIR, 17, 13, 3, 6)
            for x0 in (16, 18):                                # fingers
                box(SKIN_DARK, x0, 2, 1, 2)

    def draw_body(self, surface, offset):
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
