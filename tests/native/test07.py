"""Run only the trusted decoder on supplied fixture bytes. Never execute fixtures."""
from pathlib import Path
import os,struct,re,tempfile
from check import call,ROOT,build,xt,MASK
from test05 import input_memory,host
from roundtrip import leb,sized
from oracle07 import oracle

good=bad=0
def fixture(name,data,error=0,base=4096,out=65536,cap=65536,probe=False,compare=True):
    global good,bad
    mem=input_memory(data,base,out,cap)
    ref=host(['node',str(ROOT/'tools/runner.js'),'m.wasm'],len(data),mem)
    result,after=ref
    status,pos=struct.unpack_from('<I',after,16)[0],struct.unpack_from('<I',after,28)[0]
    assert (status==error if error>=0 else status>0) and pos<=len(data),(name,status,pos,error)
    assert host(['./native'],len(data),mem)==ref,name
    for mode in images:
        assert xt(images[mode],len(data),mem,name if probe and mode=='86d' else None)==ref,(name,mode)
    used=struct.unpack_from('<I',after,20)[0]-out
    assert 0<=used<=cap and (error!=1 or used==0)
    buf=bytearray(mem)
    buf[12:768]=after[12:768]
    buf[out:out+used]=after[out:out+used]
    assert bytes(buf)==after,name
    if error:
        assert result==(-status)&MASK
        bad+=1
        return
    assert result==used and pos==len(data)
    report=after[out:out+used]
    expected,edges,metrics=oracle(data)
    if report!=expected:
        from difflib import unified_diff
        print('\n'.join(unified_diff(expected.decode().splitlines(),report.decode().splitlines()))[:800])
        raise AssertionError(name)
    if compare:
        meta,log=call(['./back','86m','fixture.obj'],data)
        pairs=[(int(a),int(b)) for a,b in re.findall(r'^C (\d+) \d+ (\d+)',meta.decode(),re.M)]
        assert pairs==edges
        m=re.search(r'operands=(\d+) depth=(\d+) fused=\d+ calls=(\d+) memory=(\d+)',log)
        assert tuple(map(int,m.groups()))==metrics,(name,m.groups(),metrics)
    good+=1
    print('PASS',name,len(data),'bytes',report.splitlines()[-1].decode(),'WABT'+(' + C' if compare else ''))
    return report

def wrap(code,locals=b'\0'):
    body=locals+code+b'\x0b'
    return (bytes.fromhex('0061736d01000000 01060160017f017f 03020100 050401010202')
            +b'\x07'+sized(b'\x02\x06memory\x02\0\x03run\0\0')
            +b'\x0a'+sized(b'\x01'+sized(body)))

def main():
    global images
    for t in ('front','back'):
        call(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror',str(ROOT/'seed'/(t+'.c')),'-o',t])
    src=(ROOT/'src/backend/decode.tw').read_bytes()
    build('decoder',src,report=True)
    decoder=(ROOT/'bootstrap/decode.wasm').read_bytes()
    assert decoder==Path('m.wasm').read_bytes()==call(['node',str(ROOT/'tools/twc.js')],src)[0]
    images={mode:Path(mode+'.bin').read_bytes() for mode in ('86','86c','86d')}
    for mode in (*images,'64'): assert Path(mode+'.bin').read_bytes()==(ROOT/'tests/fixtures'/('decode'+mode+'.bin')).read_bytes()
    for name in ('module','decode','lexer','expr','body','boundary','CROSS'):
        folder='bootstrap' if name in ('module','decode') else 'tests/fixtures'
        data=(ROOT/folder/(name+('.WAS' if name=='CROSS' else '.wasm'))).read_bytes()
        report=fixture(name,data,probe=name in ('module','decode'))
        if name in ('module','decode'):
            assert report==(ROOT/'tests/fixtures'/('frontend.rpt' if name=='module' else 'decoder.rpt')).read_bytes()
            assert report.count(b'\nO ')==28
    const=b'\x41\x00'
    data=wrap(const)
    size=len(fixture('minimal',data))
    fixture('last input byte',data,base=131072-len(data),out=768,cap=size)
    fixture('input page split',data,base=65530,out=768,cap=size)
    fixture('output page split',data,out=65530,cap=size)
    fixture('exact end',data,out=131072-size,cap=size)
    vals=[-2147483648,-1048577,-8193,-8192,-65,-64,-1,0,63,64,8191,8192,2147483647]
    for n in vals:
        fixture('signed '+str(n),wrap(b'\x41'+leb(n,True)))
    fixture('padded negative',wrap(bytes.fromhex('41 ff ff ff ff 7f')))
    fixture('xor extension',wrap(const+const+b'\x73'))
    fixture('64 operands',wrap(const*64+b'\x6a'*63))
    fixture('32 frames',wrap((const+b'\x04\x40')*32+b'\x0b'*32+const))
    for i in range(len(data)): fixture('truncation '+str(i),data[:i],-1)
    fixture('bad magic',b'!'+data[1:],3)
    fixture('trailing bytes',data+b'\0',6)
    fixture('section extends past input',data[:9]+leb(65535)+data[10:],6)
    fixture('bad export',data.replace(b'run',b'xun'),3)
    fixture('type index',data.replace(bytes.fromhex('03020100'),bytes.fromhex('03020101')),5)
    fixture('arity',data.replace(bytes.fromhex('60017f'),bytes.fromhex('60097f')),5)
    fixture('page maximum',data.replace(bytes.fromhex('01010202'),bytes.fromhex('01010201')),7)
    fixture('bad local group',wrap(const,b'\x01\x18\x7f'),5)
    for code,err in [('41 808080808000',4),('41 8080808008',4),('41 ffffffff77',4),('20 ffffffff10',4),
                     ('20 01',5),('10 00',5),('6a',9),('45',9),('41 00 41 00',9),('05',10),
                     ('02 40 03 40 41 00 0d 01 0c 00 0b 0b 41 00',10),
                     ('0c 00',10),('0d 01',10),('41 00 04 40 05 05 0b 41 00',10),
                     ('41 00 28 03 00',5),('41 00 2d 01 00',5),('41 00 28 00 fd ff 07',5),
                     ('41 00 0b 00',6),('ff',8),('01',8),('41 00 41 01 6d',8)]:
        fixture('bad '+code,wrap(bytes.fromhex(code)),err)
    fixture('operand ceiling',wrap(const*65+b'\x6a'*64),9)
    fixture('control ceiling',wrap((const+b'\x04\x40')*33+b'\x0b'*33+const),10)
    fixture('input layout',data,1,base=767)
    fixture('overlap',data,1,out=4096)
    fixture('output overflow',data,1,cap=65537)
    for cap in (0,1,size-1): fixture('capacity',data,12,cap=cap)
    print('PASS',good,'valid reports,',bad,'rejections, full memory and result on V8, Linux x86-64, 86, 86c, 86d')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        main()
