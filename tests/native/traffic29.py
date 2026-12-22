"""Count guest data transfers separately from stack traffic for the XT kernels."""
from collections import Counter

from check import ZERO, xt
from speed26 import CASES, SRC, answer
from test08 import node


def traffic(case):
    n = CASES[case]
    wasm = node('twc.js', (SRC/(case+'.tw')).read_bytes())
    raw = node('emit86.js', wasm, '-O2')
    linear, stack = Counter(), Counter()

    def data_access(addr, size, write, value):
        assert size == 1 and addr < 65536
        linear[write] += size

    def stack_access(addr, size, write, value):
        stack[write] += size

    result, _ = xt(raw, n, ZERO, trace=data_access, stack_trace=stack_access)
    assert result == answer(case, n)
    return linear[False], linear[True], stack[False], stack[True]


if __name__ == '__main__':
    print('kernel,linear_read,linear_write,stack_read,stack_write')
    for name in ('sieve', 'sort'):
        print(name, *traffic(name), sep=',')
