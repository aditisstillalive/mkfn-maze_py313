"""Generate test packs shaped like the hidden-test categories in RULES.

usage: python3.13 tools/gen.py <outdir> [seed]
writes <outdir>/<name>.in for each category; answers come from tools/ref.py.
"""
import os
import random
import sys

TOTAL = 320_000  # cells per test, the RULES bound


def grid(R, C, ch='.'):
    return [[ch] * C for _ in range(R)]


def put_far(g, rng, opposite=True):
    """S near one corner, E near the opposite one, on open cells."""
    R, C = len(g), len(g[0])
    opens = [(r, c) for r in range(R) for c in range(C) if g[r][c] == '.']
    if len(opens) < 2:
        g[0][0], g[R - 1][C - 1] = 'S', 'E'
        return
    a = min(opens, key=lambda p: p[0] + p[1] + rng.random())
    b = max(opens, key=lambda p: p[0] + p[1] + rng.random())
    if a == b:
        b = opens[-1] if opens[-1] != a else opens[0]
    g[a[0]][a[1]] = 'S'
    g[b[0]][b[1]] = 'E'


def put_random(g, rng):
    R, C = len(g), len(g[0])
    opens = [(r, c) for r in range(R) for c in range(C) if g[r][c] == '.']
    a, b = rng.sample(opens, 2)
    g[a[0]][a[1]] = 'S'
    g[b[0]][b[1]] = 'E'


def random_walls(R, C, p, rng, border=False):
    g = [['#' if rng.random() < p else '.' for _ in range(C)] for _ in range(R)]
    if border:
        add_border(g)
    return g


def add_border(g):
    R, C = len(g), len(g[0])
    for c in range(C):
        g[0][c] = g[R - 1][c] = '#'
    for r in range(R):
        g[r][0] = g[r][C - 1] = '#'


def perfect(R, C, rng, loops=0.0, border=True):
    """Rooms on odd cells, walls between; randomized DFS; optionally open extra walls."""
    g = grid(R, C, '#')
    rr, cc = (R - 1) // 2, (C - 1) // 2
    if rr < 1 or cc < 1:
        return grid(R, C)
    seen = [[False] * cc for _ in range(rr)]
    stack = [(0, 0)]
    seen[0][0] = True
    g[1][1] = '.'
    while stack:
        r, c = stack[-1]
        nb = [(r + dr, c + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= r + dr < rr and 0 <= c + dc < cc and not seen[r + dr][c + dc]]
        if not nb:
            stack.pop()
            continue
        nr, nc = rng.choice(nb)
        seen[nr][nc] = True
        g[2 * nr + 1][2 * nc + 1] = '.'
        g[r + nr + 1][c + nc + 1] = '.'
        stack.append((nr, nc))
    if loops:
        for r in range(1, R - 1):
            for c in range(1, C - 1):
                if g[r][c] == '#' and (r + c) % 2 == 1 and rng.random() < loops:
                    g[r][c] = '.'
    if not border:
        g = [row[1:-1] for row in g[1:-1]]
    return g


def serpentine(R, C, width, rng):
    """Horizontal corridors `width` tall separated by wall rows with alternating gaps."""
    g = grid(R, C)
    r = width
    k = 0
    while r < R:
        for c in range(C):
            g[r][c] = '#'
        gap = C - 1 if k % 2 == 0 else 0
        for d in range(min(width, C)):
            g[r][abs(gap - d)] = '.'
        r += width + 1
        k += 1
    g[0][0] = 'S'
    # E at the far end of the last corridor
    last = R - 1
    while g[last][0] == '#':
        last -= 1
    g[last][C - 1 if k % 2 == 0 else 0] = 'E'
    return g


def rooms(R, C, size, rng):
    g = grid(R, C)
    for r in range(0, R, size + 1):
        for c in range(C):
            g[r][c] = '#'
    for c in range(0, C, size + 1):
        for r in range(R):
            g[r][c] = '#'
    # doors
    for r in range(size + 1, R - 1, size + 1):
        for c0 in range(1, C, size + 1):
            for _ in range(rng.randint(1, 3)):
                c = c0 + rng.randrange(size)
                if c < C:
                    g[r][c] = '.'
    for c in range(size + 1, C - 1, size + 1):
        for r0 in range(1, R, size + 1):
            for _ in range(rng.randint(1, 3)):
                r = r0 + rng.randrange(size)
                if r < R:
                    g[r][c] = '.'
    return g


def pillars(R, C, extra, rng):
    g = grid(R, C)
    for r in range(1, R, 2):
        for c in range(1, C, 2):
            g[r][c] = '#'
    for _ in range(extra):
        g[rng.randrange(R)][rng.randrange(C)] = '#'
    return g


def wall_line(R, C, rng, gap=False, stair=False):
    g = random_walls(R, C, 0.2, rng)
    col = C // 2
    r0 = 0
    cells = []
    for r in range(R):
        if stair and r % 3 == 0 and r:
            col += 1
            cells.append((r, col - 1))
        cells.append((r, min(col, C - 1)))
    for r, c in cells:
        g[r][c] = '#'
    if gap:
        r, c = cells[rng.randrange(len(cells))]
        g[r][c] = '.'
        if c > 0: g[r][c - 1] = '.'
        if c + 1 < C: g[r][c + 1] = '.'
    g[R // 3][1] = 'S'
    g[2 * R // 3][C - 2] = 'E'
    return g


def diagonal(R, C, rng):
    g = random_walls(R, C, 0.1, rng)
    n = min(R, C)
    for i in range(n):
        g[i][n - 1 - i] = '#'
        # clear the orthogonal neighbours so only corners touch
    for i in range(n):
        for (r, c) in ((i, n - i), (i + 1, n - 1 - i)):
            if 0 <= r < R and 0 <= c < C and g[r][c] == '#' and not (c == n - 1 - r):
                g[r][c] = '.'
    g[0][0] = 'S'
    g[n - 1][n - 1] = 'E'
    return g


def boxed_e(R, C, rng, door):
    g = random_walls(R, C, 0.15, rng)
    r0, c0, h, w = R // 2, C // 2, max(3, R // 5), max(3, C // 5)
    for r in range(r0, r0 + h):
        for c in range(c0, c0 + w):
            if r < R and c < C:
                edge = r in (r0, r0 + h - 1) or c in (c0, c0 + w - 1)
                g[r][c] = '#' if edge else '.'
    if door:
        g[r0][c0 + w // 2] = '.'
    g[r0 + h // 2][c0 + w // 2] = 'E'
    g[0][0] = 'S'
    return g


def cup(R, C, rng):
    g = random_walls(R, C, 0.15, rng)
    sr, sc = R // 4, C // 2
    for c in range(sc - 2, sc + 3):
        g[sr + 2][c] = '#'
    for r in range(sr - 2, sr + 3):
        g[r][sc - 2] = g[r][sc + 2] = '#'
    for r in range(sr - 1, sr + 2):
        for c in range(sc - 1, sc + 2):
            g[r][c] = '.'
    g[sr][sc] = 'S'
    g[sr + 5][sc] = 'E'
    return g


def edge_pair(R, C, rng, kind):
    g = random_walls(R, C, rng.uniform(0.05, 0.25), rng)
    if kind == 0:
        a, b = (0, 0), (0, C - 1)
    elif kind == 1:
        a, b = (0, C - 1), (R - 1, C - 1)
    else:
        a, b = (R // 2, C - 1), (R // 2 + 1, 0)
    g[a[0]][a[1]] = 'S'
    g[b[0]][b[1]] = 'E'
    return g


def text(mazes):
    return '\n'.join('\n'.join(''.join(r) for r in g) + '\n' for g in mazes)


def dims(cells, rng, aspect=(0.3, 3.0)):
    a = rng.uniform(*aspect)
    R = max(1, min(1900, int((cells * a) ** 0.5)))
    C = max(2, min(1900, cells // R))
    return R, C


def packs(rng):
    P = {}

    def far(g):
        put_far(g, rng)
        return g

    m = [edge_pair(*dims(rng.randint(20_000, 60_000), rng), rng, k % 3) for k in range(5)] + [cup(300, 300, rng)]
    P['edges'] = m
    P['corridors'] = [serpentine(1500, 200, 1, rng), serpentine(500, 300, 3, rng),
                      serpentine(200, 200, 2, rng), [list('S..#...E'), list('.#.....#'), list('....#...')]]
    P['looped'] = [far(perfect(*dims(n, rng), rng, loops=rng.uniform(0.05, 0.3))) for n in (2000, 30_000, 80_000, 150_000)]
    P['manypaths'] = [far(rooms(*dims(80_000, rng), 5, rng)), far(pillars(*dims(80_000, rng), 0, rng)),
                      far(grid(*dims(80_000, rng))), far(rooms(*dims(60_000, rng), 3, rng))]
    small = []
    for _ in range(13):
        R, C = rng.randint(1, 15), rng.randint(1, 15)
        if R * C < 2:
            C = 2
        g = random_walls(R, C, rng.uniform(0, 0.4), rng, border=rng.random() < 0.3 and R > 3 and C > 3)
        opens = sum(row.count('.') for row in g)
        if opens < 2:
            g = grid(R, C)
        put_random(g, rng)
        small.append(g)
    small.append(far(random_walls(560, 560, 0.37, rng)))
    P['small'] = small
    P['mixed'] = [far(random_walls(*dims(60_000, rng), 0.25, rng)), far(perfect(301, 201, rng)),
                  far(perfect(251, 251, rng, loops=0.1)), far(grid(10_000, 2)),
                  far(random_walls(*dims(40_000, rng), 0.45, rng))]
    P['nopath'] = [wall_line(300, 300, rng), wall_line(300, 200, rng, stair=True), diagonal(250, 250, rng),
                   far(random_walls(*dims(60_000, rng), 0.55, rng)), wall_line(250, 250, rng, gap=True),
                   boxed_e(250, 250, rng, True), boxed_e(150, 150, rng, False)]
    P['open'] = [far(grid(*dims(120_000, rng))), far(random_walls(*dims(100_000, rng), 0.015, rng)),
                 far(pillars(*dims(90_000, rng), 300, rng))]
    P['perfect'] = [far(perfect(*dims(n, rng), rng, border=bool(i % 2))) for i, n in enumerate((300, 5000, 300_000))]
    P['random'] = [far(random_walls(*dims(n, rng), rng.uniform(0.12, 0.35), rng)) for n in (500, 20_000, 80_000, 200_000)]
    P['longcorr'] = [serpentine(1900, 160, 1, rng)]
    return P


def main():
    out = sys.argv[1]
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    for name, mazes in packs(rng).items():
        cells = sum(len(g) * len(g[0]) for g in mazes)
        with open(os.path.join(out, name + '.in'), 'w') as f:
            f.write(text(mazes))
        print(name, len(mazes), cells)


if __name__ == '__main__':
    main()
