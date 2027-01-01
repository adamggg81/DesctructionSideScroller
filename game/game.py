"""Top-level game: window, main loop, input and world objects."""

import math
import random

import pygame

from .big_vines import LEAF_COLORS
from .boulder import ROCK, Boulder
from .camera import Camera
from .effects import Effects
from .exit_door import ExitDoor
from .fire import ASH_COLOR, Fire
from .gamepad import Gamepad
from .ladder import Ladder
from .music import Music
from .sfx import Sfx
from .enemies.cannon import MUZZLE
from .enemies import Arrow, Bat, Cannon, Corpse, Enemy, Explosive, Frog, Miner, Mole, Pickaxe, Skeleton, ThrownDynamite, Zombie
from .level import DIRT, EMPTY, STONE, TILE_TYPES, TNT, WOOD, Level
from .player import DIRECTIONS, Player
from .settings import (
    BAT_ROOM_CHANCE, BOULDER_DAMAGE, BOULDER_DAMAGE_SPEED, BOULDER_ENEMY_COOLDOWN, BOULDER_KNOCKBACK,
    BOULDER_SHOVE, BOULDER_SPEED_X, CHASM_BRIDGE, CORPSE_BLAST_DAMAGE, CORPSE_BLAST_KNOCKBACK, CORPSE_BLAST_RADIUS,
    CORPSE_FLASH_INTERVAL,
    CANNON_HEADROOM, CANNON_MAX_BOULDERS, CANNON_PERCH_HEIGHT, CANNON_ROOM_CHANCE,
    CUT_METER_COLOR, CUT_METER_COST, CUT_METER_EMPTY_COLOR, CUT_METER_FLASH_TIME, CUT_METER_KILL_GAIN, CUT_METER_LOW,
    CUT_METER_LOW_COLOR, CUT_METER_MAX, DIFFICULTY,
    FIRE_DAMAGE, FIRE_ENEMY_COOLDOWN, FIRE_KNOCK_UP, FIRE_LAVA_MIN, FPS, FROG_CROAK_GAP, FROG_ROOM_CHANCE, FROG_WATER_ROOM_CHANCE, FROG_WATER_ROOM_RANGE, LADDER_START_COUNT,
    LAVA_DAMAGE, LAVA_ENEMY_COOLDOWN, LAVA_KNOCK_UP, LAVA_PLAYER_OPACITY, LAVA_PLAYER_OUTLINE, MAX_DIFFICULTY, MAX_DT,
    MINER_ROOM_CHANCE,
    MOLE_LAVA_SPACING, MOLE_ROCK_RADIUS, MOLE_SAFE_RADIUS, MOLE_SPACING, MOLES, PLAYER_MAX_HEALTH,
    ROOM_MAX_ENEMIES, SCREEN_HEIGHT, SCREEN_WIDTH, SKELETON_ROOM_CHANCE, SPIKE_CEILING_RUNS, SPIKE_DAMAGE, SPIKE_ENEMY_COOLDOWN,
    SPIKE_SAFE_RADIUS, STOMP_TOLERANCE, STRIKE_COOLDOWN, STRIKE_KNOCKBACK, TEXT_COLOR, TILE, TITLE, ZOMBIE_ROOM_CHANCE,
    TNT_BLAST_DAMAGE, TNT_BLAST_KNOCKBACK, TNT_BLAST_RADIUS, TNT_FLASH_INTERVAL, TNT_LAVA_DEPTH, TNT_LAVA_STAGGER,
    TNT_LAVA_STAGGER_FRAMES, TNT_PUSH_DELAY, TNT_PUSH_SPEED, WIN_COLOR,
    VINE_LEAF_BURST,
)
from .push_block import PushBlock
from .tiles import DYNAMITE
from .spikes import CEILING, STEEL, Spike, place_spikes
from . import test_levels
from . import tnt as tnt_art
from .tnt import Dynamite, Tnt

JUMP_KEYS = (pygame.K_SPACE,)
EXIT_KEYS = (pygame.K_w, pygame.K_UP)


class Game:
    def __init__(self, test: int | None = None, seed: int | None = None):
        """`test`: index of a test level (see test_levels.py) to start in, instead of a random level.
        `seed`: seed of the random level to start in. Later levels are random again."""
        pygame.mixer.pre_init(44100, -16, 2, 1024)
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SCALED | pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 24)
        self.big_font = pygame.font.Font(None, 72)
        self.show_grid = False
        self.running = True
        self.music = Music()
        self.sfx = Sfx()
        self.gamepad = Gamepad()
        self.test = test
        self.difficulty = DIFFICULTY  # used by the next new_level(); raise it there to make levels progress
        self.new_level(seed)

    def new_level(self, seed: int | None = None):
        """A fresh random level, or a restart of the current test level if one is loaded."""
        if self.test is not None:
            self.level = Level.from_layout(test_levels.parse(self.test))
        else:
            self.level = Level(seed, self.difficulty)
        self.player = Player(self.level.spawn)
        self.exit_door = ExitDoor(self.level.exit_cell)
        self.won = False
        self.music.restart()
        self.ladders: list[Ladder] = []
        self.ladders_left = LADDER_START_COUNT
        self.camera = Camera(self.level.pixel_width, self.level.pixel_height)
        self.camera.snap_to(self.player.rect)
        self.effects = Effects()
        self.fire = Fire(self.level)
        self.strike_cooldown = 0.0
        self.croak_cooldown = 0.0  # > 0 while every frog keeps quiet
        self.tiles_destroyed = 0
        self.enemies_defeated = 0
        self.cut_meter = CUT_METER_MAX  # what's left for cutting tiles with the sword
        self.meter_gain_flash = 0.0   # > 0 just after an enemy's death refilled it
        self.meter_empty_flash = 0.0  # > 0 just after a cut failed because it's empty
        self.enemies: list[Enemy] = self.spawn_enemies()
        self.spikes: list[Spike] = self.spawn_spikes()
        self.tnts: list[Tnt] = [Tnt(col, row) for col, row in self.level.tnt_cells]
        self.boulders: list[Boulder] = [Boulder(*cell, direction * abs(BOULDER_SPEED_X))
                                        for cell, direction in self.level.boulder_spawns]
        self.push_time = 0.0  # s the player has been walking against a block
        self.tnt_lava_turn = 0  # which share of the TNT is checked for lava next (TNT_LAVA_STAGGER)
        self.corpses: list[Corpse] = []
        self.arrows: list[Arrow] = []
        self.thrown: list[Pickaxe | ThrownDynamite] = []
        self.level.big_vines.take_torn()  # no leaves from tiles cleared while setting up

    @property
    def blocks(self) -> list[PushBlock]:
        """Everything solid that rests, falls and can be pushed: TNT, and boulders that have stopped."""
        return [*self.tnts, *(b for b in self.boulders if not b.rolling)]

    def rolling_rects(self) -> list[pygame.Rect]:
        return [b.rect for b in self.boulders if b.rolling]

    def spawn_enemies(self) -> list[Enemy]:
        """Put zombies, skeletons, frogs and miners on the floors of cave rooms, bats on their ceilings,
        cannons on perches, and moles inside the rock, all away from the player's start.

        Each is rolled separately, so a room can have any mix of them, or none, up to
        ROOM_MAX_ENEMIES. The chances and that limit depend on the difficulty.
        """
        if self.level.enemy_spawns is not None:  # a test level places its own
            self.level.mole_tunnels.update(  # except one placed in the open
                cell for letter, cell in self.level.enemy_spawns
                if letter == "D" and Mole.enclosed(self.level, cell))
            enemies = [self.make_enemy(letter, cell) for letter, cell in self.level.enemy_spawns]
            for enemy, (_, cell) in zip(enemies, self.level.enemy_spawns):
                if isinstance(enemy, Zombie):
                    enemy.bridge = self.bridge_at(cell)
            return enemies
        rng = random.Random(self.level.seed)
        chances = ((Zombie, ZOMBIE_ROOM_CHANCE.at(self.difficulty)),
                   (Skeleton, SKELETON_ROOM_CHANCE.at(self.difficulty)))
        placed = []  # (room, enemy)
        for room in self.level.rooms[1:]:  # rooms[0] is where the player starts
            x, floor = room
            spots = [c for c in range(x - 4, x + 5) if self.level.can_stand(c, floor)]
            for kind, chance in chances:
                if spots and rng.random() < chance:
                    col = rng.choice(spots)
                    spots.remove(col)
                    placed.append((room, kind(pygame.Vector2(col * TILE, (floor - 2) * TILE))))
        placed += self.spawn_frogs([enemy.rect for _, enemy in placed])
        placed += self.spawn_bats()
        placed += self.spawn_cannons([enemy.rect for _, enemy in placed])
        placed += self.spawn_miners([enemy.rect for _, enemy in placed])
        kept = self.limit_per_room(placed)
        for enemy in kept:
            if isinstance(enemy, Cannon):
                self.build_perch(enemy)
        kept += self.spawn_bridge_guards(kept)
        return kept + self.spawn_moles()

    def bridge_at(self, cell: tuple[int, int]) -> pygame.Rect | None:
        """The wooden bridge under `cell`, between its two posts, for test levels. None if there isn't one."""
        level, (col, row) = self.level, cell
        ends = []
        for step in (-1, 1):
            c = col
            while level.get(c, row) in (EMPTY, TNT) and level.get(c, row + 1) == WOOD:
                c += step
            if level.get(c, row) != WOOD:
                return None
            ends.append(c)
        left, right = ends
        return pygame.Rect((left + 1) * TILE, (row + 1) * TILE, (right - left - 1) * TILE, CHASM_BRIDGE * TILE)

    def spawn_bridge_guards(self, others: list[Enemy]) -> list[Enemy]:
        """A zombie or miner for every chasm's bridge, on top of ROOM_MAX_ENEMIES, unless one of `others` is
        already standing there. Zombies only, at difficulties too low for miners."""
        rng = random.Random(self.level.seed + 8)  # its own stream, so other enemies don't shift
        guards = []
        for chasm in self.level.chasms:
            bridge = pygame.Rect(chasm.left * TILE, chasm.top * TILE, chasm.width * TILE, CHASM_BRIDGE * TILE)
            cols = list(range(chasm.left + 1, chasm.right - 1))
            rng.shuffle(cols)
            kind = rng.choice((Zombie, Miner))
            if MINER_ROOM_CHANCE.at(self.difficulty) <= 0:
                kind = Zombie
            on_it = bridge.move(0, -TILE)
            guard = next((e for e in others if isinstance(e, Zombie) and e.rect.colliderect(on_it)), None)
            if not guard:
                top = bridge.top - kind.HEIGHT_TILES * TILE
                spots = [c for c in cols if pygame.Rect(c * TILE, top, TILE, kind.HEIGHT_TILES * TILE).collidelist(
                    [e.rect for e in others]) == -1]
                guard = kind(pygame.Vector2((spots or cols)[0] * TILE, top))
                guards.append(guard)
            guard.bridge = bridge
        return guards

    def limit_per_room(self, placed: list[tuple[tuple[int, int], Enemy]]) -> list[Enemy]:
        """The enemies from (room, enemy) pairs, minus a random pick from each room that has more
        than ROOM_MAX_ENEMIES, so no kind is favored."""
        limit = round(ROOM_MAX_ENEMIES.at(self.difficulty))
        rng = random.Random(self.level.seed + 5)  # its own stream, so other enemies don't shift
        by_room = {}
        for room, enemy in placed:
            by_room.setdefault(room, []).append(enemy)
        dropped = []
        for group in by_room.values():
            dropped += rng.sample(group, max(0, len(group) - limit))
        return [enemy for _, enemy in placed if enemy not in dropped]

    @staticmethod
    def make_enemy(letter: str, cell: tuple[int, int]) -> Enemy:
        """An enemy from a test level's map: its feet in `cell` (a bat hangs in it,
        a mole is centered in it, and a cannon's bottom-left tile is in it)."""
        col, row = cell
        if letter == "B":
            return Bat(cell)
        if letter == "D":
            return Mole(cell)
        kind = {"Z": Zombie, "K": Skeleton, "F": Frog, "C": Cannon, "N": Miner}[letter]
        return kind(pygame.Vector2(col * TILE, (row + 1 - kind.HEIGHT_TILES) * TILE))

    def spawn_frogs(self, taken: list[pygame.Rect]) -> list[tuple[tuple[int, int], Frog]]:
        """Put a frog on the floor of some cave rooms, more often in ones with a pool, and
        clear of the enemies already there (`taken`). Returns (room, frog) pairs."""
        rng = random.Random(self.level.seed + 4)  # its own stream, so other enemies don't shift
        frogs = []
        for room in self.level.rooms[1:]:
            x, floor = room
            has_pool = any(abs(col - x) <= FROG_WATER_ROOM_RANGE and row == floor
                           for col, row in self.level.water_tiles)
            chance = FROG_WATER_ROOM_CHANCE if has_pool else FROG_ROOM_CHANCE
            if rng.random() >= chance.at(self.difficulty):
                continue
            spots = [c for c in range(x - 4, x + 5) if self.level.can_stand(c, floor)
                     and self.level.cell_rect(c, floor - 1).collidelist(taken) == -1]
            if spots:
                frogs.append((room, Frog(pygame.Vector2(rng.choice(spots) * TILE, (floor - 1) * TILE))))
        return frogs

    def spawn_bats(self) -> list[tuple[tuple[int, int], Bat]]:
        """Hang a bat from the ceiling of some cave rooms, away from the player's start.
        Returns (room, bat) pairs."""
        rng = random.Random(self.level.seed + 2)  # its own stream, so other enemies don't shift
        bats = []
        for room in self.level.rooms[1:]:
            x, floor = room
            if rng.random() >= BAT_ROOM_CHANCE.at(self.difficulty):
                continue
            spots = []
            for col in range(x - 5, x + 6):
                row = floor - 1
                while row > 0 and not self.level.is_solid(col, row - 1):
                    row -= 1  # climb the open column to the cell just under the ceiling
                if row < floor - 2 and row > 0:  # a real ceiling, with room below to fly
                    spots.append((col, row))
            if spots:
                col, row = rng.choice(spots)
                self.level.clear_flora(col, row - 1)  # no vine dangling through it
                bats.append((room, Bat((col, row))))
        return bats

    def spawn_cannons(self, taken: list[pygame.Rect]) -> list[tuple[tuple[int, int], Cannon]]:
        """Put a cannon in some cave rooms, in the air above where build_perch() will put its perch.
        Clear of the enemies already there (`taken`), the exit door and staircases. Returns (room, cannon) pairs."""
        level = self.level
        rng = random.Random(level.seed + 6)  # its own stream, so other enemies don't shift
        taken = [*taken, self.exit_door.rect.inflate(TILE * 2, 0)]
        taken += [pygame.Rect(c.left * TILE, 0, c.width * TILE, c.top * TILE) for c in level.chasms]  # not on a bridge
        wet = {*level.water_tiles, *level.lava_tiles}
        lowest, highest = CANNON_PERCH_HEIGHT
        cannons = []
        for room in level.rooms[1:]:
            x, floor = room
            if rng.random() >= CANNON_ROOM_CHANCE.at(self.difficulty):
                continue
            height = rng.randint(lowest, highest)
            cols = list(range(x - 4, x + 4))
            rng.shuffle(cols)

            def fits(col, perch):
                rows = perch + Cannon.HEIGHT_TILES
                area = pygame.Rect(col * TILE, (floor - rows) * TILE, 2 * TILE, rows * TILE)
                return (all(level.can_stand(c, floor, rows + CANNON_HEADROOM) and (c, floor) not in level.stair_steps
                            and not any((c, floor - k) in wet for k in range(1, rows + 1)) for c in (col, col + 1))
                        and area.collidelist(taken) == -1)

            spot = next(((col, perch) for perch in range(height, -1, -1) for col in cols if fits(col, perch)), None)
            if spot:
                col, perch = spot
                cannons.append((room, Cannon(pygame.Vector2(col * TILE, (floor - perch - Cannon.HEIGHT_TILES) * TILE))))
        return cannons

    def spawn_miners(self, taken: list[pygame.Rect]) -> list[tuple[tuple[int, int], Miner]]:
        """Put a miner on the floor of some cave rooms, out of the columns of the enemies already near
        that floor (`taken`), so none ends up in a cannon's perch. Returns (room, miner) pairs."""
        rng = random.Random(self.level.seed + 7)  # its own stream, so other enemies don't shift
        miners = []
        for room in self.level.rooms[1:]:
            x, floor = room
            if rng.random() >= MINER_ROOM_CHANCE.at(self.difficulty):
                continue
            rows = Cannon.HEIGHT_TILES + CANNON_PERCH_HEIGHT[1]
            spots = [c for c in range(x - 4, x + 5) if self.level.can_stand(c, floor)
                     and pygame.Rect(c * TILE, (floor - rows) * TILE, TILE, rows * TILE).collidelist(taken) == -1]
            if spots:
                miners.append((room, Miner(pygame.Vector2(rng.choice(spots) * TILE,
                                                          (floor - Miner.HEIGHT_TILES) * TILE))))
        return miners

    def build_perch(self, cannon: Cannon):
        """Fill in stone from under a cannon down to the floor. It can be dug away like any other."""
        for col in (cannon.rect.left // TILE, cannon.rect.right // TILE - 1):
            row = cannon.rect.bottom // TILE
            while not self.level.is_solid(col, row):
                self.level.set(col, row, STONE)
                row += 1

    def spawn_moles(self) -> list[Mole]:
        """Seal moles inside large blocks of dirt, stone and wood, clearing just the cell each starts in.
        They start clear of lava too, buried or not."""
        level, r = self.level, MOLE_ROCK_RADIUS
        rng = random.Random(level.seed + 3)  # its own stream, so other enemies don't shift
        spots = [(col, row) for row in range(r, level.rows - r) for col in range(r, level.cols - r)]
        rng.shuffle(spots)
        start = int(level.spawn.x // TILE), int(level.spawn.y // TILE)
        count = round(MOLES.at(self.difficulty))
        cells = []
        for col, row in spots:
            if len(cells) >= count:
                break
            if (max(abs(col - start[0]), abs(row - start[1])) > MOLE_SAFE_RADIUS
                    and all(max(abs(col - c), abs(row - w)) > MOLE_SPACING for c, w in cells)
                    and all(max(abs(col - c), abs(row - w)) > MOLE_LAVA_SPACING for c, w in level.lava_tiles)
                    and all(level.get(c, w) in (DIRT, STONE, WOOD)
                            for w in range(row - r, row + r + 1) for c in range(col - r, col + r + 1))):
                cells.append((col, row))
        for cell in cells:
            level.set(*cell, EMPTY)
        level.mole_tunnels.update(cells)
        return [Mole(cell) for cell in cells]

    def spawn_spikes(self) -> list[Spike]:
        """Floor spikes in the level's pits, and ceiling spikes kept away from the player's
        start, the exit door and where each enemy stands."""
        rng = random.Random(self.level.seed + 1)  # its own stream, so enemy placement doesn't shift
        keep_clear = [self.player.rect.inflate(SPIKE_SAFE_RADIUS * TILE * 2, SPIKE_SAFE_RADIUS * TILE * 2),
                      self.exit_door.rect.inflate(TILE * 4, TILE * 2)]
        keep_clear += [e.rect.inflate(TILE * 4, TILE * 4) for e in self.enemies]
        keep_clear += [self.level.cell_rect(*cell) for cell in self.level.lava_tiles]  # not inside a buried pocket
        keep_clear += [pygame.Rect(c.left * TILE, c.top * TILE, c.width * TILE, c.height * TILE)
                       for c in self.level.chasms]  # not under a bridge
        keep_clear += [pygame.Rect(col * TILE, (c.top - 6) * TILE, TILE, 6 * TILE)
                       for c in self.level.chasms for col in (c.left - 1, c.right)]  # nor where you hop its posts
        runs = 0 if self.level.test_name else SPIKE_CEILING_RUNS  # a test level places its own
        spikes = place_spikes(self.level, rng, runs, keep_clear)
        spikes += [Spike(col, row, CEILING) for col, row in self.level.ceiling_spikes]
        for spike in spikes:
            if not spike.points_up:  # no vine dangling through a ceiling spike
                col, row = spike.cell
                self.level.clear_flora(col, row - 1)
        return spikes

    # ------------------------------------------------------------------- loop
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000, MAX_DT)
            if self.player.dead:
                self.music.stop()
            self.music.update()
            self.handle_events()
            self.update(dt)
            self.draw()
            pygame.display.flip()
        pygame.quit()

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    self.running = False
                elif event.key == pygame.K_r:
                    self.new_level()
                elif pygame.K_0 <= event.key <= pygame.K_9:
                    number = event.key - pygame.K_0  # 1-9: that test level, 0: back to random levels
                    if number == 0 or number <= len(test_levels.LEVELS):
                        self.test = number - 1 if number else None
                        self.new_level()
                elif event.key == pygame.K_PAGEUP:
                    self.change_difficulty(1)
                elif event.key == pygame.K_PAGEDOWN:
                    self.change_difficulty(-1)
                elif event.key == pygame.K_g:
                    self.show_grid = not self.show_grid
                elif event.key == pygame.K_m:
                    self.music.toggle_mute()
                elif self.won:
                    continue
                elif event.key == pygame.K_b:
                    self.drop_boulder()
                elif event.key == pygame.K_f:
                    self.light_fire()
                elif event.key in EXIT_KEYS:
                    self.try_exit()
                elif event.key in JUMP_KEYS:
                    self.player.press_jump()
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3 and not self.won:
                self.place_ladder()
            elif event.type == pygame.KEYUP and event.key in JUMP_KEYS:
                self.player.release_jump()
        self.handle_gamepad()

    def change_difficulty(self, step: int):
        """Debug: step the difficulty, within 1 to MAX_DIFFICULTY, and start a new level with it.
        Does nothing at the limit. A test level just restarts, since it ignores the difficulty."""
        difficulty = max(1, min(MAX_DIFFICULTY, self.difficulty + step))
        if difficulty != self.difficulty:
            self.difficulty = difficulty
            self.new_level()

    def drop_boulder(self):
        """Debug: a boulder up to 3 tiles in front of the player, at head height, rolling the way
        they face (or back at them, if BOULDER_SPEED_X is negative)."""
        player = self.player
        col, row = player.rect.centerx // TILE, player.rect.top // TILE
        ahead = 0
        while ahead < 3 and not self.level.is_solid(col + (ahead + 1) * player.facing, row):
            ahead += 1
        if ahead and BOULDER_SPEED_X and not player.dead:
            self.boulders.append(Boulder(col + ahead * player.facing, row, player.facing * BOULDER_SPEED_X))

    def light_fire(self):
        """Debug: set fire to a tile right next to the player, aimed like a strike: ahead, or up or
        down with W or S held. Of the two tiles ahead, the first that can catch."""
        if self.player.dead:
            return
        direction = self.aim(*self.held_up_down())
        d = DIRECTIONS[direction]
        for cell in self.player.strike_targets(direction):
            if self.fire.ignite(*cell, side=(-int(d.x), -int(d.y))):
                break

    def held_up_down(self) -> tuple[bool, bool]:
        keys, pad = pygame.key.get_pressed(), self.gamepad.held
        return (keys[pygame.K_w] or keys[pygame.K_UP] or "up" in pad,
                keys[pygame.K_s] or keys[pygame.K_DOWN] or "down" in pad)

    def aim(self, up: bool, down: bool) -> str:
        """The direction a strike goes."""
        if up:
            return "up"
        if down:
            return "down"
        return "right" if self.player.facing > 0 else "left"

    def handle_gamepad(self):
        """Gamepad button presses. Held ones (move, crouch, strike) are read in update()."""
        pad = self.gamepad
        pad.poll()
        if "restart" in pad.pressed and (self.won or self.player.dead or "restart_modifier" in pad.held):
            self.new_level()
            return
        if "jump" in pad.released:
            self.player.release_jump()
        if self.won:
            return
        if "up" in pad.pressed:
            self.try_exit()
        if "jump" in pad.pressed:
            self.player.press_jump()
        if "ladder" in pad.pressed:
            self.place_ladder()

    def try_exit(self):
        """Win the level, if standing in the exit door."""
        if not self.player.dead and self.exit_door.contains(self.player.rect):
            self.won = True

    def update(self, dt: float):
        self.sfx.update_crackle(dt, [] if self.won else self.fire.sounds(), pygame.Vector2(self.player.rect.center),
                                self.camera.pos.x)
        if self.won:
            return
        keys = pygame.key.get_pressed()
        pad = self.gamepad.held
        left = keys[pygame.K_a] or keys[pygame.K_LEFT] or "left" in pad
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT] or "right" in pad
        up, down = self.held_up_down()
        move = right - left
        crouch = keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT] or "crouch" in pad
        climb = down - up
        self.push_blocks(dt, 0 if crouch or self.player.crouching else move)
        falling = [b.rect for b in self.blocks if not b.in_grid]
        self.player.update(dt, move, self.level, crouch, climb, self.ladders, falling)
        if self.player.jumped:
            self.player.jumped = False
            self.play_sound("jump")

        view = pygame.Rect(int(self.camera.pos.x), int(self.camera.pos.y), SCREEN_WIDTH, SCREEN_HEIGHT)
        # Enemies block each other. The rects are live, so each enemy sees where the ones
        # before it have already moved this frame.
        blockers = [e.rect for e in self.enemies if e.alive]
        self.croak_cooldown = max(0.0, self.croak_cooldown - dt)
        explosives, miners = self.explosives(), [e for e in self.enemies if isinstance(e, Miner)]
        for miner in miners:
            miner.explosives, miner.miners = explosives, miners
        for enemy in self.enemies:
            enemy.update(dt, self.level, self.player, blockers)
            if enemy.projectiles:
                self.play_sound("arrow", enemy.rect.center)
            if enemy.noise == "croak":
                if self.croak_cooldown > 0:
                    enemy.noise = None  # another frog just croaked
                else:
                    self.croak_cooldown = FROG_CROAK_GAP
            if enemy.noise:
                self.play_sound(enemy.noise, enemy.rect.center)
                enemy.noise = None
            self.arrows += enemy.projectiles
            enemy.projectiles.clear()
            self.thrown += enemy.thrown
            enemy.thrown.clear()
            for center, velocity in enemy.shots:
                self.fire_boulder(enemy, center, velocity)
            enemy.shots.clear()
            for cell in enemy.digs:
                self.break_tile(*cell, debris=6, count=False)
            enemy.digs.clear()
        self.check_enemy_contact()
        self.update_spikes(dt)
        self.burn_in_lava()
        self.burn_in_fire()
        self.roll_boulders(dt)
        self.update_blocks(dt)
        self.update_arrows(dt)
        self.update_thrown(dt)
        for corpse in self.corpses:
            if corpse.update(dt, self.level):
                self.explode(corpse.cell, CORPSE_BLAST_RADIUS, CORPSE_BLAST_DAMAGE, CORPSE_BLAST_KNOCKBACK)
        self.corpses = [c for c in self.corpses if not c.exploded]

        self.meter_gain_flash = max(0.0, self.meter_gain_flash - dt)
        self.meter_empty_flash = max(0.0, self.meter_empty_flash - dt)
        self.strike_cooldown -= dt
        wants_strike = keys[pygame.K_j] or pygame.mouse.get_pressed()[0] or "strike" in pad
        if wants_strike and self.strike_cooldown <= 0 and not self.player.dead:
            self.strike(self.aim(up, down))
            self.strike_cooldown = STRIKE_COOLDOWN

        self.update_fire(dt)
        self.remove_defeated()
        for liquid in self.level.liquids:
            liquid.update(dt)
            for point in liquid.splashes:
                if view.collidepoint(point):
                    self.effects.splash(point, liquid.kind.splash_colors)
        for cell in self.level.cool_lava(self.lava_blockers()):
            self.effects.steam(pygame.Vector2(self.level.cell_rect(*cell).center))
        for body in [self.player, *self.enemies]:
            body.wading.update(body.rect, self.level.liquids)
        for cell in self.level.big_vines.take_torn():
            self.effects.leaves(pygame.Vector2(self.level.cell_rect(*cell).center), LEAF_COLORS, VINE_LEAF_BURST)
        self.effects.update(dt, self.level)
        self.camera.update(dt, self.player.rect)

    def place_ladder(self):
        """Use a ladder from the inventory: its base goes in the player's head cell (where
        it would be standing up, if crouching), or at their feet if there's a low ceiling."""
        player = self.player
        if self.ladders_left <= 0 or player.dead:
            return
        col, base = player.rect.centerx // TILE, player.standing_rect.top // TILE
        if self.level.is_solid(col, base):
            base = player.rect.top // TILE
        if any(ladder.covers(col, base) for ladder in self.ladders):
            return  # already a ladder here
        ladder = Ladder.build(self.level, col, base)
        if ladder:
            self.ladders.append(ladder)
            self.ladders_left -= 1

    def check_enemy_contact(self):
        """Stomp enemies by landing on them, or when they jump up into the player's feet; any other
        touch hurts the player."""
        player = self.player
        if player.dead:
            return
        # A fast fall sinks the feet into an enemy, and if it survives the stomp (a cannon), the bounce can take
        # a few frames to get clear of it. That isn't a new touch
        player.bouncing_off = [e for e in player.bouncing_off
                               if player.vel.y < 0 and player.rect.colliderect(e.rect)]
        for enemy in self.enemies:
            if not enemy.alive or enemy in player.bouncing_off or not player.rect.colliderect(enemy.rect):
                continue
            # Standing still, vel.y flickers between 0 and a bit of gravity, so 0 has to count as well
            rising = enemy.prev_rect.top - enemy.rect.top > player.prev_bottom - player.rect.bottom
            closing = player.vel.y >= 0 or rising  # rising: faster than the player is, if they just jumped
            feet_above = (player.prev_bottom <= enemy.prev_rect.top  # however far it rose this frame
                          or player.prev_bottom <= enemy.rect.top + STOMP_TOLERANCE)
            if enemy.STOMPABLE and closing and feet_above:
                if enemy.hit_by_player():
                    self.camera.add_shake(3)
                player.bounce()  # even if it was too soon after the last hit to hurt it
                player.bouncing_off.append(enemy)
            else:
                if player.hurt(enemy.CONTACT_DAMAGE, enemy.rect.centerx):
                    self.camera.add_shake(6)
                enemy.touched_player()

    def update_spikes(self, dt: float):
        """Drop spikes whose tile is gone, then hurt and knock back anyone touching one."""
        settled = {s.cell for s in self.spikes if not s.falling}
        for spike in sorted(self.spikes, key=lambda s: -s.rect.bottom):  # lowest first: a stack drops together
            spike.update(dt, self.level, settled)

        player = self.player
        for spike in self.spikes:
            if not player.dead and spike.hurts(player.rect, player.prev_rect):
                away = self.push_direction(spike, player.rect, -player.facing)
                if player.hurt(SPIKE_DAMAGE, player.rect.centerx - away, spike.knockback):
                    self.camera.add_shake(5)
            for enemy in self.enemies:
                if enemy.alive and enemy.spike_cooldown <= 0 and spike.hurts(enemy.rect, enemy.prev_rect):
                    enemy.take_damage(SPIKE_DAMAGE)  # a killed enemy's body keeps the knockback
                    enemy.spike_cooldown = SPIKE_ENEMY_COOLDOWN
                    speed_x, vel_y = spike.knockback
                    enemy.vel.x = self.push_direction(spike, enemy.rect, -enemy.facing) * speed_x
                    enemy.vel.y = vel_y

    def burn_in_lava(self):
        """Hurt anyone touching lava, and light TNT sunk in it. The player is thrown upward but
        keeps their sideways speed."""
        lava, player = self.level.lava, self.player
        if lava not in self.level.liquids:
            return
        if not player.dead and player.invulnerable <= 0 and lava.burns(player.rect):
            going = 1 if player.vel.x >= 0 else -1
            if player.hurt(LAVA_DAMAGE, player.rect.centerx - going, (abs(player.vel.x), -LAVA_KNOCK_UP)):
                self.camera.add_shake(5)
        for enemy in self.enemies:
            if enemy.alive and enemy.lava_cooldown <= 0 and lava.burns(enemy.rect):
                enemy.take_damage(LAVA_DAMAGE)
                enemy.lava_cooldown = LAVA_ENEMY_COOLDOWN
        blocks = self.tnts
        if TNT_LAVA_STAGGER:
            blocks = blocks[self.tnt_lava_turn::TNT_LAVA_STAGGER_FRAMES]
            self.tnt_lava_turn = (self.tnt_lava_turn + 1) % TNT_LAVA_STAGGER_FRAMES
        for block in blocks:
            if not block.lit and self.in_deep_lava(block.rect) and block.ignite():
                self.play_sound("fuse", block.rect.center)  # no shake: it may be far away

    def burn_in_fire(self):
        """Hurt anyone touching a burning tile, and light TNT next to one."""
        player = self.player
        cell = None if player.dead or player.invulnerable > 0 else self.fire.touching(player.rect)
        if cell:
            tile = self.level.cell_rect(*cell)
            if player.rect.right <= tile.left or player.rect.left >= tile.right:  # beside them: thrown back from it
                burned = player.hurt(FIRE_DAMAGE, tile.centerx)
            else:  # under or over them: a hop that keeps their sideways speed
                going = 1 if player.vel.x >= 0 else -1
                burned = player.hurt(FIRE_DAMAGE, player.rect.centerx - going, (abs(player.vel.x), -FIRE_KNOCK_UP))
            if burned:
                self.camera.add_shake(5)
        for enemy in self.enemies:
            if enemy.alive and enemy.fire_cooldown <= 0 and self.fire.touching(enemy.rect, enemy.FIRE_REACH):
                enemy.take_damage(FIRE_DAMAGE)
                enemy.fire_cooldown = FIRE_ENEMY_COOLDOWN
        for block in self.tnts:
            if not block.lit and self.fire.touching(block.rect) and block.ignite():
                self.play_sound("fuse", block.rect.center)  # no shake: it may be far away

    def in_deep_lava(self, block: pygame.Rect) -> bool:
        """Lava comes at least TNT_LAVA_DEPTH of the way up either side of a TNT block, or is on
        top of it. A resting block is solid, with no lava in its own cell, so this looks just outside it."""
        lava = self.level.lava
        sides = (pygame.Rect(block.left - 1, block.top, 1, block.height),
                 pygame.Rect(block.right, block.top, 1, block.height))
        # On top: in a 1-wide hole, that's where the lava the block pushes out goes
        return (max(lava.sense(side)[0] for side in sides) >= TNT_LAVA_DEPTH * block.height
                or lava.burns(pygame.Rect(block.left, block.top - 1, block.width, 1)))

    def lava_blockers(self) -> list[pygame.Rect]:
        """Everything that lava can't turn to stone around (see Level.cool_lava). TNT at rest
        isn't here: no lava gets into its cell. Those of boulders and dynamite can fill up, so they all are."""
        return [self.player.rect, self.exit_door.rect, *(e.rect for e in self.enemies if e.alive),
                *(c.rect for c in self.corpses), *(s.rect for s in self.spikes),
                *(ladder.rect for ladder in self.ladders), *(t.rect for t in self.tnts if t.loose or not t.HOLDS_LIQUID),
                *(b.rect for b in self.boulders)]

    def push_blocks(self, dt: float, move: int):
        """Slide blocks along, and start one sliding if the player walks against it. Runs
        before the player moves, so they can follow right behind it."""
        pushed = self.block_against_player(move)
        self.push_time = self.push_time + dt if pushed else 0.0
        if (pushed and not pushed.slide_dir and self.push_time >= TNT_PUSH_DELAY
                and self.can_push(pushed, move)):
            pushed.start_slide(move, self.level)
        self.player.pushing = bool(pushed and pushed.slide_dir)

        for block in self.blocks:
            if block.slide_dir:
                left_over = block.slide(TNT_PUSH_SPEED * dt, self.level)
                # Still being pushed: straight on into the next cell, without a hitch
                if block is pushed and not block.slide_dir and self.can_push(block, move):
                    block.start_slide(move, self.level)
                    block.slide(left_over, self.level)
        self.level.sliding = [b.rect for b in self.blocks if b.slide_dir]

    def block_against_player(self, move: int) -> PushBlock | None:
        """The block the player is walking against, on the same floor as them, if any."""
        player = self.player
        if not move or player.dead or player.stun > 0 or player.climbing or not player.on_ground:
            return None
        for block in self.blocks:
            touching = (block.rect.left == player.rect.right if move > 0
                        else block.rect.right == player.rect.left)
            if (touching and block.in_grid and block.rect.bottom == player.rect.bottom
                    and block.slide_dir in (0, move)):
                return block
        return None

    def can_push(self, block: PushBlock, direction: int) -> bool:
        """A block moves only into a completely clear cell: terrain, spikes, other blocks,
        enemies and bodies all stop it. One with nothing under it is about to fall instead."""
        if not block.supported(self.level, {s.cell for s in self.spikes if not s.falling}):
            return False
        col, row = block.cell
        if self.level.is_solid(col + direction, row):
            return False
        obstacles = [*(e.rect for e in self.enemies if e.alive), *(c.rect for c in self.corpses),
                     *(s.rect for s in self.spikes), *(b.rect for b in self.blocks if b is not block),
                     *self.rolling_rects()]
        return self.level.cell_rect(col + direction, row).collidelist(obstacles) == -1

    def roll_boulders(self, dt: float):
        """Move the rolling boulders. Each breaks the terrain that turns it around (if it's fast enough), lights TNT, smashes
        spikes, bounces off other boulders and cannons, and hurts anyone it touches, from any side, or just shoves them
        if it's slow. Bodies don't slow it down."""
        player = self.player
        cannons = [e.rect for e in self.enemies if e.alive and not e.HIT_BY_BOULDERS]
        for boulder in self.boulders[:]:
            if not boulder.rolling:
                continue
            heading = boulder.direction  # which way it knocks whoever it hits, even if it bounces now
            boulder.roll(dt, self.level, self.boulders, cannons)
            if not boulder.rolling and boulder.rect.collidelist(cannons) != -1:
                self.crumble(boulder)  # it ran into another right at the muzzle, and would be stuck in the cannon
                continue
            if boulder.bumped:
                self.play_sound("boulder", boulder.rect.center)
            if boulder.struck:
                self.boulder_hit(boulder, heading)
            smashed = [s for s in self.spikes if s.rect.colliderect(boulder.rect)]
            for spike in smashed:
                self.effects.debris(pygame.Vector2(spike.rect.center), STEEL, 8)
                self.play_sound("boulder", spike.rect.center)
            if smashed:
                self.spikes = [s for s in self.spikes if s not in smashed]
            if not boulder.dangerous:
                self.shove_aside(boulder, heading)
                continue
            speed_x, speed_up = BOULDER_KNOCKBACK
            if not player.dead and boulder.rect.colliderect(player.rect):
                if player.hurt(BOULDER_DAMAGE, player.rect.centerx - heading, (speed_x, -speed_up)):
                    self.camera.add_shake(6)
            for enemy in self.enemies:
                if (enemy.alive and enemy.HIT_BY_BOULDERS and enemy.boulder_cooldown <= 0
                        and boulder.rect.colliderect(enemy.rect)):
                    enemy.take_damage(BOULDER_DAMAGE)  # a killed enemy's body keeps the knockback
                    enemy.boulder_cooldown = BOULDER_ENEMY_COOLDOWN
                    enemy.vel.update(heading * speed_x, -speed_up)

    def fire_boulder(self, cannon: Cannon, center: pygame.Vector2, velocity: pygame.Vector2):
        """A cannon's shot. Its oldest boulder crumbles if it already has CANNON_MAX_BOULDERS."""
        fired = [b for b in self.boulders if b.source is cannon]
        for boulder in fired[:max(0, len(fired) + 1 - CANNON_MAX_BOULDERS)]:
            self.crumble(boulder)
        self.boulders.append(Boulder.fired(center, velocity, cannon))
        out = velocity.normalize()
        self.effects.muzzle_blast(cannon.center + out * MUZZLE, out)

    def crumble(self, boulder: Boulder):
        """Remove a boulder, rolling or at rest, in a burst of rubble."""
        if boulder.in_grid:
            self.level.set(*boulder.cell, EMPTY)
        self.boulders.remove(boulder)
        self.effects.debris(pygame.Vector2(boulder.rect.center), ROCK, 14)

    def shove_aside(self, boulder: Boulder, heading: int):
        """A boulder too slow to hurt still knocks whoever it touches clear, away from its center."""
        speed_x, speed_up = BOULDER_SHOVE

        def away(body: pygame.Rect) -> int:
            dx = body.centerx - boulder.rect.centerx
            return (1 if dx > 0 else -1) if dx else heading

        if not self.player.dead and boulder.rect.colliderect(self.player.rect):
            self.player.shove(away(self.player.rect), speed_x, -speed_up)
        for enemy in self.enemies:
            if enemy.alive and enemy.HIT_BY_BOULDERS and boulder.rect.colliderect(enemy.rect):
                enemy.vel.update(away(enemy.rect) * speed_x, -speed_up)

    def boulder_hit(self, boulder: Boulder, heading: int):
        """A boulder slammed into terrain or TNT, sideways or overhead."""
        struck = boulder.struck
        tnt = next((t for t in self.tnts if t.in_grid and t.rect.colliderect(struck)), None)
        if tnt:
            self.ignite(tnt)
        elif (boulder.impact_speed < BOULDER_DAMAGE_SPEED  # too slow to break anything: it just bounces off
              or not self.break_tile(struck.centerx // TILE, struck.centery // TILE)):
            if struck.bottom <= boulder.rect.top:
                face, into = struck.midbottom, pygame.Vector2(0, -1)
            else:
                face, into = struck.midleft if heading > 0 else struck.midright, pygame.Vector2(heading, 0)
            self.effects.sparks(pygame.Vector2(face), into)
        self.play_sound("boulder", struck.center)

    def update_blocks(self, dt: float):
        """Drop blocks whose support is gone and burn lit fuses. A block lands on resting spikes
        and rests on the heads of the player, enemies and bodies, and on rolling boulders."""
        blocks = self.blocks
        floor_cells = {s.cell for s in self.spikes if not s.falling}
        # A block stacked on one that's sliding away stays up until the slide is done
        floor_cells |= {(b.col - b.slide_dir, b.cell[1]) for b in blocks if b.slide_dir}
        bodies = [self.player.rect, *(e.rect for e in self.enemies if e.alive), *(c.rect for c in self.corpses),
                  *self.rolling_rects()]
        for block in sorted(blocks, key=lambda b: -b.rect.bottom):  # lowest first: a stack drops together
            if block.update(dt, self.level, floor_cells, bodies):
                if block.in_grid:
                    self.level.set(*block.cell, EMPTY)
                    if block.slide_dir:  # let water and lava back into the part of the cell it was leaving
                        for liquid in self.level.liquids:
                            liquid.tile_changed(block.col - block.slide_dir, block.cell[1])
                cell = block.rect.centerx // TILE, block.cell[1]  # where it's seen, even mid-slide
                self.explode(cell, TNT_BLAST_RADIUS, TNT_BLAST_DAMAGE, TNT_BLAST_KNOCKBACK)
                self.effects.debris(pygame.Vector2(block.rect.center), tnt_art.COLOR, 10)
        self.tnts = [t for t in self.tnts if not t.exploded]
        self.level.sliding = [b.rect for b in self.blocks if b.slide_dir]

    def tnt_at(self, col: int, row: int) -> Tnt | None:
        """The solid TNT block in a cell, if any. A sliding one can be seen in two cells."""
        cell = self.level.cell_rect(col, row)
        return next((t for t in self.tnts if t.in_grid and t.rect.colliderect(cell)), None)

    def loose_block_hit(self, arrow) -> PushBlock | None:
        """A moving block or boulder the arrow touches: these are hit where they're seen, not by cell."""
        return next((b for b in [*self.tnts, *self.boulders] if b.loose and arrow.rect.colliderect(b.rect)), None)

    def tile_hit(self, arrow) -> int:
        """The tile at an arrow's tip, ignoring a cell that a sliding block hasn't reached yet."""
        cell = arrow.tip_cell
        if any(b.slide_dir and b.cell == cell for b in self.blocks):
            return EMPTY
        return self.level.get(*cell)  # outside the level reads as metal

    def ignite(self, block: Tnt | None):
        if block and block.ignite():
            self.camera.add_shake(2)
            self.play_sound("fuse", block.rect.center)

    @staticmethod
    def push_direction(spike: Spike, body: pygame.Rect, fallback: int) -> int:
        """Which way (-1 or 1) a spike knocks a body: away from the spike's center, or
        `fallback` (back the way it was facing) when it came straight down or up onto it."""
        dx = body.centerx - spike.rect.centerx
        if abs(dx) < 4:
            return fallback
        return 1 if dx > 0 else -1

    def update_arrows(self, dt: float):
        """Arrows fly level until they hit an enemy, the player or a tile, and stop at the first.
        A destructible tile breaks; metal throws sparks. An explosive arrow blows up instead,
        with the same blast as a zombie's body."""
        for arrow in self.arrows:
            arrow.update(dt)
            if arrow.explosive:
                if self.arrow_touches_something(arrow):
                    arrow.alive = False  # the blast does all the damage, including to what it hit
                    self.explode(arrow.tip_cell, CORPSE_BLAST_RADIUS, CORPSE_BLAST_DAMAGE, CORPSE_BLAST_KNOCKBACK,
                                 from_arrow=True)
                continue
            if self.hits_something_loose(arrow):
                arrow.alive = False
                continue
            col, row = arrow.tip_cell
            tile = self.tile_hit(arrow)
            if tile in (TNT, DYNAMITE):
                self.ignite(self.tnt_at(col, row))
                arrow.alive = False
            elif tile != EMPTY:
                if not self.break_tile(col, row, debris=8):
                    self.effects.sparks(pygame.Vector2(arrow.tip), pygame.Vector2(arrow.dir, 0))
                arrow.alive = False
        self.arrows = [a for a in self.arrows if a.alive]

    def hits_something_loose(self, missile) -> bool:
        """Resolve an arrow or pickaxe hitting an enemy, the player, or a moving block or boulder.
        Returns True if one stopped it. Tiles are up to the caller."""
        player = self.player
        heading = pygame.Vector2(missile.dir, 0)
        hit = next((e for e in self.enemies
                    if e.alive and missile.hurts(e) and missile.rect.colliderect(e.rect)), None)
        if hit:
            hit.take_damage(missile.damage)
            hit.vel.x += missile.dir * missile.knockback
            return True
        if any(e.alive and e.STOPS_ARROWS and missile.rect.colliderect(e.rect) for e in self.enemies):
            self.effects.sparks(pygame.Vector2(missile.tip), heading)
            return True
        if not player.dead and missile.rect.colliderect(player.rect):
            # Knocked back the way it was flying. Absorbed even while invulnerable.
            if player.hurt(missile.damage, player.rect.centerx - missile.dir):
                self.camera.add_shake(5)
            return True
        loose = self.loose_block_hit(missile)
        if isinstance(loose, Tnt):
            self.ignite(loose)
        elif loose:
            self.effects.sparks(pygame.Vector2(missile.tip), heading)
        return loose is not None

    def update_thrown(self, dt: float):
        """Miners' throws. A pickaxe stops at the first thing it hits, like an arrow, and lights TNT, but
        doesn't break tiles. Dynamite flies through bodies and becomes a lit TNT block where it lands."""
        spikes = [self.level.cell_rect(*s.cell) for s in self.spikes if not s.falling]  # it lands on top, as TNT does
        flying = []
        for missile in self.thrown:
            if isinstance(missile, ThrownDynamite):
                missile.update(dt, self.level, spikes)
                if missile.burst:
                    self.explode(missile.cell, TNT_BLAST_RADIUS, TNT_BLAST_DAMAGE, TNT_BLAST_KNOCKBACK)
                elif missile.on_ground:
                    missile.block = Dynamite(missile)
                    self.tnts.append(missile.block)
                else:
                    flying.append(missile)
                continue
            missile.update(dt)
            if self.hits_something_loose(missile):
                continue
            solid = self.level.solid_rects(missile.rect)
            if not solid:
                flying.append(missile)
                continue
            for block in self.tnts:
                if block.in_grid and block.rect.colliderect(missile.rect):
                    self.ignite(block)
            self.effects.sparks(pygame.Vector2(missile.tip), missile.vel.normalize())
        self.thrown = flying

    def arrow_touches_something(self, arrow) -> bool:
        """True if the arrow is touching anything that stops arrows (see update_arrows)."""
        return (any(e.alive and (e.HIT_BY_ARROWS or e.STOPS_ARROWS) and arrow.rect.colliderect(e.rect) for e in self.enemies)
                or (not self.player.dead and arrow.rect.colliderect(self.player.rect))
                or self.loose_block_hit(arrow) is not None
                or self.tile_hit(arrow) != EMPTY)

    def remove_defeated(self):
        self.play_hit_sounds()
        for enemy in self.enemies:
            if not enemy.alive:
                corpse = enemy.make_corpse()
                if corpse:
                    self.corpses.append(corpse)
                else:
                    self.effects.debris(enemy.center, enemy.COLOR, 18)
                self.enemies_defeated += 1
                if self.cut_meter < CUT_METER_MAX:
                    self.cut_meter = min(CUT_METER_MAX, self.cut_meter + CUT_METER_KILL_GAIN.at(self.difficulty))
                    self.meter_gain_flash = CUT_METER_FLASH_TIME
        self.enemies = [e for e in self.enemies if e.alive]

    def play_hit_sounds(self):
        """Sounds for this frame's damage. A blast can hit several enemies at once: they
        get one sound, from the nearest, so it doesn't stack up into a roar."""
        if self.player.was_hurt:
            self.player.was_hurt = False
            self.play_sound("player_hurt")
        hit = [e for e in self.enemies if e.was_hurt]
        if hit:
            me = pygame.Vector2(self.player.rect.center)
            nearest = min(hit, key=lambda e: me.distance_squared_to(e.rect.center))
            self.play_sound("enemy_hurt", nearest.rect.center)
            for enemy in hit:
                enemy.was_hurt = False

    def play_sound(self, name: str, where=None):
        """Play a sound effect; one with a world position fades with distance and is panned."""
        if where is None:
            self.sfx.play(name)
        else:
            self.sfx.play(name, pygame.Vector2(where), pygame.Vector2(self.player.rect.center), self.camera.pos.x)

    def update_fire(self, dt: float):
        """Light what lava touches, break the tiles that burn out, and steam where water puts one out."""
        lava = self.level.lava
        if lava in self.level.liquids:
            for cell in lava.touching_tiles(FIRE_LAVA_MIN):
                self.fire.ignite(*cell)
        for cell in self.fire.update(dt):
            self.break_tile(*cell, debris=8, count=False, color=ASH_COLOR)
        for cell in self.fire.put_out:
            self.effects.steam(pygame.Vector2(self.level.cell_rect(*cell).center))

    def break_tile(self, col: int, row: int, debris: int = 12, count: bool = True, color: tuple | None = None) -> bool:
        """Destroy a tile, throwing `debris` bits. Returns False, changing nothing, if there's no
        destructible tile there. `count=False` leaves it out of the "Tiles destroyed" total.
        `color` is the debris color, normally the tile's own."""
        tile = self.level.get(col, row)
        if tile not in TILE_TYPES or not TILE_TYPES[tile].destructible:
            return False
        self.level.set(col, row, EMPTY)
        self.effects.debris(pygame.Vector2(self.level.cell_rect(col, row).center), color or TILE_TYPES[tile].color, debris)
        if count:
            self.tiles_destroyed += 1
        return True

    @staticmethod
    def blast_area(cell: tuple[int, int], r: int) -> pygame.Rect:
        col, row = cell
        return pygame.Rect((col - r) * TILE, (row - r) * TILE, TILE * (2 * r + 1), TILE * (2 * r + 1))

    def explosives(self) -> list[Explosive]:
        """Everything with a burning fuse: TNT, bodies, and dynamite, except in mid-throw."""
        lit = [(t, (t.rect.centerx // TILE, t.cell[1]), TNT_BLAST_RADIUS, TNT_FLASH_INTERVAL) for t in self.tnts if t.lit]
        lit += [(d, d.cell, TNT_BLAST_RADIUS, TNT_FLASH_INTERVAL) for d in self.thrown
                if isinstance(d, ThrownDynamite) and d.bumped]
        lit += [(c, c.cell, CORPSE_BLAST_RADIUS, CORPSE_FLASH_INTERVAL) for c in self.corpses if c.fuse is not None]
        return [Explosive(source, self.blast_area(cell, r), source.fuse / interval) for source, cell, r, interval in lit]

    def explode(self, cell: tuple[int, int], r: int, damage: int, knockback: float, from_arrow: bool = False):
        """Blast every cell within r tiles of `cell` (a square: 3x3 at radius 1, 5x5 at radius 2):
        break destructible tiles, light any TNT, hurt the player and enemies.
        Flammable tiles just outside it may catch fire.
        One `from_arrow` spares the enemies that arrows glance off."""
        col, row = cell
        blast = self.blast_area(cell, r)
        center = pygame.Vector2(blast.center)
        for dr in range(-r, r + 1):
            for dc in range(-r, r + 1):
                self.break_tile(col + dc, row + dr)  # TNT is lit below instead
        self.fire.ignite_around(cell, r)
        self.effects.explosion(center, TILE * (r + 0.5))
        self.play_sound("explosion", center)
        self.camera.add_shake(6 + 2 * r)

        if self.player.rect.colliderect(blast):
            self.player.hurt(damage, center.x)
        for enemy in self.enemies:
            if enemy.alive and enemy.rect.colliderect(blast) and not (from_arrow and enemy.STOPS_ARROWS):
                enemy.take_damage(damage)  # a killed enemy leaves its own body: chain reactions
                enemy.vel.x += (1 if enemy.rect.centerx >= center.x else -1) * knockback
        for block in self.tnts:
            if not block.exploded and block.rect.colliderect(blast):
                block.ignite()  # chain reactions: it goes off after its own flashes

    def strike(self, direction: str):
        """Hit enemies in front of the player; if there are none, break the first solid tile.
        Only this uses up the cut meter; with it empty, the sword glances off tiles as if they were metal."""
        player = self.player
        player.start_strike(direction)
        self.play_sound("strike")
        d = DIRECTIONS[direction]
        targets = player.strike_targets(direction)

        hitboxes = player.strike_hitboxes(direction, self.level)

        def in_reach(rect: pygame.Rect) -> bool:
            return rect.collidelist(hitboxes) != -1 and not player.strike_blocked(direction, rect, self.level)

        struck = [e for e in self.enemies if e.alive and in_reach(e.rect)]
        for enemy in struck:
            if enemy.hit_by_player():
                enemy.vel.x += d.x * STRIKE_KNOCKBACK
                self.camera.add_shake(3)
        loose = [t for t in self.tnts if not t.in_grid and in_reach(t.rect)]
        for block in loose:  # falling TNT isn't in the grid, so it's hit like an enemy
            self.ignite(block)
        rocks = [b for b in self.boulders if not b.in_grid and in_reach(b.rect)]
        for boulder in rocks:  # the sword just glances off a moving boulder
            self.effects.sparks(pygame.Vector2(boulder.rect.center) - d * (TILE / 2), d)
        if struck or loose or rocks:
            targets = []  # the swing was spent on enemies, loose TNT or a moving boulder

        for col, row in targets:
            block = self.tnt_at(col, row)  # before the tile: a sliding block also shows in the cell it left
            if block:
                self.ignite(block)
                break
            if self.level.get(col, row) == EMPTY:
                continue
            if self.cut_meter > 0 and self.break_tile(col, row):
                self.cut_meter = max(0.0, self.cut_meter - CUT_METER_COST)
                self.camera.add_shake(1)
            else:
                if self.cut_meter <= 0:
                    self.meter_empty_flash = CUT_METER_FLASH_TIME
                center = pygame.Vector2(self.level.cell_rect(col, row).center)
                self.effects.sparks(center - d * (TILE / 2), d)
                self.camera.add_shake(1)
            break

    # ---------------------------------------------------------------- drawing
    def draw(self):
        offset = self.camera.offset
        self.screen.fill((0, 0, 0))
        self.level.draw(self.screen, offset, self.show_grid)
        self.fire.draw(self.screen, offset)
        view = self.screen.get_rect().move(int(offset.x), int(offset.y)).inflate(TILE * 2, TILE * 2)
        self.exit_door.draw(self.screen, offset)
        for spike in self.spikes:
            if spike.rect.colliderect(view):
                spike.draw(self.screen, offset)
        for block in [*self.tnts, *self.boulders]:
            if block.rect.colliderect(view):
                block.draw(self.screen, offset)
        for ladder in self.ladders:
            if ladder.rect.colliderect(view):
                ladder.draw(self.screen, offset)
        for body in [*self.corpses, *self.enemies]:
            if body.rect.colliderect(view):
                body.draw(self.screen, offset)
        for missile in [*self.arrows, *self.thrown]:
            if missile.rect.colliderect(view):
                missile.draw(self.screen, offset)
        self.player.draw(self.screen, offset)
        for liquid in self.level.liquids:
            liquid.draw(self.screen, offset)  # over the bodies, so they look submerged
        self._draw_player_in_lava(offset)
        for block in self.tnts:
            # Again, over the liquid cells it only partly covers. Dynamite is under liquid instead, but its
            # flashes are drawn over it: lava would hide the warning
            if (block.slide_dir if block.HOLDS_LIQUID else block.flashing) and block.rect.colliderect(view):
                block.draw(self.screen, offset)
        self.effects.draw(self.screen, offset)
        if self.show_grid:
            self._draw_currents(offset)
        self._draw_hud()

    def _draw_player_in_lava(self, offset):
        """Show the part of the player that's under lava through it, outlined: lava is nearly opaque."""
        lava = self.level.lava
        if lava not in self.level.liquids or LAVA_PLAYER_OPACITY <= 0 or not lava.touches(self.player.rect):
            return
        area = self.player.rect.inflate(TILE * 6, TILE * 6)  # room for the sword
        body = pygame.Surface(area.size, pygame.SRCALPHA)
        self.player.draw(body, pygame.Vector2(area.topleft))
        mask = pygame.mask.from_surface(body)
        shape = mask.to_surface(setcolor=LAVA_PLAYER_OUTLINE, unsetcolor=(0, 0, 0, 0))
        image = pygame.Surface(area.size, pygame.SRCALPHA)
        for step in ((-2, 0), (2, 0), (0, -2), (0, 2)):
            image.blit(shape, step, special_flags=pygame.BLEND_RGBA_MAX)
        mask.to_surface(image, setcolor=(0, 0, 0, 0), unsetcolor=None)  # leave just the outline
        body.set_alpha(round(255 * LAVA_PLAYER_OPACITY))
        image.blit(body, (0, 0))
        lava.erase_uncovered(image, *area.topleft)
        self.screen.blit(image, (area.x - int(offset.x), area.y - int(offset.y)))

    def _draw_currents(self, offset):
        """Debug, with the grid: depth, current and push for each body with water at its feet."""
        for body in [self.player, *self.enemies]:
            wading = body.wading
            if wading.depth <= 0:
                continue
            x, y = body.rect.centerx - int(offset.x), body.rect.top - int(offset.y) - 14
            color = (120, 230, 255) if wading.in_water else (150, 150, 150)
            text = f"{wading.depth:.0f}px  {wading.flow:+.0f}"
            self._text(text, (x - self.font.size(text)[0] / 2, y - 26))
            if wading.push:
                tip = x + round(wading.push / 2)
                back = 6 if wading.push > 0 else -6
                pygame.draw.line(self.screen, color, (x, y), (tip, y), 3)
                pygame.draw.polygon(self.screen, color, ((tip + back, y), (tip, y - 5), (tip, y + 5)))
            else:
                pygame.draw.circle(self.screen, color, (x, y), 3)

    def _draw_hud(self):
        col, row = self.player.rect.x // TILE, self.player.rect.y // TILE
        for i in range(PLAYER_MAX_HEALTH):
            self._heart((22 + i * 28, 22), filled=i < self.player.health)
        self._cut_meter_bar(pygame.Rect(11, 40, 134, 12))
        lines = [
            f"Tiles destroyed: {self.tiles_destroyed}   Enemies defeated: {self.enemies_defeated}",
            f"Tile pos: {col}, {row}   " + (f"Test level {self.test + 1}: {self.level.test_name}"
                                            if self.level.test_name else f"Seed: {self.level.seed}   Difficulty: {self.difficulty}"),
            self._exit_hint(),
            f"Ladders: {self.ladders_left}",
        ]
        for i, text in enumerate(lines):
            self._text(text, (10, 58 + i * 20))
        controls = [
            "A/D move   SPACE jump   SHIFT crouch/crawl   J/click: strike (hold W/S: up/down)   G grid   R new level",
            "Right-click: place ladder   hold W/S at a ladder: climb   SPACE: jump off   W/UP at door: exit",
            f"1-{min(9, len(test_levels.LEVELS))}: test levels (R restarts one)   0: back to random levels   PgUp/PgDn: difficulty   B: drop a boulder   F: light wood   M mute",
        ]
        if self.gamepad.connected:  # SNES-style button names
            controls.append("Gamepad: B jump   Y strike   X ladder   L/R crouch   Up at door: exit   Select+Start: new level")
        for i, text in enumerate(controls):
            self._text(text, (10, SCREEN_HEIGHT - 4 - 20 * (len(controls) - i)), alpha=170)
        fps = f"{self.clock.get_fps():.0f} FPS"
        self._text(fps, (SCREEN_WIDTH - 10 - self.font.size(fps)[0], 8))

        if self.won:
            self._banner("LEVEL COMPLETE", WIN_COLOR)
        elif self.player.dead:
            self._banner("YOU DIED", (230, 70, 70))

    def _banner(self, text: str, color):
        overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        self.screen.blit(overlay, (0, 0))
        title = self.big_font.render(text, True, color)
        self.screen.blit(title, title.get_rect(center=(SCREEN_WIDTH / 2, SCREEN_HEIGHT / 2 - 20)))
        button = "R or Start" if self.gamepad.connected else "R"
        sub = f"Press {button} " + ("to restart the test level" if self.level.test_name else "for a new level")
        self._text(sub, (SCREEN_WIDTH / 2 - self.font.size(sub)[0] / 2, SCREEN_HEIGHT / 2 + 25))

    def _exit_hint(self) -> str:
        """Debug: where the exit door is, and how far from the player (feet level to door floor)."""
        door, me = self.exit_door.rect, self.player.rect
        dx = round((door.centerx - me.centerx) / TILE)
        dy = round((door.bottom - me.bottom) / TILE)
        across = f"{abs(dx)} {'right' if dx > 0 else 'left'}" if dx else "here"
        down = f"{abs(dy)} {'down' if dy > 0 else 'up'}" if dy else "level"
        col, row = door.left // TILE, door.top // TILE
        return f"Exit door: {col}, {row}   ({across}, {down})"

    def _heart(self, center, filled: bool):
        x, y = center
        color = (220, 50, 60) if filled else (70, 40, 45)
        pygame.draw.circle(self.screen, color, (x - 5, y - 3), 6)
        pygame.draw.circle(self.screen, color, (x + 5, y - 3), 6)
        pygame.draw.polygon(self.screen, color, [(x - 11, y - 1), (x + 11, y - 1), (x, y + 11)])

    def _cut_meter_bar(self, bar: pygame.Rect):
        share = self.cut_meter / CUT_METER_MAX
        color = CUT_METER_LOW_COLOR if share <= CUT_METER_LOW else CUT_METER_COLOR
        rim = (15, 15, 20)
        if self.meter_empty_flash > 0:
            rim = CUT_METER_EMPTY_COLOR
        elif self.meter_gain_flash > 0:
            color = rim = (255, 255, 255)
        pygame.draw.rect(self.screen, rim, bar.inflate(4, 4), border_radius=4)
        pygame.draw.rect(self.screen, (45, 48, 58), bar, border_radius=2)
        if share > 0:
            fill = pygame.Rect(bar.topleft, (max(1, round(bar.width * share)), bar.height))
            pygame.draw.rect(self.screen, color, fill, border_radius=2)
        self._text(f"{math.ceil(share * 100)}%", (bar.right + 8, bar.top - 3))

    def _text(self, text, pos, alpha=255):
        shadow = self.font.render(text, True, (0, 0, 0))
        label = self.font.render(text, True, TEXT_COLOR)
        shadow.set_alpha(alpha)
        label.set_alpha(alpha)
        self.screen.blit(shadow, (pos[0] + 1, pos[1] + 1))
        self.screen.blit(label, pos)
