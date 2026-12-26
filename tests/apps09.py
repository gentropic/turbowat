"""Exercise the native edition 0.9 wc and cat on the current host.

    python tests/apps09.py TWMAKE

Builds both programs with the given native TWMAKE and an empty PATH, then
compares stdout bytes, stderr and status with expectations computed here.
Uses the standard library alone so the same file runs on Windows and Linux.
"""
import codecs, os, random, subprocess, sys, tempfile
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


def main(tool):
    rng = random.Random(9)
    env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'PATH': ''}
    checked = 0
    with tempfile.TemporaryDirectory() as temp:
        temp = Path(temp)
        apps = {}
        for name in ('wc', 'cat'):
            apps[name] = temp/(name + '.exe')
            subprocess.run([tool, '--make', apps[name], ROOT/f'src/{name}.tw'],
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
        for app in apps:
            check(app, ['', 'plain'] if app == 'cat' else ['-l', ''],
                  (1, files['plain'] if app == 'cat' else b'', bad('')))
            check(app, ['.'], (1, b'', bad('.')))
    print(f'{checked} native wc and cat cases passed on {sys.platform}')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
