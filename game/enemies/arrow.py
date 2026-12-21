"""Arrows shot by skeletons: fly level forever until they hit something.

The game resolves what an arrow hits (see Game.update_arrows); this class only moves and draws it.
"""

import pygame

from ..settings import ARROW_SPEED, TILE

SHAFT = (150, 105, 60)
HEAD = (190, 195, 205)
FLETCH = (220, 60, 50)


class Arrow:
    LENGTH = 22
    THICKNESS = 3

    def __init__(self, nock_x: float, y: float, direction: int):
        """`nock_x` is where the back of the arrow starts; it flies in `direction` (-1 or 1)."""
        self.dir = direction
        self.rect = pygame.Rect(0, 0, self.LENGTH, self.THICKNESS)
        self.rect.centery = round(y)
        if direction > 0:
            self.rect.left = round(nock_x)
        else:
            self.rect.right = round(nock_x)
        self.x = float(self.rect.x)
        self.alive = True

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
        self.x += self.dir * ARROW_SPEED * dt
        self.rect.x = round(self.x)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        d, y = self.dir, r.centery
        tail, tip = (r.left, r.right - 1) if d > 0 else (r.right - 1, r.left)
        pygame.draw.line(surface, SHAFT, (tail, y), (tip - d * 5, y), 2)
        pygame.draw.polygon(surface, HEAD, [(tip, y), (tip - d * 6, y - 3), (tip - d * 6, y + 3)])
        for k in (0, 3):
            pygame.draw.line(surface, FLETCH, (tail + d * k, y), (tail + d * (k - 3), y - 3), 2)
            pygame.draw.line(surface, FLETCH, (tail + d * k, y), (tail + d * (k - 3), y + 3), 2)
