"""Time the native edition 0.9 stream programs on the current host.

    python tests/bench09.py TWMAKE [OTHER_TWMAKE] [--runs N] [--source DIR]

Builds this tree's programs with each compiler and runs them in turn on the
same generated inputs, so a compiler change can be compared like for like.
Use --source for a tree both compilers accept, when the older one rejects
the current programs. DIR holds the src directory.
Every output is checked against an expectation computed here. Prints the
minimum, median and maximum in seconds. Differences smaller than the spread
between runs mean nothing. Uses the standard library alone.
"""
import argparse, os, random, re, statistics, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inputs():
    rng = random.Random(2)
    lines = [bytes(rng.choices(b'abcdefghijklmnop', k=30)) for _ in range(500000)]
    shuffled = b'\n'.join(lines) + b'\n'
    ordered = b'\n'.join(sorted(lines)) + b'\n'
    return {'shuffled': shuffled, 'sorted': ordered, 'one': b'x'*16000000,
            'utf8': 'h\u00e9 \u6f22\U0001f600\n'.encode()*1000000}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('twmake', nargs='+', type=Path)
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--source', type=Path, default=ROOT)
    args = parser.parse_args()
    data = inputs()
    n = len(data['one'])
    cases = [  # name, program, options, input, expected stdout
        ('sort shuffled lines', 'sort', [], 'shuffled', data['sorted']),
        ('sort sorted lines', 'sort', [], 'sorted', data['sorted']),
        ('sort one long line', 'sort', [], 'one', data['one'] + b'\n'),
        ('cat', 'cat', [], 'one', data['one']),
        ('wc', 'wc', [], 'shuffled', b'%7d %7d %7d\n' % (500000, 500000, len(data['shuffled']))),
        ('wc -m ASCII', 'wc', ['-m'], 'one', b'%d\n' % n),
        ('wc -m multibyte', 'wc', ['-m'], 'utf8', b'%d\n' % len(data['utf8'].decode())),
        ('grep -c', 'grep', ['-c', 'abc'], 'shuffled',
         b'%d\n' % sum(b'abc' in x for x in data['shuffled'].splitlines())),
        ('grep -n', 'grep', ['-n', 'a'], 'shuffled', b''.join(
            b'%d:%s' % (i, x) for i, x in enumerate(data['shuffled'].splitlines(True), 1) if b'a' in x)),
        ('uniq -c', 'uniq', ['-c'], 'shuffled', b''.join(b'      1 ' + x for x in data['shuffled'].splitlines(True))),
        ('cut -c', 'cut', ['-c', '5-14'], 'shuffled', b''.join(x[4:14] + b'\n' for x in data['shuffled'].splitlines())),
        ('cut -f', 'cut', ['-da', '-f2'], 'shuffled', b''.join(
            (x.split(b'a')[1] if b'a' in x else x) + b'\n' for x in data['shuffled'].splitlines())),
        ('tail', 'tail', [], 'shuffled', b''.join(data['shuffled'].splitlines(True)[-10:])),
        ('grep -cE', 'grep', ['-cE', '(ab|cd)+e.*[m-p]$'], 'shuffled',
         b'%d\n' % sum(bool(re.search(b'(ab|cd)+e.*[m-p]$', x)) for x in data['shuffled'].splitlines())),
    ]
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        for name, value in data.items():
            (temp/name).write_bytes(value)
        for i, tool in enumerate(args.twmake):
            for app in ('wc', 'cat', 'sort', 'grep', 'tail', 'uniq', 'cut'):
                subprocess.run([tool.resolve(), '--make', temp/f'{app}{i}.exe', f'src/{app}.tw'],
                               cwd=args.source, check=True, stdout=subprocess.DEVNULL)
        print(f'{sys.platform}, {args.runs} runs, seconds: min / median / max')
        for i, tool in enumerate(args.twmake):
            print(f'  [{i}] {tool}')
        for label, app, options, source, want in cases:
            times = [[] for _ in args.twmake]
            for _ in range(args.runs):
                for i in range(len(args.twmake)):
                    with open(temp/source, 'rb') as stdin, open(temp/'out', 'wb') as stdout:
                        start = time.perf_counter()
                        subprocess.run([temp/f'{app}{i}.exe', *options], stdin=stdin,
                                       stdout=stdout, check=True)
                        times[i].append(time.perf_counter() - start)
                    if (temp/'out').read_bytes() != want:
                        sys.exit(f'{label}: wrong output from {args.twmake[i]}')
            for i, t in enumerate(times):
                print(f'{label:20} [{i}] {min(t):.3f} / {statistics.median(t):.3f} / {max(t):.3f}')


if __name__ == '__main__':
    main()
