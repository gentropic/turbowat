from pathlib import Path
import os
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    t=b.new_page()
    t.on('pageerror',lambda e:print(e))
    for width in (390,1280):
        t.set_viewport_size(dict(width=width,height=840))
        t.goto(Path('web/TurboWAT-E05.html').resolve().as_uri())
        result=t.locator('#result')
        expect(result).to_have_text('23')
        with t.expect_download() as download:
            t.click('#save')
        target=download.value
        assert target.suggested_filename=='run.wasm'
        assert t.evaluate('a=>new WebAssembly.Instance(new WebAssembly.Module(Uint8Array.from(a))).exports.run(7)',list(target.path().read_bytes()))==13
        t.click('#rebuild')
        expect(t.locator('#proof')).to_have_text('F3 active · all 6132 bytes match')
        with t.expect_download() as download:
            t.click('#compiler')
        assert download.value.path().read_bytes()==Path('bootstrap/module.wasm').read_bytes()
        t.click('#go')
        expect(result).to_have_text('23')
        expect(t.locator('#stats')).to_contain_text('F3')
        for i,value in enumerate(['144','78','2','12','Cannot assign to const'],1):
            t.select_option('#examples',index=i)
            expect(result).to_contain_text(value)
        assert t.is_disabled('#save')
        t.fill('#src','export fn run(n:i32)->i32{while 1 {} return n}')
        t.click('#go')
        expect(result).to_contain_text('stopped')
        t.fill('#src','export fn run(n:i32)->i32{return n*3}')
        t.press('#src','Control+Enter')
        expect(result).to_have_text('36')
        assert t.evaluate('document.documentElement.scrollWidth')<=width
        print('PASS F3, examples, download, timeout, recovery and viewport',width)
    b.close()
