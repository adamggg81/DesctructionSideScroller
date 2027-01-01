"""Tile ids and types, plus the purely cosmetic ore and foliage ids that decorate them."""

from dataclasses import dataclass

EMPTY, DIRT, STONE, METAL = 0, 1, 2, 3

# A resting TNT block occupies its cell so it's solid, but it's not in TILE_TYPES: the game's
# Tnt objects draw it and handle hits on it (see tnt.py). The level draws its cell as open cave.
TNT = 4

# A boulder that has stopped rolling: solid like resting TNT, and likewise not in TILE_TYPES, which
# also means nothing can break it (see boulder.py)
BOULDER = 5

# A miner's dynamite once it has landed: TNT, except that liquid flows through its cell.
DYNAMITE = 6

# A breakable tile like dirt and stone, in TILE_TYPES, but it burns (see fire.py)
WOOD = 7

# Ore deposits embedded in a destructible tile (Level.ore)
NO_ORE, COPPER, GOLD, CRYSTAL = 0, 1, 2, 3

# Foliage flags on a solid tile (Level.flora): the low bits say what grows on its top face,
# FLORA_VINE means a vine hangs from its underside into the cell below
FLORA_TOP_MASK = 3
GRASS, MOSS = 1, 2
FLORA_VINE = 4
# Ivy creeping along an open side or the underside. Strands join up with the same face next door.
FLORA_IVY_W, FLORA_IVY_E, FLORA_IVY_S = 8, 16, 32


@dataclass(frozen=True)
class TileType:
    name: str
    destructible: bool
    color: tuple  # representative color, used for debris
    flammable: bool = False


TILE_TYPES = {
    DIRT: TileType("dirt", True, (134, 92, 58)),
    STONE: TileType("stone", True, (118, 118, 126)),
    WOOD: TileType("wood", True, (143, 114, 81), flammable=True),
    METAL: TileType("metal", False, (150, 168, 190)),
}
