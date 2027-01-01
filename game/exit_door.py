"""The level exit: an arched stone door. Press up / W while standing in it to win."""

import math
import random

import pygame

from .level import EXIT_H, EXIT_W
from .settings import TILE

FRAME = 10          # px: thickness of the stone surround
BLOCK_H = 16        # px: height of the surround's side blocks
ARCH_BLOCKS = 7     # wedge stones around the arch. Odd, so one is the keystone
SILL_H = 5          # px: height of the doorstep

OUTLINE = (50, 48, 52)
JOINT = (74, 70, 72)
FRAME_STONE = (158, 152, 146)
SLAB = (104, 101, 104)
SLAB_LIGHT, SLAB_DARK = (136, 132, 134), (72, 69, 73)
GAP = (22, 18, 18)
IRON, IRON_LIGHT = (40, 42, 48), (126, 132, 142)

LANTERN_Y = 25              # px from the door's top to the lantern's flame
GLOW_RADIUS = 62            # px the lantern's light reaches
GLOW_COLOR = (92, 54, 20)   # light added right at the flame, fading to none at GLOW_RADIUS
GLOW_FLICKER = 0.12         # how much the light wavers (0 = steady)
GLOW_STEPS = 8              # brightness levels the flicker moves through
GLASS, GLASS_HOT = (244, 158, 58), (255, 232, 160)


class ExitDoor:
    def __init__(self, cell: tuple[int, int]):
        col, row = cell
        self.rect = pygame.Rect(col * TILE, row * TILE, EXIT_W * TILE, EXIT_H * TILE)
        self.image = _door_picture(*self.rect.size)
        self.glows = [_glow(1 - GLOW_FLICKER * i / (GLOW_STEPS - 1)) for i in range(GLOW_STEPS)]

    def contains(self, rect: pygame.Rect) -> bool:
        """True when the body's center is inside the doorway's cells."""
        return self.rect.collidepoint(rect.center)

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        surface.blit(self.image, r)
        t = pygame.time.get_ticks() / 1000
        waver = (math.sin(t * 7.3) + math.sin(t * 11.9 + 1)) / 4 + 0.5  # 0-1, never quite repeating
        glow = self.glows[round(waver * (GLOW_STEPS - 1))]
        surface.blit(glow, glow.get_rect(center=(r.centerx, r.top + LANTERN_Y)), special_flags=pygame.BLEND_RGB_ADD)
        _draw_lantern(surface, r.centerx, r.top + LANTERN_Y, round(waver))


def _door_picture(width: int, height: int) -> pygame.Surface:
    """Two stone slabs in a surround of cut blocks. Outside the arch is see-through."""
    rng = random.Random(7)  # fixed, so every door looks the same
    surf = pygame.Surface((width, height), pygame.SRCALPHA)
    radius = width / 2  # of the arch, whose center is at (radius, radius)
    opening = radius - FRAME
    shades = [rng.randint(-12, 10) for _ in range(64)]  # one per block

    def shaded(color, change):
        return tuple(max(0, min(255, c + change)) for c in color)

    for y in range(height):
        for x in range(width):
            dx, dy = x + 0.5 - radius, y + 0.5 - radius
            in_arch = dy < 0
            dist = math.hypot(dx, dy) if in_arch else abs(dx)  # from the door's middle line
            if dist > radius:
                continue
            grain = rng.choice((-5, 0, 0, 0, 4))
            if dist > opening:  # the surround
                if in_arch:
                    along = math.atan2(-dy, dx) / math.pi * ARCH_BLOCKS
                    block = int(along)
                    to_joint = min(along % 1, 1 - along % 1) * math.pi / ARCH_BLOCKS * dist
                    if block == ARCH_BLOCKS // 2:
                        grain += 16  # keystone
                else:
                    block = 10 + int(dy // BLOCK_H) * 2 + (dx > 0)
                    to_joint = dy % BLOCK_H
                if dist > radius - 1.5 or dist < opening + 1.5:
                    color = OUTLINE
                elif to_joint < 1:
                    color = JOINT
                else:
                    lit = 14 if dist > radius - 3 else 0
                    color = shaded(FRAME_STONE, shades[block] + grain + lit)
            else:  # the slabs: a bevelled edge, lit from the top left
                from_gap, from_frame = abs(dx), opening - dist
                if from_gap < 1:
                    color = GAP
                elif from_frame < 2:
                    color = GAP if dx < 0 or in_arch else SLAB_DARK  # shadow of the surround
                elif from_gap < 2.5:
                    color = SLAB_LIGHT if dx > 0 else SLAB_DARK
                elif from_frame < 3.5:
                    color = SLAB_LIGHT if dx < 0 or in_arch else SLAB_DARK
                else:
                    color = shaded(SLAB, grain)
            surf.set_at((x, y), color)

    mid, floor = width // 2, height - SILL_H
    left, right = int(mid - opening), int(mid + opening)
    for y in (34, floor - 20):  # grooves carved across both slabs
        for x0, x1 in ((left + 4, mid - 4), (mid + 3, right - 5)):
            pygame.draw.line(surf, SLAB_DARK, (x0, y), (x1, y))
            pygame.draw.line(surf, SLAB_LIGHT, (x0, y + 1), (x1, y + 1))
    for crack in (((mid - 17, 40), (mid - 13, 45), (mid - 14, 50), (mid - 10, 54)),
                  ((mid + 17, floor - 4), (mid + 13, floor - 9), (mid + 14, floor - 14))):
        pygame.draw.lines(surf, SLAB_DARK, False, crack)
    for x in (mid - 7, mid + 7):  # iron ring handles
        pygame.draw.circle(surf, IRON, (x, 60), 5, 2)
        pygame.draw.circle(surf, IRON, (x, 55), 2)
        surf.set_at((x - 1, 54), IRON_LIGHT)
        surf.set_at((x - 2, 63), IRON_LIGHT)

    pygame.draw.rect(surf, FRAME_STONE, (0, floor, width, SILL_H))  # doorstep
    pygame.draw.line(surf, shaded(FRAME_STONE, 24), (1, floor + 1), (width - 2, floor + 1))
    pygame.draw.rect(surf, OUTLINE, (0, floor, width, SILL_H), 1)
    return surf


def _glow(strength: float) -> pygame.Surface:
    """A round pool of light, to be added to what's behind it."""
    surf = pygame.Surface((GLOW_RADIUS * 2, GLOW_RADIUS * 2))
    for radius in range(GLOW_RADIUS, 0, -2):
        light = strength * (1 - radius / GLOW_RADIUS) ** 1.5
        pygame.draw.circle(surf, [int(c * light) for c in GLOW_COLOR], (GLOW_RADIUS, GLOW_RADIUS), radius)
    return surf


def _draw_lantern(surf: pygame.Surface, x: int, y: int, flame_up: int):
    """A miner's lantern on a short chain from the keystone. (x, y) is the middle of its glass."""
    top = y - LANTERN_Y + FRAME // 2
    pygame.draw.circle(surf, IRON, (x, top), 2)  # hook
    for link in range(top + 2, y - 8, 2):
        surf.set_at((x - ((link - top) // 2) % 2, link), IRON_LIGHT)
    pygame.draw.polygon(surf, IRON, ((x - 2, y - 9), (x + 1, y - 9), (x + 5, y - 5), (x - 6, y - 5)))  # cap
    pygame.draw.rect(surf, IRON, (x - 5, y - 5, 10, 11))  # cage
    pygame.draw.rect(surf, GLASS, (x - 4, y - 4, 8, 9))
    pygame.draw.rect(surf, GLASS_HOT, (x - 2, y - 2 - flame_up, 4, 6 + flame_up))  # flame
    pygame.draw.rect(surf, IRON, (x - 6, y + 5, 12, 3))  # base
    pygame.draw.line(surf, IRON_LIGHT, (x - 5, y + 5), (x + 4, y + 5))
