"""E65–E68. Compare the shared-memory Wasm compiler with each DOS parser."""
from collections import Counter
import subprocess

import pytest

from build18 import ROOT, stage
from build52 import build as backends
from build60 import link
from build65 import build, CAPACITY
import build66
import build67
import build68
from check import MASK, ZERO, xt
from measure18 import invoke
from speed53 import images
from test05 import host, js
from test_slice51 import run64
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]
POINT = (ROOT/'tests/fixtures/point65.tw').read_bytes()
SCALAR = b'''export fn run(n:i32) -> i32 {
    let x = n
    let y = 7
    let a = x
    let b = y
    a = a+1
    return x*100+a*10+b
}'''


@pytest.fixture(scope='module',params=[(build,CAPACITY),(build66.build,build66.CAPACITY),
                                      (build67.build,CAPACITY),(build68.build,build68.CAPACITY)],
                ids=['struct65','compact66','nested67','array68'])
def tools(tmp_path_factory,request):
    require_tools()
    make,capacity = request.param
    folder = tmp_path_factory.mktemp('struct65')
    make(folder)
    backends(folder)
    return folder,capacity


def compare(tools,tmp_path,src,status=0):
    folder,capacity = tools
    p = subprocess.run(['node',ROOT/'tools/struct65.js','1',folder],input=src,capture_output=True)
    assert p.returncode==status, p.stderr
    inp,out = tmp_path/'INPUT.TW',tmp_path/'OUT.WAS'
    inp.write_bytes(src)
    r = invoke('C',(folder/'PAGE.EXE').read_bytes(),folder,inp,out,short=len(src)<512,
               application=True,phases=True,code_bytes=capacity,dos=2,record_io=Counter())
    assert r['total']==3840+capacity and r['status']==status
    assert out.read_bytes()==p.stdout
    assert bool(p.stdout)==(status==0)
    return p.stdout


def execute(tools,tmp_path,src,n,result,after=ZERO):
    folder,_ = tools
    wasm = compare(tools,tmp_path,src)
    path = tmp_path/'point.wasm'
    path.write_bytes(wasm)
    dos,linux = images(folder,wasm)
    expected = result,after
    assert host(js(path)+['--unreachable'],n,ZERO)==expected
    assert xt(dos,n,ZERO)==expected
    assert run64(linux,n,ZERO,limit=10000)==expected
    return wasm


@pytest.mark.parametrize('n',[0,1,123,MASK])
def test_copy(tools,tmp_path,n):
    wasm = execute(tools,tmp_path,POINT,n,(110*n+17)&MASK)
    scalar = stage('twc.js',SCALAR)
    assert len(wasm)==len(scalar)
    if n==1:
        for emitter,args in [('emit86.js',['-Oz']),('emit64.js',[])]:
            assert len(stage(emitter,wasm,*args))==len(stage(emitter,scalar,*args))
    folder,_ = tools
    assert stage('struct65.js',POINT.replace(b'p: Point',b'p'),'64',folder)==wasm
    assert stage('struct65.js',POINT.replace(b'let q =',b'let q: Point ='),'64',folder)==wasm


def test_order(tools,tmp_path):
    src = b'''struct P { a:i32, b:i32 }
    fn mark(x:i32) -> i32 {
        store8(0,load8(0)*10+x)
        return x
    }
    export fn run(n:i32) -> i32 {
        let p = P { a: mark(1), b: mark(2) }
        p = P { a:p.b, b:p.a }
        return p.a*10+p.b
    }'''
    execute(tools,tmp_path,src,0,21,b'\x0c'+ZERO[1:])


def test_types_and_views(tools,tmp_path):
    src = b'''struct One { len:i32 }
    struct Triple { x:i32, y:i32, z:i32 }
    export fn run(n:i32) -> i32 {
        view s = [0,n]
        let a = One { len:s.len }
        let b = Triple { x:a.len, y:n, z:3 }
        let c = b.x
        let d = b
        d = b
        b.z = 0
        return d.z+c
    }'''
    execute(tools,tmp_path,src,8,11)


@pytest.mark.parametrize('src,status',[
    (POINT.replace(b'q.x =',b'q.z ='),24),
    (POINT.replace(b'+q.y',b'+q.z'),24),
    (POINT.replace(b'q.x = q.x+1',b'q = n'),24),
    (POINT.replace(b'q.x = q.x+1',b'q.x = q'),24),
    (POINT.replace(b'let q = p',b'let q:i32 = p'),24),
    (POINT.replace(b'let q = p',b'const q = p'),24),
    (POINT.replace(b'x: n, y: 7',b'y: 7, x: n'),24),
    (POINT.replace(b'x: n, y: 7',b'x: n, x: 7'),24),
    (POINT.replace(b'x: n, y: 7',b'x: n'),2),
    (POINT.replace(b'y: i32',b'x: i32'),10),
    (POINT.replace(b'y: i32',b'y: Point'),24),
    (b'struct Point { v:i32 }\n'+POINT,10),
    (b'struct Other { x:i32,y:i32 }\n'+POINT.replace(b'let q = p',b'let q: Other = p'),24),
    (POINT.replace(b'let q = p',b'let q: Point = q'),24),
    (POINT.replace(b'let q = p',b'let q = p scan p,p {}'),24),
],ids=['write','read','scalar','field','typed','const','order','repeat','missing','duplicate',
       'nested','redeclare','nominal','self','scan'])
def test_reject(tools,tmp_path,src,status):
    compare(tools,tmp_path,src,status)


@pytest.mark.parametrize('count,extra,status',[(23,False,0),(23,True,11),(24,False,16)])
def test_limits(tools,tmp_path,count,extra,status):
    fields = ','.join(f'f{i}:i32' for i in range(count))
    values = ','.join(f'f{i}:{i}' for i in range(count))
    src = f'struct Wide {{ {fields} }} export fn run(n:i32) -> i32 {{ '
    if extra:
        src += 'let a = 0 '
    src += f'let w = Wide {{ {values} }} return w.f22 }}'
    compare(tools,tmp_path,src.encode(),status)


def test_call_results(tools,tmp_path):
    # Exercise direct stores to a local and an argument, spills before a
    # second call and a conditional, and a return with both halves live.
    folder,_ = tools
    src = b'''fn id(x:i32) -> i32 { return x }
fn twice(x:i32) -> i32 { return id(x)+id(x) }
export fn run(n:i32) -> i32 {
    let a = id(n)
    let b = 32
    n = id(a)
    if id(n) { b = twice(n)+33 }
    return id(b+a)
}'''
    (tmp_path/'TEST.WAS').write_bytes(stage('twc.js',src))
    raw = link(tmp_path,b'TEST\r\n',folder/'AWN.WAS')
    for n in (0,1,0x8123fffe,MASK):
        expected = (3*n+33)&MASK if n else 32
        assert xt(raw,n,ZERO)==(expected,ZERO)


def test_relink(tools,tmp_path):
    folder,_ = tools
    for phase in ('GEN','FIN'):
        plan = (folder/(phase+'.LST')).read_bytes()
        for unit in plan.decode().splitlines():
            work = tmp_path/unit
            work.mkdir()
            wasm = compare(tools,work,(folder/(unit+'.TW')).read_bytes())
            assert wasm==(folder/(unit+'.WAS')).read_bytes()
            (tmp_path/(unit+'.WAS')).write_bytes(wasm)
        assert link(tmp_path,plan,folder/'AWN.WAS')==(folder/(phase+'.BIN')).read_bytes()
