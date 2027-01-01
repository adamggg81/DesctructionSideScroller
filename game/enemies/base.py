"""Base class shared by every enemy: health, position, velocity, gravity and tile collision."""

import pygame

from ..settings import ENEMY_INVULNERABLE_TIME, ENEMY_NOTICE_RANGE_H, ENEMY_NOTICE_RANGE_W, GRAVITY, MAX_FALL_SPEED, TILE
from ..wading import Wading


def approach(value: float, target: float, step: float) -> float:
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


class PhysicsBody:
    """Anything with a rect that falls under gravity and collides with solid tiles.

    Users set self.rect, self.pos (float top-left) and self.vel. `blockers` are extra solid
    rects, such as other enemies. One that already overlaps this body doesn't block it,
    so two bodies that somehow end up inside each other can still walk apart. `push` is extra
    sideways speed from outside, such as a current. It moves the body but never changes self.vel.
    """

    wading = None  # a Wading for bodies that water affects; the rest fall as if in air

    def apply_physics(self, dt: float, level, blockers=(), gravity: bool = True, push: float = 0.0):
        if gravity and self.wading:
            self.vel.y = self.wading.fall(self.vel.y, dt)
        elif gravity:
            self.vel.y = min(self.vel.y + GRAVITY * dt, MAX_FALL_SPEED)

        self.hit_wall = False
        self.terrain_hits = []    # tile rects bumped sideways or overhead this frame (not the floor)
        self.hit_blocker = False  # True if another enemy stopped it this frame
        before = self.rect.copy()
        speed = self.vel.x + push
        self.pos.x += speed * dt
        self.rect.x = round(self.pos.x)
        solid, bodies = level.solid_rects(self.rect), self._newly_touching(before, blockers)
        self.terrain_hits += solid
        self.hit_blocker |= bool(bodies)
        hits = solid + bodies
        if hits:
            if speed > 0:
                self.rect.right = min(h.left for h in hits)
            elif speed < 0:
                self.rect.left = max(h.right for h in hits)
            self.pos.x = self.rect.x
            if not push or self.vel.x * speed > 0:  # walked into it, not just pressed there by the push
                self.vel.x = 0
                self.hit_wall = True

        before = self.rect.copy()
        self.pos.y += self.vel.y * dt
        self.rect.y = round(self.pos.y)
        solid, bodies = level.solid_rects(self.rect), self._newly_touching(before, blockers)
        if self.vel.y < 0:
            self.terrain_hits += solid
            self.hit_blocker |= bool(bodies)
        hits = solid + bodies
        if hits:
            if self.vel.y > 0:
                self.rect.bottom = min(h.top for h in hits)
            elif self.vel.y < 0:
                self.rect.top = max(h.bottom for h in hits)
            self.pos.y = self.rect.y
            self.vel.y = 0

        below = self.rect.move(0, 1)
        self.on_ground = bool(level.solid_rects(below) or self._newly_touching(self.rect, blockers, below))

    def _newly_touching(self, before: pygame.Rect, blockers, rect: pygame.Rect | None = None) -> list:
        """Blockers that `rect` (default: self.rect) overlaps but `before` did not."""
        rect = rect or self.rect
        return [b for b in blockers if b is not self.rect and rect.colliderect(b) and not before.colliderect(b)]


class Enemy(PhysicsBody):
    # Subclasses override these
    WIDTH_TILES = 1
    HEIGHT_TILES = 2
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1      # damage dealt to the player on touch
    STOMPABLE = True        # can be defeated by landing on its head
    HIT_BY_ARROWS = True    # skeleton arrows damage it (False: they fly straight through)
    HIT_BY_PICKAXES = True  # same for miners' pickaxes
    FIRE_REACH = 1  # px: how close a burning tile must be to hurt it (1 is touching)
    STOPS_ARROWS = False    # True: arrows and pickaxes glance off it, and explosive arrows go off without hurting it
    HIT_BY_BOULDERS = True  # False: boulders bounce off it like a wall, and don't hurt it
    FLIES = False           # True: no gravity, it moves itself in both directions
    COLOR = (200, 60, 60)   # used for the death burst

    def __init__(self, pos: pygame.Vector2):
        self.rect = pygame.Rect(0, 0, self.WIDTH_TILES * TILE, self.HEIGHT_TILES * TILE)
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2()
        self.rect.topleft = (round(self.pos.x), round(self.pos.y))
        self.health = self.MAX_HEALTH
        self.alive = True
        self.facing = -1
        self.on_ground = False
        self.hit_wall = False   # set when horizontal movement was blocked this frame
        self.terrain_hits = []  # tiles bumped sideways or overhead last frame (see apply_physics)
        self.hurt_timer = 0.0   # brief white flash after taking damage
        self.was_hurt = False   # took damage this frame (for its sound); the game clears it
        self.player_hit_cooldown = 0.0  # > 0 while the player's sword and stomps can't hurt it again
        self.spike_cooldown = 0.0  # > 0 while spikes can't hurt it again
        self.lava_cooldown = 0.0   # > 0 while lava can't hurt it again
        self.fire_cooldown = 0.0   # > 0 while fire can't hurt it again
        self.boulder_cooldown = 0.0  # > 0 while boulders can't hurt it again
        self.prev_rect = self.rect.copy()  # where it was last frame: which side it touched a spike from
        self.projectiles = []   # things it fired this frame; the game collects them after update()
        self.thrown = []        # pickaxes and dynamite it threw this frame, collected the same way
        self.shots = []         # (center, velocity) of boulders it fired this frame; the game makes them
        self.digs = []          # cells it dug out this frame; the game breaks them after update()
        self.wading = Wading()  # the water it's in; the game keeps this up to date
        self.noise = None       # name of a sound it made this frame; the game plays and clears it

    @property
    def center(self) -> pygame.Vector2:
        return pygame.Vector2(self.rect.center)

    # ----------------------------------------------------------------- damage
    def take_damage(self, amount: int = 1):
        self.health -= amount
        self.hurt_timer = 0.12
        self.was_hurt = True
        if self.health <= 0:
            self.alive = False

    def hit_by_player(self, amount: int = 1) -> bool:
        """Take damage from the player's sword or a stomp, unless one just hit it. Returns True if it landed."""
        if self.player_hit_cooldown > 0:
            return False
        self.player_hit_cooldown = ENEMY_INVULNERABLE_TIME
        self.take_damage(amount)
        return True

    # ----------------------------------------------------------------- update
    def update(self, dt: float, level, player, blockers=()):
        """Called once per frame.

        `blockers` are the rects of the other enemies, which this one can't move into.
        """
        self.prev_rect = self.rect.copy()
        self.hurt_timer = max(0.0, self.hurt_timer - dt)
        self.player_hit_cooldown = max(0.0, self.player_hit_cooldown - dt)
        self.spike_cooldown = max(0.0, self.spike_cooldown - dt)
        self.lava_cooldown = max(0.0, self.lava_cooldown - dt)
        self.fire_cooldown = max(0.0, self.fire_cooldown - dt)
        self.boulder_cooldown = max(0.0, self.boulder_cooldown - dt)
        self.think(dt, level, player)
        self.move(dt, level, blockers)

    def move(self, dt: float, level, blockers):
        """Movement hook: normal physics unless a subclass gets around some other way."""
        self.apply_physics(dt, level, blockers, gravity=not self.FLIES, push=self.wading.push)

    def think(self, dt: float, level, player):
        """AI hook: decide where to go by setting self.vel.x (and anything else)."""

    def notices(self, player) -> bool:
        """True if any part of it is within ENEMY_NOTICE_RANGE_W/H tiles of the player's center."""
        area = pygame.Rect(0, 0, int(2 * ENEMY_NOTICE_RANGE_W * TILE), int(2 * ENEMY_NOTICE_RANGE_H * TILE))
        area.center = player.rect.center
        return self.rect.colliderect(area)

    def touched_player(self):
        """Called when it bumps into the player without being stomped, hurt or not."""

    def make_corpse(self):
        """What's left behind on death: a Corpse, or None to just burst into debris."""
        return None

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        pygame.draw.rect(surface, (255, 255, 255) if self.hurt_timer > 0 else self.COLOR, r)
