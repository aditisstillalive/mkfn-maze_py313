# mkfn-maze_py313: fastest Python 3.13 maze shortest-path solver

[![bounty](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![rank](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/aditisstillalive/mkfn-maze_py313/rank.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![reward](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/aditisstillalive/mkfn-maze_py313/reward.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)

An entry for the make.fun bounty
[Fastest Python 3.13 Maze Shortest-Path Solver](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447):
for every maze in `/input/<id>.in`, write the number of moves on a shortest
path from `S` to `E` (or `-1`) to `/output/<id>.out`. Standard library only.

## How it works

`main.py` runs a **bidirectional, level-synchronous BFS** whose levels run in
C, not in per-cell Python bytecode. Each level uses one of two modes:

| mode | state | cost per level | wins on |
|---|---|---|---|
| bitset | whole grid as one Python `int`, one bit per cell | ~0.2 ns × grid cells | wide frontiers: open grids, random walls, many equal paths |
| frontier | `set` of cell numbers + `bytearray` of open cells | ~0.5 µs × frontier cells | narrow frontiers: corridors, perfect mazes |

The mode switches when the smaller frontier crosses `n/2048` cells, with
4× hysteresis. Each switch is O(n) in C (`int(bytes, 2)` / `format(x, 'b')`).

Each maze block keeps its LF line ends, so it is already a grid of stride
`C+1`: the LF column stops moves from wrapping. One zero row above and one below
keep every neighbour index in range. The grid graph is bipartite, so a
frontier never touches itself. Each frontier stays "open" until it is
expanded, and touching the other side's frontier means the searches have met.

## Tools

- `tools/ref.py`: independent checker (plain BFS over `(row, col)` with bounds checks).
- `tools/gen.py`: test packs shaped like the RULES' ten hidden categories.
- `tools/fuzz.py`: random and bottleneck mazes, checked at several mode-switch thresholds.
- `tools/bench.py`: runs the entry the way the grader does (`python3.13 -P -s main.py`), checks it and reports CPU time.

## License

MIT, see [LICENSE](LICENSE).
