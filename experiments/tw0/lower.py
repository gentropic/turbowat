"""Translate trusted, already validated TurboWAT seed Wasm to TW0."""
from struct import pack, pack_into

(STOP, LIT, GET, PUT, LOAD, BYTE, STORE, STORE8, ADD, SUB, MUL, AND, OR,
 XOR, SAR, EQZ, LT, GT, JMP, BZ, CALL, ENTER, RET) = range(23)

OPS = {
    69: [EQZ], 70: [SUB, EQZ], 71: [SUB, EQZ, EQZ],
    72: [LT], 74: [GT], 76: [GT, EQZ], 78: [LT, EQZ],
    106: [ADD], 107: [SUB], 108: [MUL], 113: [AND], 114: [OR],
    115: [XOR], 117: [SAR]
}


class Reader:
    def __init__(self, data):
        self.data = data
        self.p = 0

    def take(self, n):
        if n > len(self.data) - self.p:
            raise ValueError("truncated Wasm")
        self.p += n
        return self.data[self.p-n:self.p]

    def byte(self):
        return self.take(1)[0]

    def num(self, signed=False):
        value = 0
        for shift in range(0, 35, 7):
            b = self.byte()
            value |= (b & 127) << shift
            if b < 128:
                if signed and b & 64:
                    value -= 128 << shift
                return value
        raise ValueError("bad LEB")

    def field(self):
        return self.take(self.num())

    def done(self):
        if self.p != len(self.data):
            raise ValueError("unexpected trailing bytes")


PROFILES = ('tiny', 'base', 'dense')


def lower(wasm, profile='base'):
    if profile not in (*PROFILES, 'console'):
        raise ValueError("unknown TW0 profile")
    width = 2 if profile == 'dense' else 4
    compact = profile != 'tiny'
    r = Reader(wasm)
    if r.take(8) != b'\0asm\1\0\0\0':
        raise ValueError("expected Wasm v1")
    sections = {}
    while r.p < len(wasm):
        kind = r.byte()
        payload = r.field()
        if not kind:
            continue
        if kind not in (1, 3, 5, 7, 10) or kind in sections:
            raise ValueError(f"unsupported section {kind}")
        sections[kind] = Reader(payload)
    if sections.keys() != {1, 3, 5, 7, 10}:
        raise ValueError("missing seed section")
    types, funcs, mem, exports, bodies = (sections[i] for i in (1, 3, 5, 7, 10))
    arity = []
    for _ in range(types.num()):
        if types.byte() != 96:
            raise ValueError("expected function")
        n = types.num()
        if any(t != 127 for t in types.take(n)) or types.num() != 1 or types.byte() != 127:
            raise ValueError("need i32 arguments and one i32 result")
        arity.append(n)
    args = [arity[funcs.num()] for _ in range(funcs.num())]
    if [mem.num() for _ in range(4)] != [1, 1, 2, 2]:
        raise ValueError("need fixed two-page memory")
    entry = None
    for _ in range(exports.num()):
        name, kind, index = exports.field(), exports.byte(), exports.num()
        if name == b'run' and kind == 0:
            entry = index
    if entry is None or args[entry] != 1 or bodies.num() != len(args):
        raise ValueError("need run(i32) and complete code")
    out = bytearray()
    starts, calls = [], []

    def literal(x):
        if compact and (-29 if profile == 'console' else -32) <= x <= 72:
            out.append(x+55)
        else:
            out.append(LIT)
            out.extend(pack('<I', x & 0xffffffff))

    def branch(op):
        out.append(op)
        out.extend(bytes(width))
        return len(out)-width

    def patch(at, target):
        delta = target-at-width
        if width == 2 and not -32768 <= delta < 32768:
            raise ValueError("displacement too large for dense encoding, use base")
        pack_into('<h' if width == 2 else '<i', out, at, delta)

    calls.append((branch(CALL), entry))
    out.append(STOP)
    for argc in args:
        body = Reader(bodies.field())
        starts.append(len(out))
        count = 0
        for _ in range(body.num()):
            count += body.num()
            if body.byte() != 127:
                raise ValueError("non-i32 local")
        literal(count)
        out.append(ENTER)
        blocks = []
        while True:
            op = body.byte()
            if op in (2, 3, 4):
                if body.byte() != 64:
                    raise ValueError("expected empty block type")
                blocks.append((op, len(out), [branch(BZ)] if op == 4 else []))
            elif op == 5:
                kind, _, pending = blocks.pop()
                if kind != 4:
                    raise ValueError("unexpected else")
                blocks.append((5, 0, [branch(JMP)]))
                patch(pending[0], len(out))
            elif op == 11:
                if not blocks:
                    break
                for at in blocks.pop()[2]:
                    patch(at, len(out))
            elif op in (12, 13):
                kind, head, pending = blocks[-1-body.num()]
                if op == 13:
                    out.append(EQZ)
                at = branch(BZ if op == 13 else JMP)
                if kind == 3:
                    patch(at, head)
                elif kind == 2:
                    pending.append(at)
                else:
                    raise ValueError("unsupported branch target")
            elif op == 16:
                calls.append((branch(CALL), body.num()))
            elif op in (32, 33):
                i = body.num()
                # Saved frame and return PC occupy slots zero and one.
                slot = argc+1-i if i < argc else argc-1-i
                if compact and op == 32 and -64 <= slot <= 63:
                    out.append(slot+192)
                else:
                    literal(slot)
                    out.append(GET if op == 32 else PUT)
            elif op in (40, 45, 54, 58):
                body.num()
                if body.num():
                    raise ValueError("expected zero memory offset")
                out.append({40: LOAD, 45: BYTE, 54: STORE, 58: STORE8}[op])
            elif op == 65:
                literal(body.num(signed=True))
            elif op in OPS:
                out.extend(OPS[op])
            else:
                raise ValueError(f"unsupported opcode {op:#x}")
        body.done()
        literal(argc)
        out.append(RET)
    for at, callee in calls:
        patch(at, starts[callee])
    for section in sections.values():
        section.done()
    return bytes(out)
