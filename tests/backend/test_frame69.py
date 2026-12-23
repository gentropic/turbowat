"""E69. Array frames, scratch isolation and local lifetime regressions."""
import pytest

from build69 import build, CAPACITY, wide_source
from check import MASK, TRAP, ZERO, xt
from speed53 import images
from test05 import host, js
from test_array68 import ARRAY, program, compile_all as compare_all, test_rebuild_overlay_units as rebuild
from test_slice51 import run64
from test_struct65 import test_relink as relink
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('frame69')
    bounds,slot = build(folder)
    return folder,bounds,slot


def compile_all(tools,tmp_path,src,status=0):
    return compare_all(tools,tmp_path,src,status,capacity=CAPACITY)


def execute(tools,tmp_path,src,cases):
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    for n,result in cases:
        expected = host(js(tmp_path/'OUT.WAS')+['--unreachable'],n,ZERO)
        assert expected[0]==result
        assert xt(dos,n,ZERO)==expected
        assert run64(linux,n,ZERO,limit=100000)==expected
    return dos


def test_rebuild(tools,tmp_path):
    rebuild(tools,tmp_path)
    relink((tools[0],CAPACITY),tmp_path)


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
