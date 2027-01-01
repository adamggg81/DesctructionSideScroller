"""Miner: chases like a zombie, lobbing pickaxes over your head and now and then a stick of dynamite.

Its throws come down a few tiles away, so the safe place to be is right in front of it. At a ledge it
walks off if you're below, and otherwise takes a blind running jump. It also jumps over low obstacles, other enemies included.
One guarding a bridge stays behind its posts until you've set foot on it.
"""

import random

import pygame

from ..settings import (
    MINER_BELOW_MARGIN, MINER_CLIMB_CLEARANCE, MINER_CLIMB_HEIGHT, MINER_DYNAMITE_CHANCE, MINER_HEAD_HOP,
    MINER_JUMP_HEIGHT, MINER_JUMP_SPEED_X, MINER_LEAP_COOLDOWN, MINER_NOTICE_FLASH, MINER_RETREAT_SPEED,
    MINER_THROW_COOLDOWN, MINER_THROW_HEADROOM, MINER_THROW_RANGE, MINER_WINDUP_TIME, TILE, launch_speed,
)
from ..tnt import draw_dynamite
from .thrown import Pickaxe, ThrownDynamite, draw_pickaxe
from .zombie import Zombie, ZombieCorpse

SKIN = (222, 176, 140)
SHIRT = (150, 62, 48)
OVERALLS = (62, 78, 112)
BOOTS = (58, 42, 32)
BEARD = (166, 168, 174)
BEARD_DARK = (120, 122, 130)
HELMET = (226, 178, 48)
HELMET_DARK = (160, 118, 30)
LAMP = (255, 246, 190)
WHITE = (255, 255, 255)

TOUCH_LOOK = 3  # px ahead that counts as running into an enemy: one walking away keeps a hair's breadth in front
BLAST_LOOK = TILE // 2  # px it stays away from the edge of a blast while it waits
JUMP_REACH = 4 * TILE   # px a jump can carry it


class Miner(Zombie):
    MAX_HEALTH = 1
    HIT_BY_PICKAXES = False  # miners' pickaxes pass through each other
    COLOR = BEARD

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.cooldown = MINER_THROW_COOLDOWN * random.uniform(0.2, 0.5)  # first throw comes a bit sooner
        self.windup = 0.0       # > 0 while holding a throw overhead; it flies when this runs out
        self.holding_dynamite = False
        self.low_throw = False  # no room overhead: it holds the dynamite in front of it instead
        self.dynamite = None    # the one it threw, until that explodes
        self.jump_dir = 0       # -1 or 1 during a jump off a ledge or over an obstacle

        self.blockers = ()      # the other enemies' rects, kept from update() for looking ahead
        self.explosives = []    # everything about to explode, and
        self.miners = []        # all the miners; the game keeps both up to date
        self.fleeing = 0        # -1 or 1 while backing away from a blast
        self.leap_timer = 0.0   # jumps over other enemies wait for this to run out
        self.bridge_entered = False  # the player has been on the bridge it guards, if any

    # --------------------------------------------------------------------- AI
    def update(self, dt, level, player, blockers=()):
        self.blockers = blockers
        super().update(dt, level, player, blockers)

    def think(self, dt, level, player):
        self.track(dt, player)
        holding = self.holds_bridge(player)
        self.cooldown = max(0.0, self.cooldown - dt)
        self.leap_timer = max(0.0, self.leap_timer - dt)
        if self.dynamite and self.dynamite.exploded:
            self.dynamite = None

        if self.jump_dir:
            if not (self.on_ground and self.vel.y >= 0):
                self.vel.x = self.jump_dir * MINER_JUMP_SPEED_X  # sideways bumps zero vel.x; keep pushing
                return
            self.jump_dir = 0

        self.fleeing = self.flee_direction(level)
        if self.fleeing:
            self.flee(dt, level)
        elif self.windup > 0:
            self.face(player)
            self.windup -= dt
            if self.windup <= 0:
                self.throw(level)
            self.walk(0.0, dt)
        elif self.dynamite:
            self.walk(0.0, dt)  # stands and waits for it to go off
        elif self.may_throw(player):
            self.wind_up(level)
            self.walk(0.0, dt)
        elif self.chasing:
            target = self.chase(player)
            height = self.jump_height(level, player) if self.on_ground and not holding else 0
            if self.blast_ahead(self.facing, JUMP_REACH if height else BLAST_LOOK):
                self.walk(0.0, dt)  # waits at the edge until it's over
            elif holding and (self.obstacle_ahead(level, self.facing) or self.ledge_ahead(level, self.facing)):
                self.walk(0.0, dt)  # waits at the post, or at a hole in the bridge
            elif height:
                self.jump(self.facing, height)
            else:
                self.walk(target, dt)
        else:
            target = self.idle(dt, level)
            self.walk(0.0 if self.blast_ahead(self.facing, BLAST_LOOK) else target, dt)

    def holds_bridge(self, player) -> bool:
        """True while it's on the bridge it guards and the player hasn't been there yet, posts included. Until
        then it doesn't jump, except to get away from a blast."""
        if not self.bridge or self.bridge_entered:
            return False
        area = self.bridge.inflate(2 * TILE, 0)  # with the posts
        area.update(area.x, area.y - 3 * TILE, area.width, area.height + 3 * TILE)
        self.bridge_entered = area.collidepoint(player.rect.center)
        return not self.bridge_entered and area.collidepoint(self.rect.center)

    def jump_height(self, level, player) -> float:
        """How high to jump, in tiles, if something ahead calls for it while it's chasing. 0 if not."""
        obstacle = self.obstacle_ahead(level, self.facing)
        if obstacle:
            return obstacle + MINER_CLIMB_CLEARANCE
        if self.on_a_head(level):
            return MINER_HEAD_HOP  # else it would ride along on one that walks as fast
        enemy = self.enemy_ahead(level, self.facing, player)
        if enemy:
            return enemy + MINER_CLIMB_CLEARANCE
        below = player.rect.bottom - self.rect.bottom >= MINER_BELOW_MARGIN * TILE
        return MINER_JUMP_HEIGHT if not below and self.ledge_ahead(level, self.facing) else 0

    # -------------------------------------------------------- keeping clear of blasts
    def blasts(self) -> list[pygame.Rect]:
        """Where the explosives it knows about will hit, plus half a tile to be safe. It knows about its own
        dynamite once that has come down, and notices anything else at flash MINER_NOTICE_FLASH."""
        mine = self.dynamite and (self.dynamite.block or self.dynamite)
        return [e.blast.inflate(TILE, TILE) for e in self.explosives
                if e.source is mine or e.flashes >= MINER_NOTICE_FLASH]

    def flee_direction(self, level) -> int:
        """-1 or 1 to back away from a blast, or to let another miner that's backing into it get away. Otherwise 0."""
        zones = [zone for zone in self.blasts() if zone.colliderect(self.rect)]
        if zones:
            left = self.rect.right - min(zone.left for zone in zones)
            right = max(zone.right for zone in zones) - self.rect.left
            if self.fleeing:
                way = self.fleeing  # sticks with it, or it would turn back as soon as it left a wall
            elif left == right or (len(zones) == 1 and self.dynamite and not self.dynamite.block):
                # Right on top of it, as when its own dynamite bounced straight back off a wall. Or that's still in
                # the air, having bumped a low ceiling: it may be level with the miner now, but it's flying ahead
                way = -self.facing
            else:
                way = -1 if left < right else 1
            # Backed up to a wall, it runs the other way, unless it's only in the half tile of extra room
            caught = any(zone.inflate(-TILE, -TILE).colliderect(self.rect) for zone in zones)
            if caught and self.walled_in(level, way) and not self.walled_in(level, -way):
                return -way
            return way
        for other in self.miners:
            if (other is not self and other.alive and other.fleeing
                    and other.rect.move(other.fleeing * TOUCH_LOOK, 0).colliderect(self.rect)
                    and not self.blast_ahead(other.fleeing, BLAST_LOOK)):
                return other.fleeing
        return 0

    def walled_in(self, level, direction: int) -> bool:
        """Up against terrain on that side that it can't jump over."""
        return bool(level.solid_rects(self.rect.move(direction, 0))) and not self.obstacle_ahead(level, direction)

    def flee(self, dt: float, level):
        self.windup = 0.0  # drops what it was about to throw
        self.facing = -self.fleeing  # keeps its eyes on it
        height = 0
        if self.on_ground:
            height = self.obstacle_ahead(level, self.fleeing) or self.enemy_ahead(level, self.fleeing)
        if height:
            self.jump(self.fleeing, height + MINER_CLIMB_CLEARANCE)
        else:
            self.walk(self.fleeing * MINER_RETREAT_SPEED, dt)

    def blast_ahead(self, direction: int, distance: float) -> bool:
        """True if going that many px in `direction` would take it into a blast."""
        path = self.rect.union(self.rect.move(direction * distance, 0))
        return path.collidelist(self.blasts()) != -1

    # ---------------------------------------------------------------- jumping
    def jump(self, direction: int, height: float):
        self.jump_dir = direction
        self.vel.update(direction * MINER_JUMP_SPEED_X, -launch_speed(height))

    def obstacle_ahead(self, level, direction: int) -> int:
        """Height in tiles of the terrain it's walking into, if it can jump onto that: at most
        MINER_CLIMB_HEIGHT, with room to rise and to stand on top. Otherwise 0."""
        col = (self.rect.right if direction > 0 else self.rect.left - 1) // TILE
        feet = (self.rect.bottom - 1) // TILE
        for height in range(1, MINER_CLIMB_HEIGHT + 1):
            top = feet - height  # the lowest row its body would be in, up there
            if (level.is_solid(col, top + 1) and not any(level.is_solid(col, top - k) for k in range(self.HEIGHT_TILES))
                    and not level.solid_rects(self.rect.move(0, -height * TILE))):
                return height
        return 0

    def enemy_ahead(self, level, direction: int, player=None) -> float:
        """Height in tiles of the enemy blocking its way (to `player`, if given), if it can jump over that: the same
        limits as in obstacle_ahead(). Otherwise 0, also for a while after the last time it wasn't. One that has
        already reached the player isn't in the way."""
        if self.leap_timer > 0:
            return 0
        others = [b for b in self.blockers if b is not self.rect and not b.colliderect(self.rect)]
        reach = self.rect.move(direction * TOUCH_LOOK, 0)
        ahead = [b for b in others if reach.colliderect(b)
                 and (not player or (player.rect.centerx - b.centerx) * direction > TILE / 2)]
        if not ahead:
            return 0
        rise = self.rect.bottom - min(b.top for b in ahead)
        if rise > MINER_CLIMB_HEIGHT * TILE:
            return 0
        for room in (self.rect.move(0, -rise), self.rect.move(direction * TILE, -rise)):
            if level.solid_rects(room) or room.collidelist(others) != -1:
                return 0
        self.leap_timer = MINER_LEAP_COOLDOWN
        return rise / TILE

    def on_a_head(self, level) -> bool:
        """Standing on another enemy, with no terrain underfoot."""
        below = self.rect.move(0, 1)
        return not level.solid_rects(below) and any(
            b is not self.rect and below.colliderect(b) and not self.rect.colliderect(b) for b in self.blockers)

    # --------------------------------------------------------------- throwing
    def overhead(self, tiles: int = 1) -> pygame.Rect:
        """The space right above its head, where throws start from."""
        return pygame.Rect(self.rect.x, self.rect.top - tiles * TILE, TILE, tiles * TILE)

    def may_throw(self, player) -> bool:
        return (self.cooldown <= 0 and self.on_ground and not player.dead and self.notices(player)
                and abs(player.rect.centerx - self.rect.centerx) <= MINER_THROW_RANGE * TILE)

    def wind_up(self, level):
        """Raise a pickaxe or, now and then, dynamite. Under a ceiling too low for pickaxes it's always dynamite."""
        cramped = bool(level.solid_rects(self.overhead(MINER_THROW_HEADROOM)))
        self.holding_dynamite = cramped or random.random() < MINER_DYNAMITE_CHANCE
        if self.holding_dynamite:
            self.noise = "fuse"
        self.windup = MINER_WINDUP_TIME
        self.low_throw = bool(level.solid_rects(self.overhead()))

    def throw(self, level):
        self.windup = 0.0
        self.cooldown = MINER_THROW_COOLDOWN
        start = self.overhead()
        if level.solid_rects(start):
            if not self.holding_dynamite:
                return  # got knocked under something since it raised its arms
            start.top = self.rect.top  # from its own space: it bumps the ceiling and drops just ahead
        if self.holding_dynamite:
            self.dynamite = ThrownDynamite(start, self.facing)
            self.thrown.append(self.dynamite)
        else:
            self.thrown.append(Pickaxe(start, self.facing))
        self.noise = "throw"

    def make_corpse(self):
        return MinerCorpse(self)

    # ---------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0

        def c(color):
            return WHITE if flash else color

        f, cx = self.facing, r.centerx
        walking = abs(self.vel.x) > 1
        bob = int(self.anim) % 2 if walking else 0
        step = (3 if int(self.anim) % 2 else -3) if walking else 0
        top = r.y + bob

        # Legs and boots, shirt, overalls
        for x in (r.x + 7 + step, r.right - 14 - step):
            pygame.draw.rect(surface, c(OVERALLS), (x, r.bottom - 18, 7, 14))
            pygame.draw.rect(surface, c(BOOTS), (x - (f < 0), r.bottom - 5, 8, 5))
        pygame.draw.rect(surface, c(SHIRT), (r.x + 5, top + 21, r.width - 10, 27), border_radius=4)
        pygame.draw.rect(surface, c(OVERALLS), (r.x + 7, top + 32, r.width - 14, 16))
        pygame.draw.line(surface, c(OVERALLS), (cx - 6, top + 22), (cx - 6, top + 34), 3)
        pygame.draw.line(surface, c(OVERALLS), (cx + 6, top + 22), (cx + 6, top + 34), 3)

        # Head, beard down over the chest, and helmet with a lamp
        pygame.draw.rect(surface, c(SKIN), (cx - 9, top + 3, 18, 19), border_radius=6)
        eye = (200, 40, 30) if self.chasing else (30, 30, 30)
        pygame.draw.rect(surface, eye, (cx + f * 5 - 2, top + 10, 3, 4))
        pygame.draw.rect(surface, eye, (cx - 2, top + 10, 3, 4))
        pygame.draw.polygon(surface, c(BEARD), [
            (cx - f * 8, top + 11), (cx - f * 4, top + 16), (cx + f * 10, top + 16), (cx + f * 11, top + 24),
            (cx + f * 6, top + 35), (cx + f * 2, top + 31), (cx - f * 5, top + 25)])
        pygame.draw.line(surface, c(BEARD_DARK), (cx + f * 2, top + 18), (cx + f * 7, top + 18), 2)  # mouth
        pygame.draw.line(surface, c(BEARD_DARK), (cx + f * 5, top + 23), (cx + f * 5, top + 31), 1)
        pygame.draw.rect(surface, c(HELMET), (cx - 10, top, 20, 9), border_top_left_radius=8, border_top_right_radius=8)
        pygame.draw.line(surface, c(HELMET_DARK), (cx - 11 - (f < 0) * 2, top + 8), (cx + 10 + (f > 0) * 2, top + 8), 2)
        pygame.draw.circle(surface, c(LAMP), (cx + f * 8, top + 4), 3)

        # Arms: straight up holding the next throw, or swinging at its sides
        shoulder = r.y + 26 + bob
        if self.windup > 0 and self.low_throw:
            held = cx + f * 12, shoulder + 4
            draw_dynamite(surface, held, MINER_WINDUP_TIME - self.windup, False)
            pygame.draw.line(surface, c(SHIRT), (cx - f * 4, shoulder), (cx + f * 2, shoulder + 8), 5)
            pygame.draw.line(surface, c(SKIN), (cx + f * 2, shoulder + 8), (cx + f * 9, shoulder + 8), 4)
        elif self.windup > 0:
            held = cx, r.y - TILE // 2
            for side in (-1, 1):
                pygame.draw.line(surface, c(SHIRT), (cx + side * 9, shoulder), (cx + side * 9, r.y + 12), 5)
                pygame.draw.line(surface, c(SKIN), (cx + side * 9, r.y + 12), (cx + side * 5, r.y - 6), 4)
            if self.holding_dynamite:
                draw_dynamite(surface, held, MINER_WINDUP_TIME - self.windup, False)
            else:
                draw_pickaxe(surface, held, f * 25, f)
        else:
            swing = step * 2 * f
            pygame.draw.line(surface, c(SHIRT), (cx + f * 2, shoulder), (cx + f * (4 + swing // 2), shoulder + 10), 5)
            pygame.draw.line(surface, c(SKIN), (cx + f * (4 + swing // 2), shoulder + 10),
                             (cx + f * (8 + swing), shoulder + 17), 4)


class MinerCorpse(ZombieCorpse):
    SKIN, SHIRT, PANTS = SKIN, SHIRT, OVERALLS

    def draw(self, surface, offset):
        super().draw(surface, offset)
        beard, helmet, rim = (WHITE,) * 3 if self.flashing else (BEARD, HELMET, HELMET_DARK)
        x, bottom, f = self.rect.centerx - int(offset.x), self.rect.bottom - int(offset.y), self.facing
        if self.crumpling:  # head bowed: beard hanging down its front
            pygame.draw.rect(surface, beard, (x + f * 9 - 6, bottom - 34, 12, 18), border_radius=5)
            pygame.draw.rect(surface, helmet, (x + f * 6 - 12, bottom - 46, 24, 9),
                             border_top_left_radius=8, border_top_right_radius=8)
            pygame.draw.line(surface, rim, (x + f * 6 - 13, bottom - 38), (x + f * 6 + 12, bottom - 38), 2)
        else:  # beard squashed on the floor under its chin, helmet still on
            pygame.draw.rect(surface, beard, (x + 2 if f > 0 else x - 14, bottom - 6, 12, 6), border_radius=3)
            pygame.draw.rect(surface, helmet, (x + 16 if f > 0 else x - 24, bottom - 14, 8, 14), border_radius=4)
            pygame.draw.line(surface, rim, (x + f * 16, bottom - 14), (x + f * 16, bottom - 1), 2)
