"""Compare built Linux executables to Toybox 0.8.9. No files are installed."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def check(folder, reference, work):
    env = dict(os.environ, LC_ALL='C')

    def run(argv, data):
        result = subprocess.run(argv, input=data, cwd=work, capture_output=True, env=env, timeout=10)
        return result.returncode, result.stdout, result.stderr

    assert b'0.8.9' in run([reference, '--version'], b'')[1]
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
        expected = run([reference, *args], data)
        for argv in ([folder/'twbox', *args], [folder/args[0], *args[1:]]):
            actual = run(argv, data)
            assert actual == expected, (argv, str(actual)[:120], str(expected)[:120])

    def prefix(argv):
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env) as p:
            try:
                data = p.stdout.read(8192)
                p.stdout.close()
                p.wait(timeout=5)
                return data
            finally:
                if p.poll() is None:
                    p.kill()

    for args in ([], ['Hello', '', 'world']):
        expected = prefix([reference, 'yes', *args])
        assert len(expected) == 8192
        assert prefix([folder/'twbox', 'yes', *args]) == prefix([folder/'yes', *args]) == expected
    print('Toybox 0.8.9 matched', len(cases), 'complete cases and 2 yes prefixes in both builds')


if __name__ == '__main__':
    with TemporaryDirectory() as work:
        check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(work))
