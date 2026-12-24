"""Compare built Linux or Windows executables to Toybox 0.8.9. No files are installed."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def check(folder, reference, work, windows=False, save=None):
    def binary_path(name):
        return folder/'windows'/(name+'.exe') if windows else folder/name

    env = dict(os.environ, LC_ALL='C')

    def run(argv, data):
        result = subprocess.run(argv, input=data, cwd=work, capture_output=True, env=env, timeout=10)
        return result.returncode, result.stdout, result.stderr

    # Keep the pipe endpoints on the same OS as the programs under test.
    # Pass only reference results across the Windows/WSL boundary.
    results = json.loads(reference.read_text()) if windows else {}
    if not windows:
        assert b'0.8.9' in run([reference, '--version'], b'')[1]

    def digest(data):
        return hashlib.sha256(data).hexdigest()

    def signature(result):
        status, stdout, stderr = result
        return [status, digest(stdout), digest(stderr)]

    binary = b'x'*4095+b'\r\n'+bytes(range(256))*8192+b'last'
    (work/'data').write_bytes(binary)
    (work/'two words').write_bytes(b'first\r\nsecond')
    (work/'-x').write_bytes(b'abc\n')
    cases = [
        (['cat', 'data', '-', 'two words'], b'abc\0'),
        (['cat', '--', '-x'], b''),
        (['head', '-n', '1', 'two words', 'data'], b''),
        (['head', '-n', '1', '-', 'two words'], b'stdin\n'),
        (['wc', '-c', 'data'], b''),
        (['wc', 'two words'], b''),
        (['wc', '-c', 'data', '-', 'two words'], b'abc\0'),
        (['wc', '-lw', '--', '-x', 'two words'], b''),
        (['true'], b''), (['false'], b''), (['echo'], b''),
        (['echo', 'a b', '', '123'], b''), (['cat'], binary),
        (['head'], binary), (['head', '-n', '1'], binary),
        (['head', '-n', '0'], binary), (['head', '-n', '20'], b'unterminated'),
        (['wc', '-c'], binary), (['wc', '-l'], binary),
        (['wc', '-w'], b'one\ttwo\nthree four'), (['wc'], b''),
        (['wc', '-cl'], binary), (['wc', '-w', '-l'], b'a b\n'),
        (['wc'], b'x'*4095+b'\r\n'+b'abc\0def tail'),
    ]
    for args, data in cases:
        key = json.dumps([args,digest(data)])
        if not windows:
            results[key] = signature(run([reference, *args], data))
        expected = results[key]
        for argv in ([binary_path('twbox'), *args], [binary_path(args[0]), *args[1:]]):
            actual = signature(run(argv, data))
            assert actual == expected, (argv, str(actual)[:120], str(expected)[:120])

    def prefix(argv):
        with subprocess.Popen(argv, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as p:
            try:
                data = p.stdout.read(8192)
                p.stdout.close()
                p.wait(timeout=5)
                return data
            finally:
                if p.poll() is None:
                    p.kill()

    for args in ([], ['Hello', '', 'world']):
        key = json.dumps(['yes', *args])
        if not windows:
            expected = prefix([reference, 'yes', *args])
            assert len(expected) == 8192
            results[key] = digest(expected)
        for cmd in [[binary_path('twbox'), 'yes', *args], [binary_path('yes'), *args]]:
            assert digest(prefix(cmd)) == results[key]
    if save:
        save.write_text(json.dumps(results, indent=2))
    print('Toybox 0.8.9 matched', len(cases), 'complete cases and 2 yes prefixes in both builds')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('folder', type=Path)
    parser.add_argument('reference', type=Path, help='Toybox executable or saved results on Windows')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--save', type=Path)
    mode.add_argument('--windows', action='store_true')
    args = parser.parse_args()
    with TemporaryDirectory() as work:
        check(args.folder.resolve(), args.reference.resolve(), Path(work), args.windows, args.save)
