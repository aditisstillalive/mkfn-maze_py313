"""Independent checker: plain BFS over (row, col) with explicit bounds.

usage: python3.13 tools/ref.py <file.in>   -> prints one answer per maze
"""
import sys
from collections import deque


def bfs(rows):
    R, C = len(rows), len(rows[0])
    assert all(len(r) == C for r in rows)
    for r in range(R):
        for c in range(C):
            if rows[r][c] == 'S':
                sr, sc = r, c
            elif rows[r][c] == 'E':
                er, ec = r, c
    dist = [[-1] * C for _ in range(R)]
    dist[sr][sc] = 0
    q = deque([(sr, sc)])
    while q:
        r, c = q.popleft()
        if (r, c) == (er, ec):
            return dist[r][c]
        for nr, nc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
            if 0 <= nr < R and 0 <= nc < C and rows[nr][nc] != '#' and dist[nr][nc] < 0:
                dist[nr][nc] = dist[r][c] + 1
                q.append((nr, nc))
    return -1


def main():
    text = open(sys.argv[1]).read()
    assert text.endswith('\n') and '\r' not in text
    for block in text[:-1].split('\n\n'):
        print(bfs(block.split('\n')))


if __name__ == '__main__':
    main()
