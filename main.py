import argparse

from game import test_levels
from game.game import Game

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    start = parser.add_mutually_exclusive_group()
    start.add_argument("--test", metavar="N|NAME",
                       help="start in a test level, by number or name: "
                            + ", ".join(f"{i + 1}={t.name}" for i, t in enumerate(test_levels.LEVELS)))
    start.add_argument("--seed", type=int, metavar="N",
                       help="start in the random level with this seed (shown on the HUD)")
    args = parser.parse_args()
    test = None
    if args.test is not None:
        test = test_levels.find(args.test)
        if test is None:
            parser.error(f"no test level {args.test!r}")
    Game(test, args.seed).run()
