"""Global tuning values. Everything is sized in whole grid tiles where possible."""

import math
from dataclasses import dataclass

TITLE = "Destruction Side-Scroller"

# ------------------------------------------------------------------ difficulty
DIFFICULTY = 5               # what the game starts at: 1 is the easiest, and it can go as high as you like


@dataclass(frozen=True)
class Ramp:
    """A value that depends on the difficulty: 0 (absent) below `since`, `start` at `since`, rising
    evenly to `end` at `until`, and `end` from there on."""
    start: float
    end: float
    until: int
    since: int = 1

    def at(self, difficulty: int) -> float:
        if difficulty < self.since:
            return 0
        if difficulty >= self.until:
            return self.end
        return self.start + (self.end - self.start) * (difficulty - self.since) / (self.until - self.since)


# What random levels get at each difficulty. For something that first shows up at difficulty 4, and is
# as common as it gets by 8: Ramp(0.1, 0.5, since=4, until=8)
ROOM_MAX_ENEMIES = Ramp(1, 4, until=5)            # most enemies a cave room can start with, whatever the rolls below
                                                  # (rounded; moles don't count, since they aren't in rooms)
ZOMBIE_ROOM_CHANCE = Ramp(0.45, 0.7, until=5)     # chance (0-1) each cave room except the start gets a zombie
SKELETON_ROOM_CHANCE = Ramp(0.2, 0.4, since=2, until=5)    # each kind is rolled separately, so a room can get several
FROG_ROOM_CHANCE = Ramp(0.2, 0.4, until=5)
FROG_WATER_ROOM_CHANCE = Ramp(0.45, 0.85, until=5)  # instead, if there's a pool nearby (FROG_WATER_ROOM_RANGE)
BAT_ROOM_CHANCE = Ramp(0.25, 0.5, until=5)
CANNON_ROOM_CHANCE = Ramp(0.3, 0.3, since=5, until=5)
MINER_ROOM_CHANCE = Ramp(0.15, 0.3, since=3, until=5)
MOLES = Ramp(10, 30, until=5)                     # per level (rounded), each sealed in solid rock. Fewer if they don't fit
LAVA_POOLS = Ramp(2, 6, since=3, until=5)         # pools dug into cave floors per level (rounded; fewer if they don't
                                                  # fit), more of them deeper down
LAVA_POCKETS_MIN = Ramp(2, 4, since=3, until=5)   # fewest and most pockets of lava buried in the rock per level
LAVA_POCKETS_MAX = Ramp(4, 8, since=3, until=5)   # (rounded; fewer if they don't fit)

# ---------------------------------------------------------------- grid & screen
TILE = 32
SCREEN_TILES_W = 42
SCREEN_TILES_H = 30
SCREEN_WIDTH = TILE * SCREEN_TILES_W
SCREEN_HEIGHT = TILE * SCREEN_TILES_H
FPS = 60
MAX_DT = 1 / 30  # clamp frame time so a hitch can't push anything through a tile

# Level size in tiles, whatever the screen size
LEVEL_COLS = 240
LEVEL_ROWS = 68
# Percent of a random level's breakable tiles (dirt and stone) that are wood instead, in clumps. 0 is none
WOOD_PERCENT = 8
WOOD_CLUMP_WIDTH = (3, 8)   # tiles: smallest and largest clump
WOOD_CLUMP_HEIGHT = (2, 4)
# One cave room per this many tiles, so a smaller level gets fewer rooms rather than cramped ones
ROOM_SPACING_W = 30
ROOM_SPACING_H = 17
LEVEL_ROOMS_W = max(1, round(LEVEL_COLS / ROOM_SPACING_W))  # 8
LEVEL_ROOMS_H = max(1, round(LEVEL_ROWS / ROOM_SPACING_H))  # 4

# ---------------------------------------------------------------------- player
PLAYER_W_TILES = 1
PLAYER_H_TILES = 2

GRAVITY = 1500.0


def launch_speed(height_tiles: float) -> float:
    """Upward speed that rises height_tiles under GRAVITY, so launches keep their height if GRAVITY changes."""
    return math.sqrt(2 * GRAVITY * height_tiles * TILE)


JUMP_HEIGHT_TILES = 2
JUMP_MARGIN = 12  # extra pixels (frame-step physics loses ~5px) so a 2-tile ledge is reliably climbable (3 is not)
JUMP_SPEED = math.sqrt(2 * GRAVITY * (JUMP_HEIGHT_TILES * TILE + JUMP_MARGIN))
JUMP_CUT = 0.45          # upward speed multiplier when jump is released early
MAX_FALL_SPEED = 900.0   # < TILE / MAX_DT, so falling can never skip a tile

RUN_SPEED = 220.0
CROUCH_SPEED = 70.0     # moving while crouched.
GROUND_ACCEL = 2200.0
AIR_ACCEL = 1400.0
FRICTION = 2600.0
COYOTE_TIME = 0.10       # can still jump briefly after walking off a ledge
JUMP_BUFFER = 0.12       # jump pressed just before landing still counts

# How many pixels the player may be nudged to slip into an exact-fit gap
ALIGN_ASSIST = 8

# Health and getting hit
PLAYER_MAX_HEALTH = 5
INVULNERABLE_TIME = 1.5      # seconds of flashing after taking a hit
HURT_STUN_TIME = 0.25        # input ignored briefly so the knockback reads
HURT_KNOCKBACK = (280.0, launch_speed(1.5))  # sideways speed, upward speed that rises 1.5 tiles
STOMP_BOUNCE = launch_speed(2.8)  # upward speed after landing on an enemy's head: 2.8 tiles, higher
                                  # than a jump (~2.2), so stomping can reach otherwise-unreachable ledges
STOMP_TOLERANCE = 12         # px: feet may be this far below the head and still count
PLAYER_CROUCH_HEIGHT = 32    # px: body height while crouching (standing is 64). At most TILE, to fit 1-tile
                             # tunnels; that's also well below ARROW_HEIGHT, so it ducks arrows

# ---------------------------------------------------------------------- enemies
# Zombies and skeletons notice the player within this many tiles, whatever the screen size
ENEMY_NOTICE_RANGE_W = 15    # to either side
ENEMY_NOTICE_RANGE_H = 8.5   # up or down

ZOMBIE_SPEED = 85.0          # player runs at RUN_SPEED (220)
ZOMBIE_WANDER_SPEED = 30.0
ZOMBIE_ACCEL = 600.0
ZOMBIE_MEMORY = 1.5          # seconds it keeps chasing after the player gets out of range (ENEMY_NOTICE_RANGE_*)

# Skeleton archer
SKELETON_SPEED = 100.0          # backing-away speed; slow enough to catch
SKELETON_ACCEL = 600.0
SKELETON_KEEP_DISTANCE = 10    # tiles: backs away while the player is closer than this
SKELETON_FOLLOW_DISTANCE = 11.5  # tiles: farther than this, it walks toward the player instead. Keep above
                               # SKELETON_KEEP_DISTANCE; in between, it stands its ground
SKELETON_SHOOT_COOLDOWN = 2.0  # seconds after releasing an arrow before it starts drawing the next
SKELETON_AIM_BUFFER = 2        # tiles: also shoots when you're this far above/below its arrow's path
SKELETON_DRAW_TIME = 0.5       # seconds it stands still drawing the bow before release: the warning
SKELETON_JUMP_HEIGHT = 3       # tiles: backing into a wall or enemy, it jumps backwards over it
SKELETON_JUMP_SPEED_X = 200.0  # px/s backwards during that jump: enough to sail right over a zombie
SKELETON_JUMP_COOLDOWN = 2.0   # seconds between backward jumps, so it isn't too hoppy
SKELETON_LEDGE_PANIC_DISTANCE = 4  # tiles: backed up to a ledge, it jumps off if the player gets this close
SKELETON_EXPLOSIVE_CHANCE = 1 / 5  # chance each shot is a flashing arrow that explodes on contact, with the
                               # same blast as a zombie's body (CORPSE_BLAST_*)
EXPLOSIVE_ARROW_FLASH_INTERVAL = 0.12  # s between flashes of that arrow, on the bow and in flight
ARROW_SPEED = 420.0            # px/s, level flight forever. Keep below TILE / MAX_DT (960)
ARROW_DAMAGE = 1               # to the player or a zombie
ARROW_HEIGHT = 56              # px above the skeleton's feet: hits a standing player, clears a crouching one
ARROW_KNOCKBACK = 150.0  # sideways speed an arrow adds to the enemies it hits (up/down hits add none)

# Miner: chases like a zombie (ZOMBIE_*), and throws pickaxes and dynamite in an arc over your head
MINER_THROW_COOLDOWN = 1.5     # s after a throw before it winds up for the next
MINER_WINDUP_TIME = 0.4        # s it stands holding the throw overhead first: the warning
MINER_THROW_RANGE = 7          # tiles sideways: it only throws while you're this close
MINER_THROW_HEIGHT = 1         # tiles a throw rises, starting from on top of its head. With more height it also goes
                               # farther, but hits the ceiling in low caves: 1 just clears a tunnel 4 tiles high
MINER_THROW_SPEED_X = 250.0    # px/s sideways: lands about 4.5 tiles away on level ground, and hits you standing about
                               # 2 to 5.5 tiles away. Closer in, it goes over you
MINER_THROW_HEADROOM = 2       # open tiles it needs above its head to throw a pickaxe. With fewer, every throw is dynamite
MINER_DYNAMITE_CHANCE = 1 / 5  # chance each throw is dynamite (always, under a low ceiling): burns and explodes like TNT (TNT_FLASH*, TNT_BLAST_*)
MINER_FUSE_HEAD_START = 0.0    # s the dynamite has already burned when it's thrown. It burns 1.65 s in all and lands after
                               # about 0.6, so raise this to leave less time to get away
MINER_RETREAT_SPEED = 120.0    # px/s it backs away at from a blast: any lit TNT or dynamite, and zombies' and miners' bodies
MINER_NOTICE_FLASH = 1         # which flash makes it notice those: 1 is the first, 2 leaves it little time, 0 is as soon as it's
                               # lit. It always knows about its own dynamite
MINER_JUMP_HEIGHT = 2          # tiles: at a ledge with you level or above, it jumps blindly ahead
MINER_JUMP_SPEED_X = 200.0     # px/s during that jump: clears a gap of about 3 tiles
MINER_CLIMB_HEIGHT = 2         # tiles: chasing you into terrain up to this high, it jumps over it. Same for enemies in its way
MINER_LEAP_COOLDOWN = 2.0      # s between its jumps over other enemies, so two miners don't leapfrog nonstop
MINER_HEAD_HOP = 1.0           # tiles it hops up to get off another enemy's head, if it lands on one while chasing you
MINER_CLIMB_CLEARANCE = 0.4    # tiles that jump rises above the top of the obstacle
MINER_BELOW_MARGIN = 0.5       # tiles your feet must be below its own for it to walk off the ledge instead
PICKAXE_DAMAGE = 1             # to the player or an enemy (not miners)
PICKAXE_KNOCKBACK = ARROW_KNOCKBACK  # sideways speed it adds to the enemies it hits
PICKAXE_SPINS = 1.5            # turns per second in the air

# Frog: chases like a zombie, but only moves by hopping
FROG_HOP_HEIGHT = 3          # tiles: climbs ledges this high, one more than the player can jump
FROG_HOP_SPEED_X = 200.0     # px/s sideways in the air: nearly 5 tiles a hop. It can't steer once it has jumped
FROG_REST_TIME = 0.75        # s it sits between hops while chasing: your chance to hit it
FROG_WATER_HOP_HEIGHT = 6    # tiles, when it takes off in water. Water's weaker gravity adds a bit more from deep down
FROG_SCOOT_SPEED = 60.0      # px/s shuffling along under a ceiling too low to hop
FROG_MEMORY = 1.5            # seconds it keeps chasing after the player gets out of range (ENEMY_NOTICE_RANGE_*)
FROG_FRICTION = 2000.0       # px/s^2: how quickly it stops when it lands
FROG_CROAK_GAP = 0.3         # s after one frog croaks before any frog can again, so a crowd doesn't get noisy
FROG_IDLE_HOP_HEIGHT = 0.5   # tiles: the small hops it makes when it isn't chasing
FROG_IDLE_HOP_SPEED_X = 90.0
FROG_IDLE_TIME = (1.0, 3.5)  # s between those, shortest and longest
FROG_WATER_ROOM_RANGE = 6    # tiles: a pool this close to the middle of a room, to either side, makes a frog
                             # there more likely (FROG_WATER_ROOM_CHANCE)

# Bat
BAT_SPEED = 100.0            # px/s flying; slower than the player's RUN_SPEED (220), so it can be outrun
BAT_ACCEL = 500.0            # px/s^2: lower makes wider, swoopier turns
BAT_WAKE_RANGE = 8           # tiles: wakes when the player is below it and at most this far sideways
BAT_WAKE_MAX_DEPTH = 7      # tiles: ...and no more than this far below (so it doesn't wake through
                             # several floors of rock); set very high to drop the limit
BAT_HOVER_HEIGHT = 3         # tiles above the player's head it tries to fly to (lower under a ceiling)
BAT_DIVE_RANGE = 1.5         # tiles: once this close sideways, it swoops straight at the player
BAT_RETREAT_TIME = 0.6       # s it flutters back up after touching the player, or when it's about to touch water
BAT_PATH_RANGE = 30          # tiles: with no clear line to the player it flies a path around the
                             # rock, searched this far out; beyond that it just pushes straight at them
BAT_REPLAN_TIME = 0.4        # s between path searches

# Mole
MOLE_ROCK_RADIUS = 3         # tiles of dirt or stone needed on every side of where one starts: 3 = a 7x7 block
MOLE_SPACING = 12            # tiles kept between where they start
MOLE_SAFE_RADIUS = 15        # tiles around the player's start kept free of them
MOLE_LAVA_SPACING = 6        # tiles kept between where they start and any lava
MOLE_LIQUID_CAUTION = 0.3    # 0-1: how likely a wandering mole is to turn away each time it could dig into lava or
                             # water. 1: it never digs in, 0: it doesn't care. One that's chasing you never does
MOLE_HITBOX = 26             # px, square: what touches you and what your sword hits. At most TILE (32). It's
                             # always drawn a full tile wide, and can turn in its tunnels at any size
MOLE_SPEED = 80.0            # px/s through open tunnel
MOLE_DIG_TIME_DIRT = 0.35    # s to dig out one dirt tile, before it moves in
MOLE_DIG_TIME_STONE = 0.9    # same for stone. It can't dig metal or TNT
MOLE_DIG_TIME_WOOD = 0.6     # same for wood
MOLE_TURN_CHANCE = 0.25      # chance at each tile that a wandering mole turns instead of going straight on
MOLE_BORED_TIME = 3.0        # s awake without digging anything before a wandering mole sets off for fresh rock,
                             # through open caves if need be
MOLE_ACTIVE_RANGE = 20       # tiles: farther from you than this it sleeps, so it can't hollow out the level unseen
MOLE_CHASE_IN_TUNNELS = True  # it only starts chasing while you're in a tile a mole dug (any mole). False: anywhere
MOLE_CHASE_RANGE = 8         # tiles, straight through rock: you must also be closer than this for it to start...
MOLE_GIVE_UP_RANGE = 14      # ...and farther than this it stops, in a tunnel or not. Its routes can't stray farther from it either
MOLE_REST_TIME = 0.8         # s it stops still after touching you: your chance to hit back
MOLE_EMERGE_TIME = 0.5       # s after it digs out the floor you're standing on that it can't be stomped,
                             # so dropping onto it hurts you instead

# Cannon: never moves, fires boulders (see the boulders section for how those roll)
CANNON_HEALTH = 2
CANNON_RANGE = 15            # tiles, straight-line distance: it only fires while you're this close
CANNON_FIRE_INTERVAL = 4.0   # s between shots
CANNON_ANGLES = (0, 30, 60)  # degrees above horizontal, one picked at random for each shot. Keep them below 90
CANNON_VARIED_SHOTS = 10     # after this many shots, a cannon only uses the lowest and highest of those angles: by then it
                             # has broken up the terrain around it, and the ones between don't do much
CANNON_BOULDER_SPEED_X = 400.0  # px/s sideways, the same at every angle: a steeper shot only goes up faster, so it flies
                             # higher and farther. At most 960 (TILE / MAX_DT), so it can't skip through a tile
CANNON_BOULDER_MAX_SPEED_UP = 900.0  # px/s: the most a steep shot goes up at (75 degrees would need 1120). Same limit of 960
CANNON_FUSE_TIME = 0.7       # s the fuse burns before each shot: the warning. Also the soonest it fires once you come in range
CANNON_TURN_SPEED = 240.0    # degrees/s the barrel swings to the next shot's angle, or over to your side
CANNON_RECOIL_TIME = 0.25    # s the barrel kicks back after a shot, before it swings
CANNON_MAX_BOULDERS = 3      # per cannon: firing another crumbles its oldest, wherever that is. They roll for so long
                             # that they'd pile up otherwise
CANNON_PERCH_HEIGHT = (1, 2) # tiles, lowest and highest stone perch one starts on in random levels (lower if the ceiling
                             # is). On the floor, flat shots stop at the first step; from 3 up, steep ones hit the ceiling
CANNON_HEADROOM = 1          # open rows kept above it, over the perch

# Bodies left behind by defeated enemies: crumple, flash, then explode
CORPSE_CRUMPLE_TIME = 0.3    # seconds of the slump-to-the-floor animation
CORPSE_FLASHES = 3
CORPSE_FLASH_INTERVAL = 0.5  # a flash starts every this many seconds after the body lands
CORPSE_FLASH_TIME = 0.15     # how long each flash lasts; the blast follows the last one
CORPSE_FRICTION = 1500.0     # a knocked-back body slides to a stop
CORPSE_BLAST_RADIUS = 2      # tiles reached in every direction: 1 = 3x3 area, 2 = 5x5, ...
CORPSE_BLAST_DAMAGE = 1      # to the player and to enemies anywhere in the blast
CORPSE_BLAST_KNOCKBACK = 300.0  # sideways speed given to enemies caught in the blast

# ---------------------------------------------------------------------- spikes
SPIKE_DAMAGE = 1                 # to the player or an enemy, per touch
SPIKE_KNOCKBACK = (300.0, launch_speed(1.15))  # sideways speed, and upward speed rising 1.15 tiles,
                                               # given to whatever a spike hurts
SPIKE_CEILING_KNOCK_DOWN = 150.0 # downward-pointing spikes push down instead of up
SPIKE_HIT_WIDTH = 24             # px: the part of the tile that hurts, centered. A bit smaller than
SPIKE_HIT_HEIGHT = 20            # the art (32 wide, 26 tall) so brushing past the edge is forgiving
SPIKE_ENEMY_COOLDOWN = 1.0       # s before spikes can hurt the same enemy again (the player uses INVULNERABLE_TIME)
SPIKE_PITS = 25                  # floor spikes only sit in pits: this many dug into the floors per level
SPIKE_PIT_MAX_WIDTH = 2          # tiles; a 1-wide pit can be walked over, a 2-wide one needs a hop
SPIKE_CEILING_RUNS = 25          # groups of ceiling spikes per level
SPIKE_MAX_RUN = 2                # ceiling spikes side by side in one group
SPIKE_SPACING = 4                # tiles kept between pits and ceiling groups
SPIKE_SAFE_RADIUS = 10           # tiles around the player's start kept free of spikes

# ---------------------------------------------------------------------- TNT
TNT_BURIED = 100              # TNT blocks per level sealed inside dirt (all 8 neighbours dirt)
TNT_ON_FLOOR = 50            # TNT blocks per level sitting on cave floors
TNT_SPACING = 3              # tiles kept between TNT blocks, and between floor TNT and spike pits
TNT_SAFE_RADIUS = 10         # tiles around the player's start kept free of TNT
TNT_FLASHES = 3              # once lit (struck, shot, caught in a blast or sunk in lava) it flashes this many times...
TNT_FLASH_INTERVAL = 0.5     # ...a flash starting every this many seconds...
TNT_FLASH_TIME = 0.15        # ...each lasting this long, then explodes (same rhythm as a corpse)
TNT_BLAST_RADIUS = 2         # tiles reached in every direction: 2 = 5x5
TNT_BLAST_DAMAGE = 1         # to the player and to enemies anywhere in the blast
TNT_BLAST_KNOCKBACK = 300.0  # sideways speed given to enemies caught in the blast
TNT_PUSH_SPEED = 180.0       # px/s a pushed block (TNT or a stopped boulder) slides, and the player behind it (RUN_SPEED is 220)
TNT_PUSH_DELAY = 0.15         # s of walking against a resting block before it moves, so a brush doesn't shove it
TNT_LAVA_DEPTH = 0.5         # lava this far up either side of a block lights it (0-1, 1 = its full height)
TNT_LAVA_STAGGER = True      # True: check only some of the blocks for lava each frame, taking turns, to save time.
                             # False: check them all every frame
TNT_LAVA_STAGGER_FRAMES = 10  # how many frames a full round takes, so the most a block can light late (10 = 1/6 s)

# ---------------------------------------------------------------------- boulders
BOULDER_SPEED_X = 300.0      # px/s a boulder starts rolling at: positive is right, negative is left. RUN_SPEED is 220.
                             # Keep it between -960 and 960 (TILE / MAX_DT), so it can't skip through a tile
BOULDER_BOUNCE_LOSS = 0.05    # share of its speed lost each time it hits terrain or another boulder (0.2 = 20%; 1 stops it at once)
BOULDER_FRICTION = 5.0      # px/s of speed lost per second while rolling on a floor, not in the air. At 0 only
                             # bounces slow it, and it can keep going for over a minute
BOULDER_DAMAGE_SPEED = 100.0 # px/s: slower than this it does no damage, only shoves whoever it touches out of its way,
                             # and bounces off terrain without breaking it
BOULDER_CREEP_SPEED = 40.0   # px/s: once it's this slow it creeps on to the next column edge to stop
BOULDER_DAMAGE = 1           # to the player and to enemies it rolls into
BOULDER_KNOCKBACK = HURT_KNOCKBACK  # (sideways speed, upward speed) when it does damage
BOULDER_SHOVE = (180.0, launch_speed(0.6))  # the same for a harmless shove: 0.6 tiles up. Keep the sideways speed above
                             # BOULDER_DAMAGE_SPEED, so whoever it shoves gets clear of it
BOULDER_ENEMY_COOLDOWN = 1.0 # s before a boulder can hurt the same enemy again (the player uses INVULNERABLE_TIME)

# ---------------------------------------------------------------------- water
WATER_POOLS = 14                # pools dug into cave floors per level (fewer if they don't fit)
WATER_POOL_WIDTH = (3, 6)       # tiles, narrowest and widest
WATER_POOL_DEPTH = (2, 4)       # tiles, shallowest and deepest
WATER_POOL_SPACING = 6          # tiles kept between pools
WATER_SAFE_RADIUS = 8           # tiles around the player's start kept free of pools
WATER_CELLS_PER_TILE = 4        # water is simulated in cells this many to a tile (4 = 8px). Must divide TILE;
                                # smaller cells look finer, but cost more and make water fall slower
WATER_STEPS_PER_SECOND = 60     # falling water drops one cell per step (60 = 480 px/s)
WATER_FLOW_REACH = 8            # cells: how far along water evens out in one step. Lower is thicker, like syrup
WATER_CELL_BUDGET = 1500        # moving cells per step before a flood slows down to protect the frame rate
WATER_THIN = 0.375              # water on a floor shallower than this part of a cell (3px) evaporates...
WATER_EVAPORATE = 0.15          # ...losing this much of a cell per second
WATER_MIN_DEPTH = 12            # px of water above its feet before a body counts as in water
WATER_EXIT_MARGIN = 4           # px less than that before it counts as out again
WATER_PUSH = 1.0                # how much of the water's speed is added to a body in it, like a conveyor belt
WATER_PUSH_MAX = 120.0          # px/s, the most it adds. Above ZOMBIE_SPEED, so a strong current sweeps zombies along
WATER_GRAVITY = 0.75             # gravity in water, as a part of GRAVITY. Lower means higher jumps from deep water
WATER_SINK_SPEED = 150.0        # px/s, the fastest a body sinks (falling through air tops out at MAX_FALL_SPEED)
WATER_DRAG = 3000.0             # px/s^2: how hard water brakes a body that falls in faster than that
SWIM_MIN_DEPTH = 32             # px of water above the player's feet before jump swims (shallower: jumps from the ground only)
SWIM_STROKE_SPEED = 300.0       # px/s upward set by each press of jump while underwater (about 1.25 tiles a stroke)
SWIM_HEAD_CLEAR = 8             # px of the player's top out of the water that make a press a full jump, to leap out
SWIM_DRAG = 440.0               # px/s^2 slowing a swimmer who isn't steering: from RUN_SPEED to a stop in half a second
WATER_MIN_FLOW = 8.0            # px/s: water moving slower than this counts as still
WATER_FLOW_SMOOTHING = 0.2      # s over which the water's speed is averaged
WATER_COLOR_SHALLOW = (70, 150, 215, 135)  # red, green, blue, opacity (0-255)
WATER_COLOR_DEEP = (22, 62, 135, 185)
WATER_SURFACE_COLOR = (175, 225, 250, 210)

# ---------------------------------------------------------------------- lava
# Lava uses the same simulation as water. Only what's here differs; the rest of the WATER_* values apply to both
LAVA_POOL_WIDTH = (3, 5)        # tiles, narrowest and widest. A running jump clears 5, but only just
LAVA_POOL_DEPTH = (2, 3)        # tiles, shallowest and deepest
LAVA_POOL_SPACING = 6           # tiles kept between a lava pool and any other pool, water or lava
LAVA_POCKET_WIDTH = (3, 6)      # tiles, narrowest and widest
LAVA_POCKET_DEPTH = (2, 3)      # tiles, shallowest and deepest
LAVA_POCKET_ROCK = 2            # tiles of dirt or stone at least, on every side of a pocket
LAVA_SAFE_RADIUS = 12           # tiles around the player's start kept free of lava
LAVA_STEPS_PER_SECOND = 15      # falling lava drops one cell per step (15 = 120 px/s)
LAVA_FLOW_REACH = 4             # cells: how far along lava evens out in one step. Lower is thicker
LAVA_COLOR_SHALLOW = (250, 125, 25, 235)  # red, green, blue, opacity (0-255)
LAVA_COLOR_DEEP = (165, 30, 10, 250)
LAVA_SURFACE_COLOR = (255, 225, 110, 255)
LAVA_PLAYER_OPACITY = 0.1       # how strongly the player shows through lava (0-1). 0: only what the lava lets through
LAVA_PLAYER_OUTLINE = (45, 5, 0, 50)  # drawn around the player in lava, as orange fur blends in with it
LAVA_DAMAGE = SPIKE_DAMAGE      # to the player or an enemy, per touch
LAVA_KNOCK_UP = launch_speed(1.5)  # upward speed, rising 1.5 tiles, given to a player it burns
LAVA_ENEMY_COOLDOWN = 1.0       # s before lava can hurt the same enemy again (the player uses INVULNERABLE_TIME)
LAVA_BURN_MIN = 0.9             # lava hurts if any one 8px cell of it touching you is at least this full (0-1), not the
                                # whole tile. All but a pool's top cells are full, so even 1.0 burns below the surface.
                                # Keep it above WATER_THIN, so drying films are safe
LAVA_STONE_MIN = 0.25           # how full both must be to make stone where lava meets water. Less than that just
                                # fizzles away, so a trickle doesn't turn into whole tiles

# ---------------------------------------------------------------------- fire
FIRE_BURN_TIME = 4.0            # s a tile burns before it breaks
FIRE_CATCH_TIME = 1.0           # s a tile takes to catch: its flames grow, and it can't hurt anyone or light TNT yet
FIRE_WARNING_TIME = 1.0         # s before it breaks that glowing cracks show
FIRE_HEAT = 8                   # tiles: the farthest a fire can spread from where it started
FIRE_SPREAD_INTERVAL = 0.5      # s between a burning tile's chances to light the tiles touching it
FIRE_SPREAD_CHANCE_UP = 0.3     # chance each time (0-1) to light the tile above, if it's flammable
FIRE_SPREAD_CHANCE_SIDE = 0.18  # same for the tile on each side
FIRE_SPREAD_CHANCE_DOWN = 0.1   # same for the tile below
FIRE_LAVA_MIN = 0.25            # how full (0-1) an 8px cell of lava must be to light the tile it touches
FIRE_BLAST_CHANCE = 0.5         # chance (0-1) for a blast to light each flammable tile just outside it
FIRE_WATER_MIN = 0.375          # how full (0-1) an 8px cell of water must be to count against fire, so thin films don't.
                                # Moving water puts a tile out once it covers half of any side of it; still water does nothing
FIRE_WATER_USED = 2.0           # cells of water used up by putting out one tile (a whole tile of water is 16)
FIRE_RELIGHT_DELAY = 2.0        # s before a tile that was put out can catch again
FIRE_SOUND_TILES = 8           # tiles burning right by you that make the crackling its loudest. Fewer are quieter
FIRE_DAMAGE = 1                 # to the player or an enemy, per touch
FIRE_GRACE = 8                  # px: a burning tile only counts as touching when more than this much of it lines up with
                                # you (or an enemy or TNT), so clipping the edge of a nearly diagonal one is safe
FIRE_KNOCK_UP = launch_speed(0.75)  # upward speed, rising 0.75 tiles, given to a player burned from below or above
FIRE_ENEMY_COOLDOWN = 1.0       # s before fire can hurt the same enemy again (the player uses INVULNERABLE_TIME)

# ---------------------------------------------------------------------- chasms
# Wide pits with a wooden bridge over them, and spikes, water or lava at the bottom
CHASMS = 3                      # per level (fewer if they don't fit)
CHASM_WIDTH = (7, 10)           # tiles, narrowest and widest. A blast opens 5, and a running jump clears 5
CHASM_DEPTH = (6, 8)            # tiles from the top of the bridge to the bottom. A ladder reaches 8 (LADDER_HEIGHT)
CHASM_BRIDGE = 2                # tiles thick
CHASM_LIQUID_DEPTH = 2          # tiles of water or lava at the bottom. Leave a gap, or lava lights the bridge
CHASM_LAVA_DIFFICULTY = 3       # below this, those with lava get spikes or water instead
CHASM_SPACING = 20              # tiles kept between chasms
CHASM_POOL_SPACING = 2          # tiles kept between a chasm and a water pool
CHASM_SAFE_RADIUS = 12          # tiles around the player's start kept free of chasms

# ---------------------------------------------------------------------- ladders
LADDER_START_COUNT = 5       # ladders in the inventory at the start of each level
LADDER_HEIGHT = 8            # tiles, from the player's head row up (shorter if it meets terrain)
CLIMB_SPEED = 170.0          # px/s up or down a ladder
LADDER_REGRAB_DELAY = 0.3    # s after jumping off before a held W/S grabs a ladder again

# ---------------------------------------------------------------------- strike
STRIKE_COOLDOWN = 0.20
ENEMY_INVULNERABLE_TIME = STRIKE_COOLDOWN + 0.1  # s after a sword hit or stomp before either can hurt the same enemy
                          # again, so they don't stack. Nothing else is held back: explosions, spikes, lava...
STRIKE_SHOW_TIME = 0.15   # length of the sword swing animation
STRIKE_REACH = 1.5        # tiles in front of the body a sideways strike hits enemies (tiles still break 1 away)
STRIKE_VISUAL_REACH = 1.2 # tiles past the body the sideways sword tip is drawn (visual only; = STRIKE_REACH to match)
STRIKE_VERTICAL_REACH = 1.5         # tiles above the head / below the feet an up/down strike hits enemies
STRIKE_VERTICAL_VISUAL_REACH = 0.75  # tiles past the head / feet the up/down sword tip is drawn (visual only)
STRIKE_KNOCKBACK = 300.0  # sideways speed a sideways strike adds to the enemies it hits (up/down strikes add none)

# ------------------------------------------------------------------ cut meter
# Cutting terrain with the sword uses up the meter, and enemy deaths refill it. It starts each level full.
CUT_METER_MAX = 100.0
CUT_METER_COST = 1.0         # used by each tile the sword cuts. At 0 the sword can't cut tiles, only hit enemies and TNT
CUT_METER_KILL_GAIN = Ramp(5, 3, until=5)  # refilled by each enemy death, whatever killed it, up to CUT_METER_MAX.
                             # Less at higher difficulty, since there are more enemies to refill from
CUT_METER_LOW = 0.2          # 0-1: the bar turns to its warning color at or below this much of a full meter
CUT_METER_FLASH_TIME = 0.3   # s the bar lights up after a refill, or after trying to cut with it empty
CUT_METER_COLOR = (90, 190, 230)
CUT_METER_LOW_COLOR = (240, 150, 50)
CUT_METER_EMPTY_COLOR = (230, 60, 60)

# --------------------------------------------------------------------- gamepad
# Buttons for each action, named by position as on an Xbox pad: a = bottom, b = right, x = left,
# y = top (on a SNES-style pad those are labeled B, A, Y, X). Others: leftshoulder, rightshoulder,
# back (Select), start, leftstick, rightstick. The d-pad or left stick always moves.
GAMEPAD_BUTTONS = {
    "jump": ("a",),
    "strike": ("x",),
    "ladder": ("y",),
    "crouch": ("leftshoulder", "rightshoulder"),
    "restart": ("start",),            # new level, once you've won or died...
    "restart_modifier": ("back",),    # ...or any time while also holding this, so a stray press can't lose a level
}
GAMEPAD_DEADZONE = 0.5  # 0-1, how far a stick must be pushed to count

# ---------------------------------------------------------------------- camera
CAMERA_DEADZONE_W = 96
CAMERA_DEADZONE_H = 64
CAMERA_LERP = 8.0

# ---------------------------------------------------------------- tile looks
# Cosmetic only: collision always uses whole square tiles.
TILE_CORNER_RADIUS = 10   # px: rounding on solid corners that stick out into open space
METAL_CORNER_RADIUS = 5   # metal plates get a tighter curve
TILE_FILLET_RADIUS = 8    # px: curved fill-in where a floor meets a wall (inside corners). Keep it
                          # small: entities are drawn over it, but it shouldn't hide their feet
TILE_OUTLINE = 2          # px: dark rim along edges that face open space
ORE_VEINS = 240           # mineral clusters per level: copper (mostly shallow), gold, crystal (deep)
GOLD_SHARE = 0.9          # how common gold is among them. Copper goes from 1.2 at the top to 0.2 at the
                          # bottom, and crystal from 0 to 1.6
GRASS_CHANCE = 0.85       # dirt tops open to the cave when the level is made that grow grass
MOSS_CHANCE = 0.35        # same for stone tops, with patchy moss
VINE_CHANCE = 0.2         # dirt or stone ceilings with a vine hanging from them
BIG_VINES = 45            # thick leafy vines lying across the front of the dirt and stone, per level
BIG_VINE_LENGTH = (5, 15)  # tiles each one trails across
BIG_VINE_SPACING = 7      # tiles between the spots they grow from
VINE_LEAF_BURST = 9       # leaves that fly off when a tile with a thick vine on it breaks
BURIED_DETAILS = 90       # fossils, bones, rocks and dark soil bands per level, each spanning several dirt tiles
BURIED_SPACING = 3        # tiles kept clear between any two of them
BURIED_REPEAT_SPACING = 12  # the same between two of one kind
GREEN_PATCHES = 110       # patches of moss and clover on the face of the dirt, 1 to 4 tiles each
GREEN_SPACING = 2         # tiles kept clear between them, and between them and the buried details
GREEN_REPEAT_SPACING = 5  # the same between two of one kind
ROOT_CHANCE = 0.3         # grassy dirt tiles that send a root down into the dirt below
ROOT_LENGTH = (3, 8)      # tiles a root runs through, before its side branches
ROOT_BRANCH_CHANCE = 0.3  # chance per tile that a root puts out a shorter side branch
IVY_CHANCE = 0.25         # dirt wall tops and ceilings where a strand of ivy starts creeping
IVY_LENGTH = (2, 7)       # most tile faces a strand of ivy covers. It stops early at the foot of a wall

# ---------------------------------------------------------------------- music
MUSIC_VOLUME = 0.6          # 0-1. M mutes and unmutes in game
MUSIC_FADE_IN = 2.0         # s the theme takes to fade in when it starts
MUSIC_FADE_OUT = 0.5        # s it takes to fade out when the player dies
SFX_VOLUME = 0.8            # 0-1, all sound effects
SFX_HEARING_RANGE = 1400.0  # px: effects fade with distance from the player, silent past this

# ---------------------------------------------------------------------- colors
CAVE_BG = (42, 30, 24)
TEXT_COLOR = (240, 240, 240)
WIN_COLOR = (240, 200, 40)  # the "LEVEL COMPLETE" banner

# ------------------------------------------------------------------ difficulty limit
# The highest difficulty where anything still changes, found from the ramps. PageUp stops here.
# Keep this at the end of the file, so it sees every Ramp above.
MAX_DIFFICULTY = max(value.until for value in list(globals().values()) if isinstance(value, Ramp))
