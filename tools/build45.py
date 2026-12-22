"""E45. Exercise both sides of the first unsigned LEB boundary."""
from build18 import ROOT
from build43 import build as project


def units():
    left = ''.join(f'export fn f{i}(x:i32) -> i32 {{ return x+{i} }}\n' for i in range(129))
    left += 'export fn advance(x:i32) -> i32 { return f128(f127(x)) }\n'
    return {
        'LEFT': left.encode(),
        'RIGHT': b'import "LEFT" "advance" fn advance(x:i32) -> i32\n'
                 b'import "LEFT" "f128" fn step(x:i32) -> i32\n'
                 b'export fn adjust(x:i32) -> i32 { return advance(x)-step(63) }\n',
        'MAIN': b'import "RIGHT" "adjust" fn adjust(x:i32) -> i32\n'
                b'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
                b'export fn run(n:i32) -> i32 { store8(0,adjust(1)) return write(0,1)!=1 }\n',
    }


def build(folder):
    project(folder,units(),'indices45')


if __name__=='__main__':
    build(ROOT/'build/e45')
