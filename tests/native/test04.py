"""Trusted fixtures only. Assertions required. Work in a fresh temp directory."""
import os,struct,tempfile,json,random
from pathlib import Path
from check import ROOT,call,build,xt,ZERO,MASK
from test03 import signed

def record(m):
    p=8
    def u():
        nonlocal p
        x=0
        for k in range(5):
            b=m[p];p+=1
            x|=(b&127)<<(7*k)
            if b<128: return x
        raise ValueError()
    while True:
        section=m[p];p+=1
        size=u()
        if section==10: break
        p+=size
    assert p+size==len(m) and u()==1
    return m[p:]

cases=valid=compared=executions=0
def test(src,oracle=None,error=0,offset=None,start=1024,out=98304,cap=32768,
         probe='',compare=True,values=(-8,0,1,5,13)):
    global cases,valid,compared,executions
    src=src.encode()
    if compare:
        call(['./front','seed.wasm'],b'export fn run(n:i32)->i32 '+src,not error)
    buf=bytearray([0xa5])*131072
    struct.pack_into('<3I',buf,0,start,out,cap)
    buf[start:start+len(src)]=src
    mem=bytes(buf)
    def host(cmd):
        data=call(cmd+[str(len(src))],mem)[0]
        return struct.unpack_from('<Q',data)[0],data[8:]
    expected=host(['node',str(ROOT/'tools/runner.js'),'body.wasm'])
    status,after=expected
    count,err,cursor,pos,peak=struct.unpack_from('<5I',after,12)
    blocks=struct.unpack_from('<I',after,920)[0]-888
    assert err==error and status==((-error if error else cursor-out)&MASK),(src[:160],err,pos,error,status)
    assert 0<=pos<=len(src) and (offset is None or offset==pos),(src,offset,pos)
    assert 1<=count<=24 and 0<=blocks<=31 and 800<=peak<=862 and out<=cursor<=out+cap
    if error==8: assert cursor==out
    buf[12:924]=after[12:924]
    buf[out:cursor]=after[out:cursor]
    assert bytes(buf)==after,src
    assert host(['./native'])==expected,src
    if probe: print(probe,'input',len(src),'body',cursor-out,'operators',peak-800,'control',blocks,'slots',count)
    for mode in ('86','86c','86d'):
        got=xt(images[mode],len(src),mem,mode+' '+probe if probe else None)
        assert got==expected,(src,mode,status,got[0])
    cases+=1
    if error: return
    assert pos==len(src)
    body=after[out:cursor]
    if compare:
        ref=record(Path('seed.wasm').read_bytes())
        assert body==ref,(src,body.hex(),ref.hex())
        compared+=1
    checks=[[n,signed(oracle(n))] for n in values]
    wasm=call(['node',str(ROOT/'tools/body.js'),json.dumps(checks)],body)[0]
    call(['./back','86d','new.bin'],wasm)
    executable=Path('new.bin').read_bytes()
    for n,value in checks:
        r,data=xt(executable,n&MASK,ZERO)
        assert r==value&MASK and data==ZERO,(src,n,value,r)
        executions+=1
    valid+=1
    return len(body)

def suite():
    global images
    for t in ('front','back'):
        call(['gcc','-Os','-Wall','-Wextra','-Werror','-std=c99',str(ROOT/'seed'/(t+'.c')),'-o',t])
    build('body',(ROOT/'src/frontend/body.tw').read_bytes(),report=True)
    images={k:Path(k+'.bin').read_bytes() for k in ['86','86c','86d']}
    assert images['86c']==(ROOT/'tests/fixtures/body86.bin').read_bytes()
    Path('body.wasm').write_bytes(Path('m.wasm').read_bytes())
    assert Path('body.wasm').read_bytes()==(ROOT/'tests/fixtures/body.wasm').read_bytes()
    square=(ROOT/'examples/sum.tw').read_text().split('-> i32 ',1)[1]
    test(square,lambda n:max(n,0)**2,probe='sum')
    test('{let x=0 while n>0 {if n&1 {x=x+n} else {x=x-1} n=n-1} return x}',
         lambda n:sum(i if i%2 else -1 for i in range(1,n+1)),probe='loop-if')
    test('{let x=0 while n>0 {let x=1} return x}',error=13)
    test('{let i=n let j=0 let x=0 while i>0 {j=i while j>0 {x=x+1 j=j-1} i=i-1} return x}',
         lambda n:max(0,n)*(n+1)//2)
    test('{if n {if n<0 {n=1} else {n=2}} else {n=3} return n}',lambda n:1 if n<0 else 2 if n else 3)
    test('{if n {if n<0 {n=1}} else {n=3} return n}',lambda n:1 if n<0 else n or 3)
    test('{if n {} if !n {} else {} while 0 {} return n}',lambda n:n)
    test('{const iffy:i32=7 let return2=iffy*n n=return2 return n}',lambda n:7*n,start=65531)
    test('{// hi\r\n const x // type\n : i32 = 0x80000000 return x >> n} //done',lambda n:-2147483648>>(n&31),out=65534)
    test('{return -~n}',lambda n:n+1,start=131072-len('{return -~n}'),out=928)
    L=test('{return n}',lambda n:n)
    test('{return n}',lambda n:n,out=131072-L,cap=L)
    for k in range(L): test('{return n}',error=6,cap=k,compare=False)
    test('{return n}',error=8,start=927,compare=False)
    test('{return n}',error=8,out=1025,compare=False)
    test('{return n}',error=8,out=131071,cap=2,compare=False)
    for src,code,offset in [
        ('',9,0),('{}',13,1),('{return}',1,7),('{return n',9,9),('{return n} n',15,11),
        ('{let n=1 return n}',10,5),('{let x=x return n}',3,8),('{const a=1 a=2 return n}',12,11),
        ('{let x:i64=1 return n}',9,7),('{x=3 return n}',3,1),('{n=2 let x=3 return n}',13,5),
        ('{if n return n}',9,6),('{else {} return n}',13,1),('{if n {return n} return n}',13,7),
        ('{return a}',3,9),('{return 1<2<3}',7,11),('{let x=1 let x=0 return x}',10,13),
        ('{return 0x}',4,10),('{return n=1}',2,9),('{let '+'x'*32+'=1 return n}',10,5)]:
        test(src,error=code,offset=offset)
    for reserved in 'if else while fn let const return export i32 load8 load32 store8 store32 import declare'.split():
        test('{let '+reserved+'=1 return n}',error=10,offset=5)
    decl=''.join('let v%d=%d '%(i,i) for i in range(23))
    test('{'+decl+'v22=v22+n return v22}',lambda n:n+22,probe='full-locals')
    test('{'+decl+'let z=1 return n}',error=11)
    test('{'+'if n {'*31+'}'*31+'return n}',lambda n:n,probe='deep')
    test('{'+'if n {'*32+'}'*32+'return n}',error=14)
    test('{return '+'('*31+'n'+')'*31+'}',lambda n:n,probe='parens')
    test('{return '+'('*32+'n'+')'*32+'}',error=5)
    test('{'+'n=n+1 '*300+'return n}',lambda n:n+300,probe='flat')
    rng=random.Random(404)
    for _ in range(48):
        x=rng.randrange(1,256);y=rng.randrange(1,256);z=rng.randrange(1,256)
        src='{const a='+str(x)+' let s=n*'+str(y)+' if (s&1)==0 {s=s+a} else {s=s-'+str(z)+'} return s^n}'
        test(src,lambda n:(n*y+(x if (n*y)&1==0 else -z))^n,values=(-2147483648,-1,0,27,2147483647))
    print('PASS',cases,'compiler cases in V8, x86-64, 86, 86c, 86d with complete memory comparison')
    print(valid,'valid,',compared,'matching body records,',cases-valid,'negative cases')
    print(executions,'generated calls each in V8 and dense 8086')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        suite()
