"""Exercise the native edition 0.9 wc, cat, sort and grep on the current host.

    python tests/apps09.py TWMAKE

Builds the programs with the given native TWMAKE and an empty PATH, then
compares stdout bytes, stderr and status with expectations computed here.
Uses the standard library alone so the same file runs on Windows and Linux.
"""
import codecs, os, random, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = b' \t\n\v\f\r'
USAGE = b'twbox: invalid arguments\n'


def counts(data, columns):
    words = sum(bool(w) for w in data.translate(
        bytes(32 if b in SPACE else b for b in range(256))).split(b' '))
    value = dict(l=data.count(b'\n'), w=words, c=len(data))
    if 'm' in columns:
        value['m'] = len(codecs.decode(data, 'utf-8', 'strict'))
    return [value[c] for c in 'lwmc' if c in columns]


def bad(name, reason='input error'):
    return b'twbox: ' + (name.encode() + b': ' if name is not None else b'') + reason.encode() + b'\n'


def wc(columns, operands, files, stdin):
    """Expected result, from the behaviour in docs/TWBOX.md."""
    names = operands or [None]
    many = len(names) > 1
    width = 7 if many or (not operands and len(columns) > 1) else 0
    total, out, err, status = [0]*len(columns), b'', b'', 0
    def row(values, name):
        text = ' '.join(str(v).rjust(width) for v in values)
        return (text + (' ' + name if name else '') + '\n').encode()
    for name in names:
        if name in (None, '-'):
            data, stdin = stdin, b''
        else:
            data = files.get(name)
        if data is None:
            err, status = err + bad(name), 1
            continue
        try:
            values = counts(data, columns)
        except UnicodeDecodeError:
            err, status = err + bad(name, 'invalid UTF-8'), 1
            continue
        out += row(values, name)
        total = [a+b for a, b in zip(total, values)]
    if many:
        out += row(total, 'total')
    return status, out, err


def ordered(parts, options=''):
    """Expected sort output. Each input ends its own last line."""
    lines = [line for data in parts for line in (data[:-1] if data[-1:] == b'\n' else data).split(b'\n') if data]
    if 'u' in options:
        lines = set(lines)
    return b''.join(line + b'\n' for line in sorted(lines, reverse='r' in options))


def limited(temp, app, pages):
    """A source tree whose program may only grow to the given page count."""
    tree = temp/f'limited-{app}'
    (tree/'libwat').mkdir(parents=True)
    for name in ('messages.tw', 'libwat/blocks.tw', 'libwat/stdio.tw'):
        shutil.copyfile(ROOT/'src'/name, tree/name)
    text = (ROOT/f'src/{app}.tw').read_text(encoding='utf-8')
    assert text.count(' 16384\n') == 1
    (tree/f'{app}.tw').write_text(text.replace(' 16384\n', f' {pages}\n'), encoding='utf-8', newline='\n')
    return tree/f'{app}.tw'


def grep(options, pattern, operands, files, stdin):
    """Expected grep result. Any failed input makes the status 2."""
    names, out, err, found = operands or [None], b'', b'', False
    for name in names:
        if name in (None, '-'):
            data, stdin = stdin, b''
        else:
            data = files.get(name)
        if data is None:
            err += bad(name)
            continue
        prefix = b''
        if len(names) > 1:
            prefix = (b'(standard input)' if name == '-' else name.encode()) + b':'
        lines = (data[:-1] if data[-1:] == b'\n' else data).split(b'\n') if data else []
        chosen = [(i, line) for i, line in enumerate(lines, 1) if (pattern in line) != ('v' in options)]
        found = found or bool(chosen)
        if 'q' in options:
            if found:
                return 0, b'', err
        elif 'c' in options:
            out += prefix + b'%d\n' % len(chosen)
        else:
            for i, line in chosen:
                out += prefix + (b'%d:' % i if 'n' in options else b'') + line + b'\n'
    return (2 if err else 0 if found else 1), out, err


def main(tool):
    rng = random.Random(9)
    env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'PATH': ''}
    checked = 0
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        apps = {}
        for name in ('wc', 'cat', 'sort', 'grep', 'limited', 'limited-grep'):
            apps[name] = temp/(name + '.exe')
            entry = ROOT/f'src/{name}.tw'
            if name.startswith('limited'):
                entry = limited(temp, 'grep' if name.endswith('grep') else 'sort', 8)
            subprocess.run([tool, '--make', apps[name], entry],
                           cwd=ROOT, env=env, check=True, timeout=60)
        text = 'h\u00e9llo \u6f22\u5b57 \U0001f600\n'.encode()
        files = {
            'empty': b'', 'plain': b'one two\nthree\n', 'tail': b'no newline', 'only spaces': b' \t\v\f\r ',
            'binary': bytes(range(256))*300 + b'\0', 'text': text*900, '-dash': b'x y\n',
            'overlong': b'ok \xc0\x80', 'surrogate': b'\xed\xa0\x80', 'high': b'\xf4\x90\x80\x80',
            'truncated': text*3 + b'\xf0\x9f\x98', 'stray': b'a\x80', 'zeros': b'a\0b c\0',
            'edge': b'a'*4095 + '\u6f22'.encode() + b' ' + b'b'*4095 + b'\n', 'caf\u00e9': b'accent\n',
            'random': rng.randbytes(20000), 'big': b'word '*400000,
        }
        for name, data in files.items():
            (temp/name).write_bytes(data)

        def check(app, args, want, stdin=b''):
            nonlocal checked
            got = subprocess.run([apps[app], *args], input=stdin, capture_output=True,
                                 cwd=temp, env=env, timeout=60)
            assert (got.returncode, got.stdout, got.stderr) == want, (app, args, got, want)
            checked += 1

        for name, data in files.items():
            for columns in ('', 'l', 'w', 'm', 'c', 'lw', 'cl', 'lwmc'):
                chosen = columns or 'lwc'
                option = ['-' + columns] if columns else []
                operand = ['--', name] if name[0] == '-' else [name]
                check('wc', option + operand, wc(chosen, [name], files, b''))
                check('wc', option, wc(chosen, [], files, data), data)
            check('cat', operand, (0, data, b''))
            check('cat', [], (0, data, b''), data)
            for options in ('', 'r', 'u', 'ru'):
                option = ['-' + options] if options else []
                check('sort', option + operand, (0, ordered([data], options), b''))
                check('sort', option, (0, ordered([data], options), b''), data)
        names = ['plain', 'missing', 'overlong', '-', 'text', '-', 'empty']
        for columns in ('l', 'm', 'lwmc', 'lwc'):
            check('wc', ['-' + columns, *names], wc(columns, names, files, b'in put'), b'in put')
        check('wc', ['-l', '-w', 'plain'], wc('lw', ['plain'], files, b''))
        check('wc', ['plain', '-l'], wc('lwc', ['plain', '-l'], files, b''))
        check('cat', ['plain', '-', 'missing', 'tail', '-'],
              (1, files['plain'] + b'mid' + files['tail'], bad('missing')), b'mid')
        for args in (['-x'], ['-lx', 'plain'], ['--lines'], ['---']):
            check('wc', args, (2, b'', USAGE))
            check('cat', args, (2, b'', USAGE))
        check('cat', ['-n', 'plain'], (2, b'', USAGE))
        # Sizes around the block and page boundaries, and runs of odd length.
        for size in (0, 1, 2, 3, 5, 4095, 4096, 4097, 61439, 61440, 61441, 131072):
            data = bytes(rng.choices(b'\0\t\nab\xff', k=size))
            check('sort', [], (0, ordered([data]), b''), data)
        for count in range(18):
            data = b''.join(b'%d\n' % rng.randrange(9) for _ in range(count))
            check('sort', ['-u', '-r'], (0, ordered([data], 'ru'), b''), data)
        parts = [files['tail'], b'in\nput', files['plain'], b'', files['empty']]
        check('sort', ['tail', '-', 'plain', '-', 'empty'], (0, ordered(parts), b''), b'in\nput')
        check('sort', ['plain', '-r'], (1, b'', bad('-r')))
        check('sort', ['plain', 'missing', 'gone'], (1, b'', bad('missing')))
        check('sort', ['-n', 'plain'], (2, b'', USAGE))
        # Eight pages hold seven of raw data: one input is too long to read,
        # the next fits as text but leaves no room for its line tables.
        full = (1, b'', b'twbox: out of memory\n')
        check('limited', [], full, b'x'*600000)
        check('limited', [], full, b'\n'*60000)
        check('limited', [], (0, b'\n'*40000, b''), b'\n'*40000)
        check('limited', [], (0, b'x'*400000 + b'\n', b''), b'x'*400000)
        for name, data in files.items():
            for pattern in ('o', 'word', 'no newline', 'zzz', '\u6f22'):
                for options in ('', 'v', 'n', 'c', 'vn', 'vc', 'q'):
                    option = ['-' + options] if options else []
                    check('grep', [*option, pattern], grep(options, pattern.encode(), [], files, data), data)
        # Matches and line ends on each side of the block boundaries.
        for at in (*range(4090, 4099), 8191, 8192):
            for tail in (b'', b'\n', b'x\nneedle'):
                for lead in (b'.'*at, b'.\n'*(at//2) + b'.'*(at % 2)):
                    data = lead + b'needle' + tail
                    check('grep', ['-n', 'needle'], grep('n', b'needle', [], files, data), data)
        names = ['plain', 'missing', '-', 'tail', '-', 'empty', 'caf\u00e9']
        for options in ('n', 'c', 'v', 'q'):
            check('grep', ['-' + options, 'e', *names], grep(options, b'e', names, files, b'one\ntwo'), b'one\ntwo')
        check('grep', ['two', 'missing', 'plain'], grep('', b'two', ['missing', 'plain'], files, b''))
        check('grep', ['', 'plain'], grep('', b'', ['plain'], files, b''))
        check('grep', ['-F', 'a.*[\\^$', '-'], (0, b'a.*[\\^$\n', b''), b'abc\na.*[\\^$')
        check('grep', ['--', '-dash', '-'], (0, b'a-dash\n', b''), b'a-dash\nb')
        for args in ([], ['-F'], ['-z', 'a'], ['a.c'], ['^a'], ['a*'], ['a\\b'], ['a$'], ['[a'], ['a\nb']):
            check('grep', args, (2, b'', USAGE))
        # Memory follows the longest line, not the input.
        check('limited-grep', ['-c', 'x'], (0, b'500000\n', b''), b'x\n'*500000)
        check('limited-grep', ['-c', 'x'], (2, b'', b'twbox: out of memory\n'), b'x'*600000)
        for app in ('wc', 'cat'):
            check(app, ['', 'plain'] if app == 'cat' else ['-l', ''],
                  (1, files['plain'] if app == 'cat' else b'', bad('')))
            check(app, ['.'], (1, b'', bad('.')))
    print(f'{checked} native wc, cat, sort and grep cases passed on {sys.platform}')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
