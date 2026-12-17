"""Maze shortest-path solver for make.fun (Python 3.13, stdlib only).

Bidirectional BFS over exact BFS layers, each level run in C (no per-cell
Python bytecode beyond one set comprehension):

* Layers, not a visited map. The grid graph is bipartite, so the cells at
  distance k+1 are exactly the open neighbours of layer k minus layer k-1.
  Each side keeps only (layer, previous layer). The first time a new layer
  of one side meets the other side's current layer, the two depths add up
  to the shortest path; an empty layer means E cannot be reached.
* Two representations per side, chosen every level from a cost model:
  - frontier: a set of cell numbers checked against a bytes map of open
    cells, ~0.45 us a cell: wins for a few cells (corridors, perfect mazes);
  - window bitset: the layer as a Python int over the bits [base, ...) of
    the grid, one bit a cell, a level being 4 shifts and 3 masks, ~0.2 ns a
    bit of the layer's span: wins for wide layers (open grids, random
    walls) and for short spans (a corridor a few cells wide). The base
    follows the layer in steps of D bits; `O >> base` is cached per base.
* Layout: a maze block keeps its LF line ends, so it is a grid of stride C+1
  whose LF column stops a move from wrapping; one zero row above and below
  keeps every neighbour inside the map. A maze wider than tall is transposed
  first (the answer is unchanged), so a row is the short side and a layer
  that sweeps along the long side spans few rows. Cell i is bit n-1-i.
"""
from itertools import repeat
from os import environ, listdir, path

OPEN = bytes(0 if b in (35, 10) else 1 for b in range(256))   # '#', LF -> 0
TO_CHR = bytes(48 + (b & 1) for b in range(256))              # 0/1 -> '0'/'1'
ONE = repeat(49)

# cost model, in microseconds a level (measured on CPython 3.13)
SET_FIX, SET_CELL = 0.42, 0.47         # frontier mode: fixed + per cell
BIT_FIX, BIT_BIT = 1.2, 0.0003         # bitset mode: fixed + per bit of span
HYST = 1.3                             # switch only when this much cheaper
STEP_MIN = 256                         # smallest window step, in bits
CHECK_MASK = 7                         # sets -> bits test every 8th level


def transpose(block, w):
    return b'\n'.join([block[c::w] for c in range(w - 1)]) + b'\n'


class Grid:
    """The open map as bits, with `O >> base` cached per window base."""

    def __init__(self, g, w):
        self.n = len(g)
        self.w = w
        self.step = max(2 * w, STEP_MIN)
        self.bits = int(g.translate(TO_CHR), 2)
        self.cache = {}

    def shifted(self, base):
        x = self.cache.get(base)
        if x is None:
            x = self.cache[base] = self.bits >> base
        return x

    def base_for(self, lowpos):
        b = (lowpos - self.w - 1) // self.step * self.step
        return b if b > 0 else 0

    def to_bits(self, cells, base):
        """set of cell numbers -> int of bits (bit p - base for cell n-1-p).

        Cells below the window (position < base) are dropped: only a previous
        layer can hold them, and only its cells next to the layer matter."""
        last = self.n - 1 - base               # highest cell number kept
        idx = [v for v in cells if v <= last]
        if not idx:
            return 0
        size = self.n - min(idx) - base        # top position - base + 1
        t = bytearray(b'0') * size
        any(map(t.__setitem__, map((size - 1 - last).__add__, idx), ONE))
        return int(t, 2)

    def to_cells(self, x, base):
        s = format(x, 'b')
        first = self.n - base - len(s)
        out = []
        i = s.find('1')
        while i >= 0:
            out.append(first + i)
            i = s.find('1', i + 1)
        return set(out)


def solve(block):
    w = block.find(b'\n') + 1
    if w - 1 > len(block) // w:
        block = transpose(block, w)
        w = block.find(b'\n') + 1
    g = bytes(w) + block.translate(OPEN) + bytes(w)
    n = len(g)
    ip = n - 1                       # cell v <-> bit position ip - v
    # side A / side B: mode (True = bits), layer, previous layer, depth,
    # base (bits mode), O >> base (bits mode), cost of its next level
    ma = mb = False
    ca = {block.find(b'S') + w}
    cb = {block.find(b'E') + w}
    pa = set()
    pb = set()
    da = db = 0
    ba = bb = 0
    oa = ob = 0
    la = lb = SET_FIX + SET_CELL
    grid = None
    # smallest layer for which a bitset can beat the frontier at all
    kmin = (BIT_FIX + BIT_BIT * 4 * w - SET_FIX) / SET_CELL * HYST
    while True:
        if not (ma or mb):
            # ---------------- fast path: both sides are frontier sets, so the
            # cheaper side is simply the smaller layer
            while True:
                if len(ca) > len(cb):
                    ca, pa, da, cb, pb, db = cb, pb, db, ca, pa, da
                nxt = {v for u in ca for v in (u + 1, u - 1, u + w, u - w)
                       if g[v] and v not in pa}
                if not nxt:
                    return -1
                if not nxt.isdisjoint(cb):
                    return da + db + 1
                pa = ca
                ca = nxt
                da += 1
                # every 8th level: would a bitset window be cheaper?
                if not da & CHECK_MASK and len(nxt) > kmin and \
                        (BIT_FIX + BIT_BIT * (max(nxt) - min(nxt) + 4 * w)) * HYST \
                        < SET_FIX + SET_CELL * len(nxt):
                    break
            lb = SET_FIX + SET_CELL * len(cb)
            to_bits = True
        else:
            if la > lb:
                ma, ca, pa, da, ba, oa, la, mb, cb, pb, db, bb, ob, lb = \
                    mb, cb, pb, db, bb, ob, lb, ma, ca, pa, da, ba, oa, la
            to_bits = False
        if not ma:
            # ---------------- frontier mode
            if not to_bits:
                nxt = {v for u in ca for v in (u + 1, u - 1, u + w, u - w)
                       if g[v] and v not in pa}
                if not nxt:
                    return -1
                if not mb:
                    if not nxt.isdisjoint(cb):
                        return da + db + 1
                elif (ip - bb - min(nxt) >= 0 and ip - bb - max(nxt) < cb.bit_length()
                      and any((cb >> p) & 1 for p in map((ip - bb).__sub__, nxt) if p >= 0)):
                    return da + db + 1
                pa = ca
                ca = nxt
                da += 1
                k = len(nxt)
                la = SET_FIX + SET_CELL * k
                to_bits = k > kmin and \
                    (BIT_FIX + BIT_BIT * (max(nxt) - min(nxt) + 4 * w)) * HYST < la
            if to_bits:
                # side A turns into a bitset window over its layer
                if grid is None:
                    grid = Grid(g, w)
                    step = grid.step
                    low_guard = (1 << (w + 1)) - 1          # a >> w would drop these
                    up_guard = (1 << (w + 1 + step)) - 1    # empty: raise the base
                ma = True
                ba = grid.base_for(ip - max(ca))
                oa = grid.shifted(ba)
                ca = grid.to_bits(ca, ba)
                pa = grid.to_bits(pa, ba) if pa else 0
                la = BIT_FIX + BIT_BIT * (ca.bit_length() + w)
        else:
            # ---------------- window bitset mode
            a = ca
            nb = ((a << 1) | (a >> 1) | (a << w) | (a >> w)) & oa
            nxt = nb ^ (nb & pa)
            if not nxt:
                return -1
            if mb:
                if ba <= bb:
                    if bb < ba + nxt.bit_length() and (nxt >> (bb - ba)) & cb:
                        return da + db + 1
                elif ba < bb + cb.bit_length() and (cb >> (ba - bb)) & nxt:
                    return da + db + 1
            elif (ip - ba - min(cb) >= 0 and ip - ba - max(cb) < nxt.bit_length()
                  and any((nxt >> p) & 1 for p in map((ip - ba).__sub__, cb) if p >= 0)):
                return da + db + 1
            if nxt & low_guard and ba:
                nbase = ba - step if ba > step else 0
                s = ba - nbase
                nxt <<= s
                a <<= s
                ba = nbase
                oa = grid.shifted(ba)
            elif not nxt & up_guard:
                low = (nxt & -nxt).bit_length() - 1
                s = (ba + low - w - 1) // step * step - ba
                nxt >>= s
                a >>= s
                ba += s
                oa = grid.shifted(ba)
            pa = a
            ca = nxt
            da += 1
            la = BIT_FIX + BIT_BIT * (nxt.bit_length() + w)
            k = nxt.bit_count()
            if (SET_FIX + SET_CELL * k) * HYST < la:
                ma = False
                ca = grid.to_cells(nxt, ba)
                pa = grid.to_cells(a, ba) if a else set()
                la = SET_FIX + SET_CELL * k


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
