"""E44. Exercise a full single-byte unit on the original DOS workstation."""
from build18 import ROOT
from build41 import chain
from build43 import build as project


def units():
    return {
        'LEFT': chain(126,1).replace(b'fn run(',b'fn advance('),
        'RIGHT': b'import "LEFT" "advance" fn advance(x:i32) -> i32\n'
                 b'export fn adjust(x:i32) -> i32 { return advance(x)-62 }\n',
        'MAIN': b'import "RIGHT" "adjust" fn adjust(x:i32) -> i32\n'
                b'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
                b'export fn run(n:i32) -> i32 { store8(0,adjust(1)) return write(0,1)!=1 }\n',
    }


def build(folder):
    project(folder,units(),'packed44')


if __name__=='__main__':
    build(ROOT/'build/e44')
