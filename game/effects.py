"""Short-lived visuals: debris, leaves, metal sparks, explosions and splashes."""

import math
import random

import pygame

from .settings import GRAVITY, TILE

LEAF_FALL_SPEED = 75.0  # px/s
LEAF_SWAY_SPEED = 60.0  # px/s


class Particle:
    __slots__ = ("pos", "vel", "life", "max_life", "color", "size", "flutter")

    def __init__(self, pos, vel, life, color, size, flutter=None):
        self.pos = pygame.Vector2(pos)
        self.vel = pygame.Vector2(vel)
        self.life = self.max_life = life
        self.color = color
        self.size = size
        self.flutter = flutter  # leaves only: where it is in its side-to-side sway, in radians


class Effects:
    def __init__(self):
        self.particles: list[Particle] = []

    def debris(self, center, color, amount=12):
        for _ in range(amount):
            offset = pygame.Vector2(random.uniform(-TILE / 2, TILE / 2), random.uniform(-TILE / 2, TILE / 2))
            vel = pygame.Vector2(random.uniform(-180, 180), random.uniform(-420, -80))
            shade = random.uniform(0.7, 1.15)
            c = tuple(min(255, int(ch * shade)) for ch in color)
            self.particles.append(Particle(center + offset, vel, random.uniform(0.6, 1.2), c, random.randint(3, 7)))

    def leaves(self, center, colors, amount):
        """Leaves thrown off a torn vine, which then flutter down."""
        for _ in range(amount):
            offset = pygame.Vector2(random.uniform(-TILE / 2, TILE / 2), random.uniform(-TILE / 2, TILE / 2))
            vel = pygame.Vector2(random.uniform(-170, 170), random.uniform(-260, -60))
            self.particles.append(Particle(center + offset, vel, random.uniform(1.2, 2.2), random.choice(colors),
                                           random.randint(6, 9), random.uniform(0, math.tau)))

    def sparks(self, point, direction: pygame.Vector2):
        for _ in range(10):
            vel = (-direction * random.uniform(150, 350)).rotate(random.uniform(-70, 70))
            color = random.choice(((255, 240, 160), (255, 200, 90), (255, 255, 255)))
            self.particles.append(Particle(point, vel, random.uniform(0.15, 0.35), color, 2))

    def explosion(self, center, radius=TILE * 1.5):
        """A burst of fire and smoke flying out in every direction."""
        for _ in range(40):
            vel = pygame.Vector2(random.uniform(0.3, 1.0) * radius * 8, 0).rotate(random.uniform(0, 360))
            color = random.choice(((255, 230, 120), (255, 170, 50), (240, 90, 30), (255, 255, 220)))
            self.particles.append(Particle(center, vel, random.uniform(0.25, 0.5), color, random.randint(4, 9)))
        for _ in range(12):
            vel = pygame.Vector2(random.uniform(-90, 90), random.uniform(-260, -60))
            gray = random.randint(60, 100)
            self.particles.append(Particle(center, vel, random.uniform(0.5, 0.9), (gray, gray, gray), random.randint(6, 10)))

    def muzzle_blast(self, point, direction: pygame.Vector2):
        """Fire and smoke blown out of a cannon's barrel."""
        for _ in range(12):
            vel = (direction * random.uniform(120, 420)).rotate(random.uniform(-25, 25))
            color = random.choice(((255, 230, 120), (255, 170, 50), (255, 255, 220)))
            self.particles.append(Particle(point, vel, random.uniform(0.1, 0.25), color, random.randint(3, 7)))
        for _ in range(10):
            vel = (direction * random.uniform(40, 200)).rotate(random.uniform(-35, 35)) + (0, -70)
            gray = random.randint(110, 170)
            self.particles.append(Particle(point, vel, random.uniform(0.3, 0.7), (gray, gray, gray), random.randint(5, 9)))

    def splash(self, point, colors):
        """A few droplets hopping up where falling water or lava lands."""
        for _ in range(2):
            vel = pygame.Vector2(random.uniform(-90, 90), random.uniform(-190, -60))
            color = random.choice(colors)
            self.particles.append(Particle(point, vel, random.uniform(0.2, 0.45), color, random.randint(2, 4)))

    def steam(self, center):
        """Pale puffs drifting up where lava cools to stone."""
        for _ in range(5):
            gray = random.randint(170, 225)
            pos = center + pygame.Vector2(random.uniform(-14, 14), -TILE / 2 - 2)
            vel = pygame.Vector2(random.uniform(-30, 30), random.uniform(-170, -80))
            self.particles.append(Particle(pos, vel, random.uniform(0.3, 0.6), (gray, gray, gray), random.randint(3, 6)))

    def update(self, dt, level):
        for p in self.particles:
            p.life -= dt
            if p.flutter is None:
                p.vel.y += GRAVITY * 0.6 * dt
            else:
                p.flutter += 6 * dt
                p.vel.y = min(p.vel.y + GRAVITY * 0.3 * dt, LEAF_FALL_SPEED)
                p.vel.x += (math.cos(p.flutter) * LEAF_SWAY_SPEED - p.vel.x) * min(1.0, 3 * dt)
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
            if p.flutter is not None:  # a pointed leaf, rocking as it sways
                dx, dy = pygame.Vector2(size / 2, 0).rotate_rad(math.sin(p.flutter) * 0.8)
                pygame.draw.polygon(surface, p.color, [(x - dx, y - dy), (x + dy * 0.6, y - dx * 0.6),
                                                       (x + dx, y + dy), (x - dy * 0.6, y + dx * 0.6)])
                continue
            surface.fill(p.color, (x - size / 2, y - size / 2, size, size))
