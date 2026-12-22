"""Optional integration tests on a local Chromium and DOSBox installation."""
from pathlib import Path
from dosbox import dosbox
import tempfile, os, subprocess as sp, shutil
from playwright.sync_api import sync_playwright
def run():
    d=Path(__file__).resolve().parents[2]/'build/hello'
    with sync_playwright() as p:
        b=p.chromium.launch(executable_path=os.getenv('CHROMIUM','chromium'))
        page=b.new_page()
        page.goto((d/'TurboWAT-Hello.html').as_uri())
        for width in (1280,390):
            page.set_viewport_size(dict(width=width,height=820))
            page.click('#run')
            assert page.inner_text('#message')=='Hello, yesterday!'
            assert page.inner_text('#status').startswith('Exit 0')
            assert page.evaluate('document.documentElement.scrollWidth')<=width
            print('PASS browser',width)
        print(page.inner_text('#trace'))
        b.close()
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copy2(d/'HELLO.EXE',tmp)
        env=dict(os.environ,SDL_VIDEODRIVER='dummy',SDL_AUDIODRIVER='dummy',HOME=tmp)
        sp.run([*dosbox(),'-c','mount c "'+tmp+'"','-c','c:',
            '-c','hello.exe > out.txt','-c','exit'],env=env,check=True,timeout=20,capture_output=True)
        assert (Path(tmp)/'OUT.TXT').read_bytes()==b'Hello, yesterday!'
        print('PASS DOSBox redirected stdout, 17 bytes')
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    run()
