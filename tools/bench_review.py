"""Reproduce the DOS lookup and native stack measurements in REVIEW.md."""
from base64 import b64decode
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from dos import ROOT, build

sys.path.insert(0,str(ROOT/'tests/native'))
from machine import ZERO, host, js, run64, xt
from realmode import invoke


def native(folder,images):
    for name,case in images.items():
        wasm = folder/'example.wasm'
        wasm.write_bytes(b64decode(case['wasm']))
        arg = {'points':2,'abi/scene':5}.get(name,20)
        expected = host(js(wasm),arg,ZERO)
        for mode in ('plain','Oz','O2','x64'):
            code = b64decode(case[mode])
            writes = Counter()

            def observe(offset,size,write,value):
                if write:
                    writes['bytes'] += size
                    writes['ops'] += 1

            if mode=='x64':
                result = run64(code,arg,ZERO,limit=2000000,stack_trace=observe)
            else:
                result = xt(code,arg,ZERO,stack_trace=observe)
            assert result==expected
            print(name,mode,len(code),dict(writes),flush=True)


def lookup(folder,scaling):
    bounds,slot = build(folder)
    exe = (folder/'AWC.EXE').read_bytes()
    for row in scaling:
        for name in ('locals','scoped','fields'):
            src,wasm,ref = folder/'case.tw',folder/'case.wasm',folder/'case.ref'
            src.write_bytes(row[name].encode('ascii'))
            subprocess.run(['node','tw.js','compile',src,'-o',ref],cwd=ROOT,check=True)
            io = Counter()
            result = invoke('C',exe,folder,src,wasm,application=True,overlay=bounds,
                            code_bytes=slot,dos=2,record_io=io,trace=True)
            assert result['status']==0 and wasm.read_bytes()==ref.read_bytes()
            print(name,row['n'],result['code'],result['scratch'],dict(io),flush=True)
            wasm.unlink()


if __name__=='__main__':
    data = json.loads(subprocess.check_output(['node','tools/bench_review.js','--fixtures'],cwd=ROOT))
    with TemporaryDirectory() as tmp:
        native(Path(tmp),data['images'])
        lookup(Path(tmp),data['scaling'])
