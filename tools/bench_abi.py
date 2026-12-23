"""Compile the private ABI fixtures on emulated DOS 2 and measure both native images."""
from base64 import b64decode
from collections import Counter
import json
import subprocess
import sys
from tempfile import TemporaryDirectory
from pathlib import Path

from dos import ROOT, build

sys.path.insert(0, str(ROOT/'tests/native'))
from machine import ZERO, run64, xt
from realmode import invoke


def node(*args):
    return json.loads(subprocess.check_output(['node', *args], cwd=ROOT))


def emit(folder, wasm):
    # Run the native emitters even if the host engine rejects the guest's
    # signature. The guest bytes came from the DOS compiler in this run.
    return node('-e', """
        const {readFileSync:read} = require('node:fs');
        const {join} = require('node:path');
        const {filter} = require('./compiler');
        const input = read(process.argv[2]), result = {};
        try { new WebAssembly.Module(input); }
        catch (e) { result.engineError = e.message; }
        for (const name of ['i8086','x86_64']) {
            const tool = read(join(process.argv[1],name+'.wasm'));
            try {
                result[name] = filter(tool,input,name==='i8086'?'-Oz':undefined).toString('base64');
            } catch (e) {
                if (name!=='i8086' || e.status!==12) throw e;
                result[name] = null;
            }
        }
        console.log(JSON.stringify(result));
    """, folder, wasm)


def measure(image, target):
    code = b64decode(image)
    entry = 0xfffc if target=='i8086' else 0xfff8
    low = entry

    def observe(offset, size, write, value):
        nonlocal low
        if write:
            low = min(low, offset)

    if target=='i8086':
        result, memory = xt(code, 19, ZERO, stack_trace=observe)
    else:
        result, memory = run64(code, 19, ZERO, limit=2000000, stack_bytes=65536, stack_trace=observe)
    assert result==66
    return {'bytes':len(code), 'stackWritten':entry-low}, memory


def benchmark(folder):
    bounds, slot = build(folder)
    compiler = (folder/'AWC.EXE').read_bytes()
    for index, case in enumerate(node('tools/bench-abi.js','--fixtures')):
        source, wasm = folder/'IN.TW', folder/f'OUT{index}.WAS'
        source.write_bytes(case['source'].encode('ascii'))
        io = Counter()
        stats = invoke('C',compiler,folder,source,wasm,application=True,overlay=bounds,
                       code_bytes=slot,dos=2,record_io=io,trace=True)
        assert stats['status']==0 and stats['total']<=23504
        if 'wasm' in case:
            assert wasm.read_bytes()==b64decode(case['wasm'])
        images = emit(folder, wasm)
        assert ('engineError' in images)==('error' in case)
        row = {k:case[k] for k in ('value','mode','parameters')}
        row.update(wasmBytes=stats['output'], compilerBytes=stats['total'],
                   compilerStackWritten=stats['stack_used'], scratchBytes=stats['scratch'],
                   codeRead=stats['code'], recordIO=dict(io))
        if 'engineError' in images:
            row['engineError'] = images['engineError']
        row['x86_64'], memory = measure(images['x86_64'],'x86_64')
        if images['i8086'] is None:
            row['i8086'] = {'error':'8086 output capacity'}
        else:
            row['i8086'], other = measure(images['i8086'],'i8086')
            assert other==memory
        yield row


if __name__=='__main__':
    with TemporaryDirectory() as tmp:
        print(json.dumps(list(benchmark(Path(tmp))),indent=2))
