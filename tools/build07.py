"""Rebuild in build/ without changing any reference files. Use the DOS filter ABI for reports."""
from dos06 import image, ROOT
import subprocess
def call(args,data):
    p=subprocess.run(args,input=data,capture_output=True,check=True)
    return p.stdout,p.stderr.decode().strip()
def build07():
    out=ROOT/'build'
    out.mkdir(exist_ok=True)
    src=(ROOT/'src/backend/decode.tw').read_bytes()
    wasm=call(['node',str(ROOT/'tools/twc.js')],src)[0]
    (out/'decode.wasm').write_bytes(wasm)
    for mode in ['64','86','86c','86d']:
        p=out/('decode'+mode+'.bin')
        print(mode,call([ROOT/'build/back',mode,p],wasm)[1])
    raw=(out/'decode86d.bin').read_bytes()
    exe=image(raw)
    (out/'TWD.EXE').write_bytes(exe)
    print('decode.tw',len(src),'decode.wasm',len(wasm),'TWD.EXE',len(exe))
    for filename,t in [('module','frontend'),('decode','decoder')]:
        source=ROOT/'bootstrap/module.wasm' if filename=='module' else out/'decode.wasm'
        report,_=call(['node',ROOT/'tools/decode.js',out/'decode.wasm'],source.read_bytes())
        (out/(t+'.rpt')).write_bytes(report)
if __name__=='__main__': build07()
