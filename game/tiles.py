"""Tile ids and types, plus the purely cosmetic ore and foliage ids that decorate them."""

from dataclasses import dataclass

EMPTY, DIRT, STONE, METAL = 0, 1, 2, 3

# Ore deposits embedded in a destructible tile (Level.ore)
NO_ORE, COPPER, GOLD, CRYSTAL = 0, 1, 2, 3

# Foliage flags on a solid tile (Level.flora): the low bits say what grows on its top face,
# FLORA_VINE means a vine hangs from its underside into the cell below
FLORA_TOP_MASK = 3
GRASS, MOSS = 1, 2
FLORA_VINE = 4


@dataclass(frozen=True)
class TileType:
    name: str
    destructible: bool
    color: tuple  # representative color, used for debris


TILE_TYPES = {
    DIRT: TileType("dirt", True, (134, 92, 58)),
    STONE: TileType("stone", True, (118, 118, 126)),
    METAL: TileType("metal", False, (150, 168, 190)),
}
