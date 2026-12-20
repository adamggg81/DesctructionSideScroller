# Destruction Side-Scroller

A 2D side-scroller built with pygame-ce, where the whole environment sits on a grid and can be destroyed.

## Setup

```
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

pygame-ce is used because the original `pygame` package has no build for Python 3.14. The code still uses `import pygame`.

## Run

```
.venv\Scripts\python main.py
```

## Controls

- **A / D** or arrow keys: move
- **W / Space**: jump (hold for a higher jump, up to 2 tiles)
- **J** or **left mouse**: strike sideways in the direction you face; hold **W** to strike up or **S** to strike down
- **G**: toggle the grid overlay
- **R**: generate a new level
- **Esc**: quit

## Grid rules

- Tiles are 32px. One screen is 30x17 tiles, and the level is 8x4 screens.
- The player is 1 tile wide and 2 tiles tall, and a jump reaches 2 tiles.
- Each strike destroys exactly one tile. Metal tiles (steel plates with rivets) can't be destroyed.
- All tuning values are in `game/settings.py`.
