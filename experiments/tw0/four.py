"""Expand the fixed port16 register conventions to LOAD8, STORE8, SUB, JNEG.

This is an offline assembly listing generator, not part of the CPU.
z stays zero, one stays +1, four becomes -1. k is scratch throughout.
Word transfers may clobber a, b, lr and consume v on a store. Logic
operations may clobber a, b and lr. All branches use absolute labels.
"""


def lower(source):
    out = []
    emit = out.append

    def mark(name):
        emit(name+':')

    def sub(d, s):
        emit(f'sub {d} {s}')

    def neg(d, label):
        emit(f'jneg {d} {label}')

    def jump(label):
        neg('four', label)

    def zero(d):
        sub(d, d)

    def add(d, s):
        zero('k')
        sub('k', s)
        sub(d, 'k')

    def copy(d, s):
        if d != s:
            zero(d)
            add(d, s)

    def const(d, n):
        zero(d)
        for i, digit in enumerate(bin(abs(n))[2:]):
            if i:
                add(d, d)
            if digit == '1':
                sub(d, 'one' if n < 0 else 'four')

    def read(d, addr, advance):
        # Accumulate bytes from high to low, restoring addr or advancing by 4.
        for _ in range(3):
            sub(addr, 'four')
        emit(f'load8 {d} {addr}')
        for _ in range(3):
            sub(addr, 'one')
            emit('load8 b '+addr)
            for _ in range(8):
                add(d, d)
            add(d, 'b')
        if advance:
            for _ in range(4):
                sub(addr, 'four')

    def take_bit(src, dest):
        label = 'bit'+str(len(out))
        neg(src, label)
        sub(dest, 'one')
        mark(label)
        sub(dest, 'four')

    def write():
        # Store the low byte directly. Peel the other bytes off the high end.
        emit('store8 a v')
        for _ in range(3):
            sub('a', 'four')
        for _ in range(3):
            zero('b')
            const('lr', -8)
            loop = 'pack'+str(len(out))
            mark(loop)
            add('b', 'b')
            take_bit('v', 'b')
            add('v', 'v')
            sub('lr', 'four')
            neg('lr', loop)
            emit('store8 a b')
            sub('a', 'one')

    def logic(op, d, s):
        # Consume the sign bits of two private copies, MSB first.
        copy('a', d)
        if s:
            copy('b', s)
        zero(d)
        const('lr', -31 if op == 'shr' else -32)
        loop = 'logic'+str(len(out))
        mark(loop)
        add(d, d)
        if op == 'shr':
            take_bit('a', d)
        else:
            neg('a', loop+'high')
            if op == 'xor':
                neg('b', loop+'set')
            jump(loop+'end')
            mark(loop+'high')
            if op == 'and':
                neg('b', loop+'set')
                jump(loop+'end')
            else:
                neg('b', loop+'end')
            mark(loop+'set')
            sub(d, 'four')
            mark(loop+'end')
            add('b', 'b')
        add('a', 'a')
        sub('lr', 'four')
        neg('lr', loop)

    # LOAD8 one z encodes as 01 00. Reading address zero loads +1.

    for line in source.splitlines():
        words = line.partition('#')[0].split()
        if not words:
            continue
        if words[0].endswith(':'):
            emit(words[0])
            continue
        op, d, *args = words
        s = args[0] if args else None
        emit('# '+line)
        if words == ['load8', 'one', 'z']:
            emit(line)
            sub('four', 'one')
        elif op == 'const':
            if d not in ('lr', 'k', 'four'):
                const(d, int(s, 0))
        elif op in ('load8', 'store8', 'sub', 'jneg'):
            emit(line)
        elif op == 'mov':
            copy(d, s)
        elif op == 'add':
            if s in ('one', 'four'):
                for _ in range(1 if s == 'one' else 4):
                    sub(d, 'four')
            else:
                add(d, s)
        elif op == 'jmp' and d in ('lr', 'k'):
            jump('result' if d == 'lr' else 'next')
        elif op == 'jz':
            if d == 'z':
                jump(s)
            else:
                # Exclude negatives first, including INT_MIN.
                skip = 'nonzero'+str(len(out))
                neg(d, skip)
                copy('lr', d)
                sub('lr', 'one')
                neg('lr', s)
                mark(skip)
        elif op in ('and', 'xor', 'shr'):
            logic(op, d, s)
        elif op == 'pop' and s in ('sp', 'ip'):
            read(d, s, True)
        elif words == ['load32', 'v', 'v']:
            copy('a', 'v')
            read('v', 'a', False)
        elif op == 'push' and d == 'sp':
            copy('v', s)
            for _ in range(4):
                sub('sp', 'one')
            copy('a', 'sp')
            write()
        elif op == 'store32':
            copy('a', d)
            copy('v', s)
            write()
        else:
            raise ValueError(line)
    return '\n'.join(out)+'\n'
