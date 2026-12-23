"""E67. Nested values through the Wasm and two-phase DOS compilers."""
import pytest

from build18 import ROOT, stage
from build52 import build as backends
from build65 import CAPACITY
from build67 import build
from check import MASK, ZERO
from test_struct65 import compare, execute
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]
RECT = (ROOT/'tests/fixtures/rect67.tw').read_bytes()


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('nested67')
    build(folder)
    backends(folder)
    return folder,CAPACITY


@pytest.mark.parametrize('n',[0,1,MASK])
def test_rectangle(tools,tmp_path,n):
    wasm = execute(tools,tmp_path,RECT,n,(110*n+17)&MASK)
    for width in (1,64,176):
        assert stage('struct65.js',RECT,str(width),tools[0])==wasm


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
    execute(tools,tmp_path,src,2,24429)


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
    execute(tools,tmp_path,src,1,312,bytes([108])+ZERO[1:])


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
    execute(tools,tmp_path,src,9,19)


@pytest.mark.parametrize('depth',[31,32])
def test_arity_table_boundary(tools,tmp_path,depth):
    # The 31st call marker sits immediately before the first type width.
    src = RECT.replace(b'export fn',b'fn id(x:i32) -> i32 { return x }\nexport fn')
    src = src.replace(b'x: n,',b'x: '+b'id('*depth+b'n'+b')'*depth+b',')
    if depth==31:
        execute(tools,tmp_path,src,1,127)
    else:
        compare(tools,tmp_path,src,5)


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
def test_reject(tools,tmp_path,src,status):
    compare(tools,tmp_path,src,status)
