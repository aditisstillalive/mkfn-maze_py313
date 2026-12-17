"""Run an entry like the grader (python3.13 -P -s main.py, one case per run),
check every answer against <dir>/<id>.out, and report child CPU per case.

usage: python3.13 tools/bench.py <main.py> <dir-with-.in-and-.out> [repeats]
"""
import os
import resource
import shutil
import subprocess
import sys
import tempfile


def run(entry, inp):
    with tempfile.TemporaryDirectory() as ind, tempfile.TemporaryDirectory() as outd:
        shutil.copy(inp, ind)
        env = dict(os.environ, MAKEFUN_INPUT_DIR=ind, MAKEFUN_OUTPUT_DIR=outd)
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        subprocess.run(['python3.13', '-P', '-s', entry], env=env, check=True, cwd='/')
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (after.ru_utime - before.ru_utime) + (after.ru_stime - before.ru_stime)
        name = os.path.basename(inp)[:-3] + '.out'
        return open(os.path.join(outd, name)).read(), cpu


def main():
    entry, d = os.path.abspath(sys.argv[1]), sys.argv[2]
    reps = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    total = 0.0
    ok = True
    for f in sorted(os.listdir(d)):
        if not f.endswith('.in'):
            continue
        want = open(os.path.join(d, f[:-3] + '.out')).read().split()
        times = []
        for _ in range(reps):
            got, cpu = run(entry, os.path.join(d, f))
            times.append(cpu)
            if got.split() != want or not got.endswith('\n') and got.count('\n') != len(want) - 1:
                ok = False
                print('WRONG', f, [(i, a, b) for i, (a, b) in enumerate(zip(got.split(), want)) if a != b][:5])
        med = sorted(times)[len(times) // 2]
        total += med
        print(f'{f:24s} {med * 1000:8.1f} ms')
    print(f'{"TOTAL":24s} {total * 1000:8.1f} ms  {"ALL OK" if ok else "FAILURES"}')


if __name__ == '__main__':
    main()
