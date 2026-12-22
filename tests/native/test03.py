"""Run from the distribution directory on Linux x86-64. Trusted fixtures only."""
import json, random, struct, os, tempfile
from pathlib import Path
from check import call, xt, MASK, ROOT, build

def signed(x):
    return ((x+2**31)&MASK)-2**31

def reference(src,valid):
    # Pull only the expression from the first function in a real seed module.
    wrapped=b'fn f(a:i32,b:i32,c:i32)->i32{return '+src+b'\n}\nexport fn run(x:i32)->i32{return x}'
    call(['./front','ref.wasm'],wrapped,valid)
    if not valid: return
    m=Path('ref.wasm').read_bytes()
    p=8
    def leb():
        nonlocal p
        v=0
        for shift in range(0,35,7):
            b=m[p]; p+=1
            v|=(b&127)<<shift
            if b<128: return v
        raise ValueError()
    while True:
        sid=m[p]; p+=1
        size=leb()
        if sid==10: break
        p+=size
    assert leb()==2
    size=leb()
    stop=p+size
    assert leb()==1 and leb()==0 and m[p]==127 and m[stop-1]==11
    return m[p+1:stop-1]

tests=[]
total=0
def case(source,value=None,error=0,start=1024,out=98304,cap=32768,measure='',at=None,
         names=('a','b','c'),args=(7,-9,45)):
    global total
    src=source.encode()
    ref=None
    if error not in (6,8) and names==('a','b','c'):
        ref=reference(src,not error)
    buf=bytearray(131072)
    struct.pack_into('<4I',buf,0,start,out,cap,len(names))
    for i,name in enumerate(names):
        buf[32+32*i:64+32*i]=struct.pack('<B31s',len(name),name.encode())
    buf[start:start+len(src)]=src
    mem=bytes(buf)
    def host(command):
        packet=call(command+[str(len(src))],mem)[0]
        return struct.unpack_from('<Q',packet)[0],packet[8:]
    expected=host(['node',str(ROOT/'tools/runner.js'),'expr.wasm'])
    status,after=expected
    err,cursor,pos,peak=struct.unpack_from('<4I',after,16)
    assert err==error and status==((-error if error else cursor-out)&MASK),(source,error,status,err,pos)
    if at is not None: assert at==pos,(source,at,pos)
    assert 800<=peak<=862 and out<=cursor<=min(out+cap,131072)
    if error==8: assert cursor==out
    buf[16:32]=after[16:32]
    buf[800:peak]=after[800:peak]
    buf[out:cursor]=after[out:cursor]
    assert bytes(buf)==after,source
    if not error:
        code=after[out:cursor]
        assert pos==len(src)
        assert ref is None or ref==code,(source,code.hex(),ref.hex())
        tests.append([code.hex(),args,signed(value),source])
        if measure: print(measure,'source',len(src),'output',len(code),'operator bytes',peak-800)
        if total==0: print(source,'=>',code.hex(' '),'expected',value)
    assert host(['./native'])==expected,source
    for mode in ('86','86c','86d'):
        got=xt(images[mode],len(src),mem,mode+' '+measure if measure else None)
        assert got==expected,(mode,source,got[0],status)
    total+=1

def suite():
    global images
    for tool in ('front','back'):
        call(['gcc','-std=c99','-Wall','-Wextra','-Werror','-Os',str(ROOT/'seed'/(tool+'.c')),'-o',tool])
    src=(ROOT/'src/frontend/expr.tw').read_bytes()
    build('expression',src,report=True)
    Path('expr.wasm').write_bytes(Path('m.wasm').read_bytes())
    assert Path('expr.wasm').read_bytes()==(ROOT/'tests/fixtures/expr.wasm').read_bytes()
    images={mode:Path(mode+'.bin').read_bytes() for mode in ('86','86c','86d')}
    assert images['86c']==(ROOT/'tests/fixtures/expr.bin').read_bytes()
    case('a + b * (c - 42)',-20,measure='example')
    case('('*31+'a'+')'*31,7,measure='deepest')
    case('~'*31+'0x80000000',2147483647,measure='prefix')
    case('1+'*1500+'1',1501,measure='flat')
    case('a // comment\r\n + b // EOF',-2)
    case('17-7-2',8)
    case('1 | 2 ^ 1 & 3 == 3',1)
    case('(a<b)<c',1)
    case('1+2 >> 1',1)
    case('0x80000000 >> 31',-1)
    case('0x7fffffff*-3',-2147483645)
    case('!-~a',0)
    case('a!=0',1,start=65534)
    case('0x80000000',-2147483648,start=65531)
    case('a+b',-2,out=65534,cap=5)
    case('c',45,start=131071,out=864,cap=2)
    case('a',7,out=131070,cap=2)
    case('1',1,cap=2)
    names=tuple('v'+str(i) for i in range(23))+('_'+'x'*30,)
    case(names[-1]+'-v10',13,names=names,args=tuple(range(24)))
    for x in [0,1,63,64,127,128,8191,8192,1048575,1048576,134217727,134217728,2147483647]:
        case(str(x),x)
        case(hex((-x-1)&MASK),-x-1)
    for source,err,pos in [('',1,0),('1+',1,2),('()',1,1),(')',1,0),('1)',2,1),
            ('(1',2,2),('1 2',2,2),('a + who',3,7),('0x',4,2),('0xgg',4,2),
            ('2147483648',4,10),('0xfffffffff',4,11),('12abc',4,2),('a<b==c',7,3),
            ('('*32+'1'+')'*32,5,31),('!'*32+'1',5,31),('a\0b',2,1),('0'*32,4,32)]:
        case(source,error=err,at=pos)
    for cap in range(6): case('0x80000000',error=6,cap=cap)
    case('a',error=8,start=863)
    case('a',error=8,out=1024)
    case('a',error=8,out=131071,cap=2)
    rng=random.Random(8086)
    for _ in range(24):
        a,b,c=[rng.randrange(-2**31,2**31) for _ in range(3)]
        for source,value in [
            ('a+b*(c-42)',a+b*(c-42)),
            ('~a ^ b >> c',~a ^ (b>>(c&31))),
            ('a*b+c <= -b',signed(a*b+c)<=signed(-b)),
            ('!!a | b & ~c',int(bool(a)) | (b & ~c))]:
            case(source,value,args=(a,b,c))
    # Generate distinct programs, preserving a Python oracle at each node.
    def tree(depth):
        if depth==0 or rng.randrange(5)==0:
            x=rng.getrandbits(32)
            return rng.choice([('a',7),('b',-9),('c',45),(hex(x),signed(x))])
        l,x=tree(depth-1)
        r,y=tree(depth-1)
        op,v=rng.choice([('+',x+y),('-',x-y),('*',x*y),('>>',x>>(y&31)),
            ('&',x&y),('|',x|y),('^',x^y),('<',x<y),('>=',x>=y),('==',x==y)])
        return '('+l+op+r+')',signed(v)
    for _ in range(96): case(*tree(4))
    call(['node',str(ROOT/'tools/evaluate.js')],json.dumps(tests).encode())
    print('PASS',total,'parser cases in V8, x86-64, 86, 86c, 86d, full memory compared')
    print(len(tests),'evaluated,',len(tests)-1,'successful seed byte comparisons,',total-len(tests),'errors')
    from roundtrip import verify
    verify(tests)
    # Also exercise the extended machine arithmetic with nontrivial high words.
    run=build('math',b'export fn run(n:i32)->i32{return ((n*0xabcde001) >> n) ^ ~n}')
    for i in range(64):
        n=rng.getrandbits(32)
        run(n,((signed(n*0xabcde001)>>(n&31)) ^ ~n)&MASK)
    print('PASS 64 additional native arithmetic cases across all five modes')

if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    with tempfile.TemporaryDirectory() as temp:
        os.chdir(temp)
        suite()
