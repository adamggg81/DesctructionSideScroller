"""How the water or lava around a body affects it: both push, slow and float it the same way, so
"water" here means either. The player and every enemy have a Wading; the game refreshes it each
frame, after the liquids have moved."""

import pygame

from .settings import (
    GRAVITY, MAX_FALL_SPEED, WATER_DRAG, WATER_EXIT_MARGIN, WATER_GRAVITY, WATER_MIN_DEPTH, WATER_MIN_FLOW,
    WATER_PUSH, WATER_PUSH_MAX, WATER_SINK_SPEED,
)


class Wading:
    def __init__(self):
        self.depth = 0.0       # px of water above the feet, up to the body's height
        self.in_water = False  # deep enough to count (WATER_MIN_DEPTH)
        self.flow = 0.0        # px/s the water around it is moving: negative left, positive right

    def update(self, rect: pygame.Rect, liquids):
        self.depth, flow = max((liquid.sense(rect) for liquid in liquids), key=lambda sensed: sensed[0])  # the deepest
        # Leaving takes a little less depth than entering, so ripples don't flicker the state
        limit = WATER_MIN_DEPTH - WATER_EXIT_MARGIN if self.in_water else WATER_MIN_DEPTH
        self.in_water = self.depth >= limit
        self.flow = flow if self.in_water and abs(flow) >= WATER_MIN_FLOW else 0.0

    @property
    def push(self) -> float:
        """Sideways px/s the current adds on top of the body's own velocity, like a conveyor belt."""
        return max(-WATER_PUSH_MAX, min(WATER_PUSH_MAX, self.flow * WATER_PUSH))

    def fall(self, vel_y: float, dt: float) -> float:
        """The body's vertical speed after `dt` of gravity. Water weakens gravity and limits how
        fast it sinks; a body that falls in faster than that is braked, not stopped dead."""
        if not self.in_water:
            return min(vel_y + GRAVITY * dt, MAX_FALL_SPEED)
        if vel_y > WATER_SINK_SPEED:
            return max(vel_y - WATER_DRAG * dt, WATER_SINK_SPEED)
        return min(vel_y + GRAVITY * WATER_GRAVITY * dt, WATER_SINK_SPEED)
