"""Build streaming DOS application tools and a WABT-produced input."""
import os
import subprocess

from build18 import ROOT, TOOLS, loader, stage


def application(folder, *, io=False):
    folder.mkdir(parents=True, exist_ok=True)
    flags = ['--args'] if io=='args' else ['--io'] if io else []
    subprocess.run(['node', ROOT/'tools/app35.js', folder, *flags], check=True)
    for key in 'EP':
        name = folder/('AW'+key)
        wasm = stage('twc.js', name.with_suffix('.TW').read_bytes())
        raw = stage('emit86.js', wasm, '-Oz')
        if len(raw) >= TOOLS[key][3]*1024:
            raise ValueError('application tool exceeds code slot')
        name.with_suffix('.WAS').write_bytes(wasm)
        name.with_suffix('.BIN').write_bytes(raw)
        name.with_suffix('.EXE').write_bytes(loader(key, 4, system_drive=True, application_tools=True))


def hello(folder):
    subprocess.run([os.getenv('WAT2WASM','wat2wasm'), ROOT/'examples/write.wat',
                    '-o', folder/'HELLO.WAS'], check=True)
    wasm = (folder/'HELLO.WAS').read_bytes()
    raw = stage('emit86.js', wasm, folder/'AWE.wasm')
    (folder/'HELLO.BIN').write_bytes(raw)
    (folder/'HELLO.EXE').write_bytes(stage('pack86.js', raw, folder/'AWP.wasm'))
    (folder/'HELLO.TXT').write_bytes(subprocess.check_output(
        ['node', ROOT/'tools/write35.js'], input=wasm))


if __name__ == '__main__':
    out = ROOT/'build/e35'
    application(out)
    hello(out)
