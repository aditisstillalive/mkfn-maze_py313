"""Maze shortest-path solver for make.fun (Python 3.13, stdlib only).

Bidirectional, level-synchronous BFS that runs each level in one of two modes,
picked from the frontier's size against the grid's:

* bitset mode: the whole padded grid is one Python int (one bit per cell) and a
  level is a few whole-grid shifts/ands -- cheap per cell, so it wins whenever
  the frontier is wide (open grids, random walls, many equal paths);
* frontier mode: the frontier is a set of cell numbers checked against a
  bytearray of open cells -- cheap per level, so it wins in corridors and
  perfect mazes where the frontier stays a handful of cells for many levels.

Layout: a maze block keeps its LF line ends, so it is a grid of stride C+1 whose
LF column stops a move from wrapping; one zero row above and below keeps every
neighbour index inside the bytearray. Cell i is bit N-1-i of the bitset.
A frontier stays "open" until it is expanded; the grid graph is bipartite, so a
frontier never touches itself, and touching the other side's frontier means the
two searches met: the answer is da + db + 1.
"""
from itertools import repeat
from os import environ, listdir, path

OPEN = bytes(0 if b in (35, 10) else 1 for b in range(256))   # '#', LF -> 0
TO_CHR = bytes(48 + (b & 1) for b in range(256))              # 0/1 -> '0'/'1'
TO_BIT = bytes(b & 1 for b in range(256))                     # '0'/'1' -> 0/1
ONE = repeat(49)
ZERO = repeat(0)


def to_bits(cells, n):
    t = bytearray(b'0') * n
    any(map(t.__setitem__, cells, ONE))
    return int(t, 2)


def to_cells(x, n):
    s = format(x, '0%db' % n)
    out = []
    i = s.find('1')
    while i >= 0:
        out.append(i)
        i = s.find('1', i + 1)
    return set(out)


def solve(block):
    w = block.find(b'\n') + 1
    n = len(block) + 2 * w
    g = bytearray(w) + block.translate(OPEN) + bytearray(w)
    fa = {block.find(b'S') + w}
    fb = {block.find(b'E') + w}
    da = db = 0
    hi = n >> 11          # frontier size that switches to bitset mode
    lo = hi >> 2          # ... and back to frontier mode
    while True:
        # ---- frontier mode
        while True:
            if len(fa) > len(fb):
                fa, fb, da, db = fb, fa, db, da
            if len(fa) > hi:
                break
            nxt = {v for u in fa for v in (u + 1, u - 1, u + w, u - w) if g[v]}
            if not nxt:
                return -1
            if not nxt.isdisjoint(fb):
                return da + db + 1
            any(map(g.__setitem__, fa, ZERO))
            fa = nxt
            da += 1
        # ---- bitset mode
        r = int(g.translate(TO_CHR), 2)
        a = to_bits(fa, n)
        b = to_bits(fb, n)
        ca = cb = hi + 1
        while True:
            if ca > cb:
                a, b, da, db, ca, cb = b, a, db, da, cb, ca
            if ca < lo:
                break
            nxt = ((a << 1) | (a >> 1) | (a << w) | (a >> w)) & r
            if not nxt:
                return -1
            if nxt & b:
                return da + db + 1
            r ^= a
            a = nxt
            da += 1
            ca = a.bit_count()
        g = bytearray(format(r, '0%db' % n).encode().translate(TO_BIT))
        fa = to_cells(a, n)
        fb = to_cells(b, n)


def main():
    ind = environ.get('MAKEFUN_INPUT_DIR', '/input')
    outd = environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    name = next(n for n in listdir(ind) if n.endswith('.in'))
    with open(path.join(ind, name), 'rb') as f:
        data = f.read()
    out = [str(solve(b + b'\n')) for b in data.rstrip(b'\n').split(b'\n\n')]
    with open(path.join(outd, name[:-3] + '.out'), 'w') as f:
        f.write('\n'.join(out) + '\n')


if __name__ == '__main__':
    main()
