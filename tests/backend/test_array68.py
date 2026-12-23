"""E68. Compare Wasm, phased DOS and overlay DOS, including bad indices."""
from collections import Counter

import pytest

from build18 import ROOT, stage
from build52 import build as backends
from build68 import build, CAPACITY
from check import MASK, TRAP, ZERO, xt
from measure18 import invoke
from speed53 import images
from test05 import host, js
from test_slice51 import run64
from test_struct65 import compare
from test_write35 import require_tools

pytestmark = [pytest.mark.backend,pytest.mark.binutils]
ARRAY = (ROOT/'tests/fixtures/array68.tw').read_bytes()


@pytest.fixture(scope='module')
def tools(tmp_path_factory):
    require_tools()
    folder = tmp_path_factory.mktemp('array68')
    bounds,slot = build(folder)
    backends(folder,live=True)
    return folder,bounds,slot


def compile_all(tools,tmp_path,src,status=0,*,capacity=CAPACITY):
    folder,bounds,slot = tools
    wasm = compare((folder,capacity),tmp_path,src,status)
    d = folder/'overlay'
    out = tmp_path/'overlay.wasm'
    r = invoke('C',(d/'AWC.EXE').read_bytes(),d,tmp_path/'INPUT.TW',out,
               application=True,overlay=bounds,code_bytes=slot,dos=2,record_io=Counter(),
               short=len(src)<512)
    assert r['total']<=23504 and r['status']==status
    assert out.read_bytes()==wasm
    return wasm


def execute(tools,tmp_path,src,cases):
    wasm = compile_all(tools,tmp_path,src)
    dos,linux = images(tools[0],wasm)
    for n,result in cases:
        expected = result,ZERO
        assert host(js(tmp_path/'OUT.WAS')+['--unreachable'],n,ZERO)==expected
        assert xt(dos,n,ZERO)==expected
        assert run64(linux,n,ZERO,limit=10000)==expected
    return wasm


def program(body):
    return b'export fn run(n:i32) -> i32 { '+body+b' }'


def test_points(tools,tmp_path):
    wasm = execute(tools,tmp_path,ARRAY,[(0,129),(1,127),(3,125),(4,TRAP),(MASK,TRAP)])
    for width in (64,176):
        assert stage('struct65.js',ARRAY,str(width),tools[0])==wasm


def test_rebuild_overlay_units(tools,tmp_path):
    folder,bounds,slot = tools
    d = folder/'overlay'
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
    (b'let a:[24]i32 = [1] return n',11),
],ids=['empty','past','negative','short','long','mismatch','readonly','scope','length','type','slots'])
def test_reject(tools,tmp_path,body,status):
    compile_all(tools,tmp_path,program(body),status)
