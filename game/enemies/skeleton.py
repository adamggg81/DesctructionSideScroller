"""Skeleton archer: keeps its distance and shoots arrows, but never walks off a ledge."""

import math
import random

import pygame

from ..settings import (
    ARROW_HEIGHT, MAX_DT, SKELETON_ACCEL, SKELETON_DRAW_TIME, SKELETON_KEEP_DISTANCE,
    SKELETON_SHOOT_COOLDOWN, SKELETON_SPEED, TILE,
)
from .arrow import Arrow
from .base import Enemy, approach

BONE = (226, 222, 204)
BONE_SHADE = (176, 170, 150)
SOCKET = (40, 34, 30)
BOW = (120, 78, 40)
STRING = (230, 230, 230)
WHITE = (255, 255, 255)


class Skeleton(Enemy):
    WIDTH_TILES = 1
    HEIGHT_TILES = 2
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    STOMPABLE = True
    HIT_BY_ARROWS = False   # skeletons' arrows pass through each other
    COLOR = BONE

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.facing = random.choice((-1, 1))
        self.cooldown = SKELETON_SHOOT_COOLDOWN * random.uniform(0.3, 0.6)  # first shot comes a bit sooner
        self.draw_timer = 0.0   # > 0 while drawing the bow; the arrow flies when it runs out
        self.sees_player = False
        self.anim = random.uniform(0, 10)

    @property
    def drawing(self) -> bool:
        return self.draw_timer > 0

    @property
    def arrow_y(self) -> int:
        return self.rect.bottom - ARROW_HEIGHT

    def think(self, dt, level, player, view):
        self.sees_player = self.rect.colliderect(view) and not player.dead
        target = 0.0
        if not self.sees_player:
            self.draw_timer = 0.0  # lost sight: lower the bow
        else:
            dx = player.rect.centerx - self.rect.centerx
            if abs(dx) > 4:
                self.facing = 1 if dx > 0 else -1  # always faces the player, even while backing off
            self.cooldown = max(0.0, self.cooldown - dt)

            if self.drawing:
                self.draw_timer -= dt
                if self.draw_timer <= 0:
                    self.fire()
            elif self.cooldown <= 0 and self.lined_up(player):
                self.draw_timer = SKELETON_DRAW_TIME
            elif abs(dx) < SKELETON_KEEP_DISTANCE * TILE:
                target = -self.facing * SKELETON_SPEED  # back away

        # Never walk off a ledge or into a wall. A hard knockback (faster than walking) still carries it.
        heading = (target > 0) - (target < 0) or (self.vel.x > 0) - (self.vel.x < 0)
        if heading and abs(self.vel.x) <= SKELETON_SPEED + 1 and not self.safe_to_step(level, heading):
            target = 0.0
            self.vel.x = 0.0
        self.vel.x = approach(self.vel.x, target, SKELETON_ACCEL * dt)
        if abs(self.vel.x) > 1:
            self.anim += dt * abs(self.vel.x) / 10

    def lined_up(self, player) -> bool:
        """True if an arrow shot now would cross the player standing up. It aims at the full
        standing body, so it still shoots at a crouching player (who can duck the arrow)."""
        return player.rect.top <= self.arrow_y < player.rect.bottom

    def safe_to_step(self, level, direction: int) -> bool:
        """True if there's floor just ahead in `direction`, so moving won't drop it off an edge."""
        if not self.on_ground:
            return False
        look = math.ceil(SKELETON_SPEED * MAX_DT) + 1  # farther than one frame's movement
        x = self.rect.right - 1 + look if direction > 0 else self.rect.left - look
        ahead = pygame.Rect(x, self.rect.top, 1, self.rect.height)
        if level.solid_rects(ahead):
            return False  # wall
        return level.is_solid(x // TILE, self.rect.bottom // TILE)

    def fire(self):
        self.draw_timer = 0.0
        self.cooldown = SKELETON_SHOOT_COOLDOWN
        nock = self.rect.centerx + self.facing * 6
        self.projectiles.append(Arrow(nock, self.arrow_y, self.facing))

    # ---------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0
        bone = WHITE if flash else BONE
        shade = WHITE if flash else BONE_SHADE
        f, cx = self.facing, r.centerx
        walking = abs(self.vel.x) > 1
        step = (3 if int(self.anim) % 2 else -3) if walking else 0

        # Legs and pelvis
        hip_y = r.bottom - 22
        pygame.draw.line(surface, shade, (cx - 2, hip_y), (cx - 6 + step, r.bottom - 1), 4)
        pygame.draw.line(surface, bone, (cx + 2, hip_y), (cx + 6 - step, r.bottom - 1), 4)
        pygame.draw.rect(surface, bone, (cx - 7, hip_y - 3, 14, 6), border_radius=2)

        # Spine and ribs
        pygame.draw.line(surface, bone, (cx, r.y + 18), (cx, hip_y), 3)
        for k, half in enumerate((8, 9, 8, 6)):
            y = r.y + 23 + k * 5
            pygame.draw.line(surface, bone, (cx - half, y), (cx + half, y), 2)

        # Skull, with eye sockets at arrow height (it sights down the arrow)
        eye_y = r.bottom - ARROW_HEIGHT - r.y  # offset from the top
        skull = pygame.Rect(cx - 9, r.y + 1, 18, 15)
        pygame.draw.rect(surface, bone, skull, border_radius=6)
        pygame.draw.rect(surface, bone, (cx - 6 + f * 2, skull.bottom - 2, 12, 4))  # jaw
        eye = (230, 60, 40) if self.sees_player and not flash else SOCKET
        pygame.draw.rect(surface, eye, (cx + f * 4 - 2, r.y + eye_y - 2, 4, 4))
        pygame.draw.rect(surface, eye, (cx - f * 3 - 2, r.y + eye_y - 2, 4, 4))

        # Bow held out in front at arrow height. While drawing, the string comes back with an arrow.
        y = r.y + eye_y
        bow_x = cx + f * 14
        pull = 1.0 - self.draw_timer / SKELETON_DRAW_TIME if self.drawing else 0.0
        string_x = bow_x - f * round(2 + 12 * pull)
        shoulder = (cx, r.y + 20)
        pygame.draw.line(surface, shade, shoulder, (string_x, y), 3)   # string arm
        bow_rect = pygame.Rect(bow_x - 6, y - 14, 12, 28)
        start, end = (-math.pi / 2, math.pi / 2) if f > 0 else (math.pi / 2, 3 * math.pi / 2)
        pygame.draw.arc(surface, BOW, bow_rect, start, end, 3)
        pygame.draw.line(surface, STRING, (bow_x, y - 13), (string_x, y), 1)
        pygame.draw.line(surface, STRING, (bow_x, y + 13), (string_x, y), 1)
        pygame.draw.line(surface, bone, shoulder, (bow_x, y), 3)      # bow arm
        if self.drawing:
            tip = bow_x + f * 8
            pygame.draw.line(surface, (150, 105, 60), (string_x, y), (tip, y), 2)
            pygame.draw.polygon(surface, (190, 195, 205), [(tip + f * 4, y), (tip, y - 3), (tip, y + 3)])
