"""Exercise the native edition 0.9 stream programs on the current host.

    python tests/apps09.py TWMAKE

Builds the programs with the given native TWMAKE and an empty PATH, then
compares stdout bytes, stderr and status with expectations computed here.
Uses the standard library alone so the same file runs on Windows and Linux.
"""
import codecs, os, random, re, shutil, stat, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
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
    for name in ('messages.tw', 'regex.tw', 'libwat/blocks.tw', 'libwat/stdio.tw', 'libwat/blockio.tw', 'libwat/pathio.tw', 'libwat/memory.tw', 'libwat/fs.tw', 'staging.tw', 'output.tw', 'order.tw', 'paths.tw'):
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


def uniq(options, data, fields=0, skip=0):
    """Expected uniq output for the letters in options."""
    runs = []
    for line in (data[:-1] if data[-1:] == b'\n' else data).split(b'\n') if data else []:
        key = line
        for _ in range(fields):
            key = key.lstrip(b' \t')
            ends = [i for i in (key.find(b' '), key.find(b'\t')) if i >= 0]
            key = key[min(ends):] if ends else b''
        key = key[skip:]
        if runs and runs[-1][0] == key:
            runs[-1][2] += 1
        else:
            runs.append([key, line, 1])
    return b''.join((b'%7d ' % n if 'c' in options else b'') + line + b'\n' for _, line, n in runs
                    if not ('d' in options and n == 1 or 'u' in options and n > 1))


def cut(kind, chosen, data, mark=b'\t', only=False):
    """Expected cut output. chosen is a list such as '2,4-'."""
    spans = []
    for part in chosen.replace(' ', ',').replace('\t', ',').split(','):
        first, dash, last = part.partition('-')
        spans.append((int(first or 1), int(last) if last else 10**9 if dash else int(first)))
    out = b''
    for line in (data[:-1] if data[-1:] == b'\n' else data).split(b'\n') if data else []:
        if kind == 'f':
            parts, glue = line.split(mark), mark
            if len(parts) == 1:
                out += b'' if only else line + b'\n'
                continue
        elif kind == 'c':
            # latin-1 keeps every byte, so invalid text can be compared too.
            parts, glue = re.findall('(?s)^[\x80-\xbf]+|[^\x80-\xbf][\x80-\xbf]*', line.decode('latin-1')), b''
            parts = [x.encode('latin-1') for x in parts]
        else:
            parts, glue = [line[i:i+1] for i in range(len(line))], b''
        out += glue.join(x for i, x in enumerate(parts, 1) if any(a <= i <= b for a, b in spans)) + b'\n'
    return out


def ls(home, options, operands):
    """Expected ls output for a tree that nothing else is changing."""
    out, err, printed = [], b'', False
    windows = sys.platform == 'win32'

    def about(path):
        try:
            return os.lstat(home/path if path else '')
        except OSError:
            return None

    def arrange(names, where):
        info = {n: about(where(n)) for n in names}
        names = sorted(names, key=os.fsencode)
        if 't' in options or 'S' in options:
            last = max(options.rfind('t'), options.rfind('S'))
            field = (lambda i: (i.st_mtime_ns if options[last] == 't' else i.st_size) if i else 0)
            names.sort(key=lambda n: -field(info[n]))
        # Only a tie in every key, so names never tie, keeps its order.
        return names[::-1] if 'r' in options else names, info

    def lines(names, info, width):
        for n in names:
            if 'l' in options:
                i = info[n]
                if i is None:
                    out.append('?'*10 + ' ' + '?'.rjust(width) + ' ? ')
                else:
                    when = datetime.fromtimestamp(0, timezone.utc) + timedelta(seconds=i.st_mtime_ns//10**9)
                    mode = stat.filemode(i.st_mode)
                    if windows:
                        mode = mode[0] + 'r' + '-w'[not i.st_file_attributes & 1]
                    out.append(f'{mode} {str(i.st_size).rjust(width)} {when:%Y-%m-%dT%H:%M:%SZ} ')
            else:
                out.append('')
            out[-1] = out[-1].encode() + os.fsencode(n) + b'\n'

    def wide(info):
        return max([len(str(i.st_size)) for i in info.values() if i] + [1])

    names, info = arrange(operands or ['.'], lambda n: n)
    for n in names:
        if info[n] is None:
            err += bad(n)
    flat = [n for n in names if info[n] and ('d' in options or not stat.S_ISDIR(info[n].st_mode))]
    lines(flat, info, wide(info))
    waiting = [(n, ()) for n in names if info[n] and n not in flat]
    while waiting:
        path, above = waiting.pop(0)
        here = about(path)
        if 'R' in options and (here.st_dev, here.st_ino) in above:
            continue
        above += ((here.st_dev, here.st_ino),)
        join = lambda n: path + ('' if path[-1] == '/' else '/') + n
        names = [n for n in os.listdir(home/path) if n[0] != '.' or 'a' in options or 'A' in options]
        names, info = arrange(names + ['.', '..']*('a' in options), join)
        if len(operands) > 1 or 'R' in options:
            out.append((b'\n' if out else b'') + os.fsencode(path) + b':\n')
        lines(names, info, wide(info))
        if any(c in options for c in 'ltS'):
            for n in sorted(names, key=os.fsencode):
                if info[n] is None:
                    err += bad(join(n))
        if 'R' in options:
            waiting[:0] = [(join(n), above) for n in names if n not in ('.', '..') and info[n] and stat.S_ISDIR(info[n].st_mode)]
    return (1 if err else 0), b''.join(out), err


def tail(option, operands, files, stdin):
    """Expected tail result for an option such as '-n5' or '-c+3'."""
    names, out, err, headed = operands or [None], b'', b'', False
    count = int(option[2:].lstrip('+-'))
    for name in names:
        if name in (None, '-'):
            data, stdin = stdin, b''
        else:
            data = files.get(name)
        if data is None:
            err += bad(name)
            continue
        if len(names) > 1:
            out += (b'\n' if headed else b'') + b'==> ' + name.encode() + b' <==\n'
            headed = True
        if option[1] == 'n':
            parts = [x + b'\n' for x in data.split(b'\n')]
            parts[-1] = parts[-1][:-1]
            parts = [x for x in parts if x]
        else:
            parts = [data[i:i+1] for i in range(len(data))]
        out += b''.join(parts[max(count-1, 0):] if '+' in option else parts[max(len(parts)-count, 0):])
    return (1 if err else 0), out, err


def check_helpers(tool, root, env):
    # A diamond through blockio and our own helper includes memory only once.
    lib = root/'libwat'
    lib.mkdir()
    for name in ['blocks.tw', 'blockio.tw', 'memory.tw']:
        shutil.copyfile(ROOT/'src/libwat'/name, lib/name)
    src, part, inner = root/'main.tw', root/'part.tw', root/'inner.tw'
    src.write_bytes(b"""edition 0.9
memory 2 2
frames area32 auto
include part
import libwat.blocks as blocks
include libwat.blockio
include part // duplicate
export fn run(n:i32)->i32 {
    let end = readBlockAt(-1,65533) catch _ { return 91 }
    if end!=65536 || !writeBlockAt(65533,3) { return 92 }
    if writeBlockAt(65534,3) || writeBlockAt(0,4097) { return 93 }
    return value()
}
""")
    part.write_bytes(b'include libwat.memory\ninclude inner\n')
    inner.write_bytes(b'fn value()->i32 { return 41 }')
    cache, out = root/'cache', root/'helper.exe'
    cache.mkdir()

    def build(target=out):
        return subprocess.run([tool, '--make', '--cache', cache, target, src],
                              env=env, capture_output=True, timeout=60)

    for value in [41, 42]:
        inner.write_bytes(f'fn value()->i32 {{ return {value} }}'.encode())
        result = build()
        assert result.returncode == 0, result.stderr
        assert b'up to date' in build().stderr
        run = subprocess.run([out], input=b'a\0z', env=env, capture_output=True, timeout=10)
        assert (run.returncode, run.stdout) == (value, b'a\0z'), run
    # Neither output aliasing nor a missing nested fragment can destroy inputs or output.
    before, original = inner.read_bytes(), out.read_bytes()
    assert build(inner).returncode == 64
    assert inner.read_bytes() == before
    inner.unlink()
    missing = build()
    assert missing.returncode == 66, missing.stderr
    assert out.read_bytes() == original


def check_private_acl(path):
    # Inspect the file's protected DACL without depending on localized names.
    import ctypes as c
    security = c.WinDLL('advapi32', use_last_error=True)
    local_free = c.WinDLL('kernel32').LocalFree
    descriptor, text = c.c_void_p(), c.c_wchar_p()
    status = security.GetNamedSecurityInfoW(str(path), 1, 4, None, None, None, None, c.byref(descriptor))
    assert status == 0, status
    try:
        if not security.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                descriptor, 1, 4, c.byref(text), None):
            raise c.WinError(c.get_last_error())
        assert text.value in ('D:P(A;;FA;;;OW)', 'D:P(A;;FA;;;S-1-3-4)'), text.value
    finally:
        local_free(text)
        local_free(descriptor)


def check_filesystem(tool, root, env):
    lib = root/'libwat'
    for name in ('fs.tw', 'stdio.tw', 'pathio.tw', 'blocks.tw', 'blockio.tw', 'memory.tw'):
        shutil.copyfile(ROOT/'src/libwat'/name, lib/name)
    src = root/'filesystem.tw'
    shutil.copyfile(ROOT/'tests/filesystem.tw', src)
    out = root/'filesystem.exe'
    subprocess.run([tool, '--make', out, src], env=env, check=True, timeout=60)

    def call(*args, status=0, expected=b''):
        p = subprocess.run([out, *args], cwd=root, env=env, capture_output=True, timeout=10)
        assert p.returncode == status and not p.stderr, (args, p)
        if expected is not None:
            assert p.stdout == expected, (args, p)
        return p.stdout

    call('b', 'alpha/beta///', expected=b'beta')
    call('d', 'alpha/beta///', expected=b'alpha')
    call('d', 'file', expected=b'.')
    call('d', '/a', expected=b'/')
    call('j', 'a/', '/b', expected=b'a/b')
    call('b', 'a\\b', expected=b'b' if sys.platform == 'win32' else b'a\\b')
    call('P', 'paths')
    call('B', 'block-out')
    assert (root/'block-out').read_bytes() == bytes(range(256))*16 + bytes(range(3))
    call('u', 'block-out')
    call('c', '', status=10)
    folder = 'dir \u03c0'
    call('m', folder)
    call('p', folder+'/scratch')
    call('p', folder+'/scratch', status=12)
    call('k', folder+'/scratch', status=1)
    call('k', folder, status=2)
    if sys.platform != 'win32':
        assert (root/folder/'scratch').stat().st_mode & 0o077 == 0
        os.symlink(folder,root/'linked')
        os.symlink('no-target',root/'broken')
        call('k', 'broken', status=4)
        call('s', 'broken', status=11)
        call('p', 'broken', status=12)
        (root/'broken').unlink()
    else:
        check_private_acl(root/folder/'scratch')
        subprocess.run([os.environ['COMSPEC'], '/d', '/c', 'mklink', '/J', 'linked', folder],
                       cwd=root, check=True, capture_output=True)
    call('k', 'linked', status=4)
    call('k', 'linked/', status=4)
    call('s', 'linked', status=2)
    if sys.platform == 'win32':
        (root/'linked').rmdir()
    else:
        (root/'linked').unlink()
    call('u', folder+'/scratch')
    call('m', folder, status=12)
    call('s', folder, status=2)
    call('l', folder)
    name = folder+'/\u6f22'
    call('s', name, status=11)
    call('o', name, status=11)
    call('c', name)
    call('o', name)
    call('s', name)
    if sys.platform != 'win32':
        (root/name).chmod(0o640)
    os.utime(root/name, ns=(1600000000765432100, 1700000000123456700))
    call('t', name)
    call('c', name, status=12)
    assert (root/name).read_bytes() == b'A'
    call('r', folder, status=16)
    target = folder+'/old'
    (root/target).write_bytes(b'old')
    call('v', folder+'/absent', target, status=11)
    assert (root/target).read_bytes() == b'old'
    call('v', name, target)
    assert not (root/name).exists() and (root/target).read_bytes() == b'A'
    call('u', target)
    call('u', target, status=11)
    names = ['\u6f22', '.hidden', 'two words'] + ['file'+str(i) for i in range(175)]
    for leaf in names:
        (root/folder/leaf).touch()
    listing = call('l', folder, expected=None).split(b'\0')
    assert listing[-1] == b'' and sorted(listing[:-1]) == sorted(x.encode() for x in names), listing
    for leaf in names:
        (root/folder/leaf).unlink()
    call('r', folder)
    call('s', folder, status=11)


def main(tool):
    rng = random.Random(9)
    env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'PATH': ''}
    # Cases share only files they read, so a few can run at once.
    pending = []
    with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        temp = Path(temp)
        check_helpers(tool, temp, env)
        check_filesystem(tool, temp, env)
        apps = {}
        for name in ('wc', 'cat', 'sort', 'grep', 'tail', 'tee', 'cp', 'uniq', 'cut', 'ls', 'find', 'mkdir', 'limited', 'limited-grep', 'limited-tail', 'limited-uniq',
                     'limited-cut', 'limited-find'):
            apps[name] = temp/(name + '.exe')
            entry = ROOT/f'src/{name}.tw'
            if name.startswith('limited'):
                entry = limited(temp, name[8:] or 'sort', 8)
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

        def compare(app, args, want, stdin):
            got = subprocess.run([apps[app], *args], input=stdin, capture_output=True,
                                 cwd=temp, env=env, timeout=60)
            assert (got.returncode, got.stdout, got.stderr) == want, (app, args, got, want)

        def check(app, args, want, stdin=b''):
            pending.append(pool.submit(compare, app, args, want, stdin))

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
            for rest in (b'', b'\n', b'x\nneedle'):
                for lead in (b'.'*at, b'.\n'*(at//2) + b'.'*(at % 2)):
                    data = lead + b'needle' + rest
                    check('grep', ['-n', 'needle'], grep('n', b'needle', [], files, data), data)
        names = ['plain', 'missing', '-', 'tail', '-', 'empty', 'caf\u00e9']
        for options in ('n', 'c', 'v', 'q', 'cq', 'cqv'):
            check('grep', ['-' + options, 'e', *names], grep(options, b'e', names, files, b'one\ntwo'), b'one\ntwo')
        check('grep', ['two', 'missing', 'plain'], grep('', b'two', ['missing', 'plain'], files, b''))
        check('grep', ['', 'plain'], grep('', b'', ['plain'], files, b''))
        check('grep', ['-F', 'a.*[\\^$', '-'], (0, b'a.*[\\^$\n', b''), b'abc\na.*[\\^$')
        check('grep', ['-cq', 'absent', 'plain', 'tail'], (1, b'', b''))
        check('grep', ['-cq', 'one', 'plain', 'tail'], (0, b'', b''))
        # Long repetitive patterns switch to a second search method.
        for size in (1, 2, 9, 1000, 20000):
            fixed, line = b'a'*size + b'b', b'a'*400000
            for data in (line, line + b'b', line + b'b' + line, b'a'*size, fixed, line + b'c\n' + fixed):
                want = b''.join(b'%d:%s\n' % (i, x) for i, x in enumerate(data.split(b'\n'), 1) if fixed in x)
                check('grep', ['-nF', fixed.decode(), '-'], (0 if want else 1, want, b''), data)
        check('grep', ['--', '-dash', '-'], (0, b'a-dash\n', b''), b'a-dash\nb')
        for args in ([], ['-F'], ['-z', 'a'], ['-EF', 'a'], ['a\nb']):
            check('grep', args, (2, b'', USAGE))
        # Memory follows the longest line, not the input.
        check('limited-grep', ['-c', 'x'], (0, b'500000\n', b''), b'x\n'*500000)
        check('limited-grep', ['-c', 'x'], (2, b'', b'twbox: out of memory\n'), b'x'*600000)
        few = {k: v for k, v in files.items() if k not in ('big', 'text')}
        for data in few.values():
            for option in ('-n0', '-n1', '-n2', '-n10', '-n+0', '-n+1', '-n+2', '-n+9', '-c0', '-c1', '-c5000',
                           '-c+1', '-c+4097', '-n-1'):
                check('tail', [option], tail(option, [], files, data), data)
        # Line ends and drops on each side of the block boundaries.
        for size in (4095, 4096, 4097, 8192, 12289):
            for step in (1, 2, 7, 4096, 5000):
                data = b''.join(b'%d' % (i % 10) if (i+1) % step else b'\n' for i in range(size))
                for option in ('-n1', '-n3', '-n700', '-n+3', '-c4096', '-c9', '-c+4096'):
                    check('tail', [option], tail(option, [], files, data), data)
        names = ['plain', 'missing', '-', 'empty', '-', 'tail']
        for option in ('-n1', '-n+2', '-c3'):
            check('tail', [option, *names], tail(option, names, files, b'in\nput'), b'in\nput')
        check('tail', ['-n', '1', '--', '-dash'], tail('-n1', ['-dash'], files, b''))
        check('tail', ['-n5', '-c', '3', 'plain'], tail('-c3', ['plain'], files, b''))
        check('tail', ['big'], (0, files['big'], b''))
        check('tail', ['-n999999999999999999', 'plain'], (0, files['plain'], b''))
        for args in (['-n'], ['-n', 'x'], ['-n', ''], ['-n+'], ['-n1k'], ['-n1234567890123456789'], ['-5'], ['-f'],
                     ['-n', '--', 'plain']):
            check('tail', args, (2, b'', USAGE))
        # Memory follows the kept part, not the input.
        check('limited-tail', ['-n2'], (0, b'x\n'*2, b''), b'x\n'*1000000)
        check('limited-tail', ['-c200000'], (0, b'y'*200000, b''), b'y'*2000000)
        check('limited-tail', ['-n1'], (1, b'', b'twbox: out of memory\n'), b'z'*600000)

        def compare_tee(number, args, want, stdin, before, after):
            # Every tee case writes in a directory of its own.
            home = temp/f'tee-{number}'
            (home/'folder').mkdir(parents=True)
            for name, data in before.items():
                (home/name).write_bytes(data)
            got = subprocess.run([apps['tee'], *args], input=stdin, capture_output=True,
                                 cwd=home, env=env, timeout=60)
            assert (got.returncode, got.stdout, got.stderr) == want, (args, got, want)
            found = {p.name: p.read_bytes() for p in home.iterdir() if p.is_file()}
            assert found == after, (args, sorted(found), sorted(after))

        def tee(args, want, stdin=b'', before={}, after={}):
            pending.append(pool.submit(compare_tee, len(pending), args, want, stdin, before, after))

        old = {'old': b'before\n', 'other': b'untouched'}
        for data in files.values():
            tee([], (0, data, b''), data)
            tee(['new', 'old'], (0, data, b''), data, old, old | {'new': data, 'old': data})
            tee(['-a', 'new', 'old'], (0, data, b''), data, old, old | {'new': data, 'old': b'before\n' + data})
        lost = b''.join(b'twbox: ' + n + b': output error\n' for n in (b'folder', b'gone/x', b''))
        tee(['folder', 'a', 'gone/x', '', 'b'], (1, b'in\n', lost), b'in\n', {}, {'a': b'in\n', 'b': b'in\n'})
        tee(['--', '-a', '-'], (0, b'q', b''), b'q', {}, {'-a': b'q', '-': b'q'})
        tee(['caf\u00e9 \u6f22', '-a'], (0, b'q', b''), b'q', {}, {'caf\u00e9 \u6f22': b'q', '-a': b'q'})
        many = [f'f{i}' for i in range(40)]
        tee(many, (0, files['random'], b''), files['random'], {}, dict.fromkeys(many, files['random']))
        if os.path.exists('/dev/full'):
            data = files['random']
            tee(['a', '/dev/full', 'b'], (1, data, b'twbox: /dev/full: output error\n'), data, {}, {'a': data, 'b': data})
            home = temp/'full'
            home.mkdir()
            with open('/dev/full', 'wb') as device:
                got = subprocess.run([apps['tee'], 'a'], input=data, stdout=device, stderr=subprocess.PIPE,
                                     cwd=home, env=env, timeout=60)
            assert (got.returncode, got.stderr) == (1, b'twbox: I/O error\n'), got
            assert (home/'a').read_bytes() == data
        for args in (['-x', 'old'], ['-ax', 'old'], ['--append', 'old']):
            tee(args, (2, b'', USAGE), b'q', old, old)

        def compare_cp(number, args, status, err, changed, setup=None):
            # A small tree of its own. changed holds what the copy adds or replaces.
            home = temp/f'cp-{number}'
            before = {'a': b'alpha\n', 'b': files['random'], 'empty': b'', '-': b'dash', 'one/deep': b'deep', 'caf\u00e9': b'accent',
                      'one/a': b'other', 'near': files['random'][:-1] + b'\0', 'longer': files['random'] + b'x'}
            for name, data in before.items():
                (home/name).parent.mkdir(parents=True, exist_ok=True)
                (home/name).write_bytes(data)
            (home/'two').mkdir()
            if setup:
                setup(home)
                before = {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            got = subprocess.run([apps['cp'], *args], capture_output=True, cwd=home, env=env, timeout=60)
            assert (got.returncode, got.stdout, got.stderr) == (status, b'', err), (args, got, status, err)
            found = {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            assert found == before | changed, (args, {k for k in found.keys() | before if found.get(k) != (before | changed).get(k)})

        def cp(args, changed={}, status=0, err=b'', setup=None):
            pending.append(pool.submit(compare_cp, len(pending), args, status, err, changed, setup))

        data = files['random']
        cp(['b', 'new'], {'new': data})
        cp(['b', 'a'], {'a': data})
        cp(['a', 'b'], {'b': b'alpha\n'})
        cp(['empty', 'a'], {'a': b''})
        cp(['a', 'empty'], {'empty': b'alpha\n'})
        cp(['empty', 'new'], {'new': b''})
        cp(['b', 'near'], {'near': data})
        cp(['b', 'longer'], {'longer': data})
        cp(['longer', 'b'], {'b': data + b'x'})
        cp(['a', 'one/a'], {'one/a': b'alpha\n'})
        cp(['caf\u00e9', '\u6f22 x'], {'\u6f22 x': b'accent'})
        # Into directories, with and without a final slash.
        for directory in ('two', 'two/', './two'):
            cp(['one/deep', directory], {'two/deep': b'deep'})
            cp(['a', 'one/deep', '-', 'empty', directory],
               {'two/a': b'alpha\n', 'two/deep': b'deep', 'two/-': b'dash', 'two/empty': b''})
        cp(['a', 'one'], {'one/a': b'alpha\n'})
        # Names of the same file must never lose its contents.
        for args in (['b', 'b'], ['b', './b'], ['one/../b', 'b'], ['b', '.'], ['b', './'], ['one/deep', 'one'],
                     ['b', 'a', '.'], ['-', '-'], ['-', './-']):
            cp(args)
        cp(['b', 'link'], setup=lambda home: os.link(home/'b', home/'link'))
        if sys.platform == 'win32':
            cp(['b', 'B'])
            cp(['one\\deep', 'two'], {'two/deep': b'deep'})
            cp(['.\\one/..\\one\\deep', 'two\\'], {'two/deep': b'deep'})
            cp(['one\\deep', 'one'])
        else:
            cp(['b', 'link'], setup=lambda home: os.symlink('b', home/'link'))
            cp(['x\\y', 'two'], {'two/x\\y': b'back'}, setup=lambda home: (home/'x\\y').write_bytes(b'back'))
            cp(['b', '/dev/full'], {}, 1, bad('/dev/full', 'output error'))
            cp(['b', '/dev/null'])
        cp(['--', 'a', 'new'], {'new': b'alpha\n'})
        cp(['-', 'new'], {'new': b'dash'})
        cp(['a', '-'], {'-': b'alpha\n'})
        # Failures name the operand and leave everything else alone.
        cp(['gone', 'a'], {}, 1, bad('gone'))
        cp(['gone', 'new'], {}, 1, bad('gone'))
        cp(['two', 'new'], {}, 1, bad('two'))
        cp(['two', 'a'], {}, 1, bad('two'))
        cp(['', 'a'], {}, 1, bad(''))
        cp(['a', ''], {}, 1, bad('', 'output error'))
        cp(['a', 'gone/x'], {}, 1, bad('gone/x', 'output error'))
        cp(['a', 'gone/'], {}, 1, bad('gone/a', 'output error'))
        cp(['a', 'gone', 'two', 'one/deep', 'two'], {'two/a': b'alpha\n', 'two/deep': b'deep'}, 1, bad('gone') + bad('two'))
        cp(['a', 'one/deep', 'b'], {}, 1, bad('b/a', 'output error') + bad('b/deep', 'output error'))
        for args in ([], ['a'], ['--', 'a'], ['-r', 'a', 'new'], ['--help'], ['-f', 'a', 'b']):
            cp(args, {}, 2, USAGE)

        for name, data in files.items():
            for options in ('', 'c', 'd', 'u', 'cd', 'cu', 'du'):
                option = ['-' + options] if options else []
                check('uniq', option, (0, uniq(options, data), b''), data)
        check('uniq', ['--', '-dash'], (0, files['-dash'], b''))
        check('uniq', ['-c', '-'], (0, uniq('c', files['tail']), b''), files['tail'])
        # Few distinct lines, so runs and near misses are common.
        for case in range(120):
            words = [b'', b' ', b'a', b'a b', b'\ta b', b'a  b', b'a b ', b'xa b', b'a c', b'\0', b'a\0b', b'long ' * 300, b'long ' * 299 + b'lung ']
            chosen = rng.sample(words, rng.randrange(1, 5))
            data = b'\n'.join(rng.choice(chosen) for _ in range(rng.randrange(40))) + rng.choice([b'', b'\n'])
            fields, skip = rng.choice([(0, 0), (1, 0), (2, 0), (0, 1), (1, 1), (0, 3), (9, 9)])
            options = rng.choice(['', 'c', 'd', 'u', 'cd'])
            check('uniq', [*(['-' + options] if options else []), f'-f{fields}', '-s', str(skip)],
                  (0, uniq(options, data, fields, skip), b''), data)
        # Runs, near misses and line ends on each side of the block boundaries.
        for size in (*range(4090, 4099), 8191, 8192, 12288):
            one = b'q' * size
            for data in (one + b'\n' + one, one + b'\n' + one + b'\n' + one[:-1] + b'r\n', b'q\n'*(size//2) + b'r'*(size % 2),
                         b'z\n' + one + b'\n' + one + b'\nz\nz'):
                check('uniq', ['-c'], (0, uniq('c', data), b''), data)
        check('uniq', ['-cs99999999999999999999'], (0, b'      2 a\n', b''), b'a\nb')
        check('uniq', ['-c'], (0, b'10000000 \n', b''), b'\n'*10000000)
        for args in (['-x'], ['-f'], ['-f', ''], ['-fx'], ['-s-1'], ['-c1'], ['plain', 'out', 'more'], ['--count']):
            check('uniq', args, (2, b'', USAGE))
            assert not (temp/'out').exists()
        # Memory follows the longest lines, not a run or the input.
        check('limited-uniq', ['-c'], (0, b'1000000 x\n', b''), b'x\n'*1000000)
        check('limited-uniq', [], (0, b'x'*150000 + b'\n', b''), b'\n'.join([b'x'*150000]*20))
        check('limited-uniq', [], (1, b'', b'twbox: out of memory\n'), b'z'*600000)

        small = {k: v for k, v in files.items() if k != 'big'}
        for name, data in small.items():
            for kind in 'bc':
                for chosen in ('1', '2-3', '5-', '-2,4', '3,1,2-2'):
                    check('cut', ['-' + kind + chosen], (0, cut(kind, chosen, data), b''), data)
            for chosen in ('1', '2-', '1,3'):
                for mark in (' ', 'o', '\u6f22'):
                    check('cut', ['-d', mark, '-f', chosen], (0, cut('f', chosen, data, mark.encode()), b''), data)
        check('cut', ['-c-9', 'big'], (0, b'word word\n', b''))
        for case in range(200):
            chosen = rng.choice(', ').join(rng.choice([str(a), f'{a}-', f'-{a}', f'{a}-{a+rng.randrange(4)}'])
                                           for a in rng.choices(range(1, 12), k=rng.randrange(1, 6)))
            kind, mark = rng.choice('bcff'), rng.choice(['\t', ':', '\u00e9', '\u20ac'])
            # The second euro and accent bytes alone must not be taken for a delimiter.
            pieces = ['', 'a', 'bc', mark, mark, mark, '\u00e8', '\u20ad', ' ']
            data = b'\n'.join(''.join(rng.choices(pieces, k=rng.randrange(12))).encode() + rng.choice([b'', b'\xe2\x82', b'\xc3'])
                              for _ in range(rng.randrange(6))) + rng.choice([b'', b'\n'])
            only = kind == 'f' and rng.random() < .5
            args = ['-' + kind + chosen] + (['-d' + mark] if kind == 'f' and (mark != '\t' or only) else []) + ['-s']*only
            check('cut', args, (0, cut(kind, chosen, data, mark.encode() if kind == 'f' else b'', only), b''), data)
        # Lines and fields across the block boundaries.
        for size in (*range(4093, 4098), 8192):
            data = b'q'*size + b':r:' + b's'*size + b'\n:\n' + b't'*size
            for kind, chosen in (('f', '2'), ('f', '1,3'), ('b', f'{size}-{size+2}'), ('c', f'{size+1}-')):
                option = ['-d:'] if kind == 'f' else []
                check('cut', [*option, '-' + kind + chosen], (0, cut(kind, chosen, data, b':'), b''), data)
        # Far more ranges than fit in the first page, in descending order.
        every = ','.join(str(i) for i in range(5999, 0, -2))
        data = bytes(rng.choices(b'abcdefgh', k=6500))
        check('cut', ['-b', every], (0, cut('b', every, data), b''), data)
        names = ['plain', 'missing', '-', 'tail', '-']
        check('cut', ['-b2-', *names], (1, cut('b', '2-', files['plain']) + cut('b', '2-', b'in\nput') + cut('b', '2-', files['tail']),
                                      bad('missing')), b'in\nput')
        check('cut', ['-sd', ' ', '-f2', '--', '-dash'], (0, b'y\n', b''))
        check('cut', ['-b99999999999999999999-', 'plain'], (0, b'\n\n', b''))
        check('cut', ['-b1-99999999999999999999', 'plain'], (0, files['plain'], b''))
        for args in ([], ['plain'], ['-b'], ['-b', ''], ['-b0'], ['-b3-2'], ['-b-'], ['-b1,'], ['-b,1'], ['-b1--2'], ['-bx'],
                     ['-b1', '-c1'], ['-f1', '-f2'], ['-b1', '-s'], ['-b1', '-d:'], ['-d', '', '-f1'], ['-dab', '-f1'],
                     ['-d\n', '-f1'], ['-x'], ['-d:'], ['-f1', '-n'], ['-b-0'], ['-b1-2-3']):
            check('cut', args, (2, b'', USAGE))
        # Memory follows the longest line.
        check('limited-cut', ['-b1'], (0, b'x\n'*1000000, b''), b'x\n'*1000000)
        check('limited-cut', ['-b1'], (1, b'', b'twbox: out of memory\n'), b'z'*600000)

        def compare_output(number, app, args, before, changed, status, err, setup, verify, stdin):
            home = temp/f'output-{number}'
            (home/'folder').mkdir(parents=True)
            for name, data in before.items():
                (home/name).write_bytes(data)
            if setup:
                setup(home)
            before = {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob('*') if p.is_file()}
            try:
                got = subprocess.run([apps[app], *args], input=stdin, capture_output=True, cwd=home, env=env, timeout=60)
                assert (got.returncode, got.stdout, got.stderr) == (status, b'', err), (app, args, got)
                # Nothing else changes and no temporary file stays behind.
                found = {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob('*') if p.is_file()}
                assert found == before | changed, (app, args, sorted(found), sorted(before | changed))
                if verify:
                    verify(home)
            finally:
                for p in home.iterdir():
                    os.chmod(p, 0o700)

        def output(app, args, before, changed={}, status=0, err=b'', setup=None, verify=None, stdin=b''):
            pending.append(pool.submit(compare_output, len(pending), app, args, before, changed, status, err, setup, verify, stdin))

        lines = b''.join(b'%d\n' % rng.randrange(500) for _ in range(30000))
        done = ordered([lines])
        for args in (['-o', 'x', 'x'], ['-ox', 'x'], ['-uox', 'x'], ['-r', '-o', './x', 'x'], ['-o', 'x', '--', 'folder/../x']):
            want = ordered([lines], 'u' if '-uox' in args else 'r' if '-r' in args else '')
            output('sort', args, {'x': lines}, {'x': want})
        output('sort', ['-o', 'x', 'y', 'x', 'y'], {'x': lines, 'y': b'7\n8'}, {'x': ordered([b'7\n8', lines, b'7\n8'])})
        output('sort', ['-o', 'new'], {}, {'new': done}, stdin=lines)
        output('sort', ['-o', 'folder/caf\u00e9', 'x'], {'x': lines}, {'folder/caf\u00e9': done})
        output('sort', ['-o', 'x'], {'x': lines}, {'x': b''})
        output('sort', ['-o', '-', 'x'], {'x': lines}, {'-': done})
        output('uniq', ['x', 'x'], {'x': done}, {'x': uniq('', done)})
        output('uniq', ['-c', 'x', 'new'], {'x': done}, {'new': uniq('c', done)})
        output('uniq', ['-', 'x'], {'x': b'longer than the result'}, {'x': b'a\n'}, stdin=b'a\na')
        check('uniq', ['plain', '-'], (0, files['plain'], b''))
        # An existing file stays the same file, seen through every link.
        def linked(home):
            assert (home/'link').read_bytes() == done and os.path.samefile(home/'x', home/'link')
        output('sort', ['-o', 'link', 'x'], {'x': lines}, {'x': done, 'link': done},
               setup=lambda home: os.link(home/'x', home/'link'), verify=linked)
        if sys.platform != 'win32':
            def symbolic(home):
                assert (home/'link').is_symlink() and (home/'x').read_bytes() == done
            output('sort', ['-o', 'link', 'x'], {'x': lines}, {'x': done, 'link': done},
                   setup=lambda home: os.symlink('x', home/'link'), verify=symbolic)
            def private(home):
                assert (home/'x').stat().st_mode & 0o7777 == 0o640
            output('sort', ['-o', 'x', 'x'], {'x': lines}, {'x': done},
                   setup=lambda home: os.chmod(home/'x', 0o640), verify=private)
            for app, args in (('sort', ['-o', '/dev/null', 'x']), ('uniq', ['x', '/dev/null'])):
                output(app, args, {'x': done})
            output('sort', ['-o', '/dev/full', 'x'], {'x': lines}, {}, 1, bad('/dev/full', 'output error'))
            def compare_private(number, app, args, before, swap):
                # Hold the program halfway and look at its temporary file.
                home = temp/f'private-{number}'
                home.mkdir()
                (home/'out').write_bytes(b'old')
                os.chmod(home/'out', before)
                data = b''.join(b'secret %d\n' % i for i in range(3000))
                with subprocess.Popen([apps[app], *args], stdin=subprocess.PIPE, cwd=home, env=env, umask=0o022) as p:
                    p.stdin.write(data)
                    p.stdin.flush()
                    scratch, limit = home/'.twbox-00', time.monotonic() + 20
                    while not (scratch.exists() and scratch.stat().st_size):
                        assert time.monotonic() < limit and p.poll() is None
                        time.sleep(.01)
                    assert scratch.stat().st_mode & 0o777 == 0o600
                    assert (home/'out').read_bytes() == b'old'
                    if swap:
                        scratch.rename(home/'moved')
                        scratch.write_bytes(b'decoy')
                    p.stdin.close()
                    assert p.wait(20) == 0
                assert (home/'out').read_bytes() == data and (home/'out').stat().st_mode & 0o777 == before
                assert {x.name for x in home.iterdir()} == ({'out', 'moved', '.twbox-00'} if swap else {'out'})
            for before in (0o600, 0o644):
                for swap in (False, True):
                    pending.append(pool.submit(compare_private, len(pending), 'uniq', ['-', 'out'], before, swap))
        # Root may write to anything.
        if sys.platform == 'win32' or os.geteuid():
            output('sort', ['-o', 'x', 'x'], {'x': lines}, {}, 1, bad('x', 'output error'),
                   setup=lambda home: os.chmod(home/'x', 0o444))
        # A failure changes nothing, and a failed input creates nothing.
        for app, args in (('sort', ['-o', 'folder', 'x']), ('sort', ['-ogone/new', 'x']), ('sort', ['-o', '', 'x']),
                          ('uniq', ['x', 'folder']), ('uniq', ['x', 'gone/new']), ('uniq', ['x', ''])):
            name = args[1] if app == 'uniq' or args[0] == '-o' else args[0][2:]
            output(app, args, {'x': lines}, {}, 1, bad(name, 'output error'))
        for name in ('x', 'new'):
            output('sort', ['-o', name, 'x', 'gone'], {'x': lines}, {}, 1, bad('gone'))
            output('sort', ['-o', name, 'x', 'folder'], {'x': lines}, {}, 1, bad('folder'))
            output('uniq', ['gone', name], {'x': lines}, {}, 1, bad('gone'))
            output('uniq', ['folder', name], {'x': lines}, {}, 1, bad('folder'))
            output('limited', ['-o', name, 'x'], {'x': b'\n'*60000}, {}, 1, full[2])
            output('limited-uniq', ['x', name], {'x': b'a\nb\n' + b'z'*600000}, {}, 1, full[2])
        busy = {f'.twbox-0{i}': b'mine' for i in range(3)}
        output('sort', ['-o', 'x', 'x'], {'x': lines} | busy, {'x': done})
        for args in (['-o'], ['-o', 'a', '-o', 'b', 'x'], ['-oa', '-ob', 'x']):
            output('sort', args, {'x': lines}, {}, 2, USAGE)
        output('uniq', ['x', 'new', 'more'], {'x': lines}, {}, 2, USAGE)

        # One tree that every ls case only reads.
        tree = temp/'tree'
        for i, name in enumerate(['b', 'a', 'B', 'a.txt', '.hidden', 'caf\u00e9', '\u6f22', 'sub/x', 'sub/y y', 'sub/deep/er/z', '.dot/in',
                                  '-l', 'Sub2/one', 'same1', 'same2']):
            path = tree/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'.'*(i*i*37 % 1201))
            seconds = [-14182940, 0, 951782399, 951782400, 951868800, 1e9, 4102444799, 1703980800][i % 8]
            os.utime(path, ns=(0, int(seconds)*10**9 + i*100))
        for name in ('same1', 'same2'):
            (tree/name).write_bytes(b'')
            os.utime(tree/name, (5, 5))
        (tree/'empty').mkdir()
        os.chmod(tree/'b', 0o444)
        if sys.platform != 'win32':
            os.mkfifo(tree/'fifo')
            for i, mode in enumerate((0o4755, 0o2644, 0o1777, 0o7000)):
                (tree/f'mode{i}').write_bytes(b'')
                os.chmod(tree/f'mode{i}', mode)
            os.symlink('gone', tree/'broken')
            os.symlink('.', tree/'sub/loop')
            os.symlink('../sub', tree/'Sub2/across')
            (tree/'new\nline').write_bytes(b'')

        def compare_ls(options, operands):
            args = (['-' + options] if options else []) + (['--'] if operands and operands[0].startswith('-') else []) + operands
            got = subprocess.run([apps['ls'], *args], capture_output=True, cwd=tree, env=env, timeout=60)
            code, out, err = ls(tree, options, operands)
            # Errors for one listing come in reading order, which the host decides.
            assert (got.returncode, got.stdout, sorted(got.stderr.splitlines())) == (code, out, sorted(err.splitlines())), (args, got, out, err)

        for options in ('', '1', 'a', 'A', 'l', 'la', 'r', 't', 'tr', 'S', 'Sr', 'tS', 'St', 'R', 'Ra', 'RA', 'lR', 'lRAt', 'd', 'ld', 'dR', 'lSr'):
            for operands in ([], ['sub'], ['b'], ['sub', 'b', 'Sub2', 'a'], ['sub/'], ['gone', 'a', '.'], ['-l'], ['empty'],
                             ['./sub/../sub'], ['caf\u00e9', '\u6f22'], ['a', 'a'], ['', 'a']):
                pending.append(pool.submit(compare_ls, options, operands))
        for args in (['-x'], ['-lx'], ['--all'], ['-']):
            check('ls', args, (2, b'', USAGE) if args != ['-'] else (1, b'', bad('-')))
        # Many entries, and a path deeper than one component name can be long.
        crowd = temp/'crowd'
        crowd.mkdir()
        crowded = sorted(f'{rng.randrange(10**9)}-{"n"*(i % 90)}' for i in range(3000))
        for name in crowded:
            (crowd/name).touch()
        check('ls', ['crowd'], (0, ''.join(n + '\n' for n in crowded).encode(), b''))
        check('ls', ['-r', 'crowd'], (0, ''.join(n + '\n' for n in crowded[::-1]).encode(), b''))
        deep = ['d'*20]*(9 if sys.platform == 'win32' else 150)
        (temp/'deep').mkdir()
        os.makedirs(temp/'deep'/'/'.join(deep))
        want = ''.join('\n'*(i > 0) + '/'.join(['deep'] + deep[:i]) + ':\n' + (deep[0] + '\n' if i < len(deep) else '')
                       for i in range(len(deep)+1))
        check('ls', ['-R', 'deep'], (0, want.encode(), b''))
        # find: the same crowd and depth, then a tree with a way out of it.
        lines = ''.join(f'crowd/{n}\n' for n in crowded)
        check('find', ['crowd'], (0, ('crowd\n' + lines).encode(), b''))
        check('find', ['deep'], (0, ''.join('/'.join(['deep'] + deep[:i]) + '\n' for i in range(len(deep)+1)).encode(), b''))
        got = subprocess.run([apps['limited-find'], 'crowd'], capture_output=True, cwd=temp, env=env, timeout=60)
        assert got.returncode == 1 and got.stderr == b'twbox: out of memory\n', got
        outside, inside = temp/'outside', temp/'inside'
        (outside/'secret').mkdir(parents=True)
        (inside/'k\u00e9y/b').mkdir(parents=True)
        for name, size, when in (('a.txt', 1025, 5), ('k\u00e9y/z', 0, 9), ('k\u00e9y/b/a.txt', 512, 1), ('.h', 2, 7)):
            (inside/name).write_bytes(b'x'*size)
            os.utime(inside/name, (when, when))
        if sys.platform == 'win32':
            subprocess.run([os.environ['COMSPEC'], '/d', '/c', 'mklink', '/J', 'way', outside],
                           cwd=inside, check=True, capture_output=True)
        else:
            os.symlink(outside, inside/'way')
            os.symlink('gone', inside/'broken')
        everything = ['.', './.h', './a.txt', './k\u00e9y', './k\u00e9y/b', './k\u00e9y/b/a.txt', './k\u00e9y/z', './way']
        if sys.platform != 'win32':
            everything.insert(3, './broken')
        links = [x for x in everything if x in ('./way', './broken')]
        files_only = ['./.h', './a.txt', './k\u00e9y/b/a.txt', './k\u00e9y/z']
        for args, want in (
                ([], everything), (['.'], everything), (['-type', 'l'], links), (['-type', 'f'], files_only),
                (['way'], ['way']), (['way/'], ['way/']), (['way/', '-name', 'way'], ['way/']),
                (['k\u00e9y//', '-maxdepth', '0', '-name', 'k?y'], ['k\u00e9y//']),
                (['-type', 'd'], ['.', './k\u00e9y', './k\u00e9y/b']), (['-name', '*.txt'], ['./a.txt', './k\u00e9y/b/a.txt']),
                (['-path', './k*b*'], ['./k\u00e9y/b', './k\u00e9y/b/a.txt']), (['-type', 'f', '-size', '1'], ['./.h', './k\u00e9y/b/a.txt']),
                (['-type', 'f', '-size', '+1k'], ['./a.txt']), (['-type', 'f', '-newer', 'a.txt'], ['./.h', './k\u00e9y/z']),
                (['-name', 'k*', '-prune', '-o', '-type', 'f', '-print'], ['./.h', './a.txt']),
                (['a.txt', '.h', '-mindepth', '1'], []), (['a.txt', '.h'], ['a.txt', '.h'])):
            def compare_find(args, want):
                got = subprocess.run([apps['find'], *args], capture_output=True, cwd=inside, env=env, timeout=60)
                assert (got.returncode, got.stdout, got.stderr) == (0, ''.join(x + '\n' for x in want).encode(), b''), (args, got)
            pending.append(pool.submit(compare_find, args, want))
        check('find', ['plain/'], (1, b'', bad('plain/')))
        check('find', ['gone', 'plain'], (1, b'plain\n', bad('gone')))
        check('find', ['plain', '-newer', 'gone'], (1, b'', bad('gone')))
        check('find', ['plain', '-delete'], (2, b'', USAGE))
        # mkdir: arguments, status, new directories and messages.
        taken, orphan = ': already exists', ': parent directory does not exist'
        cases = [
            (['new'], 0, ['new'], []), (['new', 'k\u00e9y \u6f22'], 0, ['new', 'k\u00e9y \u6f22'], []), (['new/'], 0, ['new'], []),
            (['old'], 1, [], ['old' + taken]), (['file'], 1, [], ['file' + taken]), (['a/b'], 1, [], ['a/b' + orphan]),
            (['a/b', 'c', 'old', 'c/d'], 1, ['c', 'c/d'], ['a/b' + orphan, 'old' + taken]),
            (['-p', 'a/b/c'], 0, ['a', 'a/b', 'a/b/c'], []), (['-p', 'old', 'old/x//y///'], 0, ['old/x', 'old/x/y'], []),
            (['-p', './a/./b/.'], 0, ['a', 'a/b'], []), (['-pp', '-p', '--', '-p'], 0, ['-p'], []),
            (['-p', 'file'], 1, [], ['file' + taken]), (['-p', 'way/z/k'], 0, ['old/z', 'old/z/k'], []), (['-p', 'way', 'way/'], 0, [], []),
            (['-p', '.', '..', '/'], 0, [], []), (['-p', 'x/' * 60 + 'x'], 0, ['x' + '/x'*i for i in range(61)], []),
            (['-p', 'file/x/y', 'z'], 1, ['z'], None), ([''], 1, [], None), (['-p', ''], 1, [], None),
            ([], 2, [], ['invalid arguments']), (['-p'], 2, [], ['invalid arguments']), (['-m', 'x'], 2, [], ['invalid arguments'])]
        if sys.platform == 'win32':
            cases += [(['-p', 'a\\b/c\\'], 0, ['a', 'a/b', 'a/b/c'], []), (['a\\b'], 1, [], ['a\\b' + orphan])]
        else:
            cases += [(['-p', 'a\\b/c'], 0, ['a\\b', 'a\\b/c'], []), (['-p', 'gone'], 1, [], ['gone' + taken]), (['-p', 'n/../m'], 0, ['n', 'm'], [])]

        def compare_mkdir(number, args, code, new, errors, absolute):
            home = temp/f'mkdir-{number}'
            (home/'old').mkdir(parents=True)
            (home/'file').write_bytes(b'kept')
            before = {'old', 'file', 'way'}
            if sys.platform == 'win32':
                subprocess.run([os.environ['COMSPEC'], '/d', '/c', 'mklink', '/J', 'way', home/'old'], cwd=home, check=True, capture_output=True)
            else:
                os.symlink('old', home/'way')
                os.symlink('nowhere', home/'gone')
                before.add('gone')
            if absolute:
                args = [args[0], *(f'{home}/{x}' for x in args[1:])]
            got = subprocess.run([apps['mkdir'], *args], capture_output=True, cwd=home, env=env, timeout=60)
            after = {str(x.relative_to(home)).replace(os.sep, '/') for x in (*home.rglob('*'),)}
            after = {x for x in after if not x.startswith('way/')}
            assert (got.returncode, got.stdout, after) == (code, b'', before | set(new)), (args, got, after)
            assert (home/'file').read_bytes() == b'kept'
            if errors is not None and not absolute:
                assert got.stderr.decode() == ''.join(f'twbox: {x}\n' for x in errors), (args, got)
            assert bool(got.stderr) == bool(code), (args, got)
        for args, code, new, errors in cases:
            pending.append(pool.submit(compare_mkdir, len(pending), args, code, new, errors, False))
            if args[:1] == ['-p'] and len(args) > 1 and '/' not in args and '' not in args:
                pending.append(pool.submit(compare_mkdir, len(pending), args, code, new, errors, True))
        for app in ('wc', 'cat', 'uniq'):
            if app == 'uniq':
                check(app, [''], (1, b'', bad('')))
                check(app, ['missing'], (1, b'', bad('missing')))
                check(app, ['.'], (1, b'', bad('.')))
                continue
            check(app, ['', 'plain'] if app == 'cat' else ['-l', ''],
                  (1, files['plain'] if app == 'cat' else b'', bad('')))
            check(app, ['.'], (1, b'', bad('.')))
        try:
            for case in pending:
                case.result()
        except BaseException:
            pool.shutdown(cancel_futures=True)
            raise
    print(f'{len(pending)} native stream program cases passed on {sys.platform}')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
