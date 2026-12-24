"""Runs random edits in the PC version and the phone version, which have to agree.
From the main folder: python mobile/tests/compare.py"""
import json
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
from modules.core.cuts import Cuts  # noqa: E402

NAMES = ["split"] * 4 + ["edge"] * 4 + ["toggle", "toggle", "move", "move", "merge", "trim", "undo", "redo", "hide"]


def make_step(duration):
    name, pos = random.choice(NAMES), lambda: random.randrange(duration)
    return [name, *{
        "split": lambda: [pos()],
        "toggle": lambda: [pos(), pos()],
        "trim": lambda: [pos(), random.randrange(2)],
        "merge": lambda: [pos(), pos(), pos()],
        "move": lambda: [random.randrange(50), random.randrange(50)],
        "edge": lambda: [random.randrange(50), random.randrange(2), random.randint(-duration // 2, duration // 2)],
    }.get(name, list)()]


def run(duration, steps):
    cuts, results = Cuts(duration), []
    for name, *args in steps:
        a, b, c = (*args, 0, 0, 0)[:3]
        result = []
        if name in ("split", "toggle", "merge"):
            cuts.apply(getattr(cuts, name), *args)
        elif name == "trim":
            cuts.apply(cuts.trim, a, b > 0)
        elif name in ("undo", "redo"):
            getattr(cuts, name)()
        elif name == "hide":
            cuts.hide = not cuts.hide
        elif name == "move":
            count = len(cuts.visible())
            cuts.apply(cuts.move, a % count, b % count)
        elif name == "edge":
            kept = [i for i, clip in enumerate(cuts.clips) if clip.keep]
            if kept:
                cuts.apply(lambda: result.append(cuts.move_edge(kept[a % len(kept)], b > 0, c)))
        results.append([[[clip.ranges, clip.keep] for clip in cuts.clips], cuts.kept(), cuts.total(),
                        result[0] if result else None, cuts.time(a), cuts.pos(a), cuts.previous_clip(a, b),
                        cuts.next_clip(a), cuts.play_on(a, a + 40)])
    return json.loads(json.dumps(results))


runs = []
for seed in range(3000):
    random.seed(seed)
    length = random.choice([50, 900, 10_000, 3_600_000])
    runs.append({"duration": length, "steps": [make_step(length) for _ in range(40)]})
output = subprocess.run(["node", HERE / "compare.ts"], input=json.dumps(runs), capture_output=True, text=True,
                        check=True).stdout
for seed, (one, theirs) in enumerate(zip(runs, json.loads(output), strict=True)):
    for i, (expected, actual) in enumerate(zip(run(**one), theirs, strict=True)):
        assert expected == actual, f"run {seed}, step {i} {one['steps'][i]}\nPC:    {expected}\nphone: {actual}"
print(f"ok, {sum(len(one['steps']) for one in runs)} edits gave the same result")
