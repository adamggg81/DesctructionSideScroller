"""The player: running, jumping, grid collision and strike targeting."""

import math

import pygame

from .cat_sprite import CRAWL_SHOULDER, MARGIN, draw_cat
from .settings import (
    AIR_ACCEL, ALIGN_ASSIST, CLIMB_SPEED, COYOTE_TIME, CROUCH_SPEED, LADDER_REGRAB_DELAY, FRICTION, GROUND_ACCEL,
    HURT_KNOCKBACK, HURT_STUN_TIME, INVULNERABLE_TIME, JUMP_BUFFER, JUMP_CUT,
    JUMP_SPEED, PLAYER_CROUCH_HEIGHT, PLAYER_H_TILES, PLAYER_MAX_HEALTH,
    PLAYER_W_TILES, RUN_SPEED, STOMP_BOUNCE, STRIKE_REACH, STRIKE_SHOW_TIME, STRIKE_VERTICAL_REACH,
    STRIKE_VERTICAL_VISUAL_REACH, STRIKE_VISUAL_REACH, SWIM_DRAG, SWIM_HEAD_CLEAR, SWIM_MIN_DEPTH, SWIM_STROKE_SPEED, TILE,
    TNT_PUSH_SPEED,
)
from .wading import Wading

STRIDE_LENGTH = 11.0  # px of travel per radian of walk cycle (sets leg speed)

SWIM_STROKE_TIME = 0.5  # s a swim stroke's animation takes, before going back to treading water
SWIM_LEAN = 14.0        # degrees the body leans forward swimming sideways at full speed

# Sword sweeps, in degrees for a right-facing player (0 = forward, 90 = up).
# Mirrored automatically when facing left. Every swing travels top-to-bottom.
SWEEPS = {
    "forward": (75.0, -75.0),   # overhead down to low in front
    "up": (165.0, 15.0),        # over the head from behind to in front
    "down": (-15.0, -165.0),    # under the feet from in front to behind
}
SHOULDER = (18, 33)  # sword pivot relative to the hitbox's top-left (facing right)

DIRECTIONS = {
    "left": pygame.Vector2(-1, 0),
    "right": pygame.Vector2(1, 0),
    "up": pygame.Vector2(0, -1),
    "down": pygame.Vector2(0, 1),
}


def approach(value: float, target: float, step: float) -> float:
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


class Player:
    WIDTH = TILE * PLAYER_W_TILES
    HEIGHT = TILE * PLAYER_H_TILES

    def __init__(self, spawn: pygame.Vector2):
        self.rect = pygame.Rect(0, 0, self.WIDTH, self.HEIGHT)
        self.respawn(spawn)

    def respawn(self, spawn: pygame.Vector2):
        self.pos = pygame.Vector2(spawn)
        self.vel = pygame.Vector2()
        self.rect.size = (self.WIDTH, self.HEIGHT)
        self.rect.topleft = (round(self.pos.x), round(self.pos.y))
        self.on_ground = False
        self.facing = 1
        self.coyote = 0.0
        self.jump_buffer = 0.0
        self.jumped = False      # set on the frame a jump starts (for its sound); the game clears it
        self.stroking = False    # rising from a swim stroke, which letting go of jump doesn't cut short
        self.move = 0
        self.strike_dir = "right"
        self.strike_timer = 0.0
        self.crouching = False   # change it with _set_crouching, which resizes the body too
        self.cramped = False     # crouching with no room to stand up
        self.pushing = False  # walking behind a sliding TNT block; the game sets it before update()
        self.climbing = None  # the Ladder being climbed, if any
        self.regrab_delay = 0.0
        self.health = PLAYER_MAX_HEALTH
        self.invulnerable = 0.0
        self.was_hurt = False    # set when a hit lands (for its sound); the game clears it
        self.stun = 0.0
        self.prev_bottom = self.rect.bottom  # used to tell a stomp from a side hit
        self.bouncing_off = []   # enemies just stomped, until clear of them; the game keeps this up to date
        self.prev_rect = self.rect.copy()    # where it was last frame: which side it touched a spike from
        self.anim_time = 0.0
        self.walk_phase = 0.0
        self.stroke_time = SWIM_STROKE_TIME  # s since the last swim stroke began (for its animation)
        self.lean = 0.0          # degrees forward, while swimming
        self.wading = Wading()   # the water it's in; the game keeps this up to date

    @property
    def dead(self) -> bool:
        return self.health <= 0

    @property
    def standing_rect(self) -> pygame.Rect:
        """The full-height body, feet where they are now. The same as `rect` unless crouching."""
        return pygame.Rect(self.rect.x, self.rect.bottom - self.HEIGHT, self.WIDTH, self.HEIGHT)

    @property
    def reach_rect(self) -> pygame.Rect:
        """The body that strikes are measured from: crouching doesn't shorten their reach unless
        there's a low ceiling overhead."""
        return self.rect if self.cramped else self.standing_rect

    def _has_room(self, level, blockers, body: pygame.Rect) -> bool:
        """Whether the standing body `body` fits: no terrain in it, nor any of `blockers` (falling
        TNT, which isn't in the grid) except those the player already overlaps."""
        return not level.solid_rects(body) and not any(
            body.colliderect(b) and not self.rect.colliderect(b) for b in blockers)

    def _set_crouching(self, crouching: bool):
        """Crouch or stand up, keeping the feet in place. Check _has_room before standing up."""
        self.crouching = crouching
        height = PLAYER_CROUCH_HEIGHT if crouching else self.HEIGHT
        shift = self.rect.height - height
        self.rect.y += shift
        self.pos.y += shift
        self.rect.height = height

    def hurt(self, amount: int, from_x: float, knockback: tuple[float, float] | None = None) -> bool:
        """Take damage unless still flashing from the last hit. Returns True if it landed.

        `knockback` is (sideways speed away from from_x, vertical velocity: negative is up).
        By default it's HURT_KNOCKBACK, thrown upward."""
        if self.invulnerable > 0 or self.dead:
            return False
        self.health = max(0, self.health - amount)
        self.invulnerable = INVULNERABLE_TIME
        speed_x, vel_y = knockback or (HURT_KNOCKBACK[0], -HURT_KNOCKBACK[1])
        self.shove(1 if self.rect.centerx >= from_x else -1, speed_x, vel_y)
        self.was_hurt = True
        return True

    def shove(self, direction: int, speed_x: float, vel_y: float):
        """Knock back without hurting. Input is ignored for a moment, as after a hit."""
        self.stun = HURT_STUN_TIME
        self.climbing = None  # knocked off any ladder
        self.vel.x = direction * speed_x
        self.vel.y = vel_y

    def bounce(self):
        """Pop upward after stomping an enemy."""
        self.vel.y = -STOMP_BOUNCE
        self.coyote = 0.0
        self.climbing = None

    # ------------------------------------------------------------------ input
    def press_jump(self):
        self.jump_buffer = JUMP_BUFFER

    def release_jump(self):
        if not self.stroking and self.vel.y < 0 and not self.climbing:
            self.vel.y *= JUMP_CUT

    def try_grab(self, ladders, level, direction: int, blockers=()) -> bool:
        """Grab a ladder in the player's column (direction -1 = up, 1 = down). True if grabbed.
        Climbing is done upright, so there must be room to stand.

        Climbing down only grabs in mid-air: on the ground there's nowhere lower to go.
        """
        if (self.climbing or self.dead or self.stun > 0 or self.regrab_delay > 0
                or (direction > 0 and self.on_ground)):
            return False
        col = self.rect.centerx // TILE
        for ladder in ladders:
            if ladder.col != col or not self.rect.colliderect(ladder.rect):
                continue
            snapped = self.standing_rect
            snapped.x = col * TILE
            if not self._has_room(level, blockers, snapped):
                return False
            self._set_crouching(False)
            self.rect.x = snapped.x
            self.pos.x = snapped.x
            self.vel.update(0, 0)
            self.climbing = ladder
            self.jump_buffer = self.coyote = 0.0
            return True
        return False

    # ----------------------------------------------------------------- update
    def update(self, dt: float, move: int, level, crouch: bool = False, climb: int = 0, ladders=(), blockers=()):
        """`climb` is the held climb direction: -1 up, 1 down, 0 neither. Holding it while
        in a ladder's column grabs the ladder. `blockers` are extra rects that stop sideways
        movement and standing up (falling TNT), except any the player already overlaps."""
        self.prev_bottom = self.rect.bottom
        self.prev_rect = self.rect.copy()
        self.invulnerable = max(0.0, self.invulnerable - dt)
        self.stun = max(0.0, self.stun - dt)
        self.regrab_delay = max(0.0, self.regrab_delay - dt)
        if self.stun > 0 or self.dead:
            move = climb = 0
            crouch = False
            self.jump_buffer = 0.0
            self.climbing = None
        if climb and not self.climbing:
            self.try_grab(ladders, level, climb, blockers)
        if self.climbing and self._climb(dt, move, climb, level):
            self.cramped = False
            self._advance_timers(dt)
            return
        # Crouching only starts on the ground. It lasts, whatever would end it, while there's no
        # room to stand up: under a low ceiling, or just after dropping out from under one.
        can_stand = not self.crouching or self._has_room(level, blockers, self.standing_rect)
        crouch = (crouch and self.on_ground) or not can_stand
        if crouch != self.crouching:
            self._set_crouching(crouch)
        self.move = move
        if self.stun > 0:
            pass  # let the knockback carry us
        elif move:
            self.facing = move
            accel = GROUND_ACCEL if self.on_ground else AIR_ACCEL
            if self.pushing:  # bumping the block zeroed vel; start from its speed to stay against it
                self.vel.x = move * TNT_PUSH_SPEED
            speed = CROUCH_SPEED if self.crouching else RUN_SPEED
            self.vel.x = approach(self.vel.x, move * speed, accel * dt)
        elif self.on_ground:
            self.vel.x = approach(self.vel.x, 0, FRICTION * dt)
        elif self.swimming:
            self.vel.x = approach(self.vel.x, 0, SWIM_DRAG * dt)

        self.coyote = COYOTE_TIME if self.on_ground else max(0.0, self.coyote - dt)
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        if self.jump_buffer > 0 and self.coyote > 0 and can_stand:
            if self.crouching:
                self._set_crouching(False)
            self.vel.y = -JUMP_SPEED
            self.jump_buffer = self.coyote = 0.0
            self.jumped = True
            self.stroking = False
        elif self.jump_buffer > 0 and not self.crouching and self.wading.depth >= SWIM_MIN_DEPTH:
            self._swim()

        self.vel.y = self.wading.fall(self.vel.y, dt)
        if self.vel.y >= 0:
            self.stroking = False

        # The current is added to the move, not to vel: friction would eat it, or it would build up
        self._move_x((self.vel.x + self.wading.push) * dt, level, blockers)
        self._move_y(self.vel.y * dt, level)
        self.on_ground = bool(level.solid_rects(self.rect.move(0, 1)))
        self.cramped = self.crouching and not self._has_room(level, blockers, self.standing_rect)
        self._advance_timers(dt)

    def _swim(self):
        """One stroke up. The speed is set, not added, so mashing jump can't build it up. With
        the head out of the water it's a full jump instead, enough to leap out onto a ledge."""
        at_surface = self.wading.depth <= self.rect.height - SWIM_HEAD_CLEAR
        self.vel.y = min(self.vel.y, -(JUMP_SPEED if at_surface else SWIM_STROKE_SPEED))
        self.jump_buffer = 0.0
        self.stroking = True
        self.stroke_time = 0.0
        self.jumped = at_surface  # only the leap makes the jump sound

    def _climb(self, dt: float, move: int, climb: int, level) -> bool:
        """Move on the ladder. Returns False if the player let go and normal physics should run."""
        ladder = self.climbing
        if self.jump_buffer > 0:            # jump off
            self.climbing = None
            self.jump_buffer = 0.0
            self.vel.y = -JUMP_SPEED
            self.jumped = True
            self.regrab_delay = LADDER_REGRAB_DELAY  # so a held W doesn't catch the ladder at once
            return False
        if move and not climb:              # step off sideways
            self.climbing = None
            self.vel.y = 0.0
            return False

        self.move = 0
        self.vel.update(0, climb * CLIMB_SPEED)
        self._move_y(self.vel.y * dt, level, nudge=False)
        if self.rect.bottom < ladder.rect.top:  # feet can climb as high as the ladder's top
            self.rect.bottom = ladder.rect.top
            self.pos.y = self.rect.y
            self.vel.y = 0.0
        self.on_ground = bool(level.solid_rects(self.rect.move(0, 1)))
        if (climb > 0 and self.on_ground) or self.rect.top >= ladder.rect.bottom:
            self.climbing = None            # reached the ground, or climbed off the bottom
        return True

    def _advance_timers(self, dt: float):
        self.strike_timer = max(0.0, self.strike_timer - dt)
        self.anim_time += dt
        self.stroke_time += dt
        lean = SWIM_LEAN * min(1.0, abs(self.vel.x) / RUN_SPEED) if self.swimming else 0.0
        self.lean = approach(self.lean, lean, SWIM_LEAN * 6 * dt)
        if self.walking:
            speed = TNT_PUSH_SPEED if self.pushing else abs(self.vel.x or self.vel.y)
            self.walk_phase += speed * dt / STRIDE_LENGTH
        else:
            self.walk_phase = 0.0

    @property
    def swimming(self) -> bool:
        """Off the ground in water deep enough to swim in. Not while crouched, which can briefly
        happen dropping out from under a low ceiling."""
        return not self.on_ground and not self.climbing and not self.crouching and self.wading.depth >= SWIM_MIN_DEPTH

    @property
    def walking(self) -> bool:
        """Legs animate when running or crawling on the ground or moving on a ladder."""
        if self.climbing:
            return self.vel.y != 0
        return self.on_ground and (self.pushing or abs(self.vel.x) > 20)

    def _move_x(self, dx: float, level, blockers=()):
        before = self.rect.copy()
        self.pos.x += dx
        self.rect.x = round(self.pos.x)
        blocked = [b for b in blockers if self.rect.colliderect(b) and not before.colliderect(b)]
        hits = level.solid_rects(self.rect) + blocked
        if not hits:
            return
        # Slightly off the grid? Slide vertically into a gap (tunnels, ledges).
        if not blocked and self._try_nudge(level, vertical=True):
            return
        if dx > 0:
            self.rect.right = min(h.left for h in hits)
        elif dx < 0:
            self.rect.left = max(h.right for h in hits)
        self.pos.x = self.rect.x
        if self.vel.x * dx > 0:  # not if a current pinned us while we walk away from the wall
            self.vel.x = 0

    def _move_y(self, dy: float, level, nudge: bool = True):
        self.pos.y += dy
        self.rect.y = round(self.pos.y)
        hits = level.solid_rects(self.rect)
        if not hits:
            return
        # Going up into a shaft, or standing still over a 1-wide hole: slide into it.
        if nudge and (dy < 0 or not self.move):
            if self._try_nudge(level, vertical=False):
                return
        if dy > 0:
            self.rect.bottom = min(h.top for h in hits)
        elif dy < 0:
            self.rect.top = max(h.bottom for h in hits)
        self.pos.y = self.rect.y
        self.vel.y = 0

    def _try_nudge(self, level, vertical: bool) -> bool:
        """Shift up to ALIGN_ASSIST px on the other axis to find a free spot."""
        for d in range(1, ALIGN_ASSIST + 1):
            for step in (-d, d):
                test = self.rect.move(0, step) if vertical else self.rect.move(step, 0)
                if not level.solid_rects(test):
                    self.rect = test
                    if vertical:
                        self.pos.y = test.y
                    else:
                        self.pos.x = test.x
                    return True
        return False

    # ----------------------------------------------------------------- strike
    def start_strike(self, direction: str):
        self.strike_dir = direction
        self.strike_timer = STRIKE_SHOW_TIME

    def strike_hitboxes(self, direction: str, level) -> list[pygame.Rect]:
        """The areas a strike hits enemies in. Sideways: the player's full height,
        STRIKE_REACH tiles deep, split into one strip per tile row. Up or down: the player's
        width, STRIKE_VERTICAL_REACH tiles deep, split into one strip per tile column. Each
        strip stops at its first solid tile, so the sword can't reach through walls."""
        r = self.reach_rect
        if direction in ("up", "down"):
            reach = round(STRIKE_VERTICAL_REACH * TILE)
            strips = []
            for col in range(r.left // TILE, (r.right - 1) // TILE + 1):
                left = max(r.left, col * TILE)
                right = min(r.right, (col + 1) * TILE)
                if direction == "up":
                    bottom = self.rect.top  # when crouching, the gap where the head was counts too
                    strip = pygame.Rect(left, r.top - reach, right - left, bottom - r.top + reach)
                    walls = level.solid_rects(strip)
                    if walls:
                        strip.top = max(w.bottom for w in walls)
                        strip.height = bottom - strip.top
                else:
                    strip = pygame.Rect(left, r.bottom, right - left, reach)
                    walls = level.solid_rects(strip)
                    if walls:
                        strip.height = min(w.top for w in walls) - r.bottom
                if strip.height > 0:
                    strips.append(strip)
            return strips

        reach = round(STRIKE_REACH * TILE)
        strips = []
        for row in range(r.top // TILE, (r.bottom - 1) // TILE + 1):
            top = max(r.top, row * TILE)
            bottom = min(r.bottom, (row + 1) * TILE)
            if direction == "right":
                strip = pygame.Rect(r.right, top, reach, bottom - top)
                walls = level.solid_rects(strip)
                if walls:
                    strip.width = min(w.left for w in walls) - r.right
            else:
                strip = pygame.Rect(r.left - reach, top, reach, bottom - top)
                walls = level.solid_rects(strip)
                if walls:
                    strip.left = max(w.right for w in walls)
                    strip.width = r.left - strip.left
            if strip.width > 0:
                strips.append(strip)
        return strips

    def strike_blocked(self, direction: str, target: pygame.Rect, level) -> bool:
        """Whether terrain shields `target` from a sideways strike: a solid tile between it and
        the player in any row they share. So a low wall protects a zombie standing behind it
        even though the row above is open, but not one standing on top of the wall."""
        if direction not in ("left", "right"):
            return False
        r = self.reach_rect
        top, bottom = max(r.top, target.top), min(r.bottom, target.bottom)
        left, right = (r.right, target.left) if direction == "right" else (target.right, r.left)
        if right <= left or bottom <= top:
            return False
        return bool(level.solid_rects(pygame.Rect(left, top, right - left, bottom - top)))

    def strike_targets(self, direction: str) -> list[tuple[int, int]]:
        """Grid cells a strike checks, in priority order. Only the first solid one is hit.

        Sideways strikes reach every tile beside the body but always hit the upper one
        first, so one swing breaks exactly one tile and you know which. Crouching flips
        the order to hit the lower tile first, the only one under a low ceiling.
        """
        r = self.reach_rect
        if direction == "up":
            return [(r.centerx // TILE, r.top // TILE - 1)]
        if direction == "down":
            return [(r.centerx // TILE, (r.bottom - 1) // TILE + 1)]
        col = (r.right - 1) // TILE + 1 if direction == "right" else r.left // TILE - 1
        rows = list(range(r.top // TILE, (r.bottom - 1) // TILE + 1))  # top to bottom
        if self.crouching:
            rows.reverse()
        return [(col, row) for row in rows]

    # Sword sweep geometry (shared by the sword drawing and the slash effect)
    def sweep_angles(self, direction: str) -> tuple[float, float]:
        """Start and end angle of the swing in world space, in degrees (0 = right, 90 = up)."""
        start, end = SWEEPS["forward" if direction in ("left", "right") else direction]
        if self.facing < 0:
            start, end = 180.0 - start, 180.0 - end
        return start, end

    def sweep_progress(self) -> float:
        """0 at the start of the swing, 1 at the end (eased so it starts fast)."""
        t = 1.0 - self.strike_timer / STRIKE_SHOW_TIME
        return 1.0 - (1.0 - t) ** 2

    def sword_length(self, direction: str) -> float:
        """The blade is stretched so its tip lands STRIKE_VISUAL_REACH tiles past the body when
        swinging sideways, and STRIKE_VERTICAL_VISUAL_REACH tiles past the head or feet up or down."""
        if direction in ("left", "right"):
            return (self.WIDTH - SHOULDER[0]) + STRIKE_VISUAL_REACH * TILE
        pivot_y = self.sword_pivot().y
        to_edge = pivot_y - self.reach_rect.top if direction == "up" else self.rect.bottom - pivot_y
        return to_edge + STRIKE_VERTICAL_VISUAL_REACH * TILE

    def sword_pivot(self) -> pygame.Vector2:
        x = SHOULDER[0] if self.facing > 0 else self.WIDTH - SHOULDER[0]
        y = self.rect.bottom - CRAWL_SHOULDER if self.crouching else self.rect.y + SHOULDER[1]
        return pygame.Vector2(self.rect.x + x, y)

    # ---------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, offset: pygame.Vector2):
        if self.invulnerable > 0 and int(self.invulnerable * 15) % 2:
            return  # flicker while invulnerable
        r = self.rect.move(-int(offset.x), -int(offset.y))
        sword_angle = None
        if self.strike_timer > 0:
            start, end = self.sweep_angles(self.strike_dir)
            sword_angle = start + (end - start) * self.sweep_progress()

        # The sprite is drawn facing right, so the paw gets the mirrored-back angle
        local_angle = None
        if sword_angle is not None:
            local_angle = sword_angle if self.facing > 0 else 180.0 - sword_angle
        airborne = not self.on_ground and not self.climbing
        sprite = draw_cat(self.walk_phase, self.walking, airborne, self.vel.y < 0,
                          self.anim_time, local_angle, self.crouching,
                          self.stroke_time / SWIM_STROKE_TIME if self.swimming else None)
        if self.facing < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        spot = sprite.get_rect(bottomleft=(r.x - MARGIN, r.bottom))
        if self.lean and sword_angle is None:  # upright while striking, so the paw stays on the sword
            sprite = pygame.transform.rotate(sprite, -self.lean * self.facing)
            spot = sprite.get_rect(center=spot.center)
        surface.blit(sprite, spot)

        if sword_angle is not None:
            pivot = self.sword_pivot() - offset
            length = self.sword_length(self.strike_dir)
            self._draw_trail(surface, pivot, start, sword_angle, length)
            self._draw_sword(surface, pivot, sword_angle, length)

    @staticmethod
    def _draw_trail(surface, pivot: pygame.Vector2, start_deg: float, now_deg: float, length: float):
        """Motion arc behind the blade, from where the swing began to where it is now."""
        lo, hi = sorted((math.radians(start_deg), math.radians(now_deg)))
        if hi - lo < 0.05:
            return
        for radius, width, color in ((length - 2, 4, (255, 255, 255)), (length - 10, 2, (200, 220, 255))):
            rect = pygame.Rect(pivot.x - radius, pivot.y - radius, radius * 2, radius * 2)
            pygame.draw.arc(surface, color, rect, lo, hi, width)

    @staticmethod
    def _draw_sword(surface, pivot: pygame.Vector2, angle_deg: float, length: float):
        d = pygame.Vector2(1, 0).rotate(-angle_deg)  # screen y points down
        side = pygame.Vector2(-d.y, d.x)
        guard = pivot + d * 8
        tip = pivot + d * length
        pygame.draw.line(surface, (110, 70, 35), pivot, guard, 5)                  # handle
        pygame.draw.line(surface, (90, 90, 100), guard - side * 6, guard + side * 6, 4)  # crossguard
        pygame.draw.line(surface, (225, 230, 240), guard, tip, 5)                  # blade
        pygame.draw.line(surface, (255, 255, 255), guard + side, tip + side, 1)    # edge glint
