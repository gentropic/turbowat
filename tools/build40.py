"""Build the three-service example with the DOS and Linux tools."""
import subprocess

from build18 import ROOT, stage
from build35 import application
from build36 import native
from build38 import compiler


def build(folder):
    compiler(folder)
    application(folder, io='args')
    source = (ROOT/'examples/tag.tw').read_bytes()
    (folder/'TAG.TW').write_bytes(source)
    (folder/'TAG.WAS').write_bytes(stage('twc.js',source))
    native(folder,'TAG')
    data = b'Hello from TurboWAT!\r\nSecond line\r\n'
    (folder/'INPUT.TXT').write_bytes(data)
    (folder/'TAG.TXT').write_bytes(stage('write35.js',data,folder/'TAG.WAS','Build log'))
    subprocess.run(['node',ROOT/'tools/build37.js',folder/'linux',folder,'--args','tag'],check=True)


if __name__=='__main__':
    build(ROOT/'build/e40')
