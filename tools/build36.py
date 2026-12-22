"""Stage the interactive DOS application tools and a cross-page greeting."""
import subprocess

from build import ROOT, binutil, cmd
from build18 import stage
from build35 import application


def native(folder, name):
    wasm = (folder/(name+'.WAS')).read_bytes()
    raw = stage('emit86.js', wasm, folder/'AWE.wasm')
    (folder/(name+'.BIN')).write_bytes(raw)
    (folder/(name+'.EXE')).write_bytes(stage('pack86.js', raw, folder/'AWP.wasm'))


def greet(folder):
    wasm = folder/'GREET.WAS'
    subprocess.run([binutil('wat2wasm'), ROOT/'examples/greet.wat', '-o', wasm], check=True)
    native(folder, 'GREET')
    data = b'Arthur\r\n'
    (folder/'NAME.TXT').write_bytes(data)
    (folder/'GREET.TXT').write_bytes(stage('write35.js', data, wasm))


def menu(folder):
    # Use the existing E16 binding step until the frontend parses imports.
    source = (ROOT/'examples/menu.tw').read_bytes()
    wasm = subprocess.check_output(['node', '-e',
        "process.stdout.write(require('./tools/refill').bind(require('fs').readFileSync(0),['read','write']))"],
        cwd=ROOT, input=stage('twc.js', source))
    (folder/'MENU.WAS').write_bytes(wasm)
    native(folder, 'MENU')
    data = b'1\r\n2\r\nq\r\n'
    (folder/'MENU.TXT').write_bytes(stage('write35.js', data, folder/'MENU.WAS'))


if __name__ == '__main__':
    out = ROOT/'build/e36'
    application(out, io=True)
    greet(out)
    menu(out)
    for name, opts in [('KEYS', []), ('CHOICES', ['--defsym','menu=1'])]:
        cmd([binutil('as'), '--32', *opts, ROOT/'tests/dos/keys36.s', '-o', 'keys.o'], out)
        cmd([binutil('ld'), '-m', 'elf_i386', '--oformat', 'binary', '-Ttext', '0x100',
             '-e', '0x100', 'keys.o', '-o', name+'.COM'], out)
