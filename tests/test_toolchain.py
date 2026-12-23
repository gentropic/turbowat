"""Compare the same program across Wasm and both native targets."""
from collections import Counter
from hashlib import sha256
import json
import struct
import subprocess
import pytest

from dos import build
from machine import MASK, TRAP, ZERO, ROOT, xt, run64, host, js
from realmode import invoke

pytestmark = [pytest.mark.backend, pytest.mark.binutils]
ARRAY = (ROOT/'examples/points.tw').read_bytes()


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    folder = tmp_path_factory.mktemp('toolchain')
    bounds,slot = build(folder)
    return folder,bounds,slot


def compile_all(tools,tmp_path,src,status=0):
    folder,bounds,slot = tools
    source = tmp_path/'INPUT.TW'
    source.write_bytes(src)
    dest = tmp_path/'OUT.WAS'
    proc = subprocess.run(['node', ROOT/'tw.js','compile',source,'-o',dest])
    assert proc.returncode == status
    wasm = b'' if status else dest.read_bytes()
    d = folder
    out = tmp_path/'overlay.wasm'
    r = invoke('C',(d/'AWC.EXE').read_bytes(),d,tmp_path/'INPUT.TW',out,
               application=True,overlay=bounds,code_bytes=slot,dos=2,record_io=Counter(),
               short=len(src)<512)
    assert r['total']<=23504 and r['status']==status
    assert out.read_bytes()==wasm
    return wasm



def images(folder,wasm):
    def emit(target):
        return subprocess.check_output(['node','-e',"""
            const fs = require('fs'), c = require('./compiler');
            const tool = fs.readFileSync(process.argv[1]);
            fs.writeFileSync(1,c.filter(tool,fs.readFileSync(0),process.argv[2]));
        """,folder/(target+'.wasm'),*(['-O2'] if target=='i8086' else [])],cwd=ROOT,input=wasm)
    return emit('i8086'),emit('x86_64')


def program(body):
    return b'export fn run(n:i32) -> i32 { '+body+b' }'


def execute(tools,tmp_path,src,cases,*,bounds_trap=False):
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    for n,result in cases:
        expected = host(js(tmp_path/'OUT.WAS')+([] if bounds_trap else ['--unreachable']),n,ZERO)
        assert expected[0]==result
        assert xt(dos,n,ZERO)==expected
        assert run64(linux,n,ZERO,limit=100000)==expected
    return dos


def test_recursive_frames(tools,tmp_path):
    src = (ROOT/'examples/frames.tw').read_bytes()
    execute(tools,tmp_path,src,[(0,14),(5,29)])
    _,mem = host(js(tmp_path/'OUT.WAS'),5,ZERO)
    assert struct.unpack_from('<5I',mem)==(7,5,6,4,5)
    assert mem[65536]==7


def test_frame_reuse(tools,tmp_path):
    # Released arrays and assignment scratch must not displace the next
    # allocation. Hidden record leaves reuse slots that held array tags.
    src = b'frames struct P { x:i32,y:i32 } '+program(b'''
        let a:[2]i32=[11,22]
        a=[a[1],a[0]]
        if n { let temp:[2]i32=[3,4] }
        if n { let p = P { x:5,y:6 } }
        for x in a { let temp:[1]i32=[x] }
        let b:[1]i32=[55]
        return a[0]+b[0]''')
    execute(tools,tmp_path,src,[(0,77),(1,77)])
    _,mem = host(js(tmp_path/'OUT.WAS'),1,ZERO)
    assert struct.unpack_from('<3I',mem)==(22,11,55)


def test_frame_calls_during_initialization(tools,tmp_path):
    src = b'''frames
        fn item() -> i32 { let a:[1]i32=[9] return a[0] }
        fn pair(x:i32,y:i32) -> i32 {
            let p:[2]i32=[x,item()]
            let q=p
            p=[y,item()]
            return q[0]*100+p[0]*10+p[1]
        }
    '''+program(b'let a:[1]i32=[3] return pair(a[0],n)+a[0]')
    execute(tools,tmp_path,src,[(2,332)])


def test_frame_exhaustion(tools,tmp_path):
    # 32 private frames of 2048 bytes fit. The 33rd must trap before
    # the recursive initializer can write into the raw page.
    src = (b'frames fn f(n:i32) -> i32 { let r=0 if n { let a:[512]i32=[f(n-1)'+
           b',1'*511+b'] r=a[0]+1 } return r } '+program(b'return f(n)'))
    execute(tools,tmp_path,src,[(1,1),(33,TRAP)])


@pytest.mark.parametrize('width,end',[(8,65535),(32,65532)])
def test_frame_raw_bounds(tools,tmp_path,width,end):
    src = b'frames '+program(f'''let a:[1]i32=[7]
        store{width}(n,42) return a[0]+load{width}(n)'''.encode())
    execute(tools,tmp_path,src,[(0,49),(end,49),(end+1,TRAP),(MASK,TRAP)],bounds_trap=True)


def test_frame_view_bounds(tools,tmp_path):
    src = b'frames '+program(b'''let a:[1]i32=[7] store8(65535,42)
        view v=[n,1] let i=0 let x=a[0] x += v[i] return x''')
    execute(tools,tmp_path,src,[(65535,49),(65536,TRAP),(MASK,TRAP)])


@pytest.mark.parametrize('src,status',[
    (program(b'let a:[16385]i32=[1] return n'),27),
    (b'import "M" "f" fn f() -> i32 '+program(b'return n'),28),
    (program(b'return n')+b' fn f() -> i32 { return 1 }',28),
    (b'fn f(a:i32,b:i32,c:i32,d:i32,e:i32,g:i32,h:i32,i:i32) -> i32 { return a } '+
     program(b'return n'),16),
])
def test_frame_reject(tools,tmp_path,src,status):
    compile_all(tools,tmp_path,b'frames '+src,status)


def test_rebuild_overlay_units(tools,tmp_path):
    folder,bounds,slot = tools
    d = folder
    for unit in ('STREAM','LEX','EXPR','STMT','MODULE'):
        out = tmp_path/(unit+'.WAS')
        r = invoke('C',(d/'AWC.EXE').read_bytes(),d,d/(unit+'.TW'),out,
                   application=True,overlay=bounds,code_bytes=slot,dos=2,record_io=Counter())
        assert r['total']<=23504 and r['status']==0
        assert out.read_bytes()==(d/out.name).read_bytes()


def test_checked_read(tools,tmp_path):
    src = program(b'let a:[3]i32 = [9,0,-5] return a.len*10+a[n]+a[n]')
    execute(tools,tmp_path,src,[(0,48),(1,30),(2,20),(3,TRAP),(MASK,TRAP),(65536,TRAP)])


def test_replace(tools,tmp_path):
    src = program(b'''let a:[3]i32 = [1,2,3]
        let b:[3]i32 = a
        a = [a[2],a[1],a[0]]
        b = a
        a[n] = a[0]*5
        return 100*b[0]+10*b[2]+a[n]''')
    execute(tools,tmp_path,src,[(0,325),(2,325),(3,TRAP)])


def test_record(tools,tmp_path):
    src = b'struct P { x:i32,y:i32 } struct Box { p:P } '+program(b'''
        let a:[2]Box = [Box { p:P { x:1,y:2 } },Box { p:P { x:3,y:4 } }]
        let p = a[n].p
        let q:P = a[1].p
        a[n].p = P { x:q.y, y:p.x }
        return p.y*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,21),(1,43),(2,TRAP)])


def test_nested_loops(tools,tmp_path):
    src = program(b'''let a:[2]i32 = [1,2] let b:[1]i32 = [3]
        let total = 0
        for x in a { for y in b { total = total*10+x+y } }
        for x in b { total = total*10+x }
        return total''')
    execute(tools,tmp_path,src,[(0,453)])


def test_array_identity(tools,tmp_path):
    # The complete descriptor exceeds one byte. Declaration, inferred
    # copy and assignment must agree even after a slot is reused.
    src = b'struct P { x:i32 } '+program(b'''
        let a:[9]P = [''' + b'P { x:n },'*8 + b'''P { x:5 }]
        if n { let tmp:[1]i32 = [n] }
        let b = a
        let c:[9]P = b
        b[8].x = 7
        a = b
        b[8].x = 1
        return 100*c[8].x+10*a[8].x+b[8].x+c.len''')
    execute(tools,tmp_path,src,[(0,580),(1,580)])


def test_nested_layout(tools,tmp_path):
    # Four bytes of prefix, then two 16-byte records. The second pair
    # starts at byte 24. A whole-pair store must leave both neighbors intact.
    src = b'struct Pair { x:i32,y:i32 } struct Item { tag:i32,p:Pair,tail:i32 } '+program(b'''
        let prefix:[1]i32=[91]
        let a:[2]Item=[
            Item { tag:1,p:Pair { x:2,y:3 },tail:4 },
            Item { tag:5,p:Pair { x:6,y:7 },tail:8 }]
        let local = a[n]
        a[n].p = Pair { x:local.p.y,y:local.p.x }
        return a[n].p.x*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,32),(1,76),(2,TRAP)])
    _,memory = host(js(tmp_path/'OUT.WAS'),1,ZERO)
    assert struct.unpack_from('<9I',memory)==(91,1,2,3,4,5,7,6,8)


@pytest.mark.parametrize('overflow',[False,True])
def test_frame_end(tools,tmp_path,overflow):
    # Static allocation includes the skipped copies. Each uses 1024 bytes.
    body = (b'let a:[256]i32=['+b'1,'*255+b'2] '+b'if n { let b=a } '*126+
            b'let last=a last[255]=77 ')
    if overflow:
        compile_all(tools,tmp_path,program(body+b'let extra:[1]i32=[1] return n'),27)
    else:
        execute(tools,tmp_path,program(body+b'return last[255]'),[(0,77)])
        _,memory = host(js(tmp_path/'OUT.WAS'),0,ZERO)
        assert struct.unpack_from('<I',memory,len(memory)-4)==(77,)


def test_oversized_record_array(tools,tmp_path):
    src = b'struct Pair { x:i32,y:i32 } '+program(b'let a:[32768]Pair=[] return n')
    compile_all(tools,tmp_path,src,27)


@pytest.mark.parametrize('body',[
    b'let a:[1]P=[P { x:n }] let b:[1]Q=a',
    b'let a:[1]P=[P { x:n }] let b:[1]Q=[Q { x:n }] a=b',
    b'let a:[1]P=[P { x:n }] let b:[1]i32=a',
    b'let a:[1]i32=[n] let b:[9]i32=a',
    b'let a:[1]i32=[n] let b:[2049]i32=a',
    b'let a:[1]i32=[n] let b:[2]i32=[1,2] a=b',
])
def test_distinct_array_types(tools,tmp_path,body):
    src = b'struct P { x:i32 } struct Q { x:i32 } '+program(body+b' return n')
    compile_all(tools,tmp_path,src,24)


def test_stream_import_names(tools,tmp_path):
    # Five maximum-length pairs force multiple prefix writes.
    imports = b''.join(b'import "'+bytes([65+i])*127+b'" "'+b'f'*127+
                       b'" fn f%d(x:i32) -> i32\n'%i for i in range(5))
    compile_all(tools,tmp_path,imports+program(b'return f4(n)'))


@pytest.mark.parametrize('body,status',[
    (b'let a:[0]i32 = [] return n',25),
    (b'let a:[2]i32 = [1,2] return a[2]',25),
    (b'let a:[2]i32 = [1,2] a[-1] = 2 return n',25),
    (b'let a:[2]i32 = [1] return n',2),
    (b'let a:[2]i32 = [1,2,3] return n',2),
    (b'let a:[2]i32 = [1,2] let b:[3]i32 = a return n',24),
    (b'let a:[2]i32 = [1,2] for x in a { x = n } return n',12),
    (b'let a:[2]i32 = [1,2] for x in a { } return x',3),
    (b'let a:[2]i32 = [1,2] a.len = 0 return n',24),
    (b'let a:[2]i32 = [1,2] return a[a]',24),
],ids=['empty','past','negative','short','long','mismatch','readonly','scope','length','type'])
def test_array_reject(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)


def wide_source(count):
    definitions = ''.join(f'fn f{i}() -> i32 {{ return {i} }}\n' for i in range(count-1))
    return (definitions+f'export fn run(n:i32) -> i32 {{ return f{count-2}()+n }}').encode()


def test_points(tools,tmp_path):
    execute(tools,tmp_path,ARRAY,[(0,129),(1,127),(3,125),(4,TRAP),(MASK,TRAP)])


@pytest.mark.parametrize('count',[49,253,254])
def test_function_table(tools,tmp_path,count):
    if count==254:
        compile_all(tools,tmp_path,wide_source(count),16)
    else:
        execute(tools,tmp_path,wide_source(count),[(1,count-1)])


@pytest.mark.parametrize('count',[4,32,64])
def test_linear(tools,tmp_path,count):
    src = program(b'let a:['+str(count).encode()+b']i32=['+b'1,'*(count-1)+b'1] '
                  b'let total = 0 for x in a { total = total+x } return total+a[n]')
    code = execute(tools,tmp_path,src,[(count-1,count+1),(count,TRAP)])
    events = []
    xt(code,count-1,ZERO,trace=lambda a,size,write,v:events.append((write,a,size)))
    reads = [(a,size) for wr,a,size in events if not wr]
    assert sum(size for _,size in reads)==4*(count+1)
    assert [a for a,_ in reads if a%4==0]==[4*i for i in range(count)]+[4*(count-1)]


def test_scopes(tools,tmp_path):
    src = program(b'let a:[2]i32=[1,2] let total=0 '+
                  b'for x in a { total=total+x } '*16+
                  b'let x = total+1 return x')
    execute(tools,tmp_path,src,[(0,49)])


def test_immutable_and_scoped(tools,tmp_path):
    src = b'struct P { x:i32 } '+program(b'''
        const a:[2]P = [P { x:1 },P { x:2 }]
        const p = a[1]
        let total = 0
        for x in a {
            let u = x.x
            if n { const y = p total = total+y.x+u }
            else { let y = u total = total+y }
        }
        let u = total
        while total<9 { let y = total+1 total = y }
        return u*10+total''')
    execute(tools,tmp_path,src,[(0,39),(1,79)])


def test_alias(tools,tmp_path):
    src = program(b'''let a:[3]i32=[1,2,3]
        let b = a
        a = [a[2],a[1],a[0]]
        b = a
        a[n] = b[n]+7
        return 100*b[0]+10*a[2]+a[n]''')
    execute(tools,tmp_path,src,[(0,320),(2,388),(3,TRAP)])


def test_subrecord(tools,tmp_path):
    src = b'struct P { x:i32,y:i32 } struct B { p:P } '+program(b'''
        let a:[2]B = [B { p:P { x:1,y:2 } },B { p:P { x:3,y:4 } }]
        let p = a[n].p
        a[n].p = P { x:a[1].p.y, y:a[n].p.x }
        return p.y*10+a[n].p.y''')
    execute(tools,tmp_path,src,[(0,21),(1,43),(2,TRAP)])


def test_call(tools,tmp_path):
    src = b'fn f(x:i32) -> i32 { let a:[2]i32 = [x,x+1] return a[1] } '+program(
        b'let a:[2]i32 = [42,7] a[n] = f(a[n]) return a[0]*10+a[1]')
    execute(tools,tmp_path,src,[(0,437),(1,428)])


def test_minimum(tools,tmp_path):
    execute(tools,tmp_path,program(b'return -2147483648'),[(1,0x80000000)])


@pytest.mark.parametrize('body,status',[
    (b'return 2147483648',4),
    (b'return -2147483649',4),
    (b'return -21474836480',4),
    (b'return n-2147483648',4),
    (b'let a:[1]i32=[0] return a.l e n',24),
    (b'let a:[1]i32=[0] return a[1]',25),
    (b'let a:[1]i32=[0] return load8(0)',26),
    (b'store32(0,n) let a:[1]i32=[0] return n',26),
    (b'view v=[0,1] let a:[1]i32=[0] return n',26),
    (b'let a:[32768]i32=[0]',2),
    (b'let a:[1]i32=[0] let b:[32768]i32=a return n',27),
    (b'let a:[1]i32=[0] for x in a {} return x',3),
    (b'const a:[1]i32=[0] a[0]=2 return n',12),
    (b'if n { let x = n } return x',3),
],ids=['positive','negative','overflow','binary','length','past','raw','write','view','exact','full','scope',
       'immutable','block'])
def test_reject(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)

def test_checkpoint(tools):
    folder = tools[0]
    expected = json.loads((ROOT/'tests/checkpoint.json').read_text())
    for name in ('AWC.BIN','AWC.EXE','TWE.EXE','TWE.BIN'):
        assert sha256((folder/name).read_bytes()).hexdigest()==expected[name]


RECT = (ROOT/'examples/rectangle.tw').read_bytes()


@pytest.mark.parametrize('n',[0,1,MASK])
def test_rectangle(tools,tmp_path,n):
    single(tools,tmp_path,RECT,n,(110*n+17)&MASK)


def test_swap_and_subvalues(tools,tmp_path):
    src = RECT.split(b'    let copy')[0]+b'''
    let p = r.origin
    let s: Point = r.size
    let x = r.size.y*2+1
    r = Rect { origin:r.size, size:r.origin }
    r.size = r.origin
    r.origin = Point { x:r.size.y, y:p.x }
    r.size.y = 0
    return p.x*10000+s.y*1000+r.origin.x*100+r.origin.y*10+x
}'''
    single(tools,tmp_path,src,2,24429)


def test_nested_order(tools,tmp_path):
    src = b'''struct P { x:i32, y:i32 }
    struct Pair { a:P, b:P }
    fn mark(n:i32) -> i32 {
        store8(0,load8(0)*4+n)
        return n
    }
    export fn run(n:i32) -> i32 {
        let a = Pair { a:P { x:mark(1),y:mark(2) }, b:P { x:mark(3),y:mark(0) } }
        a = Pair { a:a.b, b:a.a }
        return a.a.x*100+a.b.x*10+a.b.y
    }'''
    single(tools,tmp_path,src,1,312,bytes([108])+ZERO[1:])


def test_deepest_path(tools,tmp_path):
    ty,val = 'i32','n'
    decl = ''
    for i in range(12):
        decl += f'struct T{i} {{ child:{ty} }}\n'
        ty = f'T{i}'
        val = f'{ty} {{ child:{val} }}'
    path = 'a'+'.child'*12
    src = (decl+f'''export fn run(n:i32) -> i32 {{
        let a = {val}
        let b = {path}+1
        let c = a.child.child.child.child.child.child.child
        {path} = b
        return {path}+c.child.child.child.child.child
    }}''').encode()
    single(tools,tmp_path,src,9,19)


@pytest.mark.parametrize('count',[23,24])
def test_descriptor_capacity(tools,tmp_path,count):
    # A header plus 23 fields consumes all descriptors. Select the last
    # field and use the last local slot (one parameter and 23 leaves).
    fields = ','.join(f'x{i}:i32' for i in range(count))
    values = ','.join(f'x{i}:n+{i}' for i in range(count))
    src = (f'struct Entry {{ {fields} }} export fn run(n:i32) -> i32 {{ '
           f'let e:Entry = Entry {{ {values} }} return e.x22 }}').encode()
    if count == 23:
        execute(tools,tmp_path,src,[(8,30)])
    else:
        compile_all(tools,tmp_path,src,16)


@pytest.mark.parametrize('depth',[31,32])
def test_arity_table_boundary(tools,tmp_path,depth):
    # The 31st call marker sits immediately before the first type width.
    src = RECT.replace(b'export fn',b'fn id(x:i32) -> i32 { return x }\nexport fn')
    src = src.replace(b'x: n,',b'x: '+b'id('*depth+b'n'+b')'*depth+b',')
    if depth==31:
        single(tools,tmp_path,src,1,127)
    else:
        compile_all(tools,tmp_path,src,5)


@pytest.mark.parametrize('src,status',[
    (RECT.replace(b'origin: Point,',b'origin: Rect,'),24),
    (RECT.replace(b'origin: Point,',b'origin: Future,')+b'struct Future { v:i32 }',24),
    (RECT.replace(b'copy.origin.x =',b'copy.origin.x.x ='),24),
    (RECT.replace(b'copy.origin.x =',b'copy.origin.z ='),24),
    (RECT.replace(b'copy.origin.y',b'copy.origin'),24),
    (RECT.replace(b'copy.origin.x+1',b'r.size'),24),
    (RECT.replace(b'copy.origin.x = copy.origin.x+1',b'copy.origin = r'),24),
    (b'struct Other { x:i32,y:i32 }\n'+RECT.replace(b'let copy = r',b'let p:Other = r.origin'),24),
    (b'struct P { x:i32,y:i32 } struct R { a:P,b:P } struct S { a:R,b:R } '
     b'struct Big { a:S,b:S,c:S,x:i32 } export fn run(n:i32) -> i32 { return n }',11),
],ids=['recursive','forward','scalar','missing','aggregate','expression','wrong-copy','nominal','width'])
def test_record_reject(tools,tmp_path,src,status):
    compile_all(tools,tmp_path,src,status)


def single(tools,tmp_path,src,n,result,memory=ZERO):
    execute(tools,tmp_path,src,[(n,result)])
    if memory != ZERO:
        assert host(js(tmp_path/'OUT.WAS'),n,ZERO)==(result,memory)
