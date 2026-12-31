"""Mole: lives inside solid rock and digs its own tunnels through it.

It moves one whole cell at a time, the way pushed TNT does: pick a neighbouring cell, dig it out
if it's solid, then slide to its center. Every move starts and ends centered on a cell, so it can
always turn, whatever its hitbox size, and gravity, currents and knockback don't affect it.

That only works while it has something to hold on to. It clings to the shafts and crossings that it or
any other mole dug, but over a hole made by anything else, or with the rock around it gone, it comes loose: it
falls with normal physics until it lands, then goes back to moving by cells.

Far from the player it sleeps. Nearer, it wanders, keeping to rock and its own tunnels rather than breaking
into caves. When it has dug all it can that way, it sets off for the nearest fresh rock, across caves if
need be, and it can climb the walls and ceiling of a mole-dug hollow to get there. It keeps out of lava,
and may dig around pools and pockets of lava or water, or carelessly let one out (MOLE_LIQUID_CAUTION). If
they set foot in any mole's tunnel close by, it stops caring about either and chases them, by
whichever way is quickest: digging, or along open tunnels and cave floors. It can't climb in the open, so to reach a ledge it goes up through the rock.
"""

import functools
import heapq
import math
import random

import pygame

from ..settings import (
    MOLE_ACTIVE_RANGE, MOLE_BORED_TIME, MOLE_CHASE_IN_TUNNELS, MOLE_CHASE_RANGE, MOLE_DIG_TIME_DIRT,
    MOLE_DIG_TIME_STONE, MOLE_DIG_TIME_WOOD, MOLE_EMERGE_TIME, MOLE_GIVE_UP_RANGE, MOLE_HITBOX, MOLE_LIQUID_CAUTION, MOLE_REST_TIME,
    MOLE_SPEED, MOLE_TURN_CHANCE, TILE,
)
from ..tiles import DIRT, EMPTY, STONE, WOOD
from .base import Enemy

FUR = (92, 74, 70)
FUR_LIGHT = (124, 102, 94)
SKIN = (232, 160, 150)
CLAW = (240, 226, 206)
EYE = (20, 14, 16)
EYE_CHASING = (255, 60, 50)

# Tiles it can dig at all
DIG_TIMES = {DIRT: MOLE_DIG_TIME_DIRT, STONE: MOLE_DIG_TIME_STONE, WOOD: MOLE_DIG_TIME_WOOD}
DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
GRIP = 4  # solid cells among the 8 around it needed to hold on: true even where its tunnels cross
REPLAN_TIME = 0.25  # s between looks for a route while it's waiting for the player to come within reach
HOLLOW = 3  # tiles: how far around it claim_hollow() reaches


class Mole(Enemy):
    MAX_HEALTH = 1
    CONTACT_DAMAGE = 1
    COLOR = FUR

    FIRE_REACH = (TILE - MOLE_HITBOX) // 2 + 1  # it's smaller than its tunnel, so it never quite touches the walls

    def __init__(self, cell: tuple[int, int]):
        """Starts centered in `cell`, which should be open."""
        super().__init__(pygame.Vector2())
        self.rect = pygame.Rect(0, 0, MOLE_HITBOX, MOLE_HITBOX)
        self.pos = self._centered_in(cell)
        self.rect.topleft = (round(self.pos.x), round(self.pos.y))
        self.prev_rect = self.rect.copy()
        self.cell = cell          # the last cell it was centered in
        self.target = cell        # the open cell it's sliding to; same as `cell` when it's there
        self.heading = random.choice(DIRECTIONS)
        self.digging = None       # the solid cell it's digging out, if any
        self.dig_time = 0.0       # s spent on that cell so far
        self.tunnel = {cell}      # cells it has been in: open, but not part of a cave
        self.crowded = False      # True if another enemy, such as one on its head, keeps it off center in its cell
        self.bumped = False       # True once another enemy has just turned it back
        self.asleep = False
        self.chasing = False
        self.bored = 0.0          # s it has been awake and wandering since it last dug anything
        self.outing = None        # the cell of fresh rock it's off to, having run out where it was
        self.careless = False     # True on an outing that may dig into lava or water on the way
        self.climbing = False     # True on an outing, or planning one: it can hold on to any rock it touches
        self.avoid = None         # the cell another enemy just kept it out of: its next route goes around
        self.wait = 0.0           # s until it looks for a route again, when it's as close as it can get
        self.rest = 0.0           # > 0 while it's stopped after touching the player
        self.emerging = 0.0       # > 0 just after digging out the floor under the player
        self.loose = False        # True while falling, with nothing to hold on to
        self.anim = random.uniform(0, 10)

    def _centered_in(self, cell: tuple[int, int]) -> pygame.Vector2:
        """The top-left of its hitbox when it's centered in a cell."""
        margin = (TILE - self.rect.width) / 2
        return pygame.Vector2(cell[0] * TILE + margin, cell[1] * TILE + margin)

    @property
    def body_cell(self) -> tuple[int, int]:
        return self.rect.centerx // TILE, self.rect.centery // TILE

    @property
    def STOMPABLE(self) -> bool:
        return self.emerging <= 0

    def touched_player(self):
        self.rest = MOLE_REST_TIME

    # ------------------------------------------------------------------ AI
    def think(self, dt, level, player):
        self.rest = max(0.0, self.rest - dt)
        self.wait = max(0.0, self.wait - dt)
        self.emerging = max(0.0, self.emerging - dt)
        distance = self.center.distance_to(player.rect.center) / TILE
        if self.chasing:  # it keeps after them once they've left the tunnels
            self.chasing = not player.dead and distance <= MOLE_GIVE_UP_RANGE
        else:
            self.chasing = (not player.dead and distance <= MOLE_CHASE_RANGE
                            and (not MOLE_CHASE_IN_TUNNELS or self.in_tunnels(level, player.rect)))
        self.asleep = not self.chasing and distance > MOLE_ACTIVE_RANGE
        if not self.asleep:
            self.anim += dt
            self.bored += dt
        if self.chasing:
            self.bored, self.outing, self.climbing = 0.0, None, False
        if not self.loose and self.should_fall(level):
            self.loose = True
            self.digging = None
            self.vel.update(0, 0)
        if self.loose:
            # Drift to the middle of its column, so it doesn't hang on the edge of a hole
            middle = self._centered_in(self.body_cell).x
            self.vel.x = max(-MOLE_SPEED, min(MOLE_SPEED, (middle - self.pos.x) * 10))
            return
        if self.target != self.cell or (self.pos != self._centered_in(self.cell) and not self.crowded):
            return  # still sliding: see move()

        if self.asleep:  # it still falls, above, if the rock around it goes
            self.digging = None
            return
        if self.rest > 0:
            return
        if self.digging is None:
            if self.chasing:
                if self.wait > 0 or not self.head_for(level, self.ways_to_reach(level, player.rect)):
                    return
            elif not self.go_on_outing(level):
                self.choose_heading(level)
        ahead = self.cell[0] + self.heading[0], self.cell[1] + self.heading[1]
        tile = level.get(*ahead)
        if tile in DIG_TIMES:
            if self.digging != ahead:
                self.digging, self.dig_time = ahead, 0.0
            self.dig_time += dt
            if self.dig_time >= DIG_TIMES[tile]:
                self.digs.append(ahead)  # the game breaks it; next frame it's open, so move in
                level.mole_tunnels.add(ahead)
                self.bored = 0.0
                feet = player.rect.move(0, 1)
                if feet.bottom - 1 == ahead[1] * TILE and feet.colliderect(level.cell_rect(*ahead)):
                    self.emerging = MOLE_EMERGE_TIME
        else:
            self.digging = None
            if tile == EMPTY:
                self.target = ahead

    @staticmethod
    def in_tunnels(level, rect: pygame.Rect) -> bool:
        """Any part of `rect` is in a cell that a mole dug out."""
        return any((col, row) in level.mole_tunnels
                   for row in range(rect.top // TILE, (rect.bottom - 1) // TILE + 1)
                   for col in range(rect.left // TILE, (rect.right - 1) // TILE + 1))

    def go_on_outing(self, level) -> bool:
        """When it's bored, face the next cell on the way to fresh rock. False if it's happy to
        wander where it is, or there's none it can get to."""
        if self.outing is None and self.bored >= MOLE_BORED_TIME:
            self.bored = 0.0  # if there's nowhere to go, it's a while before it looks again
            self.climbing = True
            self.careless = random.random() >= MOLE_LIQUID_CAUTION
            self.outing = self.find_fresh_rock(level)
        if self.outing is None:
            self.climbing = False
            return False
        # It gives up if it's still walking after a while: something may keep blocking its way
        if self.cell == self.outing or self.bored >= 2 * MOLE_BORED_TIME or not self.head_for(level, {self.outing}):
            self.outing, self.climbing = None, False
            return False
        return True

    def find_fresh_rock(self, level) -> tuple[int, int] | None:
        """The quickest cell to get to with solid rock all around it, or if there's none left, the
        quickest it can dig at all."""
        reach = range(-MOLE_GIVE_UP_RANGE, MOLE_GIVE_UP_RANGE + 1)
        rock = {(self.cell[0] + dc, self.cell[1] + dr) for dr in reach for dc in reach
                if level.get(self.cell[0] + dc, self.cell[1] + dr) in DIG_TIMES}
        fresh = {(col, row) for col, row in rock
                 if all((col + dc, row + dr) in rock for dr in (-1, 0, 1) for dc in (-1, 0, 1))}
        for goals in (fresh, rock):
            path = self.find_path(level, goals, or_nearest=False)
            if path:
                return path[-1]
        return None

    @staticmethod
    def ways_to_reach(level, body: pygame.Rect) -> set[tuple[int, int]]:
        """The cells to get to in order to touch the player, whose rect is `body`."""
        goals = {(body.centerx // TILE, row) for row in range(body.top // TILE, (body.bottom - 1) // TILE + 1)}
        # Digging out the floor they're standing on will do as well
        return goals | {(col, body.bottom // TILE) for col in range(body.left // TILE, (body.right - 1) // TILE + 1)
                        if level.get(col, body.bottom // TILE) in DIG_TIMES}

    def head_for(self, level, goals: set[tuple[int, int]]) -> bool:
        """Face the next cell on the way to one of `goals`. False if it's already as close as it can get."""
        path = self.find_path(level, goals)
        self.avoid, self.bumped = None, False
        if not path:
            self.wait = REPLAN_TIME
            return False
        self.heading = path[0][0] - self.cell[0], path[0][1] - self.cell[1]
        if self.heading[0]:
            self.facing = self.heading[0]
        return True

    def find_path(self, level, goals: set[tuple[int, int]], or_nearest: bool = True) -> list[tuple[int, int]]:
        """The quickest cells to dig or walk through to reach any of `goals`. If there's no way (the
        player is in mid-air, or behind metal), the way to the reachable cell nearest them, or with
        `or_nearest=False`, none."""
        def away(cell):
            return min(math.dist(cell, goal) for goal in goals) if or_nearest else math.inf

        start = self.cell
        came_from, times = {start: None}, {start: 0.0}
        nearest, queue, done = (away(start), 0.0, start), [(0.0, start)], set()
        while queue:
            time, cell = heapq.heappop(queue)
            if cell in done:
                continue
            done.add(cell)
            if cell in goals:
                nearest = 0.0, time, cell
                break
            dug, before = [cell], came_from[cell]  # the end of its route so far, which will be open by then
            while before and len(dug) < 5:
                dug.append(before)
                before = came_from[before]
            falling = self.would_fall(level, cell, dug)
            if or_nearest and not falling:  # it can't stop where it would fall
                nearest = min(nearest, (away(cell), time, cell))
            for dc, dr in ((0, 1),) if falling else DIRECTIONS:
                nxt = cell[0] + dc, cell[1] + dr
                tile = level.get(*nxt)
                if (nxt in done or nxt == self.avoid or (tile != EMPTY and tile not in DIG_TIMES)
                        or self.shuns(level, nxt, tile)
                        or max(abs(nxt[0] - start[0]), abs(nxt[1] - start[1])) > MOLE_GIVE_UP_RANGE):
                    continue
                if tile != EMPTY and dr != 1 and not falling and self.would_fall(level, cell, [*dug, nxt]):
                    continue  # digging that out would cost it its grip here
                arrival = time + TILE / MOLE_SPEED + DIG_TIMES.get(tile, 0.0)
                if arrival < times.get(nxt, math.inf):
                    times[nxt], came_from[nxt] = arrival, cell
                    heapq.heappush(queue, (arrival, nxt))

        path, cell = [], nearest[2]
        while cell != start:
            path.append(cell)
            cell = came_from[cell]
        return path[::-1]

    def would_fall(self, level, cell: tuple[int, int], dug=()) -> bool:
        """Nothing under the cell, and either the hole below isn't a mole's digging (its own or
        another's) or there's too little rock around to cling to. `dug` are cells it will have dug
        out itself by then."""
        below = cell[0], cell[1] + 1
        if level.is_solid(*below) and below not in dug:
            return False
        moles_own = below in self.tunnel or below in level.mole_tunnels or below in dug
        if not moles_own:
            return True
        return not (self.enclosed(level, cell, dug, grip=1) if self.climbing else self.clings(level, cell, dug))

    @staticmethod
    def can_hold(level, cell: tuple[int, int]) -> bool:
        """There's a floor under the cell, or enough rock around it to cling to. This is what it
        looks for in a cell to move to: it doesn't notice a hole someone else made (should_fall)."""
        col, row = cell
        return level.is_solid(col, row + 1) or Mole.clings(level, cell)

    def should_fall(self, level) -> bool:
        return self.would_fall(level, self.body_cell)

    @staticmethod
    def clings(level, cell: tuple[int, int], dug=()) -> bool:
        """It's in a tunnel, braced between two walls, or astride the top of a shaft, climbing out."""
        col, row = cell

        def solid(c, r):
            return level.is_solid(c, r) and (c, r) not in dug

        return (Mole.enclosed(level, cell, dug) or solid(col - 1, row) and solid(col + 1, row)
                or solid(col - 1, row + 1) and solid(col + 1, row + 1))

    @staticmethod
    def enclosed(level, cell: tuple[int, int], dug=(), grip: int = GRIP) -> bool:
        """Enough (`grip`) of the 8 cells around it are solid that it's in a tunnel, not in the open."""
        col, row = cell
        return sum(level.is_solid(col + dc, row + dr) and (col + dc, row + dr) not in dug
                   for dr in (-1, 0, 1) for dc in (-1, 0, 1) if dc or dr) >= grip

    def claim_hollow(self, level):
        """Treat the open space it's in as its own tunnel, once a blast or a fall has left it in the
        open. Otherwise it would avoid the walls like a cave's, and pace the floor forever."""
        reached = [self.cell]
        for cell in reached:  # grows as it spreads: only cells joined to this one, not a pool nearby
            for dc, dr in DIRECTIONS:
                nxt = cell[0] + dc, cell[1] + dr
                if (nxt not in reached and not level.is_solid(*nxt)
                        and max(abs(nxt[0] - self.cell[0]), abs(nxt[1] - self.cell[1])) <= HOLLOW):
                    reached.append(nxt)
        self.tunnel.update(reached)

    def by_liquid(self, level, cell: tuple[int, int], tile: int) -> bool:
        """The cell is solid (`tile`) and digging it out would let in lava or water from right beside
        it, or it's open and has lava in it. Open water is harmless, and once it's in some, so is more."""
        if tile == EMPTY:
            return level.lava in level.liquids and level.lava.touches(level.cell_rect(*cell))
        rects = [level.cell_rect(*c) for c in ((cell[0] + dc, cell[1] + dr) for dc, dr in DIRECTIONS)
                 if level.get(*c) == EMPTY]
        return any(liquid.touches(rect) for rect in rects for liquid in level.liquids
                   if liquid is level.lava or not level.water.touches(self.rect))

    def shuns(self, level, cell: tuple[int, int], tile: int) -> bool:
        """It won't plan a route through the cell, because of lava or water."""
        if self.chasing or self.careless and tile != EMPTY:
            return False
        return self.by_liquid(level, cell, tile)

    def risks(self, level, cell: tuple[int, int]) -> bool:
        """Digging out the cell would let lava or water in, but this time it doesn't care."""
        tile = level.get(*cell)
        return tile in DIG_TIMES and self.by_liquid(level, cell, tile) and random.random() >= MOLE_LIQUID_CAUTION

    def choose_heading(self, level):
        """Mostly straight on, sometimes a turn, and back only from a dead end."""
        if not self.enclosed(level, self.cell):
            self.claim_hollow(level)
        col, row = self.cell
        back = -self.heading[0], -self.heading[1]
        cells = {d: (col + d[0], row + d[1]) for d in DIRECTIONS}
        options = [d for d, cell in cells.items() if self.in_rock(level, cell) or self.risks(level, cell)]
        if not options or (self.bumped and options == [back]):
            # Its tunnel was blasted open, or another enemy has it penned in: anywhere it can go will do
            options = [d for d, cell in cells.items() if not self.by_liquid(level, cell, level.get(*cell))
                       and (level.get(*cell) in DIG_TIMES
                            or level.get(*cell) == EMPTY and self.can_hold(level, cell))]
        if not options:  # stranded on a ledge: step off
            options = [d for d, cell in cells.items() if d != (0, -1) and level.get(*cell) == EMPTY]
        self.bumped = False
        if len(options) > 1 and back in options:
            options.remove(back)
        if options and (self.heading not in options or random.random() < MOLE_TURN_CHANCE):
            self.heading = random.choice(options)
        if self.heading[0]:
            self.facing = self.heading[0]

    def in_rock(self, level, cell: tuple[int, int]) -> bool:
        """A cell of its own tunnels, or one it can dig out without opening them into a cave."""
        if self.by_liquid(level, cell, level.get(*cell)):
            return False
        if level.get(*cell) == EMPTY:
            return cell in self.tunnel and self.can_hold(level, cell)
        if level.get(*cell) not in DIG_TIMES:
            return False
        beside = [(cell[0] + dc, cell[1] + dr) for dc, dr in DIRECTIONS]
        return all(level.is_solid(*c) or c in self.tunnel for c in beside)

    # ------------------------------------------------------------ movement
    def move(self, dt, level, blockers):
        if self.loose:
            super().move(dt, level, blockers)
            # Only once it's wholly over a floor: the edge of the hole it's falling into doesn't count
            col, row = self.body_cell
            if self.on_ground and level.is_solid(col, row + 1) and level.cell_rect(col, row).contains(self.rect):
                self.loose = False
                self.cell = self.target = self.body_cell  # slides from where it landed to the center
                self.claim_hollow(level)
            return

        self.vel.update(0, 0)  # it's holding on: knockback doesn't move it
        self.crowded = False
        if self.rest > 0:
            return
        if self.target != self.cell and level.is_solid(*self.target):
            self.turn_back()   # something moved in first, such as TNT
        goal = self._centered_in(self.target)
        if self.pos == goal:
            return
        pos = self.pos.move_towards(goal, MOLE_SPEED * dt)
        if self._bumps(pos, blockers):
            # Perhaps only because it's also centering itself, with something on its head: go straight
            if self.heading[0]:
                pos.y = self.pos.y
            else:
                pos.x = self.pos.x
            if pos == self.pos or self._bumps(pos, blockers):
                self.bumped = True
                if level.cell_rect(*self.target).contains(self.rect):
                    self.cell = self.target  # near enough: it can move on from anywhere inside the cell
                    self.tunnel.add(self.cell)
                    self.crowded = True
                else:
                    if self.target != self.cell:
                        self.avoid = self.target
                    self.turn_back()
                return
        self.pos = pos
        self.rect.topleft = (round(pos.x), round(pos.y))  # in place: other enemies hold this rect as a blocker
        if self.pos == goal:
            self.cell = self.target
            self.tunnel.add(self.cell)

    def _bumps(self, pos: pygame.Vector2, blockers) -> bool:
        """Moving to `pos` would run it into another enemy."""
        rect = self.rect.copy()
        rect.topleft = (round(pos.x), round(pos.y))
        return bool(self._newly_touching(self.rect, blockers, rect))

    def turn_back(self):
        if self.target != self.cell:
            self.target = self.cell
            self.heading = -self.heading[0], -self.heading[1]
            if self.heading[0]:
                self.facing = self.heading[0]

    # ------------------------------------------------------------- drawing
    def draw(self, surface, offset):
        """Drawn a full tile wide whatever its hitbox, so it fills its tunnel."""
        center = pygame.Vector2(self.rect.center) - (int(offset.x), int(offset.y))
        heading = (self.facing, 0) if self.loose else self.heading
        if self.digging:  # shove at the rock
            center += pygame.Vector2(heading) * (1 + 2 * math.sin(self.anim * 30))
        image = _art(heading, int(self.anim * (14 if self.digging else 7)) % 2, self.hurt_timer > 0, self.chasing)
        surface.blit(image, image.get_rect(center=(round(center.x), round(center.y))))


@functools.lru_cache(maxsize=None)
def _art(heading: tuple[int, int], frame: int, flash: bool, chasing: bool) -> pygame.Surface:
    """The mole facing one of the 4 directions, in one of 2 paddling poses."""
    art = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    pygame.draw.line(art, SKIN, (1, 18), (6, 18), 2)                 # tail
    pygame.draw.ellipse(art, FUR, (3, 6, 23, 21))                    # body
    pygame.draw.ellipse(art, FUR_LIGHT, (8, 18, 14, 7))              # belly
    pygame.draw.polygon(art, FUR, [(20, 9), (29, 16), (20, 23)])     # snout
    pygame.draw.circle(art, SKIN, (29, 16), 2)                       # nose
    if chasing:
        pygame.draw.circle(art, EYE_CHASING, (21, 13), 2)
    else:
        pygame.draw.circle(art, EYE, (21, 13), 1)
    x = 20 if frame else 16                                          # front paw, reaching or pulling
    pygame.draw.ellipse(art, SKIN, (x, 20, 9, 7))
    for i in range(3):
        pygame.draw.line(art, CLAW, (x + 7, 21 + i * 2), (x + 11, 21 + i * 2))
    pygame.draw.ellipse(art, SKIN, (9 if frame else 6, 24, 7, 4))    # back foot
    if flash:
        art.fill((255, 255, 255), special_flags=pygame.BLEND_RGB_MAX)
    if heading == (-1, 0):
        return pygame.transform.flip(art, True, False)
    return pygame.transform.rotate(art, {(1, 0): 0, (0, -1): 90, (0, 1): -90}[heading])
