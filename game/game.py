"""Top-level game: window, main loop, input and world objects."""

import pygame

from .camera import Camera
from .effects import Effects
from .level import EMPTY, TILE_TYPES, Level
from .player import DIRECTIONS, Player
from .settings import (
    FPS, MAX_DT, SCREEN_HEIGHT, SCREEN_WIDTH, STRIKE_COOLDOWN, TEXT_COLOR,
    TILE, TITLE,
)

JUMP_KEYS = (pygame.K_SPACE, pygame.K_w)


class Game:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption(TITLE)
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SCALED | pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.Font(None, 24)
        self.show_grid = False
        self.running = True
        self.new_level()

    def new_level(self, seed: int | None = None):
        self.level = Level(seed)
        self.player = Player(self.level.spawn)
        self.camera = Camera(self.level.pixel_width, self.level.pixel_height)
        self.camera.snap_to(self.player.rect)
        self.effects = Effects()
        self.strike_cooldown = 0.0
        self.tiles_destroyed = 0

    # ------------------------------------------------------------------- loop
    def run(self):
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000, MAX_DT)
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
                elif event.key == pygame.K_g:
                    self.show_grid = not self.show_grid
                elif event.key in JUMP_KEYS:
                    self.player.press_jump()
            elif event.type == pygame.KEYUP and event.key in JUMP_KEYS:
                self.player.release_jump()

    def update(self, dt: float):
        keys = pygame.key.get_pressed()
        move = (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT])
        self.player.update(dt, move, self.level)

        self.strike_cooldown -= dt
        wants_strike = keys[pygame.K_j] or pygame.mouse.get_pressed()[0]
        if wants_strike and self.strike_cooldown <= 0:
            if keys[pygame.K_w] or keys[pygame.K_UP]:
                direction = "up"
            elif keys[pygame.K_s] or keys[pygame.K_DOWN]:
                direction = "down"
            else:
                direction = "right" if self.player.facing > 0 else "left"
            self.strike(direction)
            self.strike_cooldown = STRIKE_COOLDOWN

        self.effects.update(dt, self.level)
        self.camera.update(dt, self.player.rect)

    def strike(self, direction: str):
        """Hit the first solid cell in the strike direction. Destroys exactly one tile."""
        player = self.player
        player.start_strike(direction)
        d = DIRECTIONS[direction]
        edge = pygame.Vector2(player.rect.center) + pygame.Vector2(d.x * player.rect.width / 2,
                                                                   d.y * player.rect.height / 2)
        targets = player.strike_targets(direction)
        hit_row = targets[0][1]

        for col, row in targets:
            tile = self.level.get(col, row)
            if tile == EMPTY:
                continue
            hit_row = row
            center = pygame.Vector2(self.level.cell_rect(col, row).center)
            tile_type = TILE_TYPES[tile]
            if tile_type.destructible:
                self.level.set(col, row, EMPTY)
                self.effects.debris(center, tile_type.color)
                self.camera.add_shake(2.5)
                self.tiles_destroyed += 1
            else:
                self.effects.sparks(center - d * (TILE / 2), d)
                self.camera.add_shake(1)
            break

        if direction in ("left", "right"):
            edge.y = hit_row * TILE + TILE / 2
        self.effects.slash(edge, direction)

    # ---------------------------------------------------------------- drawing
    def draw(self):
        offset = self.camera.offset
        self.screen.fill((0, 0, 0))
        self.level.draw(self.screen, offset, self.show_grid)
        self.player.draw(self.screen, offset)
        self.effects.draw(self.screen, offset)
        self._draw_hud()

    def _draw_hud(self):
        col, row = self.player.rect.x // TILE, self.player.rect.y // TILE
        lines = [
            f"Tiles destroyed: {self.tiles_destroyed}",
            f"Tile pos: {col}, {row}   Seed: {self.level.seed}",
        ]
        for i, text in enumerate(lines):
            self._text(text, (10, 8 + i * 20))
        self._text("A/D move   W/SPACE jump   J or click: strike (hold W/S for up/down)   G grid   R new level",
                   (10, SCREEN_HEIGHT - 24), alpha=170)
        fps = f"{self.clock.get_fps():.0f} FPS"
        self._text(fps, (SCREEN_WIDTH - 10 - self.font.size(fps)[0], 8))

    def _text(self, text, pos, alpha=255):
        shadow = self.font.render(text, True, (0, 0, 0))
        label = self.font.render(text, True, TEXT_COLOR)
        shadow.set_alpha(alpha)
        label.set_alpha(alpha)
        self.screen.blit(shadow, (pos[0] + 1, pos[1] + 1))
        self.screen.blit(label, pos)
