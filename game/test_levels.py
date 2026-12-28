"""Hand-made test levels for playtesting specific situations.

In game: number keys 1-9 load a test level, 0 goes back to random levels, and R restarts
the current one. From the command line: `python main.py --test 2` or `--test wall_detour`.

Each map is drawn one character per tile. Rows may differ in length (short rows are filled
with dirt), and maps smaller than a screen are padded with dirt. A metal border is added
around every map, so it doesn't need its own.

    .  open cave          #  dirt         S  stone        M  metal (unbreakable)
    T  TNT block          ^  floor spike  v  ceiling spike (needs solid above)
    P  player: the cell the feet are in (the head is the open cell above it)
    E  exit door: its bottom-left cell (the door is 2 wide, 3 tall, all open)
    Z  zombie, K  skeleton, F  frog: the cell the feet are in, like P
    B  bat: the cell it hangs in, right under a solid tile
    D  mole (digger): the cell it starts in, usually sealed inside rock
    ~  water, L  lava: an open cell filled with it (it runs off if nothing holds it in)

To add a level, put a TestLevel at the front of LEVELS: it gets number key 1 and the others
move up one (past the 9th, load them by name with --test).
"""

from dataclasses import dataclass

from .settings import SCREEN_TILES_H, SCREEN_TILES_W
from .tiles import DIRT, EMPTY, METAL, STONE, TNT

TERRAIN = {".": EMPTY, "#": DIRT, "S": STONE, "M": METAL, "T": TNT, "~": EMPTY, "L": EMPTY}
MARKERS = "PEZKFBDv^"  # all sit in open cells


@dataclass
class TestLevel:
    name: str
    description: str
    rows: list[str]


@dataclass
class Layout:
    """A map parsed into what Level.from_layout needs. Cells are (col, row)."""
    name: str
    description: str
    grid: list[list[int]]
    spawn: tuple[int, int]
    exit_cell: tuple[int, int]
    spike_pits: list[tuple[int, int]]
    ceiling_spikes: list[tuple[int, int]]
    tnt_cells: list[tuple[int, int]]
    enemies: list[tuple[str, tuple[int, int]]]  # (marker letter, cell)
    water_tiles: list[tuple[int, int]]
    lava_tiles: list[tuple[int, int]]


LEVELS = [  # newest first, so the latest ones are on the number keys
    TestLevel("buried_lava", "Lava sealed in the rock: over the ceiling (strike up from a ladder to let it out), under "
                             "the floor between two moles, and beside TNT.", [
        "############################################",
        "########LLLLL###############################",
        "########LLLLL###############################",
        "############################################",
        "############################################",
        "............................................",
        "............................................",
        "............................................",
        ".P......................................E...",
        "###########################~~~##############",
        "###########################~~~##############",
        "###############LLLLLL######~~~#D############",
        "#####D#########LLLLLL#############T#LLL#####",
        "################LLLL########D#######LLL#####",
        "############################################",
        "############################################",
        "############################################",
        "############################################",
    ]),
    TestLevel("lava", "Strike the wall right of the start to drain a lava pool. Then: water to drop into lava, lava "
                      "to drop into water, the two side by side, and enemies beyond a lava pool.", [
        ".......................#~~~~~#......#LLLLL#..............................B..............",
        ".......................#~~~~~#......#LLLLL#.............................................",
        ".........T.............#~~~~~#......#LLLLL#.............................................",
        "......####LLLLLL#......#######......#######.............................................",
        ".........#LLLLLL#................................#~~~~#LLLL#............................",
        ".........#LLLLLL#................................#~~~~#LLLL#............................",
        ".........#LLLLLL#................................#~~~~#LLLL#............................",
        ".........#LLLLLL#................................#~~~~#LLLL#............................",
        ".P.......#LLLLLL#................................#~~~~#LLLL#..............Z..F...K...E..",
        "##########################LLLL#########~~~~#######################LLLL##################",
        "##########################LLLL#########~~~~#######################LLLL##################",
        "##########################LLLL#########~~~~#######################LLLL##################",
        "########################################################################################",
        "########################################################################################",
    ]),
    TestLevel("wall_detour", "Bat behind a wall: it has to fly down and under the wall to reach you.", [
        "........B..##########################",
        "...........##########################",
        "...........##########################",
        "...........###.......................",
        "...........###.......................",
        "...........###.......................",
        ".....................................",
        ".....................................",
        "...............P..................E..",
        "#####################################",
    ]),
TestLevel("crazy_tnt", "Bat behind a wall: it has to fly down and under the wall to reach you.", [
        "...........##########################",
        "...........##########################",
        "...........##########################",
        "...........###.......................",
        "...........###.......................",
        "...........###.......................",
        ".....................................",
        "...T.T.T.T.T.T.......................",
        "..ZT.T.T.T.T.T.P..................E..",
        "#####################################",
    ]),
    TestLevel("snag_tiles", "Single tiles and short pillars hanging at hover height: the bat used to get "
                            "stuck on these.", [
        "..B........................B............",
        "........................................",
        ".......#.........#.........#........#...",
        "...........#.........#.........#........",
        "......#....#....#....#....#....#........",
        "......#.........#.........#.............",
        "........................................",
        "........................................",
        "..........P.......................E.....",
        "########################################",
    ]),
    TestLevel("wake_range", "Bats 6, 9 and 14 tiles from the start (wake range 8), and one up a tall "
                            "shaft, too high to notice you until you climb (BAT_WAKE_MAX_DEPTH 7).", [
        "#############################################..B..##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        "#############################################.....##########",
        ".....B..............B....B..................................",
        "............................................................",
        "............................................................",
        "............................................................",
        "............................................................",
        "............................................................",
        "...........P.............................................E..",
        "############################################################",
    ]),
    TestLevel("strike_reach", "Tall room with bats overhead: practice up-strikes (reach 1.5 tiles). The "
                              "low nook on the right has a 1-tile roof: strikes must not hit through it.", [
        "..B......B......B......B.........######",
        ".................................######",
        ".................................######",
        "........................................",
        "........................................",
        "..................................#######",
        "........................................",
        "........................................",
        "..........P.........................E...",
        "########################################",
    ]),
    TestLevel("winding_tunnel", "A bat in a sealed cave above you, joined to your room only by a winding "
                                "1-tile tunnel: tests path following around tight corners.", [
        "##########.....B....##########",
        "##########..........##########",
        "##########.###################",
        "######.....###################",
        "######.#######################",
        "######......##################",
        "###########.........................",
        "###########.........................",
        "###########...P..................E..",
        "####################################",
    ]),
    TestLevel("mixed", "Bats with a zombie, a skeleton, TNT and spikes, to see how they get along.", [
        "....B.........B.............B.........B...v...",
        "..............................................",
        "..............................................",
        "..............................................",
        "..............................................",
        "..P.........Z.........T.......K...........E...",
        "#########################^^###################",
        "##############################################",
    ]),
    TestLevel("water", "Strike the wall right of the start to drain a pool onto the floor. Further on: a pool "
                       "over your head to break from below, and one with TNT against its wall.", [
        "................................................",
        "................................................",
        "................................................",
        "................................................",
        ".........#~~~~~~#..........#~~~~#...............",
        ".........#~~~~~~#..........#~~~~#...............",
        ".........#~~~~~~#..........######...............",
        ".........#~~~~~~#..........B........#~~~~~#.....",
        ".........M~~~~~~#...................#~~~~~#.....",
        ".P.......#~~~~~~#Z.................T#~~~~~#...E.",
        "################################################",
        "################################################",
        "################################################",
        "################################################",
    ]),
    TestLevel("push", "Pushing TNT: left into another block; right into a 1-wide hole, over a spike pit, out from "
                      "under a stack, against a zombie with a wall behind it, and off a ledge.", [
        "............................................................",
        "............................................................",
        "............................................................",
        "............................................................",
        "............................................................",
        "..............................T.............................",
        "T..T..P...T.........T.........T.......T..Z..#.....T.........",
        "###############.########^^###########################.......",
        "#####################################################.......",
        "#####################################################....E..",
        "############################################################",
    ]),
    TestLevel("mole_dig", "Three moles wandering in the rock under you, past stone (slower to dig), metal, TNT "
                          "and a pool. Dig down to meet them.", [
        "##################################",
        "##################################",
        "##################################",
        "#####D######SSSSS#################",
        "########D###SSSSS#####T###########",
        "##################################",
        "..................................",
        "..................................",
        "..................................",
        ".....D..................E........P",
        "#######~~~~#######################",
        "#######~~~~#######################",
        "##################################",
        "#####D######SSSSS#################",
        "############SSSSS#####T###########",
        "############SSDSS#################",
        "####T#######SSSSS####MM###########",
        "############SSSSS####MM###########",
        "##################################",
        "########T############D############",
        "##################################",
    ]),
    TestLevel("crawl", "Crawling (hold SHIFT): a 1-tile tunnel, TNT under a ceiling spike (stand up on it and it "
                       "hurts), a ledge to crawl off, a flooded passage, and a tunnel with a pit in its floor.", [
        "############################################################",
        "############################################################",
        "##############################################D#############",
        "###########################......##.......##################",
        ".......########.....#######......##.......########..........",
        ".......########.....#######......##.......########..........",
        ".......########.....v######......##.......########..........",
        ".......########..................##.......########..........",
        "..P................#T######......##.................Z....E..",
        "#############################~~~####~~~######.##############",
        "#############################~~~####~~~######.##############",
        "#############################~~~~~~~~~~#####################",
        "############################################################",
        "############################################################",
        "############################################################",
    ]),
    TestLevel("frog", "Frogs: over steps, behind a 4-tile wall (too high for them), beyond a 1-tile tunnel, in a pool "
                      "(it leaps far higher from water), and past a spike pit.", [
        "............................#######.......................................",
        "............................#######.......................................",
        "............................#######.......................................",
        "............................#######.......................................",
        "....................#.......#######.......................................",
        "....................#.......#######.......................................",
        "..........####......#.......#######.......................................",
        "..P.....######...F..#...F.............F.....................F.........E...",
        "###########################################~~~~~######^^^#################",
        "###########################################~~F~~##########################",
        "###########################################~~~~~##########################",
        "##########################################################################",
    ]),
]

def find(key: str) -> int | None:
    """Index of a test level by 1-based number or name, or None."""
    if key.isdigit():
        index = int(key) - 1
        return index if 0 <= index < len(LEVELS) else None
    return next((i for i, level in enumerate(LEVELS) if level.name == key), None)


def parse(index: int) -> Layout:
    level = LEVELS[index]
    width = max(SCREEN_TILES_W - 2, max(len(row) for row in level.rows))
    height = max(SCREEN_TILES_H - 2, len(level.rows))
    top = height - len(level.rows)  # pad with dirt above, so the map sits on the bottom border
    cols, rows = width + 2, height + 2
    grid = [[METAL] * cols for _ in range(rows)]
    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            grid[r][c] = DIRT

    found = {"spawn": None, "exit": None}
    spike_pits, ceiling_spikes, tnt_cells, enemies, water_tiles, lava_tiles = [], [], [], [], [], []
    for map_row, line in enumerate(level.rows):
        for map_col, ch in enumerate(line):
            col, row = map_col + 1, map_row + top + 1
            if ch in TERRAIN:
                grid[row][col] = TERRAIN[ch]
                if ch == "T":
                    tnt_cells.append((col, row))
                elif ch == "~":
                    water_tiles.append((col, row))
                elif ch == "L":
                    lava_tiles.append((col, row))
                continue
            if ch not in MARKERS:
                raise ValueError(f"test level {level.name!r}: unknown character {ch!r} at {map_col},{map_row}")
            grid[row][col] = EMPTY
            if ch == "P":
                found["spawn"] = (col, row)
            elif ch == "E":
                found["exit"] = (col, row - 2)  # top-left of the 2x3 door
            elif ch == "^":
                spike_pits.append((col, row))
            elif ch == "v":
                ceiling_spikes.append((col, row))
            else:
                enemies.append((ch, (col, row)))
    if not found["spawn"] or not found["exit"]:
        raise ValueError(f"test level {level.name!r} needs a P and an E")
    return Layout(level.name, level.description, grid, found["spawn"], found["exit"],
                  spike_pits, ceiling_spikes, tnt_cells, enemies, water_tiles, lava_tiles)
