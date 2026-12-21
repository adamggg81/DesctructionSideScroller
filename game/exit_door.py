"""The level exit: a yellow doorway. Press up / W while standing in it to win."""

import pygame

from .level import EXIT_H, EXIT_W
from .settings import EXIT_COLOR, TILE


class ExitDoor:
    def __init__(self, cell: tuple[int, int]):
        col, row = cell
        self.rect = pygame.Rect(col * TILE, row * TILE, EXIT_W * TILE, EXIT_H * TILE)

    def contains(self, rect: pygame.Rect) -> bool:
        """True when the body's center is inside the doorway's cells."""
        return self.rect.collidepoint(rect.center)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        dark = tuple(int(c * 0.55) for c in EXIT_COLOR)
        light = tuple(min(255, int(c * 1.15)) for c in EXIT_COLOR)
        pygame.draw.rect(surface, EXIT_COLOR, r)                         # frame
        inner = r.inflate(-10, -6).move(0, 3)
        pygame.draw.rect(surface, dark, inner)                           # doorway opening
        pygame.draw.rect(surface, light, r, 2)
        for i in (1, 2):                                                 # panel lines
            x = inner.left + inner.width * i // 3
            pygame.draw.line(surface, EXIT_COLOR, (x, inner.top + 4), (x, inner.bottom - 4), 1)
        pygame.draw.circle(surface, light, (inner.right - 6, inner.centery + 4), 3)  # knob
