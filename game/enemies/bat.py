"""Bat: hangs from a ceiling until the player passes underneath, then hunts them forever.

Awake, it flies (no gravity) toward a spot a few tiles above the player's head, and
swoops straight down at them once it's nearly overhead. After touching the player it
flutters back up for a moment before coming round again. With rock in the way, it
follows a path through the open tiles until it can see the player again.

It hates water: about to touch some, it backs off the same way and then tries again. If it
ends up in water anyway, it gets out before doing anything else.
"""

import math
import random
from collections import deque

import pygame

from ..settings import (
    BAT_ACCEL, BAT_DIVE_RANGE, BAT_HOVER_HEIGHT, BAT_PATH_RANGE, BAT_REPLAN_TIME, BAT_RETREAT_TIME,
    BAT_SPEED, BAT_WAKE_MAX_DEPTH, BAT_WAKE_RANGE, TILE,
)
from .base import Enemy

BODY = (104, 76, 118)
WING = (74, 54, 90)
EAR = (126, 94, 138)
EYE = (235, 50, 50)
WHITE = (255, 255, 255)


class Bat(Enemy):
    SIZE = (24, 20)   # px hitbox, smaller than a tile; the wings are drawn wider
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    STOMPABLE = True
    FLIES = True
    DETOUR_TIME = 0.5  # s it keeps to a path after bumping into rock while flying straight
    COLOR = BODY

    def __init__(self, cell: tuple[int, int]):
        """Hangs in `cell`, from the solid tile above it."""
        col, row = cell
        super().__init__(pygame.Vector2(col * TILE, row * TILE))
        self.rect = pygame.Rect(0, 0, *self.SIZE)
        self.rect.midtop = (col * TILE + TILE // 2, row * TILE)
        self.pos = pygame.Vector2(self.rect.topleft)
        self.prev_rect = self.rect.copy()
        self.awake = False
        self.retreat_timer = 0.0     # > 0 while backing off after touching the player or nearing water
        self.path = []               # open cells to fly through when the player is out of sight
        self.way_out = []            # open cells to fly through to get out of water under a ceiling
        self.replan_timer = 0.0
        self.no_route = False        # the last search found no way to the player
        self.detour_timer = 0.0      # > 0 while it sticks to the path after bumping into rock
        self.anim = random.uniform(0, 10)

    # ------------------------------------------------------------------ AI
    def think(self, dt, level, player, view):
        if not self.awake:
            if self._should_wake(level, player):
                self.awake = True
                self.noise = "bat"
            else:
                self.vel.update(0, 0)
                return

        self.anim += dt
        self.retreat_timer = max(0.0, self.retreat_timer - dt)
        me = pygame.Vector2(self.rect.center)
        dx = player.rect.centerx - me.x
        if abs(dx) > 2:
            self.facing = 1 if dx > 0 else -1

        submerged = self.wading.depth > 0
        if submerged or self._about_to_get_wet(dt, level):
            self.retreat_timer = BAT_RETREAT_TIME
        exit_point = self._way_out_of_water(dt, level, me) if submerged else None
        if not submerged:
            self.way_out = []

        if exit_point:
            to = exit_point - me
            desired = to * (BAT_SPEED / to.length()) if to.length() > 0.5 else pygame.Vector2()
        elif self.retreat_timer > 0:
            # Flutter up and away from the player
            desired = pygame.Vector2(-self.facing * 0.5, -1) * BAT_SPEED
        else:
            if abs(dx) <= BAT_DIVE_RANGE * TILE:
                target = pygame.Vector2(player.rect.center)         # nearly overhead: swoop
            else:
                target = self._hover_point(level, player)           # get above them first
            # Fly straight only if its whole body fits along the way. Bumping into rock anyway
            # (rounding, or the player moving) puts it on a path for a moment.
            if self.terrain_hits and not self.path:
                self.detour_timer = self.DETOUR_TIME
                if not self.no_route:  # else it's pressed against rock with no way round: don't search every frame
                    self.replan_timer = 0.0
            self.detour_timer = max(0.0, self.detour_timer - dt)
            waypoint = None
            if self.detour_timer <= 0 and self._can_fly(level, target):
                self.path = []
                self.no_route = False
            else:
                waypoint = self._follow_path(dt, level, player, me)
            to = (waypoint or target) - me
            dist = to.length()
            # Ease into the spot above the player rather than overshoot and jitter; along a path, keep speed
            speed = BAT_SPEED if waypoint else min(BAT_SPEED, dist * 4)
            desired = to * (speed / dist) if dist > 0.5 else pygame.Vector2()

        change = desired - self.vel
        step = BAT_ACCEL * dt
        if change.length() > step:
            change.scale_to_length(step)
        self.vel += change

    def _about_to_get_wet(self, dt, level) -> bool:
        """It would touch water before it could turn around, if it started to now."""
        speed = self.vel.length()
        if speed < 1:
            return False
        ahead = self.vel * (dt + speed / (2 * BAT_ACCEL))  # this frame's move plus its stopping distance
        return level.water.sense(self.rect.move(round(ahead.x), math.ceil(ahead.y)))[0] > 0

    def _way_out_of_water(self, dt, level, me: pygame.Vector2) -> pygame.Vector2 | None:
        """Where to fly to get out when rock overhead stops it going straight up, as in a flooded
        tunnel: the next cell on a path to the nearest dry one. None if it can just go up, or
        there's nowhere dry."""
        self.replan_timer -= dt
        if not self.way_out and not level.solid_rects(self.rect.move(0, -2)):
            return None
        if self.replan_timer <= 0:
            self.replan_timer = BAT_REPLAN_TIME
            body = self.rect.copy()

            def dry(cell):
                body.center = level.cell_rect(*cell).center
                return level.water.sense(body)[0] <= 0

            self.way_out = self._search(level, (int(me.x // TILE), int(me.y // TILE)), dry)
        return self._next_waypoint(self.way_out, me)

    def _should_wake(self, level, player) -> bool:
        """The player is under it and within range, its ceiling has been knocked out, or
        water has reached it."""
        if self.wading.depth > 0:
            return True
        col, row = self.rect.centerx // TILE, self.rect.top // TILE
        if not level.is_solid(col, row - 1):
            return True
        below = player.rect.top - self.rect.bottom
        return (0 <= below <= BAT_WAKE_MAX_DEPTH * TILE
                and abs(player.rect.centerx - self.rect.centerx) <= BAT_WAKE_RANGE * TILE)

    @staticmethod
    def _hover_point(level, player) -> pygame.Vector2:
        """Up to BAT_HOVER_HEIGHT tiles above the player's head, lower if a ceiling is in the way."""
        col, head_row = player.rect.centerx // TILE, player.rect.top // TILE
        height = 0
        while height < BAT_HOVER_HEIGHT and not level.is_solid(col, head_row - height - 1):
            height += 1
        return pygame.Vector2(player.rect.centerx, player.rect.top - (height - 0.5) * TILE)

    def _can_fly(self, level, target: pygame.Vector2) -> bool:
        """Its body can slide straight from where it is to `target` without touching a solid tile."""
        start = pygame.Vector2(self.rect.center)
        steps = max(1, int(start.distance_to(target) // 8))
        body = self.rect.copy()
        for i in range(1, steps + 1):
            body.center = start.lerp(target, i / steps)
            if level.solid_rects(body):
                return False
        return True

    def _follow_path(self, dt, level, player, me: pygame.Vector2) -> pygame.Vector2 | None:
        """The center of the next cell on a path to the player, re-planned every so often.
        Without a path it looks for one at once, unless it just looked and there was none."""
        self.replan_timer -= dt
        if self.replan_timer <= 0 or not (self.path or self.no_route):
            self.replan_timer = BAT_REPLAN_TIME
            self.path = self._find_path(level, (int(me.x // TILE), int(me.y // TILE)), player)
            self.no_route = not self.path
        return self._next_waypoint(self.path, me)

    @staticmethod
    def _next_waypoint(path: list[tuple[int, int]], me: pygame.Vector2) -> pygame.Vector2 | None:
        """The center of the first cell on `path` it hasn't reached yet, dropping those it has."""
        while path:
            col, row = path[0]
            waypoint = pygame.Vector2((col + 0.5) * TILE, (row + 0.5) * TILE)
            if len(path) > 1 and me.distance_to(waypoint) < 12:
                path.pop(0)
                continue
            return waypoint
        return None

    @classmethod
    def _find_path(cls, level, start: tuple[int, int], player) -> list[tuple[int, int]]:
        """Shortest path of open cells (no diagonal corner-cutting) to any cell the player is in."""
        goals = {(player.rect.centerx // TILE, row)
                 for row in range(player.rect.top // TILE, (player.rect.bottom - 1) // TILE + 1)}
        return cls._search(level, start, goals.__contains__)

    @staticmethod
    def _search(level, start: tuple[int, int], is_goal) -> list[tuple[int, int]]:
        """Shortest path of open cells to the nearest one that `is_goal`, within BAT_PATH_RANGE."""
        came_from = {start: None}
        queue = deque([start])
        while queue:
            cell = queue.popleft()
            if is_goal(cell):
                path = []
                while cell != start:
                    path.append(cell)
                    cell = came_from[cell]
                return path[::-1]
            col, row = cell
            for nxt in ((col + 1, row), (col - 1, row), (col, row + 1), (col, row - 1)):
                if (nxt not in came_from and not level.is_solid(*nxt)
                        and abs(nxt[0] - start[0]) <= BAT_PATH_RANGE and abs(nxt[1] - start[1]) <= BAT_PATH_RANGE):
                    came_from[nxt] = cell
                    queue.append(nxt)
        return []

    def touched_player(self):
        self.retreat_timer = BAT_RETREAT_TIME

    # ------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        r = self.rect.move(-int(offset.x), -int(offset.y))
        flash = self.hurt_timer > 0
        body = WHITE if flash else BODY
        wing = WHITE if flash else WING
        ear = WHITE if flash else EAR
        cx = r.centerx

        if not self.awake:
            # Upside down, wings wrapped around it, head at the bottom with its ears pointing down
            pygame.draw.line(surface, wing, (cx - 3, r.top), (cx - 3, r.top + 4), 2)  # feet gripping
            pygame.draw.line(surface, wing, (cx + 3, r.top), (cx + 3, r.top + 4), 2)
            pygame.draw.ellipse(surface, wing, (cx - 8, r.top + 3, 16, 13))
            pygame.draw.circle(surface, body, (cx, r.bottom - 5), 5)
            pygame.draw.polygon(surface, ear, [(cx - 5, r.bottom - 4), (cx - 1, r.bottom - 2), (cx - 4, r.bottom + 2)])
            pygame.draw.polygon(surface, ear, [(cx + 5, r.bottom - 4), (cx + 1, r.bottom - 2), (cx + 4, r.bottom + 2)])
            if not flash:  # sleepy closed eyes
                pygame.draw.line(surface, (20, 14, 24), (cx - 3, r.bottom - 6), (cx - 1, r.bottom - 6))
                pygame.draw.line(surface, (20, 14, 24), (cx + 1, r.bottom - 6), (cx + 3, r.bottom - 6))
            return

        # Flying: wings beat up and down around the body
        cy = r.centery + 2
        flap = math.sin(self.anim * 22)
        tip_y = cy - 2 - flap * 9
        for side in (-1, 1):
            pygame.draw.polygon(surface, wing, [
                (cx + side * 3, cy - 3),
                (cx + side * 17, tip_y),
                (cx + side * 13, cy + 2 - flap * 3),
                (cx + side * 9, cy + 1),
                (cx + side * 5, cy + 4),
            ])
        pygame.draw.ellipse(surface, body, (cx - 5, cy - 4, 10, 11))
        head = (cx, cy - 6)
        pygame.draw.circle(surface, body, head, 5)
        pygame.draw.polygon(surface, ear, [(cx - 5, cy - 8), (cx - 1, cy - 10), (cx - 4, cy - 15)])
        pygame.draw.polygon(surface, ear, [(cx + 5, cy - 8), (cx + 1, cy - 10), (cx + 4, cy - 15)])
        eye = WHITE if flash else EYE
        ex = cx + self.facing
        pygame.draw.rect(surface, eye, (ex - 3, cy - 8, 2, 2))
        pygame.draw.rect(surface, eye, (ex + 1, cy - 8, 2, 2))
