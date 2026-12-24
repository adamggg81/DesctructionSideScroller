"""Procedurally drawn player character: an orange cat in an explorer's pith helmet.

Everything is drawn facing right on a small canvas, then flipped for facing left.
The canvas has margins around the 32x64 hitbox so the hat brim, ears and tail can overhang.
"""

import math

import pygame

MARGIN = 8        # left/right overhang
TOP_MARGIN = 14   # room above the hitbox for the ears; none below, feet sit on the hitbox bottom
CANVAS_SIZE = (32 + MARGIN * 2, 64 + TOP_MARGIN)
_Y = TOP_MARGIN - 8  # the drawing coordinates below assume an 8px top margin
CRAWL_SHOULDER = 14  # px above the floor of the sword arm's shoulder while crouching

ORANGE = (236, 142, 52)
ORANGE_DARK = (196, 102, 34)
STRIPE = (178, 88, 30)
CREAM = (252, 228, 182)
PINK = (240, 150, 150)
EYE = (40, 30, 24)
HAT = (206, 180, 120)
HAT_SHADE = (168, 140, 86)
HAT_BAND = (98, 66, 40)
OUTLINE = (70, 40, 20)


def _bezier(p0, c, p1, t):
    a = (1 - t) ** 2
    b = 2 * (1 - t) * t
    d = t * t
    return (a * p0[0] + b * c[0] + d * p1[0], a * p0[1] + b * c[1] + d * p1[1])


def _mix(a, b, t):
    """From a (t = 0) to b (t = 1), easing in and out. Numbers or points."""
    t = max(0.0, min(1.0, t))
    t = t * t * (3 - 2 * t)
    if isinstance(a, tuple):
        return tuple(p + (q - p) * t for p, q in zip(a, b))
    return a + (b - a) * t


def _swim_pose(stroke: float, time: float):
    """(arm angle, back foot, front foot) while swimming. The angle is the front arm's (0 = forward,
    90 = up); the back arm mirrors it. Feet are relative to the hitbox's left edge and the floor.

    A stroke runs from 0 to 1: the arms sweep from in front down to the sides while tucked legs
    kick straight, then both ease back to treading water. From 1 on it just treads.
    """
    paddle = math.sin(time * 6.0)
    tread = (-20 + paddle * 18, (9 + paddle * 3, -5 - paddle * 3), (23 + paddle * 3, -5 + paddle * 3))
    if stroke >= 1:
        return tread
    kick = stroke / 0.35
    pose = (_mix(30, -80, stroke / 0.45), _mix((5, -11), (13, -2), kick), _mix((27, -11), (20, -2), kick))
    return tuple(_mix(p, t, (stroke - 0.55) / 0.45) for p, t in zip(pose, tread))


def _draw_head(s: pygame.Surface, ox: int, bob: float, time: float, low: bool = False):
    """The head and helmet, moved down by `bob`. `low` squashes the helmet and pins the ears back."""
    head = pygame.Rect(ox + 3, 15 + bob, 27, 22)
    pygame.draw.ellipse(s, ORANGE, head)
    pygame.draw.polygon(s, ORANGE, [(ox + 4, 30 + bob), (ox + 1, 35 + bob), (ox + 9, 34 + bob)])  # cheek fluff
    for i in range(3):
        pygame.draw.line(s, STRIPE, (ox + 6 + i * 3, 22 + bob), (ox + 7 + i * 3, 27 + bob), 2)
    pygame.draw.ellipse(s, OUTLINE, head, 1)

    # face (looking right)
    pygame.draw.ellipse(s, CREAM, (ox + 21, 27 + bob, 11, 8))  # muzzle
    blink = (time % 3.7) < 0.12
    if blink:
        pygame.draw.line(s, EYE, (ox + 19, 25 + bob), (ox + 24, 25 + bob), 2)
    else:
        pygame.draw.ellipse(s, EYE, (ox + 20, 21 + bob, 5, 7))
        s.set_at((ox + 21, 22 + bob), (255, 255, 255))
    pygame.draw.polygon(s, PINK, [(ox + 29, 28 + bob), (ox + 33, 28 + bob), (ox + 31, 31 + bob)])  # nose
    pygame.draw.line(s, OUTLINE, (ox + 31, 31 + bob), (ox + 29, 33 + bob), 1)
    pygame.draw.line(s, (90, 70, 60), (ox + 30, 30 + bob), (ox + 39, 28 + bob), 1)  # whiskers
    pygame.draw.line(s, (90, 70, 60), (ox + 30, 32 + bob), (ox + 39, 33 + bob), 1)

    # ---- explorer's pith helmet, ears poking out of the top
    if low:  # helmet pushed down and ears pinned back, to fit under a 1-tile ceiling
        pygame.draw.ellipse(s, HAT, (ox + 5, 8 + bob, 24, 13))
        pygame.draw.ellipse(s, (226, 204, 150), (ox + 10, 9 + bob, 9, 4))
        pygame.draw.polygon(s, ORANGE_DARK, [(ox + 7, 13 + bob), (ox - 1, 9 + bob), (ox + 11, 9 + bob)])
        pygame.draw.polygon(s, ORANGE, [(ox + 19, 12 + bob), (ox + 12, 8 + bob), (ox + 25, 10 + bob)])
        pygame.draw.polygon(s, PINK, [(ox + 19, 11 + bob), (ox + 15, 9 + bob), (ox + 23, 10 + bob)])
    else:
        pygame.draw.ellipse(s, HAT, (ox + 5, 3 + bob, 24, 18))                    # dome
        pygame.draw.ellipse(s, (226, 204, 150), (ox + 10, 5 + bob, 9, 6))         # highlight
    pygame.draw.rect(s, HAT_BAND, (ox + 5, 13 + bob, 24, 3))                  # band
    pygame.draw.ellipse(s, HAT_SHADE, (ox - 3, 14 + bob, 40, 7))              # brim
    pygame.draw.ellipse(s, OUTLINE, (ox - 3, 14 + bob, 40, 7), 1)
    if not low:
        pygame.draw.polygon(s, ORANGE_DARK, [(ox + 7, 9 + bob), (ox + 8, -1 + bob), (ox + 14, 6 + bob)])
        pygame.draw.polygon(s, ORANGE, [(ox + 20, 6 + bob), (ox + 25, -3 + bob), (ox + 28, 9 + bob)])
        pygame.draw.polygon(s, PINK, [(ox + 22, 6 + bob), (ox + 25, 0 + bob), (ox + 26, 7 + bob)])


def _draw_crawl(s: pygame.Surface, walk_phase: float, walking: bool, time: float, sword_angle: float | None):
    """Crouched on all fours, all within PLAYER_CROUCH_HEIGHT (32px) of the floor."""
    ox, floor = MARGIN, CANVAS_SIZE[1]
    swing = math.sin(walk_phase) if walking else 0.0
    dip = round(abs(swing)) if walking else 0  # the body only sinks from its rest height, never rises

    # Tail, low behind the rump
    sway = math.sin(time * 3.0) * 2
    pts = [_bezier((ox, floor - 13 + dip), (ox - 7, floor - 10), (ox - 5, floor - 23 + sway), i / 9) for i in range(10)]
    for i, p in enumerate(pts):
        pygame.draw.circle(s, ORANGE_DARK if i < 8 else STRIPE, p, 3)

    def leg(hip, foot_x, lift, color):
        foot = (foot_x, floor - 2 - max(0.0, lift) * 3)
        pygame.draw.line(s, color, hip, foot, 6)
        pygame.draw.ellipse(s, color, (foot[0] - 4, foot[1] - 2, 10, 4))
        pygame.draw.ellipse(s, CREAM, (foot[0], foot[1] - 1, 5, 3))

    # Opposite legs move together: far pair, body, then near pair
    leg((ox + 5, floor - 9), ox + 6 - swing * 5, swing, ORANGE_DARK)
    leg((ox + 20, floor - 9), ox + 22 + swing * 5, -swing, ORANGE_DARK)
    body = pygame.Rect(ox - 4, floor - 22 + dip, 29, 17)
    pygame.draw.ellipse(s, ORANGE, body)
    for x in (0, 4, 8):
        pygame.draw.line(s, STRIPE, (ox + x, floor - 20 + dip), (ox + x - 1, floor - 14 + dip), 2)
    pygame.draw.ellipse(s, OUTLINE, body, 1)
    leg((ox + 2, floor - 9), ox + 1 + swing * 5, -swing, ORANGE)

    shoulder = (ox + 18, floor - CRAWL_SHOULDER)
    if sword_angle is None:
        leg((ox + 17, floor - 9), ox + 17 - swing * 5, swing, ORANGE)
    _draw_head(s, ox, floor - 39 + dip, time, low=True)
    if sword_angle is not None:  # over the head, so the paw is seen holding the sword
        reach = pygame.Vector2(10, 0).rotate(-sword_angle)
        hand = (shoulder[0] + reach.x, shoulder[1] + reach.y)
        pygame.draw.line(s, OUTLINE, shoulder, hand, 7)
        pygame.draw.circle(s, OUTLINE, hand, 4)
        pygame.draw.line(s, ORANGE, shoulder, hand, 5)
        pygame.draw.circle(s, CREAM, hand, 3)


def draw_cat(walk_phase: float, walking: bool, airborne: bool, rising: bool,
             time: float, sword_angle: float | None = None, crouching: bool = False,
             swim: float | None = None) -> pygame.Surface:
    """Return the cat drawn facing right for the given animation state.

    `sword_angle` is the swing angle in degrees (0 = forward, 90 = up) while striking.
    `swim` is None out of the water, else how far through a swim stroke it is (see _swim_pose).
    """
    s = pygame.Surface(CANVAS_SIZE, pygame.SRCALPHA)
    if crouching:
        _draw_crawl(s, walk_phase, walking, time, sword_angle)
        return s
    ox = MARGIN  # hitbox left edge on the canvas
    swing = math.sin(walk_phase) if walking else 0.0
    if walking:
        bob = -round(abs(math.sin(walk_phase)) * 2)      # body rises on each stride
    else:
        bob = -round((math.sin(time * 2.2) + 1) * 0.5)   # idle breathing
    bob += _Y
    floor = CANVAS_SIZE[1]
    if swim is not None:
        swim_angle, swim_back, swim_front = _swim_pose(swim, time)

    # ---- tail (behind everything), swishing
    sway = math.sin(time * 3.0) * 4 + swing * 3
    base = (ox + 7, 50 + bob)
    tip = (ox - 4 + sway, 26 + bob + (18 if swim is not None else 6 if airborne else 0))  # trails in water
    ctrl = (ox - 8, 54 + bob)
    pts = [_bezier(base, ctrl, tip, i / 9) for i in range(10)]
    for i, p in enumerate(pts):
        pygame.draw.circle(s, ORANGE_DARK if i < 8 else STRIPE, p, 4 - i * 0.12)
    for i in (3, 6):
        pygame.draw.circle(s, STRIPE, pts[i], 2)

    # ---- legs: back leg first (darker), front leg after the body
    hip_y = 54 + bob
    if swim is not None:
        back_foot = (ox + swim_back[0], floor + swim_back[1])
        front_foot = (ox + swim_front[0], floor + swim_front[1])
    elif airborne:
        back_foot = (ox + 9, floor - 7 if rising else floor - 3)
        front_foot = (ox + 22, floor - 9 if rising else floor - 4)
    else:
        back_foot = (ox + 13 - swing * 6, floor - 2 - max(0.0, swing) * 4)
        front_foot = (ox + 19 + swing * 6, floor - 2 - max(0.0, -swing) * 4)

    def leg(hip_x, foot, color):
        pygame.draw.line(s, color, (hip_x, hip_y), foot, 7)
        pygame.draw.ellipse(s, color, (foot[0] - 4, foot[1] - 2, 10, 5))
        pygame.draw.ellipse(s, CREAM, (foot[0] - 1, foot[1] - 1, 6, 3))

    leg(ox + 13, back_foot, ORANGE_DARK)

    # ---- back arm (behind body)
    shoulder = (ox + 16, 40 + bob)
    if swim is not None:
        reach = pygame.Vector2(-14, 0).rotate(swim_angle)
        back_hand = (shoulder[0] + reach.x, shoulder[1] + reach.y)
    elif airborne:
        back_hand = (ox + 8, 32 + bob)
    else:
        back_hand = (ox + 16 + swing * 5, 52 + bob)
    pygame.draw.line(s, ORANGE_DARK, shoulder, back_hand, 5)
    pygame.draw.circle(s, ORANGE_DARK, back_hand, 3)

    # ---- body
    body = pygame.Rect(ox + 5, 34 + bob, 22, 26)
    pygame.draw.ellipse(s, ORANGE, body)
    pygame.draw.ellipse(s, CREAM, (ox + 14, 39 + bob, 12, 19))
    for y in (40, 46, 52):
        pygame.draw.line(s, STRIPE, (ox + 6, y + bob), (ox + 11, y + 1 + bob), 2)
    pygame.draw.ellipse(s, OUTLINE, body, 1)

    leg(ox + 19, front_foot, ORANGE)

    # ---- front arm: swings while walking, up while jumping, follows the sword when striking
    front_shoulder = (ox + 18, 41 + bob)
    if sword_angle is not None:
        reach = pygame.Vector2(1, 0).rotate(-sword_angle) * 10
        hand = (front_shoulder[0] + reach.x, front_shoulder[1] + reach.y)
    elif swim is not None:
        reach = pygame.Vector2(14, 0).rotate(-swim_angle)
        hand = (front_shoulder[0] + reach.x, front_shoulder[1] + reach.y)
    elif airborne:
        hand = (ox + 26, 34 + bob)
    else:
        hand = (ox + 18 - swing * 5, 52 + bob)
    pygame.draw.line(s, OUTLINE, front_shoulder, hand, 7)
    pygame.draw.circle(s, OUTLINE, hand, 4)
    pygame.draw.line(s, ORANGE, front_shoulder, hand, 5)
    pygame.draw.circle(s, CREAM, hand, 3)

    _draw_head(s, ox, bob, time)
    return s
