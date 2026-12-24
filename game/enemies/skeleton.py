"""Skeleton archer: keeps its distance and shoots arrows. It won't walk off a ledge, but
when it backs into a wall or another enemy it jumps backwards to try to clear it."""

import math
import random

import pygame

from ..settings import (
    ARROW_HEIGHT, GRAVITY, MAX_DT, SKELETON_ACCEL, SKELETON_AIM_BUFFER, SKELETON_DRAW_TIME,
    SKELETON_EXPLOSIVE_CHANCE, SKELETON_FOLLOW_MARGIN,
    SKELETON_JUMP_COOLDOWN, SKELETON_JUMP_HEIGHT, SKELETON_JUMP_SPEED_X, SKELETON_KEEP_DISTANCE,
    SKELETON_LEDGE_PANIC_DISTANCE, SKELETON_SHOOT_COOLDOWN, SKELETON_SPEED, TILE,
)
from .arrow import Arrow, flash_color
from .base import Enemy, approach

BONE = (226, 222, 204)
BONE_SHADE = (176, 170, 150)
SOCKET = (40, 34, 30)
BOW = (120, 78, 40)
STRING = (230, 230, 230)
WHITE = (255, 255, 255)

JUMP_SPEED = math.sqrt(2 * GRAVITY * SKELETON_JUMP_HEIGHT * TILE)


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
        self.explosive_shot = False  # the arrow being drawn is a flashing, exploding one
        self.sees_player = False
        self.anim = random.uniform(0, 10)
        self.blockers = ()       # the other enemies' rects, kept from update() for looking ahead
        self.jump_timer = 0.0    # backward jumps wait for this to run out
        self.jump = None         # the backward jump in progress, if any
        # Spots where a backward jump was stopped by terrain: (col, row, direction) -> the
        # tile cells it hit. It won't jump there again while all of those cells are still solid.
        self.failed_jumps: dict[tuple[int, int, int], set[tuple[int, int]]] = {}

    @property
    def drawing(self) -> bool:
        return self.draw_timer > 0

    @property
    def arrow_y(self) -> int:
        return self.rect.bottom - ARROW_HEIGHT

    def update(self, dt, level, player, view, blockers=()):
        self.blockers = blockers
        super().update(dt, level, player, view, blockers)

    def think(self, dt, level, player, view):
        self.jump_timer = max(0.0, self.jump_timer - dt)
        self.sees_player = self.rect.colliderect(view) and not player.dead
        dx = player.rect.centerx - self.rect.centerx
        if self.sees_player and abs(dx) > 4:
            self.facing = 1 if dx > 0 else -1  # always faces the player, even while backing off
        if self.jump:
            self.follow_jump()
            if self.jump:
                return  # still in the air

        target = 0.0
        if not self.sees_player:
            self.draw_timer = 0.0  # lost sight: lower the bow
        else:
            self.cooldown = max(0.0, self.cooldown - dt)
            if self.drawing:
                self.draw_timer -= dt
                if self.draw_timer <= 0:
                    self.fire()
            elif self.on_ground and self.cooldown <= 0 and self.lined_up(player):
                self.draw_timer = SKELETON_DRAW_TIME
                # Picked now, not on release, so the arrow already flashes on the bow as a warning.
                self.explosive_shot = random.random() < SKELETON_EXPLOSIVE_CHANCE
            elif abs(dx) < SKELETON_KEEP_DISTANCE * TILE:
                target = -self.facing * SKELETON_SPEED  # back away
            elif self.near_screen_edge(view):
                target = self.facing * SKELETON_SPEED   # follow, so the player stays in sight

        # Never walk off a ledge. Backing into a wall or an enemy, jump backwards over it.
        # Following the player it never jumps: it just stops at any barrier.
        # A hard knockback (faster than walking) still carries it wherever it goes.
        backing = target * self.facing < 0
        heading = (target > 0) - (target < 0) or (self.vel.x > 0) - (self.vel.x < 0)
        if heading and abs(self.vel.x) <= SKELETON_SPEED + 1:
            barrier = self.barrier_ahead(level, heading)
            if barrier:
                target = 0.0
                self.vel.x = 0.0
                # At a ledge it holds its ground, unless the player is close: then it leaps off to flee.
                cornered = barrier == "ledge" and abs(dx) <= SKELETON_LEDGE_PANIC_DISTANCE * TILE
                if backing and (barrier in ("wall", "enemy") or cornered) and self.may_jump(level, heading, barrier):
                    self.start_jump(heading)
                    return
        self.vel.x = approach(self.vel.x, target, SKELETON_ACCEL * dt)
        if abs(self.vel.x) > 1:
            self.anim += dt * abs(self.vel.x) / 10

    def near_screen_edge(self, view: pygame.Rect) -> bool:
        """True if it's within SKELETON_FOLLOW_MARGIN tiles of the screen edge behind it
        (the side away from the player), about to drop out of sight."""
        margin = SKELETON_FOLLOW_MARGIN * TILE
        if self.facing > 0:
            return self.rect.left - view.left < margin
        return view.right - self.rect.right < margin

    def lined_up(self, player) -> bool:
        """True if an arrow shot now would cross the player standing up, give or take
        SKELETON_AIM_BUFFER tiles above and below, so it also takes shots that miss.
        It aims at the full standing body, so it still shoots at a crouching player."""
        buffer = SKELETON_AIM_BUFFER * TILE
        body = player.standing_rect
        return body.top - buffer <= self.arrow_y < body.bottom + buffer

    def barrier_ahead(self, level, direction: int) -> str | None:
        """What stops a step in `direction`: "wall" (terrain), "enemy", "ledge" (no floor ahead),
        "air" (not standing on anything), or None if the way is clear."""
        if not self.on_ground:
            return "air"
        look = math.ceil(SKELETON_SPEED * MAX_DT) + 1  # farther than one frame's movement
        x = self.rect.right - 1 + look if direction > 0 else self.rect.left - look
        ahead = pygame.Rect(x, self.rect.top, 1, self.rect.height)
        if level.solid_rects(ahead):
            return "wall"
        if any(b is not self.rect and ahead.colliderect(b) for b in self.blockers):
            return "enemy"
        if not level.is_solid(x // TILE, self.rect.bottom // TILE):
            return "ledge"
        return None

    # ------------------------------------------------------------------ jumping
    def jump_spot(self, direction: int) -> tuple[int, int, int]:
        return self.rect.centerx // TILE, self.rect.bottom // TILE, direction

    def may_jump(self, level, direction: int, barrier: str) -> bool:
        """Jump unless on cooldown, or terrain already stopped a jump from this spot. That
        memory is skipped for enemies (they move), and forgotten once any tile it hit is gone."""
        if self.jump_timer > 0:
            return False
        if barrier == "enemy":
            return True
        spot = self.jump_spot(direction)
        cells = self.failed_jumps.get(spot)
        if cells is None:
            return True
        if all(level.is_solid(col, row) for col, row in cells):
            return False
        del self.failed_jumps[spot]  # some of what blocked it was destroyed: worth another try
        return True

    def start_jump(self, direction: int):
        self.jump = {"dir": direction, "start_x": self.rect.centerx, "spot": self.jump_spot(direction),
                     "cells": set(), "hit_enemy": False}
        self.jump_timer = SKELETON_JUMP_COOLDOWN
        self.draw_timer = 0.0
        self.vel.update(direction * SKELETON_JUMP_SPEED_X, -JUMP_SPEED)

    def follow_jump(self):
        """Called each frame in the air: note what the last move bumped into, keep drifting
        backwards, and on landing decide whether the jump got past the barrier."""
        jump = self.jump
        jump["cells"].update((r.x // TILE, r.y // TILE) for r in self.terrain_hits)
        jump["hit_enemy"] |= self.hit_blocker
        if not (self.on_ground and self.vel.y >= 0):
            self.vel.x = jump["dir"] * SKELETON_JUMP_SPEED_X  # sideways bumps zero vel.x; keep pushing
            return
        self.jump = None
        moved = (self.rect.centerx - jump["start_x"]) * jump["dir"]
        if moved < TILE / 2 and jump["cells"] and not jump["hit_enemy"]:
            self.failed_jumps[jump["spot"]] = jump["cells"]

    def fire(self):
        self.draw_timer = 0.0
        self.cooldown = SKELETON_SHOOT_COOLDOWN
        nock = self.rect.centerx + self.facing * 6
        self.projectiles.append(Arrow(nock, self.arrow_y, self.facing, self.explosive_shot))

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
            shaft, head = (150, 105, 60), (190, 195, 205)
            if self.explosive_shot:
                shaft = head = flash_color(SKELETON_DRAW_TIME - self.draw_timer)
                pygame.draw.circle(surface, head, (tip + f, y), 5)
            pygame.draw.line(surface, shaft, (string_x, y), (tip, y), 2)
            pygame.draw.polygon(surface, head, [(tip + f * 4, y), (tip, y - 3), (tip, y + 3)])
