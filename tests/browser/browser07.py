import os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
with sync_playwright() as p:
    b=p.chromium.launch(executable_path=os.getenv('CHROMIUM'))
    t=b.new_page()
    t.set_default_timeout(5000)
    t.on('pageerror',lambda e:print(e))
    for w in [390,1280]:
        t.set_viewport_size(dict(width=w,height=860))
        t.goto(Path('web/TurboWAT-E07.html').resolve().as_uri())
        expect(t.locator('#raw')).to_have_text(Path('tests/fixtures/frontend.rpt').read_text())
        expect(t.locator('#label')).to_have_text('30 · run')
        t.locator('#calls button').first.click()
        assert t.inner_text('#label')!='30 · run'
        for key in ['lexer','expr','body','boundary','decode']:
            t.select_option('#sample',value=key)
            assert t.is_visible('#view') and 'undefined' not in t.inner_text('#view')
            assert t.evaluate('document.documentElement.scrollWidth')<=w
        with t.expect_download() as download: t.click('#save')
        assert download.value.path().read_bytes()==Path('tests/fixtures/decoder.rpt').read_bytes()
        t.set_input_files('#upload',dict(name='broken.wasm',mimeType='application/wasm',buffer=b'\0asm'))
        expect(t.locator('#status')).to_contain_text('truncated')
        assert t.is_disabled('#save') and not t.is_visible('#view')
        t.set_input_files('#upload','tests/fixtures/CROSS.WAS')
        expect(t.locator('#status')).to_contain_text('37,987')
        expect(t.locator('#label')).to_have_text('4 · run')
        t.select_option('#sample',value='module')
        expect(t.locator('#label')).to_have_text('30 · run')
        print('PASS inspector',w,'samples, calls, save, rejection and upload')
    b.close()
