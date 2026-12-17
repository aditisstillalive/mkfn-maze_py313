"""Fuzz main.solve against tools/ref.bfs on random mazes of every shape.

usage: python3.13 tools/fuzz.py [count] [seed]
Also re-runs each maze with the mode-switch thresholds forced tiny/huge, so
both modes and every switch between them are exercised on small grids.
"""
import importlib.util
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ref import bfs  # noqa: E402

spec = importlib.util.spec_from_file_location('entry', os.path.join(HERE, '..', 'main.py'))
entry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entry)


def corridor_maze(rng):
    """One-cell corridors: small perfect mazes (some with loops, some without a
    border) and serpentines, with S and E anywhere open, so corridor jumps run in
    every direction and meet the other side mid-corridor."""
    import gen
    kind = rng.random()
    if kind < 0.6:
        g = gen.perfect(rng.randint(3, 31), rng.randint(3, 31), rng,
                        loops=rng.choice([0, 0, 0.05, 0.2]), border=rng.random() < 0.5)
    else:
        g = gen.serpentine(rng.randint(2, 30), rng.randint(2, 30), rng.choice([1, 1, 2]), rng)
        g = [['.' if ch in 'SE' else ch for ch in row] for row in g]
    if rng.random() < 0.5:
        g = [list(r) for r in zip(*g)]
    if rng.random() < 0.5:
        g = [row[::-1] for row in g[::-1]]
    opens = [(r, c) for r in range(len(g)) for c in range(len(g[0])) if g[r][c] == '.']
    if len(opens) < 2:
        return maze(rng)
    (a, b), (c, d) = rng.sample(opens, 2)
    g[a][b], g[c][d] = 'S', 'E'
    return [''.join(r) for r in g]


def maze(rng):
    if rng.random() < 0.35:
        return corridor_maze(rng)
    R = rng.choice([1, 2, 3, rng.randint(1, 12), rng.randint(1, 60)])
    C = rng.choice([1, 2, 3, rng.randint(1, 12), rng.randint(1, 60)])
    if R * C < 2:
        C = 2
    p = rng.choice([0, 0.1, 0.3, 0.45, 0.6])
    g = [['#' if rng.random() < p else '.' for _ in range(C)] for _ in range(R)]
    if rng.random() < 0.3:
        # bottlenecks: full wall columns with one gap, so the frontier swells
        # in the open parts and shrinks to a cell at each gap
        for c in range(rng.randint(2, 9), C - 1, rng.randint(3, 15)):
            for r in range(R):
                g[r][c] = '#'
            if rng.random() < 0.9:
                g[rng.randrange(R)][c] = '.'
    cells = [(r, c) for r in range(R) for c in range(C)]
    (a, b), (c, d) = rng.sample(cells, 2)
    g[a][b], g[c][d] = 'S', 'E'
    return [''.join(r) for r in g]


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    rng = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 7)
    bad = 0
    src = entry.solve
    for k in range(count):
        rows = maze(rng)
        want = bfs(rows)
        block = ('\n'.join(rows) + '\n').encode()
        got = [src(block)]
        for knobs in KNOBS:
            got.append(solve_with(block, knobs))
        if any(x != want for x in got):
            bad += 1
            print('MISMATCH', want, got, rows)
            if bad > 5:
                break
    print(f'{count} mazes, {bad} mismatches')
    sys.exit(1 if bad else 0)


# cost-model settings that force each mode, and switching between them, on
# small grids; STEP_MIN=1 makes the bitset window rebase every few levels
KNOBS = [
    dict(BIT_FIX=1e9),                                   # frontier sets only
    dict(CHECK_MASK=0, BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9, STEP_MIN=1),
    dict(BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9),         # bitsets only
    dict(BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9, STEP_MIN=1),
    dict(CHECK_MASK=0, BIT_FIX=0.1, BIT_BIT=0.01, HYST=1.0, STEP_MIN=1),   # flips often
    dict(CHECK_MASK=0, BIT_FIX=0.3, BIT_BIT=0.003, HYST=1.0, STEP_MIN=1),
    dict(SET_CELL=2.0, HYST=1.0, STEP_MIN=1),
    dict(CHECK_MASK=0, BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9, STEP_MIN=1, BATCH=1),
    dict(CHECK_MASK=0, BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9, STEP_MIN=1, BATCH=5, BATCH_COST=1e9),
    # the sheared layout, both mirrors, each mode
    dict(SHEAR_FORCE=False),
    dict(SHEAR_FORCE=True),
    dict(SHEAR_FORCE=False, BIT_FIX=1e9),
    dict(SHEAR_FORCE=True, CHECK_MASK=0, BIT_FIX=0, BIT_BIT=1e-12, SET_FIX=1e9, STEP_MIN=1),
    dict(SHEAR_FORCE=False, CHECK_MASK=0, BIT_FIX=0.1, BIT_BIT=0.01, HYST=1.0, STEP_MIN=1),
]


def solve_with(block, knobs):
    """Run solve with some module constants patched in."""
    old = {k: getattr(entry, k) for k in knobs}
    try:
        for k, v in knobs.items():
            setattr(entry, k, v)
        return entry.solve(block)
    finally:
        for k, v in old.items():
            setattr(entry, k, v)


if __name__ == '__main__':
    main()
