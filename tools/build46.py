"""E46. Stage the streaming Linux linker, ELF packager and large example."""
import subprocess

from build18 import ROOT, stage
from build42 import source, linux_image


def units(repetitions=4500,increment=1):
    # Two long forward branches and a call back to the first unit from
    # the second. Both branches are taken on the second traversal.
    def body(name):
        return (f'export fn {name}(x:i32) -> i32 {{ if x {{\n'
                +f'x=x+{increment}\n'*repetitions+'} return x }\n')
    return {
        'LEFT': (body('first')+'export fn step(x:i32) -> i32 { return x+1 }\n').encode(),
        'RIGHT': ('import "LEFT" "first" fn first(x:i32) -> i32\n'
                  'import "LEFT" "step" fn step(x:i32) -> i32\n'+body('second')+
                  'export fn both(x:i32) -> i32 { return step(second(first(x))) }\n').encode(),
        'MAIN': ('import "RIGHT" "both" fn both(x:i32) -> i32\n'
                 'import "platform" "write" fn write(p:i32,n:i32) -> i32\n'
                 'export fn run(n:i32) -> i32 {\n'
                 '    let c = 66\n'
                 f'    if (both(1)=={2*repetitions*increment+2}) & (both(0)==1) {{ c = 65 }}\n'
                 '    store8(131071,c)\n'
                 '    return write(131071,1)!=1\n'
                 '}\n').encode(),
    }


def toolset(folder):
    tools = folder/'linux'
    subprocess.run(['node',ROOT/'tools/build37.js',tools,folder,'--args','--tools','--indices'],check=True)
    for name,fn in [('awl64','linker()'),('awp64','packager()')]:
        src = source(fn,'large46')
        wasm = stage('twc.js',src,ROOT/'bootstrap/module.wasm')
        raw = stage('emit64.js',wasm,tools/'filters/emit64.wasm')
        image = linux_image(tools,raw,large=True,objects=name=='awl64')
        (tools/(name+'.tw')).write_bytes(src)
        (tools/(name+'.wasm')).write_bytes(wasm)
        (tools/name).write_bytes(image)
        (tools/name).chmod(0o755)


def build(folder):
    toolset(folder)
    sources = units()
    for name,src in sources.items():
        (folder/(name+'.TW')).write_bytes(src)
        (folder/(name+'.WAS')).write_bytes(stage('twc.js',src))
    (folder/'PROJECT.LST').write_bytes(('\n'.join(sources)+'\n').encode())


if __name__=='__main__':
    build(ROOT/'build/e46')
