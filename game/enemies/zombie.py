"""Zombie: slow, relentless, and doesn't care about ledges."""

import random

import pygame

from ..settings import ZOMBIE_ACCEL, ZOMBIE_MEMORY, ZOMBIE_SPEED, ZOMBIE_WANDER_SPEED
from .base import Enemy, approach


class Zombie(Enemy):
    WIDTH_TILES = 1
    HEIGHT_TILES = 2
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    STOMPABLE = True
    COLOR = (96, 150, 80)

    def __init__(self, pos: pygame.Vector2):
        super().__init__(pos)
        self.memory = 0.0                      # > 0 while chasing
        self.facing = random.choice((-1, 1))
        self.wander_timer = random.uniform(1, 3)
        self.wandering = False
        self.anim = random.uniform(0, 10)

    @property
    def chasing(self) -> bool:
        return self.memory > 0

    def think(self, dt, level, player, view):
        # Sees the player while both are on the same screen; remembers briefly after.
        if self.rect.colliderect(view):
            self.memory = ZOMBIE_MEMORY
        else:
            self.memory = max(0.0, self.memory - dt)

        if self.chasing:
            dx = player.rect.centerx - self.rect.centerx
            if abs(dx) > 4:
                self.facing = 1 if dx > 0 else -1
            target = self.facing * ZOMBIE_SPEED  # straight at the player, ledges or not
        else:
            # Idle: shuffle around a little, turning at walls
            self.wander_timer -= dt
            if self.wander_timer <= 0:
                self.wandering = not self.wandering
                self.wander_timer = random.uniform(1, 3)
                if self.wandering and random.random() < 0.5:
                    self.facing = -self.facing
            if self.hit_wall:
                self.facing = -self.facing
            target = self.facing * ZOMBIE_WANDER_SPEED if self.wandering else 0.0

        self.vel.x = approach(self.vel.x, target, ZOMBIE_ACCEL * dt)
        if abs(self.vel.x) > 1:
            self.anim += dt * abs(self.vel.x) / 12

    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0
        skin = (255, 255, 255) if flash else self.COLOR
        shirt = (255, 255, 255) if flash else (70, 70, 110)
        walking = abs(self.vel.x) > 1
        bob = int(self.anim) % 2 if walking else 0

        # Legs, shirt, head
        step = (3 if int(self.anim) % 2 else -3) if walking else 0
        pygame.draw.rect(surface, (60, 50, 40), (r.x + 7 + step, r.bottom - 18, 7, 18))
        pygame.draw.rect(surface, (60, 50, 40), (r.right - 14 - step, r.bottom - 18, 7, 18))
        pygame.draw.rect(surface, shirt, (r.x + 4, r.y + 22 + bob, r.width - 8, 26), border_radius=4)
        head = pygame.Rect(r.x + 4, r.y + 2 + bob, r.width - 8, 22)
        pygame.draw.rect(surface, skin, head, border_radius=6)

        # Eyes look the way it's facing; red while chasing
        eye = (230, 40, 40) if self.chasing else (30, 30, 30)
        ex = r.centerx + self.facing * 5
        pygame.draw.rect(surface, eye, (ex - 2, head.y + 7, 4, 4))
        pygame.draw.rect(surface, eye, (ex - 2 - self.facing * 8, head.y + 7, 4, 4))

        # Arms stretched forward
        arm_y = r.y + 26 + bob
        arm_x = r.centerx if self.facing > 0 else r.centerx - 22
        pygame.draw.rect(surface, skin, (arm_x, arm_y, 22, 6), border_radius=3)
