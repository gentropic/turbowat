"""Check raw memory bounds natively at the exact edges, before and after growth.

    python tests/bounds09.py TWMAKE

Accesses around the end of memory and at wrapping addresses must succeed or
trap exactly as Wasm defines. Uses the standard library alone.
"""
import os, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main(tool):
    env = {k: os.environ[k] for k in ('SYSTEMROOT',) if k in os.environ} | {'PATH': ''}
    cases = []
    for limits, grow in (('2 2', 0), ('2 5', 0), ('2 5', 2)):
        end = 65536*(1 + grow)
        for op, width in (('load8', 1), ('load32', 4), ('store8', 1), ('store32', 4)):
            for at in sorted({end-width-1, end-width, end-width+1, end-1, end, -1, -width, -65536, -65537, 2**31-1}):
                cases.append((limits, grow, op, width, at, end))
    with tempfile.TemporaryDirectory() as temp:
        def check(numbered):
            i, (limits, grow, op, width, at, end) = numbered
            use = f'return {op}(p)+7' if op.startswith('load') else f'{op}(p,5)\nreturn load8(p)+2'
            source, program = Path(temp)/f'e{i}.tw', Path(temp)/f'e{i}.exe'
            # Compute the address at run time. The function hides the constant.
            address = f'0-{1-at}' if at < 0 else at-1
            growth = f'_ = memgrow({grow})\n' if grow else ''
            source.write_text(f'edition 0.9\nmemory {limits}\nframes area32 auto\nfn id(x:i32)->i32 {{ return x }}\n'
                              f'export fn run(n:i32)->i32 {{\n{growth}let p = id({address})+1\n{use}\n}}\n', newline='\n')
            subprocess.run([tool, '--make', program, source], env=env, check=True, stdout=subprocess.DEVNULL)
            got = subprocess.run([program], env=env, capture_output=True, timeout=30)
            inside = 0 <= at <= end-width
            want = (0, b'7') if inside else (70, b'')
            return None if (got.returncode, got.stdout.strip()) == want else (cases[i], got, want)
        with ThreadPoolExecutor(8) as pool:
            wrong = [w for w in pool.map(check, enumerate(cases)) if w]
    assert not wrong, (len(wrong), wrong[:5])
    print(f'{len(cases)} memory edges passed on {sys.platform}')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve())
