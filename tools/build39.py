"""Build the optional libwat.args example and the E39 native tools."""
import subprocess

from build18 import ROOT, stage
from build35 import application
from build36 import native
from build38 import compiler


def build(folder):
    compiler(folder)
    application(folder, io='args')
    example = (ROOT/'examples/greet.tw').read_text()
    library = (ROOT/'src/libwat/args.tw').read_text()
    marker = '// include libwat.args'
    if example.count(marker)!=1:
        raise ValueError('expected one args include')
    source = example.replace(marker,library).encode('ascii')
    (folder/'GREET.TW').write_bytes(source)
    (folder/'GREET.WAS').write_bytes(stage('twc.js',source))
    native(folder,'GREET')
    for name,args in [('GREET',['--name','Ada Lovelace']),('HELP',['--help'])]:
        (folder/(name+'.TXT')).write_bytes(stage('write35.js',b'',folder/'GREET.WAS',*args))
    subprocess.run(['node',ROOT/'tools/build37.js',folder/'linux',folder,'--args'],check=True)


if __name__=='__main__':
    build(ROOT/'build/e39')
