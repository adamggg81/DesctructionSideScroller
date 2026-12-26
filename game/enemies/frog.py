"""Frog: chases like a zombie, but gets around only by hopping, and leaps far higher out of water.
Its spiked helmet hurts anyone who stomps on it, and breaks the first tile it bumps overhead on each hop."""

import random

import pygame

from ..settings import (
    FROG_FRICTION, FROG_HOP_HEIGHT, FROG_HOP_SPEED_X, FROG_IDLE_HOP_HEIGHT, FROG_IDLE_HOP_SPEED_X,
    FROG_IDLE_TIME, FROG_MEMORY, FROG_REST_TIME, FROG_SCOOT_SPEED, FROG_WATER_HOP_HEIGHT, GRAVITY,
    JUMP_MARGIN, TILE, launch_speed,
)
from .base import Enemy, approach

SKIN = (92, 178, 62)
SHADE = (58, 124, 44)
BELLY = (206, 222, 140)
HELMET = (120, 126, 140)
HELMET_RIM = (78, 82, 96)
SPIKE = (225, 230, 238)
WHITE = (255, 255, 255)

LOOK = 8            # px ahead it checks for a low ceiling
SQUAT_TIME = 0.15   # s before a chasing hop that it visibly crouches


class Frog(Enemy):
    WIDTH_TILES = 1
    HEIGHT_TILES = 1
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    STOMPABLE = False       # the spike on its helmet: landing on it hurts the player instead
    COLOR = SKIN

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.facing = random.choice((-1, 1))
        self.memory = 0.0       # > 0 while chasing
        self.rest = random.uniform(*FROG_IDLE_TIME)  # s on the ground until the next hop
        self.hop_speed = None   # sideways speed of the hop in progress, fixed at takeoff
        self.smashing = False   # in a hop that hasn't broken a tile yet: the first one its spike hits breaks
        self.scooting = False   # shuffling along under a ceiling too low to hop
        self.anim = 0.0

    @property
    def chasing(self) -> bool:
        return self.memory > 0

    def think(self, dt, level, player):
        # Notices the player within range; remembers briefly after.
        if self.notices(player):
            self.memory = FROG_MEMORY
            self.rest = min(self.rest, FROG_REST_TIME)  # cuts a long idle sit short
        else:
            self.memory = max(0.0, self.memory - dt)

        if self.hurt_timer > 0:
            self.hop_speed = None  # knocked out of its hop
        if self.hop_speed is None:
            self.smashing = False
        else:
            if not (self.on_ground and self.vel.y >= 0):
                self.vel.x = self.hop_speed  # bumps zero vel.x; keep pushing, to get over a ledge
                return
            self.hop_speed = None
            self.smashing = False
            self.rest = FROG_REST_TIME if self.chasing else random.uniform(*FROG_IDLE_TIME)
        if not self.on_ground:
            return  # falling

        dx = player.rect.centerx - self.rect.centerx
        if self.chasing and abs(dx) > 4:
            self.facing = 1 if dx > 0 else -1

        cramped = self.cramped(level)
        if self.scooting and not (self.chasing and cramped):
            self.scooting = False
            self.rest = FROG_REST_TIME  # out in the open: squat before hopping, as a warning
        self.rest = max(0.0, self.rest - dt)
        if self.rest <= 0:
            if not self.chasing:
                self.idle_hop(level)
            elif cramped:
                self.scooting = True
            else:
                # Straight at the player, ledges or not
                height = FROG_WATER_HOP_HEIGHT if self.wading.in_water else FROG_HOP_HEIGHT
                self.hop(height, FROG_HOP_SPEED_X)
                self.noise = "croak"  # the game skips some when lots of frogs are hopping

        if self.scooting:
            self.vel.x = self.facing * FROG_SCOOT_SPEED if abs(dx) > 4 else 0.0
            self.anim += dt * abs(self.vel.x) / 8
        elif self.hop_speed is None:
            self.vel.x = approach(self.vel.x, 0.0, FROG_FRICTION * dt)

    def move(self, dt, level, blockers):
        super().move(dt, level, blockers)
        if not self.smashing:
            return
        # Only tiles right above it: ones it bumped sideways are flush with its side, not over it
        above = [t for t in self.terrain_hits
                 if t.bottom <= self.rect.top and t.left < self.rect.right and t.right > self.rect.left]
        if above:
            # Bumped two at once: the one it hit most squarely. Metal or TNT withstands it.
            tile = min(above, key=lambda t: self.center.distance_squared_to(t.center))
            self.digs.append((tile.centerx // TILE, tile.centery // TILE))
            self.smashing = False

    def hop(self, height: float, speed_x: float):
        """Take off the way it's facing. It can't steer until it lands."""
        self.hop_speed = self.facing * speed_x
        self.smashing = True
        # The margin makes up for what frame-step physics loses, so it really clears `height` tiles
        self.vel.update(self.hop_speed, -launch_speed(height + JUMP_MARGIN / TILE))

    def idle_hop(self, level):
        """A small hop, if there's somewhere to land; otherwise turn around and sit a while longer."""
        if self.idle_landing_ok(level):
            self.hop(FROG_IDLE_HOP_HEIGHT, FROG_IDLE_HOP_SPEED_X)
            return
        self.facing = -self.facing
        self.rest = random.uniform(*FROG_IDLE_TIME)

    def idle_landing_ok(self, level) -> bool:
        """True if an idle hop has a clear way to level floor, or into water, which frogs like. Never into lava."""
        air_time = 2 * launch_speed(FROG_IDLE_HOP_HEIGHT + JUMP_MARGIN / TILE) / GRAVITY
        landing = self.rect.move(round(self.facing * FROG_IDLE_HOP_SPEED_X * air_time), 0)
        if level.solid_rects(self.rect.union(landing)) or level.solid_rects(self.rect.move(0, -TILE // 2)):
            return False
        if level.lava.sense(landing.union(landing.move(0, TILE)))[0] > 0:
            return False
        row = landing.bottom // TILE
        if all(level.is_solid(x // TILE, row) for x in (landing.left, landing.right - 1)):
            return True
        return level.water.sense(landing.move(0, TILE))[0] > 0

    def cramped(self, level) -> bool:
        """True if there's no headroom to hop, here or just ahead, but there is room to move forward."""
        ahead = self.rect.move(self.facing * LOOK, 0)
        if level.solid_rects(ahead):
            return False
        return bool(level.solid_rects(self.rect.union(ahead).move(0, -TILE // 2)))

    # ---------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0
        skin, shade, belly = (WHITE,) * 3 if flash else (SKIN, SHADE, BELLY)
        f, cx = self.facing, r.centerx

        if not self.on_ground:
            # Stretched out, hind legs trailing on the way up and tucked forward on the way down
            foot_y = r.bottom - 2 if self.vel.y < 0 else r.bottom - 6
            pygame.draw.line(surface, shade, (cx - f * 6, r.y + 20), (cx - f * 14, foot_y), 5)
            pygame.draw.line(surface, shade, (cx + f * 5, r.y + 20), (cx + f * 12, r.y + 26), 4)
            body = pygame.Rect(r.x + 3, r.y + 11, 26, 15)
        else:
            squat = self.scooting or (self.chasing and self.rest < SQUAT_TIME)
            top = r.y + (15 if squat else 11)
            step = (2 if int(self.anim) % 2 else -2) if self.scooting else 0
            body = pygame.Rect(r.x + 3, top, 26, r.bottom - 3 - top)
            # Folded hind leg and foot, then the front foot
            pygame.draw.ellipse(surface, shade, (cx - f * 8 - 8, r.bottom - 14, 16, 12))
            pygame.draw.rect(surface, shade, (cx - f * 8 - 8 + step, r.bottom - 4, 16, 4), border_radius=2)
            pygame.draw.rect(surface, shade, (cx + f * 9 - 5 - step, r.bottom - 4, 10, 4), border_radius=2)

        pygame.draw.ellipse(surface, skin, body)
        pygame.draw.ellipse(surface, belly, (cx + f * 4 - 8, body.bottom - 7, 16, 6))
        # Bulging eye on top of the head; its pupil is red while chasing
        eye = (cx + f * 7, body.y + 1)
        pygame.draw.circle(surface, skin, eye, 6)
        pygame.draw.circle(surface, WHITE, eye, 4)
        pygame.draw.circle(surface, (230, 40, 40) if self.chasing else (30, 30, 30), (eye[0] + f, eye[1]), 2)
        mouth_y = body.y + 9
        pygame.draw.line(surface, shade, (cx + f * 4, mouth_y), (cx + f * 12, mouth_y - 1), 2)

        # Tiny helmet behind the eye, with a spike on top
        helmet, rim, spike = (WHITE,) * 3 if flash else (HELMET, HELMET_RIM, SPIKE)
        hx, hy = cx - f * 4, body.y + 2  # middle of the rim
        pygame.draw.polygon(surface, spike, [(hx - 3, hy - 5), (hx + 3, hy - 5), (hx, hy - 14)])
        pygame.draw.rect(surface, helmet, (hx - 6, hy - 6, 12, 7), border_top_left_radius=5, border_top_right_radius=5)
        pygame.draw.rect(surface, rim, (hx - 7, hy, 14, 2))
