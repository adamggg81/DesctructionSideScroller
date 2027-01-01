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

To start in a particular random level, pass the seed shown on the HUD: `.venv\Scripts\python main.py --seed 508171`. The enemies and lava only match at the same difficulty (see Difficulty below). **R** still generates a new random level.

## Controls

- **A / D** or arrow keys: move
- **Space**: jump (hold for a higher jump, up to 2 tiles). In deep water, tap to swim up
- **Shift**: crouch (only on the ground). Moving while crouched crawls at about a third of running speed (`CROUCH_SPEED`), slower than any enemy chases. Crouching halves your height from 64px to 32px (`PLAYER_CROUCH_HEIGHT`), low enough to duck under skeleton arrows and fit through 1-tile tunnels, including the ones moles dig. If there's no room to stand up when you let go, you stay crouched until there is, and can't jump or climb a ladder. You can't push TNT while crouched. Standing up into a ceiling spike hurts
- **J** or **left mouse**: swing the sword top-to-bottom in the direction you face. It reaches both tiles beside you but breaks only one per swing: the upper one first, then the lower. Crouching flips that to lower first, and under a low ceiling only the lower one. Hold **W** to strike up or **S** to strike down. Enemies are hit up to 1.5 tiles away (`STRIKE_REACH` sideways, `STRIKE_VERTICAL_REACH` up and down), but never through a solid tile (a sideways strike hits a low wall rather than the enemy standing behind it, though an enemy on top of the wall can be hit), and tiles only break when right next to you
- **Right mouse**: place a ladder (see below)
- **W / Up** while standing in the arched stone exit door: win the level
- **G**: toggle the grid overlay (also shows water currents)
- **M**: mute / unmute the music
- **R**: generate a new level (in a test level: restart it)
- **1-9**: load a test level; **0**: back to random levels (see Test levels below)
- **PageUp / PageDown**: raise / lower the difficulty and start a new level with it, for debugging (see Difficulty below)
- **B**: drop a boulder in front of you, for debugging (see Boulders below)
- **F**: set fire to the wood right next to you, for debugging (see Wood and fire below). It aims like the sword: ahead, or up or down with **W** or **S** held
- **Esc**: quit

### Gamepad

A game controller works alongside the keyboard, and can be plugged in at any time. Button names are for a SNES-style pad, with the Xbox button in the same position in brackets:

- **D-pad** or left stick: move, climb, and aim strikes up or down. **Up** in the exit door wins the level
- **B** (A): jump / swim
- **Y** (X): swing the sword
- **X** (Y): place a ladder
- **L** or **R**: crouch
- **Start**: new level (or restart the test level) after winning or dying. Hold **Select** and press **Start** to do it any time

Change the buttons with `GAMEPAD_BUTTONS` in `game/settings.py`. Muting, the grid, picking test levels and quitting are keyboard only.

## Test levels

Small hand-made levels for playtesting specific situations, defined as ASCII maps in `game/test_levels.py`. Load one with the number keys in game (**0** goes back to random levels, **R** restarts the current one), or start in one with `.venv\Scripts\python main.py --test 2` (or `--test snag_tiles`; `--help` lists them). The newest is first. The number keys only go up to 9, so load the later ones by name.

1. `chasm`: wooden bridges, 2 tiles thick, over chasms, with a post at each end: a zombie over spikes, a miner over water, and a zombie and TNT over lava.
2. `fire_water`: a pool over a stack of wood, a pool with a wooden wall, and a bridge over a pool with a wooden floor, to burn with **F**.
3. `fire`: a wall to strike so lava pours onto wood, a zombie on a wooden floor, and TNT with wood just outside its blast.
4. `wood`: wood beside dirt, stone and metal: a hut, a bridge over water, a beam, a wall with TNT against it, a mole that can dig through it, and a big block to burn with **F**.
5. `miner`: miners behind a 1-tile obstacle, down a pit, on a shelf overhead, under a ceiling too low for pickaxes, by TNT and a wall, and with a zombie and a skeleton.
6. `cannon`: a cannon on a perch over open floor, one on the floor among steps with a zombie beside it, one with a skeleton shooting it in the back, and one under a low ceiling.
7. `boulder`: a boulder at rest to push into a hole, and one rolling at you through two zombies and into a 1-wide hole. Farther on are steps, spikes, TNT, a pool and a metal hole to try more on: **B** drops one.
8. `lava_tnt`: TNT to push into a deep lava pool, a 1-deep one and a 1-wide hole, a puddle too shallow to light it, and lava overhead to strike loose beside it.
9. `buried_lava`: lava sealed in the rock, over the ceiling, under the floor between two moles, and beside TNT.
10. `lava`: a lava pool to drain, water to drop into lava, lava to drop into water, the two side by side, and enemies beyond a lava pool.
11. `wall_detour`: a bat behind a wall has to fly down and under it to reach you.
12. `crazy_tnt`: rows of TNT right next to you.
13. `snag_tiles`: single tiles and short pillars at the bat's hover height (the bat used to get stuck on these).
14. `wake_range`: bats 6, 9 and 14 tiles away, and one up a shaft too high above you to wake until you climb.
15. `strike_reach`: bats overhead in a tall room for practicing up-strikes, and a nook with a 1-tile roof that strikes must not reach through.
16. `winding_tunnel`: a bat in a sealed cave above you, joined to your room only by a winding 1-tile tunnel.
17. `mixed`: bats with a zombie, a skeleton, TNT and spikes.
18. `water`: a pool to drain through its wall, one overhead to break from below, and one with TNT against its wall.
19. `push`: TNT to push into another block, a hole, over spikes, out from under a stack, against a zombie and off a ledge.
20. `mole_dig`: moles tunneling through the rock under you, around metal and TNT and through stone.
21. `crawl`: a 1-tile tunnel, TNT under a ceiling spike, a ledge to crawl off, a flooded passage, and a tunnel with a pit in its floor.
22. `frog`: frogs over steps, behind a 4-tile wall, beyond a 1-tile tunnel, in a pool and past a spike pit.

The map legend is at the top of `game/test_levels.py`: one character per tile (`.` open, `#` dirt, `S` stone, `W` wood, `M` metal, `T` TNT, `>`/`<` boulder rolling right/left, `O` boulder at rest, `^`/`v` floor/ceiling spikes, `P` player, `E` exit door, `Z` zombie, `K` skeleton, `F` frog, `B` bat, `D` mole, `N` miner, `C` cannon (its bottom-left tile), `~` water, `L` lava). Maps get a metal border and are padded to at least a screen. Test levels place only what their map shows: no random enemies, ceiling spikes or TNT. To add one, put it at the front of `LEVELS`: it gets number key 1 and the others move up one.

## Winning

Each level has an arched stone exit door, 2 tiles wide and 3 tall, standing on the floor of one of the cave rooms farthest from the start (a random pick from the farthest quarter). Stand in it and press **W** or **Up** to complete the level, then **R** for a new one. The two tiles under the door are always metal, so its floor can't be broken.

For debugging, the HUD shows the door's tile position (its top-left cell) and how far it is from you: tiles right/left, and tiles up/down from your feet to the door's floor.

## Inventory: ladders

- You start each level with 5 ladders; the HUD shows how many are left.
- **Right-click** places one in your column. Its base is the cell your head is in and it reaches up 8 tiles, or stops below the first terrain tile it meets. You can't place a second ladder over one that's already there.
- Hold **W / Up** while in the ladder's column to grab it and climb up, **S / Down** to climb down (S only grabs in mid-air). Holding the key is enough: you can walk or jump into a ladder's column with W already held and you'll catch it. Your feet can climb as high as the ladder's top, so you can step off onto a ledge with **A / D**.
- **Space** jumps off; for 0.3s afterwards a held W/S won't grab a ladder (`LADDER_REGRAB_DELAY`), so the jump isn't cancelled. Getting hit knocks you off.
- Ladders aren't solid, enemies ignore them, and nothing breaks them. Tuning: `LADDER_START_COUNT`, `LADDER_HEIGHT`, `CLIMB_SPEED` in `game/settings.py`.

## Cut meter

- The bar under your hearts starts each level full. Each tile you cut with the sword uses 1% (`CUT_METER_COST`), and each enemy death refills 5% at difficulty 1, falling evenly to 3% at difficulty 5 and up (`CUT_METER_KILL_GAIN`), up to full. Any death counts, whatever caused it and wherever it happens.
- At 0% the sword can't cut tiles: it sparks off them and the bar's rim flashes red. It still hits enemies and lights TNT.
- Tiles broken by TNT, exploding bodies, boulders, arrows or enemies don't use the meter.
- You can get stuck with it empty and no enemy in reach. **R** starts over.
- Tuning: the `CUT_METER_*` values in `game/settings.py`.

## Health and enemies

- You have 5 hearts. Touching an enemy costs 1 heart, knocks you back, and makes you invulnerable for 1.5 seconds (`INVULNERABLE_TIME`).
- **Zombie** (1 HP): slower than you. It chases you while it's within 15 tiles sideways and 8.5 tiles up or down (`ENEMY_NOTICE_RANGE_W`, `ENEMY_NOTICE_RANGE_H`) and keeps chasing for 1.5s after that, walking straight off ledges to get to you. When it isn't chasing it shuffles around, turning back at walls and ledges. Defeat it by landing on its head (you bounce off) or with a sword strike. A defeated zombie crumples to the floor, flashes 3 times (every 0.5s), then explodes. The blast covers the 5x5 cells around where its body lies (`CORPSE_BLAST_RADIUS` in `game/settings.py`: 1 is 3x3, 2 is 5x5, and so on): it breaks every destructible tile there (including the floor under it), and costs 1 heart to you or any enemy caught in it. Enemies killed by a blast leave their own exploding bodies, so blasts can chain.
- **Skeleton** (1 HP): an archer that keeps its distance. While it's within the same range as a zombie notices you from, it always faces you, and if you're within 10 tiles (`SKELETON_KEEP_DISTANCE`) it backs away, slower than you can run. If you're more than 11.5 tiles away (`SKELETON_FOLLOW_DISTANCE`), it walks toward you instead so it doesn't lose sight of you. In between, it stands its ground. While following it never jumps: it stops at ledges, walls and other enemies. It won't walk off a ledge, but if you get within 4 tiles of it (horizontally) while it's backed up to one, it jumps backwards off the edge to escape (`SKELETON_LEDGE_PANIC_DISTANCE`). If it backs into a wall or another enemy, it jumps backwards (3 tiles high) to try to clear it, which can carry it off a ledge by accident. It jumps at most once every 2s (`SKELETON_JUMP_COOLDOWN`). If terrain stops a jump, it remembers that spot and won't jump there again while the tiles that blocked it are still standing; break one and it will try again. A jump blocked by an enemy isn't remembered, since enemies move. So you can still corner it against a tall wall. When you're level with its bow, or within 2 tiles above or below that (`SKELETON_AIM_BUFFER`), it stops, draws for 0.5s (`SKELETON_DRAW_TIME`, your warning), and fires. After each shot it waits 2s (`SKELETON_SHOOT_COOLDOWN`) before drawing again. It aims at your standing height, so crouching ducks the arrow. Defeat it with a stomp or a strike; it bursts into bone fragments instead of leaving an exploding body.
- **Frog** (1 HP): one tile big, in a tiny helmet with a spike on top. Don't stomp on it: the spike costs you 1 heart and the frog is unharmed. It notices and chases you just like a zombie, ledges or not, but only moves by hopping: 3 tiles high (`FROG_HOP_HEIGHT`), so it climbs ledges you can't jump to, and nearly 5 tiles along. It can't steer in the air, and sits for 0.75s between hops (`FROG_REST_TIME`), so walk under it or stand still and let it sail over, then hit it where it lands. Taking off in water, it leaps 6 tiles or more (`FROG_WATER_HOP_HEIGHT`). Where the ceiling is too low to hop, it slowly scoots along instead (`FROG_SCOOT_SPEED`). On every hop its spike destroys the first tile it bumps overhead. Tiles beside or under it are safe, so a wall too high to hop still stops it. Metal and TNT withstand it. These tiles don't count toward "Tiles destroyed". When it isn't chasing it makes small hops, staying off ledges but happily dropping into water. Skeleton arrows pass over it unless it's in mid-hop. Defeat it with a sword strike (arrows, spikes and blasts work too); it bursts instead of leaving an exploding body.
- **Bat** (1 HP): hangs upside down from a cave ceiling, asleep. It wakes with a squeak when you pass underneath it, within 8 tiles sideways (`BAT_WAKE_RANGE`) and no more than 7 tiles below (`BAT_WAKE_MAX_DEPTH`, so it doesn't wake through several floors of rock), or when the tile it hangs from is destroyed. Once awake it flies (no gravity) and chases you forever, a little slower than you run (`BAT_SPEED`). It heads for a spot 3 tiles above your head (`BAT_HOVER_HEIGHT`, lower if a ceiling is in the way), and once it's within 1.5 tiles of you sideways (`BAT_DIVE_RANGE`) it swoops straight down at you. After touching you it flutters back up for 0.6s (`BAT_RETREAT_TIME`) before coming round again. It does the same when it's about to touch water, so it keeps dipping toward you while you're in a pool without following you in. If water catches it anyway, it wakes up and gets out first, by the nearest way if there's rock overhead. Waterfalls don't bother it. When rock blocks its line to you, it flies a path through open tiles, searched up to 30 tiles out (`BAT_PATH_RANGE`). Defeat it with a stomp, a strike or a skeleton's arrow; it bursts instead of leaving an exploding body.
- **Mole** (1 HP): lives inside solid rock and digs 1-tile tunnels through it, wandering without breaking into caves. Once it has gone 3s without digging anything (`MOLE_BORED_TIME`), it sets off for the nearest fresh rock, breaking out and crossing open caves if that's the quickest way, and climbing the walls and ceilings of hollows that moles have dug. If you step into a tile that any mole dug while you're within 8 tiles of it, even through rock (`MOLE_CHASE_RANGE`), its eyes turn red and it chases you by the quickest way, digging or using open tunnels and cave floors. It keeps chasing after you leave the tunnels, until you're more than 14 tiles away (`MOLE_GIVE_UP_RANGE`). Set `MOLE_CHASE_IN_TUNNELS` to `False` to have it chase you anywhere within range. It can't climb in the open while chasing. After touching you it stops for 0.8s (`MOLE_REST_TIME`). If it digs the floor out from under you, landing on it hurts you: it can't be stomped for 0.5s after that (`MOLE_EMERGE_TIME`). More than 20 tiles from you it sleeps (`MOLE_ACTIVE_RANGE`). Dirt takes 0.35s a tile and stone 0.9s (`MOLE_DIG_TIME_DIRT`, `MOLE_DIG_TIME_STONE`); it can't dig metal or TNT. It moves a whole tile at a time and clings to its tunnels, so gravity and currents don't move it, but it falls if the rock around it is destroyed, or if it crosses a hole that no mole dug. So you can dig up into its tunnel to drop it out, though it will hurt you if it lands on you. Its hitbox is a 26px square (`MOLE_HITBOX`). Defeat it with a stomp, a strike or an arrow. Tiles it digs don't count toward "Tiles destroyed".
- **Cannon** (2 HP, `CANNON_HEALTH`): 2x2 tiles, and it never moves. While you're within 15 tiles in a straight line (`CANNON_RANGE`), walls or not, it fires a boulder toward your side every 4s (`CANNON_FIRE_INTERVAL`). Each shot is at a random angle of 0, 30 or 60 degrees above horizontal (`CANNON_ANGLES`). After its first 10 shots (`CANNON_VARIED_SHOTS`) it only uses the lowest and highest. Boulders always leave at 400 px/s sideways (`CANNON_BOULDER_SPEED_X`), and the angle only sets how fast they go up, so steeper shots fly higher and farther. If the first tile a shot touches is a ceiling tile, it breaks it (metal survives). The barrel swings to the next angle right after a shot, and the fuse burns for 0.7s before one (`CANNON_FUSE_TIME`), so you can see it coming. Boulders bounce off it and arrows glance off it, explosive ones included. Your sword, a stomp, TNT, exploding bodies, spikes and lava all hurt it, and its barrel cracks once it's hit. After a sword hit or stomp, neither can hurt it again for 0.3s (`ENEMY_INVULNERABLE_TIME`, which is `STRIKE_COOLDOWN` plus 0.1s), so you can't slice and stomp it in one fall, but a stomp still bounces you. Everything else can hurt it during that time. Each cannon can have 3 boulders at a time (`CANNON_MAX_BOULDERS`): firing another crumbles its oldest. In random levels it stands on a stone perch 1-2 tiles high (`CANNON_PERCH_HEIGHT`), so flat shots clear the small steps in cave floors. The perch can be dug or blown away, and then the cannon drops. It doesn't leave an exploding body.
- **Miner** (1 HP): an old man with a helmet and a gray beard. He notices and chases you just like a zombie, but at a ledge he only walks off if you're below him (`MINER_BELOW_MARGIN`). If you're level or above, he takes a blind running jump, which clears a gap of about 3 tiles (`MINER_JUMP_HEIGHT`, `MINER_JUMP_SPEED_X`). If he runs into terrain 1 or 2 tiles high while chasing you (`MINER_CLIMB_HEIGHT`), he jumps over it, as long as there's room above. Anything higher stops him. He jumps over other enemies between you and him too, at most once every 2s (`MINER_LEAP_COOLDOWN`). While you're within 7 tiles sideways (`MINER_THROW_RANGE`) he stops, holds a pickaxe overhead for 0.4s (`MINER_WINDUP_TIME`, your warning) and lobs it, then waits 1.5s (`MINER_THROW_COOLDOWN`). It flies low enough to clear a tunnel 4 tiles high, lands about 4.5 tiles away, and hits you if you're standing about 2 to 5.5 tiles from him. Closer in, it sails over your head, so rush him. Tune the arc with `MINER_THROW_HEIGHT` and `MINER_THROW_SPEED_X`. With less than 2 open tiles above his head (`MINER_THROW_HEADROOM`) every throw is dynamite, which bumps the ceiling and drops just ahead of him. Defeat him with a stomp, a strike or an arrow; he leaves an exploding body like a zombie's.
- **Pickaxes** cost you or an enemy 1 heart (`PICKAXE_DAMAGE`), light TNT, and vanish at the first thing they hit without breaking tiles. They pass through miners and glance off cannons.
- **Dynamite** is 1 throw in 5 (`MINER_DYNAMITE_CHANCE`). It passes through bodies, drops if it hits a wall or ceiling, and burns and explodes like TNT, with the fuse running from the moment it's thrown (`MINER_FUSE_HEAD_START` shortens it). Where it lands it lines up with the grid and becomes a lit TNT block, so you can shove it back at him. Unlike TNT, it lets water and lava into its tile, and its flashes show through them. He stands still until it goes off, and backs away if it came down too close (`MINER_RETREAT_SPEED`).
- **Miners and blasts:** a miner also backs away from other miners' dynamite, lit TNT, and the bodies of zombies and miners, once he notices them at their first flash (`MINER_NOTICE_FLASH`). He drops any throw he was winding up, jumps over low obstacles behind him, and gets a miner in his way to back up too. Then he waits outside the blast until it's over, so a lit block or a body between you holds him off. A tall wall behind him still traps him.
- **Arrows** fly level forever and stop at the first thing they hit: you lose 1 heart, a zombie takes 1 damage, and a tile breaks (metal throws sparks instead). Arrows pass through skeletons. A skeleton keeps shooting while you're behind a wall, so it can dig its way through to you. Tuning: `ARROW_SPEED`, `ARROW_DAMAGE`, `ARROW_HEIGHT`. About 1 shot in 5 (`SKELETON_EXPLOSIVE_CHANCE`) is a **flashing arrow**, which already flashes while the bow is drawn. It explodes on the first thing it hits, with the same blast as a zombie's body (`CORPSE_BLAST_RADIUS`). That blast hurts skeletons too, including the one that fired it if it's close enough.
- How many there are depends on the difficulty (see Difficulty below). Each room other than the start rolls separately for a zombie, a skeleton, a frog (more likely in a room with a pool) a bat on the ceiling, a cannon (from difficulty 2) and a miner (from difficulty 3), so a room can have a mix, up to the difficulty's limit. Moles start sealed in solid blocks of rock at least 7x7 tiles (`MOLE_ROCK_RADIUS`), more than 15 tiles from your start (`MOLE_SAFE_RADIUS`) and more than 6 from any lava (`MOLE_LAVA_SPACING`).
- Enemies are solid to each other: they can't walk through one another, and one that falls onto another lands on its head.
- All enemies inherit from `Enemy` in `game/enemies/base.py`, which handles health, position, velocity, gravity and tile collision. A new enemy only needs its own `think()` (AI) and `draw()`.

## Difficulty

Difficulty is a whole number starting at 1, with no upper limit. Set the one the game starts at with `DIFFICULTY` at the top of `game/settings.py`. It controls how many enemies and how much lava random levels start with; test levels always place exactly what their map shows. The HUD shows it next to the seed, since the same seed has different enemies and lava at each difficulty (the caves, water and TNT are the same).

| | 1 | 2 | 3 | 4 | 5 and up |
|---|---|---|---|---|---|
| Most enemies per room (`ROOM_MAX_ENEMIES`) | 1 | 2 | 2 | 3 | 4 |
| Zombie (`ZOMBIE_ROOM_CHANCE`) | 45% | 51% | 58% | 64% | 70% |
| Skeleton (`SKELETON_ROOM_CHANCE`) | none | 20% | 27% | 33% | 40% |
| Frog (`FROG_ROOM_CHANCE`) | 20% | 25% | 30% | 35% | 40% |
| Frog in a room with a pool (`FROG_WATER_ROOM_CHANCE`) | 45% | 55% | 65% | 75% | 85% |
| Bat (`BAT_ROOM_CHANCE`) | 25% | 31% | 38% | 44% | 50% |
| Cannon (`CANNON_ROOM_CHANCE`) | none | 15% | 20% | 25% | 30% |
| Miner (`MINER_ROOM_CHANCE`) | none | none | 15% | 23% | 30% |
| Moles per level, at most (`MOLES`) | 10 | 15 | 20 | 25 | 30 |
| Lava pools per level, at most (`LAVA_POOLS`) | none | none | 2 | 4 | 6 |
| Buried lava pockets per level (`LAVA_POCKETS_MIN`, `LAVA_POCKETS_MAX`) | none | none | 2-4 | 3-6 | 4-8 |
| Cut meter refill per enemy death (`CUT_METER_KILL_GAIN`) | 5% | 4.5% | 4% | 3.5% | 3% |

- Each of these is a `Ramp` in `game/settings.py`: it goes evenly from a start value to an end value, reached at difficulty `until`, and stays there. Nothing changes past 5 yet; raise a ramp's `until` and end value to keep it climbing.
- To make something first show up later, give its ramp a `since`. `Ramp(0.1, 0.5, since=4, until=8)` is 0 below difficulty 4, 0.1 at 4 and 0.5 from 8 on. In code, read it with `.at(self.difficulty)`.
- The percentages are the chance per room, before the limit. A room that rolls more enemies than the limit loses random ones until it fits.
- The limit is on where enemies start: they can still wander or chase you into another room. Moles live in the rock between rooms, so they don't count toward it.
- There's no progression between levels yet: every new level uses the same difficulty. For debugging, **PageUp** and **PageDown** change it in game and start a new level (a test level just restarts). They stay between 1 and `MAX_DIFFICULTY`, which is worked out from the ramps: the highest `until` of any of them. At either limit the key does nothing.

## TNT

- Red TNT blocks are solid. Most are sealed inside dirt (`TNT_BURIED`, 30 per level), so you find them by digging; a few sit on cave floors (`TNT_ON_FLOOR`, 10). None start within 10 tiles of you (`TNT_SAFE_RADIUS`).
- TNT falls if you dig out what's under it, and lands on the next floor. A falling block rests on your head (or an enemy's) instead of passing through, and only becomes solid again once nobody stands in its cell.
- Striking it, hitting it with an arrow, or catching it in any blast lights it. It flashes 3 times like an exploding body, then blows up. The blast reaches 2 tiles in every direction (5x5, `TNT_BLAST_RADIUS`), breaks destructible tiles, costs you or any enemy caught in it 1 heart (`TNT_BLAST_DAMAGE`), and lights any other TNT inside it, so TNT and bodies can chain.
- Walk against a TNT block on the same floor as you to push it (`TNT_PUSH_SPEED`), after a short lean (`TNT_PUSH_DELAY`). It slides a whole tile at a time and always finishes the tile. It only moves if the next tile is completely clear: terrain, spikes, enemies, bodies and other TNT all stop it. It falls off ledges and into holes, slides across the tops of spikes in a pit, and can be pushed while lit.
- Lava lights it too, once it comes halfway up either side of the block (`TNT_LAVA_DEPTH`) or covers the top. The usual flashes follow, and it can't be put out.
- Striking TNT lights it but doesn't break it, and uses up that swing.

## Boulders

- A boulder is one tile big and starts rolling at `BOULDER_SPEED_X` (300 px/s; you run at 220): positive is right, negative is left. In random levels cannons fire them (see Health and enemies); they also come from test levels and the **B** key.
- It falls like anything else and keeps its sideways speed as it does. Hitting terrain sideways breaks that tile (metal survives) and turns it around, losing 5% of its speed (`BOULDER_BOUNCE_LOSS`). Rolling on a floor slows it too (`BOULDER_FRICTION`). A step up counts as a wall. Below 100 px/s (`BOULDER_DAMAGE_SPEED`) it bounces off terrain without breaking it.
- Boulders that hit each other swap speeds: head-on, both turn back; if a fast one catches a slow one, it hands its speed on. One at rest is set rolling again with the speed of the one that hit it, which stops. A creeping one is too slow to do that. Each loses `BOULDER_BOUNCE_LOSS` too.
- It costs you or an enemy 1 heart (`BOULDER_DAMAGE`) on touch, from any side, without slowing down. Below 100 px/s (`BOULDER_DAMAGE_SPEED`) it does no damage, and just nudges you or the enemy out of its way (`BOULDER_SHOVE`). It smashes spikes, and lights TNT it slams into. Water and lava don't affect it and flow right past it, even at rest, so unlike TNT it can't dam them. Where they meet in its tile, the lava fizzles away instead of turning to stone. Swords and arrows glance off.
- It always falls into a 1-wide hole, so digging one is a way to trap it. It then uses up its speed against the sides, breaking them while it's fast enough.
- Once it's down to 40 px/s (`BOULDER_CREEP_SPEED`) it creeps on to line up with the grid. From then on it's solid and can be pushed like TNT, but nothing breaks it. Only another boulder gets it rolling again. One that a cannon fired crumbles once the cannon has fired 3 more.
- Rolling is in `game/boulder.py`. Resting, falling and being pushed is shared with TNT, in `game/push_block.py`. Tuning: the `BOULDER_*` values in `game/settings.py`.

## Water

- Up to 14 pools (`WATER_POOLS`), each 3-6 tiles wide and 2-4 deep, are dug into cave floors. Their sides and bottom are always breakable: open one and the water pours out, spreads and settles. Thin films dry up.
- Moving water carries you and enemies along like a conveyor belt: faster with the current, slower against it, drifting if you stand still. It fades as the water settles. A strong current (`WATER_PUSH_MAX`, 120 px/s) outpaces zombies and sweeps them away.
- You're in water once it reaches 12px above your feet (`WATER_MIN_DEPTH`). Puddles and waterfalls don't count, and there's no push on a ladder.
- **Swimming:** in water at least 32px deep (`SWIM_MIN_DEPTH`, half your height), each press of **Space** is a stroke that lifts you about 1.25 tiles (`SWIM_STROKE_SPEED`), and you sink slowly between strokes. With your head above water a press is a full jump, so you can leap out. The cat does a breaststroke with each press and treads water in between. Let go of **A / D** and you coast to a stop in about half a second (`SWIM_DRAG`).
- In water, gravity is weaker (`WATER_GRAVITY`) and nothing sinks faster than 150 px/s (`WATER_SINK_SPEED`), so jumps from deep water go higher and falls into it are cushioned. This applies to you and to walking enemies; bodies, TNT and spikes still fall normally.
- With the grid on (**G**), everything with water at its feet shows the depth, the current's speed (negative is left) and an arrow for the push.
- `game/liquid.py` simulates 8px cells that each hold an amount of water. Still water isn't simulated, so it costs nothing until a tile next to it changes. A very large flood slows down rather than lowering the frame rate (`WATER_CELL_BUDGET`).
- Tuning: the `WATER_*` values in `game/settings.py`.

## Lava

- There's none until difficulty 3, and more at 4 and 5 (see Difficulty above).
- Up to 6 pools (`LAVA_POOLS`), each 3-5 tiles wide and 2-3 deep, more of them deeper down. A running jump clears even the widest, just.
- Up to 8 pockets (`LAVA_POCKETS_MIN`, `LAVA_POCKETS_MAX`) are buried in the rock where moles live, with at least 2 tiles of dirt or stone all around (`LAVA_POCKET_ROCK`). They stay put until you, a blast or a mole breaks in.
- It flows and settles like water, but falls 4 times slower and spreads more thickly. You can swim in it, and it carries you along, just like water. You show through it with a dark outline (`LAVA_PLAYER_OPACITY`, `LAVA_PLAYER_OUTLINE`).
- Touching it costs 1 heart (`LAVA_DAMAGE`) and throws you upward; you can be hurt again once you stop flashing. It hurts every kind of enemy too, and a body it leaves still explodes, which can blow the pool open. Falling lava burns as well; thin films don't.
- Where lava meets water, the lava's tile turns to ordinary breakable stone, so the two never mix. Trickles just fizzle away (`LAVA_STONE_MIN`), and stone never forms on you, enemies, bodies, spikes, ladders, boulders, moving TNT or the exit door.
- Bats keep out of it, and frogs won't hop into it while idle. Zombies and frogs that are chasing you don't look where they're going. Skeletons stop at the edge unless you corner them. Moles start more than 6 tiles from any lava (`MOLE_LAVA_SPACING`), but a wandering one can dig into a pocket or pool, let the lava out and die. `MOLE_LIQUID_CAUTION` is how likely it is to turn away each time, from lava or water alike: 1 is never digging in, 0 is not caring. One that's chasing you doesn't care.
- It runs on the same simulation as water (`LAVA` in `game/liquid.py`). Tuning: the `LAVA_*` values in `game/settings.py`.

## Chasms

- Up to 3 per level (`CHASMS`): pits 7-10 tiles wide and 6-8 deep (`CHASM_WIDTH`, `CHASM_DEPTH`), each crossed by a wooden bridge 2 tiles thick (`CHASM_BRIDGE`), with a wooden post a tile high at each end to hop over. Spikes, water and lava take turns at the bottom. Below difficulty 3 (`CHASM_LAVA_DIFFICULTY`) there's no lava, and those get spikes or water instead.
- A zombie or a miner starts on every bridge (only zombies below difficulty 3), on top of the usual limit per room, and stays on it until it notices you. The posts stop zombies from coming off to meet you. Miners can jump them, but one guarding a bridge waits until you've set foot on it, unless he has to get away from a blast.
- Any blast on a bridge breaks a 5-tile hole through it, and usually sets the rest on fire (see Wood and fire below). So kill a zombie or miner on one, and you have until its body explodes to get off. A running jump only clears 5 tiles.
- A ladder placed at the bottom reaches the top again, once the bridge above it is gone.
- They're never within 12 tiles of your start (`CHASM_SAFE_RADIUS`), on a staircase or at the exit, and they're at least 20 tiles apart (`CHASM_SPACING`). A chasm is in the same place at every difficulty.

## Music

- A looping underground theme in D minor, in the style of a 16-bit console: string ensemble, trumpets, pizzicato bass, timpani, cave drips and the console-style stereo echo. It runs about 50 seconds per loop.
- The music fades out when you die and starts again from the top when a new level begins (**R**).
- There are no audio files. `game/music.py` holds the score (chords, bass, trumpet lines and timpani per bar) and the instruments that synthesize them. The first launch renders it to `.cache/music/` in a background thread, in about 6 seconds, then fades it in. Later launches load the cached file. Editing `music.py` triggers a fresh render on the next launch. Run `.venv\Scripts\python -m game.music` to render it without starting the game.
- Tuning: `MUSIC_VOLUME`, `MUSIC_FADE_IN`, `MUSIC_FADE_OUT` in `game/settings.py`. Tempo, echo and instrument levels are at the top of `game/music.py`.

## Sound effects

- Sword swing, explosions (TNT and zombie bodies), the skeleton's bow release, a bat's wake-up squeaks, a frog's croak, a soft jump chirp, a falling yelp when you take damage, a crunchy thwack when an enemy does, a boulder's thud, a cannon's boom, a miner's throw, and a match being struck when you light TNT with a strike or an arrow does, or a miner lights dynamite (TNT lit by a blast stays quiet under the boom). Like the music, they're synthesized in code (`game/sfx.py`), rendered in a fraction of a second at startup, each with 3 slight variations picked at random.
- When one blast hits several enemies, only the nearest one makes the hit sound, so it doesn't stack into a roar.
- Frogs croak when they hop after you, but not on their small idle hops. All frogs share a 0.3s pause between croaks (`FROG_CROAK_GAP`), so a crowd doesn't get noisy.
- Explosions, arrows, frogs, enemy hits and lit TNT are panned left/right by where they are on screen and get quieter with distance from you, going silent beyond `SFX_HEARING_RANGE`.
- Burning wood crackles: one loop that gets louder the more tiles are burning and the closer they are, up to 8 right beside you (`FIRE_SOUND_TILES`), and is panned toward them.
- **M** mutes only the music; sound effects always play. Tuning: `SFX_VOLUME`, `SFX_HEARING_RANGE` in `game/settings.py`. Per-effect loudness is the `EFFECTS` table in `game/sfx.py`.

## Grid rules

- Tiles are 32px. The level is 240x68 tiles (`LEVEL_COLS`, `LEVEL_ROWS`), with about one cave room per 30x17 tiles (`ROOM_SPACING_W`, `ROOM_SPACING_H`). The screen size (`SCREEN_TILES_W`, `SCREEN_TILES_H`) only changes how much you see, not the level or how enemies behave.
- The player is 1 tile wide and 2 tiles tall, and a jump reaches 2 tiles.
- Each strike destroys exactly one tile. Metal tiles (steel plates with rivets) can't be destroyed.
- All tuning values are in `game/settings.py`.

## Wood and fire

- Wood breaks just like dirt and stone, for the sword, blasts, arrows and moles (`MOLE_DIG_TIME_WOOD`).
- In random levels it replaces 8% of the dirt and stone (`WOOD_PERCENT`), in clumps (`WOOD_CLUMP_WIDTH`, `WOOD_CLUMP_HEIGHT`). It never changes the shape of the caves, and never starts right beside lava. Nothing grows on it.
- Wood is the only thing that burns. See below for what puts it out.
- Moving water puts out a tile once it covers half of any side of it, with a puff of steam. Thin films don't count (`FIRE_WATER_MIN`). Each tile uses up an eighth of a tile of water (`FIRE_WATER_USED`), so a puddle only goes so far.
- Still water does nothing: the walls and floor of a pool can burn through, and then the water pours out and puts out what it reaches.
- A burning tile with still water on top breaks as soon as it has caught (`FIRE_CATCH_TIME`), with its cracks glowing the whole time, if there's a dry opening under or beside it for the water to pour into. If there isn't, it burns as usual until one opens. Pool walls always burn as usual.
- A tile that was put out stays scorched and can't catch again for 2s (`FIRE_RELIGHT_DELAY`). If it does, it breaks sooner than a fresh one.
- Blasts and **F** can't light wood from a side that's under water, even still water. Fire can still spread to it from other wood.
- Standing on a burning tile, or touching one with your side or head, costs 1 heart (`FIRE_DAMAGE`). Tiles diagonal to you don't count, nor ones you only overlap by 8px or less (`FIRE_GRACE`). It hurts every kind of enemy too, at most once a second (`FIRE_ENEMY_COOLDOWN`), and none of them know to avoid it.
- A tile takes 1s to catch (`FIRE_CATCH_TIME`), while its flames grow. Until they're full height it can't hurt anyone, so you have time to get off.
- A burning tile lights any TNT touching it, once it has caught.
- Lava lights any wood it touches, unless it's just a trickle (`FIRE_LAVA_MIN`).
- Any blast (TNT, dynamite, exploding bodies and arrows) breaks the wood inside it, and has a 50% chance (`FIRE_BLAST_CHANCE`) to light each wood tile in the ring just outside. The ring's four corners are spared.
- For debugging, **F** lights the wood next to you.
- A burning tile chars for 4s (`FIRE_BURN_TIME`), then breaks. Cracks glow in it for the last second (`FIRE_WARNING_TIME`), so you can tell when a floor is about to go. These tiles don't count toward "Tiles destroyed".
- Every 0.5s (`FIRE_SPREAD_INTERVAL`) it may light each wood tile touching it, most likely the one above and least likely the one below (`FIRE_SPREAD_CHANCE_UP`, `_SIDE`, `_DOWN`). A fire never spreads more than 8 tiles from where it started (`FIRE_HEAT`), counted in steps up, down, left or right.

## Tile looks

Purely cosmetic: collision always uses whole square tiles.

- Edges that face open space get a dark rim. Corners that stick out are rounded (`TILE_CORNER_RADIUS`, `METAL_CORNER_RADIUS`), and inside corners where a floor meets a wall get a small curved fill-in (`TILE_FILLET_RADIUS`). Holes you dig are rounded the same way.
- Dirt floors that are open when the level is made grow grass (`GRASS_CHANCE`), stone floors grow patchy moss (`MOSS_CHANCE`), and some ceilings have hanging vines (`VINE_CHANCE`, never over a ceiling spike). Roots run down through the dirt from some grassy tiles (`ROOT_CHANCE`, `ROOT_LENGTH`, `ROOT_BRANCH_CHANCE`), leaving frayed ends where you dig through them, and ivy creeps along dirt and stone walls and ceilings (`IVY_CHANCE`, `IVY_LENGTH`). You can't climb either. Fossils, bones, rocks and bands of dark soil are buried across several dirt tiles (`BURIED_DETAILS`); they're only for looks, and break up as you dig. Patches of moss and clover dot the dirt too (`GREEN_PATCHES`). Thick leafy vines trail across the front of the dirt and stone (`BIG_VINES`, `BIG_VINE_LENGTH`), steering round ore, fossils and bones. Breaking a tile under one tears it, with a burst of leaves (`VINE_LEAF_BURST`). Faces you open by digging grow nothing new.
- Mineral deposits (`ORE_VEINS`): copper near the top, gold anywhere (`GOLD_SHARE`), purple crystals deep down. They are decoration for now.
- The art lives in `game/tile_art.py`. Each cell's picture is cached by a key built from its tile, a texture variation and its 8 neighbours.
