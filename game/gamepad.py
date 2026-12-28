"""Game controller input. Uses SDL's controller mappings, so buttons are known by position
whatever the pad, and pads can be plugged in or swapped while the game runs."""

import pygame
from pygame._sdl2 import controller

from .settings import GAMEPAD_BUTTONS, GAMEPAD_DEADZONE

BUTTONS = {action: [getattr(pygame, f"CONTROLLER_BUTTON_{name.upper()}") for name in names]
           for action, names in GAMEPAD_BUTTONS.items()}

# Directions come from the d-pad or the left stick (many simple pads report their d-pad as a stick)
DIRECTIONS = {
    "left": (pygame.CONTROLLER_BUTTON_DPAD_LEFT, pygame.CONTROLLER_AXIS_LEFTX, -1),
    "right": (pygame.CONTROLLER_BUTTON_DPAD_RIGHT, pygame.CONTROLLER_AXIS_LEFTX, 1),
    "up": (pygame.CONTROLLER_BUTTON_DPAD_UP, pygame.CONTROLLER_AXIS_LEFTY, -1),
    "down": (pygame.CONTROLLER_BUTTON_DPAD_DOWN, pygame.CONTROLLER_AXIS_LEFTY, 1),
}


class Gamepad:
    """The first controller found. Call poll() once a frame, after pygame's events are read; then
    `held`, `pressed` and `released` are the actions down now, and just pressed or let go.
    They're all empty with no controller connected."""

    def __init__(self):
        controller.init()
        self.pad = None
        self.held: set[str] = set()
        self.pressed: set[str] = set()
        self.released: set[str] = set()

    @property
    def connected(self) -> bool:
        return self.pad is not None

    def poll(self):
        if self.pad and not self.pad.attached():
            self.pad = None
        if not self.pad:
            self.pad = self._find()
        held = self._read() if self.pad else set()
        self.pressed = held - self.held
        self.released = self.held - held
        self.held = held

    @staticmethod
    def _find():
        for i in range(controller.get_count()):
            if controller.is_controller(i):
                return controller.Controller(i)
        return None

    def _read(self) -> set[str]:
        pad = self.pad
        held = {action for action, buttons in BUTTONS.items() if any(pad.get_button(b) for b in buttons)}
        for action, (button, axis, sign) in DIRECTIONS.items():
            if pad.get_button(button) or pad.get_axis(axis) * sign > GAMEPAD_DEADZONE * 32767:
                held.add(action)
        return held
