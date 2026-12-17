"""Maze shortest-path solver for make.fun (Python 3.13, stdlib only).

Bidirectional BFS over exact BFS layers, each level run in C (no per-cell
Python bytecode beyond one set comprehension):

* Layers, not a visited map. The grid graph is bipartite, so the cells at
  distance k+1 are exactly the open neighbours of layer k minus layer k-1.
  Each side keeps only (layer, previous layer). The first time a new layer
  of one side meets the other side's current layer, the two depths add up
  to the shortest path; an empty layer means E cannot be reached.
* Two representations per side, chosen from a measured cost model:
  - frontier: a set of cell numbers checked against a bytes map of open
    cells, ~0.45 us a cell: wins for a few cells (corridors, perfect mazes).
    A layer of one cell with one way on is a one-cell corridor: it jumps
    to the corridor's next turn or branch in one step (bytes.find/rfind
    and strided slices of the open map), however long the corridor is;
  - window bitset: the layer as a Python int over the bits [base, ...) of
    the grid, one bit a cell, a level being 4 shifts and 3 masks, ~0.3 ns a
    bit of the layer's span: wins for wide layers (open grids, random
    walls) and for short spans (a corridor a few cells wide). Levels run in
    batches; the base follows the layer, and the open map's matching window
    is one int.from_bytes over a slice of the map packed into bytes.
* Layouts: a maze block keeps its LF line ends, so it is a grid of stride
  C+1 whose LF column stops a move from wrapping; one zero row above and
  below keeps every neighbour inside the map. A maze wider than tall is
  transposed first (the answer is unchanged), so a row is the short side
  and a layer that sweeps along the long side spans few rows. A big, mostly
  open maze with S and E far apart on a diagonal is sheared 45 degrees
  instead (see sheared), so that its diagonal layers are runs of bits. The
  solver only knows the two neighbour offsets h < w. Cell i is bit n-1-i.
"""
from itertools import repeat
from os import environ, listdir, path

OPEN = bytes(0 if b in (35, 10) else 1 for b in range(256))   # '#', LF -> 0
TO_CHR = bytes(48 + (b & 1) for b in range(256))              # 0/1 -> '0'/'1'
ONE = repeat(49)

# cost model, in microseconds a level (measured on CPython 3.13)
SET_FIX, SET_CELL = 0.42, 0.47         # frontier mode: fixed + per cell
BIT_FIX, BIT_BIT = 1.0, 0.0003         # bitset mode: fixed + per bit of span
HYST = 1.3                             # switch only when this much cheaper
STEP_MIN = 256                         # smallest window step, in bits
CHECK_MASK = 7                         # sets -> bits test every 8th level
BATCH, BATCH_COST = 16, 4.0            # bitset levels a batch, when a level is cheap
JUMP_MEET = 16                         # corridor jumps only against a layer this small
WIN_GROW = 1                           # a refreshed window holds this many spans more
DOWN_SHIFT = 5                         # lower a base by span/2**(DOWN_SHIFT-3) at least
# shear a maze (see sheared) of at least this many cells, at most this share
# of walls, with S and E apart by at least 1/SHEAR_APART of each side
SHEAR_CELLS, SHEAR_WALLS, SHEAR_APART = 20000, 0.3, 3
SHEAR_RUNS = 0.03                      # ... and at most this share of cells in 12-wall runs
SHEAR_FORCE = None                     # tests only: True/False forces a mirror choice


def transpose(block, w):
    return b'\n'.join([block[c::w] for c in range(w - 1)]) + b'\n'


class Grid:
    """The open map as bits, packed big-endian into bytes, so that the window
    of bits [base, top) of it is one int.from_bytes over a slice (bases and
    tops are whole bytes): cost O(window), not O(grid)."""

    def __init__(self, g, w):
        self.n = len(g)
        self.w = w
        self.step = -(-max(2 * w, STEP_MIN) // 8) * 8
        self.nb = nb = (self.n + 7) // 8
        self.packed = int(g.translate(TO_CHR), 2).to_bytes(nb, 'big')

    def window(self, base, top):
        """(bits >> base) & ((1 << (top' - base)) - 1), top' = top rounded up
        to a whole byte; returns (that int, top')."""
        hi = -(-top // 8)
        if hi > self.nb:
            hi = self.nb
        return int.from_bytes(self.packed[self.nb - hi:self.nb - base // 8], 'big'), hi * 8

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


def corridor(g, h, w, u, d):
    """Length m of the straight one-cell corridor leaving cell u in direction d.

    The cells c_j = u + j*d for j = 1..m are open, and c_1..c_{m-1} have no
    open side neighbour, so if u (a layer on its own, with c_1 its only way
    on) is layer k, then c_j alone is layer k+j for every j <= m. Found with
    C-level find/rfind over the open map and strided slices of it. The grid's
    neighbour offsets are h and w (h < w); the sides of a move along one are
    the other."""
    v = u + d
    if d == 1:
        end = g.find(0, v)                            # first wall to the right
        m = end - u - 1
        i = g.find(1, v - w, end - 1 - w)            # side openings in c_1..c_{m-1}
        if i >= 0:
            m = i - u + w
        i = g.find(1, v + w, (u + m) + w)
        if i >= 0:
            m = i - u - w
    elif d == -1:
        start = g.rfind(0, 0, v + 1)                  # first wall to the left
        m = u - 1 - start
        i = g.rfind(1, start + 2 - w, u - w)
        if i >= 0:
            m = u - w - i
        i = g.rfind(1, (u - m) + 1 + w, u + w)
        if i >= 0:
            m = u + w - i
    elif d > 0:
        e = h if d == w else w                        # the side offset
        m = g[v::d].find(0)                           # cells v, v+d, ... open
        i = g[v - e:v - e + (m - 1) * d:d].find(1)
        if i >= 0:
            m = i + 1
        i = g[v + e:v + e + (m - 1) * d:d].find(1)
        if i >= 0:
            m = i + 1
    else:
        e = h if d == -w else w
        m = g[v::d].find(0)                           # cells v, v+d, ... open
        lo = u + (m - 1) * d                          # c_{m-1}
        i = g[lo - e:v - e + 1:-d].rfind(1)
        if i >= 0:
            m = m - 1 - i
            lo = u + (m - 1) * d
        i = g[lo + e:v + e + 1:-d].rfind(1)
        if i >= 0:
            m = m - 1 - i
    return m


def sheared(block, w, mirror):
    """The open map with cell (r, c) at X*(r + c) + c (X = C + 1), plus zero
    padding: a layer along an anti-diagonal (r + c fixed), the shape of a
    BFS layer in open ground from a corner, becomes one run of bits. Moves
    are +-X (a row) and +-(X + 1) (a column). `mirror` flips the columns
    first, for a layer along a diagonal (r - c fixed). Returns the map and
    the function from a block index to a map index."""
    C = w - 1
    R = len(block) // w
    X = C + 1
    pad = X + 1
    buf = bytearray(pad + (R + C - 1) * X + pad + 1)
    t = block.translate(OPEN)
    for c in range(C):
        col = t[(C - 1 - c if mirror else c)::w]      # R cells, top to bottom
        start = pad + c * (X + 1)
        buf[start:start + R * X:X] = col

    def where(i):
        r, c = divmod(i, w)
        if mirror:
            c = C - 1 - c
        return pad + (r + c) * X + c
    return bytes(buf), where


def shear_plan(block, w):
    """None for the row-major layout, else whether to mirror the sheared one:
    shear a big, mostly open maze whose S and E lie far apart along both
    axes, where BFS layers run along the diagonal between them."""
    if SHEAR_FORCE is not None:
        return SHEAR_FORCE
    C = w - 1
    R = len(block) // w
    # the share of walls, from every 17th byte (a prime stride: no aliasing
    # with a lattice's period)
    if R * C < SHEAR_CELLS or block[::17].count(b'#') * 17 > SHEAR_WALLS * R * C:
        return None
    rs, cs = divmod(block.find(b'S'), w)
    re, ce = divmod(block.find(b'E'), w)
    if abs(rs - re) * SHEAR_APART < R or abs(cs - ce) * SHEAR_APART < C:
        return None
    # long straight walls (a serpentine's) steer layers along corridors, not
    # along the diagonal: count runs of 12 walls in every row and in 64
    # columns spread pseudo-randomly
    run = b'#' * 12
    k = min(C, 64)
    cols = sum(block[i * 7919 % C::w].count(run) for i in range(k)) * C // k
    if 12 * (block.count(run) + cols) > SHEAR_RUNS * R * C:
        return None
    return (rs < re) != (cs < ce)


def solve(block):
    w = block.find(b'\n') + 1
    if w - 1 > len(block) // w:
        block = transpose(block, w)
        w = block.find(b'\n') + 1
    mirror = shear_plan(block, w)
    if mirror is None:
        # row-major: moves are +-1 and +-w
        h = 1
        g = bytes(w) + block.translate(OPEN) + bytes(w)
        s = block.find(b'S') + w
        e = block.find(b'E') + w
    else:
        g, where = sheared(block, w, mirror)
        h = w                        # X = C + 1: moves are +-X and +-(X + 1)
        w = h + 1
        s = where(block.find(b'S'))
        e = where(block.find(b'E'))
    n = len(g)
    ip = n - 1                       # cell v <-> bit position ip - v
    # side A / side B: mode (True = bits), layer, previous layer, depth,
    # base (bits mode), the open map's bits [base, top) and that top (bits
    # mode), cost of its next level
    ma = mb = False
    ca = {s}
    cb = {e}
    pa = set()
    pb = set()
    da = db = 0
    ba = bb = 0
    oa = ob = 0
    ta = tb = 0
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
                if len(ca) == 1:
                    for u in ca:
                        pass
                    nx = [v for v in (u + h, u - h, u + w, u - w) if g[v] and v not in pa]
                    if len(nx) == 1 and len(cb) <= JUMP_MEET:
                        # a one-cell corridor: jump along it, m layers at once
                        d = nx[0] - u
                        m = corridor(g, h, w, u, d)
                        hit = 0                           # first step onto B's layer
                        for c in cb:
                            t = c - u
                            if not t % d and 0 < t // d <= m and (not hit or t // d < hit):
                                hit = t // d
                        if hit:
                            return da + db + hit
                        pa = {u + (m - 1) * d}
                        ca = {u + m * d}
                        da += m
                        continue
                    nxt = set(nx)
                else:
                    nxt = {v for u in ca for v in (u + h, u - h, u + w, u - w)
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
                ma, ca, pa, da, ba, oa, ta, la, mb, cb, pb, db, bb, ob, tb, lb = \
                    mb, cb, pb, db, bb, ob, tb, lb, ma, ca, pa, da, ba, oa, ta, la
            to_bits = False
        if not ma:
            # ---------------- frontier mode
            if not to_bits:
                nxt = {v for u in ca for v in (u + h, u - h, u + w, u - w)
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
                    up_guard = w + 1 + step                 # this many low bits empty: raise base
                    slack = (BATCH + 2) * w + 2 * step      # window room above a layer
                ma = True
                ba = grid.base_for(ip - max(ca))
                ca = grid.to_bits(ca, ba)
                pa = grid.to_bits(pa, ba) if pa else 0
                oa, ta = grid.window(ba, ba + ca.bit_length() + slack)
                la = BIT_FIX + BIT_BIT * (ca.bit_length() + w)
        else:
            # ---------------- window bitset mode, a batch of levels at a time
            # (sides may be expanded in any order, so A runs on while B waits)
            a = ca
            p = pa
            nlev = BATCH if la < BATCH_COST else 1
            # B's layer in A's window, or 0 when A cannot reach it this batch
            reach = a.bit_length() + nlev * w
            if mb:
                if bb >= ba:
                    bal = cb << (bb - ba) if bb - ba < reach else 0
                else:
                    bal = cb >> (ba - bb)
            elif ip - ba - max(cb) < reach and ip - ba - min(cb) >= 0:
                bal = grid.to_bits(cb, ba)
            else:
                bal = 0
            # the open map's window must hold every bit this batch can reach
            if ba + reach + w > ta:
                oa, ta = grid.window(ba, ba + reach + slack + reach * WIN_GROW)
            if bal:
                for _ in range(nlev):
                    nb = ((a << h) | (a >> h) | (a << w) | (a >> w)) & oa
                    nxt = nb ^ (nb & p)
                    if not nxt:
                        return -1
                    if nxt & bal:
                        return da + db + 1
                    p = a
                    a = nxt
                    da += 1
                    if a & low_guard:      # next a >> w would leave the window
                        break
            else:
                # B is out of reach this batch: no meeting test
                for _ in range(nlev):
                    nb = ((a << h) | (a >> h) | (a << w) | (a >> w)) & oa
                    nxt = nb ^ (nb & p)
                    if not nxt:
                        return -1
                    p = a
                    a = nxt
                    da += 1
                    if a & low_guard:
                        break
            if a & low_guard and ba:
                # lower the base by a step, or a share of a wide span
                s = (a.bit_length() >> DOWN_SHIFT) * 8
                if s < step:
                    s = step
                nbase = ba - s if ba > s else 0
                s = ba - nbase
                a <<= s
                p <<= s
                ba = nbase
                oa, ta = grid.window(ba, ba + a.bit_length() + slack)
            elif (nlev > 1 or not da & 7) and \
                    not a & ((1 << (up_guard + (a.bit_length() >> 2))) - 1):
                # raise the base only when it trims a good share of the span
                low = (a & -a).bit_length() - 1
                s = (ba + low - w - 1) // step * step - ba
                a >>= s
                p >>= s
                ba += s
                oa, ta = grid.window(ba, ba + a.bit_length() + slack)
            ca = a
            pa = p
            la = BIT_FIX + BIT_BIT * (a.bit_length() + w)
            k = a.bit_count()
            if (SET_FIX + SET_CELL * k) * HYST < la:
                ma = False
                ca = grid.to_cells(a, ba)
                pa = grid.to_cells(p, ba) if p else set()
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
