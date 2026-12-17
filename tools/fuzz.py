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


def maze(rng):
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
