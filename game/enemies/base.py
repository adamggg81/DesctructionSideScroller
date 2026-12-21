"""Base class shared by every enemy: health, position, velocity, gravity and tile collision."""

import pygame

from ..settings import GRAVITY, MAX_FALL_SPEED, TILE


def approach(value: float, target: float, step: float) -> float:
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


class PhysicsBody:
    """Anything with a rect that falls under gravity and collides with solid tiles.

    Users set self.rect, self.pos (float top-left) and self.vel.
    """

    def apply_physics(self, dt: float, level):
        self.vel.y = min(self.vel.y + GRAVITY * dt, MAX_FALL_SPEED)

        self.hit_wall = False
        self.pos.x += self.vel.x * dt
        self.rect.x = round(self.pos.x)
        hits = level.solid_rects(self.rect)
        if hits:
            if self.vel.x > 0:
                self.rect.right = min(h.left for h in hits)
            elif self.vel.x < 0:
                self.rect.left = max(h.right for h in hits)
            self.pos.x = self.rect.x
            self.vel.x = 0
            self.hit_wall = True

        self.pos.y += self.vel.y * dt
        self.rect.y = round(self.pos.y)
        hits = level.solid_rects(self.rect)
        if hits:
            if self.vel.y > 0:
                self.rect.bottom = min(h.top for h in hits)
            elif self.vel.y < 0:
                self.rect.top = max(h.bottom for h in hits)
            self.pos.y = self.rect.y
            self.vel.y = 0

        self.on_ground = bool(level.solid_rects(self.rect.move(0, 1)))


class Enemy(PhysicsBody):
    # Subclasses override these
    WIDTH_TILES = 1
    HEIGHT_TILES = 2
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1      # damage dealt to the player on touch
    STOMPABLE = True        # can be defeated by landing on its head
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
        self.hurt_timer = 0.0   # brief white flash after taking damage

    @property
    def center(self) -> pygame.Vector2:
        return pygame.Vector2(self.rect.center)

    # ----------------------------------------------------------------- damage
    def take_damage(self, amount: int = 1):
        self.health -= amount
        self.hurt_timer = 0.12
        if self.health <= 0:
            self.alive = False

    # ----------------------------------------------------------------- update
    def update(self, dt: float, level, player, view: pygame.Rect):
        """Called once per frame. `view` is the camera's visible area in world pixels."""
        self.hurt_timer = max(0.0, self.hurt_timer - dt)
        self.think(dt, level, player, view)
        self.apply_physics(dt, level)

    def think(self, dt: float, level, player, view: pygame.Rect):
        """AI hook: decide where to go by setting self.vel.x (and anything else)."""

    def make_corpse(self):
        """What's left behind on death: a Corpse, or None to just burst into debris."""
        return None

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        pygame.draw.rect(surface, (255, 255, 255) if self.hurt_timer > 0 else self.COLOR, r)
