"""Take the parser's instruction bytes back through the native backend."""
from pathlib import Path
from check import call, xt, ZERO, MASK

def leb(n, signed=False):
    low, high = (-64,63) if signed else (0,127)
    buf=bytearray()
    while not low<=n<=high:
        buf.append(128|(n&127))
        n>>=7
    buf.append(n&127)
    return bytes(buf)

def sized(b):
    return leb(len(b))+b

def module(code,args):
    # run(a) receives local zero. Initialize remaining locals from the fixture.
    init=b''.join(b'\x41'+leb(x,True)+bytes([0x21,i]) for i,x in enumerate(args[1:],1))
    body=bytes([1,len(args)-1,127])+init+code+b'\x0b'
    return (bytes.fromhex('0061736d01000000 01060160017f017f 03020100 050401010202')
            +b'\x07'+sized(b'\x02\x03run\0\0\x06memory\x02\0')
            +b'\x0a'+sized(b'\x01'+sized(body)))

def verify(tests):
    for h,args,value,source in tests:
        call(['./back','86c','generated.bin'],module(bytes.fromhex(h),args))
        code=Path('generated.bin').read_bytes()
        result,mem=xt(code,args[0]&MASK,ZERO)
        assert result==value&MASK and mem==ZERO,(source,result,value)
    print('PASS',len(tests),'generated expressions compiled back to compact 8086 and executed')
