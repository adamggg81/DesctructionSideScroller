"""Camera that follows the player on both axes with a dead zone and screen shake."""

import random

import pygame

from .settings import (
    CAMERA_DEADZONE_H, CAMERA_DEADZONE_W, CAMERA_LERP, SCREEN_HEIGHT, SCREEN_WIDTH,
)


class Camera:
    def __init__(self, level_width: int, level_height: int):
        self.level_width = level_width
        self.level_height = level_height
        self.pos = pygame.Vector2()     # top-left of the view, in world pixels
        self.offset = pygame.Vector2()  # pos + shake, rounded; used for drawing
        self.shake = 0.0

    def _clamp(self, v: pygame.Vector2) -> pygame.Vector2:
        return pygame.Vector2(
            max(0, min(v.x, self.level_width - SCREEN_WIDTH)),
            max(0, min(v.y, self.level_height - SCREEN_HEIGHT)),
        )

    def snap_to(self, target: pygame.Rect):
        self.pos = self._clamp(pygame.Vector2(target.center) - (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2))
        self.offset = pygame.Vector2(round(self.pos.x), round(self.pos.y))

    def add_shake(self, amount: float):
        self.shake = min(self.shake + amount, 12.0)

    def update(self, dt: float, target: pygame.Rect):
        # Only move the view when the target leaves the dead zone around screen center
        focus = self.pos + (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2)
        half_w, half_h = CAMERA_DEADZONE_W / 2, CAMERA_DEADZONE_H / 2
        tx, ty = target.center
        if tx > focus.x + half_w:
            focus.x = tx - half_w
        elif tx < focus.x - half_w:
            focus.x = tx + half_w
        if ty > focus.y + half_h:
            focus.y = ty - half_h
        elif ty < focus.y - half_h:
            focus.y = ty + half_h

        desired = self._clamp(focus - (SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2))
        self.pos += (desired - self.pos) * min(1.0, dt * CAMERA_LERP)

        self.shake = max(0.0, self.shake - dt * 30)
        jx = random.uniform(-1, 1) * self.shake
        jy = random.uniform(-1, 1) * self.shake
        self.offset = pygame.Vector2(round(self.pos.x + jx), round(self.pos.y + jy))
