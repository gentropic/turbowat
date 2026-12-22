"""Rebuild in the release directory. Use the DOS filter ABI for reports."""
from dos06 import image, ROOT
import subprocess
def call(args,data):
    p=subprocess.run(args,input=data,capture_output=True,check=True)
    return p.stdout,p.stderr.decode().strip()
def build07():
    src=(ROOT/'decode.tw').read_bytes()
    wasm=call(['node',str(ROOT/'twc.js')],src)[0]
    (ROOT/'decode.wasm').write_bytes(wasm)
    for mode in ['64','86','86c','86d']:
        p=ROOT/('decode'+mode+'.bin')
        print(mode,call([ROOT/'back',mode,p],wasm)[1])
    raw=(ROOT/'decode86d.bin').read_bytes()
    exe=image(raw)
    (ROOT/'TWD.EXE').write_bytes(exe)
    print('decode.tw',len(src),'decode.wasm',len(wasm),'TWD.EXE',len(exe))
    for filename,t in [('module','frontend'),('decode','decoder')]:
        (ROOT/(t+'.rpt')).write_bytes(call(['node',str(ROOT/'decode.js')],(ROOT/(filename+'.wasm')).read_bytes())[0])
if __name__=='__main__': build07()
