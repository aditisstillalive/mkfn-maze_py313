# mkfn-maze_py313: fastest Python 3.13 maze shortest-path solver

[![bounty](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![rank](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/aditisstillalive/mkfn-maze_py313/rank.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)
[![reward](https://make.fun/badge/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447/aditisstillalive/mkfn-maze_py313/reward.svg)](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447)

An entry for the make.fun bounty
[Fastest Python 3.13 Maze Shortest-Path Solver](https://make.fun/bounty/u-anhtan7d123-fastest-python-3-13-maze-shortest-path-8cffe447):
for every maze in `/input/<id>.in`, write the number of moves on a shortest
path from `S` to `E` (or `-1`) to `/output/<id>.out`. Standard library only.

## How it works

`main.py` runs a **bidirectional BFS over exact BFS layers**. Each level runs
in C, not in per-cell Python bytecode.

**Layers, not a visited map.** The grid graph is bipartite, so layer k+1 is
exactly the open neighbours of layer k minus layer k−1. Each side keeps only
its last two layers. The first time a new layer of one side meets the other
side's current layer, the two depths add up to the shortest path. An empty
layer means `-1`.

**Two representations per side**, chosen from a measured cost model with hysteresis:

| mode | layer held as | cost per level | wins on |
|---|---|---|---|
| frontier | `set` of cell numbers, checked against a `bytes` open map | ~0.42 + 0.47·k µs (k cells) | a few cells: perfect mazes, looped mazes |
| window bitset | Python `int` over bits `[base, …)` of the grid | ~1.0 µs + 0.3 ns × span | wide layers (open, random walls) and short spans (corridors 2+ cells wide) |

- **Corridor jumps:** a one-cell layer with a single way on is a one-cell
  corridor. `bytes.find`/`rfind` and strided slices of the open map find
  the next turn or side opening, so the search advances m layers in one step.
  A 150,000-move width-1 serpentine takes ~4 ms.
- **Batched windows:** bitset levels run 16 at a time against the other
  side's aligned layer. The window base follows the layer, and the open
  map's window comes from one `int.from_bytes` over a slice of the packed map.
- **Layouts:** a maze block keeps its LF line ends, so it is already a grid
  of stride `C+1` (the LF column stops row wrap). Wide mazes are transposed.
  A big, mostly open maze with S and E far apart on a diagonal is **sheared
  45°**, cell `(r, c)` → `(r+c)·X + c`, so that diagonal BFS layers become
  runs of bits. That takes a 632×632 open grid from 110 ms to 10 ms. The
  choice uses a sampled wall share, the S/E placement, and a long-wall-run
  test that keeps serpentines row-major.

## Verification

- `tools/fuzz.py`: about 30,000 random, bottleneck, perfect and serpentine
  mazes, each solved under 14 settings (forced sets, forced bitsets, constant
  switching, tiny windows, both shear mirrors) and compared with `tools/ref.py`.
  Planted bugs in the rebasing, meeting and corridor-jump code are all caught.
- `tools/bench.py` on the public examples, on packs from `tools/gen.py` (the
  RULES' ten hidden categories), and on the largest allowed shapes (400k
  cells, sides up to 2,000). The worst run uses under 0.2 s of CPU and 32 MB.

## Tools

- `tools/ref.py`: independent checker (plain BFS over `(row, col)` with bounds checks).
- `tools/gen.py`: test packs shaped like the RULES' ten hidden categories.
- `tools/fuzz.py`: random, bottleneck, perfect and serpentine mazes, each solved under every forced mode and layout.
- `tools/bench.py`: runs the entry the way the grader does (`python3.13 -P -s main.py`), checks it and reports CPU time.

## License

MIT, see [LICENSE](LICENSE).
