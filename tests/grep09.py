"""Compare edition 0.9 grep with a reference on generated expressions.

    python tests/grep09.py TWMAKE [--gnu] [--cases N]

Each case draws a syntax tree and prints it as a basic and an extended
expression. The tree also yields its own matcher, a function from the start
positions in a line to the possible ends. That stays polynomial where
Python's re is exponential, and no translation is trusted. --gnu
also asks the host's grep in the C locale. Uses the standard library alone.
"""
import argparse, os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CLASSES = {name: {c for c in range(128) if test(c)} for name, test in {
    'digit': lambda c: chr(c).isdigit(), 'alpha': lambda c: chr(c).isalpha(), 'alnum': lambda c: chr(c).isalnum(),
    'upper': lambda c: chr(c).isupper(), 'lower': lambda c: chr(c).islower(), 'space': lambda c: c == 32 or 9 <= c <= 13,
    'blank': lambda c: c in (9, 32), 'cntrl': lambda c: c < 32 or c == 127, 'print': lambda c: 32 <= c < 127,
    'graph': lambda c: 32 < c < 127, 'punct': lambda c: 32 < c < 127 and not chr(c).isalnum(),
    'xdigit': lambda c: chr(c) in '0123456789abcdefABCDEF'}.items()}
SPECIAL = '.[]*^$\\/+?{}()|'


def one(members):
    return lambda line, starts: {i+1 for i in starts if i < len(line) and line[i] in members}


def sequence(matchers):
    def match(line, at):
        for m in matchers:
            at = m(line, at)
        return at
    return match


def either(matchers):
    return lambda line, at: set().union(*(m(line, at) for m in matchers))


def repeat(m, least, most):
    def match(line, at):
        for _ in range(least):
            at = m(line, at)
        seen, count = set(at), least
        while at and (most is None or count < most):
            at = m(line, at) - seen
            seen |= at
            count += 1
        return seen
    return match


def literal(rng):
    c = rng.choice('aaabbbcc1 -' + SPECIAL)
    return '\\' + c if c in '.[*^$\\' else c, '\\' + c if c in SPECIAL else c, one({ord(c)})


def brackets(rng):
    text, members = '', set()
    if rng.random() < .2:
        text, members = ']', {ord(']')}
    for _ in range(rng.randint(1, 3)):
        kind = rng.random()
        if kind < .3:
            name = rng.choice(list(CLASSES))
            text, members = text + f'[:{name}:]', members | CLASSES[name]
        elif kind < .6:
            a, b = sorted(rng.choices('abc123', k=2))
            text, members = text + f'{a}-{b}', members | set(range(ord(a), ord(b)+1))
        else:
            c = rng.choice('abc1.*\\$')
            text, members = text + c, members | {ord(c)}
    if rng.random() < .15:
        text, members = text + '-', members | {ord('-')}
    if rng.random() < .3:
        return (f'[^{text}]',)*2 + (one(set(range(256)) - members),)
    return (f'[{text}]',)*2 + (one(members),)


def item(rng, depth):
    """One item as (basic, extended, matcher). basic is None if inexpressible."""
    kind = rng.random()
    if kind < .55:
        return literal(rng)
    if kind < .67:
        return '.', '.', one(range(256))
    if kind < .8 or depth == 0:
        return brackets(rng)
    b, e, m = choice(rng, depth-1)
    return None if b is None else rf'\({b}\)', f'({e})', m


def branch(rng, depth):
    parts = []
    if rng.random() < .15:
        parts.append(('^', '^', lambda line, at: at & {0}))
    for _ in range(rng.randint(1, 4)):
        b, e, m = item(rng, depth)
        kind = rng.random()
        if kind < .2:
            b, e, m = b and b + '*', e + '*', repeat(m, 0, None)
        elif kind < .3:
            sign = rng.choice('+?')
            b, e, m = None, e + sign, repeat(m, 1, None) if sign == '+' else repeat(m, 0, 1)
        elif kind < .42:
            lo, extra = rng.randint(0, 3), rng.randint(0, 2)
            text, hi = rng.choice([(f'{lo}', lo), (f'{lo},', None), (f'{lo},{lo+extra}', lo+extra)])
            b, e, m = b and rf'{b}\{{{text}\}}', f'{e}{{{text}}}', repeat(m, lo, hi)
        parts.append((b, e, m))
    if rng.random() < .15:
        parts.append(('$', '$', lambda line, at: at & {len(line)}))
    basic = None if any(b is None for b, _, _ in parts) else ''.join(b for b, _, _ in parts)
    return basic, ''.join(e for _, e, _ in parts), sequence([m for _, _, m in parts])


def choice(rng, depth):
    parts = [branch(rng, depth) for _ in range(rng.choice([1, 1, 2, 3]))]
    return parts[0][0] if len(parts) == 1 else None, '|'.join(e for _, e, _ in parts), either([m for _, _, m in parts])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('twmake', type=Path)
    parser.add_argument('--gnu', action='store_true')
    parser.add_argument('--cases', type=int, default=600)
    args = parser.parse_args()
    rng = random.Random(9)
    env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'PATH': ''}
    lines = [''.join(rng.choices('aaabbbcc1 -' + SPECIAL, k=rng.randint(0, 9))).encode() for _ in range(150)]
    lines += [b'', b'\0', b'\xff\xe9', b'a\0b', b'\ta', b'A~B', b'abc'*40, bytes(range(11, 256)), b'\r']
    data = b'\n'.join(lines) + b'\n'
    cases = []
    for _ in range(args.cases):
        basic, extended, match = choice(rng, 2)
        want = b''.join(b'%d:%s\n' % (i, x) for i, x in enumerate(lines, 1) if match(x, set(range(len(x)+1))))
        cases.append((['-nE', '--', extended], want))
        if basic is not None:
            cases.append((['-n', '--', basic], want))
    with tempfile.TemporaryDirectory() as temp:
        grep = Path(temp)/'grep.exe'
        subprocess.run([args.twmake.resolve(), '--make', grep, 'src/grep.tw'], cwd=ROOT, env=env, check=True)

        def run(command, options, stdin=data, **kw):
            p = subprocess.run([command, *options], input=stdin, capture_output=True, timeout=60, **kw)
            return p.returncode, p.stdout, p.stderr

        def check(case):
            options, want = case
            expected = (0 if want else 1, want, b'')
            wrong = [('grep', options)] if run(grep, options, env=env) != expected else []
            if args.gnu and run('grep', ['-a', *options], env={**os.environ, 'LC_ALL': 'C'})[:2] != expected[:2]:
                wrong.append(('GNU', options))
            return wrong
        with ThreadPoolExecutor(8) as pool:
            wrong = [w for ws in pool.map(check, cases) for w in ws]
        assert not wrong, (len(wrong), wrong[:8])

        # Undefined, malformed and unsupported expressions are refused.
        refused = (2, b'', b'twbox: invalid or unsupported pattern\n')
        nested = lambda n: '('*n + 'a' + ')'*n
        bad = ['a(', 'a)', '(', '()', '(a|)', '|a', 'a|', 'a||b', '*a', '+', '(*a)', 'a**', 'a+?', 'a{2}{3}', '^*', 'a{',
               'a{x}', 'a{2', 'a{3,2}', 'a{256}', 'a{,2}', '[', '[]', '[^]', '[a', '[b-a]', '[[:nope:]]', '[[.a.]]',
               '[[=a=]]', '[[:alpha:]-z]', '\\', '\\d', '\\1', '(a)\\1', '\\<a', 'a\\', '(a{255}){3}', nested(33)]
        for pattern in bad:
            assert run(grep, ['-E', '--', pattern], env=env) == refused, pattern
        for pattern in ['\\(', '\\(a', 'a\\)', '\\(\\)', 'a\\{2', 'a\\{x\\}', 'a\\|b', 'a\\+', 'a\\?', '\\(a\\)\\1', '\\w', '[', '\\']:
            assert run(grep, ['--', pattern], env=env) == refused, pattern
        assert run(grep, ['-EF', 'a'], env=env)[0] == 2
        # Position decides what is special in a basic expression.
        for pattern, text in [('*a', '*a'), ('^*a', '*a'), ('a^b', 'a^b'), ('a$b', 'a$b'), ('\\(*a\\)', '*a'),
                              ('a+b?', 'a+b?'), ('a{2}', 'a{2}'), ('x(y|z)', 'x(y|z)'), ('^^a', '^a'), ('a$$', 'a$')]:
            assert run(grep, ['--', pattern], text.encode(), env=env) == (0, text.encode() + b'\n', b''), pattern
        # Limits, and patterns that are exponential for a backtracking matcher.
        assert run(grep, ['-cE', nested(32)], b'a', env=env)[1] == b'1\n'
        assert run(grep, ['-E', '.'*1025], env=env) == refused
        assert run(grep, ['-cE', '(a*)*(a|aa)*b'], b'a'*200000, env=env)[1] == b'0\n'
        # More distinct states than the table holds, on both sides of a reset.
        text = ''.join(rng.choices('ab', k=40000))
        rows = [text[i:i+80] for i in range(0, len(text), 80)]
        want = sum(bool(re.search('a.{11}b.{3}a$', r)) for r in rows)
        got = run(grep, ['-cE', 'a.{11}b.{3}a$'], '\n'.join(rows).encode(), env=env)
        assert got[1] == b'%d\n' % want and 0 < want < len(rows), (got, want)
    print(f'{len(cases)} generated expressions passed on {sys.platform}' + (', GNU grep agrees' if args.gnu else ''))


if __name__ == '__main__':
    main()
