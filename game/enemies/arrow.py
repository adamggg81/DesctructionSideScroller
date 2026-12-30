"""Arrows shot by skeletons: fly level forever until they hit something.

The game resolves what an arrow hits (see Game.update_arrows); this class only moves and draws it.
"""

import pygame

from ..settings import ARROW_DAMAGE, ARROW_KNOCKBACK, ARROW_SPEED, EXPLOSIVE_ARROW_FLASH_INTERVAL, TILE

SHAFT = (150, 105, 60)
HEAD = (190, 195, 205)
FLETCH = (220, 60, 50)
FLASH_BRIGHT = (255, 255, 255)
FLASH_DARK = (255, 110, 30)


def flash_color(age: float) -> tuple[int, int, int]:
    """Color of an explosive arrow at `age` seconds: it alternates between two."""
    return FLASH_BRIGHT if int(age / EXPLOSIVE_ARROW_FLASH_INTERVAL) % 2 == 0 else FLASH_DARK


class Arrow:
    LENGTH = 22
    THICKNESS = 3
    damage = ARROW_DAMAGE
    knockback = ARROW_KNOCKBACK

    def __init__(self, nock_x: float, y: float, direction: int, explosive: bool = False):
        """`nock_x` is where the back of the arrow starts; it flies in `direction` (-1 or 1).
        An `explosive` arrow flashes, and blows up on whatever it hits."""
        self.dir = direction
        self.explosive = explosive
        self.age = 0.0  # drives the flashing
        self.rect = pygame.Rect(0, 0, self.LENGTH, self.THICKNESS)
        self.rect.centery = round(y)
        if direction > 0:
            self.rect.left = round(nock_x)
        else:
            self.rect.right = round(nock_x)
        self.x = float(self.rect.x)
        self.alive = True

    @staticmethod
    def hurts(enemy) -> bool:
        return enemy.HIT_BY_ARROWS

    @property
    def tip(self) -> tuple[int, int]:
        return (self.rect.right - 1 if self.dir > 0 else self.rect.left), self.rect.centery

    @property
    def tip_cell(self) -> tuple[int, int]:
        x, y = self.tip
        return x // TILE, y // TILE

    def update(self, dt: float):
        # Moves at most ARROW_SPEED * MAX_DT (14px) a frame: less than a tile or the player's
        # width, so checking the tip and rect after each step can't skip past anything.
        self.age += dt
        self.x += self.dir * ARROW_SPEED * dt
        self.rect.x = round(self.x)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        d, y = self.dir, r.centery
        tail, tip = (r.left, r.right - 1) if d > 0 else (r.right - 1, r.left)
        shaft, head, fletch = SHAFT, HEAD, FLETCH
        if self.explosive:
            shaft = head = fletch = flash_color(self.age)
            pygame.draw.circle(surface, head, (tip - d * 3, y), 5)  # a charge on the tip
        pygame.draw.line(surface, shaft, (tail, y), (tip - d * 5, y), 2)
        pygame.draw.polygon(surface, head, [(tip, y), (tip - d * 6, y - 3), (tip - d * 6, y + 3)])
        for k in (0, 3):
            pygame.draw.line(surface, fletch, (tail + d * k, y), (tail + d * (k - 3), y - 3), 2)
            pygame.draw.line(surface, fletch, (tail + d * k, y), (tail + d * (k - 3), y + 3), 2)
