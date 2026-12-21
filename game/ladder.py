"""Ladders: an inventory item the player places to climb. They're not solid and nothing breaks them."""

import pygame

from .settings import LADDER_HEIGHT, TILE

RAIL_COLOR = (150, 100, 52)
RAIL_SHADE = (104, 68, 34)
RUNG_COLOR = (182, 128, 70)
RUNG_SPACING = 8  # px


class Ladder:
    def __init__(self, col: int, top_row: int, base_row: int):
        self.col = col
        self.top_row = top_row
        self.base_row = base_row
        self.rect = pygame.Rect(col * TILE, top_row * TILE, TILE, (base_row - top_row + 1) * TILE)

    @classmethod
    def build(cls, level, col: int, base_row: int) -> "Ladder | None":
        """A ladder standing on `base_row` and reaching up LADDER_HEIGHT tiles, or less if
        it meets terrain first. None if the base cell itself is solid."""
        if level.is_solid(col, base_row):
            return None
        top = base_row
        while base_row - top + 1 < LADDER_HEIGHT and not level.is_solid(col, top - 1):
            top -= 1
        return cls(col, top, base_row)

    def covers(self, col: int, row: int) -> bool:
        return col == self.col and self.top_row <= row <= self.base_row

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        left, right = r.left + 5, r.right - 6
        for y in range(r.top + RUNG_SPACING // 2, r.bottom, RUNG_SPACING):
            pygame.draw.line(surface, RUNG_COLOR, (left, y), (right, y), 3)
        for x in (left, right):
            pygame.draw.line(surface, RAIL_COLOR, (x, r.top), (x, r.bottom - 1), 4)
            pygame.draw.line(surface, RAIL_SHADE, (x + 1, r.top), (x + 1, r.bottom - 1), 1)
