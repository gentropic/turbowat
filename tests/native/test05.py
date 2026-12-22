"""E05 trusted compiler fixtures, self-build and generated program tests."""
from pathlib import Path
import os, tempfile, struct, hashlib, random
from check import ROOT, build, xt, ZERO, MASK, call

def host(cmd,n,mem):
    packet=call(cmd+[str(n)],bytes(mem))[0]
    return struct.unpack_from('<Q',packet)[0],packet[8:]

def js(filename):
    return ['node',str(ROOT/'tools/runner.js'),filename]

def input_memory(src,base=4096,out=65536,cap=65536):
    mem=bytearray([0xa5])*131072
    struct.pack_into('<3I',mem,0,base,out,cap)
    mem[base:base+len(src)]=src
    return bytes(mem)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def bootstrap():
    global images
    for t in ('front','back'):
        call(['gcc','-std=c99','-Os','-Wall','-Wextra','-Werror',str(ROOT/'seed'/(t+'.c')),'-o',t])
    src=(ROOT/'src/frontend/module.tw').read_bytes()
    build('E05',src,report=True)
    seed=Path('m.wasm').read_bytes()
    assert seed==(ROOT/'bootstrap/module.wasm').read_bytes()
    images={m:Path(m+'.bin').read_bytes() for m in ('64','86','86c','86d')}
    for m,img in images.items(): assert img==(ROOT/'tests/fixtures'/('module'+m+'.bin')).read_bytes()
    # Feed each actual previous output into a new engine instance.
    mem=input_memory(src)
    Path('f1').write_bytes(seed)
    for i in (1,2):
        n,data=host(js('f'+str(i)),len(src),mem)
        product=data[65536:65536+n]
        assert n==len(seed) and product==seed
        Path('f'+str(i+1)).write_bytes(product)
        print('F'+str(i+1),n,digest(product))
    for mode in ('86d','86c','86','64'):
        call(['./back',mode,'stage2.bin'],Path('f2').read_bytes())
        assert images[mode]==Path('stage2.bin').read_bytes()
    print('PASS rebuilt native images using C backend')
    # Exercise a changed source so a seed-only replay cannot pass.
    changed=src.replace(b'return p\n}',b'return p+0\n}',1)
    assert changed!=src
    other=test(changed)
    assert other!=seed
    n,data=host(js('program.wasm'),len(src),mem)
    assert n==len(seed) and data[65536:65536+n]==seed
    print('PASS altered frontend',len(other),'bytes reproduced the original compiler')

success=errors=calls=0
def test(source,oracle=None,err=0,base=4096,out=65536,cap=65536,probe='',compare=True,values=(-7,0,1,8,19)):
    global success,errors,calls
    src=source.encode() if isinstance(source,str) else source
    if compare: call(['./front','ref'],src,not err)
    mem=input_memory(src,base,out,cap)
    result=host(js('f1'),len(src),mem)
    status,after=result
    code,cur,pos=struct.unpack_from('<3I',after,16)
    assert code==err and status==((-err if err else cur-out)&MASK),(src[:90],err,status,code,pos)
    assert pos<=len(src) and out<=cur<=out+cap
    if err==8: assert cur==out
    buf=bytearray(mem)
    buf[12:2624]=after[12:2624]
    buf[out:cur]=after[out:cur]
    assert bytes(buf)==after,src[:60]
    for cmd in (js('f2'),js('f3'),['./native']):
        assert host(cmd,len(src),mem)==result,(cmd,src[:70])
    if probe:
        print(probe,'source',len(src),'output',status,'op bytes',struct.unpack_from('<I',after,28)[0]-800,
              'control bytes',struct.unpack_from('<I',after,920)[0]-888)
    for mode in ('86','86c','86d'):
        actual=xt(images[mode],len(src),mem,probe+' '+mode if probe and mode=='86d' else None)
        assert actual==result,(mode,src[:60],status,actual[0])
    if err:
        errors+=1
        return
    wasm=after[out:cur]
    assert pos==len(src) and compare and wasm==Path('ref').read_bytes(),src[:80]
    Path('program.wasm').write_bytes(wasm)
    success+=1
    call(['./back','86d','compiled.bin'],wasm)
    if oracle is not None:
        code=Path('compiled.bin').read_bytes()
        for n in values:
            got=host(js('program.wasm'),n&MASK,ZERO)
            assert got[0]==oracle(n)&MASK,(src,n,got[0],oracle(n))
            assert xt(code,n&MASK,ZERO)==got,(src,n)
            calls+=1
    return wasm

def program(expr,defs=''):
    return defs+' export fn run(n:i32)->i32{return '+expr+'}'

def suite():
    bootstrap()
    for label in ('module','lexer','expr','body','sum'):
        source='examples' if label=='sum' else 'src/frontend'
        wasm=test((ROOT/source/(label+'.tw')).read_bytes(),probe=label)
        folder='bootstrap' if label=='module' else 'tests/fixtures'
        if label!='sum': assert wasm==(ROOT/folder/(label+'.wasm')).read_bytes()
    size=len(test(program('n'),lambda n:n))
    test(program('n'),lambda n:n,cap=size,out=131072-size)
    test(program('n'),lambda n:n,base=131072-len(program('n')),out=2624,cap=size)
    test(program('n*n'),lambda n:n*n,out=65531)
    test(program('n+42'),lambda n:n+42,base=65530,out=2624,cap=1024)
    for cap in (0,11,12,14,15,size-1): test(program('n'),err=6,cap=cap,compare=False)
    test(program('n'),base=2623,err=8,compare=False)
    test(program('n'),out=4097,cap=500,err=8,compare=False)
    test(program('n'),cap=65537,err=8,compare=False)
    defs='fn z()->i32{return 5} fn sub(x:i32,y:i32)->i32{return x-y} fn twice(a:i32)->i32{return a+a}'
    test(program('sub(twice(n),sub(z(),n))',defs),lambda n:3*n-5)
    test(program('sub((n+2)*3, -twice(z()))',defs),lambda n:(n+2)*3+10)
    test(program('twice // c\n (twice(n))',defs),lambda n:4*n)
    test(program('!sub(n,z())',defs),lambda n:int(n==5))
    test('export fn run(x:i32)->i32 { store32(65535,x) store8(65536,0xab) return load32(65535) }',
         lambda n:n&~0xff00|0xab00)
    test('export fn run(x:i32)->i32{store32(12,42) store8(load32(12),x) return load8(42)}',lambda n:n&255)
    params=','.join('v%d:i32'%i for i in range(8))
    test(program('f(n,1,2,3,4,5,6,n*2)','fn f('+params+')->i32{return v7-v0}'),lambda n:n)
    defs48=''.join('fn f%d()->i32{return %d}'%(i,i) for i in range(47))
    test(program('f46()+n',defs48),lambda n:n+46,probe='48 functions')
    test(program('n',defs48+'fn extra()->i32{return 0}'),err=16)
    test(program('n','fn f('+params+',w:i32)->i32{return 1}'),err=16)
    for expr,error in [('z(1)',9),('twice(1,2)',17),('sub(n)',17),('sub(n,)',1),
                       ('sub(,n)',1),('sub((n,n),n)',17),('twice()',1),('z',9),
                       ('run(n)',3),('load8()',1),('load32(n,2)',17)]:
        test(program(expr,defs),err=error)
    for src,err in [('',18),('fn a()->i32{return 1}',18),
          ('export fn run()->i32{return 1}',18),('export fn another(n:i32)->i32{return n}',18),
          ('export fn run(n:i32,n:i32)->i32{return n}',10),
          ('export fn run(let:i32)->i32{return 1}',10),
          ('export fn run(n:i64)->i32{return n}',9),
          ('export fn run(n:i32)- >i32{return n}',9),
          ('export fn run(n:i32)->i32{const y=1 y=n return y}',12),
          ('export fn run(n:i32)->i32{store8(1) return n}',2),
          (program('n','fn f()->i32{return g()} fn g()->i32{return 1}'),3),
          (program('n','fn a()->i32{return 1} fn a()->i32{return 2}'),10),
          (program('n')+' n',15)]:
        test(src,err=err)
    rng=random.Random(5)
    for _ in range(18):
        x,y=rng.randrange(1,200),rng.randrange(1,200)
        test(program(f'sub(twice(n+{x}),sub({y},n))',defs),lambda n:3*n+2*x-y)
    print('PASS',success,'complete modules matching seed,',errors,'errors, F1/F2/F3 + native Linux + three emulated 8086 paths')
    print('PASS',calls,'generated calls each in V8 and emulated dense 8086')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('assertions required')
    with tempfile.TemporaryDirectory() as d:
        os.chdir(d)
        suite()
