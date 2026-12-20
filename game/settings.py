"""Global tuning values. Everything is sized in whole grid tiles where possible."""

import math

TITLE = "Destruction Side-Scroller"

# ---------------------------------------------------------------- grid & screen
TILE = 32
SCREEN_TILES_W = 30
SCREEN_TILES_H = 17
SCREEN_WIDTH = TILE * SCREEN_TILES_W    # 960
SCREEN_HEIGHT = TILE * SCREEN_TILES_H   # 544
FPS = 60
MAX_DT = 1 / 30  # clamp frame time so a hitch can't push anything through a tile

# Level size, measured in screens
LEVEL_SCREENS_W = 8
LEVEL_SCREENS_H = 4
LEVEL_COLS = SCREEN_TILES_W * LEVEL_SCREENS_W   # 240
LEVEL_ROWS = SCREEN_TILES_H * LEVEL_SCREENS_H   # 68

# ---------------------------------------------------------------------- player
PLAYER_W_TILES = 1
PLAYER_H_TILES = 2

GRAVITY = 2400.0
JUMP_HEIGHT_TILES = 2
JUMP_MARGIN = 12  # extra pixels (frame-step physics loses ~5px) so a 2-tile ledge is reliably climbable (3 is not)
JUMP_SPEED = math.sqrt(2 * GRAVITY * (JUMP_HEIGHT_TILES * TILE + JUMP_MARGIN))
JUMP_CUT = 0.45          # upward speed multiplier when jump is released early
MAX_FALL_SPEED = 900.0   # < TILE / MAX_DT, so falling can never skip a tile

RUN_SPEED = 220.0
GROUND_ACCEL = 2200.0
AIR_ACCEL = 1400.0
FRICTION = 2600.0
COYOTE_TIME = 0.10       # can still jump briefly after walking off a ledge
JUMP_BUFFER = 0.12       # jump pressed just before landing still counts

# How many pixels the player may be nudged to slip into an exact-fit gap
ALIGN_ASSIST = 8

# ---------------------------------------------------------------------- strike
STRIKE_COOLDOWN = 0.20
STRIKE_SHOW_TIME = 0.12

# ---------------------------------------------------------------------- camera
CAMERA_DEADZONE_W = 96
CAMERA_DEADZONE_H = 64
CAMERA_LERP = 8.0

# ---------------------------------------------------------------------- colors
CAVE_BG = (42, 30, 24)
PLAYER_COLOR = (80, 200, 255)
TEXT_COLOR = (240, 240, 240)
