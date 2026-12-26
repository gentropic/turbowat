"""Interrupted and competing output of sort -o and uniq IN OUT. Linux only.

    python3 tests/output09.py TWMAKE

The final copy is made to fail for real: the program's file size limit is
lowered from outside as soon as it has emptied the target.
"""
import os
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 60


def scratch(home):
    return [x for x in home.iterdir() if x.name.startswith('.twbox')]


def await_that(process, ready):
    """Whether ready() became true while the process was still running."""
    end = time.monotonic() + LIMIT
    while process.poll() is None:
        if ready():
            return True
        assert time.monotonic() < end
    return False


def failed_copy(app, args, home, lines, want):
    target = home/'t'
    target.write_bytes(lines)
    p = subprocess.Popen([app, *args], cwd=home, stderr=subprocess.PIPE, restore_signals=False,
                         preexec_fn=lambda: signal.signal(signal.SIGXFSZ, signal.SIG_IGN))
    emptied = await_that(p, lambda: target.stat().st_size != len(lines))
    try:
        resource.prlimit(p.pid, resource.RLIMIT_FSIZE, (len(lines)//3,)*2)
    except ProcessLookupError:
        emptied = False
    err = p.communicate(timeout=LIMIT)[1]
    if p.returncode == 0 or not emptied:
        # The copy won the race, so it must be complete.
        assert p.returncode == 0 and target.read_bytes() == want and not scratch(home), err
        return False
    kept, = scratch(home)
    assert p.returncode == 1 and kept.read_bytes() == want and kept.stat().st_mode & 0o777 == 0o600
    assert kept.name.encode() + b': complete result kept here\n' in err and b't: output error\n' in err, err
    return True


def main(tool):
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        apps = {n: temp/n for n in ('sort', 'uniq')}
        for n, path in apps.items():
            subprocess.run([tool, '--make', path, ROOT/f'src/{n}.tw'], check=True, timeout=60)
        homes = iter(range(10**6))

        def fresh():
            home = temp/f'home-{next(homes)}'
            home.mkdir()
            return home
        lines = b''.join(b'%08d\n' % i for i in range(3000000, 0, -1))
        ordered = b''.join(b'%08d\n' % i for i in range(1, 3000001))
        for app, args, want in (('sort', ['-o', 't', 't'], ordered), ('uniq', ['t', 't'], lines)):
            failures = sum(failed_copy(apps[app], args, fresh(), lines, want) for _ in range(4))
            assert failures, 'the final copy never failed'
            print(app, failures, 'of 4 final copies failed and kept the result')
        # Killed while the temporary file is being written.
        home = fresh()
        (home/'t').write_bytes(lines)
        p = subprocess.Popen([apps['sort'], '-o', 't', 't'], cwd=home)
        reached = await_that(p, lambda: scratch(home))
        # Look at the target before the process can go on to replace it.
        p.send_signal(signal.SIGSTOP)
        early = (home/'t').stat().st_size == len(lines) and bool(scratch(home))
        p.kill()
        p.wait(LIMIT)
        assert reached and early and (home/'t').read_bytes() == lines
        # The abandoned name is avoided and left alone.
        left, = scratch(home)
        size = left.stat().st_size
        subprocess.run([apps['sort'], '-o', 't', 't'], cwd=home, check=True, timeout=LIMIT)
        assert (home/'t').read_bytes() == ordered and scratch(home) == [left] and left.stat().st_size == size
        # Different files in one directory at the same time.
        for _ in range(20):
            home = fresh()
            for i in range(8):
                (home/f't{i}').write_bytes(b'%d\nb\na\n' % i)
            running = [subprocess.Popen([apps['sort'], '-o', f't{i}', f't{i}'], cwd=home) for i in range(8)]
            assert [p.wait(LIMIT) for p in running] == [0]*8
            assert [(home/f't{i}').read_bytes() for i in range(8)] == [b'%d\na\nb\n' % i for i in range(8)]
            assert not scratch(home)
        # Every two-digit name taken, one of them by a link.
        home = fresh()
        (home/'victim').write_bytes(b'v')
        (home/'t').write_bytes(b'b\na\n')
        (home/'.twbox-00').symlink_to('victim')
        for i in range(1, 100):
            (home/f'.twbox-{i:02}').write_bytes(b'keep')
        got = subprocess.run([apps['sort'], '-o', 't', 't'], cwd=home, capture_output=True, timeout=LIMIT)
        assert (home/'victim').read_bytes() == b'v' and len(scratch(home)) == 100
        assert (home/'t').read_bytes() == (b'a\nb\n' if got.returncode == 0 else b'b\na\n')
        assert all((home/f'.twbox-{i:02}').read_bytes() == b'keep' for i in range(1, 100))
    print('interrupted and competing output passed')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
