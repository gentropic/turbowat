"""E55. Share BP-relative loads in the experimental dense 8086 emitter."""
import subprocess

from build18 import ROOT, loader, stage


def source(stream):
    if stream:
        text = subprocess.check_output(
            ['node', '-e', "process.stdout.write(require('./tools/output17').source('emit86'))"],
            cwd=ROOT).decode().replace('\r\n', '\n')
    else:
        text = (ROOT/'src/backend/emit86.tw').read_text()

    return share_loads(text).encode()


def share_loads(text, *, inline=False):
    def edit(old, new):
        nonlocal text
        if text.count(old) != 1:
            raise ValueError(f'Unexpected E55 source at {old!r}')
        text = text.replace(old, new)

    # These helper IDs are internal. The decoder still rejects unsupported
    # Wasm instructions before they can reach operation().
    edit('        else { z = binary(op) }', '''        else {
            if (op>=79) & (op<=99) { z = getslot(4*(op-91)) }
            else { z = binary(op) }
        }''')
    body = '''    let z = 0
    if dense & (d>=-48) { z = operation(91+(d>>2),1) }
    else { z = getslot(d) }'''
    if inline:
        edit('    let z = getslot(d)', body)
    else:
        edit('fn flush(', 'fn fetchSlot(d:i32,dense:i32) -> i32 {\n'+body+'\n    return z\n}\n\nfn flush(')
        edit('    let z = getslot(d)', '    let z = fetchSlot(d,dense)')
    return text


def build(folder):
    folder.mkdir(parents=True, exist_ok=True)
    seed = ROOT/'bootstrap/module.wasm'
    emitter = folder/'emit55.wasm'
    emitter.write_bytes(stage('twc.js', source(False), seed))
    compiler = subprocess.check_output(
        ['node', '-e', "process.stdout.write(require('./tools/slice54').frontend())"], cwd=ROOT)
    for name, src, cap in [('TWE', source(True), 16384), ('AWC', compiler, 18432)]:
        wasm = stage('twc.js', src, seed)
        # The old emitter builds TWE. Only AWC needs the new emitter.
        raw = stage('emit86.js', wasm, '-Oz', *([emitter] if name == 'AWC' else []))
        if len(raw) >= cap:
            raise ValueError(f'{name} needs {len(raw)} bytes, slot {cap}')
        for ext, data in [('TW', src), ('WAS', wasm), ('BIN', raw)]:
            (folder/f'{name}.{ext}').write_bytes(data)
    (folder/'TWE.EXE').write_bytes(loader('E', 4))
    (folder/'AWC.EXE').write_bytes(loader('C', 3, application_tools=True, named=True,
                                          packed=True, wide=True))
    example = (ROOT/'tests/fixtures/sum54.tw').read_bytes()
    (folder/'SUM.TW').write_bytes(example)
    (folder/'SUM.WAS').write_bytes(stage('slice54.js', example))


if __name__ == '__main__':
    build(ROOT/'build/e55')
