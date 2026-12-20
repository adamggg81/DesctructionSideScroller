"""Short-lived visuals: debris, metal sparks and strike slashes."""

import math
import random

import pygame

from .settings import GRAVITY, TILE


class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size")

    def __init__(self, pos, vel, life, color, size):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = self.max_life = life
        self.color = color
        self.size = size


class Slash:
    """A brief arc drawn in front of the player."""

    ANGLES = {"right": 0.0, "up": math.pi / 2, "left": math.pi, "down": -math.pi / 2}

    def __init__(self, center, direction):
        self.center = pygame.Vector2(center)
        self.direction = direction
        self.time = 0.0
        self.duration = 0.12


class Effects:
    def __init__(self):
        self.particles: list[Particle] = []
        self.slashes: list[Slash] = []

    def debris(self, center, color, amount=12):
        for _ in range(amount):
            offset = pygame.Vector2(random.uniform(-TILE / 2, TILE / 2), random.uniform(-TILE / 2, TILE / 2))
            vel = pygame.Vector2(random.uniform(-180, 180), random.uniform(-420, -80))
            shade = random.uniform(0.7, 1.15)
            c = tuple(min(255, int(ch * shade)) for ch in color)
            self.particles.append(Particle(center + offset, vel, random.uniform(0.6, 1.2), c, random.randint(3, 7)))

    def sparks(self, point, direction: pygame.Vector2):
        for _ in range(10):
            vel = (-direction * random.uniform(150, 350)).rotate(random.uniform(-70, 70))
            color = random.choice(((255, 240, 160), (255, 200, 90), (255, 255, 255)))
            self.particles.append(Particle(point, vel, random.uniform(0.15, 0.35), color, 2))

    def slash(self, center, direction):
        self.slashes.append(Slash(center, direction))

    def update(self, dt, level):
        for s in self.slashes:
            s.time += dt
        self.slashes = [s for s in self.slashes if s.time < s.duration]

        for p in self.particles:
            p.life -= dt
            p.vel.y += GRAVITY * 0.6 * dt
            new_pos = p.pos + p.vel * dt
            if level.is_solid_at(new_pos.x, new_pos.y):
                if level.is_solid_at(p.pos.x, new_pos.y):
                    p.vel.y *= -0.3
                    p.vel.x *= 0.6
                else:
                    p.vel.x *= -0.4
                new_pos = pygame.Vector2(p.pos)
            p.pos = new_pos
        self.particles = [p for p in self.particles if p.life > 0]

    def draw(self, surface, offset):
        for p in self.particles:
            size = max(1, int(p.size * min(1.0, 2 * p.life / p.max_life)))
            x, y = p.pos - offset
            surface.fill(p.color, (x - size / 2, y - size / 2, size, size))
        for s in self.slashes:
            t = s.time / s.duration
            mid = Slash.ANGLES[s.direction]
            radius = TILE * 1.1
            c = s.center - offset
            rect = pygame.Rect(c.x - radius, c.y - radius, radius * 2, radius * 2)
            spread = 1.1 * (0.4 + 0.6 * t)
            width = max(1, int(5 * (1 - t)))
            pygame.draw.arc(surface, (255, 255, 255), rect, mid - spread, mid + spread, width)
