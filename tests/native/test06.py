"""E06 trusted fixtures. Use on x86-64 Linux with GNU binutils and DOSBox."""
from pathlib import Path
from dosbox import dosbox
from tempfile import TemporaryDirectory
import os,re,struct,subprocess as sp,shutil
from check import ROOT,call,xt,ZERO
from segments import link
from dos06 import image
from build import mz

def source(src):
    call(['./front','case.wasm'],src.encode())
    return Path('case.wasm').read_bytes()

def translate(wasm,mode='86c'):
    _,log=call(['./back',mode,'case.bin'],wasm)
    raw=Path('case.bin').read_bytes()
    fields={k:int(v) for k,v in re.findall(r'([a-z_]+)=(\d+)',log)}
    assert sum(v for k,v in fields.items() if k.endswith('_bytes'))==len(raw)
    return raw,fields

def boundary():
    # The loop can be skipped or entered once. Its back edge, exit and
    # subsequent call to id all cross the signed displacement boundary.
    for delta,extra in ((-1,'n=n '),(0,'if n {} '),(1,'n=0 ')):
        src='fn id(x:i32)->i32{return x} export fn run(n:i32)->i32{while n {'+extra+'n=n+1 '*8176+'n=0} return id(n)}'
        wasm=source(src)
        if delta==1:
            _,log=call(['./back','86c','large'],wasm,False)
            assert 'code segment limit' in log and Path('large').stat().st_size==65537
            print('PASS 65537 bytes rejected')
            continue
        raw,stats=translate(wasm)
        assert len(raw)==65536+delta and stats['wraps']>=3
        for n in [0,1]:
            assert xt(raw,n,ZERO)==(0,ZERO)
        print('PASS',len(raw),'bytes, wrapped displacements',stats['wraps'],'taken and skipped loop')
    for size in (16,32768,65536):
        exe=mz(bytes(size))
        words=struct.unpack_from('<14H',exe)
        assert words[7]==0x2000+size//16
    for size in (65537,65552):
        try: mz(bytes(size))
        except ValueError: pass
        else: raise AssertionError('oversize MZ')
    # Fill the tail after the raw compiler to exercise the DOS page placement.
    dense=(ROOT/'tests/fixtures/module86d.bin').read_bytes()
    # Locate compiler start independently of padding.
    prefix=image(dense).index(dense)-32
    full=image(dense.ljust(65536-prefix,b'\0'))
    assert len(full)==65536+32
    Path('FULL.EXE').write_bytes(full)
    print('PASS 65536-byte DOS text, aligned overflow rejected')

def segmented(src,name,limit=65536,tool=False):
    wasm=source(src)
    with open('case.wasm','rb') as inp:
        r=link(inp,name+'.EXE','./back',tool,limit)
    data=Path(name+'.EXE').read_bytes()
    h=struct.unpack_from('<14H',data)
    assert h[0]==0x5a4d and h[3]==r['relocations'] and h[12]==28
    assert (h[2]-1)*512+(h[1] or 512)==len(data)
    start=h[4]*16
    assert start>=28+4*h[3]
    seen=set()
    for i in range(h[3]):
        off,seg=struct.unpack_from('<HH',data,28+i*4)
        pos=start+16*seg+off
        assert pos not in seen and data[pos-3]==0x9a
        seen.add(pos)
        dest,cs=struct.unpack_from('<HH',data,pos-2)
        assert data[start+16*cs+dest]==0x55
    print(name,r)
    return wasm,r

def big_source():
    # Each long function contributes over 38 KiB, all increments execute.
    inc='x=x+1 '*4800
    return ('fn add(a:i32,b:i32)->i32{return a+b}\n'
            'fn first(x:i32)->i32{'+inc+'return add(x,7)}\n'
            'fn second(x:i32)->i32{'+inc+'return first(x)}\n'
            'fn third(x:i32)->i32{'+inc+'return second(x)}\n'
            'export fn run(n:i32)->i32{store32(65535,third(n)) return add(load32(65535),0x12340000)}\n')

def fixtures():
    wasm,r=segmented(big_source(),'BIG')
    assert len(r['segments'])==3 and r['near']>=2 and r['far']>=3 and r['exe']>65536
    _,msg=call(['./back','86d','toolarge'],wasm,False)
    assert 'code segment limit' in msg
    want=0x12340000+3*4800+7
    packet=call(['node',str(ROOT/'tools/runner.js'),'case.wasm','0'],ZERO)[0]
    assert struct.unpack_from('<Q',packet)[0]==want
    wasm,r=segmented((ROOT/'src/frontend/module.tw').read_text(),'TWM',4096,True)
    assert wasm==(ROOT/'bootstrap/module.wasm').read_bytes() and len(r['segments'])>1
    assert Path('TWM.EXE').read_bytes()==(ROOT/'tests/fixtures/TWM.EXE').read_bytes()
    with open('case.wasm','rb') as inp:
        try: link(inp,'bad','./back',True,8)
        except ValueError as e: assert 'larger' in str(e)
        else: raise AssertionError('tiny cap')
    huge=source('export fn run(n:i32)->i32{'+'n=n+1 '*8200+'return n}')
    assert 'function exceeds segment' in call(['./back','86m','bad'],huge,False)[1]
    print('PASS oversize single function and too-small cap rejected')
    segmented('export fn run(n:i32)->i32{return load32(131069)}','TRAP')
    Path('MODULE.TW').write_bytes((ROOT/'src/frontend/module.tw').read_bytes())
    Path('RUN.BAT').write_bytes(b'@echo off\r\nbig > big.out\r\nif errorlevel 1 goto end\r\ntrap > trap.out\r\nif errorlevel 3 goto end\r\nif not errorlevel 2 goto end\r\ntwm < module.tw > twm.was\r\nif errorlevel 1 goto end\r\nfull < module.tw > full.was\r\nif errorlevel 1 goto end\r\necho done>ok.txt\r\n:end\r\nexit\r\n')
    wd=os.getcwd()
    sp.run([*dosbox(),'-c',f'mount c "{wd}"','-c','c:','-c','cycles max','-c','run.bat'],
           env=dict(os.environ,HOME=wd,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy'),timeout=70,check=True,capture_output=True)
    assert Path('BIG.OUT').read_bytes()==struct.pack('<I',want)
    assert Path('TRAP.OUT').read_bytes()==b''
    assert Path('TWM.WAS').read_bytes()==wasm==Path('FULL.WAS').read_bytes()
    assert Path('OK.TXT').exists()
    print('PASS DOSBox BIG returned',hex(want),'matching V8, bounds trap exited 2, full and segmented self-builds matched')

def main():
    for t in ('front','back'):
        call(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror',str(ROOT/'seed'/(t+'.c')),'-o',t])
    for mode in ('86','86c','86d'):
        raw,stats=translate((ROOT/'bootstrap/module.wasm').read_bytes(),mode)
        assert raw==(ROOT/'tests/fixtures'/('module'+mode+'.bin')).read_bytes()
        print(mode,len(raw),stats)
    boundary()
    fixtures()

if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    with TemporaryDirectory() as tmp:
        os.chdir(tmp)
        main()
